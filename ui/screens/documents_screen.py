"""Documents: download quotes or datasheets, then print or save them."""

from functools import partial
from pathlib import Path

from PySide6.QtWidgets import QFileDialog

from config.profile import DocumentKind, ProfileError
from core.app_state import app_state
from core.i18n import text
from operations.documents import run_batch
from portals.documents.processor import FolderDelivery, PrinterDelivery
from ui.language import phrase
from ui.theme import SPACE, label, line
from ui.widgets.controls import (
    chain_focus,
    combobox,
    rename_items,
    rewrite_notes,
    show_note,
)
from ui.widgets.file_selector import FileSelector, samples_directory
from ui.widgets.operation_page import OperationPage
from ui.widgets.page import SidePanel, side_by_side

PRINT = "print"
SAVE = "save"
ACTIONS = {PRINT: "documents.print", SAVE: "documents.save"}
KINDS = {
    DocumentKind.QUOTE: "documents.quote",
    DocumentKind.DATASHEET: "documents.datasheet",
}


class DocumentsScreen(OperationPage):
    title = "nav.documents"

    def __init__(self, theme_manager, parent=None):
        super().__init__(theme_manager, phrase("documents.log_placeholder"), parent)
        # Each title, the key of its text and the list that it names.
        self.fields = []
        side = SidePanel()
        self.supplier_box = combobox()
        self.kind_box = combobox()
        for kind, key in KINDS.items():
            self.kind_box.addItem(key, kind.value)
        self.supplier_note = label("")
        self._add_field(side, "documents.supplier", self.supplier_box)
        side.content.addWidget(self.supplier_note)
        self._add_field(side, "documents.document", self.kind_box)

        self.action_box = combobox()
        for action, key in ACTIONS.items():
            self.action_box.addItem(key, action)
        self.action_box.currentIndexChanged.connect(self.refresh_destination)
        self._add_field(side, "documents.output", self.action_box)
        self.destination = label("", "muted")
        side.content.addWidget(self.destination)
        side.content.addSpacing(SPACE["xs"])
        side.content.addWidget(line())

        self.spreadsheet_title = label("", "section")
        side.content.addWidget(self.spreadsheet_title)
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
        self.refresh_language()

    def refresh_language(self):
        super().refresh_language()
        for caption, key, box in self.fields:
            caption.setText(text(key))
            box.setAccessibleName(text(key))
        self.supplier_box.setPlaceholderText(text("documents.none_available"))
        rename_items(self.kind_box, [text(key) for key in KINDS.values()])
        rename_items(self.action_box, [text(key) for key in ACTIONS.values()])
        self.spreadsheet_title.setText(text("documents.spreadsheet"))
        rewrite_notes(self.supplier_note)
        self.refresh_destination()

    def _add_field(self, side, key, box):
        caption = label("", "section")
        caption.setBuddy(box)
        self.fields.append((caption, key, box))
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
        show_note(
            self.supplier_note,
            "" if self.supplier_box.count() else phrase("lookup.no_profile"),
        )

    def refresh_destination(self):
        settings = app_state.settings
        if self.action_box.currentData() == SAVE:
            hint = text("documents.folder_hint")
        elif settings.demo is not None:
            # The folder goes whole to the next line instead of breaking in it.
            hint = text("documents.demo_hint").replace(" output/", "\noutput/")
        else:
            printer = settings.preferences.printer or text("documents.default_printer")
            hint = text("documents.printer_hint", printer=printer)
        self.destination.setText(hint)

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
            text("lookup.choose_title"),
            samples_directory(),
            text("file.types"),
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
            self.input_selector.refuse(phrase("lookup.choose_file"))
            self.input_selector.setFocus()
            return
        try:
            (connection,) = app_state.settings.ready_connections([name])
        except ProfileError as exc:
            message = text("lookup.see_settings", error=exc)
            show_note(self.supplier_note, message, "error")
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
        self.launch_operation("documents", job, phrase("documents.downloading"))

    def finish_operation(self, outcome):
        super().finish_operation(outcome)
        if outcome.data is None:
            return
        delivered = phrase(
            "documents.delivered",
            delivered=outcome.data.delivered,
            total=outcome.data.total,
        )
        self.log.info(f"{delivered()}.")
        if outcome.status == "completed":
            self.set_status(delivered, "warning" if outcome.data.missing else "success")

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
            text("documents.folder_title"),
            str(settings.output_directory),
        )
        return FolderDelivery(Path(directory)) if directory else None
