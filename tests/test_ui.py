"""Interface contracts: theme, navigation, accessibility and layout, offscreen."""

import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import (
    QAbstractAnimation,
    QEvent,
    QMimeData,
    QPointF,
    QSettings,
    QSize,
    Qt,
    QUrl,
)
from PySide6.QtGui import QColor, QDropEvent, QHelpEvent, QPalette
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractSpinBox,
    QApplication,
    QComboBox,
    QLineEdit,
    QWidget,
)

from core.app_state import app_state
from core.i18n import text
from cotejo import __version__
from demo.spreadsheets import sample_path
from services.spreadsheet_guard import too_many_rows
from tests.qt_support import flush_deleted_widgets, qt_application, wait_until
from tests.support import use_fake_vault
from ui.application import Application, MainWindow
from ui.icons import ICON_SIZES, app_icon
from ui.theme import (
    DARK_COLORS,
    LIGHT_COLORS,
    TYPE_SIZE,
    Theme,
    ThemeManager,
    apply_theme,
    label,
    set_message,
)
from ui.widgets.about_dialog import AboutDialog
from ui.widgets.data_table import Cell, Column, DataTable
from ui.widgets.file_selector import FileSelector
from ui.widgets.links import AUTHOR_URL, SOURCE_URL
from ui.widgets.navigation_bar import PAGES

REPLENISHMENT = sample_path("replenishment")
DOCUMENTS = sample_path("documents")


def contrast(first, second):
    def luminance(name):
        color = QColor(name)
        channels = [color.redF(), color.greenF(), color.blueF()]
        linear = [
            c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
            for c in channels
        ]
        return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]

    light, dark = sorted((luminance(first), luminance(second)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


class QtUiTests(unittest.TestCase):
    qt_app: QApplication

    @classmethod
    def setUpClass(cls):
        cls.qt_app = qt_application()
        apply_theme(cls.qt_app)

    def setUp(self):
        self.assertIsNone(app_state.settings.demo)
        self.widgets = []
        self.temp = tempfile.TemporaryDirectory()
        self.settings = QSettings(
            str(Path(self.temp.name) / "theme.ini"), QSettings.Format.IniFormat
        )
        self.theme_manager = ThemeManager(self.qt_app, self.settings)

    def tearDown(self):
        for widget in self.widgets:
            if isinstance(widget, MainWindow):
                widget._can_close = True
            widget.close()
            widget.deleteLater()
        self.theme_manager.deleteLater()
        flush_deleted_widgets()
        self.temp.cleanup()

    def keep(self, widget):
        self.widgets.append(widget)
        return widget

    def window(self, width=1200, height=760):
        window = self.keep(MainWindow(self.theme_manager))
        # These tests never list the printers of the machine.
        window.pages["settings"]._printers_loaded = True
        window.show()
        window.setMinimumSize(0, 0)
        window.resize(width, height)
        QApplication.processEvents()
        return window

    def navigate(self, window, page):
        window.navigation.buttons[page].click()
        QTest.qWait(0)
        self.assertEqual(window.active_page, page)

    def test_tests_never_use_a_real_screen(self):
        self.assertEqual(os.environ["QT_QPA_PLATFORM"], "offscreen")
        self.assertEqual(self.qt_app.platformName(), "offscreen")

    def test_application_opens_in_the_lookup(self):
        application = Application([], settings=self.settings)
        window = self.keep(application.window)
        window.show()
        self.assertIs(application.qt_app, self.qt_app)
        self.assertEqual(window.active_page, "lookup")
        self.assertEqual(window.windowTitle(), "Cotejo")
        self.assertFalse(window.windowIcon().isNull())
        self.assertIs(window.focusWidget(), window.pages["lookup"].term_entry)

    def test_every_page_opens_from_the_bar(self):
        window = self.window()
        for page in (*list(PAGES)[1:], "lookup"):
            self.navigate(window, page)
            shown = window.page_stack.currentWidget()
            self.assertIs(shown, window.page_containers[page])
            checked = [k for k, b in window.navigation.buttons.items() if b.isChecked()]
            self.assertEqual(checked, [page])

    def test_status_bar_has_the_credit_and_no_demo_text(self):
        bar = self.window().status_bar
        for theme, colors in ((Theme.DARK, DARK_COLORS), (Theme.LIGHT, LIGHT_COLORS)):
            self.theme_manager.set_theme(theme)
            text = bar.credits.text()
            self.assertIn("Desenvolvido por", text)
            self.assertIn(f'href="{SOURCE_URL}"', text)
            self.assertIn(colors["primary"], text)
        self.assertFalse(bar.mode.isVisible())
        self.assertFalse(bar.portals.isVisible())

    def test_about_shows_the_version_the_author_and_the_source(self):
        window = self.window()
        window.navigation.about_button.click()
        dialog = window.findChild(AboutDialog)
        self.assertTrue(dialog.isVisible())
        self.assertEqual(dialog.version.text(), f"Cotejo {__version__}")
        self.assertIn("Desenvolvido por", dialog.author.text())
        self.assertIn(f'href="{AUTHOR_URL}"', dialog.author.text())
        self.assertIn(f'href="{SOURCE_URL}"', dialog.source.text())
        self.assertIn("não coleta nem envia dados", dialog.privacy.text())
        for links in (dialog.author, dialog.source):
            self.assertTrue(links.openExternalLinks())
        dialog.close_button.click()
        flush_deleted_widgets()
        self.assertIsNone(window.findChild(AboutDialog))

    def test_tabs_and_credit_fit_the_smallest_window(self):
        window = self.window(720, 480)
        # Without system fonts, the replacement font may ask for a wider bar.
        bar_width = window.navigation.minimumSizeHint().width()
        self.assertEqual(window.width(), max(720, bar_width))
        for page, key in PAGES.items():
            button = window.navigation.buttons[page]
            self.assertEqual(button.text(), text(key))
            self.assertGreaterEqual(button.width(), button.sizeHint().width())
        self.assertTrue(window.status_bar.credits.isVisible())

    def test_keyboard_activates_navigation(self):
        window = self.window()
        button = window.navigation.buttons["documents"]
        button.setFocus()
        QTest.keyClick(button, Qt.Key.Key_Space)
        QTest.qWait(0)
        self.assertEqual(window.active_page, "documents")

    def test_shortcuts_change_the_page_and_ignore_what_it_does_not_have(self):
        window = self.window()
        for number, page in enumerate(PAGES, 1):
            window.shortcuts[f"Ctrl+{number}"].activated.emit()
            QTest.qWait(0)
            self.assertEqual(window.active_page, page)
        self.navigate(window, "history")
        for keys in ("Ctrl+O", "F5", "Esc", "Ctrl+S"):
            window.shortcuts[keys].activated.emit()
        window.shortcuts["F1"].activated.emit()
        self.assertIsNotNone(window.findChild(AboutDialog))

    def test_message_role_changes_reapply_theme(self):
        message = self.keep(label("", "neutral"))
        message.ensurePolished()
        for shown, role, expected_role, color in (
            ("Falha", "error", "error", "danger"),
            ("Conferindo…", "info", "info", "text_secondary"),
            ("", "error", "neutral", "text_secondary"),
        ):
            with self.subTest(role=role, shown=shown):
                set_message(message, shown, role)
                self.assertEqual(message.property("role"), expected_role)
                self.assertEqual(
                    message.palette().color(QPalette.ColorRole.WindowText),
                    QColor(LIGHT_COLORS[color]),
                )

    def test_theme_toggle_is_saved_and_restored(self):
        self.assertEqual(self.theme_manager.current, Theme.LIGHT)
        light = self.qt_app.styleSheet()
        self.window().navigation.theme_button.click()
        self.assertEqual(self.theme_manager.current, Theme.DARK)
        self.assertNotEqual(self.qt_app.styleSheet(), light)
        restored = ThemeManager(self.qt_app, self.settings)
        self.addCleanup(restored.deleteLater)
        self.assertEqual(restored.current, Theme.DARK)

    def test_palettes_have_the_same_roles_and_legible_contrast(self):
        self.assertEqual(LIGHT_COLORS.keys(), DARK_COLORS.keys())
        surfaces = ("background", "surface", "surface_alt", "console", "primary_soft")
        texts = ("text_primary", "text_secondary", "success", "warning", "danger")
        pairs = [(text, surface, 4.5) for text in texts for surface in surfaces]
        pairs += [
            ("primary", "background", 4.5),
            ("primary", "surface", 4.5),
            ("on_primary", "primary", 4.5),
            ("on_primary", "primary_hover", 4.5),
            # Outlines of the controls and of the focus.
            ("control", "background", 3),
            ("control", "surface", 3),
            ("text_primary", "primary", 1.5),
        ]
        for theme, colors in (("light", LIGHT_COLORS), ("dark", DARK_COLORS)):
            for front, back, minimum in pairs:
                with self.subTest(theme=theme, front=front, back=back):
                    ratio = contrast(colors[front], colors[back])
                    self.assertGreaterEqual(ratio, minimum)

    def test_no_text_is_smaller_than_nine_points(self):
        self.assertGreaterEqual(min(TYPE_SIZE.values()), 9)
        window = self.window()
        for widget in window.findChildren(QWidget):
            widget.ensurePolished()
            size = widget.font().pointSizeF()
            self.assertTrue(size < 0 or size >= 9, widget)

    def test_program_icon_has_every_size(self):
        sizes = app_icon().availableSizes()
        self.assertEqual({size.width() for size in sizes}, set(ICON_SIZES))
        self.assertEqual(app_icon().pixmap(QSize(16, 16)).size(), QSize(16, 16))

    def test_table_colors_and_fonts_follow_the_column_and_the_theme(self):
        columns = (Column("Item"), Column("Estoque", "0.000", number=True))
        table = self.keep(DataTable(columns, self.theme_manager, "Itens", "Vazia"))
        self.assertEqual(table.accessibleDescription(), "Vazia")
        table.set_rows([("Caneta", Cell("0", "danger"))])
        cell = table.model().index(0, 1)
        color, role = Qt.ItemDataRole.ForegroundRole, Qt.ItemDataRole
        self.assertEqual(cell.data(color), QColor(LIGHT_COLORS["danger"]))
        self.theme_manager.set_theme(Theme.DARK)
        self.assertEqual(cell.data(color), QColor(DARK_COLORS["danger"]))
        self.assertTrue(cell.data(role.TextAlignmentRole) & Qt.AlignmentFlag.AlignRight)
        self.assertNotEqual(cell.data(role.FontRole).family(), table.font().family())
        self.assertIsNone(table.model().index(0, 0).data(role.FontRole))
        with patch("ui.widgets.data_table.QToolTip.showText") as show_text:
            point = table.visualRect(cell).center()
            event = QHelpEvent(QEvent.Type.ToolTip, point, point)
            QApplication.sendEvent(table.viewport(), event)
        self.assertEqual(show_text.call_args.args[1], "0")
        self.assertEqual(table.editTriggers(), table.EditTrigger.NoEditTriggers)

    def drop(self, selector, *paths):
        data = QMimeData()
        data.setUrls([QUrl.fromLocalFile(str(path)) for path in paths])
        selector.dropEvent(
            QDropEvent(
                QPointF(5, 5),
                Qt.DropAction.CopyAction,
                data,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
            )
        )
        wait_until(lambda: not selector.runner.busy)

    def test_spreadsheet_can_be_dropped_and_is_counted(self):
        selector = self.keep(FileSelector(lambda: None))
        self.drop(selector, REPLENISHMENT)
        self.assertEqual(selector.file_name, REPLENISHMENT.name)
        self.assertIn("25 itens", selector.detail.text())
        self.assertEqual(selector.error, "")
        for paths, message in (
            ((REPLENISHMENT.with_name("notas.txt"),), text("file.wrong_type")),
            (
                (REPLENISHMENT, DOCUMENTS),
                text("file.one_at_a_time"),
            ),
        ):
            self.drop(selector, *paths)
            self.assertEqual(selector.detail.text(), message)
            self.assertEqual(selector.file_name, REPLENISHMENT.name)

        broken = Path(self.temp.name) / "quebrada.xlsx"
        broken.write_text("texto", encoding="utf-8")
        self.drop(selector, broken)
        self.assertIn("não pôde ser lida", selector.detail.text())
        selector.remove_button.click()
        self.assertEqual((selector.path, selector.error), ("", ""))

    def test_long_messages_fit_the_drop_zone(self):
        window = self.window(1200, 630)
        selector = window.pages["lookup"].input_selector
        selector.set_path(REPLENISHMENT)
        wait_until(lambda: not selector.runner.busy)
        for message in (
            "A planilha precisa de uma coluna EAN, SKU ou DESCRIÇÃO.",
            "Descompactada, a planilha passa do limite de 200 MB.",
            too_many_rows(),
        ):
            selector.refuse(message)
            QApplication.processEvents()
            detail = selector.detail
            self.assertGreaterEqual(
                detail.height(), detail.heightForWidth(detail.width()), message
            )

    def test_drop_zone_opens_the_dialog_with_mouse_and_keyboard(self):
        calls = []
        selector = self.keep(FileSelector(lambda: calls.append("open")))
        selector.show()
        QTest.mouseClick(selector, Qt.MouseButton.LeftButton)
        for key in (Qt.Key.Key_Return, Qt.Key.Key_Space):
            QTest.keyClick(selector, key)
        self.assertEqual(len(calls), 3)

    def test_pages_fit_a_small_notebook_without_scrolling(self):
        # Room left by the title bar and the taskbar in a 1366 x 768 screen.
        window = self.window(1200, 630)
        for page in PAGES:
            window.navigate(page)
            QTest.qWait(0)
            area = window.page_containers[page]
            self.assertEqual(area.verticalScrollBar().maximum(), 0, page)
            self.assertEqual(area.horizontalScrollBar().maximum(), 0, page)

    def test_everything_that_can_be_clicked_is_large_enough(self):
        """At least 24 x 24, the minimum of WCAG 2.2."""
        use_fake_vault(self)
        window = self.window()
        selector = window.pages["lookup"].input_selector
        selector.set_path(DOCUMENTS)
        wait_until(lambda: not selector.runner.busy)
        for page in (*list(PAGES)[1:], "lookup"):
            self.navigate(window, page)
            for kind in (QAbstractButton, QAbstractSpinBox, QComboBox, QLineEdit):
                for widget in window.findChildren(kind):
                    if widget.isVisible() and not isinstance(
                        widget.parent(), (QAbstractSpinBox, QComboBox)
                    ):
                        with self.subTest(page=page, widget=widget.accessibleName()):
                            size = min(widget.width(), widget.height())
                            self.assertGreaterEqual(size, 24)

    def test_table_is_painted_quickly_while_the_suppliers_answer(self):
        application = Application([], self.settings)
        self.addCleanup(application.window.deleteLater)
        application.window.show()
        table = application.window.lookup_screen.result.items_table
        table.set_rows([["texto"] * len(table.columns)] * 200)
        QApplication.processEvents()
        done = threading.Event()

        def work():
            while not done.is_set():
                sum(range(300))

        threads = [threading.Thread(target=work) for _supplier in range(2)]
        for thread in threads:
            thread.start()
        try:
            times = []
            for _painting in range(5):
                started = time.perf_counter()
                table.viewport().repaint()
                times.append(time.perf_counter() - started)
        finally:
            done.set()
            for thread in threads:
                thread.join()
        # About 2 ms; a model that answers from Python would take almost 1 s.
        self.assertLess(min(times), 0.4)

    def test_frequent_actions_have_no_animation(self):
        window = self.window()
        for page in (*list(PAGES)[1:], "lookup"):
            window.navigate(page)
            QApplication.processEvents()
            for animation in window.findChildren(QAbstractAnimation):
                self.assertNotEqual(
                    animation.state(), QAbstractAnimation.State.Running, page
                )

    def test_window_fits_the_screen(self):
        window = self.window()
        window._fit_initial_screen()
        available = window.screen().availableGeometry()
        self.assertTrue(available.contains(window.geometry()))


if __name__ == "__main__":
    unittest.main()
