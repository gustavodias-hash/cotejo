"""Documents: download quotes or datasheets, then print or save them."""

from functools import partial
from pathlib import Path

from PySide6.QtWidgets import QFileDialog

from config.profile import DocumentKind, ProfileError
from core.app_state import app_state
from core.i18n import text as catalog
from operations.documents import run_batch
from portals.documents.processor import FolderDelivery, PrinterDelivery
from ui.theme import SPACE, label, line
from ui.widgets.controls import chain_focus, combobox, show_note
from ui.widgets.file_selector import SPREADSHEETS, FileSelector, samples_directory
from ui.widgets.operation_page import OperationPage
from ui.widgets.page import SidePanel, side_by_side

PRINT = "print"
SAVE = "save"
ACTIONS = ((PRINT, "Imprimir a 1ª página"), (SAVE, "Salvar em uma pasta"))
NO_SUPPLIER = "Nenhum perfil de fornecedor. Veja como criar um em Configurações."


class DocumentsScreen(OperationPage):
    def __init__(self, theme_manager, parent=None):
        super().__init__(
            "Documentos",
            theme_manager,
            "Escolha a planilha e inicie o lote. Cada item aparece aqui com o "
            "arquivo entregue ou o motivo da falta.",
            parent,
        )
        side = SidePanel()
        self.supplier_box = combobox("Fornecedor")
        self.supplier_box.setPlaceholderText("Nenhum disponível")
        self.kind_box = combobox("Documento")
        for kind in DocumentKind:
            self.kind_box.addItem(catalog(f"documents.{kind}"), kind.value)
        self.supplier_note = label("")
        self._add_field(side, "Fornecedor", self.supplier_box)
        side.content.addWidget(self.supplier_note)
        self._add_field(side, "Documento", self.kind_box)

        self.action_box = combobox("Entrega")
        for action, text in ACTIONS:
            self.action_box.addItem(text, action)
        self.action_box.currentIndexChanged.connect(self.refresh_destination)
        self._add_field(side, "Entrega", self.action_box)
        self.destination = label("", "muted")
        side.content.addWidget(self.destination)
        side.content.addSpacing(SPACE["xs"])
        side.content.addWidget(line())

        side.content.addWidget(label("Planilha", "section"))
        self.input_selector = FileSelector(self.select_input_file)
        self.runners.append(self.input_selector.runner)
        side.content.addWidget(self.input_selector)
        side.content.addWidget(self.operation)
        side.content.addStretch()
        side_by_side(self, side, self.log_panel)

        chain_focus(
            (
                self.supplier_box,
                self.kind_box,
                self.action_box,
                self.input_selector,
                self.input_selector.change_button,
                self.input_selector.remove_button,
                self.operation.execute_button,
                self.operation.stop_button,
                self.log_panel.filter,
            )
        )
        self.refresh_suppliers()
        self.refresh_destination()

    @staticmethod
    def _add_field(side, text, box):
        caption = label(text, "section")
        caption.setBuddy(box)
        side.content.addWidget(caption)
        side.content.addWidget(box)

    def activate(self):
        self.refresh_suppliers()
        self.refresh_destination()
        super().activate()

    def refresh_suppliers(self):
        settings = app_state.settings
        current = self.supplier_box.currentData()
        self.supplier_box.clear()
        for name in settings.available_profiles():
            try:
                self.supplier_box.addItem(settings.profile(name).label, name)
            except ProfileError:
                continue
        position = self.supplier_box.findData(current)
        if self.supplier_box.count():
            self.supplier_box.setCurrentIndex(max(0, position))
        show_note(self.supplier_note, "" if self.supplier_box.count() else NO_SUPPLIER)

    def refresh_destination(self):
        settings = app_state.settings
        if self.action_box.currentData() == SAVE:
            text = "A pasta é escolhida ao iniciar o lote."
        elif settings.demo is not None:
            text = "No modo demo, a página vai para output/demo-prints/."
        else:
            printer = settings.preferences.printer or "padrão do Windows"
            text = f"Impressora: {printer}. Troque em Configurações."
        self.destination.setText(text)

    def set_inputs_enabled(self, enabled):
        for widget in (
            self.supplier_box,
            self.kind_box,
            self.input_selector,
            self.action_box,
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

    def start_execution(self):
        if not self.can_start():
            return
        name = self.supplier_box.currentData()
        if not name:
            return
        show_note(self.supplier_note)
        if not self.input_selector.path:
            self.input_selector.refuse("Escolha a planilha de itens.")
            self.input_selector.setFocus()
            return
        try:
            (connection,) = app_state.settings.ready_connections([name])
        except ProfileError as exc:
            show_note(self.supplier_note, f"{exc} Veja Configurações.", "error")
            return
        delivery = self._delivery()
        if delivery is None:
            return
        job = partial(
            run_batch,
            input_file=self.input_selector.path,
            connection=connection,
            kind=DocumentKind(self.kind_box.currentData()),
            delivery=delivery,
        )
        self.launch("documents", job, "Baixando os documentos…")

    def finish_operation(self, outcome):
        super().finish_operation(outcome)
        if outcome.data is None:
            return
        text = f"Documentos entregues: {outcome.data.delivered} de {outcome.data.total}"
        self.log.info(f"{text}.")
        if outcome.status == "completed":
            self.set_status(text, "warning" if outcome.data.missing else "success")

    def _delivery(self):
        settings = app_state.settings
        if self.action_box.currentData() == PRINT:
            if settings.demo is not None:
                return FolderDelivery(
                    settings.demo.print_directory, first_page_only=True
                )
            return PrinterDelivery(settings.preferences.printer or None)
        directory = self.open_dialog(
            QFileDialog.getExistingDirectory,
            "Escolher a pasta dos PDFs",
            str(settings.output_directory),
        )
        return FolderDelivery(Path(directory)) if directory else None
