import unittest
from decimal import Decimal

from core.models import Item
from core.replenishment import COVERAGE_DAYS, Replenishment, suggest_replenishment
from core.results import ItemResult
from tests.support import make_offer


def item(current, minimum=20, usage=4):
    values = (current, minimum, usage)
    current, minimum, usage = (None if v is None else Decimal(str(v)) for v in values)
    return Item(
        sku="A", current_stock=current, minimum_stock=minimum, daily_usage=usage
    )


def suggest(item: Item, lead_time_days: int) -> Replenishment:
    suggestion = suggest_replenishment(item, lead_time_days)
    if suggestion is None:
        raise AssertionError("There is no suggestion.")
    return suggestion


class ReplenishmentTests(unittest.TestCase):
    def test_documented_example(self):
        # The example of docs/DEVELOPMENT.md: 4 x 5 + 20 = 40 and 40 + 4 x 30 - 12 = 148.
        self.assertEqual(COVERAGE_DAYS, 30)
        suggestion = suggest(item(12), 5)
        self.assertEqual(suggestion.reorder_point, 40)
        self.assertEqual(suggestion.suggested_quantity, 148)
        self.assertTrue(suggestion.needed)

    def test_order_starts_exactly_at_the_reorder_point(self):
        self.assertEqual(suggest(item(40), 5).suggested_quantity, 120)
        above = suggest(item(41), 5)
        self.assertEqual(above.suggested_quantity, 0)
        self.assertFalse(above.needed)

    def test_fractions_round_up(self):
        suggestion = suggest(item("1.5", minimum=2, usage="0.3"), 2)
        self.assertEqual(suggestion.reorder_point, 3)
        self.assertEqual(suggestion.suggested_quantity, 11)

    def test_no_usage_only_restores_the_minimum(self):
        self.assertEqual(suggest(item(3, 10, 0), 5).suggested_quantity, 7)

    def test_missing_values_give_no_suggestion(self):
        for case in (item(None), item(1, minimum=None), item(1, usage=None)):
            self.assertIsNone(suggest_replenishment(case, 5))
        self.assertIsNone(suggest_replenishment(item(1), None))


class LeadTimeTests(unittest.TestCase):
    def test_uses_the_supplier_with_the_best_price(self):
        cheap, fast = make_offer("9.00", 8), make_offer("12.00", 1)
        self.assertEqual(ItemResult(item(1), (fast, cheap)).lead_time_days, 8)

    def test_uses_the_longest_one_when_nobody_has_stock(self):
        offers = (make_offer(days=2, stock=0), make_offer(days=6, stock=0))
        self.assertEqual(ItemResult(item(1), offers).lead_time_days, 6)


if __name__ == "__main__":
    unittest.main()
