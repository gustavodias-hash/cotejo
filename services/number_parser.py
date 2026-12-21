"""Strict reading of the numbers written on the portal pages."""

import re
from decimal import Decimal


def parse_decimal(text: str, decimal_separator: str) -> Decimal | None:
    """Read the first number of a text such as ``R$ 1.234,50``.

    A misplaced separator means the profile does not match the page, so the
    answer is None instead of a wrong price.
    """
    match = re.search(r"-?[0-9][0-9.,]*", text or "")
    if match is None:
        return None
    number = match.group().rstrip(".,")
    thousands = "." if decimal_separator == "," else ","
    grouped = rf"-?[0-9]{{1,3}}(?:{re.escape(thousands)}[0-9]{{3}})+"
    plain = r"-?[0-9]+"
    decimals = rf"(?:{re.escape(decimal_separator)}[0-9]+)?"
    if not re.fullmatch(f"(?:{grouped}|{plain}){decimals}", number):
        return None
    return Decimal(number.replace(thousands, "").replace(decimal_separator, "."))


def parse_integer(text: str, decimal_separator: str) -> int | None:
    number = parse_decimal(text, decimal_separator)
    if number is None or number < 0 or number != number.to_integral_value():
        return None
    return int(number)
