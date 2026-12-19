from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session


def _to_json_safe(value: Any) -> Any:
    if value is None or isinstance(value, str | int | float | bool):
        return value
    if isinstance(value, Decimal):
        return f"{value:.2f}"
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, datetime | date):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(k): _to_json_safe(v) for k, v in value.items()}
    if isinstance(value, list | tuple | set):
        return [_to_json_safe(v) for v in value]
    return str(value)


def write_audit(
    db: Session,
    *,
    actor_id: UUID | None,
    entity: str,
    entity_id: UUID | str,
    action: str,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
    reason: str | None = None,
) -> Any:
    from app.modules.notifications.models import AuditLog

    entry = AuditLog(
        actor_id=actor_id,
        entity=entity,
        entity_id=str(entity_id),
        action=action,
        before=_to_json_safe(before) if before is not None else None,
        after=_to_json_safe(after) if after is not None else None,
        reason=reason,
    )
    db.add(entry)
    db.flush()
    return entry
