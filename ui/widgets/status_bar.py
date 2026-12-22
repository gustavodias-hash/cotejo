"""Bottom bar: state of the page, simulated portals and the credit."""

from PySide6.QtWidgets import QStatusBar

from core.app_state import app_state
from core.i18n import text
from ui.language import language_manager, phrase
from ui.theme import SPACE, label
from ui.widgets.controls import rewrite, show_phrase
from ui.widgets.links import author_text, link, link_label, source_link


class StatusBar(QStatusBar):
    def __init__(self, theme_manager, parent=None):
        super().__init__(parent)
        self.theme_manager = theme_manager
        self.demo = app_state.settings.demo is not None
        # Without this, the texts would stop the window from getting narrower.
        self.setMinimumWidth(1)
        self.setContentsMargins(SPACE["sm"], 0, 0, 0)
        self.state = label("", "neutral", wrap=False)
        self.mode = label("", "muted", wrap=False)
        self.portals = link_label(role="muted", wrap=False)
        self.credits = link_label(role="muted", wrap=False)
        for widget in (self.mode, self.portals):
            widget.setContentsMargins(SPACE["inner"], 0, 0, 0)
        self.addWidget(self.state)
        self.addWidget(self.mode)
        self.addWidget(self.portals)
        self.addPermanentWidget(self.credits)
        theme_manager.changed.connect(self.refresh_theme)
        language_manager.changed.connect(self.refresh_language)
        self.show_state("")
        self.refresh_language()

    def show_state(self, message, role="neutral"):
        """Show a phrase; without one, the program is ready."""
        show_phrase(self.state, message or phrase("status.ready"), role)
        self._fit()

    def refresh_language(self):
        rewrite(self.state)
        if not self.state.text():
            self.show_state("")
        self.mode.setText(text("status.demo"))
        self.refresh_theme()

    def refresh_theme(self):
        colors = self.theme_manager.colors
        self.credits.setText(f"{author_text(colors)} · {source_link(colors)}")
        settings = app_state.settings
        if self.demo and settings.demo is not None:
            links = " · ".join(
                link(account.base_url, settings.profile(name).label, colors)
                for name, account in settings.demo.accounts.items()
            )
            self.portals.setText(text("status.sites", links=links))
        self._fit()

    def resizeEvent(self, event):  # noqa: N802 - Qt contract
        super().resizeEvent(event)
        self._fit()

    def _fit(self):
        """Give up the links to the simulated sites first in narrow windows."""
        gap = SPACE["lg"]
        needed = self.state.sizeHint().width() + self.credits.sizeHint().width() + gap
        needed += self.mode.sizeHint().width() + gap if self.demo else 0
        self.mode.setVisible(self.demo and needed <= self.width())
        needed += self.portals.sizeHint().width() + gap
        self.portals.setVisible(self.demo and needed <= self.width())
