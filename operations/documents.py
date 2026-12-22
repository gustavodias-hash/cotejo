"""Documents portal jobs: printer discovery and batch delivery."""

import logging
from dataclasses import dataclass
from pathlib import Path

from config.profile import DocumentKind
from config.settings import Connection
from core.batch_engine import BatchEngine
from core.i18n import text
from operations.context import OperationCancelledError, OperationContext, Outcome
from portals.documents.processor import Delivery, DocumentsProcessor
from services.documents_portal_service import DocumentsPortalService
from services.item_reader import ItemSheetError, read_items
from services.portal_service import PortalCancelledError, PortalServiceError
from services.printing_service import (
    PrintFailureReason,
    failure_message,
    get_default_printer,
    list_printers,
    printing_supported,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class DocumentsResult:
    delivered: int
    total: int
    # Items left without a document; a repeated item already has its own.
    missing: int


def load_printers(
    context: OperationContext,
) -> Outcome[tuple[list[str], str | None]]:
    """Return the installed printers and the default one."""
    context.check_cancelled()
    if not printing_supported():
        reason = PrintFailureReason.UNSUPPORTED_PLATFORM
        return Outcome(data=([], None), error=failure_message(reason))
    printers = list_printers()
    return Outcome(data=(printers, get_default_printer() if printers else None))


def run_batch(
    context: OperationContext,
    input_file: str | Path,
    connection: Connection,
    kind: DocumentKind,
    delivery: Delivery,
) -> Outcome[DocumentsResult]:
    """Download one document per item and hand it to ``delivery``."""
    try:
        context.check_cancelled()
        sheet = read_items(input_file)
        for warning in sheet.warnings:
            context.log.warning(warning)
        if not sheet.items:
            return Outcome("error", error=text("documents.no_items"))

        service = DocumentsPortalService(connection, context.log, context.cancel_event)
        processor = DocumentsProcessor(service, kind, delivery, context.log)
        engine = BatchEngine(
            service,
            processor,
            context.log,
            context.progress,
            cancel_exceptions=(PortalCancelledError,),
            fatal_exceptions=(PortalServiceError,),
        )
        context.install_engine(engine)
        engine.run(sheet.items)
        total = len(sheet.items)
        missing = total - processor.delivered - processor.repeated
        data = DocumentsResult(processor.delivered, total, missing)
        return Outcome("cancelled" if engine.stop_requested else "completed", data=data)
    except OperationCancelledError:
        return Outcome("cancelled")
    except (ItemSheetError, PortalServiceError) as exc:
        return Outcome("error", error=str(exc))
    except Exception:
        logger.debug("Documents batch failed", exc_info=True)
        return Outcome("error", error=text("documents.failed"))
