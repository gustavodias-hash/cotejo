"""Small builders shared by the screens."""

from PySide6.QtWidgets import (
    QComboBox,
    QPushButton,
    QSizePolicy,
    QWidget,
)

from ui.theme import CONTROL, set_message


def action_button(text, callback, role="secondary"):
    button = QPushButton(text)
    button.setProperty("role", role)
    button.setMinimumHeight(CONTROL["button"])
    button.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
    button.clicked.connect(callback)
    return button


def combobox(name):
    box = QComboBox()
    box.setMinimumHeight(CONTROL["field"])
    box.setMinimumWidth(0)
    box.setSizeAdjustPolicy(
        QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
    )
    box.setAccessibleName(name)
    return box


def show_note(note, text="", role="warning"):
    """Explain a problem beside its field; an empty note takes no room."""
    set_message(note, text, role)
    note.setVisible(bool(text))


def chain_focus(widgets):
    """Make the Tab key follow the reading order."""
    widgets = list(widgets)
    for first, second in zip(widgets, widgets[1:]):
        QWidget.setTabOrder(first, second)
