from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class ActivityEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    at: datetime
    module: str
    actor_id: UUID | None = None
    actor_name: str | None = None
    title_en: str
    title_hi: str
    detail_en: str
    detail_hi: str
    entity_type: str | None = None
    entity_id: str | None = None
    farmer_id: UUID | None = None
    severity: str


class ActivityFeedResponse(BaseModel):
    items: list[ActivityEventOut]
    total: int
    next_since_id: int | None = None


class FarmerActivityEventOut(BaseModel):
    id: int
    at: datetime
    module: str
    title_en: str
    title_hi: str
    detail_en: str
    detail_hi: str
    entity_type: str | None = None
    entity_id: str | None = None
    severity: str


class FarmerActivityFeedResponse(BaseModel):
    items: list[FarmerActivityEventOut]
    total: int
    next_since_id: int | None = None
