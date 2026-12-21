"""Screens working against both simulated portals, offscreen."""

import os
import shutil
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

import keyring
from keyring.backends.null import Keyring as NullKeyring
from openpyxl import load_workbook
from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLineEdit

from config.profile import PROFILES_DIRECTORY
from config.settings import ApplicationSettings
from core.app_state import app_state
from demo import spreadsheets
from demo.dataset import PRODUCTS, SUPPLIER_A, SUPPLIER_B
from demo.runtime import start_demo
from operations.context import Outcome
from operations.documents import DocumentsResult
from services.history_service import CANCELLED, HistoryService
from tests.qt_support import TIMEOUT_SECONDS, flush_deleted_widgets, wait_until
from tests.support import NetworkGuardMixin, use_fake_vault
from ui.application import MainWindow
from ui.operation_runner import OperationRunner
from ui.theme import LIGHT_COLORS, ThemeManager
from ui.widgets.operation_panel import OperationPanel

SAMPLES = spreadsheets.SAMPLES_DIRECTORY


class ScreenTestCase(NetworkGuardMixin, unittest.TestCase):
    demo = True

    def setUp(self):
        super().setUp()
        temporary = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.settings = ApplicationSettings()
        self.settings.use_data_directory(self.directory)
        replacement = patch.object(app_state, "settings", self.settings)
        replacement.start()
        self.addCleanup(replacement.stop)
        if self.demo:
            self.portals = start_demo(self.settings, self.directory, latency=0)
            self.addCleanup(self.portals.stop)

        # No test may open a file, a dialog or a printer of this computer.
        self.opened = []
        for target, function in (
            ("ui.screens.history_screen.open_file", self.opened.append),
            ("ui.widgets.lookup_result.open_file", self.opened.append),
            ("operations.documents.list_printers", lambda: ["Sintética"]),
            ("operations.documents.get_default_printer", lambda: "Sintética"),
            ("operations.documents.printing_supported", lambda: True),
        ):
            change = patch(target, function)
            change.start()
            self.addCleanup(change.stop)

        self.qt_app = QApplication.instance() or QApplication([])
        theme = QSettings(str(self.directory / "theme.ini"), QSettings.Format.IniFormat)
        self.theme_manager = ThemeManager(self.qt_app, theme)
        self.window = MainWindow(self.theme_manager)
        self.window.show()
        self.addCleanup(self.close_window)

    def close_window(self):
        self.window.close()
        wait_until(lambda: self.window._can_close)
        wait_until(lambda: not self.window.isVisible())
        self.window.deleteLater()
        self.theme_manager.deleteLater()
        flush_deleted_widgets()

    def open_page(self, page):
        self.window.navigate(page)
        wait_until(lambda: self.window.active_page == page)
        screen = self.window.pages[page]
        if hasattr(screen, "runner"):
            wait_until(lambda: not screen.runner.busy)
        return screen

    def choose(self, method, answer):
        """Answer a file dialog without opening it."""
        change = patch(f"PySide6.QtWidgets.QFileDialog.{method}", return_value=answer)
        change.start()
        self.addCleanup(change.stop)

    def finish(self, screen):
        wait_until(lambda: not screen.runner.busy)
        return screen.log_panel.editor.toPlainText()


class LookupScreenTests(ScreenTestCase):
    def setUp(self):
        super().setUp()
        self.screen = self.open_page("lookup")

    def start_batch(self, name=spreadsheets.REPLENISHMENT):
        self.output = self.directory / "resultado"
        self.choose("getOpenFileName", (str(SAMPLES / name), ""))
        self.choose("getSaveFileName", (str(self.output), ""))
        self.screen.select_input_file()
        self.screen.operation.execute_button.click()

    def test_manual_lookup_compares_both_suppliers(self):
        self.screen.term_entry.setText(PRODUCTS[21].ean)
        QTest.keyClick(self.screen.term_entry, Qt.Key.Key_Return)
        self.assertTrue(self.screen.runner.busy)
        self.assertFalse(self.screen.search_button.isEnabled())
        self.finish(self.screen)

        rows = self.screen.result.offers_table.texts()
        self.assertEqual(
            [row[0] for row in rows],
            ["Ferrajuba Suprimentos (demo)", "Maruvira Distribuidora (demo)"],
        )
        self.assertTrue(all(row[1].startswith("R$ ") for row in rows))
        self.assertEqual([row[3] for row in rows if row[3] != "-"], ["Preço e prazo"])
        self.assertFalse(self.screen.result.shows_batch)
        self.assertTrue(self.screen.search_button.isEnabled())
        self.assertEqual(self.window.status_bar.state.text(), "Concluído")

    def test_demo_mode_is_in_the_title_and_in_the_status_bar(self):
        bar = self.window.status_bar
        self.assertEqual(self.window.windowTitle(), "Cotejo (modo demo)")
        self.window.setMinimumSize(0, 0)
        for width, visible in ((2200, True), (720, False)):
            self.window.resize(width, 700)
            QApplication.processEvents()
            self.assertTrue(bar.credits.isVisible())
            self.assertEqual(bar.portals.isVisible(), visible)
        for account in self.settings.demo.accounts.values():
            self.assertIn(account.base_url, bar.portals.text())

    def test_unknown_item_is_a_result_and_not_a_failure(self):
        self.screen.term_entry.setText("produto que não existe")
        self.screen.start_manual_search()
        text = self.finish(self.screen)
        self.assertIn("Nenhum fornecedor tem esse item.", text)
        self.assertEqual(self.window.status_bar.state.text(), "Nada encontrado")
        table = self.screen.result.offers_table
        self.assertEqual(table.texts(), [])
        self.assertIn("produto que não existe", table.placeholder)

    def test_missing_choices_are_explained(self):
        self.screen.start_manual_search()
        self.assertIn("Digite um EAN", self.screen.term_note.text())
        self.screen.start_execution()
        self.assertIn("Escolha a planilha", self.screen.input_selector.detail.text())
        self.assertFalse(self.screen.term_note.isVisible())
        for box in self.screen.supplier_boxes.values():
            box.setChecked(False)
        self.screen.term_entry.setText("chave")
        self.screen.start_manual_search()
        self.assertIn("ao menos um fornecedor", self.screen.supplier_note.text())
        self.assertFalse(self.screen.runner.busy)

    def test_batch_shows_the_summary_and_opens_only_on_a_click(self):
        self.start_batch()
        self.finish(self.screen)
        result = self.screen.result
        self.assertEqual(result.path, self.output.with_suffix(".xlsx"))
        summary = result.summary.accessibleName()
        self.assertTrue(summary.startswith("25 itens"), summary)
        self.assertIn("1 sem estoque", summary)
        self.assertEqual(len(result.items_table.texts()), 25)
        operation = self.screen.operation
        self.assertEqual(operation.progress.value(), operation.progress.maximum())
        self.assertEqual(operation.count.text(), "25 de 25")
        self.assertEqual(self.opened, [])
        result.open_button.click()
        self.assertEqual(self.opened, [result.path])

        workbook = load_workbook(result.path)
        self.addCleanup(workbook.close)
        changes = workbook["Mudanças"].max_row - 1
        self.assertIn(f"{changes} mudanças desde", summary)

    def test_table_fills_while_the_batch_runs(self):
        self.assertFalse(self.screen.operation.stop_button.isVisible())
        self.start_batch(spreadsheets.SIMPLE_LIST)
        self.assertTrue(self.screen.operation.stop_button.isVisible())
        self.assertTrue(self.screen.operation.progress.isVisible())
        wait_until(lambda: len(self.screen.result.items_table.texts()) >= 2)
        self.assertTrue(self.screen.runner.busy)
        self.screen.stop()
        self.finish(self.screen)
        self.assertFalse(self.screen.operation.stop_button.isVisible())
        self.assertFalse(self.screen.operation.progress.isVisible())

    def test_only_the_checked_suppliers_are_queried(self):
        self.screen.supplier_boxes[SUPPLIER_A].setChecked(False)
        self.screen.term_entry.setText(PRODUCTS[21].sku)
        self.screen.start_manual_search()
        self.finish(self.screen)
        self.assertEqual(self.portals[SUPPLIER_A].received, ())
        self.assertEqual(len(self.screen.result.offers_table.texts()), 1)

    def test_stop_button_keeps_the_partial_result(self):
        self.start_batch(spreadsheets.SIMPLE_LIST)
        wait_until(lambda: self.screen.operation.progress.value() >= 3)
        self.screen.operation.stop_button.click()
        self.assertFalse(self.screen.operation.stop_button.isEnabled())
        self.finish(self.screen)
        self.assertEqual(self.screen.operation.status.text(), "Interrompido")
        self.assertTrue(
            self.screen.result.summary.accessibleName().startswith("Parcial")
        )
        self.assertIs(self.window.focusWidget(), self.screen.operation.execute_button)
        self.assertLess(len(self.screen.result.items_table.texts()), 60)
        runs = HistoryService(self.directory).list_runs()
        self.assertEqual(runs[0].status, CANCELLED)

    def test_leaving_the_page_interrupts_and_the_page_can_be_reused(self):
        self.start_batch(spreadsheets.SIMPLE_LIST)
        wait_until(lambda: self.screen.operation.progress.value() >= 1)
        self.open_page("history")
        self.assertFalse(self.screen.runner.busy)
        self.open_page("lookup")
        self.screen.term_entry.setText(PRODUCTS[21].ean)
        self.screen.start_manual_search()
        self.finish(self.screen)
        self.assertEqual(self.window.status_bar.state.text(), "Concluído")

    def test_closing_the_window_waits_for_the_job(self):
        self.start_batch(spreadsheets.SIMPLE_LIST)
        wait_until(lambda: self.screen.operation.progress.value() >= 1)
        self.window.close()
        self.assertTrue(self.window.isVisible())
        wait_until(lambda: not self.window.isVisible())
        self.assertFalse(self.screen.runner.busy)

    def test_cancelled_dialogs_start_nothing(self):
        self.choose("getOpenFileName", ("", ""))
        self.screen.select_input_file()
        self.assertEqual(self.screen.input_selector.path, "")
        self.screen.input_selector.set_path(SAMPLES / spreadsheets.DOCUMENTS)
        self.choose("getSaveFileName", ("", ""))
        self.screen.start_execution()
        self.assertFalse(self.screen.runner.busy)

    def test_log_filter_export_and_clear(self):
        panel = self.screen.log_panel
        self.assertFalse(panel.export_button.isEnabled())
        self.screen.log.info("tudo bem")
        self.screen.log.warning("cuidado")
        self.screen.log.error("falhou")
        for index, expected in ((0, 3), (1, 2), (2, 1)):
            panel.filter.setCurrentIndex(index)
            lines = panel.editor.toPlainText().splitlines()
            self.assertEqual(len(lines), expected)
        target = self.directory / "registro.csv"
        self.choose("getSaveFileName", (str(target), ""))
        panel.export_button.click()
        # The file has every level, whatever the filter shows.
        self.assertEqual(len(target.read_text("utf-8-sig").splitlines()), 4)
        panel.clear_button.click()
        self.assertEqual(panel.editor.toPlainText(), "")
        self.assertFalse(panel.clear_button.isEnabled())


class DocumentsScreenTests(ScreenTestCase):
    def setUp(self):
        super().setUp()
        self.screen = self.open_page("documents")
        self.screen.input_selector.set_path(SAMPLES / spreadsheets.DOCUMENTS)

    def assert_status(self, text, color):
        """The screen and the status bar say the same, in the same color."""
        for message in (self.screen.operation.status, self.window.status_bar.state):
            self.assertEqual(message.text(), text)
            self.assertEqual(
                message.palette().color(QPalette.ColorRole.WindowText),
                QColor(LIGHT_COLORS[color]),
            )

    def test_demo_printing_saves_the_first_pages(self):
        self.assertIn("demo-prints", self.screen.destination.text())
        self.screen.start_execution()
        text = self.finish(self.screen)
        files = list((self.directory / "demo-prints").glob("cotacao-*.pdf"))
        self.assertTrue(files)
        self.assertIn(f"Documentos entregues: {len(files)} de 10.", text)
        self.assertLess(len(files), 10)
        self.assert_status(f"Documentos entregues: {len(files)} de 10", "warning")

    def test_items_without_a_document_have_the_warning_color(self):
        for delivered, missing, color in (
            (10, 0, "success"),
            # The other one is a repeated item.
            (9, 0, "success"),
            (9, 1, "warning"),
            (0, 10, "warning"),
        ):
            with self.subTest(delivered=delivered, missing=missing):
                result = DocumentsResult(delivered, 10, missing)
                self.screen.finish_operation(Outcome(data=result))
                self.assert_status(f"Documentos entregues: {delivered} de 10", color)

    def test_datasheets_can_be_saved_in_a_folder(self):
        self.screen.supplier_box.setCurrentIndex(1)
        self.screen.kind_box.setCurrentIndex(1)
        self.screen.action_box.setCurrentIndex(1)
        self.choose("getExistingDirectory", str(self.directory / "pdfs"))
        self.screen.start_execution()
        self.finish(self.screen)
        self.assertTrue(list((self.directory / "pdfs").glob("ficha-tecnica-*.pdf")))
        self.assertEqual(self.portals[SUPPLIER_A].received, ())

    def test_file_is_required(self):
        self.screen.input_selector.clear()
        self.screen.start_execution()
        self.assertFalse(self.screen.runner.busy)
        self.assertIn("Escolha a planilha", self.screen.input_selector.detail.text())


class HistoryScreenTests(ScreenTestCase):
    def run_batch(self):
        lookup = self.open_page("lookup")
        lookup.input_selector.set_path(SAMPLES / spreadsheets.REPLENISHMENT)
        self.choose("getSaveFileName", (str(self.directory / "resultado.xlsx"), ""))
        lookup.start_execution()
        self.finish(lookup)

    def test_runs_and_changes(self):
        self.run_batch()
        screen = self.open_page("history")
        rows = screen.runs_table.texts()
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0][1], spreadsheets.REPLENISHMENT)
        self.assertEqual(rows[0][5], "Completa")
        self.assertEqual(len(screen.changes_table.texts()), int(rows[0][4]))

        screen.open_button.click()
        self.assertEqual(
            self.opened, [str(self.directory.resolve() / "resultado.xlsx")]
        )
        (self.directory / "resultado.xlsx").unlink()
        screen.open_button.click()
        self.assertEqual(len(self.opened), 1)
        self.assertIn("movida ou apagada", screen.message.text())

        # The example run has no workbook and no changes.
        screen.runs_table.selectRow(1)
        self.assertFalse(screen.open_button.isEnabled())
        self.assertEqual(screen.changes_table.texts(), [])
        self.assertIn("Nenhuma mudança", screen.changes_table.placeholder)


class SettingsScreenTests(ScreenTestCase):
    def setUp(self):
        self.vault = use_fake_vault(self)
        super().setUp()
        self.screen = self.open_page("settings")

    def test_access_is_tested_with_the_typed_password(self):
        row = self.screen.rows[0]
        self.assertEqual(row.password.echoMode(), QLineEdit.EchoMode.Password)
        row.test_button.click()
        wait_until(lambda: not self.screen.runner.busy)
        self.assertEqual(row.status.text(), "Acesso confirmado.")
        row.password.setText("errada")
        row.test_button.click()
        wait_until(lambda: not self.screen.runner.busy)
        self.assertIn("não aceitos", row.status.text())

    def test_choices_are_saved_without_passwords_and_reach_the_lookup(self):
        first, second = self.screen.rows
        first.selected.setChecked(False)
        second.rate.setValue(2.5)
        second.attempts.setValue(2)
        second.password.setText("senha-digitada")
        self.screen.save_button.click()
        self.assertEqual(self.screen.message.text(), "Configurações salvas.")

        saved = (self.directory / "preferences.json").read_text(encoding="utf-8")
        self.assertNotIn("senha-digitada", saved)
        reloaded = ApplicationSettings()
        reloaded.demo = self.settings.demo
        reloaded.use_data_directory(self.directory)
        self.assertEqual(reloaded.selected_profiles(), [SUPPLIER_B])
        limits = reloaded.connection(SUPPLIER_B).profile.limits
        self.assertEqual((limits.requests_per_second, limits.max_attempts), (2.5, 2))

        # The demo mode leaves the vault alone, even with the option available.
        self.assertEqual(self.vault.passwords, {})
        self.assertFalse(second.remember.isEnabled())
        self.assertIn("nenhuma senha é guardada", self.screen.password_note.text())

        lookup = self.open_page("lookup")
        self.assertFalse(lookup.supplier_boxes[SUPPLIER_A].isChecked())
        self.assertTrue(lookup.supplier_boxes[SUPPLIER_B].isChecked())


class WithoutProfilesTests(ScreenTestCase):
    demo = False

    def setUp(self):
        profiles = tempfile.TemporaryDirectory()
        self.addCleanup(profiles.cleanup)
        change = patch("config.settings.PROFILES_DIRECTORY", Path(profiles.name))
        change.start()
        self.addCleanup(change.stop)
        super().setUp()

    def test_screens_explain_what_is_missing(self):
        lookup = self.open_page("lookup")
        self.assertIn("Configurações", lookup.supplier_note.text())
        documents = self.open_page("documents")
        documents.start_execution()
        self.assertIn("Configurações", documents.supplier_note.text())
        history = self.open_page("history")
        self.assertIn("Nenhum lote", history.runs_table.placeholder)

    def test_printers_are_listed_in_the_background_and_saved(self):
        screen = self.open_page("settings")
        self.assertEqual(screen.printer_box.count(), 2)
        screen.printer_box.setCurrentIndex(1)
        screen.save_button.click()
        documents = self.open_page("documents")
        self.assertIn("Impressora: Sintética", documents.destination.text())


class PasswordVaultScreenTests(ScreenTestCase):
    demo = False

    def setUp(self):
        profiles = tempfile.TemporaryDirectory()
        self.addCleanup(profiles.cleanup)
        source = PROFILES_DIRECTORY / f"{SUPPLIER_A}.json"
        shutil.copy(source, Path(profiles.name, "atacado.json"))
        environment = {
            "COTEJO_ATACADO_URL": "https://portal.test",
            "COTEJO_ATACADO_USERNAME": "compras",
            "COTEJO_ATACADO_PASSWORD": "senha-do-env",
        }
        for change in (
            patch("config.settings.PROFILES_DIRECTORY", Path(profiles.name)),
            patch.dict(os.environ, environment),
        ):
            change.start()
            self.addCleanup(change.stop)
        self.vault = use_fake_vault(self)
        super().setUp()

    def open_settings(self):
        screen = self.open_page("settings")
        return screen, screen.rows[0]

    def saved_password(self):
        return self.vault.passwords.get(("Cotejo", "atacado"))

    def test_password_is_remembered_only_when_asked(self):
        screen, row = self.open_settings()
        self.assertFalse(row.remember.isChecked())
        self.assertFalse(row.forget_button.isVisible())
        row.password.setText("senha-nova")
        screen.save()
        self.assertEqual(self.vault.passwords, {})

        row.remember.setChecked(True)
        screen.save()
        self.assertEqual(self.saved_password(), "senha-nova")
        self.assertTrue(row.forget_button.isVisible())
        self.assertEqual(screen.message.text(), "Configurações salvas.")

        row.remember.setChecked(False)
        screen.save()
        self.assertEqual(self.vault.passwords, {})
        # The session still has what was typed.
        account = self.settings.connection("atacado").account
        self.assertEqual(account.password, "senha-nova")

    def test_forget_button_removes_the_password_at_once(self):
        screen, row = self.open_settings()
        row.password.setText("senha-nova")
        row.remember.setChecked(True)
        screen.save()
        row.forget_button.click()
        self.assertEqual(self.vault.passwords, {})
        self.assertFalse(row.remember.isChecked())
        self.assertFalse(row.forget_button.isVisible())
        self.assertIs(self.window.focusWidget(), row.password)
        self.assertEqual(row.password.text(), "senha-do-env")
        self.assertIn(".env", row.status.text())

    def test_vault_failure_is_explained(self):
        screen, row = self.open_settings()
        self.vault.failure = OSError("senha-nova")
        row.password.setText("senha-nova")
        row.remember.setChecked(True)
        screen.save()
        self.assertIn("não pôde ser alterada", screen.message.text())
        self.assertNotIn("senha-nova", screen.message.text())

    def test_line_keeps_its_height_when_there_is_nothing_to_forget(self):
        screen, row = self.open_settings()
        QApplication.processEvents()
        before = screen.password_note.y()
        row.password.setText("senha-nova")
        row.remember.setChecked(True)
        screen.save()
        QApplication.processEvents()
        self.assertTrue(row.forget_button.isVisible())
        self.assertEqual(screen.password_note.y(), before)

    def test_options_disappear_without_a_vault(self):
        keyring.set_keyring(NullKeyring())
        window = MainWindow(self.theme_manager)
        self.addCleanup(window.deleteLater)
        screen = window.pages["settings"]
        row = screen.rows[0]
        self.assertIsNone(row.remember.parent())
        self.assertIsNone(row.forget_button.parent())
        self.assertIn("arquivo .env", screen.password_note.text())


class OperationPanelTests(unittest.TestCase):
    def test_every_item_of_a_long_batch_moves_the_progress(self):
        self.qt_app = QApplication.instance() or QApplication([])
        panel = OperationPanel(lambda: None, lambda: None)
        self.addCleanup(panel.deleteLater)
        self.assertEqual(panel.count.text(), "")
        # From 0 to 0 the bar would show an endless animation.
        self.assertGreater(panel.progress.maximum(), 0)
        for done in (0, 1, 2):
            panel.set_progress(done, 5000)
            self.assertEqual(panel.progress.value(), done)
            self.assertEqual(panel.count.text(), f"{done} de 5.000")


class OperationRunnerTests(unittest.TestCase):
    def setUp(self):
        self.qt_app = QApplication.instance() or QApplication([])
        self.runner = OperationRunner()
        self.addCleanup(self.runner.deleteLater)
        self.outcomes = []
        self.runner.finished.connect(self.outcomes.append)

    def run_job(self, job):
        self.assertTrue(self.runner.start("test", job))
        wait_until(lambda: self.outcomes)
        return self.outcomes[0]

    def test_signals_arrive_in_the_interface_thread(self):
        threads = []
        self.runner.log.connect(lambda _entry: threads.append(threading.get_ident()))

        def job(context):
            threads.append(threading.get_ident())
            context.log.info("feito")
            return Outcome()

        self.assertEqual(self.run_job(job).status, "completed")
        self.assertNotEqual(threads[0], threads[1])
        self.assertEqual(threads[1], threading.get_ident())

    def test_unexpected_failure_has_a_safe_message(self):
        def job(_context):
            raise ValueError("segredo")

        outcome = self.run_job(job)
        self.assertEqual(outcome.status, "error")
        self.assertNotIn("segredo", outcome.error)

    def test_one_job_at_a_time_and_cooperative_cancellation(self):
        def job(context):
            context.cancel_event.wait(TIMEOUT_SECONDS)
            context.check_cancelled()

        self.assertTrue(self.runner.start("first", job))
        self.assertFalse(self.runner.start("second", job))
        self.runner.cancel()
        wait_until(lambda: self.outcomes)
        self.assertEqual(self.outcomes[0].status, "cancelled")


if __name__ == "__main__":
    unittest.main()
