from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import ADMIN_ROLES, PaginationParams, get_pagination, require_roles
from app.core.types import PaginatedResponse
from app.modules.auth.models import User
from app.modules.money import service
from app.modules.money.schemas import (
    ExpenseCreate,
    ExpenseOut,
    ExpenseUpdate,
    LoanCreate,
    LoanOut,
    LoanPaymentOut,
    LoanPayRequest,
    LoanUpdate,
    SubsidyCreate,
    SubsidyOut,
    SubsidyUpdate,
)

router = APIRouter(tags=["Money & Subsidies"])


# --- Expenses ---
@router.get("/expenses", response_model=PaginatedResponse[ExpenseOut])
def list_expenses(
    category: str | None = Query(default=None),
    machine_id: UUID | None = Query(default=None),
    pagination: PaginationParams = Depends(get_pagination),
    _user: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> PaginatedResponse[ExpenseOut]:
    rows, total = service.list_expenses(
        db,
        category=category,
        machine_id=machine_id,
        limit=pagination.limit,
        offset=pagination.offset,
    )
    return PaginatedResponse(items=[ExpenseOut.model_validate(r) for r in rows], total=total)


@router.post("/expenses", response_model=ExpenseOut, status_code=status.HTTP_201_CREATED)
def create_expense(
    payload: ExpenseCreate,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> ExpenseOut:
    return ExpenseOut.model_validate(service.create_expense(db, payload, actor))


@router.patch("/expenses/{expense_id}", response_model=ExpenseOut)
def update_expense(
    expense_id: UUID,
    payload: ExpenseUpdate,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> ExpenseOut:
    return ExpenseOut.model_validate(service.update_expense(db, expense_id, payload, actor))


@router.delete("/expenses/{expense_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_expense(
    expense_id: UUID,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> Response:
    service.delete_expense(db, expense_id, actor)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Loans ---
@router.get("/loans", response_model=PaginatedResponse[LoanOut])
def list_loans(
    pagination: PaginationParams = Depends(get_pagination),
    _user: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> PaginatedResponse[LoanOut]:
    rows, total = service.list_loans(db, pagination.limit, pagination.offset)
    return PaginatedResponse(items=[LoanOut.model_validate(r) for r in rows], total=total)


@router.post("/loans", response_model=LoanOut, status_code=status.HTTP_201_CREATED)
def create_loan(
    payload: LoanCreate,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> LoanOut:
    return LoanOut.model_validate(service.create_loan(db, payload, actor))


@router.patch("/loans/{loan_id}", response_model=LoanOut)
def update_loan(
    loan_id: UUID,
    payload: LoanUpdate,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> LoanOut:
    return LoanOut.model_validate(service.update_loan(db, loan_id, payload, actor))


@router.post(
    "/loans/{loan_id}/pay", response_model=LoanPaymentOut, status_code=status.HTTP_201_CREATED
)
def pay_loan(
    loan_id: UUID,
    payload: LoanPayRequest,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> LoanPaymentOut:
    return LoanPaymentOut.model_validate(service.pay_loan(db, loan_id, payload, actor))


# --- Subsidies ---
@router.get("/subsidies", response_model=PaginatedResponse[SubsidyOut])
def list_subsidies(
    sub_status: str | None = Query(default=None, alias="status"),
    pagination: PaginationParams = Depends(get_pagination),
    _user: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> PaginatedResponse[SubsidyOut]:
    rows, total = service.list_subsidies(
        db, status=sub_status, limit=pagination.limit, offset=pagination.offset
    )
    return PaginatedResponse(items=[SubsidyOut.model_validate(r) for r in rows], total=total)


@router.post("/subsidies", response_model=SubsidyOut, status_code=status.HTTP_201_CREATED)
def create_subsidy(
    payload: SubsidyCreate,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> SubsidyOut:
    return SubsidyOut.model_validate(service.create_subsidy(db, payload, actor))


@router.patch("/subsidies/{subsidy_id}", response_model=SubsidyOut)
def update_subsidy(
    subsidy_id: UUID,
    payload: SubsidyUpdate,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> SubsidyOut:
    return SubsidyOut.model_validate(service.update_subsidy(db, subsidy_id, payload, actor))
