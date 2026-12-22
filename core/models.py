"""Items of the input spreadsheet and the offers found for them."""

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from core.gtin import normalize_ean
from core.i18n import text
from core.text import comparable


@dataclass(frozen=True)
class Item:
    line: int = 0
    ean: str = ""
    sku: str = ""
    description: str = ""
    ean_rejected: bool = False
    current_stock: Decimal | None = None
    minimum_stock: Decimal | None = None
    daily_usage: Decimal | None = None

    @property
    def key(self) -> str:
        """Identify the same item in another run."""
        if self.ean:
            return f"ean:{self.ean}"
        if self.sku:
            return f"sku:{comparable(self.sku)}"
        return f"text:{comparable(self.description)}"

    @property
    def title(self) -> str:
        return self.description or self.sku or self.ean

    @property
    def below_minimum(self) -> bool:
        return (
            self.current_stock is not None
            and self.minimum_stock is not None
            and self.current_stock < self.minimum_stock
        )


def item_from_term(term: str) -> Item:
    """Turn what was typed in a manual search into an item."""
    term = term.strip()
    ean = normalize_ean(term)
    if ean:
        return Item(ean=ean)
    return Item(sku=term, description=term)


class OfferStatus(StrEnum):
    FOUND = "found"
    NOT_FOUND = "not_found"
    ERROR = "error"


class MatchedBy(StrEnum):
    EAN = "ean"
    SKU = "sku"
    DESCRIPTION = "description"

    @property
    def label(self) -> str:
        return text(f"matched_by.{self}")


@dataclass(frozen=True)
class Warehouse:
    name: str
    quantity: int


@dataclass(frozen=True)
class Offer:
    """What one supplier answered about one item."""

    supplier: str
    supplier_label: str
    status: OfferStatus = OfferStatus.NOT_FOUND
    matched_by: MatchedBy | None = None
    ean: str = ""
    sku: str = ""
    description: str = ""
    warehouses: tuple[Warehouse, ...] = ()
    price: Decimal | None = None
    lead_time_days: int | None = None
    contact: str = ""

    @property
    def found(self) -> bool:
        return self.status == OfferStatus.FOUND

    @property
    def stock(self) -> int | None:
        """Total of the warehouses, or None when the page does not list any."""
        if not self.warehouses:
            return None
        return sum(warehouse.quantity for warehouse in self.warehouses)

    @property
    def in_stock(self) -> bool:
        return self.found and bool(self.stock)
