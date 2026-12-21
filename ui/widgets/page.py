"""Layouts of the screens: a side panel for the choices and a wide main area."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QSplitter, QVBoxLayout, QWidget

from ui.theme import SIDE_PANEL_WIDTH, SPACE


class Page(QWidget):
    def __init__(self, name, parent=None):
        super().__init__(parent)
        self.setObjectName("page")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setAccessibleName(name)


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


def stacked(first, second, sizes):
    """Two areas with a divider that can be dragged."""
    splitter = QSplitter(Qt.Orientation.Vertical)
    splitter.setHandleWidth(5)
    splitter.setChildrenCollapsible(False)
    splitter.addWidget(first)
    splitter.addWidget(second)
    splitter.setStretchFactor(0, sizes[0])
    splitter.setStretchFactor(1, sizes[1])
    splitter.setSizes([size * 1000 for size in sizes])
    return splitter
