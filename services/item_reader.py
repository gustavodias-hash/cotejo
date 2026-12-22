"""Read the items of an XLSX, XLS or ODS spreadsheet."""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from numbers import Real
from pathlib import Path
from typing import Literal

import pandas as pd

from core.gtin import normalize_ean
from core.i18n import Language, text
from core.models import Item
from core.text import comparable
from services.number_parser import parse_decimal
from services.spreadsheet_guard import (
    MAXIMUM_ROWS,
    SpreadsheetLimitError,
    check_spreadsheet,
    too_many_rows,
)

ENGINES: dict[str, Literal["openpyxl", "xlrd", "odf"]] = {
    ".xlsx": "openpyxl",
    ".xls": "xlrd",
    ".ods": "odf",
}
HEADER_SEARCH_ROWS = 20

_IDENTITY = ("ean", "sku", "description")
_QUANTITIES = ("current_stock", "minimum_stock", "daily_usage")
# Besides the names of the catalogs. Every language is always accepted, and the
# first name found is the one used.
_OTHER_NAMES = {
    Language.PORTUGUESE: {
        "ean": ("ean-13", "ean13", "gtin", "gtin-13", "codigo de barras"),
        "sku": ("codigo", "referencia"),
        "description": ("produto",),
        "current_stock": ("estoque",),
        "minimum_stock": ("minimo",),
        "daily_usage": ("consumo por dia",),
    },
    Language.ENGLISH: {
        "ean": ("barcode",),
        "sku": ("code", "reference"),
        "description": ("product", "item"),
        "current_stock": ("stock",),
        "minimum_stock": ("minimum", "min stock"),
        "daily_usage": ("usage per day",),
    },
}
# Of the numbers written as text in a column with a name in that language.
_DECIMAL_SEPARATORS = {Language.PORTUGUESE: ",", Language.ENGLISH: "."}


class ItemSheetError(Exception):
    """The spreadsheet cannot be used; the message is safe to show."""


@dataclass(frozen=True)
class ItemSheet:
    items: tuple[Item, ...]
    warnings: tuple[str, ...]


def read_items(path: str | Path) -> ItemSheet:
    frame = _read_frame(path)
    header, columns, separators = _find_header(frame)
    items = []
    warnings: list[str] = []
    # One pandas object per row would be slow in a long list.
    rows = frame[list(columns.values())].iloc[header + 1 :]
    for index, row in enumerate(rows.itertuples(index=False, name=None), header + 1):
        cells = dict(zip(columns, row))
        if all(_is_blank(value) for value in cells.values()):
            continue
        item = _read_item(index + 1, cells, separators, warnings)
        if item is not None:
            items.append(item)
    return ItemSheet(tuple(items), tuple(warnings))


def _read_frame(path: str | Path) -> pd.DataFrame:
    engine = ENGINES.get(Path(path).suffix.lower())
    if engine is None:
        raise ItemSheetError(text("sheet.wrong_type"))
    try:
        check_spreadsheet(path)
        # Objects keep numeric cells apart from text, which the EAN rules need.
        frame = pd.read_excel(
            path, header=None, dtype=object, engine=engine, nrows=MAXIMUM_ROWS + 1
        )
    except SpreadsheetLimitError as exc:
        raise ItemSheetError(str(exc)) from exc
    except FileNotFoundError as exc:
        raise ItemSheetError(text("sheet.missing")) from exc
    except Exception as exc:
        raise ItemSheetError(text("sheet.unreadable")) from exc
    if len(frame) > MAXIMUM_ROWS:
        raise ItemSheetError(too_many_rows())
    return frame


def _accepted_names(column: str) -> list[tuple[str, Language]]:
    """List each name with its language; the ones of the catalogs come first."""
    names = [
        (comparable(texts[f"column.{column}"]), language)
        for language, texts in text.texts.items()
    ]
    for language, others in _OTHER_NAMES.items():
        names += [(name, language) for name in others[column]]
    return names


def _find_header(
    frame: pd.DataFrame,
) -> tuple[int, dict[str, int], dict[str, str]]:
    """Return the row of the names, the place of each one and its separator."""
    accepted = {
        column: _accepted_names(column) for column in (*_IDENTITY, *_QUANTITIES)
    }
    for index in range(min(HEADER_SEARCH_ROWS, len(frame))):
        titles = [comparable(value) for value in frame.iloc[index]]
        columns: dict[str, int] = {}
        separators: dict[str, str] = {}
        for column, names in accepted.items():
            for name, language in names:
                if name in titles:
                    columns[column] = titles.index(name)
                    separators[column] = _DECIMAL_SEPARATORS[language]
                    break
        if any(column in columns for column in _IDENTITY):
            return index, columns, separators
    raise ItemSheetError(text("sheet.no_column"))


def _read_item(
    line: int,
    cells: Mapping[str, object],
    separators: Mapping[str, str],
    warnings: list[str],
) -> Item | None:
    ean_cell = cells.get("ean")
    ean = normalize_ean(ean_cell)
    sku = _read_text(cells.get("sku"))
    description = _read_text(cells.get("description"))
    rejected = not ean and not _is_blank(ean_cell)

    if not (ean or sku or description):
        warnings.append(text("sheet.no_identity", row=line))
        return None
    if rejected:
        warnings.append(text("sheet.invalid_ean", row=line))

    quantities = {}
    for column in _QUANTITIES:
        value = cells.get(column)
        quantities[column] = _read_quantity(value, separators.get(column))
        if quantities[column] is None and not _is_blank(value):
            name = text(f"column.{column}")
            warnings.append(text("sheet.ignored_value", row=line, column=name))
    return Item(line, ean, sku, description, ean_rejected=rejected, **quantities)


def _is_blank(value: object) -> bool:
    return value is None or bool(pd.isna(value)) or not str(value).strip()


def _read_text(value: object) -> str:
    if _is_blank(value):
        return ""
    if isinstance(value, Real):
        # Every real number of Python and of NumPy has __int__.
        whole = int(value)  # type: ignore[call-overload]  # not in the stub of Real
        if value == whole:
            return str(whole)
    return str(value).strip()


def _read_quantity(value: object, decimal_separator: str | None) -> Decimal | None:
    # A column that has a value also has a separator.
    if _is_blank(value) or isinstance(value, bool) or decimal_separator is None:
        return None
    number: Decimal | None
    if isinstance(value, Real):
        number = Decimal(str(value))
    else:
        written = str(value).strip()
        if not re.fullmatch(r"[0-9.,]+", written):
            return None
        number = parse_decimal(written, decimal_separator)
    return number if number is not None and number >= 0 else None
