"""Read-only table with semantic colors that follow the theme."""

from dataclasses import dataclass

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QRect, Qt, Signal
from PySide6.QtGui import QColor, QFontMetrics, QPainter
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QTableView

from ui.theme import CONTROL, SPACE, mono_font
from ui.widgets.controls import group_updates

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


class _Rows(QAbstractTableModel):
    """Answer only for the cells on the screen, so a long batch stays light."""

    def __init__(self, columns, theme_manager, parent):
        super().__init__(parent)
        self.columns = columns
        self.theme_manager = theme_manager
        self.rows = []
        # Ready to use, because each painting asks for them hundreds of times.
        font = mono_font()
        self._styles = [
            {
                Qt.ItemDataRole.TextAlignmentRole: column.alignment,
                Qt.ItemDataRole.FontRole: font if column.mono else None,
            }
            for column in columns
        ]

    def rowCount(self, parent=QModelIndex()):  # noqa: N802 - Qt contract
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):  # noqa: N802 - Qt contract
        return 0 if parent.isValid() else len(self.columns)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        column = index.column()
        if role in self._styles[column]:
            return self._styles[column][role]
        cell = self.rows[index.row()][column]
        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole):
            return cell.text
        if role == Qt.ItemDataRole.ForegroundRole and cell.tone:
            return QColor(self.theme_manager.colors[cell.tone])
        return None

    def headerData(  # noqa: N802 - Qt contract
        self, section, orientation, role=Qt.ItemDataRole.DisplayRole
    ):
        if orientation != Qt.Orientation.Horizontal:
            return None
        if role == Qt.ItemDataRole.DisplayRole:
            return self.columns[section].title
        if role == Qt.ItemDataRole.TextAlignmentRole:
            return self.columns[section].alignment
        return None

    def replace(self, rows):
        self.beginResetModel()
        self.rows = rows
        self.endResetModel()

    def extend(self, rows):
        first = len(self.rows)
        self.beginInsertRows(QModelIndex(), first, first + len(rows) - 1)
        self.rows.extend(rows)
        self.endInsertRows()


def _as_cells(values):
    return [v if isinstance(v, Cell) else Cell(str(v)) for v in values]


class DataTable(QTableView):
    selection_changed = Signal()

    def __init__(self, columns, theme_manager, name, placeholder=""):
        super().__init__()
        self.columns = columns
        self.theme_manager = theme_manager
        self._rows = _Rows(columns, theme_manager, self)
        self._waiting = []
        self._timer = group_updates(self, self.show_waiting)
        self.setModel(self._rows)
        self.selectionModel().selectionChanged.connect(
            lambda *_ranges: self.selection_changed.emit()
        )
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
        # The colors are read again at each painting.
        theme_manager.changed.connect(self.viewport().update)

    def _prepare_header(self):
        header = self.horizontalHeader()
        header.setHighlightSections(False)
        header.setMinimumSectionSize(48)
        mono, plain = QFontMetrics(mono_font()), self.fontMetrics()
        for index, column in enumerate(self.columns):
            if not column.sample:
                header.setSectionResizeMode(index, QHeaderView.ResizeMode.Stretch)
                continue
            metrics = mono if column.mono else plain
            width = max(
                metrics.horizontalAdvance(column.sample),
                plain.horizontalAdvance(column.title),
            )
            self.setColumnWidth(index, width + 2 * SPACE["inner"] + 2)

    @property
    def row_count(self):
        return len(self._rows.rows) + len(self._waiting)

    def set_rows(self, rows):
        """Replace the content; each value is a text or a :class:`Cell`."""
        self._waiting.clear()
        self._rows.replace([_as_cells(row) for row in rows])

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

    def set_placeholder(self, text, tone="text_secondary"):
        """Say what is missing in the middle of an empty table."""
        self.placeholder = text
        self._placeholder_tone = tone
        self.setAccessibleDescription(text)
        self.viewport().update()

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
