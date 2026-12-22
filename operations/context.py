"""Log, progress, partial results and cooperative stop of one running job."""

import threading
from collections.abc import Callable
from dataclasses import dataclass

from core.activity_log import ActivityLog
from core.batch_engine import BatchEngine
from core.results import ItemResult


@dataclass(frozen=True)
class Outcome[T]:
    """``status`` is completed, cancelled, empty or error."""

    status: str = "completed"
    data: T | None = None
    error: str = ""


class OperationCancelledError(Exception):
    pass


class OperationContext:
    """Carry the stop request to the engine, whenever the engine appears."""

    def __init__(self, emit: Callable[[str, object], None]):
        self.cancel_event = threading.Event()
        self.log = ActivityLog(lambda entry: emit("log", entry))
        self._emit = emit
        self._engine: BatchEngine | None = None

    def progress(self, done: int, total: int) -> None:
        """Count items: in a long batch, 1% would take too long to appear."""
        self._emit("progress", (done, total))

    def item(self, result: ItemResult) -> None:
        """Deliver the result of one item before the batch ends."""
        self._emit("item", result)

    def check_cancelled(self) -> None:
        if self.cancel_event.is_set():
            raise OperationCancelledError()

    def install_engine(self, engine: BatchEngine) -> None:
        # The engine is published before the event is read, and cancel() does the
        # opposite. No order loses the request, and a signal handler can call
        # cancel() because there is no lock to wait for.
        self._engine = engine
        if self.cancel_event.is_set():
            engine.stop()

    def cancel(self) -> None:
        """Ask the job to stop at the next safe point."""
        self.cancel_event.set()
        engine = self._engine
        if engine is not None:
            engine.stop()
