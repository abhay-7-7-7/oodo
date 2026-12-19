from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel

from app.core.types import ORMModel


class NotificationOut(ORMModel):
    id: UUID
    farmer_id: UUID | None
    user_id: UUID | None
    channel: str
    template_key: str
    language: str
    body: str
    status: str
    related_type: str | None
    related_id: UUID | None
    created_at: datetime
    updated_at: datetime


class AuditLogOut(ORMModel):
    id: UUID
    actor_id: UUID | None
    entity: str
    entity_id: str
    action: str
    before: dict[str, Any] | None
    after: dict[str, Any] | None
    reason: str | None
    at: datetime


class DailyTasksResult(BaseModel):
    day_before_job_reminders: int
    overdue_payment_reminders: int
    overdue_tool_alerts: int
    service_due_alerts: int
    agripulse_triggers_created: int = 0
