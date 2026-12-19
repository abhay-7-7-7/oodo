from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.audit import write_audit
from app.core.exceptions import ConflictError, NotFoundError
from app.core.time_utils import today_business
from app.core.types import quantize_money
from app.modules.auth.models import User
from app.modules.fleet.models import Machine
from app.modules.money.models import Expense, Loan, LoanPayment, Subsidy
from app.modules.money.schemas import (
    ExpenseCreate,
    ExpenseUpdate,
    LoanCreate,
    LoanPayRequest,
    LoanUpdate,
    SubsidyCreate,
    SubsidyUpdate,
)


# --- Expenses ---
def list_expenses(
    db: Session,
    *,
    category: str | None = None,
    machine_id: UUID | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[Expense], int]:
    stmt = select(Expense)
    if category:
        stmt = stmt.where(Expense.category == category)
    if machine_id:
        stmt = stmt.where(Expense.machine_id == machine_id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(Expense.date.desc()).limit(limit).offset(offset)).all()
    return list(rows), total


def create_expense(db: Session, payload: ExpenseCreate, actor: User) -> Expense:
    if payload.machine_id and db.get(Machine, payload.machine_id) is None:
        raise NotFoundError("Machine not found")
    exp = Expense(
        category=payload.category,
        machine_id=payload.machine_id,
        amount=quantize_money(payload.amount),
        date=payload.date,
        note=payload.note,
    )
    db.add(exp)
    db.flush()
    write_audit(
        db,
        actor_id=actor.id,
        entity="expense",
        entity_id=exp.id,
        action="created",
        after={"category": exp.category, "amount": exp.amount},
    )
    db.commit()
    db.refresh(exp)
    return exp


def update_expense(db: Session, expense_id: UUID, payload: ExpenseUpdate, actor: User) -> Expense:
    exp = db.get(Expense, expense_id)
    if exp is None:
        raise NotFoundError("Expense not found")
    data = payload.model_dump(exclude_unset=True)
    before = {k: getattr(exp, k) for k in data}
    for k, v in data.items():
        if k == "amount" and v is not None:
            v = quantize_money(v)
        setattr(exp, k, v)
    write_audit(
        db,
        actor_id=actor.id,
        entity="expense",
        entity_id=exp.id,
        action="updated",
        before=before,
        after=data,
    )
    db.commit()
    db.refresh(exp)
    return exp


def delete_expense(db: Session, expense_id: UUID, actor: User) -> None:
    exp = db.get(Expense, expense_id)
    if exp is None:
        raise NotFoundError("Expense not found")
    write_audit(
        db,
        actor_id=actor.id,
        entity="expense",
        entity_id=exp.id,
        action="deleted",
        before={"category": exp.category, "amount": exp.amount},
    )
    db.delete(exp)
    db.commit()


# --- Loans ---
def list_loans(db: Session, limit: int = 50, offset: int = 0) -> tuple[list[Loan], int]:
    total = db.scalar(select(func.count(Loan.id))) or 0
    rows = db.scalars(
        select(Loan).order_by(Loan.created_at.desc()).limit(limit).offset(offset)
    ).all()
    return list(rows), total


def create_loan(db: Session, payload: LoanCreate, actor: User) -> Loan:
    if payload.machine_id and db.get(Machine, payload.machine_id) is None:
        raise NotFoundError("Machine not found")
    loan = Loan(
        machine_id=payload.machine_id,
        lender=payload.lender,
        principal=quantize_money(payload.principal),
        emi_amount=quantize_money(payload.emi_amount),
        due_day=payload.due_day,
        emis_remaining=payload.emis_remaining,
    )
    db.add(loan)
    db.flush()
    write_audit(
        db,
        actor_id=actor.id,
        entity="loan",
        entity_id=loan.id,
        action="created",
        after={"lender": loan.lender, "principal": loan.principal},
    )
    db.commit()
    db.refresh(loan)
    return loan


def update_loan(db: Session, loan_id: UUID, payload: LoanUpdate, actor: User) -> Loan:
    loan = db.get(Loan, loan_id)
    if loan is None:
        raise NotFoundError("Loan not found")
    data = payload.model_dump(exclude_unset=True)
    before = {k: getattr(loan, k) for k in data}
    for k, v in data.items():
        if k == "emi_amount" and v is not None:
            v = quantize_money(v)
        setattr(loan, k, v)
    write_audit(
        db,
        actor_id=actor.id,
        entity="loan",
        entity_id=loan.id,
        action="updated",
        before=before,
        after=data,
    )
    db.commit()
    db.refresh(loan)
    return loan


def pay_loan(db: Session, loan_id: UUID, payload: LoanPayRequest, actor: User) -> LoanPayment:
    loan = db.get(Loan, loan_id)
    if loan is None:
        raise NotFoundError("Loan not found")
    if loan.emis_remaining <= 0:
        raise ConflictError("No EMIs remaining on this loan", code="INVALID_STATE_TRANSITION")
    paid_on = payload.paid_on or today_business()
    amt = quantize_money(payload.amount)
    lp = LoanPayment(
        loan_id=loan.id,
        amount=amt,
        paid_on=paid_on,
        reference=payload.reference,
        note=payload.note,
    )
    db.add(lp)
    loan.emis_remaining -= 1
    db.add(
        Expense(
            category="emi",
            machine_id=loan.machine_id,
            amount=amt,
            date=paid_on,
            note=payload.note or f"EMI payment: {loan.lender}",
        )
    )
    db.flush()
    write_audit(
        db,
        actor_id=actor.id,
        entity="loan",
        entity_id=loan.id,
        action="emi_paid",
        after={"amount": amt, "emis_remaining": loan.emis_remaining},
    )
    db.commit()
    db.refresh(lp)
    return lp


# --- Subsidies ---
def list_subsidies(
    db: Session,
    *,
    status: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[Subsidy], int]:
    stmt = select(Subsidy)
    if status:
        stmt = stmt.where(Subsidy.status == status)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(Subsidy.created_at.desc()).limit(limit).offset(offset)).all()
    return list(rows), total


def create_subsidy(db: Session, payload: SubsidyCreate, actor: User) -> Subsidy:
    if db.get(Machine, payload.machine_id) is None:
        raise NotFoundError("Machine not found")
    sub = Subsidy(
        machine_id=payload.machine_id,
        scheme=payload.scheme,
        claim_pct=quantize_money(payload.claim_pct),
        eligible_amount=quantize_money(payload.eligible_amount),
        status=payload.status,
        filed_on=payload.filed_on,
        received_on=payload.received_on,
        received_amount=(
            quantize_money(payload.received_amount) if payload.received_amount is not None else None
        ),
    )
    db.add(sub)
    db.flush()
    write_audit(
        db,
        actor_id=actor.id,
        entity="subsidy",
        entity_id=sub.id,
        action="created",
        after={"machine_id": sub.machine_id, "scheme": sub.scheme, "status": sub.status},
    )
    db.commit()
    db.refresh(sub)
    return sub


def update_subsidy(db: Session, subsidy_id: UUID, payload: SubsidyUpdate, actor: User) -> Subsidy:
    sub = db.get(Subsidy, subsidy_id)
    if sub is None:
        raise NotFoundError("Subsidy not found")
    data = payload.model_dump(exclude_unset=True)
    before = {k: getattr(sub, k) for k in data}
    for k, v in data.items():
        if k == "received_amount" and v is not None:
            v = quantize_money(v)
        setattr(sub, k, v)
    write_audit(
        db,
        actor_id=actor.id,
        entity="subsidy",
        entity_id=sub.id,
        action="updated",
        before=before,
        after=data,
    )
    db.commit()
    db.refresh(sub)
    return sub


def delete_subsidy_safe_check(amt: Decimal | None) -> Decimal:
    return amt if amt is not None else Decimal("0.00")
