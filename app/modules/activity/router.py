from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import STAFF_ROLES, require_roles
from app.modules.activity import service
from app.modules.activity.schemas import ActivityFeedResponse, FarmerActivityFeedResponse
from app.modules.auth.models import User, UserRole

router = APIRouter(prefix="/activity", tags=["Activity Feed"])


@router.get("", response_model=ActivityFeedResponse)
def get_activity_feed(
    since_id: int | None = Query(default=None, ge=0),
    module: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    _user: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> ActivityFeedResponse:
    return service.list_activity(db, since_id=since_id, module=module, limit=limit)


@router.get("/farmer", response_model=FarmerActivityFeedResponse)
def get_farmer_activity_feed(
    since_id: int | None = Query(default=None, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(require_roles(UserRole.FARMER)),
    db: Session = Depends(get_db),
) -> FarmerActivityFeedResponse:
    return service.list_farmer_activity(db, current_user, since_id=since_id, limit=limit)
