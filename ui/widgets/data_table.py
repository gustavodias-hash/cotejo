"""Read-only table with semantic colors that follow the theme."""

from dataclasses import dataclass

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QFontMetrics, QPainter
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QTableWidget
from PySide6.QtWidgets import QTableWidgetItem as Item

from ui.theme import CONTROL, SPACE, mono_font

PLACEHOLDER_WIDTH = 440


@dataclass(frozen=True)
class Column:
    """``sample`` sets the first width; the column without one takes the rest.

    Numbers go to the right. Numbers and codes use the monospaced font.
    """

    title: str
    sample: str = ""
    number: bool = False
    code: bool = False

    @property
    def mono(self):
        return self.number or self.code

    @property
    def alignment(self):
        side = (
            Qt.AlignmentFlag.AlignRight if self.number else Qt.AlignmentFlag.AlignLeft
        )
        return side | Qt.AlignmentFlag.AlignVCenter


@dataclass(frozen=True)
class Cell:
    """``tone`` is success, warning or danger. The text always says the same."""

    text: str
    tone: str = ""


class DataTable(QTableWidget):
    def __init__(self, columns, theme_manager, name, placeholder=""):
        super().__init__(0, len(columns))
        self.columns = columns
        self.theme_manager = theme_manager
        self._cells = []
        self.setAccessibleName(name)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setShowGrid(False)
        self.setWordWrap(False)
        self.setTabKeyNavigation(False)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setMinimumHeight(110)
        self.verticalHeader().hide()
        self.verticalHeader().setDefaultSectionSize(CONTROL["row"])
        self._prepare_header()
        self.set_placeholder(placeholder)
        theme_manager.changed.connect(self.refresh_theme)

    def _prepare_header(self):
        header = self.horizontalHeader()
        header.setHighlightSections(False)
        header.setMinimumSectionSize(48)
        mono, plain = QFontMetrics(mono_font()), self.fontMetrics()
        for index, column in enumerate(self.columns):
            title = Item(column.title)
            title.setTextAlignment(column.alignment)
            self.setHorizontalHeaderItem(index, title)
            if not column.sample:
                header.setSectionResizeMode(index, QHeaderView.ResizeMode.Stretch)
                continue
            metrics = mono if column.mono else plain
            width = max(
                metrics.horizontalAdvance(column.sample),
                plain.horizontalAdvance(column.title),
            )
            self.setColumnWidth(index, width + 2 * SPACE["inner"] + 2)

    def set_rows(self, rows):
        """Replace the content; each value is a text or a :class:`Cell`."""
        self.clearSelection()
        self.setRowCount(0)
        self._cells = []
        for row in rows:
            self.append_row(row)

    def append_row(self, values):
        cells = [v if isinstance(v, Cell) else Cell(str(v)) for v in values]
        row = self.rowCount()
        self.insertRow(row)
        self._cells.append(cells)
        for index, (column, cell) in enumerate(zip(self.columns, cells)):
            item = Item(cell.text)
            item.setToolTip(cell.text)
            item.setTextAlignment(column.alignment)
            if column.mono:
                item.setFont(mono_font())
            self.setItem(row, index, item)
            self._paint(item, cell)

    def texts(self):
        return [[cell.text for cell in row] for row in self._cells]

    def set_placeholder(self, text, tone="text_secondary"):
        """Say what is missing in the middle of an empty table."""
        self.placeholder = text
        self._placeholder_tone = tone
        self.setAccessibleDescription(text)
        self.viewport().update()

    def refresh_theme(self):
        for row, cells in enumerate(self._cells):
            for column, cell in enumerate(cells):
                self._paint(self.item(row, column), cell)

    def paintEvent(self, event):  # noqa: N802 - Qt contract
        super().paintEvent(event)
        if self.rowCount() or not self.placeholder:
            return
        area = self.viewport().rect()
        width = min(PLACEHOLDER_WIDTH, area.width() - 2 * SPACE["md"])
        box = QRect((area.width() - width) // 2, 0, width, area.height())
        painter = QPainter(self.viewport())
        painter.setPen(QColor(self.theme_manager.colors[self._placeholder_tone]))
        painter.drawText(
            box,
            Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
            self.placeholder,
        )
        painter.end()

    def _paint(self, item, cell):
        if cell.tone:
            item.setForeground(QColor(self.theme_manager.colors[cell.tone]))
