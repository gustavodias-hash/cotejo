"""Labels with links that the mouse and the keyboard can open."""

from html import escape

from PySide6.QtCore import Qt

from core.i18n import text
from ui.theme import label

AUTHOR_NAME = "Gustavo Abreu Dias"
AUTHOR_URL = "https://github.com/gustavodias-hash"
SOURCE_URL = f"{AUTHOR_URL}/cotejo"


def link(url, name, colors):
    """A label keeps the link color it was created with, so it goes in the text."""
    return f'<a style="color: {colors["primary"]}" href="{escape(url)}">{name}</a>'


def author_text(colors):
    return text("app.built_by", author=link(AUTHOR_URL, AUTHOR_NAME, colors))


def source_link(colors):
    return link(SOURCE_URL, text("app.source_code"), colors)


def link_label(role="body", *, wrap=True):
    widget = label("", role, wrap=wrap)
    widget.setOpenExternalLinks(True)
    widget.setTextInteractionFlags(
        Qt.TextInteractionFlag.LinksAccessibleByMouse
        | Qt.TextInteractionFlag.LinksAccessibleByKeyboard
    )
    return widget
