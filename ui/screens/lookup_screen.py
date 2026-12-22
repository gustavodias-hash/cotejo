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
from core.i18n import text
from operations.lookup import BatchRequest, run_batch, run_manual
from ui.language import phrase
from ui.theme import CONTROL, SPACE, label, line
from ui.widgets.controls import action_button, chain_focus, rewrite_notes, show_note
from ui.widgets.file_selector import FileSelector, samples_directory
from ui.widgets.lookup_result import LookupResult
from ui.widgets.operation_page import OperationPage
from ui.widgets.page import SidePanel, side_by_side, stacked

BATCH_SIZES = (3, 1)
ITEM_SIZES = (1, 2)


class LookupScreen(OperationPage):
    title = "nav.lookup"

    def __init__(self, theme_manager, parent=None):
        super().__init__(theme_manager, phrase("lookup.log_placeholder"), parent)
        self.supplier_boxes = {}
        side = SidePanel()
        self.suppliers_title = label("", "section")
        side.content.addWidget(self.suppliers_title)
        self.supplier_list = QWidget()
        self.supplier_layout = QVBoxLayout(self.supplier_list)
        self.supplier_layout.setContentsMargins(0, 0, 0, 0)
        self.supplier_layout.setSpacing(0)
        side.content.addWidget(self.supplier_list)
        self.supplier_note = label("")
        side.content.addWidget(self.supplier_note)
        side.content.addSpacing(SPACE["xs"])
        side.content.addWidget(line())

        self.item_title = label("", "section")
        side.content.addWidget(self.item_title)
        search = QHBoxLayout()
        search.setSpacing(SPACE["sm"])
        self.term_entry = QLineEdit()
        self.term_entry.setMinimumHeight(CONTROL["field"])
        self.term_entry.returnPressed.connect(self.start_manual_search)
        self.item_title.setBuddy(self.term_entry)
        search.addWidget(self.term_entry, 1)
        self.search_button = action_button("", self.start_manual_search)
        search.addWidget(self.search_button)
        side.content.addLayout(search)
        self.term_note = label("")
        side.content.addWidget(self.term_note)
        side.content.addSpacing(SPACE["xs"])
        side.content.addWidget(line())

        self.spreadsheet_title = label("", "section")
        side.content.addWidget(self.spreadsheet_title)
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
        self.refresh_language()

    def refresh_language(self):
        super().refresh_language()
        self.suppliers_title.setText(text("lookup.suppliers"))
        self.item_title.setText(text("lookup.single"))
        self.spreadsheet_title.setText(text("lookup.spreadsheet"))
        self.term_entry.setPlaceholderText(text("lookup.term"))
        self.term_entry.setAccessibleName(text("lookup.term"))
        self.search_button.setText(text("lookup.search"))
        rewrite_notes(self.supplier_note, self.term_note)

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
                supplier = settings.profile(name).label
            except ProfileError:
                continue
            box = QCheckBox(supplier)
            box.setChecked(name in selected)
            self.supplier_boxes[name] = box
            self.supplier_layout.addWidget(box)
        show_note(
            self.supplier_note,
            "" if self.supplier_boxes else phrase("lookup.no_profile"),
        )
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
            text("lookup.choose_title"),
            samples_directory(),
            text("file.types"),
        )
        if path:
            self.input_selector.set_path(path)

    def start_manual_search(self):
        if not self.can_start():
            return
        self._clear_notes()
        term = self.term_entry.text().strip()
        if not term:
            show_note(self.term_note, phrase("lookup.type_term"))
            self.term_entry.setFocus()
            return
        connections = self._connections()
        if connections is None:
            return
        self.result.begin_item(term)
        self._share_height(ITEM_SIZES)
        job = partial(run_manual, term=term, connections=connections)
        self.launch_operation("manual", job, phrase("lookup.searching"), measured=False)

    def start_execution(self):
        if not self.can_start():
            return
        self._clear_notes()
        if not self.input_selector.path:
            self.input_selector.refuse(phrase("lookup.choose_file"))
            self.input_selector.setFocus()
            return
        connections = self._connections()
        if connections is None:
            return
        settings = app_state.settings
        output = self.open_dialog(
            QFileDialog.getSaveFileName,
            text("lookup.save_title"),
            settings.result_file_path,
            text("lookup.save_types"),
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
        self.launch_operation("batch", job, phrase("lookup.running"))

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
            self.log.info(text("lookup.nobody_has_it"))
            term = self.term_entry.text().strip()
            self.result.show_message(phrase("lookup.nobody_has_term", term=term))
        elif outcome.error:
            self.result.show_message(outcome.error, "danger")
        else:
            self.result.show_message(phrase("lookup.stopped_early"))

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
                show_note(self.supplier_note, phrase("lookup.choose_supplier"))
            return None
        try:
            return app_state.settings.ready_connections(names)
        except ProfileError as exc:
            message = text("lookup.see_settings", error=exc)
            show_note(self.supplier_note, message, "error")
            return None
