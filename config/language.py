"""Language of this run: the argument, the saved choice or the system. No Qt here."""

import locale
import os
import sys
from collections.abc import Mapping

from core.i18n import Language, language_of_system


def saved_language(value: object) -> Language | None:
    """Read the choice of the preferences file, which a person may have edited."""
    try:
        return Language(value) if isinstance(value, str) else None
    except ValueError:
        return None


def system_language_name(
    platform: str = sys.platform, environment: Mapping[str, str] = os.environ
) -> str:
    """Return a name such as pt_BR or en_US.UTF-8, or an empty text."""
    if platform == "win32":
        import ctypes

        identifier = ctypes.windll.kernel32.GetUserDefaultUILanguage()
        return locale.windows_locale.get(identifier, "")
    names = (environment.get(name) for name in ("LC_ALL", "LC_MESSAGES", "LANG"))
    return next((name for name in names if name), "")


def choose_language(
    argument: str | None = None,
    saved: Language | None = None,
    system: str | None = None,
) -> Language:
    """Use the first one that is known; ``system`` is the name given by it."""
    chosen = saved_language(argument) or saved
    if chosen is not None:
        return chosen
    return language_of_system(system_language_name() if system is None else system)
