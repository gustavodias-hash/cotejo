"""Layouts of the screens: a side panel for the choices and a wide main area."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QSplitter, QVBoxLayout, QWidget

from core.i18n import text
from ui.language import language_manager
from ui.theme import SIDE_PANEL_WIDTH, SPACE


class Page(QWidget):
    """One screen; ``name`` is the one of its tab in the navigation bar."""

    # Key of the name in the catalog.
    title: str

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("page")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        language_manager.changed.connect(self.refresh_language)

    def refresh_language(self):
        """Write every text of the screen; the widgets with a class do their own."""
        self.setAccessibleName(text(self.title))


class SidePanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("side")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setFixedWidth(SIDE_PANEL_WIDTH)
        self.content = QVBoxLayout(self)
        margin = SPACE["md"]
        self.content.setContentsMargins(margin, SPACE["inner"], margin, margin)
        self.content.setSpacing(SPACE["sm"])


def side_by_side(page, side, main):
    layout = QHBoxLayout(page)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(0)
    layout.addWidget(side)
    layout.addWidget(main, 1)


class Areas(QSplitter):
    """The content of each area scrolls, so they use only the room that is left."""

    def sizeHint(self):  # noqa: N802 - Qt contract
        return self.minimumSizeHint()


def stacked(first, second, sizes):
    """Two areas with a divider that can be dragged."""
    splitter = Areas(Qt.Orientation.Vertical)
    splitter.setHandleWidth(5)
    splitter.setChildrenCollapsible(False)
    splitter.addWidget(first)
    splitter.addWidget(second)
    splitter.setStretchFactor(0, sizes[0])
    splitter.setStretchFactor(1, sizes[1])
    splitter.setSizes([size * 1000 for size in sizes])
    return splitter
