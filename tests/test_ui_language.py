"""Change of language in the interface, with every screen empty and in use."""

import json
import re
from decimal import Decimal
from unittest.mock import Mock, patch

from PySide6.QtCore import QCoreApplication, Qt
from PySide6.QtGui import QFontInfo
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractSpinBox,
    QCheckBox,
    QComboBox,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QTableView,
    QWidget,
)

import main
from core import i18n
from core.activity_log import LogEntry, LogLevel
from core.app_state import app_state
from core.i18n import Language, use_language
from demo.dataset import PRODUCTS, SUPPLIER_A
from demo.spreadsheets import sample_path
from operations.context import Outcome
from services.history_service import HistoryService
from tests.qt_support import wait_until
from tests.support import use_fake_vault
from tests.test_ui_operations import ScreenTestCase
from ui.application import MainWindow
from ui.language import language_manager, phrase
from ui.theme import FONT_FAMILY, Theme
from ui.widgets.lookup_result import with_mono_numbers
from ui.widgets.navigation_bar import PAGES

ENGLISH, PORTUGUESE = Language
# What the person wrote or chose, the log and the names of files stay as they are.
KEPT = (QLineEdit, QPlainTextEdit)


def visible_texts(root):
    """Collect every text that a person can see or hear, with where it is."""
    texts = []

    def add(widget, kind, value):
        if value:
            texts.append((type(widget).__name__, kind, value))

    for widget in (root, *root.findChildren(QWidget)):
        add(widget, "tip", widget.toolTip())
        add(widget, "name", widget.accessibleName())
        add(widget, "description", widget.accessibleDescription())
        if widget.isWindow():
            add(widget, "title", widget.windowTitle())
        if isinstance(widget, (QLabel, QAbstractButton)):
            add(widget, "text", widget.text())
        if isinstance(widget, KEPT):
            add(widget, "placeholder", widget.placeholderText())
        if isinstance(widget, QAbstractSpinBox):
            add(widget, "number", widget.text())
        if isinstance(widget, QComboBox):
            add(widget, "placeholder", widget.placeholderText())
            for index in range(widget.count()):
                add(widget, "item", widget.itemText(index))
        if isinstance(widget, QTableView):
            model = widget.model()
            for column in range(model.columnCount()):
                header = model.headerData(column, Qt.Orientation.Horizontal)
                add(widget, "header", header)
                for row in range(model.rowCount()):
                    add(widget, "cell", model.index(row, column).data())
    return texts


def only_in(language):
    """Return a pattern for each text that is different in the other language."""
    (other,) = set(Language) - {language}
    patterns = {}
    for key, value in i18n.text.texts[language].items():
        translation = i18n.text.texts[other][key]
        plain = re.sub(r"\{\w+\}", "", value)
        if value == translation or not re.search(r"[A-Za-z]{4}", plain):
            continue
        parts = re.split(r"\{\w+\}", value)
        patterns[key] = re.compile(".+".join(map(re.escape, parts)), re.DOTALL)
    common = set(i18n.text.texts[other].values())
    return {
        k: p for k, p in patterns.items() if i18n.text.texts[language][k] not in common
    }


class LanguageTestCase(ScreenTestCase):
    def setUp(self):
        self.addCleanup(self.back_to_portuguese)
        super().setUp()

    @staticmethod
    def back_to_portuguese():
        use_language(PORTUGUESE)
        language_manager.translate_qt()

    def click_language(self, language):
        self.window.navigation.language_switch.buttons[language].click()
        self.assertEqual(i18n.current_language(), language)
        self.settle()

    def settle(self):
        """Wait for the spreadsheet that is read again to say what is wrong."""
        for screen in (self.window.lookup_screen, self.window.documents_screen):
            selector = screen.input_selector
            wait_until(lambda selector=selector: not selector.runner.busy)
        QCoreApplication.processEvents()

    def assert_language(self, language, root=None):
        (other,) = set(Language) - {language}
        patterns = only_in(other)
        for widget, kind, value in visible_texts(root or self.window):
            plain = re.sub(r"<[^>]+>", "", value)
            for part in re.split(r"\s+·\s+", plain):
                for key, pattern in patterns.items():
                    if pattern.fullmatch(part):
                        self.fail(f"{widget} {kind} in {other}: {part!r} ({key})")


class LanguageSwitchTests(LanguageTestCase):
    def test_buttons_show_the_languages_and_mark_the_active_one(self):
        switch = self.window.navigation.language_switch
        for language in (ENGLISH, PORTUGUESE):
            self.click_language(language)
            english, portuguese = switch.buttons.values()
            self.assertEqual((english.text(), portuguese.text()), ("EN", "PT"))
            self.assertEqual(
                [button.accessibleName() for button in (english, portuguese)],
                ["English", "Português (Brasil)"],
            )
            self.assertEqual(english.toolTip(), "English")
            self.assertEqual(english.isChecked(), language == ENGLISH)
            self.assertEqual(portuguese.isChecked(), language == PORTUGUESE)
            # The mark is the one of the tabs, which is a line and a background.
            self.assertEqual(english.property("role"), "tab")
        bar = self.window.navigation
        self.assertLess(switch.x(), bar.theme_button.x())
        self.assertGreater(switch.x(), bar.buttons["settings"].x())

    def test_keyboard_changes_the_language_and_the_choice_is_saved(self):
        button = self.window.navigation.language_switch.buttons[ENGLISH]
        button.setFocus()
        QTest.keyClick(button, Qt.Key.Key_Space)
        self.assertEqual(i18n.current_language(), ENGLISH)
        self.assertIs(self.window.focusWidget(), button)
        path = self.directory / "preferences.json"
        self.assertEqual(json.loads(path.read_text("utf-8"))["language"], "en")
        self.click_language(PORTUGUESE)
        self.assertEqual(json.loads(path.read_text("utf-8"))["language"], "pt-BR")

    def test_a_choice_that_cannot_be_saved_still_works(self):
        with patch.object(app_state.settings, "save_preferences", side_effect=OSError):
            self.click_language(ENGLISH)
        self.assertEqual(self.window.windowTitle(), "Cotejo (demo mode)")

    def test_disabled_while_an_operation_runs(self):
        switch = self.window.navigation.language_switch
        screen = self.open_page("lookup")
        self.assertTrue(switch.isEnabled())
        screen.term_entry.setText(PRODUCTS[21].ean)
        screen.search_button.click()
        self.assertFalse(switch.isEnabled())
        self.finish(screen)
        self.assertTrue(switch.isEnabled())

    def test_menus_of_qt_follow_the_language(self):
        def copy():
            return QCoreApplication.translate("QWidgetTextControl", "&Copy")

        self.click_language(ENGLISH)
        self.assertEqual(copy(), "&Copy")
        self.click_language(PORTUGUESE)
        self.assertEqual(copy(), "&Copiar")
        self.click_language(ENGLISH)
        self.assertEqual(copy(), "&Copy")

    def test_open_about_window_follows_the_language(self):
        dialog = self.window.show_about()
        for language, title in (
            (ENGLISH, "About Cotejo"),
            (PORTUGUESE, "Sobre o Cotejo"),
        ):
            self.click_language(language)
            self.assertEqual(dialog.windowTitle(), title)
            self.assert_language(language, dialog)
        dialog.close()


class LiveChangeTests(LanguageTestCase):
    def change_and_compare(self):
        """Go to the other language and back: only the language may change."""
        self.click_language(ENGLISH)
        before = visible_texts(self.window)
        self.assert_language(ENGLISH)
        self.click_language(PORTUGUESE)
        self.assert_language(PORTUGUESE)
        portuguese = visible_texts(self.window)
        self.assertEqual(len(portuguese), len(before))
        self.assertNotEqual(portuguese, before)
        self.click_language(ENGLISH)
        self.assertEqual(visible_texts(self.window), before)

    def test_every_empty_screen(self):
        for page in PAGES:
            with self.subTest(page=page):
                self.open_page(page)
                self.change_and_compare()

    def test_a_new_window_has_the_same_texts_as_a_changed_one(self):
        self.click_language(ENGLISH)
        changed = visible_texts(self.window)
        other = MainWindow(self.theme_manager)
        self.addCleanup(other.deleteLater)
        self.addCleanup(setattr, other, "_can_close", True)
        # A name has less room before the window has its real size.
        other.show()
        QCoreApplication.processEvents()
        self.assertEqual(visible_texts(other), changed)

    def test_lookup_with_a_batch(self):
        screen = self.open_page("lookup")
        screen.input_selector.set_path(sample_path("replenishment", PORTUGUESE))
        self.choose("getSaveFileName", (str(self.directory / "saida.xlsx"), ""))
        screen.operation.execute_button.click()
        self.finish(screen)
        lines = screen.log_panel.text()
        self.assertIn("Lote concluído", lines)
        screen.term_entry.setText("abc digitado")
        screen.log_panel.filter.setCurrentIndex(1)
        table = screen.result.items_table
        table.selectRow(7)
        table.setFocus()
        position = table.verticalScrollBar().value()

        self.change_and_compare()
        self.assertEqual(self.window.active_page, "lookup")
        self.assertEqual(screen.input_selector.file_name, "itens-reposicao.xlsx")
        self.assertIn("25 items · ", screen.input_selector.detail.text())
        self.assertEqual(screen.term_entry.text(), "abc digitado")
        self.assertEqual(table.currentIndex().row(), 7)
        self.assertEqual(len(table.selectionModel().selectedRows()), 1)
        self.assertEqual(table.verticalScrollBar().value(), position)
        self.assertIs(self.window.focusWidget(), table)
        self.assertEqual(screen.log_panel.filter.currentIndex(), 1)
        self.assertIn("25 items", screen.result.summary.accessibleName())
        self.assertIn("Reorder", [row[2] for row in table.texts()])
        self.assertEqual(screen.operation.status.text(), "Done")
        self.assertEqual(self.window.status_bar.state.text(), "Done")
        # The lines of the log are what happened, in the language of that moment.
        screen.log_panel.filter.setCurrentIndex(0)
        # Only the room of the column of levels may change.
        self.assertEqual(screen.log_panel.text().split(), lines.split())
        self.assertTrue(screen.result.open_button.isVisible())

    def test_lookup_with_one_item(self):
        screen = self.open_page("lookup")
        screen.term_entry.setText(PRODUCTS[21].ean)
        screen.search_button.click()
        self.finish(screen)
        self.change_and_compare()
        self.assertIn("matched by EAN", screen.result.summary.accessibleName())
        # The name is what the portal answered.
        self.assertEqual(screen.result.title.text(), PRODUCTS[21].name(PORTUGUESE))

    def test_lookup_with_warnings(self):
        screen = self.open_page("lookup")
        self.click_language(PORTUGUESE)
        screen.operation.execute_button.click()
        self.change_and_compare()
        detail = screen.input_selector.detail.text()
        self.assertEqual(detail, "Choose the item spreadsheet.")
        screen.search_button.click()
        self.change_and_compare()
        self.assertEqual(
            screen.term_note.text(), "Type an EAN, a SKU or a description."
        )
        screen.term_entry.setText("inexistente")
        screen.search_button.click()
        self.finish(screen)
        self.change_and_compare()
        self.assertIn("inexistente", screen.result.offers_table.placeholder)

    def test_problem_of_the_spreadsheet_is_written_again(self):
        screen = self.open_page("lookup")
        path = self.directory / "quebrada.xlsx"
        path.write_text("texto", encoding="utf-8")
        screen.input_selector.set_path(path)
        self.settle()
        self.change_and_compare()
        self.assertEqual(
            screen.input_selector.detail.text(),
            "The item spreadsheet could not be read.",
        )
        self.assertTrue(screen.input_selector.error)

    def test_error_of_a_job_disappears_instead_of_staying_in_portuguese(self):
        screen = self.open_page("lookup")
        problem = i18n.text("batch.lookup_failed")
        screen.runner.kind = "batch"
        screen.finish_operation(Outcome("error", error=problem))
        self.assertEqual(screen.operation.status.text(), problem)
        self.click_language(ENGLISH)
        self.assert_language(ENGLISH)
        self.assertEqual(screen.operation.status.text(), "")
        self.assertEqual(self.window.status_bar.state.text(), "Not finished")

    def test_documents_with_a_batch(self):
        screen = self.open_page("documents")
        screen.input_selector.set_path(sample_path("documents", PORTUGUESE))
        screen.kind_box.setCurrentIndex(1)
        screen.operation.execute_button.click()
        self.finish(screen)
        self.change_and_compare()
        self.assertEqual(screen.kind_box.currentText(), "Datasheet")
        self.assertRegex(
            screen.operation.status.text(), r"^Documents delivered: \d+ of \d+$"
        )

    def test_history_keeps_the_selected_run(self):
        history = HistoryService(self.directory)
        lookup = self.open_page("lookup")
        lookup.input_selector.set_path(sample_path("documents", PORTUGUESE))
        self.choose("getSaveFileName", (str(self.directory / "saida.xlsx"), ""))
        lookup.operation.execute_button.click()
        self.finish(lookup)
        screen = self.open_page("history")
        self.assertEqual(len(history.list_runs()), 2)
        for row in (0, 1):
            screen.runs_table.selectRow(row)
            screen.runs_table.setFocus()
            self.change_and_compare()
            self.assertEqual(screen.selected_run, screen.runs[row])
            self.assertIs(self.window.focusWidget(), screen.runs_table)
        self.assertEqual(screen.runs_table.texts()[1][1], "demo.xlsx")
        self.assertRegex(
            screen.runs_table.texts()[0][0], r"^\w{3} \d+, \d{4}, \d+:\d\d [AP]M$"
        )

    def test_settings_keep_what_was_typed(self):
        use_fake_vault(self)
        screen = self.open_page("settings")
        row = screen.rows[0]
        row.username.setText("digitado")
        row.rate.setValue(12.5)
        row.selected.setChecked(False)
        screen.test_access(screen.rows[1])
        wait_until(lambda: not screen.runner.busy)
        self.change_and_compare()
        self.assertEqual(row.username.text(), "digitado")
        self.assertEqual((row.rate.value(), row.rate.text()), (12.5, "12.5"))
        self.assertFalse(row.selected.isChecked())
        self.assertEqual(screen.rows[1].status.text(), "Access confirmed.")
        self.click_language(PORTUGUESE)
        self.assertEqual((row.rate.value(), row.rate.text()), (12.5, "12,5"))

    def test_exported_log_and_suggested_names_follow_the_language(self):
        screen = self.open_page("lookup")
        screen.log.info("linha")
        for language, name in ((ENGLISH, "log.csv"), (PORTUGUESE, "registro.csv")):
            self.click_language(language)
            with patch(
                "PySide6.QtWidgets.QFileDialog.getSaveFileName", return_value=("", "")
            ) as dialog:
                screen.log_panel.export()
            self.assertEqual(dialog.call_args.args[2], name)
            with patch(
                "PySide6.QtWidgets.QFileDialog.getOpenFileName", return_value=("", "")
            ) as dialog:
                screen.select_input_file()
            self.assertTrue(dialog.call_args.args[2].endswith(language))
            result = i18n.text("file.results")
            self.assertTrue(app_state.settings.result_file_path.endswith(result))


class ProgramLanguageTests(LanguageTestCase):
    def run_main(self, *arguments):
        """Return the language in which the window would open."""
        opened = []

        class FakeApplication:
            def __init__(self, _argv):
                opened.append(i18n.current_language())

            def run(self):
                return 0

        demo = Mock(return_value=Mock())
        with (
            patch("ui.application.Application", FakeApplication),
            patch("demo.runtime.start_demo", demo),
            patch("config.language.system_language_name", return_value="pt_BR"),
        ):
            self.assertEqual(main.main(["--demo", *arguments]), 0)
        return opened[0]

    def test_argument_saved_choice_and_system(self):
        preferences = app_state.settings.preferences
        self.assertEqual(self.run_main(), PORTUGUESE)
        self.assertEqual(self.run_main("--lang", "en"), ENGLISH)
        self.assertIsNone(preferences.language)
        preferences.language = ENGLISH
        self.assertEqual(self.run_main(), ENGLISH)
        self.assertEqual(self.run_main("--lang", "pt-BR"), PORTUGUESE)
        self.assertEqual(preferences.language, ENGLISH)


class SettingsWithoutDemoTests(LanguageTestCase):
    demo = False

    def test_every_screen_without_the_demo(self):
        use_fake_vault(self)
        for page in PAGES:
            with self.subTest(page=page):
                self.open_page(page)
                self.click_language(ENGLISH)
                self.assert_language(ENGLISH)
                self.click_language(PORTUGUESE)
                self.assert_language(PORTUGUESE)


class LayoutTests(LanguageTestCase):
    """Both languages and both themes in the room of a 1366 x 768 screen."""

    def setUp(self):
        super().setUp()
        self.window.setMinimumSize(0, 0)
        self.window.resize(1200, 630)
        lookup = self.open_page("lookup")
        lookup.input_selector.set_path(sample_path("replenishment"))
        self.choose("getSaveFileName", (str(self.directory / "saida.xlsx"), ""))
        lookup.operation.execute_button.click()
        self.finish(lookup)

    def each_view(self, check):
        for theme in Theme:
            self.theme_manager.set_theme(theme)
            for language in Language:
                self.click_language(language)
                for page in PAGES:
                    self.open_page(page)
                    QCoreApplication.processEvents()
                    with self.subTest(theme=theme, language=language, page=page):
                        check(page)

    def shown(self, kind):
        return [w for w in self.window.findChildren(kind) if w.isVisible()]

    def test_everything_fits(self):
        # Another font, as in a system without fonts, has other widths.
        real_font = QFontInfo(self.window.font()).family() == FONT_FAMILY

        def check(page):
            area = self.window.page_containers[page]
            self.assertEqual(area.verticalScrollBar().maximum(), 0)
            self.assertEqual(area.horizontalScrollBar().maximum(), 0)
            for kind in (QAbstractButton, QAbstractSpinBox, QComboBox, QLineEdit):
                for widget in self.shown(kind):
                    if not isinstance(widget.parent(), (QAbstractSpinBox, QComboBox)):
                        name = widget.accessibleName() or type(widget).__name__
                        size = min(widget.width(), widget.height())
                        self.assertGreaterEqual(size, 24, name)
            if real_font:
                self.check_cut_texts()

        self.each_view(check)

    def check_cut_texts(self):
        for widget in self.shown(QPushButton) + self.shown(QCheckBox):
            needed = widget.sizeHint().width()
            self.assertGreaterEqual(widget.width(), needed, widget.text())
        for widget in self.shown(QLabel):
            if widget.wordWrap():
                needed = widget.heightForWidth(widget.width())
                self.assertGreaterEqual(widget.height(), needed, widget.text())
            elif widget.sizePolicy().horizontalPolicy().name != "Ignored":
                needed = widget.sizeHint().width()
                self.assertGreaterEqual(widget.width(), needed, widget.text())
        for box in self.shown(QComboBox):
            advance = box.fontMetrics().horizontalAdvance
            for index in range(box.count()):
                self.assertGreaterEqual(box.width() - 40, advance(box.itemText(index)))
        for table in self.shown(QTableView):
            self.check_columns(table)

    def check_columns(self, table):
        for index, column in enumerate(table.columns):
            if not column.sample:
                continue
            for row in range(table.model().rowCount()):
                cell = table.model().index(row, index)
                needed = table.sizeHintForIndex(cell).width()
                self.assertGreaterEqual(table.columnWidth(index), needed, cell.data())

    def test_columns_have_room_for_every_text_of_the_language(self):
        def check(page):
            for table in self.shown(QTableView):
                for index, column in enumerate(table.columns):
                    width = table.columnWidth(index)
                    metrics = table.fontMetrics()
                    title = table.model().headerData(index, Qt.Orientation.Horizontal)
                    self.assertGreater(width, metrics.horizontalAdvance(title), page)

        self.each_view(check)


class ShortWindowTests(LanguageTestCase):
    def test_result_of_one_item_does_not_make_the_page_scroll(self):
        self.window.setMinimumSize(0, 0)
        self.window.resize(1440, 560)
        screen = self.open_page("lookup")
        for language in Language:
            self.click_language(language)
            screen.term_entry.setText(PRODUCTS[21].ean)
            screen.search_button.click()
            self.finish(screen)
            QCoreApplication.processEvents()
            area = self.window.page_containers["lookup"]
            self.assertEqual(area.verticalScrollBar().maximum(), 0, language)

    def test_levels_of_the_log_stay_in_columns_after_a_change(self):
        panel = self.open_page("lookup").log_panel
        panel.clear()
        for language in (PORTUGUESE, ENGLISH):
            self.click_language(language)
            panel.append(LogEntry(LogLevel.WARNING, "mensagem"))
        lines = panel.text().splitlines()
        self.assertEqual(len(lines), 2)
        self.assertEqual(len({line.index("mensagem") for line in lines}), 1, lines)


class NumbersInTheSummaryTests(LanguageTestCase):
    def test_numbers_and_dates_of_both_languages(self):
        for shown in (
            "1,234.50",
            "1.234,50",
            "Dec 22, 2026, 2:05 PM",
            "22/12/2026",
            "14:05",
            "2000000000008",
        ):
            with self.subTest(shown=shown):
                html = with_mono_numbers(f"a {shown}  ·  b")
                self.assertIn(f">{shown}</span>", html)
                self.assertEqual(html.count("<span"), 1)

    def test_prices_of_the_history_follow_the_language(self):
        for language, price in ((ENGLISH, "R$ 1,234.50"), (PORTUGUESE, "R$ 1.234,50")):
            use_language(language)
            self.assertEqual(i18n.format_price(Decimal("1234.5")), price)

    def test_phrase_is_written_when_it_is_shown(self):
        message = phrase("settings.saved")
        use_language(ENGLISH)
        self.assertEqual(message(), "Settings saved.")
        self.assertIn(SUPPLIER_A, app_state.settings.available_profiles())
