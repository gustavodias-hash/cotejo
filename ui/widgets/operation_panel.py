"""Buttons, progress and outcome of one operation."""

from PySide6.QtWidgets import QHBoxLayout, QProgressBar, QVBoxLayout, QWidget

from ui.theme import SPACE, label, mono_font, set_message
from ui.widgets.controls import action_button


def format_number(value):
    return f"{value:,}".replace(",", ".")


class OperationPanel(QWidget):
    """The stop button and the progress exist only while something runs."""

    def __init__(self, execute, stop, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(SPACE["sm"])

        buttons = QHBoxLayout()
        buttons.setSpacing(SPACE["sm"])
        self.execute_button = action_button("Iniciar lote", execute, "primary")
        self.execute_button.setToolTip("F5")
        self.stop_button = action_button("Interromper", stop, "danger")
        self.stop_button.setToolTip("Esc")
        buttons.addWidget(self.execute_button)
        buttons.addWidget(self.stop_button)
        buttons.addStretch()
        layout.addLayout(buttons)

        meter = QHBoxLayout()
        meter.setSpacing(SPACE["sm"])
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setAccessibleName("Progresso da operação")
        self.count = label("", "muted", wrap=False)
        self.count.setProperty("mono", True)
        self.count.setFont(mono_font())
        meter.addWidget(self.progress, 1)
        meter.addWidget(self.count)
        layout.addLayout(meter)

        self.status = label("", "neutral")
        self.status.setAccessibleName("Situação da operação")
        layout.addWidget(self.status)
        self.set_progress(0, 0)
        self.set_busy(False)

    def set_status(self, text, role="neutral"):
        set_message(self.status, text, role)

    def set_progress(self, done, total):
        """Move at every item. The total is 0 until the spreadsheet is read."""
        # A range from 0 to 0 would start an endless animation.
        self.progress.setRange(0, max(1, total))
        self.progress.setValue(done)
        text = f"{format_number(done)} de {format_number(total)}"
        self.count.setText(text if total else "")

    def set_busy(self, busy, measured=True):
        """Without a measure, as in the search of one item, show no progress."""
        self.execute_button.setEnabled(not busy)
        self.stop_button.setEnabled(busy)
        self.stop_button.setVisible(busy)
        for widget in (self.progress, self.count):
            widget.setVisible(busy and measured)
