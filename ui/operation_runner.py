"""Python threads with ordered delivery on the Qt thread and cooperative stop."""

import logging
import threading

from PySide6.QtCore import QObject, Qt, QTimer, Signal, Slot

from core.i18n import text
from operations.context import OperationCancelledError, OperationContext, Outcome

logger = logging.getLogger(__name__)


class _Bridge(QObject):
    delivered = Signal(int, str, object)


def _execute(job, context, bridge, generation):
    """Run a job, which never receives a screen or a widget."""
    try:
        result = job(context)
    except OperationCancelledError:
        result = Outcome("cancelled")
    except Exception:
        logger.debug("Job failed", exc_info=True)
        result = Outcome("error", error=text("operation.failed"))
    bridge.delivered.emit(generation, "terminal", result)


class OperationRunner(QObject):
    log = Signal(object)
    progress = Signal(int, int)
    item = Signal(object)
    finished = Signal(object)
    busy_changed = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.bridge = _Bridge(self)
        self.bridge.delivered.connect(self._receive, Qt.ConnectionType.QueuedConnection)
        self._worker: threading.Thread | None = None
        self.context: OperationContext | None = None
        self.kind: str | None = None
        self._generation = 0
        self._outcome = None
        self._accepting = True
        self._callbacks = []
        self._reap_timer = QTimer(self)
        self._reap_timer.setInterval(50)
        self._reap_timer.timeout.connect(self._reap)

    @property
    def busy(self):
        return self._worker is not None

    def start(self, kind, job):
        if self.busy or not self._accepting:
            return False
        self._generation += 1
        generation = self._generation
        bridge = self.bridge
        self.kind = kind
        self.context = OperationContext(
            lambda event, payload: bridge.delivered.emit(generation, event, payload)
        )
        self._outcome = None
        try:
            self._worker = threading.Thread(
                target=_execute,
                args=(job, self.context, bridge, generation),
                name=f"operation-{kind}",
                daemon=False,
            )
            self._worker.start()
        except Exception:
            self._worker = None
            self.context = None
            self.finished.emit(Outcome("error", error=text("operation.not_started")))
            return True
        self.busy_changed.emit(True)
        return True

    def cancel(self):
        if self.context is not None:
            self.context.cancel()

    def quiesce(self, callback):
        self._accepting = False
        self.cancel()
        if self.busy:
            self._callbacks.append(callback)
        else:
            callback()

    def resume(self):
        if not self.busy:
            self._accepting = True

    @Slot(int, str, object)
    def _receive(self, generation, event, payload):
        if generation != self._generation or not self.busy or self._outcome is not None:
            return
        if event == "log":
            self.log.emit(payload)
        elif event == "progress":
            self.progress.emit(*payload)
        elif event == "item":
            self.item.emit(payload)
        elif event == "terminal":
            self._outcome = payload
            self._reap()

    @Slot()
    def _reap(self):
        # The terminal signal may arrive before Thread.run actually returns.
        # The timer covers only this short gap; there is no polling during work.
        if self._worker is None:
            return
        if self._worker.is_alive():
            self._reap_timer.start()
            return
        self._reap_timer.stop()
        self._worker.join(timeout=0)
        self._worker = None
        self.context = None
        outcome = self._outcome
        self.busy_changed.emit(False)
        self.finished.emit(outcome)
        callbacks, self._callbacks = self._callbacks, []
        for callback in callbacks:
            callback()
