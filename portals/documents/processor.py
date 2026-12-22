"""Documents portal: download one PDF per item, then print or save it."""

import tempfile
from pathlib import Path
from typing import Protocol

from config.profile import DocumentKind
from core.activity_log import ActivityLog
from core.i18n import text
from core.models import Item
from services.documents_portal_service import DocumentsPortalService
from services.portal_service import PortalServiceError
from services.printing_service import (
    PrintingError,
    extract_first_page,
    pdf_file_name,
    print_pdf,
)

MAX_CONSECUTIVE_FAILURES = 3


class Delivery(Protocol):
    def deliver(self, content: bytes, name: str) -> str | None:
        """Return what was done, or None when the PDF cannot be read."""


class PrinterDelivery:
    """Print the first page."""

    def __init__(self, printer: str | None) -> None:
        self.printer = printer

    def deliver(self, content: bytes, name: str) -> str | None:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as directory:
            page = Path(directory) / name
            if not extract_first_page(content, page):
                return None
            print_pdf(str(page), self.printer)
        return text("documents.printed")


class FolderDelivery:
    """Save the PDF, or only its first page in place of the printer."""

    def __init__(self, directory: str | Path, first_page_only: bool = False) -> None:
        self.directory = Path(directory)
        self.first_page_only = first_page_only

    def deliver(self, content: bytes, name: str) -> str | None:
        self.directory.mkdir(parents=True, exist_ok=True)
        path = self.directory / name
        if not self.first_page_only:
            path.write_bytes(content)
            return text("documents.pdf_saved", name=name)
        if not extract_first_page(content, path):
            return None
        return text("documents.page_saved", name=name)


class DocumentsProcessor:
    def __init__(
        self,
        service: DocumentsPortalService,
        kind: DocumentKind,
        delivery: Delivery,
        log: ActivityLog,
    ) -> None:
        self.service = service
        self.kind = kind
        self.delivery = delivery
        self.log = log
        self.delivered = 0
        self.repeated = 0
        self._seen: set[str] = set()
        self._failures = 0

    def start(self) -> None:
        self.log.info(text("portal.access_confirmed", supplier=self.service.label))

    def process(self, item: Item) -> None:
        if item.key in self._seen:
            self.repeated += 1
            self.log.info(text("documents.repeated", title=item.title))
            return

        try:
            content = self.service.fetch_document(item, self.kind)
        except PortalServiceError as exc:
            self._failures += 1
            if exc.fatal or self._failures >= MAX_CONSECUTIVE_FAILURES:
                raise
            self.log.error(f"{item.title}: {exc}")
            return
        self._failures = 0

        if content is None:
            self.log.warning(text(f"documents.{self.kind}_missing", title=item.title))
            return

        code = item.sku or item.ean or item.description
        name = pdf_file_name(f"{text(f'documents.{self.kind}')} {code}")
        try:
            outcome = self.delivery.deliver(content, name)
        except PrintingError as exc:
            self.log.error(f"{item.title}: {exc}")
            return
        if outcome is None:
            self.log.error(text("documents.unreadable", title=item.title))
            return
        self._seen.add(item.key)
        self.delivered += 1
        self.log.info(text("documents.item_done", title=item.title, outcome=outcome))
