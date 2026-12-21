"""Run a processor over every item, with progress and cooperative stop."""

import logging
from collections.abc import Callable, Sequence

from core.activity_log import ActivityLog
from core.models import Item

logger = logging.getLogger(__name__)


class BatchEngine:
    """Open the resource, process each item and always close the resource.

    A cancel exception ends the batch quietly, a fatal one reaches the caller
    and any other is logged before the next item.
    """

    def __init__(
        self,
        resource,
        processor,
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

    def run(self, items: Sequence[Item]):
        if not items:
            self.log.warning("A planilha não tem itens para processar.")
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
            self.log.warning(
                f"Lote interrompido: {self.processed} de {len(items)} itens."
            )
        else:
            self.log.info(f"Lote concluído: {self.processed} itens.")

    def stop(self):
        self.stop_requested = True

    def _process(self, item):
        try:
            self.processor.process(item)
        except (*self.cancel_exceptions, *self.fatal_exceptions):
            raise
        except Exception:
            logger.debug("Item on line %s failed", item.line, exc_info=True)
            self.log.error(f"Linha {item.line}: item não processado por falha interna.")
