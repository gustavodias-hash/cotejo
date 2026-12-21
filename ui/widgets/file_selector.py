"""Spreadsheet field: drop a file on it or click it to choose one."""

from functools import partial
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QSizePolicy, QVBoxLayout

from core.app_state import app_state
from operations.items import count_items
from services.item_reader import ENGINES
from ui.operation_runner import OperationRunner
from ui.theme import SPACE, label, restyle, set_message
from ui.widgets.controls import action_button

SPREADSHEETS = "Planilhas (*.xlsx *.xls *.ods)"
EMPTY_TITLE = "Arraste a planilha para cá"
EMPTY_DETAIL = "ou clique para escolher: .xlsx, .xls ou .ods"
WRONG_TYPE = "Este arquivo não é uma planilha .xlsx, .xls ou .ods."
# Room for a message of two lines.
DROPZONE_HEIGHT = 108
WRONG_COUNT = "Solte uma planilha por vez."


def samples_directory():
    """Open the dialogs next to the sample spreadsheets in the demo mode."""
    demo = app_state.settings.demo
    return str(demo.samples_directory) if demo is not None else ""


def format_size(size):
    return f"{max(1, round(size / 1024))} KB"


def format_count(count):
    return "1 item" if count == 1 else f"{count} itens"


class FileSelector(QFrame):
    """The items are counted in the background, so a bad file is refused early."""

    def __init__(self, choose, parent=None):
        super().__init__(parent)
        self.path = ""
        self.error = ""
        self._choose = choose
        self._pending = False
        self.runner = OperationRunner(self)
        self.runner.finished.connect(self._show_count)
        self.setObjectName("dropzone")
        self.setAcceptDrops(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Ctrl+O")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(
            SPACE["inner"], SPACE["sm"], SPACE["inner"], SPACE["sm"]
        )
        layout.setSpacing(SPACE["xs"])
        self.title = label("", "section", wrap=False)
        self.title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.detail = label("", "muted")
        layout.addWidget(self.title)
        layout.addWidget(self.detail)
        buttons = QHBoxLayout()
        buttons.setSpacing(SPACE["sm"])
        self.change_button = action_button("Trocar", choose)
        self.remove_button = action_button("Remover", self.clear)
        for button in (self.change_button, self.remove_button):
            button.setMinimumHeight(24)
            button.setCursor(Qt.CursorShape.ArrowCursor)
            buttons.addWidget(button)
        buttons.addStretch()
        layout.addLayout(buttons)
        layout.addStretch()
        self.setFixedHeight(DROPZONE_HEIGHT)
        self.clear()

    @property
    def file_name(self):
        return Path(self.path).name

    def clear(self):
        self.set_path("")

    def set_path(self, path):
        had_focus = self.remove_button.hasFocus()
        self.path = str(path)
        self.error = ""
        filled = bool(self.path)
        self.setProperty("filled", filled)
        restyle(self)
        for button in (self.change_button, self.remove_button):
            button.setVisible(filled)
        self._show_name()
        set_message(self.detail, "Lendo…" if filled else EMPTY_DETAIL, "muted")
        self.setAccessibleName(
            f"Planilha de itens: {self.file_name}"
            if filled
            else "Escolher a planilha de itens"
        )
        if had_focus:
            self.setFocus()
        self._count()

    def refuse(self, message):
        """Explain a problem inside the field and keep the choice as it was."""
        self.error = message
        set_message(self.detail, message, "error")

    def clear_error(self):
        """Drop a warning about a missing file, not about the chosen one."""
        if self.error and not self.path:
            self.clear()

    def _show_name(self):
        name = self.file_name if self.path else EMPTY_TITLE
        room = max(40, self.width() - 3 * SPACE["md"])
        self.title.setText(
            self.title.fontMetrics().elidedText(
                name, Qt.TextElideMode.ElideMiddle, room
            )
        )
        self.title.setToolTip(self.path)

    def _count(self):
        # Another file may be chosen while the previous one is still being read.
        self._pending = self.runner.busy and bool(self.path)
        if self.path and not self.runner.busy:
            self._counted = self.path
            self.runner.start("count", partial(count_items, input_file=self.path))

    def _show_count(self, outcome):
        if self._pending:
            self._count()
            return
        if self._counted != self.path or outcome.status == "cancelled":
            return
        if outcome.error:
            self.refuse(outcome.error)
            return
        size = format_size(Path(self.path).stat().st_size)
        set_message(self.detail, f"{format_count(outcome.data)} · {size}", "muted")

    def resizeEvent(self, event):  # noqa: N802 - Qt contract
        super().resizeEvent(event)
        self._show_name()

    def mouseReleaseEvent(self, event):  # noqa: N802 - Qt contract
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(
            event.position().toPoint()
        ):
            self._choose()

    def keyPressEvent(self, event):  # noqa: N802 - Qt contract
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self._choose()
        elif event.key() == Qt.Key.Key_Delete and self.path:
            self.clear()
        else:
            super().keyPressEvent(event)

    def dragEnterEvent(self, event):  # noqa: N802 - Qt contract
        if any(url.isLocalFile() for url in event.mimeData().urls()):
            event.acceptProposedAction()
            self._set_dragging(True)

    def dragLeaveEvent(self, event):  # noqa: N802 - Qt contract
        self._set_dragging(False)

    def dropEvent(self, event):  # noqa: N802 - Qt contract
        self._set_dragging(False)
        files = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        if len(files) != 1:
            self.refuse(WRONG_COUNT)
        elif Path(files[0]).suffix.lower() not in ENGINES:
            self.refuse(WRONG_TYPE)
        else:
            event.acceptProposedAction()
            self.set_path(files[0])

    def _set_dragging(self, dragging):
        self.setProperty("dragging", dragging)
        restyle(self)
