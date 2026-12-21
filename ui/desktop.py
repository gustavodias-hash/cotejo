"""Files opened by the operating system, only after a click."""

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices


def open_file(path):
    """Open a file with its default application."""
    return QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
