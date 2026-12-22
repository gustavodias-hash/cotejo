"""Main window: navigation, shortcuts and shutdown."""

import sys

from PySide6.QtCore import QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from core.app_state import app_state
from core.i18n import text
from ui.geometry import calculate_window_geometry
from ui.icons import app_icon
from ui.language import language_manager
from ui.screens.documents_screen import DocumentsScreen
from ui.screens.history_screen import HistoryScreen
from ui.screens.lookup_screen import LookupScreen
from ui.screens.settings_screen import SettingsScreen
from ui.theme import ThemeManager
from ui.widgets.about_dialog import APP_NAME, AboutDialog
from ui.widgets.navigation_bar import PAGES, NavigationBar
from ui.widgets.operation_page import RunnerPage
from ui.widgets.page import Page
from ui.widgets.status_bar import StatusBar


class MainWindow(QMainWindow):
    """Native window with a persistent navigation bar and one page at a time."""

    def __init__(self, theme_manager=None):
        super().__init__()
        if theme_manager is None:
            app = QApplication.instance()
            if not isinstance(app, QApplication):
                raise RuntimeError("The window needs a QApplication.")
            theme_manager = ThemeManager(app)
        self.theme_manager = theme_manager
        self.setWindowIcon(app_icon())
        self._initial_position_pending = True
        self._closing = False
        self._can_close = False
        self._pending_page = None
        self.shell = QWidget()
        self.shell.setObjectName("shell")
        layout = QVBoxLayout(self.shell)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.navigation = NavigationBar(theme_manager=self.theme_manager)
        layout.addWidget(self.navigation)
        self.page_stack = QStackedWidget()
        self.page_stack.setMinimumHeight(240)
        layout.addWidget(self.page_stack, 1)
        self.lookup_screen = LookupScreen(self.theme_manager)
        self.documents_screen = DocumentsScreen(self.theme_manager)
        self.settings_screen = SettingsScreen(self.theme_manager)
        self.pages: dict[str, Page] = {
            "lookup": self.lookup_screen,
            "documents": self.documents_screen,
            "history": HistoryScreen(self.theme_manager),
            "settings": self.settings_screen,
        }
        # Pages with background jobs, which must end before the window closes.
        self.runner_pages: dict[str, RunnerPage] = {
            "lookup": self.lookup_screen,
            "documents": self.documents_screen,
            "settings": self.settings_screen,
        }
        self.page_containers = {}
        for key, page in self.pages.items():
            scroll = self._scroll(page)
            self.page_containers[key] = scroll
            self.page_stack.addWidget(scroll)
        self.setCentralWidget(self.shell)
        self.status_bar = StatusBar(self.theme_manager)
        self.setStatusBar(self.status_bar)
        for operation_page in (self.lookup_screen, self.documents_screen):
            operation_page.state_changed.connect(self.status_bar.show_state)
        for runner_page in self.runner_pages.values():
            # A job writes in the language in which it started.
            runner_page.runner.busy_changed.connect(
                self.navigation.language_switch.setDisabled
            )
        self.navigation.page_requested.connect(self.navigate)
        self.navigation.about_requested.connect(self.show_about)
        self.shortcuts = {}
        self._add_shortcuts()
        self.active_page = "lookup"
        self._display_page("lookup")
        self.lookup_screen.term_entry.setFocus()
        language_manager.changed.connect(self.refresh_language)
        self.refresh_language()
        # Create the native handle to read the real frame margins.
        self.winId()
        screen = QApplication.primaryScreen()
        if screen is not None:
            self.windowHandle().setScreen(screen)
            self._fit_initial_screen()

    def refresh_language(self):
        demo = app_state.settings.demo is not None
        self.setWindowTitle(text("app.demo_title", name=APP_NAME) if demo else APP_NAME)

    def _add_shortcuts(self):
        for number, page in enumerate(PAGES, 1):
            self._add_shortcut(f"Ctrl+{number}", lambda page=page: self.navigate(page))
        self._add_shortcut("F1", self.show_about)
        for keys, action in (
            ("Ctrl+O", "select_input_file"),
            ("F5", "start_execution"),
            ("Esc", "stop"),
            ("Ctrl+S", "save"),
        ):
            self._add_shortcut(keys, lambda action=action: self._run_on_page(action))

    def _add_shortcut(self, keys, callback):
        shortcut = QShortcut(QKeySequence(keys), self)
        shortcut.activated.connect(callback)
        self.shortcuts[keys] = shortcut

    def _run_on_page(self, action):
        """Ignore the shortcuts that the active page does not have."""
        callback = getattr(self.pages[self.active_page], action, None)
        if callback is not None:
            callback()

    @staticmethod
    def _scroll(widget):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setMinimumSize(0, 0)
        scroll.setWidget(widget)
        return scroll

    def _fit_initial_screen(self):
        handle = self.windowHandle()
        screen = handle.screen()
        if screen is None:
            return
        placement = calculate_window_geometry(
            screen.availableGeometry(), handle.frameMargins()
        )
        self.setMinimumSize(placement.minimum_width, placement.minimum_height)
        self.resize(placement.width, placement.height)
        self.move(placement.x, placement.y)

    def showEvent(self, event):  # noqa: N802 - Qt contract
        super().showEvent(event)
        if self._initial_position_pending:
            self._initial_position_pending = False
            self._fit_initial_screen()

    def show_about(self):
        dialog = AboutDialog(self, colors=self.theme_manager.colors)
        dialog.open()
        return dialog

    def navigate(self, page):
        if self._closing or self._pending_page is not None:
            self.navigation.set_active(self.active_page)
            return
        if page == self.active_page:
            return
        source = self.pages[self.active_page]
        self._pending_page = page
        self.navigation.set_active(self.active_page)

        def complete():
            destination = self._pending_page
            self._pending_page = None
            if not self._closing and destination is not None:
                self._display_page(destination)

        dispose = getattr(source, "request_disposal", None)
        if dispose is not None:
            dispose(complete)
        else:
            complete()

    def _display_page(self, page):
        self.page_stack.setCurrentWidget(self.page_containers[page])
        self.navigation.set_active(page)
        self.active_page = page
        self.status_bar.show_state("")
        activate = getattr(self.pages[page], "activate", None)
        if activate is not None:
            activate()

    def closeEvent(self, event):  # noqa: N802 - Qt contract
        if self._can_close:
            event.accept()
            return
        event.ignore()
        if self._closing:
            return
        self._closing = True
        self._pending_page = None
        self._closing_pages = set(self.runner_pages)

        def closed(page):
            self._closing_pages.discard(page)
            if not self._closing_pages:
                self._can_close = True
                QTimer.singleShot(0, self.close)

        for name, runner_page in self.runner_pages.items():
            runner_page.request_disposal(lambda name=name: closed(name))


class Application:
    """Create the QApplication only when the program really starts."""

    def __init__(self, argv=None, settings=None):
        app = QApplication.instance()
        if not isinstance(app, QApplication):
            app = QApplication(sys.argv if argv is None else argv)
        self.qt_app = app
        self.theme_manager = ThemeManager(self.qt_app, settings)
        self.qt_app.setWindowIcon(app_icon())
        language_manager.translate_qt()
        self.window = MainWindow(self.theme_manager)

    def run(self):
        self.window.show()
        return self.qt_app.exec()
