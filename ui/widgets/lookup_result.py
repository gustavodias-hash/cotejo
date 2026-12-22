"""Result of a lookup: the offers of one item or the items of a batch."""

import re
from functools import partial
from html import escape

from PySide6.QtWidgets import QHBoxLayout, QStackedWidget, QVBoxLayout, QWidget

from core.i18n import format_moment, format_number, format_price, text
from core.results import Situation
from services.workbook_service import best_label, status_text
from ui.desktop import open_file
from ui.language import Phrase, language_manager, phrase, rewritable, written
from ui.theme import MONO_FAMILIES, SPACE, label, set_message
from ui.widgets.controls import action_button
from ui.widgets.data_table import Cell, Column, DataTable

SUPPLIER_SAMPLE = "Maruvira Distribuidora (demo)"
# Situations that need attention, with a shorter text when the table has one.
SITUATION_TONES = {
    Situation.REORDER: "warning",
    Situation.OUT_OF_STOCK: "danger",
    Situation.NOT_FOUND: "danger",
    Situation.FAILED: "danger",
}
MONO_TEXT = re.compile(
    # A date in English, such as Dec 22, 2026, 2:05 PM.
    r"[A-Z][a-z]{2} \d{1,2}, \d{4}, \d{1,2}:\d{2} [AP]M"
    r"|\d+(?:[.,/:]\d+)*"
)


def format_days(days):
    return "-" if days is None else text.count("count.days", days)


def situation_label(situation):
    if situation == Situation.OUT_OF_STOCK:
        return text("situation.out_of_stock_short")
    return situation.label


def _days():
    return (format_days(1), format_days(99))


def _best():
    keys = ("result.price", "result.lead_time", "result.price_and_lead_time")
    return [text(key) for key in keys]


OFFER_COLUMNS = (
    Column(phrase("result.supplier"), SUPPLIER_SAMPLE),
    Column(phrase("result.price"), lambda: [format_price(1000)], number=True),
    Column(phrase("result.lead_time"), _days, number=True),
    Column(phrase("result.best_on"), _best),
    Column(phrase("result.stock"), lambda: [format_number(10_000)], number=True),
    Column(phrase("result.by_warehouse")),
    Column(phrase("result.contact"), "vendas@ferrajuba.example"),
)
ITEM_COLUMNS = (
    Column(phrase("result.item")),
    Column("EAN", "0" * 13, code=True),
    Column(phrase("result.status"), lambda: map(situation_label, Situation)),
    Column(phrase("result.suggestion"), lambda: [format_number(1000)], number=True),
    Column(phrase("result.best_price"), lambda: [format_price(100)], number=True),
    Column(phrase("result.supplier"), SUPPLIER_SAMPLE),
    Column(phrase("result.best_lead_time"), _days, number=True),
)


def with_mono_numbers(message):
    """Return HTML with the numbers and dates in the monospaced font."""
    families = ", ".join(f"'{family}'" for family in MONO_FAMILIES)
    return MONO_TEXT.sub(
        lambda match: f'<span style="font-family: {families}">{match[0]}</span>',
        escape(message),
    )


def offer_row(result, offer):
    if not offer.found:
        reason = Cell(status_text(offer), "danger")
        return (offer.supplier_label, "-", "-", reason, "-", "-", "-")
    stock = "-" if offer.stock is None else format_number(offer.stock)
    warehouses = (f"{w.name}: {format_number(w.quantity)}" for w in offer.warehouses)
    return (
        offer.supplier_label,
        format_price(offer.price),
        format_days(offer.lead_time_days),
        Cell(best_label(result.comparison, offer) or "-", "success"),
        Cell(stock, "" if offer.in_stock else "danger"),
        ", ".join(warehouses) or "-",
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
        Cell(
            situation_label(result.situation),
            SITUATION_TONES.get(result.situation, ""),
        ),
        format_number(suggestion.suggested_quantity) if needed else "-",
        format_price(best_price.price) if best_price else "-",
        best_price.supplier_label if best_price else "-",
        format_days(best_lead_time.lead_time_days) if best_lead_time else "-",
    )


def summarize(report):
    """One line with what matters in the batch."""
    situations = report.situations
    counts = (
        ("result.to_reorder", situations[Situation.REORDER]),
        ("result.below_minimum", report.below_minimum),
        ("result.out_of_stock", situations[Situation.OUT_OF_STOCK]),
    )
    parts = [text.count("count.items", len(report.results))]
    parts += [text(key, count=format_number(count)) for key, count in counts]
    if report.previous_run:
        date = format_moment(report.previous_run)
        parts.append(text.count("result.changes", len(report.changes), date=date))
    if report.interrupted:
        parts.insert(0, text("result.partial"))
    return "  ·  ".join(parts)


def identify(offer):
    return text(
        "result.identity",
        ean=offer.ean or "-",
        sku=offer.sku or "-",
        matched_by=offer.matched_by.label,
    )


class LookupResult(QWidget):
    """The results stay here, so a change of language writes them again."""

    def __init__(self, theme_manager, parent=None):
        super().__init__(parent)
        self.path = None
        self._results = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        heading = QHBoxLayout()
        heading.setContentsMargins(
            SPACE["inner"], SPACE["sm"], SPACE["inner"], SPACE["sm"]
        )
        heading.setSpacing(SPACE["md"])
        self.title = label("", "heading", wrap=False)
        heading.addWidget(self.title)
        self.summary = label("", "neutral")
        self.summary.setMinimumHeight(30)
        heading.addWidget(self.summary, 1)
        self.open_button = action_button("", self.open_workbook)
        heading.addWidget(self.open_button)
        layout.addLayout(heading)

        self.items_table = DataTable(
            ITEM_COLUMNS, theme_manager, phrase("result.batch_table")
        )
        self.offers_table = DataTable(
            OFFER_COLUMNS, theme_manager, phrase("result.offers_table")
        )
        self.tables = QStackedWidget()
        self.tables.addWidget(self.items_table)
        self.tables.addWidget(self.offers_table)
        layout.addWidget(self.tables, 1)
        self._reset(self.items_table, phrase("result.empty"))
        language_manager.changed.connect(self.refresh_language)
        self.refresh_language()

    def refresh_language(self):
        self.open_button.setText(text("result.open"))
        self.title.setText(written(self._title))
        self._summarize(rewritable(self._summary), self._summary_role)
        table = self._current_table
        table.rewrite_rows(self._rows())
        if not table.row_count and not table.placeholder:
            table.set_placeholder(phrase("result.empty"))

    @property
    def shows_batch(self):
        return self.tables.currentWidget() is self.items_table

    @property
    def _current_table(self) -> DataTable:
        return self.items_table if self.shows_batch else self.offers_table

    def begin_item(self, term):
        self._reset(self.offers_table, phrase("result.searching", term=term))

    def begin_batch(self, name):
        self._reset(self.items_table, phrase("result.signing_in"))
        # The name of the file is the same in every language.
        self._summarize(lambda: name)

    def add_item(self, result):
        """Show an item as soon as every supplier answers."""
        if self.shows_batch:
            self._results.append(result)
            self.items_table.append_row(item_row(result))

    def show_item(self, result):
        found = next(offer for offer in result.offers if offer.found)
        self._results = [result]
        self._title = found.description or result.item.title
        self.title.setText(self._title)
        self._summarize(partial(identify, found))
        self.offers_table.set_rows(self._rows())

    def show_batch(self, data):
        self.path = data.path
        self._results = list(data.report.results)
        self._summarize(partial(summarize, data.report))
        self.items_table.set_rows(self._rows())
        self.items_table.scrollToTop()
        self.open_button.setToolTip(data.path.name)
        self.open_button.show()

    def show_message(self, message: Phrase, tone="text_secondary"):
        """Explain why there is no result; items already shown stay."""
        table = self._current_table
        table.set_placeholder(message, tone)
        if table.row_count:
            self._summarize(message, "error" if tone == "danger" else "neutral")

    def open_workbook(self):
        if self.path is not None:
            open_file(self.path)

    def _rows(self):
        if self.shows_batch:
            return [item_row(result) for result in self._results]
        return [
            offer_row(result, offer)
            for result in self._results
            for offer in result.offers
        ]

    def _reset(self, table, placeholder):
        self.path = None
        self._results = []
        self.open_button.hide()
        self._title = phrase("result.title")
        self.title.setText(written(self._title))
        self._summarize("")
        table.set_rows(())
        table.set_placeholder(placeholder)
        self.tables.setCurrentWidget(table)

    def _summarize(self, message: Phrase, role="neutral"):
        self._summary = message
        self._summary_role = role
        shown = written(message)
        set_message(self.summary, with_mono_numbers(shown), role)
        self.summary.setAccessibleName(shown)
