"""Activity log as a console, with a level filter and export."""

from PySide6.QtGui import QColor, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)

from core.activity_log import LogEntry, LogLevel, export_log
from core.i18n import text
from ui.language import Phrase, language_manager, phrase, written
from ui.theme import SPACE, label, mono_font
from ui.widgets.controls import (
    action_button,
    chain_focus,
    combobox,
    group_updates,
    rename_items,
    rewrite,
    show_phrase,
)

LEVEL_COLORS = {
    LogLevel.INFO: "text_secondary",
    LogLevel.WARNING: "warning",
    LogLevel.ERROR: "danger",
}
# The arrow and the space around the text.
FILTER_MARGIN = 48
FILTERS = (
    ("log.all", tuple(LogLevel)),
    ("log.warnings", (LogLevel.WARNING, LogLevel.ERROR)),
    ("log.errors", (LogLevel.ERROR,)),
)


class LogPanel(QWidget):
    """One entry per line, in columns: time, level and message."""

    def __init__(self, theme_manager, placeholder: Phrase = "", parent=None):
        super().__init__(parent)
        self.theme_manager = theme_manager
        self.placeholder = placeholder
        self.entries: list[LogEntry] = []
        self._waiting: list[LogEntry] = []
        self._timer = group_updates(self, self.show_waiting)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        bar = QHBoxLayout()
        bar.setContentsMargins(SPACE["inner"], SPACE["xs"], SPACE["inner"], SPACE["xs"])
        bar.setSpacing(SPACE["sm"])
        self.title = label("", "section")
        bar.addWidget(self.title, 1)
        self.notice = label("", "muted", wrap=False)
        bar.addWidget(self.notice)
        self.filter = combobox()
        self.filter.addItems([key for key, _levels in FILTERS])
        self.filter.currentIndexChanged.connect(self.refresh)
        bar.addWidget(self.filter)
        self.export_button = action_button("", self.export)
        bar.addWidget(self.export_button)
        self.clear_button = action_button("", self.clear)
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
        layout.addWidget(self.editor, 1)
        chain_focus((self.filter, self.export_button, self.clear_button, self.editor))
        theme_manager.changed.connect(self.refresh)
        self._refresh_buttons()
        language_manager.changed.connect(self.refresh_language)
        self.refresh_language()

    def refresh_language(self):
        """The lines stay in the language in which they were written."""
        self.title.setText(text("log.title"))
        self.filter.setAccessibleName(text("log.filter_name"))
        names = [text(key) for key, _levels in FILTERS]
        rename_items(self.filter, names)
        longest = max(map(self.filter.fontMetrics().horizontalAdvance, names))
        self.filter.setMinimumWidth(max(150, longest + FILTER_MARGIN))
        self.export_button.setText(text("log.export"))
        self.export_button.setAccessibleName(text("log.export_name"))
        self.clear_button.setText(text("log.clear"))
        self.clear_button.setAccessibleName(text("log.clear_name"))
        self.editor.setPlaceholderText(written(self.placeholder))
        self.editor.setAccessibleName(text("log.area_name"))
        if self.entries:
            # New lines may need a wider column of levels.
            bar = self.editor.verticalScrollBar()
            position = bar.value()
            self.refresh()
            bar.setValue(position)
        rewrite(self.notice)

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
            self, text("log.export_title"), text("file.log"), text("log.export_types")
        )
        if not path:
            return
        try:
            export_log(self.entries, path)
        except OSError:
            show_phrase(self.notice, phrase("log.not_exported"), "muted")
            return
        show_phrase(self.notice, phrase("log.exported"), "muted")

    def _show_entries(self, entries):
        """Write all of them as one edit: the layout is calculated only once."""
        _key, levels = FILTERS[self.filter.currentIndex()]
        styles = {}
        for token in ("text_primary", *LEVEL_COLORS.values()):
            styles[token] = QTextCharFormat()
            styles[token].setForeground(QColor(self.theme_manager.colors[token]))
        cursor = QTextCursor(self.editor.document())
        cursor.movePosition(QTextCursor.MoveOperation.End)
        first = self.editor.document().isEmpty()
        width = self._level_width()
        cursor.beginEditBlock()
        for entry in entries:
            if entry.level not in levels:
                continue
            if not first:
                cursor.insertBlock()
            first = False
            level = f"{entry.label:<{width}}  "
            cursor.insertText(f"{entry.time:%H:%M:%S}  ", styles["text_secondary"])
            cursor.insertText(level, styles[LEVEL_COLORS[entry.level]])
            cursor.insertText(entry.message, styles["text_primary"])
        cursor.endEditBlock()
        bar = self.editor.verticalScrollBar()
        bar.setValue(bar.maximum())

    def _level_width(self):
        """Make room for the levels of this language and of the lines before it."""
        names = {level.label for level in LogLevel}
        return max(map(len, names | {entry.label for entry in self.entries}))

    def _refresh_buttons(self):
        has_entries = bool(self.entries)
        show_phrase(self.notice)
        self.export_button.setEnabled(has_entries)
        self.clear_button.setEnabled(has_entries)
