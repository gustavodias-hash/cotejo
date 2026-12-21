"""Documents portal: download one PDF per item, then print or save it."""

import tempfile
from pathlib import Path

from config.profile import DocumentKind
from core.models import Item
from services.portal_service import PortalServiceError
from services.printing_service import (
    PrintingError,
    extract_first_page,
    pdf_file_name,
    print_pdf,
)

KIND_LABELS = {
    DocumentKind.QUOTE: "Cotação",
    DocumentKind.DATASHEET: "Ficha técnica",
}
MAX_CONSECUTIVE_FAILURES = 3


class PrinterDelivery:
    """Print the first page."""

    def __init__(self, printer):
        self.printer = printer

    def deliver(self, content, name):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as directory:
            page = Path(directory) / name
            if not extract_first_page(content, page):
                return None
            print_pdf(str(page), self.printer)
        return "1ª página impressa"


class FolderDelivery:
    """Save the PDF, or only its first page in place of the printer."""

    def __init__(self, directory, first_page_only=False):
        self.directory = Path(directory)
        self.first_page_only = first_page_only

    def deliver(self, content, name):
        self.directory.mkdir(parents=True, exist_ok=True)
        path = self.directory / name
        if not self.first_page_only:
            path.write_bytes(content)
            return f"PDF salvo ({name})"
        if not extract_first_page(content, path):
            return None
        return f"1ª página salva ({name})"


class DocumentsProcessor:
    def __init__(self, service, kind, delivery, log):
        self.service = service
        self.kind = kind
        self.delivery = delivery
        self.log = log
        self.delivered = 0
        self.repeated = 0
        self._seen = set()
        self._failures = 0

    def start(self):
        self.log.info(f"{self.service.label}: acesso confirmado.")

    def process(self, item: Item):
        if item.key in self._seen:
            self.repeated += 1
            self.log.info(f"{item.title}: item repetido; documento já entregue.")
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

        kind_label = KIND_LABELS[self.kind]
        if content is None:
            self.log.warning(f"{item.title}: {kind_label.lower()} não encontrada.")
            return

        code = item.sku or item.ean or item.description
        name = pdf_file_name(f"{kind_label} {code}")
        try:
            outcome = self.delivery.deliver(content, name)
        except PrintingError as exc:
            self.log.error(f"{item.title}: {exc}")
            return
        if outcome is None:
            self.log.error(f"{item.title}: o PDF recebido não pôde ser lido.")
            return
        self._seen.add(item.key)
        self.delivered += 1
        self.log.info(f"{item.title}: {outcome}.")
