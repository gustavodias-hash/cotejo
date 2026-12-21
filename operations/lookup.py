"""Supplier lookups: one item typed by hand or a whole spreadsheet."""

import logging
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from core.batch_engine import BatchEngine
from core.changes import find_changes
from core.models import item_from_term
from core.results import ItemResult
from operations.context import OperationCancelledError, Outcome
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

INTERNAL_ERROR = "A consulta parou por uma falha interna."


@dataclass(frozen=True)
class BatchRequest:
    input_file: str
    output_path: str
    connections: list
    data_directory: Path
    notice: str = ""


@dataclass(frozen=True)
class BatchResult:
    report: RunReport
    path: Path


def run_manual(context, term, connections):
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
    except (OperationCancelledError, PortalCancelledError):
        return Outcome(CANCELLED)
    except SuppliersUnavailableError as exc:
        return Outcome(FAILED, error=str(exc))
    except Exception:
        logger.debug("Manual lookup failed", exc_info=True)
        return Outcome(FAILED, error=INTERNAL_ERROR)
    finally:
        pool.close()


def run_batch(context, request: BatchRequest) -> Outcome:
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
            return Outcome(FAILED, error="A planilha não tem itens para consultar.")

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
        return Outcome(FAILED, error="A planilha de resultado não pôde ser gravada.")
    except Exception:
        logger.debug("Batch failed", exc_info=True)
        return Outcome(FAILED, error=INTERNAL_ERROR)


def _query_items(context, items, connections):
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


def _deliver(context, request, started_at, status, results):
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
        context.log.warning(
            f"O arquivo de saída estava em uso; o resultado foi para {path.name}."
        )
    context.log.info(f"Planilha de resultado gravada: {path.name}.")
    if previous is not None:
        context.log.info(
            f"Mudanças desde {previous.started_at:%d/%m/%Y %H:%M}: "
            f"{len(report.changes)}."
        )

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
