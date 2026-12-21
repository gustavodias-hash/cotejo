"""Saved runs and the changes that each one found."""

from pathlib import Path

from PySide6.QtWidgets import QHBoxLayout, QSizePolicy, QVBoxLayout, QWidget

from core.app_state import app_state
from core.changes import ChangeKind, Highlight
from portals.supplier.processor import format_price
from services.history_service import CANCELLED, COMPLETED, FAILED, HistoryService
from ui.desktop import open_file
from ui.theme import SPACE, label, set_message
from ui.widgets.controls import action_button
from ui.widgets.data_table import Cell, Column, DataTable
from ui.widgets.page import Page, stacked

RUN_COLUMNS = (
    Column("Data", "00/00/0000 00:00", code=True),
    Column("Planilha"),
    Column(
        "Fornecedores", "Ferrajuba Suprimentos (demo), Maruvira Distribuidora (demo)"
    ),
    Column("Itens", "0.000", number=True),
    Column("Mudanças", "0.000", number=True),
    Column("Situação", "Interrompida"),
)
CHANGE_COLUMNS = (
    Column("Item"),
    Column("Fornecedor", "Maruvira Distribuidora (demo)"),
    Column("Mudança", "Ficou sem estoque"),
    Column("Antes", "R$ 0.000,00", number=True),
    Column("Agora", "R$ 0.000,00", number=True),
)
STATUS_CELLS = {
    COMPLETED: Cell("Completa"),
    CANCELLED: Cell("Interrompida", "warning"),
    FAILED: Cell("Com falha", "danger"),
}
HIGHLIGHT_TONES = {
    Highlight.PRICE_UP: "danger",
    Highlight.SOLD_OUT: "danger",
    Highlight.STOCK_DOWN: "warning",
    Highlight.PRICE_DOWN: "success",
    Highlight.STOCK_UP: "success",
    Highlight.RESTOCKED: "success",
}
NO_RUNS = (
    "Nenhum lote salvo.\nInicie um lote em Consulta para guardar o resultado aqui."
)
NO_CHANGES = "Nenhuma mudança de preço ou estoque registrada nesta execução."
NO_SELECTION = "Selecione uma execução para ver o que mudou."


def run_row(run):
    return (
        f"{run.started_at:%d/%m/%Y %H:%M}",
        run.input_name,
        ", ".join(run.suppliers),
        str(run.item_count),
        str(len(run.changes)),
        STATUS_CELLS.get(run.status, "-"),
    )


def change_row(change):
    if change.kind == ChangeKind.PRICE:
        before, after = format_price(change.before), format_price(change.after)
    else:
        before, after = str(change.before), str(change.after)
    return (
        change.item,
        change.supplier_label,
        Cell(change.highlight.value, HIGHLIGHT_TONES[change.highlight]),
        before,
        after,
    )


def _section(title, table, *widgets):
    area = QWidget()
    layout = QVBoxLayout(area)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(0)
    bar = QHBoxLayout()
    bar.setContentsMargins(SPACE["inner"], SPACE["sm"], SPACE["inner"], SPACE["sm"])
    bar.setSpacing(SPACE["md"])
    heading = label(title, "heading", wrap=False)
    heading.setMinimumHeight(30)
    bar.addWidget(heading, 0 if widgets else 1)
    for widget in widgets:
        bar.addWidget(widget)
    layout.addLayout(bar)
    layout.addWidget(table, 1)
    return area


class HistoryScreen(Page):
    def __init__(self, theme_manager, parent=None):
        super().__init__("Histórico", parent)
        self.runs = []
        self.message = label("")
        self.message.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred
        )
        self.open_button = action_button("Abrir planilha", self.open_workbook)
        self.runs_table = DataTable(
            RUN_COLUMNS, theme_manager, "Execuções salvas", NO_RUNS
        )
        self.runs_table.itemSelectionChanged.connect(self.show_selected)
        self.runs_table.doubleClicked.connect(self.open_workbook)
        self.changes_table = DataTable(
            CHANGE_COLUMNS, theme_manager, "Mudanças da execução selecionada"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(
            stacked(
                _section("Execuções", self.runs_table, self.message, self.open_button),
                _section("Mudanças desde a execução anterior", self.changes_table),
                (1, 2),
            )
        )
        self.refresh()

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
        set_message(self.message)
        self.open_button.setEnabled(run is not None and bool(run.result_path))
        changes = run.changes if run is not None else ()
        self.changes_table.set_rows(change_row(change) for change in changes)
        if run is None:
            self.changes_table.set_placeholder(NO_SELECTION if self.runs else "")
        else:
            self.changes_table.set_placeholder(NO_CHANGES)

    def open_workbook(self):
        run = self.selected_run
        if run is None or not run.result_path:
            return
        if Path(run.result_path).is_file():
            set_message(self.message)
            open_file(run.result_path)
        else:
            set_message(
                self.message, "A planilha foi movida ou apagada.", role="warning"
            )
