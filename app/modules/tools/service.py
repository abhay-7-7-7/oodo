from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.audit import write_audit
from app.core.config import get_settings
from app.core.exceptions import ConflictError, NotFoundError, ValidationAppError
from app.core.strategies import Strategies, build_default_strategies
from app.core.time_utils import ensure_utc, now_utc
from app.core.types import quantize_money
from app.modules.auth.models import User
from app.modules.billing.service import NO_GST_NOTE, create_invoice_record
from app.modules.fleet.models import ToolItem
from app.modules.master.models import Farmer
from app.modules.tools.models import ToolRental
from app.modules.tools.schemas import (
    ToolCheckoutRequest,
    ToolRentalOut,
    ToolReturnRequest,
    ToolReturnResponse,
)


def checkout_tool(
    db: Session,
    payload: ToolCheckoutRequest,
    actor: User,
    *,
    strategies: Strategies | None = None,
) -> ToolRental:
    settings = get_settings()
    item = db.scalar(select(ToolItem).where(ToolItem.id == payload.tool_item_id).with_for_update())
    if item is None:
        raise NotFoundError("Tool item not found")
    if item.status != "in_store":
        raise ConflictError(
            f"Tool item '{item.code}' is not available (status={item.status})",
            code="RESOURCE_CONFLICT",
        )
    if db.get(Farmer, payload.farmer_id) is None:
        raise NotFoundError("Farmer not found")

    checked_out_at = now_utc()
    due_at = ensure_utc(payload.due_at)
    if due_at <= checked_out_at:
        raise ValidationAppError("due_at must be in the future")

    deposit = quantize_money(settings.small_tool_deposit)
    rental = ToolRental(
        tool_item_id=item.id,
        farmer_id=payload.farmer_id,
        checked_out_at=checked_out_at,
        due_at=due_at,
        out_condition=payload.out_condition,
        deposit_amount=deposit,
        damage_deduction=Decimal("0.00"),
        late_days=0,
        late_fee=Decimal("0.00"),
        deposit_refunded=Decimal("0.00"),
        notes=payload.notes,
    )
    item.status = "out"
    item.condition = payload.out_condition
    db.add(rental)
    db.flush()
    write_audit(
        db,
        actor_id=actor.id,
        entity="tool_rental",
        entity_id=rental.id,
        action="checked_out",
        after={
            "tool_item_id": item.id,
            "farmer_id": payload.farmer_id,
            "deposit_amount": deposit,
            "out_condition": payload.out_condition,
        },
    )
    strat = strategies or build_default_strategies()
    strat.events.publish(
        "tool_checked_out",
        {
            "db": db,
            "module": "tools",
            "actor_id": actor.id,
            "actor_name": actor.name,
            "entity_type": "tool_rental",
            "entity_id": str(rental.id),
            "farmer_id": payload.farmer_id,
            "severity": "info",
            "title_en": f"Tool {item.code} checked out",
            "title_hi": f"औज़ार {item.code} किराए पर दिया गया",
            "detail_en": f"Deposit Rs {deposit:.2f}; due {due_at.date()}",
            "detail_hi": f"जमानत ₹{deposit:.2f}; वापसी तारीख {due_at.date()}",
        },
    )
    db.commit()
    db.refresh(rental)
    return rental


def return_tool(
    db: Session,
    rental_id: UUID,
    payload: ToolReturnRequest,
    actor: User,
    strategies: Strategies,
) -> ToolReturnResponse:
    settings = get_settings()
    rental = db.get(ToolRental, rental_id)
    if rental is None:
        raise NotFoundError("Tool rental not found")
    if rental.returned_at is not None:
        raise ConflictError(
            "Tool rental has already been returned", code="INVALID_STATE_TRANSITION"
        )

    item = db.get(ToolItem, rental.tool_item_id)
    if item is None:
        raise NotFoundError("Tool item not found")

    returned_at = ensure_utc(payload.returned_at) if payload.returned_at else now_utc()
    damage = quantize_money(payload.damage_deduction)
    if damage > rental.deposit_amount:
        raise ValidationAppError(
            f"damage_deduction ({damage:.2f}) cannot exceed deposit_amount ({rental.deposit_amount:.2f})"
        )

    # Full days past due
    if returned_at > rental.due_at:
        late_days = (returned_at - rental.due_at).days
    else:
        late_days = 0

    daily_rate = quantize_money(settings.small_tool_daily_rate)
    late_fee = quantize_money(Decimal(late_days) * daily_rate)
    refund = quantize_money(rental.deposit_amount - damage)

    rental.returned_at = returned_at
    rental.in_condition = payload.in_condition
    rental.damage_deduction = damage
    rental.late_days = late_days
    rental.late_fee = late_fee
    rental.deposit_refunded = refund
    if payload.notes is not None:
        rental.notes = f"{rental.notes}\n{payload.notes}" if rental.notes else payload.notes

    item.condition = payload.in_condition
    item.status = (
        "repair" if payload.in_condition.lower() in {"damaged", "broken", "repair"} else "in_store"
    )

    late_inv_id: UUID | None = None
    late_inv_number: str | None = None
    if late_fee > Decimal("0.00"):
        inv = create_invoice_record(
            db,
            farmer_id=rental.farmer_id,
            source_type="tool_rental",
            source_id=rental.id,
            lines=[
                (
                    f"Late fee for tool {item.code} ({late_days} day(s))",
                    Decimal(late_days),
                    "day",
                    daily_rate,
                    late_fee,
                )
            ],
            note=NO_GST_NOTE,
            actor_id=actor.id,
            strategies=strategies,
        )
        late_inv_id = inv.id
        late_inv_number = inv.number

    write_audit(
        db,
        actor_id=actor.id,
        entity="tool_rental",
        entity_id=rental.id,
        action="returned",
        after={
            "in_condition": payload.in_condition,
            "late_days": late_days,
            "late_fee": late_fee,
            "damage_deduction": damage,
            "deposit_refunded": refund,
            "late_fee_invoice_id": late_inv_id,
        },
    )
    strategies.events.publish(
        "tool_returned",
        {
            "db": db,
            "module": "tools",
            "actor_id": actor.id,
            "actor_name": actor.name,
            "entity_type": "tool_rental",
            "entity_id": str(rental.id),
            "farmer_id": rental.farmer_id,
            "severity": "warning" if late_days > 0 else "success",
            "title_en": f"Tool {item.code} returned ({payload.in_condition})",
            "title_hi": f"औज़ार {item.code} वापस जमा हुआ",
            "detail_en": f"Late {late_days}d (fee Rs {late_fee:.2f}), deposit refunded Rs {refund:.2f}",
            "detail_hi": f"विलंब {late_days} दिन (शुल्क ₹{late_fee:.2f}), जमानत वापसी ₹{refund:.2f}",
        },
    )
    db.commit()
    db.refresh(rental)
    return ToolReturnResponse(
        rental=ToolRentalOut.model_validate(rental),
        late_fee_invoice_id=late_inv_id,
        late_fee_invoice_number=late_inv_number,
    )


def list_tool_rentals(
    db: Session,
    *,
    status: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[ToolRental], int]:
    stmt = select(ToolRental)
    now = now_utc()
    if status == "out":
        stmt = stmt.where(ToolRental.returned_at.is_(None))
    elif status == "overdue":
        stmt = stmt.where(ToolRental.returned_at.is_(None), ToolRental.due_at < now)
    elif status == "returned":
        stmt = stmt.where(ToolRental.returned_at.is_not(None))

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(ToolRental.checked_out_at.desc()).limit(limit).offset(offset)
    ).all()
    return list(rows), total
