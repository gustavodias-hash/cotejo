import tempfile
import unittest
import zipfile
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from demo import spreadsheets
from demo.dataset import NOTICE, PRODUCTS
from services.item_reader import ENGINES, ItemSheetError, read_items
from services.spreadsheet_guard import check_spreadsheet

EAN = "2000000000008"


class ItemReaderTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)

    def read(self, *rows):
        path = self.directory / "itens.xlsx"
        frame = pd.DataFrame(rows, dtype=object)
        frame.to_excel(path, index=False, header=False, engine="openpyxl")
        return read_items(path)

    def test_header_may_come_after_a_title_and_use_other_names(self):
        sheet = self.read(
            ["Lista de compras", None, None],
            ["Código de Barras", "PRODUTO", "estoque minimo"],
            [EAN, "Caneta", 5],
        )
        (item,) = sheet.items
        self.assertEqual((item.line, item.ean, item.description), (3, EAN, "Caneta"))
        self.assertEqual(item.minimum_stock, Decimal(5))
        self.assertIsNone(item.current_stock)

    def test_numeric_ean_recovers_zeros_and_invalid_one_falls_back(self):
        sheet = self.read(
            ["EAN", "SKU", "DESCRIÇÃO"],
            [12345678905, None, None],
            ["2000000000009", 1050, "Lápis"],
        )
        self.assertEqual(sheet.items[0].ean, "0012345678905")
        self.assertEqual(sheet.items[1].ean, "")
        self.assertTrue(sheet.items[1].ean_rejected)
        self.assertEqual(sheet.items[1].sku, "1050")
        self.assertEqual(len(sheet.warnings), 1)
        self.assertIn("Linha 3", sheet.warnings[0])

    def test_quantities_accept_the_brazilian_format(self):
        sheet = self.read(
            ["SKU", "ESTOQUE ATUAL", "ESTOQUE MÍNIMO", "CONSUMO DIÁRIO"],
            ["A", "1.250", "10,5", 0.5],
            ["B", "muito", -3, None],
        )
        first, second = sheet.items
        self.assertEqual(first.current_stock, Decimal(1250))
        self.assertEqual(first.minimum_stock, Decimal("10.5"))
        self.assertEqual(first.daily_usage, Decimal("0.5"))
        self.assertIsNone(second.current_stock)
        self.assertIsNone(second.minimum_stock)
        self.assertEqual(len(sheet.warnings), 2)

    def test_blank_rows_and_rows_without_identity_are_skipped(self):
        sheet = self.read(
            ["EAN", "ESTOQUE ATUAL"], [None, None], ["x", 5], [EAN, 5], [" ", " "]
        )
        self.assertEqual([item.line for item in sheet.items], [4])
        self.assertEqual(len(sheet.warnings), 1)

    def test_unusable_files_are_explained(self):
        with self.assertRaisesRegex(ItemSheetError, "coluna EAN"):
            self.read(["A", "B"], [1, 2])
        with self.assertRaisesRegex(ItemSheetError, "não foi encontrada"):
            read_items(self.directory / "ausente.xlsx")
        with self.assertRaisesRegex(ItemSheetError, "XLSX, XLS ou ODS"):
            read_items(self.directory / "itens.csv")
        damaged = self.directory / "quebrada.xls"
        damaged.write_bytes(b"texto")
        with self.assertRaisesRegex(ItemSheetError, "não pôde ser lida"):
            read_items(damaged)


class SheetLimitTests(unittest.TestCase):
    """Files made here: big when read, but small and quick to write."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)

    def replace_entry(self, extension, entry, content):
        """Copy a sample with one of its internal files changed."""
        sample = spreadsheets.SAMPLES_DIRECTORY / (
            spreadsheets.SIMPLE_LIST
            if extension == ".ods"
            else spreadsheets.REPLENISHMENT
        )
        path = self.directory / f"itens{extension}"
        with (
            zipfile.ZipFile(sample) as source,
            zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as target,
        ):
            for name in source.namelist():
                target.writestr(name, content if name == entry else source.read(name))
        return path

    def xlsx(self, rows, before=""):
        namespace = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
        return self.replace_entry(
            ".xlsx",
            "xl/worksheets/sheet1.xml",
            f'{before}<worksheet xmlns="{namespace}"><sheetData>{rows}'
            "</sheetData></worksheet>",
        )

    def ods(self, rows):
        names = " ".join(
            f'xmlns:{name}="urn:oasis:names:tc:opendocument:xmlns:{name}:1.0"'
            for name in ("office", "table", "text")
        )
        return self.replace_entry(
            ".ods",
            "content.xml",
            f"<office:document-content {names}><office:body><office:spreadsheet>"
            f'<table:table table:name="Itens">{rows}</table:table>'
            "</office:spreadsheet></office:body></office:document-content>",
        )

    @staticmethod
    def ods_row(text, row_repeat=1, column_repeat=1):
        return (
            f'<table:table-row table:number-rows-repeated="{row_repeat}">'
            f'<table:table-cell table:number-columns-repeated="{column_repeat}"'
            f' office:value-type="string"><text:p>{text}</text:p></table:table-cell>'
            "</table:table-row>"
        )

    def assert_refused(self, path, message):
        """Refused by the check, before pandas opens the file."""
        with patch("services.item_reader.pd.read_excel") as read:
            with self.assertRaisesRegex(ItemSheetError, message):
                read_items(path)
        read.assert_not_called()

    def test_file_above_20_mb(self):
        for extension in ENGINES:
            path = self.directory / f"grande{extension}"
            with path.open("wb") as file:
                file.truncate(20 * 1024 * 1024 + 1)
            with self.subTest(extension=extension):
                self.assert_refused(path, "limite de 20 MB")

    def test_content_that_expands_above_200_mb(self):
        megabyte = bytes(1024 * 1024)
        for extension in (".xlsx", ".ods"):
            path = self.directory / f"bomba{extension}"
            with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as z:
                with z.open("content.xml", "w") as entry:
                    for _ in range(201):
                        entry.write(megabyte)
            self.assertLess(path.stat().st_size, 2 * 1024 * 1024)
            with self.subTest(extension=extension):
                self.assert_refused(path, "descompactado, passa do limite de 200 MB")

    def test_more_than_100_thousand_rows(self):
        cell = "<row><c><v>1</v></c></row>"
        check_spreadsheet(self.xlsx(cell * 100_000))
        self.assert_refused(self.xlsx(cell * 100_001), "limite de 100 mil linhas")
        self.assert_refused(
            self.xlsx('<row r="100001"><c r="A100001"><v>1</v></c></row>'), "100 mil"
        )
        check_spreadsheet(self.ods(self.ods_row("SKU", 100_000)))
        self.assert_refused(self.ods(self.ods_row("SKU", 100_001)), "100 mil")

    def test_rows_missed_by_the_check_are_not_cut_in_silence(self):
        path = self.xlsx("<row><c><v>1</v></c></row>" * 11)
        with (
            patch("services.item_reader.check_spreadsheet"),
            patch("services.item_reader.MAXIMUM_ROWS", 10),
            self.assertRaisesRegex(ItemSheetError, "100 mil linhas"),
        ):
            read_items(path)

    def test_blank_rows_at_the_end_do_not_count(self):
        blank = (
            '<table:table-row table:number-rows-repeated="1048000">'
            '<table:table-cell table:number-columns-repeated="16384"/>'
            "</table:table-row>"
        )
        path = self.ods(self.ods_row("SKU") + self.ods_row("FER-001") + blank)
        self.assertEqual([item.sku for item in read_items(path).items], ["FER-001"])

    def test_wide_rows_and_entities_cannot_fill_the_memory(self):
        wide = '<row><c r="XFD1"><v>1</v></c></row>' * 2000
        self.assert_refused(self.xlsx(wide), "colunas demais")
        self.assert_refused(self.ods(self.ods_row("x", 1, 10**9)), "colunas demais")
        doctype = '<!DOCTYPE x [<!ENTITY a "aaaaaaaaaa">]>'
        self.assert_refused(self.xlsx("", doctype), "não pôde ser lida")


class SampleTests(unittest.TestCase):
    def test_committed_samples_are_readable_and_carry_the_notice(self):
        expected = {
            spreadsheets.REPLENISHMENT: 25,
            spreadsheets.SIMPLE_LIST: len(PRODUCTS),
            spreadsheets.DOCUMENTS: 10,
        }
        for name, count in expected.items():
            with self.subTest(sample=name):
                path = spreadsheets.SAMPLES_DIRECTORY / name
                self.assertEqual(len(read_items(path).items), count)
                engine = ENGINES[path.suffix]
                frame = pd.read_excel(path, header=None, nrows=1, engine=engine)
                self.assertEqual(frame.iloc[0, 0], NOTICE)

    def test_generator_produces_the_same_items(self):
        with tempfile.TemporaryDirectory() as directory:
            spreadsheets.write_samples(directory)
            for path in Path(directory).iterdir():
                committed = spreadsheets.SAMPLES_DIRECTORY / path.name
                with self.subTest(sample=path.name):
                    self.assertEqual(read_items(path), read_items(committed))


if __name__ == "__main__":
    unittest.main()
