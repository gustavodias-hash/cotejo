"""Supplier portal: collect the offers of every supplier for one item."""

from core.i18n import format_number, format_price, text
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
            self.log.info(text("batch.repeated", title=item.title))

        result = ItemResult(item, offers)
        self.results.append(result)
        self.log.info(describe(result))
        self.deliver(result)


def describe(result: ItemResult) -> str:
    """Summarize one item in a single line of the log."""
    parts = [f"{result.item.title}: {result.situation.label}"]
    best = result.comparison.best_price
    if best is not None:
        price = format_price(best.price)
        parts.append(text("batch.offer", price=price, supplier=best.supplier_label))
    if result.replenishment is not None and result.replenishment.needed:
        quantity = format_number(result.replenishment.suggested_quantity)
        parts.append(text("batch.suggestion", quantity=quantity))
    return " | ".join(parts)
