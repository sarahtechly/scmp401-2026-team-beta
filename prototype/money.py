import re

from errors import ApiError

_AMOUNT = re.compile(r"[0-9]+(\.[0-9]{1,2})?")   # ASCII digits only


def to_cents(value):
    """'250.50' -> 25050. Money is stored as whole cents (no float rounding errors)."""
    text = str(value).strip()
    if len(text) > 20 or not _AMOUNT.fullmatch(text):
        raise ApiError(400, "ERR_INVALID_AMOUNT", "Amount must be positive with at most 2 decimals.")
    whole, _, frac = text.partition(".")
    cents = int(whole) * 100 + int(frac.ljust(2, "0") or 0)
    if cents <= 0 or cents > 100_000_000:
        raise ApiError(400, "ERR_INVALID_AMOUNT", "Amount must be between 0.01 and 1,000,000.00.")
    return cents


def to_amount(cents):
    """25050 -> '250.50', -40000 -> '-400.00' (what the JSON responses use)."""
    sign = "-" if cents < 0 else ""
    return f"{sign}{abs(cents) // 100}.{abs(cents) % 100:02d}"
