"""Money as whole paise and GST rates as hundredths of a percent, so sums are always exact."""

import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

_NUMBER = re.compile(r"\d+(\.\d+)?|\.\d+")


def _to_decimal(text: str) -> Decimal | None:
    """Read a printed number such as "₹1,23,456.00", "1,900/-" or "(50.00)"."""
    cleaned = text.strip()
    negative = cleaned.startswith("(") and cleaned.endswith(")")
    cleaned = re.sub(r"(?i)rs\.?|inr|₹|%|/-|[,\s()]", "", cleaned)
    if cleaned.startswith(("-", "\u2212")):
        negative, cleaned = True, cleaned[1:]
    elif cleaned.startswith("+"):
        cleaned = cleaned[1:]
    if not _NUMBER.fullmatch(cleaned):
        return None
    try:
        value = Decimal(cleaned)
    except InvalidOperation:
        return None
    return -value if negative else value


def round_half_up(value: Decimal) -> int:
    return int(value.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def to_paise(text: str | None) -> int | None:
    """ "1,234.50" -> 123450. Returns None when the text is not an amount."""
    value = _to_decimal(text) if text else None
    return None if value is None else round_half_up(value * 100)


def to_rate(text: str | None) -> int | None:
    """ "18%" -> 1800 and "0.25" -> 25."""
    return to_paise(text)


def to_quantity(text: str | None) -> str | None:
    """Quantities can be fractions (2.5 kg), so they are kept as exact decimal text."""
    # "12 Nos" and "2.5 kg" are common, so ignore a unit written after the number.
    value = _to_decimal(re.sub(r"[A-Za-z.]*\s*$", "", text.strip())) if text else None
    return None if value is None else format(value.normalize(), "f")


def format_inr(paise: int) -> str:
    """12345600 -> "₹1,23,456.00" (Indian grouping: last three digits, then pairs)."""
    rupees, rest = divmod(abs(paise), 100)
    digits = str(rupees)
    head, tail = digits[:-3], digits[-3:]
    if head:
        head = re.sub(r"(?<=\d)(?=(\d\d)+$)", ",", head) + ","
    return f"{'-' if paise < 0 else ''}₹{head}{tail}.{rest:02d}"


def format_rate(rate: int) -> str:
    """1800 -> "18%" and 25 -> "0.25%"."""
    return f"{format((Decimal(rate) / 100).normalize(), 'f')}%"
