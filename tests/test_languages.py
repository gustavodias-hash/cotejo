"""Both languages from end to end, without the interface."""

import contextlib
import csv
import io
import json
import re
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from typing import TypedDict
from unittest.mock import patch

from openpyxl import load_workbook
from pypdf import PdfReader

from config.language import choose_language, system_language_name
from config.preferences import Preferences
from config.settings import ApplicationSettings
from core.changes import ChangeKind
from core.i18n import Language, current_language, use_language
from core.models import Item
from cotejo import cli
from demo.dataset import PRODUCTS, SUPPLIER_A, SUPPLIER_B
from demo.i18n import text as demo_text
from demo.runtime import start_demo
from demo.spreadsheets import SAMPLES, sample_path
from operations.context import OperationContext
from operations.lookup import BatchRequest, run_batch
from services.history_service import HistoryService
from services.item_reader import read_items
from services.portal_service import PortalServiceError
from services.supplier_portal_service import SupplierPortalService
from tests.support import NetworkGuardMixin, PortalTestCase


class Expected(TypedDict):
    sheets: list[str]
    columns: tuple[str, ...]
    situations: set[str]
    best: str
    delimiter: str
    log: list[str]
    done: str
    missing: str
    notice: str
    warehouse: str


EXPECTED: dict[Language, Expected] = {
    Language.ENGLISH: {
        "sheets": ["Summary", "Items", "Comparison", "Changes"],
        "columns": ("ROW", "STATUS", "REORDER POINT", "BEST PRICE"),
        "situations": {"Reorder", "Enough stock", "Not found"},
        "best": "Price",
        "delimiter": ",",
        "log": ["DATE AND TIME", "LEVEL", "MESSAGE"],
        "done": "Batch done: 25 items.",
        "missing": "[error] The item spreadsheet",
        "notice": "FICTIONAL DATA",
        "warehouse": "North DC",
    },
    Language.PORTUGUESE: {
        "sheets": ["Resumo", "Itens", "Comparação", "Mudanças"],
        "columns": ("LINHA", "SITUAÇÃO", "PONTO DE PEDIDO", "MELHOR PREÇO"),
        "situations": {"Repor", "Estoque suficiente", "Não encontrado"},
        "best": "Preço",
        "delimiter": ";",
        "log": ["DATA E HORA", "NÍVEL", "MENSAGEM"],
        "done": "Lote concluído: 25 itens.",
        "missing": "[erro] A planilha de itens",
        "notice": "DADOS FICTÍCIOS",
        "warehouse": "CD Norte",
    },
}


class RestoreLanguageMixin(unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.addCleanup(use_language, current_language())


class LanguageChoiceTests(RestoreLanguageMixin, unittest.TestCase):
    def test_argument_then_saved_choice_then_system(self):
        english, portuguese = Language
        for argument, saved, system, expected in (
            ("en", portuguese, "pt_BR", english),
            ("pt-BR", english, "en_US", portuguese),
            (None, english, "pt_BR", english),
            (None, portuguese, "en_US", portuguese),
            (None, None, "pt_BR", portuguese),
            (None, None, "fr_FR", english),
            (None, None, "", english),
            ("xx", portuguese, "en_US", portuguese),
            ("xx", None, "pt_BR", portuguese),
        ):
            with self.subTest(argument=argument, saved=saved, system=system):
                self.assertEqual(choose_language(argument, saved, system), expected)

    def test_system_language_outside_windows(self):
        for environment, expected in (
            ({"LC_ALL": "pt_BR.UTF-8", "LANG": "en_US.UTF-8"}, "pt_BR.UTF-8"),
            ({"LC_ALL": "", "LC_MESSAGES": "en_GB", "LANG": "pt_BR"}, "en_GB"),
            ({"LANG": "pt_PT.UTF-8"}, "pt_PT.UTF-8"),
            ({}, ""),
        ):
            with self.subTest(environment=environment):
                name = system_language_name("linux", environment)
                self.assertEqual(name, expected)

    def test_this_system_has_a_usable_name(self):
        self.assertIsInstance(system_language_name(), str)

    def test_preferences_keep_the_choice_and_open_the_ones_of_1_1_0(self):
        with tempfile.TemporaryDirectory() as directory:
            Preferences(language=Language.ENGLISH).save(directory)
            path = Path(directory) / "preferences.json"
            self.assertEqual(json.loads(path.read_text("utf-8"))["language"], "en")
            self.assertEqual(Preferences.load(directory).language, "en")

            older = {
                "profiles": [SUPPLIER_B],
                "printer": "Recepção",
                "limits": {SUPPLIER_A: {"requests_per_second": 5, "max_attempts": 2}},
            }
            cases: tuple[dict[str, object], ...] = (
                {},
                {"language": "fr"},
                {"language": 3},
                {"language": []},
            )
            for extra in cases:
                with self.subTest(extra=extra):
                    path.write_text(json.dumps({**older, **extra}), encoding="utf-8")
                    preferences = Preferences.load(directory)
                    self.assertIsNone(preferences.language)
                    self.assertEqual(preferences.profiles, [SUPPLIER_B])
                    self.assertEqual(preferences.printer, "Recepção")
                    self.assertEqual(preferences.limits[SUPPLIER_A].max_attempts, 2)

    def test_run_saved_by_1_1_0_opens_in_both_languages(self):
        run = {
            "started_at": "2026-05-04T08:30:00",
            "status": "completed",
            "input_name": "Execução de exemplo (demo)",
            "suppliers": ["Ferrajuba Suprimentos (demo)"],
            "item_count": 1,
            "result_path": "",
            "offers": [{"item": "sku:a", "supplier": "a", "price": "9.90", "stock": 0}],
            "changes": [
                {
                    "item": "Caneta",
                    "supplier": "Ferrajuba",
                    "kind": kind,
                    "before": "9",
                    "after": "0",
                }
                for kind in ("Preço", "Estoque")
            ],
        }
        with tempfile.TemporaryDirectory() as directory:
            history = HistoryService(directory)
            history.directory.mkdir()
            path = history.directory / "run-20260504-083000-000000.json"
            path.write_text(json.dumps(run), encoding="utf-8")
            (saved,) = history.list_runs()
            self.assertEqual(saved.started_at, datetime(2026, 5, 4, 8, 30))
            price, stock = saved.changes
            self.assertEqual((price.kind, stock.kind), tuple(ChangeKind))
            use_language("en")
            self.assertEqual((price.kind.label, stock.kind.label), ("Price", "Stock"))
            self.assertEqual(stock.highlight.label, "Sold out")
            # The file does not depend on the language of who saves it.
            path.unlink()
            history.save(saved)
            (again,) = history.directory.glob("run-*.json")
            kinds = [c["kind"] for c in json.loads(again.read_text("utf-8"))["changes"]]
            self.assertEqual(kinds, ["Preço", "Estoque"])


class SiteLanguageTests(RestoreLanguageMixin, PortalTestCase):
    def test_names_are_found_in_any_language(self):
        products = PRODUCTS[::7]
        for active in Language:
            use_language(active)
            for supplier in (SUPPLIER_A, SUPPLIER_B):
                service = SupplierPortalService(self.connection(supplier), self.log)
                self.addCleanup(service.close)
                service.start()
                sold = {entry.product for entry in self.portals[supplier].site.entries}
                for product in sold.intersection(products):
                    for searched in Language:
                        name = product.name(searched)
                        with self.subTest(active=active, name=name):
                            offer = service.find_offer(Item(description=name))
                            self.assertEqual(offer.ean, product.ean)
                            self.assertEqual(
                                offer.description.casefold(), name.casefold()
                            )
                            names = [
                                demo_text.texts[active][f"warehouse.{key}"]
                                for key in ("north", "coast")
                            ]
                            self.assertIn(offer.warehouses[0].name, names)

    def test_wrong_password_is_recognized_in_both_languages(self):
        for language in Language:
            use_language(language)
            for supplier in (SUPPLIER_A, SUPPLIER_B):
                with self.subTest(language=language, supplier=supplier):
                    connection = self.connection(supplier)
                    account = connection.account
                    wrong = type(account)(account.base_url, account.username, "wrong")
                    service = SupplierPortalService(
                        type(connection)(connection.profile, wrong), self.log
                    )
                    self.addCleanup(service.close)
                    expected = {"en": "password not accepted", "pt-BR": "não aceitos"}
                    with self.assertRaisesRegex(PortalServiceError, expected[language]):
                        service.start()

    def test_open_portals_follow_a_change_of_language(self):
        site = self.portals[SUPPLIER_A].site
        entry = site.entries[0]
        for language, expected in EXPECTED.items():
            use_language(language)
            page = site.product_page(entry)
            self.assertIn(f'<html lang="{language}">', page)
            self.assertIn(expected["notice"], page)
            self.assertIn(expected["warehouse"], page)
            content = site._find_resource(site.quote_url(entry)).body
            first = PdfReader(io.BytesIO(content)).pages[0].extract_text()
            self.assertIn(expected["notice"], first)
            self.assertIn(entry.product.name(language), first)


class HeadlessLanguageTests(RestoreLanguageMixin, NetworkGuardMixin, unittest.TestCase):
    def setUp(self):
        super().setUp()
        temporary = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.data = self.directory / "data"
        self.output = self.directory / "results.xlsx"

        def start(settings, latency):
            return start_demo(settings, self.data, latency)

        demo = patch("demo.runtime.start_demo", start)
        demo.start()
        self.addCleanup(demo.stop)
        # Of a system in another language, so only the choice counts.
        system = patch("config.language.system_language_name", return_value="fr_FR")
        system.start()
        self.addCleanup(system.stop)

    def run_cli(self, *extra, sample=None):
        sample = sample or sample_path("replenishment")
        arguments = ["batch", "--input", str(sample), "--output", str(self.output)]
        self.stdout, self.stderr = io.StringIO(), io.StringIO()
        with (
            contextlib.redirect_stdout(self.stdout),
            contextlib.redirect_stderr(self.stderr),
        ):
            return cli.main([*arguments, "--demo", *extra])

    def check_batch(self, language):
        expected = EXPECTED[language]
        log = self.directory / "log.csv"
        code = self.run_cli("--lang", language, "--log", str(log))
        self.assertEqual(code, 0, self.stderr.getvalue())
        self.assertIn(f"[info] {expected['done']}", self.stdout.getvalue())

        workbook = load_workbook(self.output)
        self.addCleanup(workbook.close)
        self.assertEqual(workbook.sheetnames, expected["sheets"])
        summary, items, comparison, changes = workbook.worksheets
        titles, *rows = items.iter_rows(values_only=True)
        self.assertLessEqual(set(expected["columns"]), set(titles))
        status = titles.index(expected["columns"][1])
        self.assertLessEqual(expected["situations"], {row[status] for row in rows})
        self.assertEqual(
            list(summary.iter_rows(values_only=True))[-1][1], expected["notice"]
        )

        # Each text of a conditional format is one that the cells really have.
        for sheet, minimum in ((comparison, 3), (changes, 5)):
            formulas = [
                formula
                for cells in sheet.conditional_formatting
                for rule in cells.rules
                for formula in rule.formula
            ]
            compared = set(re.findall(r'="([^"]+)"', " ".join(formulas)))
            self.assertGreaterEqual(len(compared), minimum)
            written = {
                cell for row in sheet.iter_rows(values_only=True) for cell in row
            }
            self.assertGreaterEqual(len(compared & written), 2)
        self.assertIn(expected["best"], written | self.values(comparison))

        with log.open(encoding="utf-8-sig", newline="") as file:
            lines = list(csv.reader(file, delimiter=expected["delimiter"]))
        self.assertEqual(lines[0], expected["log"])
        self.assertTrue(all(len(line) == 3 for line in lines))
        self.assertIn(expected["done"], [line[2] for line in lines])

    @staticmethod
    def values(sheet):
        return {cell for row in sheet.iter_rows(values_only=True) for cell in row}

    def test_whole_batch_in_english(self):
        self.check_batch(Language.ENGLISH)

    def test_whole_batch_in_portuguese(self):
        self.check_batch(Language.PORTUGUESE)

    def test_failures_and_text_log_in_both_languages(self):
        for language, expected in EXPECTED.items():
            with self.subTest(language=language):
                log = self.directory / f"log-{language}.txt"
                code = self.run_cli(
                    *("--lang", language, "--log", str(log)),
                    sample=self.directory / "missing.xlsx",
                )
                self.assertEqual(code, 1)
                self.assertIn(expected["missing"], log.read_text("utf-8"))
                self.assertEqual(
                    self.run_cli("--lang", language, "--profiles", "missing"), 2
                )

    def test_help_and_wrong_arguments_follow_the_language(self):
        for language, expected in (("en", "must end in"), ("pt-BR", "deve terminar")):
            self.output = self.directory / "results.csv"
            with self.assertRaises(SystemExit) as caught:
                self.run_cli("--lang", language)
            self.assertEqual(caught.exception.code, 2)
            self.assertIn(expected, self.stderr.getvalue())
        with self.assertRaises(SystemExit):
            self.run_cli("--lang", "fr")

    def test_argument_is_not_saved_and_saved_choice_is_used(self):
        missing = self.directory / "missing.xlsx"
        self.run_cli("--lang", "pt-BR", sample=missing)
        self.assertIn("A planilha", self.stdout.getvalue())
        self.run_cli(sample=missing)
        self.assertIn("The item spreadsheet", self.stdout.getvalue())

        settings = ApplicationSettings()
        settings.preferences.language = Language.PORTUGUESE
        settings.preferences.save(self.data)
        self.run_cli(sample=missing)
        self.assertIn("A planilha", self.stdout.getvalue())


class CrossedSampleTests(RestoreLanguageMixin, PortalTestCase):
    """The samples of one language with the program in the other one."""

    def outcomes(self, name, language):
        """Say what was found for each item, which never depends on the language."""
        found = []

        def receive(event, payload):
            if event == "item":
                offers = [(o.status, o.ean, o.price, o.stock) for o in payload.offers]
                found.append((payload.item.line, payload.situation, offers))

        outcome = run_batch(
            OperationContext(receive),
            BatchRequest(
                input_file=sample_path(name, language),
                output_path=self.directory / "results.xlsx",
                connections=self.connections(),
                data_directory=self.directory,
                notice="",
            ),
        )
        self.assertEqual(outcome.status, "completed", outcome.error)
        self.assertEqual(len(found), len(read_items(sample_path(name, language)).items))
        return sorted(found, key=lambda item: item[0])

    def check(self, name):
        self.assertIn(name, SAMPLES)
        use_language(Language.ENGLISH)
        expected = self.outcomes(name, Language.ENGLISH)
        for active in Language:
            for language in Language:
                with self.subTest(active=active, sheet=language):
                    use_language(active)
                    self.assertEqual(self.outcomes(name, language), expected)

    def test_replenishment_sample(self):
        self.check("replenishment")

    def test_simple_sample(self):
        self.check("simple")

    def test_documents_sample(self):
        self.check("documents")


if __name__ == "__main__":
    unittest.main()
