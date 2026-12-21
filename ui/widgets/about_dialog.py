"""Window with the version, the author and the source code."""

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from cotejo import __version__
from ui.icons import app_icon
from ui.theme import CONTROL, LIGHT_COLORS, SPACE, label
from ui.widgets.links import AUTHOR_NAME, AUTHOR_URL, SOURCE_URL, link, link_label

APP_NAME = "Cotejo"
PRIVACY = (
    "O Cotejo não coleta nem envia dados ao autor, e as senhas ficam no "
    "Gerenciador de Credenciais do Windows ou no arquivo .env do seu próprio "
    "computador."
)


class AboutDialog(QDialog):
    def __init__(self, parent=None, *, colors=LIGHT_COLORS):
        super().__init__(parent)
        self.setWindowTitle(f"Sobre o {APP_NAME}")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setFixedWidth(400)

        icon = QLabel()
        icon.setPixmap(app_icon().pixmap(QSize(48, 48)))
        self.version = label(f"{APP_NAME} {__version__}", "heading")
        self.author = link_label(
            f"Desenvolvido por {link(AUTHOR_URL, AUTHOR_NAME, colors)}"
        )
        self.source = link_label(
            f"{link(SOURCE_URL, 'Código-fonte', colors)}  ·  Licença MIT"
        )
        self.privacy = label(PRIVACY)
        self.close_button = QPushButton("Fechar")
        self.close_button.setMinimumHeight(CONTROL["button"])
        self.close_button.clicked.connect(self.close)

        texts = QVBoxLayout()
        texts.setSpacing(SPACE["xs"])
        texts.addWidget(self.version)
        texts.addWidget(
            label("Consulta estoque, preço e prazo em portais de fornecedores.")
        )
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
