"""Supplier lookup: one item typed by hand or a whole spreadsheet."""

from functools import partial

from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QHBoxLayout,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from config.profile import ProfileError
from core.app_state import app_state
from operations.lookup import BatchRequest, run_batch, run_manual
from ui.theme import CONTROL, SPACE, label, line
from ui.widgets.controls import action_button, chain_focus, show_note
from ui.widgets.file_selector import SPREADSHEETS, FileSelector, samples_directory
from ui.widgets.lookup_result import LookupResult
from ui.widgets.operation_page import OperationPage
from ui.widgets.page import SidePanel, side_by_side, stacked

NO_PROFILES = "Nenhum perfil de fornecedor. Veja como criar um em Configurações."
BATCH_SIZES = (3, 1)
ITEM_SIZES = (1, 2)


class LookupScreen(OperationPage):
    def __init__(self, theme_manager, parent=None):
        super().__init__(
            "Consulta",
            theme_manager,
            "As respostas dos portais aparecem aqui durante a consulta.",
            parent,
        )
        self.supplier_boxes = {}
        side = SidePanel()
        side.content.addWidget(label("Fornecedores", "section"))
        self.supplier_list = QWidget()
        self.supplier_layout = QVBoxLayout(self.supplier_list)
        self.supplier_layout.setContentsMargins(0, 0, 0, 0)
        self.supplier_layout.setSpacing(0)
        side.content.addWidget(self.supplier_list)
        self.supplier_note = label("")
        side.content.addWidget(self.supplier_note)
        side.content.addSpacing(SPACE["xs"])
        side.content.addWidget(line())

        caption = label("Um item", "section")
        side.content.addWidget(caption)
        search = QHBoxLayout()
        search.setSpacing(SPACE["sm"])
        self.term_entry = QLineEdit()
        self.term_entry.setMinimumHeight(CONTROL["field"])
        self.term_entry.setPlaceholderText("EAN, SKU ou descrição")
        self.term_entry.setAccessibleName("EAN, SKU ou descrição")
        self.term_entry.returnPressed.connect(self.start_manual_search)
        caption.setBuddy(self.term_entry)
        search.addWidget(self.term_entry, 1)
        self.search_button = action_button("Buscar", self.start_manual_search)
        search.addWidget(self.search_button)
        side.content.addLayout(search)
        self.term_note = label("")
        side.content.addWidget(self.term_note)
        side.content.addSpacing(SPACE["xs"])
        side.content.addWidget(line())

        side.content.addWidget(label("Uma planilha", "section"))
        self.input_selector = FileSelector(self.select_input_file)
        self.runners.append(self.input_selector.runner)
        side.content.addWidget(self.input_selector)
        side.content.addWidget(self.operation)
        side.content.addStretch()

        self.result = LookupResult(theme_manager)
        self.runner.item.connect(self.show_partial_item)
        self.areas = stacked(self.result, self.log_panel, BATCH_SIZES)
        side_by_side(self, side, self.areas)
        self._clear_notes()
        self.refresh_suppliers()

    def activate(self):
        self.refresh_suppliers()
        super().activate()

    def refresh_suppliers(self):
        """Follow the choice of the settings screen."""
        settings = app_state.settings
        for box in self.supplier_boxes.values():
            self.supplier_layout.removeWidget(box)
            box.deleteLater()
        self.supplier_boxes = {}
        selected = settings.selected_profiles()
        for name in settings.available_profiles():
            try:
                text = settings.connection(name).profile.label
            except ProfileError:
                continue
            box = QCheckBox(text)
            box.setChecked(name in selected)
            self.supplier_boxes[name] = box
            self.supplier_layout.addWidget(box)
        show_note(self.supplier_note, "" if self.supplier_boxes else NO_PROFILES)
        chain_focus(
            (
                *self.supplier_boxes.values(),
                self.term_entry,
                self.search_button,
                self.input_selector,
                self.input_selector.change_button,
                self.input_selector.remove_button,
                self.operation.execute_button,
                self.operation.stop_button,
                self.result.open_button,
                self.result.items_table,
                self.result.offers_table,
                self.log_panel.filter,
            )
        )

    def set_inputs_enabled(self, enabled):
        for widget in (
            self.supplier_list,
            self.input_selector,
            self.term_entry,
            self.search_button,
            self.operation.execute_button,
        ):
            widget.setEnabled(enabled)

    def select_input_file(self):
        if not self.can_start():
            return
        path = self.open_dialog(
            QFileDialog.getOpenFileName,
            "Escolher planilha de itens",
            samples_directory(),
            SPREADSHEETS,
        )
        if path:
            self.input_selector.set_path(path)

    def start_manual_search(self):
        if not self.can_start():
            return
        self._clear_notes()
        term = self.term_entry.text().strip()
        if not term:
            show_note(self.term_note, "Digite um EAN, um SKU ou uma descrição.")
            self.term_entry.setFocus()
            return
        connections = self._connections()
        if connections is None:
            return
        self.result.begin_item(term)
        self._share_height(ITEM_SIZES)
        job = partial(run_manual, term=term, connections=connections)
        self.launch("manual", job, "Buscando o item…", measured=False)

    def start_execution(self):
        if not self.can_start():
            return
        self._clear_notes()
        if not self.input_selector.path:
            self.input_selector.refuse("Escolha a planilha de itens.")
            self.input_selector.setFocus()
            return
        connections = self._connections()
        if connections is None:
            return
        settings = app_state.settings
        output = self.open_dialog(
            QFileDialog.getSaveFileName,
            "Salvar planilha de resultado",
            settings.result_file_path,
            "Excel (*.xlsx)",
        )
        if not output:
            return
        if not output.lower().endswith(".xlsx"):
            output += ".xlsx"
        self.result.begin_batch(self.input_selector.file_name)
        self._share_height(BATCH_SIZES)
        request = BatchRequest(
            input_file=self.input_selector.path,
            output_path=output,
            connections=connections,
            data_directory=settings.data_directory,
            notice=settings.notice,
        )
        job = partial(run_batch, request=request)
        self.launch("batch", job, "Consultando a planilha…")

    def show_partial_item(self, result):
        if not self._disposed:
            self.result.add_item(result)

    def finish_operation(self, outcome):
        super().finish_operation(outcome)
        if self.runner.kind == "manual":
            # The answer is in the table; the batch has nothing to report.
            self.operation.set_status("")
            self.term_entry.setFocus()
            self.term_entry.selectAll()
        if outcome.data is not None:
            if self.runner.kind == "manual":
                self.result.show_item(outcome.data)
            else:
                self.result.show_batch(outcome.data)
        elif outcome.status == "empty":
            self.log.info("Nenhum fornecedor tem esse item.")
            self.result.show_message(
                f"Nenhum fornecedor tem “{self.term_entry.text().strip()}”.\n"
                "Confira o código ou busque por uma parte da descrição."
            )
        elif outcome.error:
            self.result.show_message(outcome.error, "danger")
        else:
            self.result.show_message("Interrompido antes da primeira resposta.")

    def _share_height(self, sizes):
        self.areas.setSizes([size * 1000 for size in sizes])

    def _clear_notes(self):
        show_note(self.term_note)
        self.input_selector.clear_error()
        if self.supplier_boxes:
            show_note(self.supplier_note)

    def _connections(self):
        names = [name for name, box in self.supplier_boxes.items() if box.isChecked()]
        if not names:
            if self.supplier_boxes:
                show_note(self.supplier_note, "Marque ao menos um fornecedor.")
            return None
        try:
            return app_state.settings.ready_connections(names)
        except ProfileError as exc:
            show_note(self.supplier_note, f"{exc} Veja Configurações.", "error")
            return None
