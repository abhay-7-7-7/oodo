"""One-time Open-Meteo archive prefetcher for the offline 'Replay real monsoon' scenario.

Usage:
    python -m scripts.agripulse_prefetch_replay --start-date 2024-06-15 --days 12
"""

from __future__ import annotations

import argparse
import json
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import httpx
from app.modules.geo.static_loader import load_static_geo

OPEN_METEO_ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"


def fetch_replay(start_date: date, days: int) -> dict[str, Any]:
    geo = load_static_geo()
    end_date = start_date + timedelta(days=days - 1)
    series_by_village: dict[str, list[dict[str, Any]]] = {}

    with httpx.Client(timeout=10.0) as client:
        for v in geo.villages:
            resp = client.get(
                OPEN_METEO_ARCHIVE_URL,
                params={
                    "latitude": v.lat,
                    "longitude": v.lng,
                    "start_date": start_date.isoformat(),
                    "end_date": end_date.isoformat(),
                    "daily": "precipitation_sum",
                    "timezone": "Asia/Kolkata",
                },
            )
            resp.raise_for_status()
            daily = resp.json().get("daily") or {}
            rows = [
                {"date": str(d), "mm": round(float(m or 0.0), 1)}
                for d, m in zip(
                    daily.get("time") or [], daily.get("precipitation_sum") or [], strict=True
                )
            ]
            series_by_village[v.code] = rows

    payload: dict[str, Any] = {
        "type": "historical_replay",
        "data_source": "open_meteo_archive",
        "attribution": "Weather data by Open-Meteo.com (CC BY 4.0) — ERA5 reanalysis archive",
        "note": "Reanalysis archive data (not physical gauge readings).",
        "start_date": start_date.isoformat(),
        "series_by_village": series_by_village,
    }
    out_path = Path("data/agripulse_replay.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description="Prefetch Open-Meteo historical archive replay")
    parser.add_argument("--start-date", default="2024-06-15")
    parser.add_argument("--days", type=int, default=12)
    args = parser.parse_args()
    data = fetch_replay(date.fromisoformat(args.start_date), args.days)
    print(
        f"Saved replay for {len(data['series_by_village'])} villages to data/agripulse_replay.json"
    )


if __name__ == "__main__":
    main()
