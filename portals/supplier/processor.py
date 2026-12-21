"""Supplier portal: collect the offers of every supplier for one item."""

from core.models import Item
from core.results import ItemResult


class SupplierProcessor:
    def __init__(self, pool, log, deliver=lambda _result: None):
        self.pool = pool
        self.log = log
        self.deliver = deliver
        self.results: list[ItemResult] = []
        self._offers_by_item = {}

    def start(self):
        pass

    def process(self, item: Item):
        offers = self._offers_by_item.get(item.key)
        if offers is None:
            offers = self.pool.find_offers(item)
            self._offers_by_item[item.key] = offers
        else:
            self.log.info(f"{item.title}: item repetido; resposta reaproveitada.")

        result = ItemResult(item, offers)
        self.results.append(result)
        self.log.info(describe(result))
        self.deliver(result)


def describe(result: ItemResult) -> str:
    """Summarize one item in a single line of the log."""
    parts = [f"{result.item.title}: {result.situation.value}"]
    best = result.comparison.best_price
    if best is not None:
        parts.append(f"{format_price(best.price)} em {best.supplier_label}")
    if result.replenishment is not None and result.replenishment.needed:
        parts.append(f"sugestão de {result.replenishment.suggested_quantity}")
    return " | ".join(parts)


def format_price(price) -> str:
    """Write a price in the Brazilian format."""
    if price is None:
        return "-"
    return "R$ " + f"{price:,.2f}".translate(str.maketrans(",.", ".,"))
