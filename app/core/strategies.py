"""Extensibility seams with simple, deterministic default implementations.

Later intelligence features can swap these implementations without changing
service logic. Do not put clever logic here.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any, Protocol
from uuid import UUID, uuid4

from sqlalchemy.orm import Session

from app.core.config import get_settings

logger = logging.getLogger("dharti.events")


@dataclass(frozen=True)
class CandidateBooking:
    id: UUID
    created_at: datetime


@dataclass(frozen=True)
class ResourceSelection:
    machine_ids: list[UUID]
    operator_id: UUID | None


class QueueStrategy(Protocol):
    name: str

    def order(self, bookings: list[CandidateBooking]) -> list[CandidateBooking]: ...


class FIFOQueueStrategy:
    """FIFO queue ordering: first-in, first-out by created_at."""

    name: str = "fifo"

    def order(self, bookings: list[CandidateBooking]) -> list[CandidateBooking]:
        return sorted(bookings, key=lambda b: (b.created_at, str(b.id)))


class FairQueueStrategy:
    """FairQueue strategy marker; ranking uses app.modules.fairqueue.service.rank_pending_bookings."""

    name: str = "fairqueue"

    def order(self, bookings: list[CandidateBooking]) -> list[CandidateBooking]:
        return sorted(bookings, key=lambda b: (b.created_at, str(b.id)))


class UrgencyProvider(Protocol):
    def compute_deadline(
        self,
        db: Session,
        *,
        crop: str,
        service_id: UUID,
        requested_date: Any,
    ) -> datetime | None: ...


class CropWindowUrgency:
    """Default urgency deadline provider backed by crop_windows table."""

    def compute_deadline(
        self,
        db: Session,
        *,
        crop: str,
        service_id: UUID,
        requested_date: Any,
    ) -> datetime | None:
        from datetime import UTC, time, timedelta

        from sqlalchemy import select

        from app.core.time_utils import get_business_tz
        from app.modules.fairqueue.models import CropWindow

        cw = db.scalar(
            select(CropWindow).where(
                CropWindow.crop == crop,
                CropWindow.service_id == service_id,
            )
        )
        if cw is None:
            return None
        end_hour = get_settings().business_day_end_hour
        local_dt = datetime.combine(
            requested_date + timedelta(days=int(cw.window_days)),
            time(end_hour, 0),
            tzinfo=get_business_tz(),
        )
        return local_dt.astimezone(UTC)


class RainfallUrgency(CropWindowUrgency):
    """Urgency provider factoring open AgriPulse crossed triggers into effective deadline."""

    def effective_deadline_for_booking(
        self,
        db: Session,
        *,
        village_id: UUID,
        crop: str,
        service_id: UUID,
        base_deadline: datetime | None,
    ) -> tuple[datetime | None, str]:
        from datetime import UTC, time

        from sqlalchemy import select

        from app.core.time_utils import ensure_utc, get_business_tz
        from app.modules.agripulse.models import (
            AgriPulseRule,
            AgriPulseSetting,
            DemandTrigger,
            SimulationRun,
        )

        provider_row = db.get(AgriPulseSetting, "provider")
        provider_name = (
            str(provider_row.value) if provider_row else get_settings().agripulse_provider
        )
        sim_id = 0
        if provider_name == "simulated":
            active_run = db.scalar(
                select(SimulationRun)
                .where(SimulationRun.status == "active")
                .order_by(SimulationRun.id.desc())
            )
            if active_run is not None:
                sim_id = active_run.id

        tr = db.scalar(
            select(DemandTrigger)
            .join(AgriPulseRule, DemandTrigger.rule_id == AgriPulseRule.id)
            .where(
                DemandTrigger.sim_run_id == sim_id,
                DemandTrigger.village_id == village_id,
                DemandTrigger.kind == "crossed",
                DemandTrigger.status.in_(["open", "planned"]),
                AgriPulseRule.crop == crop,
                AgriPulseRule.service_id == service_id,
                AgriPulseRule.active.is_(True),
            )
            .order_by(DemandTrigger.window_end.asc())
        )
        if tr is None:
            return base_deadline, "crop_window"

        end_hour = get_settings().business_day_end_hour
        trigger_dt = datetime.combine(
            tr.window_end,
            time(end_hour, 0),
            tzinfo=get_business_tz(),
        ).astimezone(UTC)
        if base_deadline is None:
            return trigger_dt, "rainfall_trigger"
        base_utc = ensure_utc(base_deadline)
        if trigger_dt <= base_utc:
            return trigger_dt, "rainfall_trigger"
        return base_utc, "crop_window"


class AllocationStrategy(Protocol):
    name: str

    def select(
        self,
        requirements: list[tuple[str, int]],
        available_machines_by_type: dict[str, list[UUID]],
        available_operators: list[UUID],
        needs_operator: bool,
    ) -> ResourceSelection | None: ...


class FirstAvailableAllocationStrategy:
    """Default legacy allocation: pick the first eligible free machine set and operator."""

    name: str = "first"

    def select(
        self,
        requirements: list[tuple[str, int]],
        available_machines_by_type: dict[str, list[UUID]],
        available_operators: list[UUID],
        needs_operator: bool,
    ) -> ResourceSelection | None:
        selected_machines: list[UUID] = []
        for machine_type, qty in requirements:
            candidates = available_machines_by_type.get(machine_type, [])
            if len(candidates) < qty:
                return None
            selected_machines.extend(candidates[:qty])

        selected_operator: UUID | None = None
        if needs_operator:
            if not available_operators:
                return None
            selected_operator = available_operators[0]

        return ResourceSelection(machine_ids=selected_machines, operator_id=selected_operator)


class GeoAllocationStrategy(FirstAvailableAllocationStrategy):
    """Travel-aware allocation marker: picks smallest incoming travel, then lighter day load, then code."""

    name: str = "nearest"

    def rank_candidates(
        self,
        candidates: list[tuple[UUID, float, int, str]],
    ) -> list[UUID]:
        """Sort ``(resource_id, incoming_travel_minutes, day_load_count, code_or_name)``."""
        ordered = sorted(candidates, key=lambda c: (c[1], c[2], c[3]))
        return [c[0] for c in ordered]


class TravelTimeProvider(Protocol):
    def buffer_after(
        self,
        village_id: UUID | None = None,
        service_id: UUID | None = None,
    ) -> timedelta: ...

    def travel_minutes(
        self,
        from_village_id: UUID | None,
        to_village_id: UUID | None,
        machine_type: str | None = None,
        at: datetime | None = None,
        *,
        db: Session | None = None,
    ) -> float: ...


class FixedTravelTimeProvider:
    """Fixed travel-buffer provider driven by TRAVEL_BUFFER_MINUTES."""

    def __init__(self, minutes: int | None = None) -> None:
        self._minutes = minutes if minutes is not None else get_settings().travel_buffer_minutes

    def buffer_after(
        self,
        village_id: UUID | None = None,
        service_id: UUID | None = None,
    ) -> timedelta:
        return timedelta(minutes=self._minutes)

    def travel_minutes(
        self,
        from_village_id: UUID | None,
        to_village_id: UUID | None,
        machine_type: str | None = None,
        at: datetime | None = None,
        *,
        db: Session | None = None,
    ) -> float:
        if from_village_id is not None and from_village_id == to_village_id:
            return 0.0
        return float(self._minutes)


FixedBufferTravelTimeProvider = FixedTravelTimeProvider


class GraphTravelTimeProvider:
    """Graph-based travel provider reading the in-memory all-pairs matrix."""

    def __init__(self, fallback_minutes: int | None = None) -> None:
        self._fallback_minutes = (
            fallback_minutes
            if fallback_minutes is not None
            else get_settings().travel_buffer_minutes
        )

    def buffer_after(
        self,
        village_id: UUID | None = None,
        service_id: UUID | None = None,
    ) -> timedelta:
        # Travel gaps between jobs are enforced explicitly via travel_minutes()
        return timedelta(0)

    def travel_minutes(
        self,
        from_village_id: UUID | None,
        to_village_id: UUID | None,
        machine_type: str | None = None,
        at: datetime | None = None,
        *,
        db: Session | None = None,
    ) -> float:
        from app.modules.geo.graph import get_matrix_cache

        if from_village_id is None or to_village_id is None:
            return float(self._fallback_minutes)
        if from_village_id == to_village_id:
            return 0.0
        snap = get_matrix_cache().get_snapshot(db)
        mins = snap.minutes_between(from_village_id, to_village_id, machine_type)
        if mins is None:
            return float(self._fallback_minutes)
        return round(mins, 2)


class DurationEstimator(Protocol):
    def estimate_minutes(
        self,
        area_acres: Decimal,
        throughput_acres_per_hour: Decimal,
    ) -> int: ...


class ThroughputDurationEstimator:
    """Default duration estimator: area / throughput_acres_per_hour, rounded up."""

    def estimate_minutes(
        self,
        area_acres: Decimal,
        throughput_acres_per_hour: Decimal,
    ) -> int:
        if throughput_acres_per_hour <= 0 or area_acres <= 0:
            return 60
        hours = float(area_acres) / float(throughput_acres_per_hour)
        return max(15, int(math.ceil(hours * 60)))


class EventPublisher(Protocol):
    def publish(self, event_name: str, payload: dict[str, Any]) -> None: ...


class LoggingEventPublisher:
    """Default event publisher: logs the event."""

    def publish(self, event_name: str, payload: dict[str, Any]) -> None:
        clean = {k: v for k, v in payload.items() if k != "db"}
        logger.info("event=%s payload=%s", event_name, clean)


class ActivityEventPublisher(LoggingEventPublisher):
    """EventPublisher that persists human-readable activity events when a DB session is supplied."""

    def publish(self, event_name: str, payload: dict[str, Any]) -> None:
        super().publish(event_name, payload)
        db = payload.get("db")
        if db is None:
            return
        if not payload.get("title_en"):
            return
        from app.modules.activity.service import record_activity_event

        record_activity_event(
            db,
            module=str(payload.get("module") or "bookings"),
            title_en=str(payload["title_en"]),
            title_hi=str(payload.get("title_hi") or payload["title_en"]),
            detail_en=str(payload.get("detail_en") or payload["title_en"]),
            detail_hi=str(
                payload.get("detail_hi") or payload.get("title_hi") or payload["title_en"]
            ),
            actor_id=payload.get("actor_id"),
            actor_name=payload.get("actor_name"),
            entity_type=payload.get("entity_type"),
            entity_id=payload.get("entity_id"),
            farmer_id=payload.get("farmer_id"),
            severity=str(payload.get("severity") or "info"),
            separate_tx=bool(payload.get("separate_tx", False)),
        )


class StorageBackend(Protocol):
    def save(self, filename: str, content: bytes, subdir: str = "jobs") -> str: ...


class LocalDiskStorageBackend:
    """Default storage backend: writes files to local disk served at /media."""

    def __init__(self, root: str | None = None, url_prefix: str | None = None) -> None:
        settings = get_settings()
        self.root = Path(root or settings.media_root)
        self.url_prefix = (url_prefix or settings.media_url_prefix).rstrip("/")

    def save(self, filename: str, content: bytes, subdir: str = "jobs") -> str:
        safe_ext = Path(filename).suffix.lower() or ".bin"
        safe_name = f"{uuid4().hex}{safe_ext}"
        target_dir = self.root / subdir
        target_dir.mkdir(parents=True, exist_ok=True)
        target_path = target_dir / safe_name
        target_path.write_bytes(content)
        return f"{self.url_prefix}/{subdir}/{safe_name}"


class NotificationSender(Protocol):
    def send(
        self,
        db: Session,
        *,
        channel: str,
        template_key: str,
        body: str,
        language: str = "hi",
        farmer_id: UUID | None = None,
        user_id: UUID | None = None,
        related_type: str | None = None,
        related_id: UUID | None = None,
    ) -> Any: ...


class MockNotificationSender:
    """Default notification sender: stores notification row and marks it sent."""

    def send(
        self,
        db: Session,
        *,
        channel: str,
        template_key: str,
        body: str,
        language: str = "hi",
        farmer_id: UUID | None = None,
        user_id: UUID | None = None,
        related_type: str | None = None,
        related_id: UUID | None = None,
    ) -> Any:
        from app.modules.notifications.models import Notification

        notif = Notification(
            farmer_id=farmer_id,
            user_id=user_id,
            channel=channel,
            template_key=template_key,
            language=language,
            body=body,
            status="sent",
            related_type=related_type,
            related_id=related_id,
        )
        db.add(notif)
        db.flush()
        logger.info(
            "notification_sent channel=%s template=%s farmer_id=%s user_id=%s",
            channel,
            template_key,
            farmer_id,
            user_id,
        )
        return notif


@dataclass
class Strategies:
    queue: QueueStrategy
    urgency: UrgencyProvider
    allocation: AllocationStrategy
    travel_time: TravelTimeProvider
    duration: DurationEstimator
    events: EventPublisher
    storage: StorageBackend
    notifications: NotificationSender


def build_default_strategies() -> Strategies:
    settings = get_settings()
    provider_name = settings.travel_provider.strip().lower()
    if provider_name == "fixed":
        travel_provider: TravelTimeProvider = FixedTravelTimeProvider()
    else:
        travel_provider = GraphTravelTimeProvider()

    queue_name = settings.queue_strategy.strip().lower()
    queue_strategy: QueueStrategy = (
        FIFOQueueStrategy() if queue_name == "fifo" else FairQueueStrategy()
    )

    alloc_name = settings.allocation_strategy.strip().lower()
    alloc_strategy: AllocationStrategy = (
        FirstAvailableAllocationStrategy() if alloc_name == "first" else GeoAllocationStrategy()
    )

    return Strategies(
        queue=queue_strategy,
        urgency=RainfallUrgency(),
        allocation=alloc_strategy,
        travel_time=travel_provider,
        duration=ThroughputDurationEstimator(),
        events=ActivityEventPublisher(),
        storage=LocalDiskStorageBackend(),
        notifications=MockNotificationSender(),
    )
