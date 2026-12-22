"""Read-only table with semantic colors that follow the theme."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass

from PySide6.QtCore import QEvent, QRect, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFontMetrics,
    QPainter,
    QStandardItem,
    QStandardItemModel,
)
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QTableView, QToolTip

from ui.language import Phrase, language_manager, rewritable, written
from ui.theme import CONTROL, SPACE, mono_font
from ui.widgets.controls import group_updates

PLACEHOLDER_WIDTH = 440


@dataclass(frozen=True)
class Column:
    """``sample`` sets the width; the column without one takes the rest.

    A function returns every long text of the column in the language in use, and
    the longest one counts. Numbers go to the right. Numbers and codes use the
    monospaced font.
    """

    title: Phrase
    sample: str | Callable[[], Iterable[str]] = ""
    number: bool = False
    code: bool = False

    @property
    def samples(self):
        return self.sample() if callable(self.sample) else (self.sample,)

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


class _Rows(QStandardItemModel):
    """Keep the cells inside Qt, which paints them without asking Python.

    A model that answers from Python would wait for the threads of the suppliers
    several times per cell, and the window would stop during a batch.
    """

    def __init__(self, columns, theme_manager, parent):
        super().__init__(0, len(columns), parent)
        self.columns = columns
        self.theme_manager = theme_manager
        self.rows = []
        self._toned = []
        self._mono_font = mono_font()
        for index, column in enumerate(columns):
            header = QStandardItem()
            header.setTextAlignment(column.alignment)
            self.setHorizontalHeaderItem(index, header)
        self.name_columns()

    def name_columns(self):
        for index, column in enumerate(self.columns):
            self.horizontalHeaderItem(index).setText(written(column.title))

    def replace(self, rows):
        self.setRowCount(0)
        self.rows = []
        self._toned = []
        self.extend(rows)

    def extend(self, rows):
        for row in rows:
            self.appendRow([self._item(*pair) for pair in zip(self.columns, row)])
        self.rows.extend(rows)

    def rewrite(self, rows):
        """Change the texts in place, so the selection and the position stay."""
        self.blockSignals(True)
        for line, row in enumerate(rows):
            for index, cell in enumerate(row):
                if cell.text != self.rows[line][index].text:
                    self.item(line, index).setText(cell.text)
        self.blockSignals(False)
        self.rows = rows

    def recolor(self):
        # One painting at the end, instead of one signal per cell.
        self.blockSignals(True)
        for item, tone in self._toned:
            item.setForeground(QColor(self.theme_manager.colors[tone]))
        self.blockSignals(False)

    def _item(self, column, cell):
        item = QStandardItem(cell.text)
        # Text on the left, in the font of the table, is what Qt already does.
        if column.number:
            item.setTextAlignment(column.alignment)
        if column.mono:
            item.setFont(self._mono_font)
        if cell.tone:
            item.setForeground(QColor(self.theme_manager.colors[cell.tone]))
            self._toned.append((item, cell.tone))
        return item


def _as_cells(values):
    return [v if isinstance(v, Cell) else Cell(str(v)) for v in values]


class DataTable(QTableView):
    selection_changed = Signal()

    def __init__(self, columns, theme_manager, name: Phrase, placeholder: Phrase = ""):
        super().__init__()
        self.columns = columns
        self.theme_manager = theme_manager
        self._rows = _Rows(columns, theme_manager, self)
        self._waiting: list[list[Cell]] = []
        self._timer = group_updates(self, self.show_waiting)
        self.setModel(self._rows)
        self.selectionModel().selectionChanged.connect(
            lambda *_ranges: self.selection_changed.emit()
        )
        self.name = name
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
        theme_manager.changed.connect(self._recolor)
        language_manager.changed.connect(self.refresh_language)
        self.set_placeholder("")
        self.refresh_language()
        self.set_placeholder(placeholder)

    def refresh_language(self):
        """The owner of the rows writes them again with :meth:`rewrite_rows`."""
        self.setAccessibleName(written(self.name))
        self._rows.name_columns()
        self._fit_columns()
        self.set_placeholder(rewritable(self._message), self._placeholder_tone)

    def _prepare_header(self):
        header = self.horizontalHeader()
        header.setHighlightSections(False)
        header.setMinimumSectionSize(48)
        for index, column in enumerate(self.columns):
            if not column.sample:
                header.setSectionResizeMode(index, QHeaderView.ResizeMode.Stretch)

    def _fit_columns(self):
        """Make room for the longest text of each column in the language in use."""
        mono, plain = QFontMetrics(mono_font()), self.fontMetrics()
        for index, column in enumerate(self.columns):
            if not column.sample:
                continue
            metrics = mono if column.mono else plain
            width = max(
                plain.horizontalAdvance(written(column.title)),
                *(metrics.horizontalAdvance(sample) for sample in column.samples),
            )
            self.setColumnWidth(index, width + 2 * SPACE["inner"] + 2)

    @property
    def row_count(self):
        return len(self._rows.rows) + len(self._waiting)

    def set_rows(self, rows):
        """Replace the content; each value is a text or a :class:`Cell`."""
        rows = [_as_cells(row) for row in rows]
        self.show_waiting()
        # A batch ends with the rows that it has already shown.
        if rows != self._rows.rows:
            self._rows.replace(rows)

    def rewrite_rows(self, rows):
        """Write the same rows in another language, with the selection as it was."""
        self.show_waiting()
        self._rows.rewrite([_as_cells(row) for row in rows])
        self.viewport().update()

    def append_row(self, values):
        """Add a row to the end, which stays visible."""
        self._waiting.append(_as_cells(values))
        if not self._timer.isActive():
            self._timer.start()

    def show_waiting(self):
        if self._waiting:
            self._rows.extend(self._waiting)
            self._waiting.clear()
            self.scrollToBottom()

    def texts(self):
        self.show_waiting()
        return [[cell.text for cell in row] for row in self._rows.rows]

    def set_placeholder(self, message: Phrase, tone="text_secondary"):
        """Say what is missing in the middle of an empty table."""
        self._message = message
        self._placeholder_tone = tone
        self.placeholder = written(message)
        self.setAccessibleDescription(self.placeholder)
        self.viewport().update()

    def _recolor(self):
        self._rows.recolor()
        self.viewport().update()

    def viewportEvent(self, event):  # noqa: N802 - Qt contract
        """Show the whole text of a cell that may be cut."""
        if event.type() == QEvent.Type.ToolTip:
            text = self.indexAt(event.pos()).data() or ""
            QToolTip.showText(event.globalPos(), text, self.viewport())
            return True
        return super().viewportEvent(event)

    def paintEvent(self, event):  # noqa: N802 - Qt contract
        super().paintEvent(event)
        if self.row_count or not self.placeholder:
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
