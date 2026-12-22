"""Supplier lookups: one item typed by hand or a whole spreadsheet."""

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from config.settings import Connection
from core.batch_engine import BatchEngine
from core.changes import find_changes
from core.i18n import format_moment, format_number, text
from core.models import Item, item_from_term
from core.results import ItemResult
from operations.context import OperationCancelledError, OperationContext, Outcome
from portals.supplier.processor import SupplierProcessor
from services.history_service import (
    CANCELLED,
    COMPLETED,
    FAILED,
    HistoryService,
    SavedRun,
    collect_offers,
)
from services.item_reader import ItemSheetError, read_items
from services.portal_service import PortalCancelledError
from services.supplier_pool import SupplierPool, SuppliersUnavailableError
from services.workbook_service import RunReport, write_workbook

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class BatchRequest:
    input_file: str | Path
    output_path: str | Path
    connections: Sequence[Connection]
    data_directory: Path
    notice: str = ""


@dataclass(frozen=True)
class BatchResult:
    report: RunReport
    path: Path


def run_manual(
    context: OperationContext, term: str, connections: Sequence[Connection]
) -> Outcome[ItemResult]:
    """Look up one EAN, SKU or description in every supplier."""
    pool = SupplierPool(connections, context.log, context.cancel_event)
    try:
        context.check_cancelled()
        pool.start()
        item = item_from_term(term)
        result = ItemResult(item, pool.find_offers(item))
        context.check_cancelled()
        if not any(offer.found for offer in result.offers):
            return Outcome("empty")
        return Outcome(data=result)
    except OperationCancelledError, PortalCancelledError:
        return Outcome(CANCELLED)
    except SuppliersUnavailableError as exc:
        return Outcome(FAILED, error=str(exc))
    except Exception:
        logger.debug("Manual lookup failed", exc_info=True)
        return Outcome(FAILED, error=text("batch.lookup_failed"))
    finally:
        pool.close()


def run_batch(context: OperationContext, request: BatchRequest) -> Outcome[BatchResult]:
    """Process the spreadsheet, write the workbook and save the run.

    An interruption or a failure still delivers the items already answered.
    """
    started_at = datetime.now()
    try:
        context.check_cancelled()
        sheet = read_items(request.input_file)
        for warning in sheet.warnings:
            context.log.warning(warning)
        if not sheet.items:
            return Outcome(FAILED, error=text("batch.nothing_to_look_up"))

        status, error, results = _query_items(context, sheet.items, request.connections)
        answered = any(offer.found for result in results for offer in result.offers)
        if not results or (error and not answered):
            return Outcome(status, error=error)
        data = _deliver(context, request, started_at, status, results)
        return Outcome(status, data=data, error=error)
    except OperationCancelledError:
        return Outcome(CANCELLED)
    except ItemSheetError as exc:
        return Outcome(FAILED, error=str(exc))
    except OSError:
        logger.debug("Result not saved", exc_info=True)
        return Outcome(FAILED, error=text("batch.not_saved"))
    except Exception:
        logger.debug("Batch failed", exc_info=True)
        return Outcome(FAILED, error=text("batch.lookup_failed"))


def _query_items(
    context: OperationContext, items: Sequence[Item], connections: Sequence[Connection]
) -> tuple[str, str, list[ItemResult]]:
    pool = SupplierPool(connections, context.log, context.cancel_event)
    processor = SupplierProcessor(pool, context.log, context.item)
    engine = BatchEngine(
        pool,
        processor,
        context.log,
        context.progress,
        cancel_exceptions=(PortalCancelledError,),
        fatal_exceptions=(SuppliersUnavailableError,),
    )
    context.install_engine(engine)
    try:
        engine.run(items)
    except SuppliersUnavailableError as exc:
        return FAILED, str(exc), processor.results
    status = CANCELLED if engine.stop_requested else COMPLETED
    return status, "", processor.results


def _deliver(
    context: OperationContext,
    request: BatchRequest,
    started_at: datetime,
    status: str,
    results: Sequence[ItemResult],
) -> BatchResult:
    history = HistoryService(request.data_directory)
    previous = history.last_completed()
    input_name = Path(request.input_file).name
    report = RunReport(
        started_at=started_at,
        input_name=input_name,
        suppliers=tuple(c.profile.label for c in request.connections),
        results=tuple(results),
        changes=tuple(find_changes(previous.offers, results)) if previous else (),
        previous_run=previous.started_at if previous else None,
        interrupted=status != COMPLETED,
        notice=request.notice,
    )

    path = write_workbook(report, request.output_path)
    if path != Path(request.output_path):
        context.log.warning(text("batch.file_in_use", name=path.name))
    context.log.info(text("batch.saved", name=path.name))
    if previous is not None:
        date = format_moment(previous.started_at)
        count = format_number(len(report.changes))
        context.log.info(text("batch.changes_since", date=date, count=count))

    history.save(
        SavedRun(
            started_at=started_at,
            status=status,
            input_name=input_name,
            suppliers=report.suppliers,
            item_count=len(results),
            offers=collect_offers(results),
            changes=report.changes,
            result_path=str(path.resolve()),
        )
    )
    return BatchResult(report, path)
