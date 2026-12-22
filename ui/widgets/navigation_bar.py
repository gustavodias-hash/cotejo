"""Tabs of the screens, with the language, the theme and "About" on the right."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QButtonGroup, QFrame, QHBoxLayout, QPushButton, QWidget

from core.i18n import Language, text
from ui.language import language_manager
from ui.theme import CONTROL, SPACE, Theme

# Each screen and the key of its name.
PAGES = {
    "lookup": "nav.lookup",
    "documents": "nav.documents",
    "history": "nav.history",
    "settings": "nav.settings",
}
# Short and whole name of each language, always written in that language.
LANGUAGES = {
    Language.ENGLISH: ("EN", "English"),
    Language.PORTUGUESE: ("PT", "Português (Brasil)"),
}


class LanguageSwitch(QWidget):
    """The languages side by side; the active one is marked like a tab."""

    def __init__(self, parent=None):
        super().__init__(parent)
        # As tall as a tab, so the mark of the active one is not cut.
        self.setFixedHeight(CONTROL["navigation"])
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.group = QButtonGroup(self)
        self.buttons = {}
        for language, (short, name) in LANGUAGES.items():
            button = navigation_button("tab", short)
            button.setCheckable(True)
            button.setAccessibleName(name)
            button.setToolTip(name)
            button.clicked.connect(
                lambda checked=False, language=language: language_manager.choose(
                    language
                )
            )
            self.group.addButton(button)
            self.buttons[language] = button
            layout.addWidget(button)
        language_manager.changed.connect(self.refresh_language)
        self.refresh_language()

    def refresh_language(self):
        self.setAccessibleName(text("nav.language"))
        self.buttons[language_manager.current].setChecked(True)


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
        for number, key in enumerate(PAGES, 1):
            button = navigation_button("tab")
            button.setCheckable(True)
            button.setToolTip(f"Ctrl+{number}")
            button.clicked.connect(
                lambda checked=False, page=key: self.page_requested.emit(page)
            )
            self.group.addButton(button)
            self.buttons[key] = button
            layout.addWidget(button)
        layout.addStretch()

        self.language_switch = LanguageSwitch()
        layout.addWidget(self.language_switch)
        self.theme_button = navigation_button("flat")
        self.theme_button.clicked.connect(theme_manager.toggle)
        layout.addWidget(self.theme_button)
        self.about_button = navigation_button("flat")
        self.about_button.setToolTip("F1")
        self.about_button.clicked.connect(lambda: self.about_requested.emit())
        layout.addWidget(self.about_button)
        theme_manager.changed.connect(self.refresh_theme)
        language_manager.changed.connect(self.refresh_language)
        self.refresh_language()

    def refresh_language(self):
        for key, button in self.buttons.items():
            button.setText(text(PAGES[key]))
        self.about_button.setText(text("nav.about"))
        self.refresh_theme()

    def refresh_theme(self):
        light = self.theme_manager.current == Theme.LIGHT
        self.theme_button.setText(
            text("nav.dark_theme" if light else "nav.light_theme")
        )

    def set_active(self, page):
        self.buttons[page].setChecked(True)


def navigation_button(role, text=""):
    button = QPushButton(text)
    button.setProperty("role", role)
    button.setFixedHeight(CONTROL["navigation"])
    return button
