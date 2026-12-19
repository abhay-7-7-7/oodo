"""RainfallProvider interface and concrete implementations (simulated, manual, open_meteo)."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Protocol
from uuid import UUID

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.time_utils import ensure_utc, now_utc, today_business
from app.modules.agripulse.models import (
    RainfallForecast,
    RainfallObservation,
    SimulationRun,
    WeatherCache,
)
from app.modules.master.models import Village

logger = logging.getLogger("dharti.agripulse.weather")

OPEN_METEO_ATTRIBUTION = "Weather data by Open-Meteo.com (CC BY 4.0)"
OPEN_METEO_FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
OPEN_METEO_ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
CACHE_TTL_MINUTES = 180


@dataclass(frozen=True)
class RainfallSeriesResult:
    data_source: str
    observations: dict[UUID, list[tuple[date, float]]]
    forecasts: dict[UUID, list[tuple[date, float]]]
    stale: bool = False
    attribution: str | None = None
    sim_run_id: int = 0
    ref_today: date | None = None


class RainfallProvider(Protocol):
    name: str

    def load_series(
        self,
        db: Session,
        *,
        villages: list[Village],
        season_start: date,
        lookahead_days: int,
    ) -> RainfallSeriesResult: ...


class SimulatedRainfallProvider:
    """Drives rainfall strictly from the active simulation run (isolated sim clock)."""

    name = "simulated"

    def load_series(
        self,
        db: Session,
        *,
        villages: list[Village],
        season_start: date,
        lookahead_days: int,
    ) -> RainfallSeriesResult:
        run = db.scalar(
            select(SimulationRun)
            .where(SimulationRun.status == "active")
            .order_by(SimulationRun.id.desc())
        )
        if run is None:
            return RainfallSeriesResult(
                data_source="simulated",
                observations={v.id: [] for v in villages},
                forecasts={v.id: [] for v in villages},
                stale=False,
                attribution=None,
                sim_run_id=0,
                ref_today=today_business(),
            )

        vids = [v.id for v in villages]
        obs_rows = db.scalars(
            select(RainfallObservation)
            .where(
                RainfallObservation.sim_run_id == run.id,
                RainfallObservation.village_id.in_(vids),
                RainfallObservation.obs_date >= run.sim_start_date,
                RainfallObservation.obs_date <= run.sim_today,
            )
            .order_by(RainfallObservation.obs_date.asc())
        ).all()

        fc_end = run.sim_today + timedelta(days=lookahead_days)
        fc_rows = db.scalars(
            select(RainfallForecast)
            .where(
                RainfallForecast.sim_run_id == run.id,
                RainfallForecast.village_id.in_(vids),
                RainfallForecast.forecast_date > run.sim_today,
                RainfallForecast.forecast_date <= fc_end,
            )
            .order_by(RainfallForecast.forecast_date.asc())
        ).all()

        obs_map: dict[UUID, list[tuple[date, float]]] = {v.id: [] for v in villages}
        for r in obs_rows:
            obs_map[r.village_id].append((r.obs_date, float(r.mm)))

        fc_map: dict[UUID, list[tuple[date, float]]] = {v.id: [] for v in villages}
        for f in fc_rows:
            fc_map[f.village_id].append((f.forecast_date, float(f.mm)))

        return RainfallSeriesResult(
            data_source="simulated",
            observations=obs_map,
            forecasts=fc_map,
            stale=False,
            attribution=None,
            sim_run_id=run.id,
            ref_today=run.sim_today,
        )


class ManualRainfallProvider:
    """Reads manual rain-gauge entries stored with sim_run_id=0, source='manual'."""

    name = "manual"

    def load_series(
        self,
        db: Session,
        *,
        villages: list[Village],
        season_start: date,
        lookahead_days: int,
    ) -> RainfallSeriesResult:
        vids = [v.id for v in villages]
        today = today_business()
        rows = db.scalars(
            select(RainfallObservation)
            .where(
                RainfallObservation.sim_run_id == 0,
                RainfallObservation.source == "manual",
                RainfallObservation.village_id.in_(vids),
                RainfallObservation.obs_date >= season_start,
                RainfallObservation.obs_date <= today,
            )
            .order_by(RainfallObservation.obs_date.asc())
        ).all()
        obs_map: dict[UUID, list[tuple[date, float]]] = {v.id: [] for v in villages}
        for r in rows:
            obs_map[r.village_id].append((r.obs_date, float(r.mm)))
        return RainfallSeriesResult(
            data_source="manual",
            observations=obs_map,
            forecasts={v.id: [] for v in villages},
            stale=False,
            attribution=None,
            sim_run_id=0,
            ref_today=today,
        )


class OpenMeteoProvider:
    """Backend-only Open-Meteo integration with 3h weather_cache and stale fallback."""

    name = "open_meteo"

    def __init__(self, transport: httpx.BaseTransport | None = None) -> None:
        self._transport = transport

    def _http_get_json(self, url: str, params: dict[str, str | int | float]) -> dict:
        last_exc: Exception | None = None
        for _attempt in range(3):  # initial attempt + 2 retries
            try:
                with httpx.Client(timeout=8.0, transport=self._transport) as client:
                    resp = client.get(url, params=params)
                    resp.raise_for_status()
                    return dict(resp.json())
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
        raise RuntimeError(f"Open-Meteo request failed after retries: {last_exc}")

    def sync_village(
        self,
        db: Session,
        village: Village,
        *,
        season_start: date,
        lookahead_days: int,
        force: bool = True,
    ) -> tuple[bool, bool]:
        """Fetch archive (season_start..yesterday) + forecast for one village.

        Returns (updated_fresh, used_stale_cache). Never raises to caller.
        """
        today = today_business()
        now = now_utc()
        cache_key = f"open_meteo:{village.id}:{season_start.isoformat()}:{lookahead_days}"
        cached = db.get(WeatherCache, cache_key)
        if (
            not force
            and cached is not None
            and (now - ensure_utc(cached.fetched_at)) < timedelta(minutes=cached.ttl_minutes)
        ):
            return False, False

        try:
            obs_payload: dict = {}
            yesterday = today - timedelta(days=1)
            if season_start <= yesterday:
                obs_payload = self._http_get_json(
                    OPEN_METEO_ARCHIVE_URL,
                    {
                        "latitude": float(village.lat),
                        "longitude": float(village.lng),
                        "start_date": season_start.isoformat(),
                        "end_date": yesterday.isoformat(),
                        "daily": "precipitation_sum",
                        "timezone": "Asia/Kolkata",
                    },
                )
            fc_payload = self._http_get_json(
                OPEN_METEO_FORECAST_URL,
                {
                    "latitude": float(village.lat),
                    "longitude": float(village.lng),
                    "daily": "precipitation_sum",
                    "forecast_days": max(1, min(14, lookahead_days + 1)),
                    "timezone": "Asia/Kolkata",
                },
            )
            combined = {"archive": obs_payload, "forecast": fc_payload}
            if cached is None:
                cached = WeatherCache(
                    key=cache_key,
                    payload=combined,
                    fetched_at=now,
                    ttl_minutes=CACHE_TTL_MINUTES,
                )
                db.add(cached)
            else:
                cached.payload = combined
                cached.fetched_at = now
                cached.ttl_minutes = CACHE_TTL_MINUTES
            db.flush()

            self._persist_open_meteo_payload(db, village, combined, today=today, issued_at=now)
            return True, False
        except Exception as exc:  # noqa: BLE001
            logger.warning("Open-Meteo sync failed for village %s: %s", village.name, exc)
            if cached is not None:
                self._persist_open_meteo_payload(
                    db, village, cached.payload, today=today, issued_at=now
                )
            return False, True

    def _persist_open_meteo_payload(
        self,
        db: Session,
        village: Village,
        payload: dict,
        *,
        today: date,
        issued_at: datetime,
    ) -> None:
        archive = payload.get("archive") or {}
        arch_daily = archive.get("daily") or {}
        for d_str, mm_val in zip(
            arch_daily.get("time") or [],
            arch_daily.get("precipitation_sum") or [],
            strict=False,
        ):
            obs_dt = date.fromisoformat(str(d_str))
            mm_dec = Decimal(str(round(max(0.0, float(mm_val or 0.0)), 1)))
            existing = db.scalar(
                select(RainfallObservation).where(
                    RainfallObservation.village_id == village.id,
                    RainfallObservation.obs_date == obs_dt,
                    RainfallObservation.source == "open_meteo",
                    RainfallObservation.sim_run_id == 0,
                )
            )
            if existing is None:
                db.add(
                    RainfallObservation(
                        village_id=village.id,
                        obs_date=obs_dt,
                        mm=mm_dec,
                        source="open_meteo",
                        sim_run_id=0,
                    )
                )
            else:
                existing.mm = mm_dec

        fc = payload.get("forecast") or {}
        fc_daily = fc.get("daily") or {}
        fc_times = fc_daily.get("time") or []
        fc_vals = fc_daily.get("precipitation_sum") or []

        # Remove previous open_meteo forecasts for this village before writing latest batch
        old_fcs = db.scalars(
            select(RainfallForecast).where(
                RainfallForecast.village_id == village.id,
                RainfallForecast.source == "open_meteo",
                RainfallForecast.sim_run_id == 0,
            )
        ).all()
        for old in old_fcs:
            db.delete(old)
        db.flush()

        for d_str, mm_val in zip(fc_times, fc_vals, strict=False):
            fc_dt = date.fromisoformat(str(d_str))
            mm_dec = Decimal(str(round(max(0.0, float(mm_val or 0.0)), 1)))
            if fc_dt == today:
                existing_today = db.scalar(
                    select(RainfallObservation).where(
                        RainfallObservation.village_id == village.id,
                        RainfallObservation.obs_date == fc_dt,
                        RainfallObservation.source == "open_meteo",
                        RainfallObservation.sim_run_id == 0,
                    )
                )
                if existing_today is None:
                    db.add(
                        RainfallObservation(
                            village_id=village.id,
                            obs_date=fc_dt,
                            mm=mm_dec,
                            source="open_meteo",
                            sim_run_id=0,
                        )
                    )
                else:
                    existing_today.mm = mm_dec
            elif fc_dt > today:
                db.add(
                    RainfallForecast(
                        village_id=village.id,
                        forecast_date=fc_dt,
                        mm=mm_dec,
                        issued_at=issued_at,
                        source="open_meteo",
                        sim_run_id=0,
                    )
                )
        db.flush()

    def load_series(
        self,
        db: Session,
        *,
        villages: list[Village],
        season_start: date,
        lookahead_days: int,
    ) -> RainfallSeriesResult:
        vids = [v.id for v in villages]
        today = today_business()
        now = now_utc()
        stale = False

        for v in villages:
            cache_key = f"open_meteo:{v.id}:{season_start.isoformat()}:{lookahead_days}"
            cached = db.get(WeatherCache, cache_key)
            if cached is None:
                stale = True
            elif (now - ensure_utc(cached.fetched_at)) >= timedelta(minutes=cached.ttl_minutes):
                stale = True

        obs_rows = db.scalars(
            select(RainfallObservation)
            .where(
                RainfallObservation.sim_run_id == 0,
                RainfallObservation.source == "open_meteo",
                RainfallObservation.village_id.in_(vids),
                RainfallObservation.obs_date >= season_start,
                RainfallObservation.obs_date <= today,
            )
            .order_by(RainfallObservation.obs_date.asc())
        ).all()

        fc_end = today + timedelta(days=lookahead_days)
        fc_rows = db.scalars(
            select(RainfallForecast)
            .where(
                RainfallForecast.sim_run_id == 0,
                RainfallForecast.source == "open_meteo",
                RainfallForecast.village_id.in_(vids),
                RainfallForecast.forecast_date > today,
                RainfallForecast.forecast_date <= fc_end,
            )
            .order_by(RainfallForecast.forecast_date.asc())
        ).all()

        obs_map: dict[UUID, list[tuple[date, float]]] = {v.id: [] for v in villages}
        for r in obs_rows:
            obs_map[r.village_id].append((r.obs_date, float(r.mm)))

        fc_map: dict[UUID, list[tuple[date, float]]] = {v.id: [] for v in villages}
        for f in fc_rows:
            fc_map[f.village_id].append((f.forecast_date, float(f.mm)))

        return RainfallSeriesResult(
            data_source="open_meteo",
            observations=obs_map,
            forecasts=fc_map,
            stale=stale,
            attribution=OPEN_METEO_ATTRIBUTION,
            sim_run_id=0,
            ref_today=today,
        )


def get_rainfall_provider(
    provider_name: str,
    *,
    open_meteo_transport: httpx.BaseTransport | None = None,
) -> RainfallProvider:
    norm = (provider_name or "simulated").strip().lower()
    if norm == "open_meteo":
        return OpenMeteoProvider(transport=open_meteo_transport)
    if norm == "manual":
        return ManualRainfallProvider()
    return SimulatedRainfallProvider()
