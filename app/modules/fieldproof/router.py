import datetime as dt
from decimal import Decimal
from uuid import UUID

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
from app.modules.billing.schemas import InvoiceOut
from app.modules.fieldproof import service
from app.modules.fieldproof.schemas import (
    AdjustBillingRequest,
    AnchorOut,
    AnchorProofResponse,
    AnchorVerifyResponse,
    ChainVerifyOut,
    EvidenceCategory,
    EvidenceUploadOut,
    FieldProofJobDetailResponse,
    FieldProofSettingsUpdate,
    FieldProofStatsOut,
    JobAmendRequest,
    JobEventOut,
    JobRecordOut,
    RecordDiffResponse,
    RecordReviewRequest,
    ReviewQueueItem,
)
from app.modules.jobs.schemas import JobVerificationResponse
from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from sqlalchemy.orm import Session

router = APIRouter(prefix="/fieldproof", tags=["FieldProof"])
tamper_router = APIRouter(prefix="/dev/demo", tags=["Demo Tools"])


@router.post("/evidence", response_model=EvidenceUploadOut, status_code=status.HTTP_201_CREATED)
async def upload_evidence(
    job_id: UUID = Form(...),
    category: EvidenceCategory = Form("field_after"),
    file: UploadFile = File(...),
    lat: Decimal | None = Form(default=None),
    lng: Decimal | None = Form(default=None),
    accuracy_m: Decimal | None = Form(default=None),
    captured_at: dt.datetime | None = Form(default=None),
    client_sha256: str | None = Form(default=None),
    actor: User = Depends(require_roles(*STAFF_ROLES)),
    strategies: Strategies = Depends(get_strategies),
    db: Session = Depends(get_db),
) -> EvidenceUploadOut:
    content = await file.read()
    return service.upload_evidence(
        db,
        job_id=job_id,
        category=category,
        filename=file.filename or "evidence.jpg",
        mime=file.content_type or "application/octet-stream",
        content=content,
        actor=actor,
        strategies=strategies,
        client_sha256=client_sha256,
        gps_lat=lat,
        gps_lng=lng,
        gps_accuracy_m=accuracy_m,
        captured_at=captured_at,
    )


@router.get("/jobs/{job_id}", response_model=FieldProofJobDetailResponse)
def get_job_fieldproof(
    job_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FieldProofJobDetailResponse:
    return service.get_job_fieldproof_detail(db, current_user, job_id)


@router.get("/records/{record_id}", response_model=JobRecordOut)
def get_record(
    record_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobRecordOut:
    return JobRecordOut.model_validate(service.get_record(db, current_user, record_id))


@router.get("/jobs/{job_id}/timeline", response_model=list[JobEventOut])
def get_timeline(
    job_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[JobEventOut]:
    return [
        JobEventOut.model_validate(e) for e in service.get_job_timeline(db, current_user, job_id)
    ]


@router.get("/jobs/{job_id}/verify-chain", response_model=ChainVerifyOut)
def verify_chain(
    job_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ChainVerifyOut:
    detail = service.get_job_fieldproof_detail(db, current_user, job_id)
    return detail.chain


@router.get("/jobs/{job_id}/diff", response_model=RecordDiffResponse)
def get_diff(
    job_id: UUID,
    from_version: int = Query(alias="from"),
    to_version: int = Query(alias="to"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RecordDiffResponse:
    return service.get_record_diff(db, current_user, job_id, from_version, to_version)


@router.get("/jobs/{job_id}/evidence-pack")
def get_evidence_pack(
    job_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return service.get_evidence_pack(db, current_user, job_id)


@router.post("/jobs/{job_id}/amend", response_model=JobRecordOut)
def amend_job(
    job_id: UUID,
    payload: JobAmendRequest,
    actor: User = Depends(require_roles(UserRole.OWNER, UserRole.MANAGER, UserRole.OPERATOR)),
    strategies: Strategies = Depends(get_strategies),
    db: Session = Depends(get_db),
) -> JobRecordOut:
    return JobRecordOut.model_validate(
        service.amend_job_record(
            db, job_id=job_id, payload=payload, actor=actor, strategies=strategies
        )
    )


@router.post("/records/{record_id}/review", response_model=JobVerificationResponse)
def review_record(
    record_id: UUID,
    payload: RecordReviewRequest,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    strategies: Strategies = Depends(get_strategies),
    db: Session = Depends(get_db),
) -> JobVerificationResponse:
    return service.review_record(
        db, record_id=record_id, payload=payload, actor=actor, strategies=strategies
    )


@router.post("/jobs/{job_id}/adjust-billing", response_model=InvoiceOut)
def adjust_billing(
    job_id: UUID,
    payload: AdjustBillingRequest,
    actor: User = Depends(require_roles(UserRole.OWNER)),
    strategies: Strategies = Depends(get_strategies),
    db: Session = Depends(get_db),
) -> InvoiceOut:
    return InvoiceOut.model_validate(
        service.adjust_billing(
            db, job_id=job_id, payload=payload, actor=actor, strategies=strategies
        )
    )


@router.get("/review-queue", response_model=PaginatedResponse[ReviewQueueItem])
def review_queue(
    pagination: PaginationParams = Depends(get_pagination),
    _user: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> PaginatedResponse[ReviewQueueItem]:
    items, total = service.list_review_queue(db, limit=pagination.limit, offset=pagination.offset)
    return PaginatedResponse(items=items, total=total)


@router.get("/stats", response_model=FieldProofStatsOut)
def fieldproof_stats(
    _user: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> FieldProofStatsOut:
    return service.get_stats(db)


@router.get("/anchors", response_model=AnchorOut)
def get_anchor(
    anchor_date: dt.date = Query(alias="date"),
    _user: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> AnchorOut:
    return AnchorOut.model_validate(service.get_anchor(db, anchor_date))


@router.post("/anchors/{anchor_date}/compute", response_model=AnchorOut)
def compute_anchor(
    anchor_date: dt.date,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    strategies: Strategies = Depends(get_strategies),
    db: Session = Depends(get_db),
) -> AnchorOut:
    return AnchorOut.model_validate(service.compute_anchor(db, anchor_date, actor, strategies))


@router.get("/jobs/{job_id}/proof", response_model=AnchorProofResponse)
def get_job_proof(
    job_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AnchorProofResponse:
    service.get_job_fieldproof_detail(db, current_user, job_id)
    return service.get_job_merkle_proof(db, job_id)


@router.get("/verify-anchor", response_model=AnchorVerifyResponse)
def verify_anchor(
    anchor_date: dt.date = Query(alias="date"),
    _user: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> AnchorVerifyResponse:
    return service.verify_anchor(db, anchor_date)


@router.get("/settings")
def get_settings(
    _user: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> dict:
    return service.get_fp_settings(db)


@router.put("/settings")
def update_settings(
    payload: FieldProofSettingsUpdate,
    actor: User = Depends(require_roles(UserRole.OWNER)),
    db: Session = Depends(get_db),
) -> dict:
    return service.update_fp_settings(db, payload.values, actor)


@tamper_router.post("/tamper")
def dev_demo_tamper(
    actor: User = Depends(require_roles(UserRole.OWNER)),
    strategies: Strategies = Depends(get_strategies),
    db: Session = Depends(get_db),
) -> dict:
    return service.demo_tamper_throwaway_job(db, actor, strategies)
