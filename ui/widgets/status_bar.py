"""Bottom bar: state of the page, simulated portals and the credit."""

from PySide6.QtWidgets import QStatusBar

from core.app_state import app_state
from ui.theme import SPACE, label, set_message
from ui.widgets.links import AUTHOR_NAME, AUTHOR_URL, SOURCE_URL, link, link_label

READY = "Pronto"


class StatusBar(QStatusBar):
    def __init__(self, theme_manager, parent=None):
        super().__init__(parent)
        self.theme_manager = theme_manager
        self.demo = app_state.settings.demo is not None
        # Without this, the texts would stop the window from getting narrower.
        self.setMinimumWidth(1)
        self.setContentsMargins(SPACE["sm"], 0, 0, 0)
        self.state = label(READY, "neutral", wrap=False)
        self.mode = label("Modo demo, com dados fictícios", "muted", wrap=False)
        self.portals = link_label(role="muted", wrap=False)
        self.credits = link_label(role="muted", wrap=False)
        for widget in (self.mode, self.portals):
            widget.setContentsMargins(SPACE["inner"], 0, 0, 0)
        self.addWidget(self.state)
        self.addWidget(self.mode)
        self.addWidget(self.portals)
        self.addPermanentWidget(self.credits)
        theme_manager.changed.connect(self.refresh_theme)
        self.refresh_theme()

    def show_state(self, text, role="neutral"):
        set_message(self.state, text or READY, role)
        self._fit()

    def refresh_theme(self):
        colors = self.theme_manager.colors
        self.credits.setText(
            f"Desenvolvido por {link(AUTHOR_URL, AUTHOR_NAME, colors)}"
            f" · {link(SOURCE_URL, 'Código-fonte', colors)}"
        )
        if self.demo:
            settings = app_state.settings
            self.portals.setText(
                "Sites: "
                + " · ".join(
                    link(
                        account.base_url,
                        settings.connection(name).profile.label,
                        colors,
                    )
                    for name, account in settings.demo.accounts.items()
                )
            )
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
