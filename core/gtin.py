"""EAN-13 (GTIN-13) rules: check digit and strict normalization."""

import re
from numbers import Real

EAN_LENGTH = 13

# The shortest GTIN has eight digits, so a shorter number was never an EAN.
MINIMUM_NUMERIC_LENGTH = 8

_PLAIN = re.compile(r"[0-9]{13}(?:\.0+)?")
_GROUPED = re.compile(r"[0-9]([ -])[0-9]{6}\1[0-9]{6}")


def ean_check_digit(base: str) -> str:
    """Compute the check digit of the first twelve digits of an EAN-13."""
    total = sum(
        int(digit) * (3 if index % 2 else 1) for index, digit in enumerate(base)
    )
    return str(-total % 10)


def is_valid_ean(digits: str) -> bool:
    if not re.fullmatch(r"[0-9]{13}", digits) or len(set(digits)) == 1:
        return False
    return digits[-1] == ean_check_digit(digits[:-1])


def normalize_ean(value: object) -> str:
    """Return the thirteen digits of a valid EAN, or an empty string.

    Text must carry all thirteen digits, plain or in the printed grouping
    ``2 000000 000000``. Only a numeric cell may lack leading zeros, because a
    spreadsheet drops them; they are restored when the check digit confirms it.
    """
    if isinstance(value, bool):
        return ""
    if isinstance(value, Real):
        return _from_number(value)

    text = str(value or "").strip()
    if _PLAIN.fullmatch(text):
        digits = text.split(".", 1)[0]
    elif _GROUPED.fullmatch(text):
        digits = re.sub(r"[ -]", "", text)
    else:
        return ""
    return digits if is_valid_ean(digits) else ""


def _from_number(value: Real) -> str:
    try:
        # Every real number of Python and of NumPy has __int__.
        integer = int(value)  # type: ignore[call-overload]  # not in the stub of Real
    except OverflowError, ValueError:  # infinity and NaN
        return ""
    if integer != value or integer <= 0:
        return ""

    digits = str(integer)
    if not MINIMUM_NUMERIC_LENGTH <= len(digits) <= EAN_LENGTH:
        return ""
    digits = digits.zfill(EAN_LENGTH)
    return digits if is_valid_ean(digits) else ""
