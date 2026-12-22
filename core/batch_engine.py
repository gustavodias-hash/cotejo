"""Run a processor over every item, with progress and cooperative stop."""

import logging
from collections.abc import Callable, Sequence
from typing import Protocol

from core.activity_log import ActivityLog
from core.i18n import format_number, text
from core.models import Item

logger = logging.getLogger(__name__)


class BatchResource(Protocol):
    """What stays open during the whole batch, such as a portal session."""

    def start(self) -> None: ...

    def close(self) -> None: ...


class ItemProcessor(Protocol):
    def start(self) -> None: ...

    def process(self, item: Item) -> None: ...


class BatchEngine:
    """Open the resource, process each item and always close the resource.

    A cancel exception ends the batch quietly, a fatal one reaches the caller
    and any other is logged before the next item.
    """

    def __init__(
        self,
        resource: BatchResource,
        processor: ItemProcessor,
        log: ActivityLog,
        progress: Callable[[int, int], None],
        cancel_exceptions: tuple[type[Exception], ...] = (),
        fatal_exceptions: tuple[type[Exception], ...] = (),
    ):
        self.resource = resource
        self.processor = processor
        self.log = log
        self.progress = progress
        self.cancel_exceptions = cancel_exceptions
        self.fatal_exceptions = fatal_exceptions
        self.stop_requested = False
        self.processed = 0

    def run(self, items: Sequence[Item]) -> None:
        if not items:
            self.log.warning(text("batch.no_items"))
            return

        try:
            if not self.stop_requested:
                self.resource.start()
                self.processor.start()
                self.progress(0, len(items))
            for item in items:
                if self.stop_requested:
                    break
                self._process(item)
                self.processed += 1
                self.progress(self.processed, len(items))
        except self.cancel_exceptions:
            self.stop_requested = True
        finally:
            self.resource.close()

        if self.stop_requested:
            done = format_number(self.processed)
            self.log.warning(text.count("batch.stopped", len(items), done=done))
        else:
            self.log.info(text.count("batch.completed", self.processed))

    def stop(self) -> None:
        self.stop_requested = True

    def _process(self, item: Item) -> None:
        try:
            self.processor.process(item)
        except (*self.cancel_exceptions, *self.fatal_exceptions):
            raise
        except Exception:
            logger.debug("Item on line %s failed", item.line, exc_info=True)
            self.log.error(text("batch.item_failed", row=item.line))
