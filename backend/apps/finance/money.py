"""Invoice arithmetic in one place. Decimal only, rounded half-up to cents.

    line amount   = quantity x unit price
    subtotal      = sum of line amounts
    discount      = subtotal x percent / 100, or a fixed amount (never above the subtotal)
    tax           = (subtotal - discount) x tax rate / 100
    total         = subtotal - discount + tax
    balance due   = total - amount paid (never below zero)
"""
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")
ZERO = Decimal("0.00")


def q(value) -> Decimal:
    return Decimal(str(value if value is not None else 0)).quantize(CENT, rounding=ROUND_HALF_UP)


def line_amount(quantity, unit_price) -> Decimal:
    return q(Decimal(str(quantity)) * Decimal(str(unit_price)))


@dataclass(frozen=True)
class Totals:
    subtotal: Decimal
    discount_total: Decimal
    tax_total: Decimal
    total: Decimal


def compute(items, *, discount_type="percent", discount_value=0, tax_rate=0) -> Totals:
    """items: iterable of (quantity, unit_price)."""
    subtotal = q(sum((line_amount(qty, price) for qty, price in items), ZERO))
    dv = Decimal(str(discount_value or 0))
    if dv < 0:
        raise ValueError("Discount can't be negative.")
    if discount_type == "percent":
        if dv > 100:
            raise ValueError("A percent discount can't be above 100.")
        discount = q(subtotal * dv / 100)
    else:
        discount = min(q(dv), subtotal)
    rate = Decimal(str(tax_rate or 0))
    if rate < 0 or rate > 100:
        raise ValueError("Tax rate must be between 0 and 100.")
    tax = q((subtotal - discount) * rate / 100)
    return Totals(subtotal=subtotal, discount_total=discount, tax_total=tax, total=q(subtotal - discount + tax))


def balance(total, paid) -> Decimal:
    return max(q(total) - q(paid), ZERO)
