import unittest

from core.comparison import compare_offers
from core.models import Item, Offer, OfferStatus
from core.results import ItemResult, Situation
from tests.support import make_offer, missing_offer


class CompareOffersTests(unittest.TestCase):
    def test_best_price_and_best_lead_time_may_differ(self):
        cheap = make_offer("9.90", 8, supplier="a")
        fast = make_offer("11.00", 2, supplier="b")
        comparison = compare_offers([cheap, fast])
        self.assertIs(comparison.best_price, cheap)
        self.assertIs(comparison.best_lead_time, fast)

    def test_only_offers_with_stock_compete(self):
        sold_out = make_offer("1.00", 1, stock=0)
        unknown = make_offer("2.00", 1, stock=None)
        available = make_offer("30.00", 9)
        comparison = compare_offers([sold_out, unknown, missing_offer(), available])
        self.assertIs(comparison.best_price, available)
        self.assertIs(comparison.best_lead_time, available)

    def test_ties_use_the_other_criterion(self):
        slow = make_offer("10.00", 9)
        fast = make_offer("10.00", 3)
        self.assertIs(compare_offers([slow, fast]).best_price, fast)
        expensive = make_offer("12.00", 3)
        self.assertIs(compare_offers([expensive, fast]).best_lead_time, fast)

    def test_missing_values_never_win(self):
        no_price = make_offer(None, 1)
        no_lead_time = make_offer("10.00", None)
        comparison = compare_offers([no_price, no_lead_time])
        self.assertIs(comparison.best_price, no_lead_time)
        self.assertIs(comparison.best_lead_time, no_price)

    def test_nobody_has_stock(self):
        comparison = compare_offers([make_offer(stock=0), missing_offer()])
        self.assertIsNone(comparison.best_price)
        self.assertIsNone(comparison.best_lead_time)


class SituationTests(unittest.TestCase):
    def situation(self, *offers, **item):
        return ItemResult(Item(sku="A", **item), offers).situation

    def test_each_situation(self):
        stock = {"minimum_stock": 5, "daily_usage": 1}
        failed = missing_offer(OfferStatus.ERROR)
        cases: tuple[tuple[Situation, tuple[Offer, ...], dict[str, int]], ...] = (
            (Situation.NOT_FOUND, (missing_offer(),), {}),
            (Situation.FAILED, (missing_offer(), failed), {}),
            (Situation.OUT_OF_STOCK, (make_offer(stock=0), failed), {}),
            (Situation.AVAILABLE, (make_offer(), failed), {}),
            (Situation.REORDER, (make_offer(),), {"current_stock": 1, **stock}),
            (Situation.ENOUGH, (make_offer(),), {"current_stock": 90, **stock}),
        )
        for expected, offers, item in cases:
            with self.subTest(expected=expected):
                self.assertEqual(self.situation(*offers, **item), expected)

    def test_supplier_stock_adds_the_known_totals(self):
        result = ItemResult(Item(), (make_offer(stock=7), make_offer(stock=None)))
        self.assertEqual(result.supplier_stock, 7)
        self.assertIsNone(ItemResult(Item(), (missing_offer(),)).supplier_stock)


if __name__ == "__main__":
    unittest.main()
