"""Language of the program: texts, plurals, numbers, prices and dates. No Qt here."""

from collections.abc import Mapping
from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from core.messages import en, pt_br


class Language(StrEnum):
    ENGLISH = "en"
    PORTUGUESE = "pt-BR"


_MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
_BRAZILIAN = str.maketrans(",.", ".,")
_active = Language.ENGLISH


def current_language() -> Language:
    return _active


def use_language(language: str) -> None:
    """Change the language of everything written from now on."""
    global _active
    _active = Language(language)


def language_of_system(name: str) -> Language:
    """Choose Portuguese for any Portuguese system and English for the others."""
    code = name.replace("_", "-").lower().split("-")[0]
    return Language.PORTUGUESE if code == "pt" else Language.ENGLISH


class Catalog:
    """Texts of one part of the program, with the same keys in every language."""

    def __init__(self, english: Mapping[str, str], portuguese: Mapping[str, str]):
        self.texts = {
            Language.ENGLISH: english,
            Language.PORTUGUESE: portuguese,
        }

    def __call__(self, key: str, /, **values: object) -> str:
        return self.texts[_active][key].format(**values)

    def count(self, key: str, count: int, /, **values: object) -> str:
        """Use the singular or the plural text, with the count already formatted."""
        form = "one" if count == 1 else "other"
        return self(f"{key}.{form}", count=format_number(count), **values)

    def in_every_language(self, key: str) -> tuple[str, ...]:
        """List what a text may look like in a file written in another language."""
        return tuple(texts[key] for texts in self.texts.values())


text = Catalog(en.TEXTS, pt_br.TEXTS)


def format_number(value: Decimal | float, places: int = 0) -> str:
    """Write 1234.5 as 1,234.5 in English and as 1.234,5 in Portuguese."""
    number = f"{value:,.{places}f}"
    return number if _active == Language.ENGLISH else number.translate(_BRAZILIAN)


def format_price(value: Decimal | float | None) -> str:
    """Write a price in reais, which is the currency of every supplier."""
    return "-" if value is None else f"R$ {format_number(value, 2)}"


def format_moment(moment: datetime) -> str:
    """Write a date and time without depending on the locale of the system."""
    if _active == Language.PORTUGUESE:
        return f"{moment:%d/%m/%Y %H:%M}"
    half = "AM" if moment.hour < 12 else "PM"
    month = _MONTHS[moment.month - 1]
    hour = moment.hour % 12 or 12
    return f"{month} {moment.day}, {moment.year}, {hour}:{moment:%M} {half}"
