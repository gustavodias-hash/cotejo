"""Result workbook: summary, items, comparison and changes."""

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import TypedDict

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from core.changes import Change, ChangeKind, Highlight
from core.comparison import Comparison
from core.i18n import format_moment, text
from core.models import Offer, OfferStatus
from core.results import ItemResult, Situation

MONEY = '"R$" #,##0.00'
PERCENTAGE = "+0.0%;-0.0%"
MAXIMUM_COLUMN_WIDTH = 60

_HEADER_FONT = Font(bold=True, color="FFFFFF")
_HEADER_FILL = PatternFill("solid", fgColor="1D4F7C")


class _Style(TypedDict):
    font: Font
    fill: PatternFill


_RED: _Style = {"font": Font(color="8E1B26"), "fill": PatternFill(bgColor="F9D7DA")}
_AMBER: _Style = {"font": Font(color="6B4300"), "fill": PatternFill(bgColor="FCE8B8")}
_GREEN: _Style = {"font": Font(color="0F5B36"), "fill": PatternFill(bgColor="CDEEDC")}

type Cell = str | int | Decimal | None

# Keys of the titles, which are written in the language in use.
ITEM_COLUMNS = (
    "column.row",
    "column.ean",
    "column.sku",
    "column.description",
    "column.status",
    "column.current_stock",
    "column.minimum_stock",
    "column.daily_usage",
    "column.reorder_point",
    "column.suggested_quantity",
    "column.supplier_stock",
    "column.best_price",
    "column.best_price_supplier",
    "column.best_lead_time",
    "column.best_lead_time_supplier",
)
COMPARISON_COLUMNS = (
    "column.row",
    "column.ean",
    "column.sku",
    "column.description",
    "column.supplier",
    "column.matched_by",
    "column.total_stock",
    "column.stock_by_warehouse",
    "column.price",
    "column.lead_time",
    "column.contact",
    "column.best_offer",
)
CHANGE_COLUMNS = (
    "column.item",
    "column.supplier",
    "column.type",
    "column.before",
    "column.now",
    "column.difference",
    "column.ratio",
    "column.highlight",
)
_STATUS_KEYS = {
    OfferStatus.NOT_FOUND: "situation.not_found",
    OfferStatus.ERROR: "situation.failed",
}


@dataclass(frozen=True)
class RunReport:
    started_at: datetime
    input_name: str
    suppliers: tuple[str, ...]
    results: tuple[ItemResult, ...]
    changes: tuple[Change, ...]
    previous_run: datetime | None = None
    interrupted: bool = False
    notice: str = ""

    @property
    def situations(self) -> Counter[Situation]:
        return Counter(result.situation for result in self.results)

    @property
    def below_minimum(self) -> int:
        return sum(result.item.below_minimum for result in self.results)


def write_workbook(report: RunReport, path: str | Path) -> Path:
    """Write the workbook and return its path.

    When the file is open in another program, a name with the time is used, so
    a scheduled run never loses its result.
    """
    workbook = Workbook()
    _write_summary(workbook.worksheets[0], report)
    _write_items(workbook.create_sheet(text("workbook.items")), report.results)
    _write_comparison(
        workbook.create_sheet(text("workbook.comparison")), report.results
    )
    _write_changes(workbook.create_sheet(text("workbook.changes")), report)

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        workbook.save(path)
    except PermissionError:
        path = path.with_name(
            f"{path.stem}_{report.started_at:%Y-%m-%d_%H-%M-%S}{path.suffix}"
        )
        workbook.save(path)
    return path


def _write_summary(sheet: Worksheet, report: RunReport) -> None:
    sheet.title = text("workbook.summary")
    situations = report.situations
    previous = report.previous_run
    batch = "summary.stopped" if report.interrupted else "summary.complete"
    out_of_stock = Situation.OUT_OF_STOCK.label
    below_minimum = text("summary.below_minimum")
    rows: list[tuple[Cell, ...]] = [
        (text("summary.run"), format_moment(report.started_at)),
        (text("summary.input"), report.input_name),
        (text("summary.suppliers"), ", ".join(report.suppliers)),
        (text("summary.batch"), text(batch)),
        (text("summary.items"), len(report.results)),
        *((situation.label, situations[situation]) for situation in Situation),
        (below_minimum, report.below_minimum),
        (
            text("summary.previous"),
            format_moment(previous) if previous else text("summary.no_previous"),
        ),
        (text("summary.changes"), len(report.changes)),
    ]
    if report.notice:
        rows.append((text("summary.notice"), report.notice))
    _write_table(sheet, ("column.information", "column.value"), rows)

    lines = {row[0].value: row[0].row for row in sheet.iter_rows(min_row=2)}
    for title, style in ((out_of_stock, _RED), (below_minimum, _AMBER)):
        line = lines[title]
        _add_rule(sheet, f"A{line}:B{line}", f"$B${line}>0", style)


def _write_items(sheet: Worksheet, results: Sequence[ItemResult]) -> None:
    rows = []
    for result in results:
        item = result.item
        best_price = result.comparison.best_price
        best_lead_time = result.comparison.best_lead_time
        suggestion = result.replenishment
        found = next((offer for offer in result.offers if offer.found), None)
        rows.append(
            (
                item.line,
                item.ean or (found.ean if found else ""),
                item.sku or (found.sku if found else ""),
                item.description or (found.description if found else ""),
                result.situation.label,
                item.current_stock,
                item.minimum_stock,
                item.daily_usage,
                suggestion.reorder_point if suggestion else None,
                suggestion.suggested_quantity if suggestion else None,
                result.supplier_stock,
                best_price.price if best_price else None,
                best_price.supplier_label if best_price else "",
                best_lead_time.lead_time_days if best_lead_time else None,
                best_lead_time.supplier_label if best_lead_time else "",
            )
        )
    _write_table(sheet, ITEM_COLUMNS, rows, {"column.best_price": MONEY})
    if not rows:
        return

    column = _column_letters(ITEM_COLUMNS)
    last = len(rows) + 1
    current, minimum = column["column.current_stock"], column["column.minimum_stock"]
    stock = column["column.supplier_stock"]
    quantity = column["column.suggested_quantity"]
    _add_rule(sheet, f"{stock}2:{stock}{last}", f'AND(${stock}2<>"",${stock}2=0)', _RED)
    _add_rule(
        sheet,
        f"{current}2:{minimum}{last}",
        f'AND(${current}2<>"",${minimum}2<>"",${current}2<${minimum}2)',
        _AMBER,
    )
    _add_rule(sheet, f"{quantity}2:{quantity}{last}", f"${quantity}2>0", _AMBER)
    for first, second in (
        ("column.best_price", "column.best_price_supplier"),
        ("column.best_lead_time", "column.best_lead_time_supplier"),
    ):
        _add_rule(
            sheet,
            f"{column[first]}2:{column[second]}{last}",
            f'${column[first]}2<>""',
            _GREEN,
        )


def _write_comparison(sheet: Worksheet, results: Sequence[ItemResult]) -> None:
    rows = []
    for result in results:
        item = result.item
        for offer in result.offers:
            rows.append(
                (
                    item.line,
                    offer.ean or item.ean,
                    offer.sku or item.sku,
                    offer.description or item.description,
                    offer.supplier_label,
                    offer.matched_by.label
                    if offer.found and offer.matched_by is not None
                    else status_text(offer),
                    offer.stock,
                    " | ".join(f"{w.name}: {w.quantity}" for w in offer.warehouses),
                    offer.price,
                    offer.lead_time_days,
                    offer.contact,
                    best_label(result.comparison, offer),
                )
            )
    _write_table(sheet, COMPARISON_COLUMNS, rows, {"column.price": MONEY})
    if not rows:
        return

    column = _column_letters(COMPARISON_COLUMNS)
    last = len(rows) + 1
    stock, best = column["column.total_stock"], column["column.best_offer"]
    price, lead_time = column["column.price"], column["column.lead_time"]
    _add_rule(sheet, f"{stock}2:{stock}{last}", f'AND(${stock}2<>"",${stock}2=0)', _RED)
    _add_rule(sheet, f"{best}2:{best}{last}", f'${best}2<>""', _GREEN)
    both = text("result.price_and_lead_time")
    for target, winner in (
        (price, text("result.price")),
        (lead_time, text("result.lead_time")),
    ):
        _add_rule(
            sheet,
            f"{target}2:{target}{last}",
            f'OR(${best}2="{winner}",${best}2="{both}")',
            _GREEN,
        )


def best_label(comparison: Comparison, offer: Offer) -> str:
    """Say in what one offer wins, also used by the table of the screen."""
    price = offer is comparison.best_price
    lead_time = offer is comparison.best_lead_time
    if price and lead_time:
        return text("result.price_and_lead_time")
    if price:
        return text("result.price")
    return text("result.lead_time") if lead_time else ""


def status_text(offer: Offer) -> str:
    """Say why a supplier has no offer, also used by the table of the screen."""
    return text(_STATUS_KEYS[offer.status])


def _write_changes(sheet: Worksheet, report: RunReport) -> None:
    rows = [
        (
            change.item,
            change.supplier_label,
            change.kind.label,
            change.before,
            change.after,
            change.difference,
            change.ratio,
            change.highlight.label,
        )
        for change in report.changes
    ]
    if not rows:
        key = "no_changes" if report.previous_run else "no_previous"
        _write_table(sheet, CHANGE_COLUMNS, [(text(f"workbook.{key}"),)])
        return

    _write_table(sheet, CHANGE_COLUMNS, rows, {"column.ratio": PERCENTAGE})
    for line, change in enumerate(report.changes, 2):
        if change.kind == ChangeKind.PRICE:
            for title in ("column.before", "column.now", "column.difference"):
                sheet.cell(line, CHANGE_COLUMNS.index(title) + 1).number_format = MONEY

    column = _column_letters(CHANGE_COLUMNS)
    highlight = column["column.highlight"]
    cells = f"{column['column.difference']}2:{highlight}{len(rows) + 1}"
    for style, highlights in (
        (_RED, (Highlight.PRICE_UP, Highlight.SOLD_OUT)),
        (_AMBER, (Highlight.STOCK_DOWN,)),
        (_GREEN, (Highlight.PRICE_DOWN, Highlight.STOCK_UP, Highlight.RESTOCKED)),
    ):
        tests = ",".join(f'${highlight}2="{item.label}"' for item in highlights)
        _add_rule(sheet, cells, f"OR({tests})", style)


def _write_table(
    sheet: Worksheet,
    columns: Sequence[str],
    rows: Sequence[Sequence[Cell]],
    formats: Mapping[str, str] | None = None,
) -> None:
    """``columns`` and ``formats`` use the keys of the titles."""
    formats = formats or {}
    titles = [text(key) for key in columns]
    for column, title in enumerate(titles, 1):
        cell = sheet.cell(1, column, title)
        cell.font = _HEADER_FONT
        cell.fill = _HEADER_FILL
        cell.alignment = Alignment(vertical="center", wrap_text=True)

    widths = [len(title) for title in titles]
    for number, row in enumerate(rows, 2):
        for column, value in enumerate(row, 1):
            if value is None or value == "":
                continue
            if isinstance(value, str):
                # Portal text is never a formula, even when it starts with "=".
                plain = ILLEGAL_CHARACTERS_RE.sub("", value)
                cell = sheet.cell(number, column, plain)
                cell.data_type = "s"
            else:
                amount = float(value) if isinstance(value, Decimal) else value
                cell = sheet.cell(number, column, amount)
            number_format = formats.get(columns[column - 1])
            if number_format:
                cell.number_format = number_format
            widths[column - 1] = max(widths[column - 1], len(str(value)))

    for column, width in enumerate(widths, 1):
        letter = get_column_letter(column)
        sheet.column_dimensions[letter].width = min(width + 4, MAXIMUM_COLUMN_WIDTH)
    sheet.freeze_panes = "A2"
    if rows:
        sheet.auto_filter.ref = f"A1:{get_column_letter(len(titles))}{len(rows) + 1}"


def _column_letters(columns: Sequence[str]) -> dict[str, str]:
    return {key: get_column_letter(i) for i, key in enumerate(columns, 1)}


def _add_rule(sheet: Worksheet, cells: str, formula: str, style: _Style) -> None:
    rule = FormulaRule(formula=[formula], **style)  # type: ignore[no-untyped-call]  # openpyxl does not type it
    sheet.conditional_formatting.add(cells, rule)
