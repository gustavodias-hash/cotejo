"""Documents portal: download, first page, demo printing and real printing."""

import gzip
import io
import unittest
from unittest.mock import patch

from pypdf import PdfReader

from config.profile import DocumentKind
from core.activity_log import LogLevel
from core.models import Item
from demo import spreadsheets
from demo.dataset import PRODUCTS, SUPPLIER_A, SUPPLIER_B, catalog
from demo.i18n import notice
from demo.site import Response
from operations.context import OperationContext
from operations.documents import load_printers, run_batch
from portals.documents.processor import FolderDelivery, PrinterDelivery
from services.documents_portal_service import DocumentsPortalService
from services.portal_service import PortalServiceError
from services.printing_service import PrintFailureReason, PrintingError
from tests.support import PortalTestCase

SAMPLE = spreadsheets.sample_path("documents")
CATALOG_PATHS = {SUPPLIER_A: ("POST", "/catalogo"), SUPPLIER_B: ("GET", "/shop")}


def pdf_text(content):
    pages = PdfReader(io.BytesIO(content)).pages
    return len(pages), "\n".join(page.extract_text() for page in pages)


class DocumentsPortalServiceTests(PortalTestCase):
    def service(self, name, **limits):
        service = DocumentsPortalService(self.connection(name, **limits), self.log)
        self.addCleanup(service.close)
        service.start()
        return service

    def test_both_documents_of_both_portals(self):
        entry = catalog(SUPPLIER_A)[0]
        for name in (SUPPLIER_A, SUPPLIER_B):
            service = self.service(name)
            for kind, title in (
                (DocumentKind.QUOTE, "Cotação"),
                (DocumentKind.DATASHEET, "Ficha técnica"),
            ):
                with self.subTest(supplier=name, kind=kind):
                    content = service.fetch_document(Item(ean=entry.product.ean), kind)
                    pages, text = pdf_text(content)
                    self.assertEqual(pages, 2)
                    self.assertIn(title, text)
                    self.assertIn(entry.product.ean, text)
                    self.assertIn(notice(), text)

    def test_missing_product_or_document_gives_none(self):
        service = self.service(SUPPLIER_A)
        without_quote = next(e for e in catalog(SUPPLIER_A) if not e.has_quote)
        for item in (Item(sku="AUSENTE"), Item(ean=without_quote.product.ean)):
            self.assertIsNone(service.fetch_document(item, DocumentKind.QUOTE))

    def test_content_that_is_not_a_pdf_is_refused(self):
        service = self.service(SUPPLIER_A)
        with patch("demo.site.build_quote", return_value=b"<html></html>"):
            with self.assertRaisesRegex(PortalServiceError, "não é um PDF"):
                service.fetch_document(Item(ean=PRODUCTS[0].ean), DocumentKind.QUOTE)

    def test_huge_pdf_is_refused_even_when_compressed(self):
        service = self.service(SUPPLIER_A)
        content = b"%PDF-" + bytes(25 * 1024 * 1024)
        packed = Response(
            gzip.compress(content, 1), headers={"Content-Encoding": "gzip"}
        )
        self.assertLess(len(packed.body), 1024 * 1024)
        for answer in (Response(content), packed):
            with patch("demo.site.SupplierSite._pdf", return_value=answer):
                with self.assertRaisesRegex(PortalServiceError, "limite de 25 MB"):
                    service.fetch_document(
                        Item(ean=PRODUCTS[0].ean), DocumentKind.QUOTE
                    )


class DocumentsBatchTests(PortalTestCase):
    def run_sample(self, delivery, name=SUPPLIER_A, on_log=None, **limits):
        def receive(event, payload):
            if event == "log":
                self.log.entries.append(payload)
                if on_log is not None:
                    on_log(payload)

        self.context = OperationContext(receive)
        return run_batch(
            self.context,
            SAMPLE,
            self.connection(name, **limits),
            DocumentKind.QUOTE,
            delivery,
        )

    def expected_counts(self, name):
        """Different documents to deliver and rows left without one."""
        with_quote = {e.product.ean for e in catalog(name) if e.has_quote}
        wanted = [row[0] for row in spreadsheets.document_rows("pt-BR")]
        missing = [ean for ean in wanted if ean not in with_quote]
        return len(with_quote & set(wanted)), len(missing)

    def test_demo_printing_saves_only_the_first_pages(self):
        for name in (SUPPLIER_A, SUPPLIER_B):
            with self.subTest(name=name):
                target = self.directory / name
                outcome = self.run_sample(
                    FolderDelivery(target, first_page_only=True), name
                )
                files = list(target.iterdir())
                self.assertEqual(outcome.status, "completed")
                self.assertEqual(outcome.data.total, 10)
                self.assertEqual(
                    (outcome.data.delivered, outcome.data.missing),
                    self.expected_counts(name),
                )
                self.assertEqual(len(files), outcome.data.delivered)
                for path in files:
                    self.assertEqual(pdf_text(path.read_bytes())[0], 1)
        self.assertIn("item repetido", self.log.text)
        self.assertIn("cotação não encontrada", self.log.text)

    def test_complete_files_can_be_saved(self):
        self.run_sample(FolderDelivery(self.directory / "pdf"))
        path = next((self.directory / "pdf").iterdir())
        self.assertEqual(pdf_text(path.read_bytes())[0], 2)

    def test_printer_receives_one_page_and_the_file_is_removed(self):
        printed = []

        def fake_print(path, printer):
            with open(path, "rb") as file:
                printed.append((path, printer, pdf_text(file.read())[0]))

        with patch("portals.documents.processor.print_pdf", fake_print):
            outcome = self.run_sample(PrinterDelivery("Impressora sintética"))
        self.assertEqual(len(printed), outcome.data.delivered)
        for path, printer, pages in printed:
            self.assertEqual((printer, pages), ("Impressora sintética", 1))
            with self.assertRaises(FileNotFoundError):
                open(path, "rb")

    def test_printing_failure_is_logged_and_the_batch_goes_on(self):
        failure = PrintingError(PrintFailureReason.PRINTER_UNAVAILABLE)
        with patch("portals.documents.processor.print_pdf", side_effect=failure):
            outcome = self.run_sample(PrinterDelivery(None))
        self.assertEqual(outcome.status, "completed")
        self.assertEqual(outcome.data.delivered, 0)
        self.assertIn("Não há impressora instalada.", self.log.text)

    def test_cancellation_keeps_what_was_delivered(self):
        def stop(entry):
            if "1ª página salva" in entry.message:
                self.context.cancel()

        target = self.directory / "parcial"
        outcome = self.run_sample(FolderDelivery(target, True), on_log=stop)
        self.assertEqual(outcome.status, "cancelled")
        self.assertEqual(outcome.data.delivered, 1)
        self.assertEqual(len(list(target.iterdir())), 1)

    def test_batch_ends_when_the_portal_stops_answering(self):
        self.portals[SUPPLIER_A].fail_next("POST", "/catalogo", status=503, times=9)
        outcome = self.run_sample(FolderDelivery(self.directory), max_attempts=1)
        self.assertEqual(outcome.status, "error")
        self.assertIn("indisponível", outcome.error)
        self.assertEqual(len(self.requests_to(SUPPLIER_A, "POST", "/catalogo")), 3)
        self.assertEqual(len(self.log.messages(LogLevel.ERROR)), 2)


class PrinterDiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.context = OperationContext(lambda *_event: None)

    def test_printers_and_default(self):
        with (
            patch("operations.documents.printing_supported", return_value=True),
            patch("operations.documents.list_printers", return_value=["A", "B"]),
            patch("operations.documents.get_default_printer", return_value="B"),
        ):
            self.assertEqual(load_printers(self.context).data, (["A", "B"], "B"))

    def test_other_systems_get_an_explanation(self):
        with patch("operations.documents.printing_supported", return_value=False):
            outcome = load_printers(self.context)
        self.assertEqual(outcome.data, ([], None))
        self.assertIn("somente no Windows", outcome.error)


if __name__ == "__main__":
    unittest.main()
