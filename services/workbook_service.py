"""Result workbook: Resumo, Itens, Comparação and Mudanças."""

from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from core.changes import Change, ChangeKind, Highlight
from core.models import OfferStatus
from core.results import ItemResult, Situation

SUMMARY_SHEET = "Resumo"
ITEMS_SHEET = "Itens"
COMPARISON_SHEET = "Comparação"
CHANGES_SHEET = "Mudanças"

MONEY = '"R$" #,##0.00'
PERCENTAGE = "+0.0%;-0.0%"
MAXIMUM_COLUMN_WIDTH = 60

_HEADER_FONT = Font(bold=True, color="FFFFFF")
_HEADER_FILL = PatternFill("solid", fgColor="1D4F7C")
_RED = {"font": Font(color="8E1B26"), "fill": PatternFill(bgColor="F9D7DA")}
_AMBER = {"font": Font(color="6B4300"), "fill": PatternFill(bgColor="FCE8B8")}
_GREEN = {"font": Font(color="0F5B36"), "fill": PatternFill(bgColor="CDEEDC")}

ITEM_COLUMNS = (
    "LINHA",
    "EAN",
    "SKU",
    "DESCRIÇÃO",
    "SITUAÇÃO",
    "ESTOQUE ATUAL",
    "ESTOQUE MÍNIMO",
    "CONSUMO DIÁRIO",
    "PONTO DE PEDIDO",
    "QUANTIDADE SUGERIDA",
    "ESTOQUE NOS FORNECEDORES",
    "MELHOR PREÇO",
    "FORNECEDOR DO MELHOR PREÇO",
    "MELHOR PRAZO (DIAS)",
    "FORNECEDOR DO MELHOR PRAZO",
)
COMPARISON_COLUMNS = (
    "LINHA",
    "EAN",
    "SKU",
    "DESCRIÇÃO",
    "FORNECEDOR",
    "ENCONTRADO POR",
    "ESTOQUE TOTAL",
    "ESTOQUE POR DEPÓSITO",
    "PREÇO",
    "PRAZO (DIAS)",
    "CONTATO",
    "MELHOR OFERTA",
)
CHANGE_COLUMNS = (
    "ITEM",
    "FORNECEDOR",
    "TIPO",
    "ANTES",
    "AGORA",
    "DIFERENÇA",
    "VARIAÇÃO",
    "DESTAQUE",
)
BEST_PRICE = "Preço"
BEST_LEAD_TIME = "Prazo"
BEST_BOTH = "Preço e prazo"
STATUS_TEXTS = {
    OfferStatus.NOT_FOUND: "Não encontrado",
    OfferStatus.ERROR: "Falha na consulta",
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
    def situations(self) -> Counter:
        return Counter(result.situation for result in self.results)

    @property
    def below_minimum(self) -> int:
        return sum(result.item.below_minimum for result in self.results)


def write_workbook(report: RunReport, path) -> Path:
    """Write the workbook and return its path.

    When the file is open in another program, a name with the time is used, so
    a scheduled run never loses its result.
    """
    workbook = Workbook()
    _write_summary(workbook.active, report)
    _write_items(workbook.create_sheet(ITEMS_SHEET), report.results)
    _write_comparison(workbook.create_sheet(COMPARISON_SHEET), report.results)
    _write_changes(workbook.create_sheet(CHANGES_SHEET), report)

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


def _write_summary(sheet, report):
    sheet.title = SUMMARY_SHEET
    situations = report.situations
    previous = report.previous_run
    rows = [
        ("Execução", f"{report.started_at:%d/%m/%Y %H:%M}"),
        ("Planilha de entrada", report.input_name),
        ("Fornecedores", ", ".join(report.suppliers)),
        ("Lote", "Interrompido antes do fim" if report.interrupted else "Completo"),
        ("Itens consultados", len(report.results)),
        *((situation.value, situations[situation]) for situation in Situation),
        ("Itens abaixo do estoque mínimo", report.below_minimum),
        (
            "Execução anterior",
            f"{previous:%d/%m/%Y %H:%M}" if previous else "Nenhuma execução salva",
        ),
        ("Mudanças de preço ou estoque", len(report.changes)),
    ]
    if report.notice:
        rows.append(("Aviso", report.notice))
    _write_table(sheet, ("INFORMAÇÃO", "VALOR"), rows)

    lines = {row[0].value: row[0].row for row in sheet.iter_rows(min_row=2)}
    for title, style in (
        (Situation.OUT_OF_STOCK.value, _RED),
        ("Itens abaixo do estoque mínimo", _AMBER),
    ):
        line = lines[title]
        _add_rule(sheet, f"A{line}:B{line}", f"$B${line}>0", style)


def _write_items(sheet, results):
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
                result.situation.value,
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
    _write_table(sheet, ITEM_COLUMNS, rows, {"MELHOR PREÇO": MONEY})
    if not rows:
        return

    column = _column_letters(ITEM_COLUMNS)
    last = len(rows) + 1
    current, minimum = column["ESTOQUE ATUAL"], column["ESTOQUE MÍNIMO"]
    stock = column["ESTOQUE NOS FORNECEDORES"]
    quantity = column["QUANTIDADE SUGERIDA"]
    _add_rule(sheet, f"{stock}2:{stock}{last}", f'AND(${stock}2<>"",${stock}2=0)', _RED)
    _add_rule(
        sheet,
        f"{current}2:{minimum}{last}",
        f'AND(${current}2<>"",${minimum}2<>"",${current}2<${minimum}2)',
        _AMBER,
    )
    _add_rule(sheet, f"{quantity}2:{quantity}{last}", f"${quantity}2>0", _AMBER)
    for first, second in (
        ("MELHOR PREÇO", "FORNECEDOR DO MELHOR PREÇO"),
        ("MELHOR PRAZO (DIAS)", "FORNECEDOR DO MELHOR PRAZO"),
    ):
        _add_rule(
            sheet,
            f"{column[first]}2:{column[second]}{last}",
            f'${column[first]}2<>""',
            _GREEN,
        )


def _write_comparison(sheet, results):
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
                    offer.matched_by.value
                    if offer.found
                    else STATUS_TEXTS[offer.status],
                    offer.stock,
                    " | ".join(f"{w.name}: {w.quantity}" for w in offer.warehouses),
                    offer.price,
                    offer.lead_time_days,
                    offer.contact,
                    best_label(result.comparison, offer),
                )
            )
    _write_table(sheet, COMPARISON_COLUMNS, rows, {"PREÇO": MONEY})
    if not rows:
        return

    column = _column_letters(COMPARISON_COLUMNS)
    last = len(rows) + 1
    stock, best = column["ESTOQUE TOTAL"], column["MELHOR OFERTA"]
    price, lead_time = column["PREÇO"], column["PRAZO (DIAS)"]
    _add_rule(sheet, f"{stock}2:{stock}{last}", f'AND(${stock}2<>"",${stock}2=0)', _RED)
    _add_rule(sheet, f"{best}2:{best}{last}", f'${best}2<>""', _GREEN)
    for target, text in ((price, BEST_PRICE), (lead_time, BEST_LEAD_TIME)):
        _add_rule(
            sheet,
            f"{target}2:{target}{last}",
            f'OR(${best}2="{text}",${best}2="{BEST_BOTH}")',
            _GREEN,
        )


def best_label(comparison, offer):
    """Say in what one offer wins, also used by the table of the screen."""
    price = offer is comparison.best_price
    lead_time = offer is comparison.best_lead_time
    if price and lead_time:
        return BEST_BOTH
    return BEST_PRICE if price else BEST_LEAD_TIME if lead_time else ""


def _write_changes(sheet, report):
    rows = [
        (
            change.item,
            change.supplier_label,
            change.kind.value,
            change.before,
            change.after,
            change.difference,
            change.ratio,
            change.highlight.value,
        )
        for change in report.changes
    ]
    if not rows:
        text = (
            "Nenhuma mudança desde a execução anterior."
            if report.previous_run
            else "Não há execução anterior salva para comparar."
        )
        _write_table(sheet, CHANGE_COLUMNS, [(text,)])
        return

    _write_table(sheet, CHANGE_COLUMNS, rows, {"VARIAÇÃO": PERCENTAGE})
    for line, change in enumerate(report.changes, 2):
        if change.kind == ChangeKind.PRICE:
            for title in ("ANTES", "AGORA", "DIFERENÇA"):
                sheet.cell(line, CHANGE_COLUMNS.index(title) + 1).number_format = MONEY

    column = _column_letters(CHANGE_COLUMNS)
    highlight = column["DESTAQUE"]
    cells = f"{column['DIFERENÇA']}2:{highlight}{len(rows) + 1}"
    for style, highlights in (
        (_RED, (Highlight.PRICE_UP, Highlight.SOLD_OUT)),
        (_AMBER, (Highlight.STOCK_DOWN,)),
        (_GREEN, (Highlight.PRICE_DOWN, Highlight.STOCK_UP, Highlight.RESTOCKED)),
    ):
        tests = ",".join(f'${highlight}2="{text}"' for text in highlights)
        _add_rule(sheet, cells, f"OR({tests})", style)


def _write_table(sheet, titles, rows, formats=None):
    formats = formats or {}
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
            cell = sheet.cell(number, column)
            if isinstance(value, str):
                # Portal text is never a formula, even when it starts with "=".
                cell.value = ILLEGAL_CHARACTERS_RE.sub("", value)
                cell.data_type = "s"
            else:
                cell.value = float(value) if isinstance(value, Decimal) else value
            number_format = formats.get(titles[column - 1])
            if number_format:
                cell.number_format = number_format
            widths[column - 1] = max(widths[column - 1], len(str(value)))

    for column, width in enumerate(widths, 1):
        letter = get_column_letter(column)
        sheet.column_dimensions[letter].width = min(width + 4, MAXIMUM_COLUMN_WIDTH)
    sheet.freeze_panes = "A2"
    if rows:
        sheet.auto_filter.ref = f"A1:{get_column_letter(len(titles))}{len(rows) + 1}"


def _column_letters(titles):
    return {title: get_column_letter(i) for i, title in enumerate(titles, 1)}


def _add_rule(sheet, cells, formula, style):
    sheet.conditional_formatting.add(cells, FormulaRule(formula=[formula], **style))
