import tempfile
import unittest
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from openpyxl import Workbook, load_workbook

from core.changes import Change, ChangeKind
from core.models import Item, MatchedBy, OfferStatus
from core.results import ItemResult
from demo.dataset import SUPPLIER_B
from services.workbook_service import RunReport, write_workbook
from tests.support import LABELS, make_offer, missing_offer

SHEETS = ["Resumo", "Itens", "Comparação", "Mudanças"]
STOCK = {
    "current_stock": Decimal(4),
    "minimum_stock": Decimal(10),
    "daily_usage": Decimal(2),
}


def make_report(**changes):
    cheap = make_offer("9.90", 8, matched_by=MatchedBy.EAN, description="Caneta azul")
    fast = make_offer("11.00", 2, supplier=SUPPLIER_B, matched_by=MatchedBy.SKU)
    results = (
        ItemResult(Item(3, "2000000000008", "ESC-1", "Caneta", **STOCK), (cheap, fast)),
        ItemResult(
            Item(4, sku="X"), (missing_offer(), missing_offer(OfferStatus.ERROR))
        ),
    )
    change = Change("Caneta", "Ferrajuba", ChangeKind.PRICE, Decimal(9), Decimal("9.9"))
    values = {
        "started_at": datetime(2026, 5, 4, 8, 30),
        "input_name": "itens.xlsx",
        "suppliers": tuple(LABELS.values()),
        "results": results,
        "changes": (change,),
        "previous_run": datetime(2026, 5, 3, 8, 0),
    }
    return RunReport(**{**values, **changes})


class WorkbookTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / "nova" / "resultado.xlsx"

    def write(self, **changes):
        workbook = load_workbook(write_workbook(make_report(**changes), self.path))
        self.addCleanup(workbook.close)
        return workbook

    @staticmethod
    def rows(sheet):
        titles, *rows = sheet.iter_rows(values_only=True)
        return [dict(zip(titles, row, strict=True)) for row in rows]

    def test_sheets_and_summary(self):
        workbook = self.write(notice="DADOS FICTÍCIOS")
        self.assertEqual(workbook.sheetnames, SHEETS)
        summary = dict(workbook["Resumo"].iter_rows(values_only=True))
        self.assertEqual(summary["Itens consultados"], 2)
        self.assertEqual(summary["Repor"], 1)
        self.assertEqual(summary["Falha na consulta"], 1)
        self.assertEqual(summary["Itens abaixo do estoque mínimo"], 1)
        self.assertEqual(summary["Execução anterior"], "03/05/2026 08:00")
        self.assertEqual(summary["Mudanças de preço ou estoque"], 1)
        self.assertEqual(summary["Lote"], "Completo")
        self.assertEqual(summary["Aviso"], "DADOS FICTÍCIOS")

    def test_items_have_the_suggestion_and_the_best_offers(self):
        first, second = self.rows(self.write()["Itens"])
        self.assertEqual(first["EAN"], "2000000000008")
        self.assertEqual(first["PONTO DE PEDIDO"], 26)
        self.assertEqual(first["QUANTIDADE SUGERIDA"], 82)
        self.assertEqual(first["MELHOR PREÇO"], 9.9)
        self.assertEqual(first["MELHOR PRAZO (DIAS)"], 2)
        self.assertEqual(first["FORNECEDOR DO MELHOR PRAZO"], LABELS[SUPPLIER_B])
        self.assertEqual(second["SITUAÇÃO"], "Falha na consulta")
        self.assertIsNone(second["MELHOR PREÇO"])

    def test_comparison_marks_the_best_offer(self):
        rows = self.rows(self.write()["Comparação"])
        self.assertEqual(
            [row["MELHOR OFERTA"] for row in rows], ["Preço", "Prazo", None, None]
        )
        self.assertEqual(
            [row["ENCONTRADO POR"] for row in rows],
            ["EAN", "SKU", "Não encontrado", "Falha na consulta"],
        )

    def test_changes_have_the_highlight_and_the_money_format(self):
        sheet = self.write()["Mudanças"]
        (row,) = self.rows(sheet)
        self.assertEqual(row["DESTAQUE"], "Preço subiu")
        self.assertAlmostEqual(row["VARIAÇÃO"], 0.1)
        self.assertIn("R$", sheet["D2"].number_format)
        self.assertIn("%", sheet["G2"].number_format)

    def test_each_sheet_has_conditional_formatting(self):
        workbook = self.write()
        for name in SHEETS:
            with self.subTest(sheet=name):
                self.assertTrue(list(workbook[name].conditional_formatting))

    def test_empty_report_and_interrupted_batch(self):
        workbook = self.write(
            results=(), changes=(), previous_run=None, interrupted=True
        )
        summary = dict(workbook["Resumo"].iter_rows(values_only=True))
        self.assertEqual(summary["Lote"], "Interrompido antes do fim")
        self.assertEqual(self.rows(workbook["Itens"]), [])

    def test_text_from_a_portal_never_becomes_a_formula(self):
        hostile = make_offer(
            matched_by=MatchedBy.EAN,
            description="=1+1",
            contact="=HYPERLINK(1)\x00",
        )
        result = ItemResult(Item(3, description="=2+2"), (hostile,))
        workbook = self.write(results=(result,), changes=())
        cells = [
            cell
            for name in ("Itens", "Comparação")
            for row in workbook[name].iter_rows()
            for cell in row
            if isinstance(cell.value, str) and "=" in cell.value
        ]
        self.assertGreaterEqual(len(cells), 3)
        for cell in cells:
            self.assertEqual(cell.data_type, "s")

    def test_file_in_use_gets_another_name(self):
        save = Workbook.save

        def locked(workbook, path):
            if Path(path) == self.path:
                raise PermissionError
            save(workbook, path)

        with patch.object(Workbook, "save", locked):
            path = write_workbook(make_report(), self.path)
        self.assertEqual(path.name, "resultado_2026-05-04_08-30-00.xlsx")
        self.assertTrue(path.is_file())


if __name__ == "__main__":
    unittest.main()
