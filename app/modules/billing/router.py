from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import (
    ADMIN_ROLES,
    PaginationParams,
    get_current_user,
    get_pagination,
    get_strategies,
    require_roles,
)
from app.core.strategies import Strategies
from app.core.types import PaginatedResponse
from app.modules.auth.models import User
from app.modules.billing import service
from app.modules.billing.schemas import (
    DueGroupItem,
    FarmerPaymentAllocationResponse,
    FarmerPaymentCreate,
    InvoiceOut,
    InvoicePromiseRequest,
    InvoiceVoidRequest,
    PaymentCreate,
    PaymentOut,
    PaymentReverseRequest,
    ReminderDueItem,
)

router = APIRouter(tags=["Billing & Payments"])


@router.get("/invoices", response_model=PaginatedResponse[InvoiceOut])
def list_invoices(
    inv_status: str | None = Query(default=None, alias="status"),
    farmer_id: UUID | None = Query(default=None),
    pagination: PaginationParams = Depends(get_pagination),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[InvoiceOut]:
    rows, total = service.list_invoices(
        db,
        current_user,
        status=inv_status,
        farmer_id=farmer_id,
        limit=pagination.limit,
        offset=pagination.offset,
    )
    return PaginatedResponse(items=[InvoiceOut.model_validate(r) for r in rows], total=total)


@router.get("/invoices/{invoice_id}", response_model=InvoiceOut)
def get_invoice(
    invoice_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> InvoiceOut:
    return InvoiceOut.model_validate(service.get_invoice(db, current_user, invoice_id))


@router.post("/invoices/{invoice_id}/void", response_model=InvoiceOut)
def void_invoice(
    invoice_id: UUID,
    payload: InvoiceVoidRequest,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> InvoiceOut:
    return InvoiceOut.model_validate(service.void_invoice(db, invoice_id, payload.reason, actor))


@router.post("/invoices/{invoice_id}/promise", response_model=InvoiceOut)
def promise_invoice(
    invoice_id: UUID,
    payload: InvoicePromiseRequest,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> InvoiceOut:
    return InvoiceOut.model_validate(
        service.promise_invoice_date(db, invoice_id, payload.date, actor)
    )


@router.post("/payments", response_model=PaymentOut, status_code=status.HTTP_201_CREATED)
def create_payment(
    payload: PaymentCreate,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    strategies: Strategies = Depends(get_strategies),
    db: Session = Depends(get_db),
) -> PaymentOut:
    return PaymentOut.model_validate(service.record_payment(db, payload, actor, strategies))


@router.post("/payments/{payment_id}/reverse", response_model=PaymentOut)
def reverse_payment(
    payment_id: UUID,
    payload: PaymentReverseRequest,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> PaymentOut:
    return PaymentOut.model_validate(service.reverse_payment(db, payment_id, payload.reason, actor))


@router.post("/farmers/{farmer_id}/payments", response_model=FarmerPaymentAllocationResponse)
def allocate_farmer_payment(
    farmer_id: UUID,
    payload: FarmerPaymentCreate,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    strategies: Strategies = Depends(get_strategies),
    db: Session = Depends(get_db),
) -> FarmerPaymentAllocationResponse:
    return service.allocate_farmer_payment(db, farmer_id, payload, actor, strategies)


@router.get("/dues", response_model=list[DueGroupItem])
def get_dues(
    group_by: Literal["farmer", "village"] = Query(default="farmer"),
    _user: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> list[DueGroupItem]:
    return service.get_dues(db, group_by=group_by)


@router.get("/reminders/due", response_model=list[ReminderDueItem])
def get_reminders_due(
    _user: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> list[ReminderDueItem]:
    return service.get_reminders_due(db)
