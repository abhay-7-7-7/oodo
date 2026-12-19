from __future__ import annotations

import logging
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.time_utils import now_utc
from app.modules.activity.models import ActivityEvent
from app.modules.activity.schemas import (
    ActivityEventOut,
    ActivityFeedResponse,
    FarmerActivityEventOut,
    FarmerActivityFeedResponse,
)
from app.modules.auth.models import User
from app.modules.master.service import get_farmer_by_user

logger = logging.getLogger("dharti.activity")

VALID_MODULES = frozenset(
    {"bookings", "fairqueue", "georoute", "fieldproof", "agripulse", "billing", "fleet", "tools"}
)
VALID_SEVERITIES = frozenset({"info", "success", "warning", "critical"})
ACTIVITY_RETENTION_LIMIT = 2000


def prune_old_activity_events(db: Session, keep: int = ACTIVITY_RETENTION_LIMIT) -> int:
    """Retain only the newest `keep` rows in activity_events."""
    cutoff_id = db.scalar(
        select(ActivityEvent.id).order_by(ActivityEvent.id.desc()).offset(keep).limit(1)
    )
    if cutoff_id is None:
        return 0
    res = db.execute(delete(ActivityEvent).where(ActivityEvent.id <= cutoff_id))
    return int(res.rowcount or 0)


def _as_uuid(val: Any) -> UUID | None:
    if val is None:
        return None
    if isinstance(val, UUID):
        return val
    try:
        return UUID(str(val))
    except (ValueError, TypeError):
        return None


def record_activity_event(
    db: Session,
    *,
    module: str,
    title_en: str,
    title_hi: str,
    detail_en: str,
    detail_hi: str,
    actor_id: UUID | None = None,
    actor_name: str | None = None,
    entity_type: str | None = None,
    entity_id: str | UUID | int | None = None,
    farmer_id: UUID | None = None,
    severity: str = "info",
    at: datetime | None = None,
    separate_tx: bool = False,
) -> ActivityEvent | None:
    """Insert an activity event and enforce the 2,000-row retention cap."""
    norm_mod = module if module in VALID_MODULES else "bookings"
    norm_sev = severity if severity in VALID_SEVERITIES else "info"
    resolved_actor_id = _as_uuid(actor_id)
    resolved_farmer_id = _as_uuid(farmer_id)
    resolved_actor_name = actor_name
    if resolved_actor_id is not None and not resolved_actor_name:
        user = db.get(User, resolved_actor_id)
        if user is not None:
            resolved_actor_name = user.name

    ev_kwargs = {
        "at": at or now_utc(),
        "module": norm_mod,
        "actor_id": resolved_actor_id,
        "actor_name": resolved_actor_name,
        "title_en": title_en[:200],
        "title_hi": title_hi[:240],
        "detail_en": detail_en,
        "detail_hi": detail_hi,
        "entity_type": entity_type,
        "entity_id": str(entity_id) if entity_id is not None else None,
        "farmer_id": resolved_farmer_id,
        "severity": norm_sev,
    }

    if separate_tx:
        try:
            with Session(bind=db.get_bind()) as sep:
                ev = ActivityEvent(**ev_kwargs)
                sep.add(ev)
                sep.flush()
                prune_old_activity_events(sep)
                sep.commit()
                return ev
        except Exception as exc:  # pragma: no cover - never mask primary domain error
            logger.warning("Failed to record separate activity event: %s", exc)
            return None

    ev = ActivityEvent(**ev_kwargs)
    db.add(ev)
    db.flush()
    prune_old_activity_events(db)
    return ev


def list_activity(
    db: Session,
    *,
    since_id: int | None = None,
    module: str | None = None,
    limit: int = 50,
) -> ActivityFeedResponse:
    stmt = select(ActivityEvent)
    if module:
        stmt = stmt.where(ActivityEvent.module == module)
    if since_id is not None:
        stmt = stmt.where(ActivityEvent.id > since_id)

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = list(db.scalars(stmt.order_by(ActivityEvent.id.desc()).limit(limit)).all())
    next_since_id = rows[0].id if rows else since_id
    return ActivityFeedResponse(
        items=[ActivityEventOut.model_validate(r) for r in rows],
        total=total,
        next_since_id=next_since_id,
    )


def list_farmer_activity(
    db: Session,
    current_user: User,
    *,
    since_id: int | None = None,
    limit: int = 50,
) -> FarmerActivityFeedResponse:
    farmer = get_farmer_by_user(db, current_user.id)
    if farmer is None:
        return FarmerActivityFeedResponse(items=[], total=0, next_since_id=since_id)

    # Farmer-safe modules only (no internal staff queue displacement/admin breakdown chatter)
    farmer_safe_modules = ("bookings", "fieldproof", "billing", "tools", "agripulse")
    stmt = select(ActivityEvent).where(
        ActivityEvent.farmer_id == farmer.id,
        ActivityEvent.module.in_(farmer_safe_modules),
    )
    if since_id is not None:
        stmt = stmt.where(ActivityEvent.id > since_id)

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = list(db.scalars(stmt.order_by(ActivityEvent.id.desc()).limit(limit)).all())
    next_since_id = rows[0].id if rows else since_id
    items = [
        FarmerActivityEventOut(
            id=r.id,
            at=r.at,
            module=r.module,
            title_en=r.title_en,
            title_hi=r.title_hi,
            detail_en=r.detail_en,
            detail_hi=r.detail_hi,
            entity_type=r.entity_type,
            entity_id=r.entity_id,
            severity=r.severity,
        )
        for r in rows
    ]
    return FarmerActivityFeedResponse(
        items=items,
        total=total,
        next_since_id=next_since_id,
    )
