import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

import pandas as pd

from demo import spreadsheets
from demo.dataset import NOTICE, PRODUCTS
from services.item_reader import ENGINES, ItemSheetError, read_items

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
