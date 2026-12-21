"""Result of a lookup: the offers of one item or the items of a batch."""

import re
from html import escape

from PySide6.QtWidgets import QHBoxLayout, QStackedWidget, QVBoxLayout, QWidget

from core.results import Situation
from portals.supplier.processor import format_price
from services.workbook_service import STATUS_TEXTS, best_label
from ui.desktop import open_file
from ui.theme import MONO_FAMILIES, SPACE, label, set_message
from ui.widgets.controls import action_button
from ui.widgets.data_table import Cell, Column, DataTable

SUPPLIER_SAMPLE = "Maruvira Distribuidora (demo)"
OFFER_COLUMNS = (
    Column("Fornecedor", SUPPLIER_SAMPLE),
    Column("Preço", "R$ 0.000,00", number=True),
    Column("Prazo", "00 dias", number=True),
    Column("Melhor em", "Preço e prazo"),
    Column("Estoque", "00.000", number=True),
    Column("Por depósito"),
    Column("Contato", "vendas@ferrajuba.example"),
)
ITEM_COLUMNS = (
    Column("Item"),
    Column("EAN", "0" * 13, code=True),
    Column("Situação", "Estoque suficiente"),
    Column("Sugestão", "0.000", number=True),
    Column("Melhor preço", "R$ 000,00", number=True),
    Column("Fornecedor", SUPPLIER_SAMPLE),
    Column("Melhor prazo", "00 dias", number=True),
)
SITUATION_CELLS = {
    Situation.REORDER: Cell("Repor", "warning"),
    Situation.OUT_OF_STOCK: Cell("Sem estoque", "danger"),
    Situation.NOT_FOUND: Cell("Não encontrado", "danger"),
    Situation.FAILED: Cell("Falha na consulta", "danger"),
}
EMPTY = (
    "Nenhuma consulta nesta sessão.\n"
    "Busque um item ou escolha uma planilha para comparar os fornecedores."
)


def format_days(days):
    if days is None:
        return "-"
    return "1 dia" if days == 1 else f"{days} dias"


def with_mono_numbers(text):
    """Return HTML with the numbers and dates in the monospaced font."""
    families = ", ".join(f"'{family}'" for family in MONO_FAMILIES)
    return re.sub(
        r"\d[\d/:]*",
        lambda match: f'<span style="font-family: {families}">{match[0]}</span>',
        escape(text),
    )


def offer_row(result, offer):
    if not offer.found:
        text = Cell(STATUS_TEXTS[offer.status], "danger")
        return (offer.supplier_label, "-", "-", text, "-", "-", "-")
    stock = "-" if offer.stock is None else str(offer.stock)
    return (
        offer.supplier_label,
        format_price(offer.price),
        format_days(offer.lead_time_days),
        Cell(best_label(result.comparison, offer) or "-", "success"),
        Cell(stock, "" if offer.in_stock else "danger"),
        ", ".join(f"{w.name}: {w.quantity}" for w in offer.warehouses) or "-",
        offer.contact or "-",
    )


def item_row(result):
    best_price = result.comparison.best_price
    best_lead_time = result.comparison.best_lead_time
    suggestion = result.replenishment
    needed = suggestion is not None and suggestion.needed
    found = next((offer for offer in result.offers if offer.found), None)
    return (
        result.item.title,
        result.item.ean or (found.ean if found else "") or "-",
        SITUATION_CELLS.get(result.situation, result.situation.value),
        str(suggestion.suggested_quantity) if needed else "-",
        format_price(best_price.price) if best_price else "-",
        best_price.supplier_label if best_price else "-",
        format_days(best_lead_time.lead_time_days) if best_lead_time else "-",
    )


def summarize(report):
    """One line with what matters in the batch."""
    situations = report.situations
    count = len(report.results)
    changes = len(report.changes)
    parts = [
        "1 item" if count == 1 else f"{count} itens",
        f"{situations[Situation.REORDER]} para repor",
        f"{report.below_minimum} abaixo do mínimo",
        f"{situations[Situation.OUT_OF_STOCK]} sem estoque",
    ]
    if report.previous_run:
        noun = "mudança" if changes == 1 else "mudanças"
        parts.append(f"{changes} {noun} desde {report.previous_run:%d/%m/%Y %H:%M}")
    if report.interrupted:
        parts.insert(0, "Parcial")
    return "  ·  ".join(parts)


class LookupResult(QWidget):
    def __init__(self, theme_manager, parent=None):
        super().__init__(parent)
        self.path = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        heading = QHBoxLayout()
        heading.setContentsMargins(
            SPACE["inner"], SPACE["sm"], SPACE["inner"], SPACE["sm"]
        )
        heading.setSpacing(SPACE["md"])
        self.title = label("Resultado", "heading", wrap=False)
        heading.addWidget(self.title)
        self.summary = label("", "neutral")
        self.summary.setMinimumHeight(30)
        heading.addWidget(self.summary, 1)
        self.open_button = action_button("Abrir planilha", self.open_workbook)
        heading.addWidget(self.open_button)
        layout.addLayout(heading)

        self.items_table = DataTable(ITEM_COLUMNS, theme_manager, "Itens do lote")
        self.offers_table = DataTable(
            OFFER_COLUMNS, theme_manager, "Ofertas dos fornecedores"
        )
        self.tables = QStackedWidget()
        self.tables.addWidget(self.items_table)
        self.tables.addWidget(self.offers_table)
        layout.addWidget(self.tables, 1)
        self._reset(self.items_table, "Resultado", EMPTY)

    @property
    def shows_batch(self):
        return self.tables.currentWidget() is self.items_table

    def begin_item(self, term):
        self._reset(self.offers_table, "Resultado", f"Buscando “{term}”…")

    def begin_batch(self, name):
        self._reset(self.items_table, "Resultado", "Conferindo o acesso aos portais…")
        self._summarize(name)

    def add_item(self, result):
        """Show an item as soon as every supplier answers."""
        if self.shows_batch:
            self.items_table.append_row(item_row(result))
            self.items_table.scrollToBottom()

    def show_item(self, result):
        found = next(offer for offer in result.offers if offer.found)
        self.title.setText(found.description or result.item.title)
        self._summarize(
            f"EAN {found.ean or '-'}  ·  SKU {found.sku or '-'}  ·  "
            f"encontrado por {found.matched_by.value}"
        )
        self.offers_table.set_rows(offer_row(result, o) for o in result.offers)

    def show_batch(self, data):
        self.path = data.path
        self._summarize(summarize(data.report))
        self.items_table.set_rows(item_row(result) for result in data.report.results)
        self.items_table.scrollToTop()
        self.open_button.setToolTip(data.path.name)
        self.open_button.show()

    def show_message(self, text, tone="text_secondary"):
        """Explain why there is no result; items already shown stay."""
        table = self.tables.currentWidget()
        table.set_placeholder(text, tone)
        if table.rowCount():
            role = "error" if tone == "danger" else "neutral"
            set_message(self.summary, escape(text), role)

    def open_workbook(self):
        if self.path is not None:
            open_file(self.path)

    def _reset(self, table, title, placeholder):
        self.path = None
        self.open_button.hide()
        self.title.setText(title)
        self._summarize("")
        table.set_rows(())
        table.set_placeholder(placeholder)
        self.tables.setCurrentWidget(table)

    def _summarize(self, text):
        set_message(self.summary, with_mono_numbers(text))
        self.summary.setAccessibleName(text)
