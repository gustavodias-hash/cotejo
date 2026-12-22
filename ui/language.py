"""Language of the interface: the choice, the menus of Qt and the live change."""

from collections.abc import Callable
from functools import partial

from PySide6.QtCore import (
    QCoreApplication,
    QLibraryInfo,
    QObject,
    QTranslator,
    Signal,
)

from core.app_state import app_state
from core.i18n import Language, current_language, text, use_language

# Qt writes in English by itself, as in the menu of the text fields.
QT_TRANSLATIONS = {Language.PORTUGUESE: "qtbase_pt_BR"}

# A text ready to show or a function that writes it in the language in use. The
# ready ones come from a job, for example, and cannot be written again.
Phrase = str | Callable[[], str]


def phrase(key: str, **values: object) -> Callable[[], str]:
    """Keep a text of the catalog as a function instead of writing it now."""
    return partial(text, key, **values)


def written(message: Phrase) -> str:
    return message() if callable(message) else message


def rewritable(message: Phrase) -> Phrase:
    """Drop a ready text, which would stay in the previous language."""
    return message if callable(message) else ""


class LanguageManager(QObject):
    """Tell every component to write its own texts again."""

    changed = Signal()

    def __init__(self):
        super().__init__()
        self._translator: QTranslator | None = None

    @property
    def current(self) -> Language:
        return current_language()

    def choose(self, language):
        """Change the language now and keep the choice for the next time."""
        if language != self.current:
            use_language(language)
            self.translate_qt()
            self.changed.emit()
        settings = app_state.settings
        settings.preferences.language = Language(language)
        try:
            settings.save_preferences()
        except OSError:
            # The choice still works until the program closes.
            pass

    def translate_qt(self):
        """Use the texts of Qt itself in the current language."""
        if self._translator is not None:
            QCoreApplication.removeTranslator(self._translator)
            self._translator = None
        name = QT_TRANSLATIONS.get(self.current)
        if name is not None:
            directory = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
            translator = QTranslator()
            if translator.load(name, directory):
                QCoreApplication.installTranslator(translator)
                self._translator = translator


language_manager = LanguageManager()
