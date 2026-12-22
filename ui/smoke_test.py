"""Open the real program, check it and close it: ``main.py --smoke-test``.

It runs off screen, with the simulated portals and a temporary folder. In the
packaged program it also proves that no module or data file was left out.
"""

import importlib
import os
import sys
import tempfile
import traceback
from pathlib import Path

from config.paths import APPLICATION_DIRECTORY

ERROR_FILE = APPLICATION_DIRECTORY / "smoke-test-error.log"
CLOSE_TIMEOUT_MILLISECONDS = 15_000


class SmokeTestError(Exception):
    pass


def run():
    """Return 0 or 1. The packaged program has no console, so errors go to a file."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    ERROR_FILE.unlink(missing_ok=True)
    try:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as directory:
            _check_program(Path(directory))
    except Exception:
        ERROR_FILE.write_text(traceback.format_exc(), encoding="utf-8")
        return 1
    return 0


def _require(condition, message):
    if not condition:
        raise SmokeTestError(message)


def _check_program(directory):
    from core.app_state import app_state
    from demo.runtime import start_demo

    settings = app_state.settings
    portals = start_demo(settings, directory, latency=0)
    try:
        _check_vault()
        _check_batch(settings, directory)
        _check_window(directory)
    finally:
        portals.stop()


def _check_vault():
    """Find the backend of Windows by itself, as the program does.

    It only reads a name that does not exist: nothing is written in the vault.
    """
    if sys.platform != "win32":
        return
    import keyring

    from config import vault

    backend = type(keyring.get_keyring()).__name__
    _require(backend == "WinVaultKeyring", f"Wrong vault: {backend}.")
    _require(vault.is_available(), "The vault is not available.")
    password = keyring.get_password("Cotejo smoke test", "smoke test")
    _require(password is None, "The vault has an unexpected password.")


def _check_batch(settings, directory):
    from core.i18n import Language
    from demo.spreadsheets import SAMPLES, sample_path
    from operations.context import OperationContext
    from operations.lookup import BatchRequest, run_batch
    from services.item_reader import ENGINES, read_items

    for engine in ENGINES.values():
        importlib.import_module(engine)
    for language in Language:
        for name in SAMPLES:
            sample = sample_path(name, language)
            _require(sample.is_file(), f"The sample {sample.name} is missing.")
            _require(read_items(sample).items, f"No items in {sample.name}.")

    output = directory / "smoke-test.xlsx"
    outcome = run_batch(
        OperationContext(lambda *_event: None),
        BatchRequest(
            input_file=sample_path("documents"),
            output_path=output,
            connections=settings.ready_connections(settings.available_profiles()),
            data_directory=settings.data_directory,
            notice=settings.notice,
        ),
    )
    _require(outcome.status == "completed", f"Batch {outcome.status}: {outcome.error}")
    _require(output.is_file(), "The batch wrote no workbook.")


def _check_window(directory):
    from PySide6.QtCore import QSettings, QTimer

    from core.i18n import Language, current_language, text
    from cotejo import __version__
    from ui.application import Application
    from ui.widgets.about_dialog import APP_NAME

    ini_file = str(directory / "theme.ini")
    application = Application(
        ["cotejo"], QSettings(ini_file, QSettings.Format.IniFormat)
    )
    window = application.window
    window.show()
    application.qt_app.processEvents()
    _require(window.isVisible(), "The main window did not open.")
    for language, copy in (
        (Language.PORTUGUESE, "&Copiar"),
        (Language.ENGLISH, "&Copy"),
    ):
        window.navigation.language_switch.buttons[language].click()
        application.qt_app.processEvents()
        _require(current_language() == language, f"{language} was not chosen.")
        title = text("app.demo_title", name=APP_NAME)
        _require(window.windowTitle() == title, "The window title is wrong.")
        name = window.navigation.buttons["lookup"].text()
        _require(name == text("nav.lookup"), f"The window is not in {language}.")
        # The menus of the text fields come from a file of Qt.
        menu = application.qt_app.translate("QWidgetTextControl", "&Copy")
        _require(menu == copy, f"The menus of Qt are not in {language}.")
    _require(window.active_page == "lookup", "The lookup is not the first page.")
    _require(not window.windowIcon().isNull(), "The window icon is missing.")

    about = window.show_about()
    application.qt_app.processEvents()
    _require(__version__ in about.version.text(), "The version is not shown.")
    about.close()

    QTimer.singleShot(0, window.close)
    QTimer.singleShot(CLOSE_TIMEOUT_MILLISECONDS, lambda: application.qt_app.exit(1))
    _require(application.qt_app.exec() == 0, "The main window did not close.")
