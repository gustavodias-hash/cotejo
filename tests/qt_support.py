"""Helpers shared by the interface tests."""

import time

from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication

TIMEOUT_SECONDS = 30


def qt_application() -> QApplication:
    """Return the only QApplication of the process, creating it if needed."""
    app = QApplication.instance()
    return app if isinstance(app, QApplication) else QApplication([])


def wait_until(condition):
    """Process events until ``condition`` is true.

    QTest.qWait() keeps the interpreter lock, which starves the job threads;
    time.sleep() releases it.
    """
    deadline = time.monotonic() + TIMEOUT_SECONDS
    while not condition():
        if time.monotonic() > deadline:
            raise AssertionError("The interface did not reach the expected state.")
        QCoreApplication.processEvents()
        time.sleep(0.002)


def flush_deleted_widgets():
    """Really delete what deleteLater() scheduled.

    processEvents() skips deferred deletions, so old windows would pile up and
    make every later stylesheet change slower.
    """
    QCoreApplication.processEvents()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
