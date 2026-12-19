from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, PlainSerializer

TWO_PLACES = Decimal("0.01")


def quantize_money(value: Decimal | int | float | str) -> Decimal:
    return Decimal(str(value)).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def serialize_money(value: Decimal) -> str:
    return f"{quantize_money(value):.2f}"


Money = Annotated[
    Decimal,
    PlainSerializer(serialize_money, return_type=str, when_used="json"),
]


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class PaginatedResponse[T](BaseModel):
    items: list[T]
    total: int


def normalize_phone(phone: str) -> str:
    cleaned = "".join(ch for ch in phone.strip() if ch.isdigit() or ch == "+")
    if cleaned.startswith("0") and len(cleaned) == 11:
        cleaned = "+91" + cleaned[1:]
    elif len(cleaned) == 10 and cleaned.isdigit():
        cleaned = "+91" + cleaned
    elif cleaned.startswith("91") and len(cleaned) == 12 and cleaned.isdigit():
        cleaned = "+" + cleaned
    return cleaned
