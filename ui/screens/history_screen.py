"""Saved runs and the changes that each one found."""

from datetime import datetime
from pathlib import Path

from PySide6.QtWidgets import QHBoxLayout, QSizePolicy, QVBoxLayout, QWidget

from core.app_state import app_state
from core.changes import ChangeKind, Highlight
from core.i18n import format_moment, format_number, format_price, text
from services.history_service import CANCELLED, COMPLETED, FAILED, HistoryService
from ui.desktop import open_file
from ui.language import phrase
from ui.theme import SPACE, label
from ui.widgets.controls import action_button, rewrite, show_phrase
from ui.widgets.data_table import Cell, Column, DataTable
from ui.widgets.page import Page, stacked

# Key and tone of each saved status.
STATUSES = {
    COMPLETED: ("history.completed", ""),
    CANCELLED: ("history.stopped", "warning"),
    FAILED: ("history.failed", "danger"),
}


def _dates():
    # December and two digits everywhere take the most room.
    return [format_moment(datetime(2026, 12, 22, 12, 30))]


def _prices():
    return [format_price(1000)]


def _counts():
    return [format_number(1000)]


RUN_COLUMNS = (
    Column(phrase("history.date"), _dates, code=True),
    Column(phrase("history.spreadsheet")),
    Column(
        phrase("history.suppliers"),
        "Ferrajuba Suprimentos (demo), Maruvira Distribuidora (demo)",
    ),
    Column(phrase("history.items"), _counts, number=True),
    Column(phrase("history.changes"), _counts, number=True),
    Column(
        phrase("history.status"),
        lambda: [text(key) for key, _tone in STATUSES.values()],
    ),
)
CHANGE_COLUMNS = (
    Column(phrase("history.item")),
    Column(phrase("history.supplier"), "Maruvira Distribuidora (demo)"),
    Column(phrase("history.change"), lambda: [name.label for name in Highlight]),
    Column(phrase("history.before"), _prices, number=True),
    Column(phrase("history.now"), _prices, number=True),
)
HIGHLIGHT_TONES = {
    Highlight.PRICE_UP: "danger",
    Highlight.SOLD_OUT: "danger",
    Highlight.STOCK_DOWN: "warning",
    Highlight.PRICE_DOWN: "success",
    Highlight.STOCK_UP: "success",
    Highlight.RESTOCKED: "success",
}


def run_row(run):
    key, tone = STATUSES.get(run.status, (None, ""))
    return (
        format_moment(run.started_at),
        run.input_name,
        ", ".join(run.suppliers),
        format_number(run.item_count),
        format_number(len(run.changes)),
        Cell(text(key) if key else "-", tone),
    )


def change_row(change):
    if change.kind == ChangeKind.PRICE:
        before, after = format_price(change.before), format_price(change.after)
    else:
        before, after = format_number(change.before), format_number(change.after)
    return (
        change.item,
        change.supplier_label,
        Cell(change.highlight.label, HIGHLIGHT_TONES[change.highlight]),
        before,
        after,
    )


def _section(heading, table, *widgets):
    area = QWidget()
    layout = QVBoxLayout(area)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(0)
    bar = QHBoxLayout()
    bar.setContentsMargins(SPACE["inner"], SPACE["sm"], SPACE["inner"], SPACE["sm"])
    bar.setSpacing(SPACE["md"])
    heading.setMinimumHeight(30)
    bar.addWidget(heading, 0 if widgets else 1)
    for widget in widgets:
        bar.addWidget(widget)
    layout.addLayout(bar)
    layout.addWidget(table, 1)
    return area


class HistoryScreen(Page):
    title = "nav.history"

    def __init__(self, theme_manager, parent=None):
        super().__init__(parent)
        self.runs = []
        self.message = label("")
        self.message.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred
        )
        self.open_button = action_button("", self.open_workbook)
        self.runs_table = DataTable(
            RUN_COLUMNS,
            theme_manager,
            phrase("history.runs_table"),
            phrase("history.empty"),
        )
        self.runs_table.selection_changed.connect(self.show_selected)
        self.runs_table.doubleClicked.connect(self.open_workbook)
        self.changes_table = DataTable(
            CHANGE_COLUMNS, theme_manager, phrase("history.changes_table")
        )
        self.runs_title = label("", "heading", wrap=False)
        self.changes_title = label("", "heading", wrap=False)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(
            stacked(
                _section(
                    self.runs_title, self.runs_table, self.message, self.open_button
                ),
                _section(self.changes_title, self.changes_table),
                (1, 2),
            )
        )
        self.refresh()
        self.refresh_language()

    def refresh_language(self):
        super().refresh_language()
        self.runs_title.setText(text("history.runs"))
        self.changes_title.setText(text("history.since_previous"))
        self.open_button.setText(text("history.open"))
        self.runs_table.rewrite_rows(run_row(run) for run in self.runs)
        self.changes_table.rewrite_rows(change_row(c) for c in self._changes)
        rewrite(self.message)

    def activate(self):
        self.refresh()

    def refresh(self):
        self.runs = HistoryService(app_state.settings.data_directory).list_runs()
        self.runs_table.set_rows(run_row(run) for run in self.runs)
        if self.runs:
            self.runs_table.selectRow(0)
        self.show_selected()

    @property
    def selected_run(self):
        rows = self.runs_table.selectionModel().selectedRows()
        return self.runs[rows[0].row()] if rows and self.runs else None

    def show_selected(self):
        run = self.selected_run
        show_phrase(self.message)
        self.open_button.setEnabled(run is not None and bool(run.result_path))
        self._changes = run.changes if run is not None else ()
        self.changes_table.set_rows(change_row(change) for change in self._changes)
        if run is not None:
            self.changes_table.set_placeholder(phrase("history.no_changes"))
        else:
            message = phrase("history.select") if self.runs else ""
            self.changes_table.set_placeholder(message)

    def open_workbook(self):
        run = self.selected_run
        if run is None or not run.result_path:
            return
        if Path(run.result_path).is_file():
            show_phrase(self.message)
            open_file(run.result_path)
        else:
            show_phrase(self.message, phrase("history.moved"), "warning")
