from uuid import UUID

from fastapi import APIRouter, Depends, File, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import (
    ADMIN_ROLES,
    STAFF_ROLES,
    PaginationParams,
    get_current_user,
    get_pagination,
    get_strategies,
    require_roles,
)
from app.core.strategies import Strategies
from app.core.types import PaginatedResponse
from app.modules.auth.models import User, UserRole
from app.modules.jobs import service
from app.modules.jobs.schemas import (
    JobCompleteRequest,
    JobConfirmRequest,
    JobDowntimeCreate,
    JobDowntimeOut,
    JobOut,
    JobResolveRequest,
    JobStartRequest,
    JobVerificationResponse,
)

router = APIRouter(prefix="/jobs", tags=["Jobs"])


@router.get("", response_model=PaginatedResponse[JobOut])
def list_jobs(
    job_status: str | None = Query(default=None, alias="status"),
    operator_id: UUID | None = Query(default=None),
    pagination: PaginationParams = Depends(get_pagination),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[JobOut]:
    rows, total = service.list_jobs(
        db,
        current_user,
        status=job_status,
        operator_id=operator_id,
        limit=pagination.limit,
        offset=pagination.offset,
    )
    return PaginatedResponse(items=[JobOut.model_validate(r) for r in rows], total=total)


@router.get("/{job_id}", response_model=JobOut)
def get_job(
    job_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobOut:
    return JobOut.model_validate(service.get_job(db, current_user, job_id))


@router.post("/{job_id}/start", response_model=JobOut)
def start_job(
    job_id: UUID,
    payload: JobStartRequest,
    actor: User = Depends(require_roles(*STAFF_ROLES)),
    strategies: Strategies = Depends(get_strategies),
    db: Session = Depends(get_db),
) -> JobOut:
    return JobOut.model_validate(
        service.start_job(db, job_id, payload, actor, strategies=strategies)
    )


@router.post(
    "/{job_id}/downtime",
    response_model=JobDowntimeOut,
    status_code=status.HTTP_201_CREATED,
)
def add_downtime(
    job_id: UUID,
    payload: JobDowntimeCreate,
    actor: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> JobDowntimeOut:
    return JobDowntimeOut.model_validate(service.add_downtime(db, job_id, payload, actor))


@router.post("/{job_id}/photos", response_model=JobOut)
async def upload_photo(
    job_id: UUID,
    file: UploadFile = File(...),
    actor: User = Depends(require_roles(*STAFF_ROLES)),
    strategies: Strategies = Depends(get_strategies),
    db: Session = Depends(get_db),
) -> JobOut:
    content = await file.read()
    filename = file.filename or "photo.jpg"
    return JobOut.model_validate(
        service.add_job_photo(db, job_id, filename, content, actor, strategies)
    )


@router.post("/{job_id}/complete", response_model=JobOut)
def complete_job(
    job_id: UUID,
    payload: JobCompleteRequest,
    actor: User = Depends(require_roles(*STAFF_ROLES)),
    strategies: Strategies = Depends(get_strategies),
    db: Session = Depends(get_db),
) -> JobOut:
    return service.complete_job(db, job_id, payload, actor, strategies)


@router.post("/{job_id}/confirm", response_model=JobVerificationResponse)
def confirm_job(
    job_id: UUID,
    payload: JobConfirmRequest,
    actor: User = Depends(require_roles(UserRole.OWNER, UserRole.MANAGER, UserRole.FARMER)),
    strategies: Strategies = Depends(get_strategies),
    db: Session = Depends(get_db),
) -> JobVerificationResponse:
    return service.confirm_job(db, job_id, payload, actor, strategies)


@router.post("/{job_id}/resolve", response_model=JobVerificationResponse)
def resolve_job_dispute(
    job_id: UUID,
    payload: JobResolveRequest,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    strategies: Strategies = Depends(get_strategies),
    db: Session = Depends(get_db),
) -> JobVerificationResponse:
    return service.resolve_job_dispute(db, job_id, payload, actor, strategies)
