"""Window with the version, the author and the source code."""

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from core.i18n import text
from cotejo import __version__
from ui.icons import app_icon
from ui.language import language_manager
from ui.theme import CONTROL, LIGHT_COLORS, SPACE, label
from ui.widgets.links import author_text, link_label, source_link

APP_NAME = "Cotejo"


class AboutDialog(QDialog):
    def __init__(self, parent=None, *, colors=LIGHT_COLORS):
        super().__init__(parent)
        self.colors = colors
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setFixedWidth(400)

        icon = QLabel()
        icon.setPixmap(app_icon().pixmap(QSize(48, 48)))
        self.version = label(f"{APP_NAME} {__version__}", "heading")
        self.author = link_label()
        self.source = link_label()
        self.description = label("")
        self.privacy = label("")
        self.close_button = QPushButton()
        self.close_button.setMinimumHeight(CONTROL["button"])
        self.close_button.clicked.connect(self.close)

        texts = QVBoxLayout()
        texts.setSpacing(SPACE["xs"])
        texts.addWidget(self.version)
        texts.addWidget(self.description)
        texts.addSpacing(SPACE["sm"])
        texts.addWidget(self.privacy)
        texts.addSpacing(SPACE["sm"])
        texts.addWidget(self.author)
        texts.addWidget(self.source)
        body = QHBoxLayout()
        body.setSpacing(SPACE["md"])
        body.addWidget(icon, alignment=Qt.AlignmentFlag.AlignTop)
        body.addLayout(texts, 1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(*([SPACE["md"]] * 4))
        layout.setSpacing(SPACE["md"])
        layout.addLayout(body)
        layout.addWidget(self.close_button, alignment=Qt.AlignmentFlag.AlignRight)
        language_manager.changed.connect(self.refresh_language)
        self.refresh_language()

    def refresh_language(self):
        self.setWindowTitle(text("about.title", name=APP_NAME))
        self.author.setText(author_text(self.colors))
        self.source.setText(f"{source_link(self.colors)}  ·  {text('app.license')}")
        self.description.setText(text("about.description"))
        self.privacy.setText(text("about.privacy"))
        self.close_button.setText(text("about.close"))
