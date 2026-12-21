import json
import tempfile
import unittest
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

from core.changes import ChangeKind, Highlight, SavedOffer, find_changes
from core.models import Item, OfferStatus
from core.results import ItemResult
from services.history_service import (
    CANCELLED,
    COMPLETED,
    HistoryService,
    SavedRun,
    collect_offers,
)
from tests.support import make_offer, missing_offer

EAN = "2000000000008"
START = datetime(2026, 5, 4, 8, 30)


def result(*offers, **item):
    return ItemResult(Item(**{"ean": EAN, "description": "Produto", **item}), offers)


class FindChangesTests(unittest.TestCase):
    def changes(self, before, after):
        return find_changes(collect_offers([result(before)]), [result(after)])

    def test_price_and_stock_variations(self):
        price, stock = self.changes(
            make_offer("10.00", stock=40), make_offer("12.50", stock=30)
        )
        self.assertEqual(price.kind, ChangeKind.PRICE)
        self.assertEqual(price.difference, Decimal("2.50"))
        self.assertEqual(price.ratio, Decimal("0.25"))
        self.assertEqual(price.highlight, Highlight.PRICE_UP)
        self.assertEqual(stock.kind, ChangeKind.STOCK)
        self.assertEqual(stock.highlight, Highlight.STOCK_DOWN)

    def test_every_highlight(self):
        cases = (
            (("10", 5), ("9", 5), Highlight.PRICE_DOWN),
            (("10", 5), ("10", 8), Highlight.STOCK_UP),
            (("10", 5), ("10", 0), Highlight.SOLD_OUT),
            (("10", 0), ("10", 5), Highlight.RESTOCKED),
        )
        for before, after, expected in cases:
            with self.subTest(expected=expected):
                (change,) = self.changes(
                    make_offer(before[0], stock=before[1]),
                    make_offer(after[0], stock=after[1]),
                )
                self.assertEqual(change.highlight, expected)

    def test_restocked_item_has_no_ratio(self):
        (change,) = self.changes(make_offer(stock=0), make_offer(stock=5))
        self.assertIsNone(change.ratio)

    def test_equal_unknown_failed_and_new_offers_are_ignored(self):
        self.assertEqual(self.changes(make_offer(), make_offer()), [])
        self.assertEqual(self.changes(make_offer(), make_offer(None, stock=None)), [])
        failed = missing_offer(OfferStatus.ERROR)
        self.assertEqual(self.changes(make_offer(), failed), [])
        self.assertEqual(find_changes({}, [result(make_offer())]), [])

    def test_suppliers_are_compared_separately(self):
        previous = collect_offers([result(make_offer("10", supplier="a"))])
        current = result(make_offer("99", supplier="b"), make_offer("10", supplier="a"))
        self.assertEqual(find_changes(previous, [current]), [])

    def test_row_found_by_description_matches_the_same_product(self):
        previous = collect_offers([result(make_offer("10", ean=EAN))])
        by_text = result(make_offer("11", ean=EAN), ean="", description="Outro texto")
        self.assertEqual(len(find_changes(previous, [by_text])), 1)

    def test_repeated_rows_are_reported_once(self):
        previous = {(f"ean:{EAN}", "a"): SavedOffer(Decimal(10), 5)}
        row = result(make_offer("11", supplier="a"))
        self.assertEqual(len(find_changes(previous, [row, row])), 1)


class HistoryServiceTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.history = HistoryService(temporary.name)

    def run_record(self, minutes=0, status=COMPLETED, **changes):
        results = [result(make_offer("10.10", ean=EAN), missing_offer(supplier="b"))]
        values = {
            "started_at": START + timedelta(minutes=minutes),
            "status": status,
            "input_name": "itens.xlsx",
            "suppliers": ("Ferrajuba", "Maruvira"),
            "item_count": 1,
            "offers": collect_offers(results),
            "result_path": str(Path("pasta", "resultado.xlsx")),
        }
        return SavedRun(**{**values, **changes})

    def test_saved_run_is_read_back_equal(self):
        changes = find_changes(
            {(f"ean:{EAN}", "a"): SavedOffer(Decimal("9.99"), None)},
            [result(make_offer("10.10", supplier="a"))],
        )
        run = self.run_record(changes=tuple(changes))
        self.history.save(run)
        self.assertEqual(self.history.list_runs(), [run])
        self.assertEqual(len(run.offers), 1)

    def test_newest_first_and_interrupted_runs_are_not_the_reference(self):
        for minutes, status in ((0, COMPLETED), (20, CANCELLED), (10, COMPLETED)):
            self.history.save(self.run_record(minutes, status))
        runs = self.history.list_runs()
        self.assertEqual([r.started_at.minute for r in runs], [50, 40, 30])
        self.assertEqual(self.history.last_completed(), runs[1])

    def test_damaged_files_are_ignored(self):
        self.history.save(self.run_record())
        for name, content in (
            ("run-broken.json", "{"),
            ("run-list.json", "[]"),
            ("run-incomplete.json", json.dumps({"status": COMPLETED})),
        ):
            (self.history.directory / name).write_text(content, encoding="utf-8")
        with self.assertLogs("services.history_service", "WARNING") as logs:
            self.assertEqual(len(self.history.list_runs()), 1)
        self.assertEqual(len(logs.output), 3)

    def test_empty_history(self):
        self.assertEqual(self.history.list_runs(), [])
        self.assertIsNone(self.history.last_completed())


if __name__ == "__main__":
    unittest.main()
