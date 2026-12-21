"""Labels with links that the mouse and the keyboard can open."""

from html import escape

from PySide6.QtCore import Qt

from ui.theme import label

AUTHOR_NAME = "Gustavo Abreu Dias"
AUTHOR_URL = "https://github.com/gustavodias-hash"
SOURCE_URL = f"{AUTHOR_URL}/cotejo"


def link(url, text, colors):
    """A label keeps the link color it was created with, so it goes in the text."""
    return f'<a style="color: {colors["primary"]}" href="{escape(url)}">{text}</a>'


def link_label(text="", role="body", *, wrap=True):
    widget = label(text, role, wrap=wrap)
    widget.setOpenExternalLinks(True)
    widget.setTextInteractionFlags(
        Qt.TextInteractionFlag.LinksAccessibleByMouse
        | Qt.TextInteractionFlag.LinksAccessibleByKeyboard
    )
    return widget
