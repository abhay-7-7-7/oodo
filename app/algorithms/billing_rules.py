"""Pure Decimal-only billing arithmetic for Dharti Agri Rentals."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

TWO_PLACES = Decimal("0.01")
ZERO = Decimal("0.00")
NO_GST_NOTE = "Machine hire for farming: no GST"


def q2(val: Decimal) -> Decimal:
    """Quantize a Decimal to 2 decimal places using ROUND_HALF_UP. Complexity: O(1)."""
    return val.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class BillingLineCalc:
    description: str
    qty: Decimal
    unit: str
    rate: Decimal
    amount: Decimal
    formula: str
    inputs: dict[str, str]


@dataclass(frozen=True)
class BillingCalculation:
    lines: list[BillingLineCalc]
    subtotal: Decimal
    tax: Decimal
    total: Decimal
    note: str
    calc_breakdown: dict[str, Any]


def compute_billing(
    *,
    service_code: str,
    service_name: str,
    billing_basis: str,
    verified_hours: Decimal,
    verified_acres: Decimal,
    rate: Decimal,
    group_rate: Decimal | None = None,
    unbillable_downtime_hours: Decimal = ZERO,
    start_meter: Decimal | None = None,
    end_meter: Decimal | None = None,
) -> BillingCalculation:
    """Compute GST-free billing lines and audit breakdown strictly in Decimal.

    Complexity: O(1) time and space.
    """
    is_group = group_rate is not None
    eff_rate = q2(group_rate if group_rate is not None else rate)
    downtime_h = q2(max(ZERO, unbillable_downtime_hours))

    if billing_basis == "hour":
        if start_meter is not None and end_meter is not None:
            meter_h = q2(max(ZERO, end_meter - start_meter))
            qty = q2(max(ZERO, meter_h - downtime_h))
            formula = f"({end_meter} - {start_meter} - {downtime_h} downtime) h × Rs {eff_rate}/h"
            inputs = {
                "service_code": service_code,
                "billing_basis": "hour",
                "start_meter": str(start_meter),
                "end_meter": str(end_meter),
                "meter_hours": str(meter_h),
                "unbillable_downtime_hours": str(downtime_h),
                "billable_hours": str(qty),
                "rate": str(eff_rate),
                "group_rate_applied": str(is_group).lower(),
            }
        else:
            qty = q2(max(ZERO, verified_hours))
            formula = f"{qty} h × Rs {eff_rate}/h"
            inputs = {
                "service_code": service_code,
                "billing_basis": "hour",
                "billable_hours": str(qty),
                "unbillable_downtime_hours": str(downtime_h),
                "rate": str(eff_rate),
                "group_rate_applied": str(is_group).lower(),
            }
        unit = "hour"
    elif billing_basis == "acre":
        qty = q2(max(ZERO, verified_acres))
        unit = "acre"
        formula = f"{qty} acres × Rs {eff_rate}/acre"
        inputs = {
            "service_code": service_code,
            "billing_basis": "acre",
            "verified_acres": str(qty),
            "rate": str(eff_rate),
            "group_rate_applied": str(is_group).lower(),
        }
    else:
        qty = Decimal("1.00")
        unit = "day"
        formula = f"1.00 day × Rs {eff_rate}/day"
        inputs = {
            "service_code": service_code,
            "billing_basis": billing_basis,
            "days": "1.00",
            "rate": str(eff_rate),
            "group_rate_applied": str(is_group).lower(),
        }

    amount = q2(qty * eff_rate)
    desc = service_name + (" (group rate)" if is_group else "")
    line = BillingLineCalc(
        description=desc,
        qty=qty,
        unit=unit,
        rate=eff_rate,
        amount=amount,
        formula=formula,
        inputs=inputs,
    )
    breakdown = {
        "basis": billing_basis,
        "formula": formula,
        "inputs": inputs,
        "tax": "0.00",
        "note": NO_GST_NOTE,
        "total": str(amount),
    }
    return BillingCalculation(
        lines=[line],
        subtotal=amount,
        tax=ZERO,
        total=amount,
        note=NO_GST_NOTE,
        calc_breakdown=breakdown,
    )
