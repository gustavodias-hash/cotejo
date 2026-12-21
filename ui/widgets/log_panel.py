"""Activity log as a console, with a level filter and export."""

from PySide6.QtGui import QColor, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)

from core.activity_log import LogLevel, export_log
from ui.theme import SPACE, label, mono_font
from ui.widgets.controls import action_button, chain_focus, combobox, group_updates

LEVEL_COLORS = {
    LogLevel.INFO: "text_secondary",
    LogLevel.WARNING: "warning",
    LogLevel.ERROR: "danger",
}
LEVEL_WIDTH = max(len(level) for level in LogLevel)
FILTERS = (
    ("Todos os níveis", tuple(LogLevel)),
    ("Avisos e erros", (LogLevel.WARNING, LogLevel.ERROR)),
    ("Só erros", (LogLevel.ERROR,)),
)
EXPORT_TYPES = "Planilha CSV (*.csv);;Texto (*.txt)"


class LogPanel(QWidget):
    """One entry per line, in columns: time, level and message."""

    def __init__(self, theme_manager, placeholder="", parent=None):
        super().__init__(parent)
        self.theme_manager = theme_manager
        self.entries = []
        self._waiting = []
        self._timer = group_updates(self, self.show_waiting)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        bar = QHBoxLayout()
        bar.setContentsMargins(SPACE["inner"], SPACE["xs"], SPACE["inner"], SPACE["xs"])
        bar.setSpacing(SPACE["sm"])
        bar.addWidget(label("Registro", "section"), 1)
        self.notice = label("", "muted", wrap=False)
        bar.addWidget(self.notice)
        self.filter = combobox("Níveis mostrados no registro")
        self.filter.addItems([text for text, _levels in FILTERS])
        self.filter.setMinimumWidth(150)
        self.filter.currentIndexChanged.connect(self.refresh)
        bar.addWidget(self.filter)
        self.export_button = action_button("Exportar", self.export)
        self.export_button.setAccessibleName("Exportar o registro")
        bar.addWidget(self.export_button)
        self.clear_button = action_button("Limpar", self.clear)
        self.clear_button.setAccessibleName("Limpar o registro")
        bar.addWidget(self.clear_button)
        for widget in (self.filter, self.export_button, self.clear_button):
            widget.setFixedHeight(26)
        layout.addLayout(bar)

        self.editor = QPlainTextEdit()
        self.editor.setObjectName("console")
        self.editor.setReadOnly(True)
        self.editor.setTabChangesFocus(True)
        self.editor.setFont(mono_font())
        self.editor.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.editor.setMinimumHeight(64)
        self.editor.setPlaceholderText(placeholder)
        self.editor.setAccessibleName("Registro da execução")
        layout.addWidget(self.editor, 1)
        chain_focus((self.filter, self.export_button, self.clear_button, self.editor))
        theme_manager.changed.connect(self.refresh)
        self._refresh_buttons()

    def clear(self):
        self.entries.clear()
        self.refresh()

    def append(self, entry):
        self.entries.append(entry)
        self._waiting.append(entry)
        if not self._timer.isActive():
            self._timer.start()

    def show_waiting(self):
        if self._waiting:
            self._show_entries(self._waiting)
            self._waiting.clear()
            self._refresh_buttons()

    def text(self):
        self.show_waiting()
        return self.editor.toPlainText()

    def refresh(self):
        self._waiting.clear()
        self.editor.clear()
        self._show_entries(self.entries)
        self._refresh_buttons()

    def export(self):
        path, _filter = QFileDialog.getSaveFileName(
            self, "Exportar registro", "registro.csv", EXPORT_TYPES
        )
        if not path:
            return
        try:
            export_log(self.entries, path)
        except OSError:
            self.notice.setText("O arquivo não pôde ser gravado.")
            return
        self.notice.setText("Registro exportado.")

    def _show_entries(self, entries):
        """Write all of them as one edit: the layout is calculated only once."""
        _text, levels = FILTERS[self.filter.currentIndex()]
        styles = {}
        for token in ("text_primary", *LEVEL_COLORS.values()):
            styles[token] = QTextCharFormat()
            styles[token].setForeground(QColor(self.theme_manager.colors[token]))
        cursor = QTextCursor(self.editor.document())
        cursor.movePosition(QTextCursor.MoveOperation.End)
        first = self.editor.document().isEmpty()
        cursor.beginEditBlock()
        for entry in entries:
            if entry.level not in levels:
                continue
            if not first:
                cursor.insertBlock()
            first = False
            level = f"{entry.level.value:<{LEVEL_WIDTH}}  "
            cursor.insertText(f"{entry.time:%H:%M:%S}  ", styles["text_secondary"])
            cursor.insertText(level, styles[LEVEL_COLORS[entry.level]])
            cursor.insertText(entry.message, styles["text_primary"])
        cursor.endEditBlock()
        bar = self.editor.verticalScrollBar()
        bar.setValue(bar.maximum())

    def _refresh_buttons(self):
        has_entries = bool(self.entries)
        self.notice.clear()
        self.export_button.setEnabled(has_entries)
        self.clear_button.setEnabled(has_entries)
