"""Buttons, progress and outcome of one operation."""

from PySide6.QtWidgets import QHBoxLayout, QProgressBar, QVBoxLayout, QWidget

from core.i18n import format_number, text
from ui.language import language_manager
from ui.theme import SPACE, label, mono_font
from ui.widgets.controls import action_button, rewrite, show_phrase


class OperationPanel(QWidget):
    """The stop button and the progress exist only while something runs."""

    def __init__(self, execute, stop, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(SPACE["sm"])

        buttons = QHBoxLayout()
        buttons.setSpacing(SPACE["sm"])
        self.execute_button = action_button("", execute, "primary")
        self.execute_button.setToolTip("F5")
        self.stop_button = action_button("", stop, "danger")
        self.stop_button.setToolTip("Esc")
        buttons.addWidget(self.execute_button)
        buttons.addWidget(self.stop_button)
        buttons.addStretch()
        layout.addLayout(buttons)

        meter = QHBoxLayout()
        meter.setSpacing(SPACE["sm"])
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.count = label("", "muted", wrap=False)
        self.count.setProperty("mono", True)
        self.count.setFont(mono_font())
        meter.addWidget(self.progress, 1)
        meter.addWidget(self.count)
        layout.addLayout(meter)

        self.status = label("", "neutral")
        layout.addWidget(self.status)
        self.set_progress(0, 0)
        self.set_busy(False)
        language_manager.changed.connect(self.refresh_language)
        self.refresh_language()

    def refresh_language(self):
        self.execute_button.setText(text("operation.start"))
        self.stop_button.setText(text("operation.stop"))
        self.progress.setAccessibleName(text("operation.progress_name"))
        self.status.setAccessibleName(text("operation.status_name"))
        rewrite(self.status)
        self.set_progress(*self._progress)

    def set_status(self, message, role="neutral"):
        show_phrase(self.status, message, role)

    def set_progress(self, done, total):
        """Move at every item. The total is 0 until the spreadsheet is read."""
        # A range from 0 to 0 would start an endless animation.
        self.progress.setRange(0, max(1, total))
        self.progress.setValue(done)
        self._progress = (done, total)
        values = {"done": format_number(done), "total": format_number(total)}
        self.count.setText(text("progress.of", **values) if total else "")

    def set_busy(self, busy, measured=True):
        """Without a measure, as in the search of one item, show no progress."""
        self.execute_button.setEnabled(not busy)
        self.stop_button.setEnabled(busy)
        self.stop_button.setVisible(busy)
        for widget in (self.progress, self.count):
            widget.setVisible(busy and measured)
