"""Supplier portal: collect the offers of every supplier for one item."""

from collections.abc import Callable

from core.activity_log import ActivityLog
from core.i18n import format_number, format_price, text
from core.models import Item, Offer
from core.results import ItemResult
from services.supplier_pool import SupplierPool


class SupplierProcessor:
    def __init__(
        self,
        pool: SupplierPool,
        log: ActivityLog,
        deliver: Callable[[ItemResult], None] = lambda _result: None,
    ) -> None:
        self.pool = pool
        self.log = log
        self.deliver = deliver
        self.results: list[ItemResult] = []
        self._offers_by_item: dict[str, tuple[Offer, ...]] = {}

    def start(self) -> None:
        pass

    def process(self, item: Item) -> None:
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
