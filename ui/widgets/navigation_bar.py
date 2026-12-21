"""Tabs of the screens, with the theme and the "Sobre" window on the right."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QButtonGroup, QFrame, QHBoxLayout, QPushButton

from ui.theme import CONTROL, SPACE, Theme

PAGES = (
    ("lookup", "Consulta"),
    ("documents", "Documentos"),
    ("history", "Histórico"),
    ("settings", "Configurações"),
)


class NavigationBar(QFrame):
    page_requested = Signal(str)
    about_requested = Signal()

    def __init__(self, parent=None, *, theme_manager):
        super().__init__(parent)
        self.setObjectName("navigation")
        self.setFixedHeight(CONTROL["navigation"])
        self.theme_manager = theme_manager
        layout = QHBoxLayout(self)
        layout.setContentsMargins(SPACE["sm"], 0, SPACE["sm"], 0)
        layout.setSpacing(0)

        self.group = QButtonGroup(self)
        self.buttons = {}
        for number, (key, text) in enumerate(PAGES, 1):
            button = self._button(text, "tab")
            button.setCheckable(True)
            button.setToolTip(f"Ctrl+{number}")
            button.clicked.connect(
                lambda checked=False, page=key: self.page_requested.emit(page)
            )
            self.group.addButton(button)
            self.buttons[key] = button
            layout.addWidget(button)
        layout.addStretch()

        self.theme_button = self._button("", "flat")
        self.theme_button.clicked.connect(theme_manager.toggle)
        layout.addWidget(self.theme_button)
        self.about_button = self._button("Sobre", "flat")
        self.about_button.setToolTip("F1")
        self.about_button.clicked.connect(lambda: self.about_requested.emit())
        layout.addWidget(self.about_button)
        theme_manager.changed.connect(self.refresh_theme)
        self.refresh_theme()

    @staticmethod
    def _button(text, role):
        button = QPushButton(text)
        button.setProperty("role", role)
        button.setFixedHeight(CONTROL["navigation"])
        return button

    def refresh_theme(self):
        light = self.theme_manager.current == Theme.LIGHT
        self.theme_button.setText("Tema escuro" if light else "Tema claro")

    def set_active(self, page):
        self.buttons[page].setChecked(True)
