"""Everything known about one item after all suppliers answered."""

from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property

from core.comparison import Comparison, compare_offers
from core.i18n import text
from core.models import Item, Offer, OfferStatus
from core.replenishment import Replenishment, suggest_replenishment


class Situation(StrEnum):
    REORDER = "reorder"
    ENOUGH = "enough"
    AVAILABLE = "available"
    OUT_OF_STOCK = "out_of_stock"
    NOT_FOUND = "not_found"
    FAILED = "failed"

    @property
    def label(self) -> str:
        return text(f"situation.{self}")


@dataclass(frozen=True)
class ItemResult:
    item: Item
    offers: tuple[Offer, ...]

    @cached_property
    def comparison(self) -> Comparison:
        return compare_offers(self.offers)

    @property
    def lead_time_days(self) -> int | None:
        """Lead time of the best price, or the longest one when nobody has stock."""
        best = self.comparison.best_price
        if best is not None and best.lead_time_days is not None:
            return best.lead_time_days
        known = [
            offer.lead_time_days
            for offer in self.offers
            if offer.found and offer.lead_time_days is not None
        ]
        return max(known, default=None)

    @cached_property
    def replenishment(self) -> Replenishment | None:
        return suggest_replenishment(self.item, self.lead_time_days)

    @property
    def supplier_stock(self) -> int | None:
        stocks = [o.stock for o in self.offers if o.found and o.stock is not None]
        return sum(stocks) if stocks else None

    @property
    def situation(self) -> Situation:
        if not any(offer.found for offer in self.offers):
            failed = any(offer.status == OfferStatus.ERROR for offer in self.offers)
            return Situation.FAILED if failed else Situation.NOT_FOUND
        if not any(offer.in_stock for offer in self.offers):
            return Situation.OUT_OF_STOCK
        if self.replenishment is None:
            return Situation.AVAILABLE
        return Situation.REORDER if self.replenishment.needed else Situation.ENOUGH
