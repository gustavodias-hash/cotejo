"""Read the items of an XLSX, XLS or ODS spreadsheet."""

import re
from dataclasses import dataclass
from decimal import Decimal
from numbers import Real
from pathlib import Path

import pandas as pd

from core.gtin import normalize_ean
from core.models import Item
from core.text import comparable
from services.number_parser import parse_decimal
from services.spreadsheet_guard import (
    MAXIMUM_ROWS,
    TOO_MANY_ROWS,
    SpreadsheetLimitError,
    check_spreadsheet,
)

ENGINES = {".xlsx": "openpyxl", ".xls": "xlrd", ".ods": "odf"}
HEADER_SEARCH_ROWS = 20

EAN = "EAN"
SKU = "SKU"
DESCRIPTION = "DESCRIÇÃO"
CURRENT_STOCK = "ESTOQUE ATUAL"
MINIMUM_STOCK = "ESTOQUE MÍNIMO"
DAILY_USAGE = "CONSUMO DIÁRIO"

_IDENTITY = (EAN, SKU, DESCRIPTION)
_QUANTITIES = {
    CURRENT_STOCK: "current_stock",
    MINIMUM_STOCK: "minimum_stock",
    DAILY_USAGE: "daily_usage",
}
_ALIASES = {
    EAN: ("ean", "ean-13", "ean13", "gtin", "gtin-13", "codigo de barras"),
    SKU: ("sku", "codigo", "referencia"),
    DESCRIPTION: ("descricao", "produto", "item"),
    CURRENT_STOCK: ("estoque atual", "estoque"),
    MINIMUM_STOCK: ("estoque minimo", "minimo"),
    DAILY_USAGE: ("consumo diario", "consumo por dia"),
}


class ItemSheetError(Exception):
    """The spreadsheet cannot be used; the message is safe to show."""


@dataclass(frozen=True)
class ItemSheet:
    items: tuple[Item, ...]
    warnings: tuple[str, ...]


def read_items(path) -> ItemSheet:
    frame = _read_frame(path)
    header, columns = _find_header(frame)
    items = []
    warnings = []
    # One pandas object per row would be slow in a long list.
    rows = frame[list(columns.values())].iloc[header + 1 :]
    for index, row in enumerate(rows.itertuples(index=False, name=None), header + 1):
        cells = dict(zip(columns, row))
        if all(_is_blank(value) for value in cells.values()):
            continue
        item = _read_item(index + 1, cells, warnings)
        if item is not None:
            items.append(item)
    return ItemSheet(tuple(items), tuple(warnings))


def _read_frame(path):
    engine = ENGINES.get(Path(path).suffix.lower())
    if engine is None:
        raise ItemSheetError("Use uma planilha XLSX, XLS ou ODS.")
    try:
        check_spreadsheet(path)
        # Objects keep numeric cells apart from text, which the EAN rules need.
        frame = pd.read_excel(
            path, header=None, dtype=object, engine=engine, nrows=MAXIMUM_ROWS + 1
        )
    except SpreadsheetLimitError as exc:
        raise ItemSheetError(str(exc)) from exc
    except FileNotFoundError as exc:
        raise ItemSheetError("A planilha de itens não foi encontrada.") from exc
    except Exception as exc:
        raise ItemSheetError("A planilha de itens não pôde ser lida.") from exc
    if len(frame) > MAXIMUM_ROWS:
        raise ItemSheetError(TOO_MANY_ROWS)
    return frame


def _find_header(frame):
    for index in range(min(HEADER_SEARCH_ROWS, len(frame))):
        titles = [comparable(value) for value in frame.iloc[index]]
        columns = {}
        for name, aliases in _ALIASES.items():
            for alias in aliases:
                if alias in titles:
                    columns[name] = titles.index(alias)
                    break
        if any(name in columns for name in _IDENTITY):
            return index, columns
    raise ItemSheetError("A planilha precisa de uma coluna EAN, SKU ou DESCRIÇÃO.")


def _read_item(line, cells, warnings):
    ean_cell = cells.get(EAN)
    ean = normalize_ean(ean_cell)
    sku = _read_text(cells.get(SKU))
    description = _read_text(cells.get(DESCRIPTION))
    rejected = not ean and not _is_blank(ean_cell)

    if not (ean or sku or description):
        warnings.append(f"Linha {line}: sem EAN válido, SKU ou descrição.")
        return None
    if rejected:
        warnings.append(
            f"Linha {line}: EAN inválido; a busca usará o SKU ou a descrição."
        )

    quantities = {}
    for name, attribute in _QUANTITIES.items():
        value = cells.get(name)
        quantities[attribute] = _read_quantity(value)
        if quantities[attribute] is None and not _is_blank(value):
            warnings.append(f"Linha {line}: valor ignorado em {name}.")
    return Item(line, ean, sku, description, ean_rejected=rejected, **quantities)


def _is_blank(value):
    return value is None or pd.isna(value) or not str(value).strip()


def _read_text(value):
    if _is_blank(value):
        return ""
    if isinstance(value, Real) and value == int(value):
        return str(int(value))
    return str(value).strip()


def _read_quantity(value):
    if _is_blank(value) or isinstance(value, bool):
        return None
    if isinstance(value, Real):
        number = Decimal(str(value))
    else:
        text = str(value).strip()
        if not re.fullmatch(r"[0-9.,]+", text):
            return None
        number = parse_decimal(text, ",")
    return number if number is not None and number >= 0 else None
