"""Price and stock changes since the last saved run."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from core.i18n import text
from core.models import Offer
from core.results import ItemResult


class ChangeKind(StrEnum):
    """The values are in the saved runs since version 1.0.0, so they never change."""

    PRICE = "Preço"
    STOCK = "Estoque"

    @property
    def label(self) -> str:
        return text("change.price" if self == ChangeKind.PRICE else "change.stock")


class Highlight(StrEnum):
    PRICE_UP = "price_up"
    PRICE_DOWN = "price_down"
    STOCK_UP = "stock_up"
    STOCK_DOWN = "stock_down"
    SOLD_OUT = "sold_out"
    RESTOCKED = "restocked"

    @property
    def label(self) -> str:
        return text(f"change.{self}")


@dataclass(frozen=True)
class SavedOffer:
    price: Decimal | None
    stock: int | None


@dataclass(frozen=True)
class Change:
    item: str
    supplier_label: str
    kind: ChangeKind
    before: Decimal
    after: Decimal

    @property
    def difference(self) -> Decimal:
        return self.after - self.before

    @property
    def ratio(self) -> Decimal | None:
        """Relative change, or None when there was nothing before."""
        return self.difference / self.before if self.before else None

    @property
    def highlight(self) -> Highlight:
        rising = self.difference > 0
        if self.kind == ChangeKind.PRICE:
            return Highlight.PRICE_UP if rising else Highlight.PRICE_DOWN
        if not self.after:
            return Highlight.SOLD_OUT
        if not self.before:
            return Highlight.RESTOCKED
        return Highlight.STOCK_UP if rising else Highlight.STOCK_DOWN


def offer_key(result: ItemResult, offer: Offer) -> tuple[str, str]:
    """Identify an offer by the EAN found, so a rewritten row still matches."""
    item = f"ean:{offer.ean}" if offer.ean else result.item.key
    return item, offer.supplier


def find_changes(
    previous: Mapping[tuple[str, str], SavedOffer], results: Iterable[ItemResult]
) -> list[Change]:
    """Compare offers present in both runs; ``previous`` uses :func:`offer_key`."""
    changes = []
    seen = set()
    for result in results:
        for offer in result.offers:
            key = offer_key(result, offer)
            saved = previous.get(key)
            if saved is None or not offer.found or key in seen:
                continue
            seen.add(key)
            for kind, before, after in (
                (ChangeKind.PRICE, saved.price, offer.price),
                (ChangeKind.STOCK, saved.stock, offer.stock),
            ):
                if before is None or after is None or before == after:
                    continue
                changes.append(
                    Change(
                        item=result.item.title,
                        supplier_label=offer.supplier_label,
                        kind=kind,
                        before=Decimal(before),
                        after=Decimal(after),
                    )
                )
    return changes
