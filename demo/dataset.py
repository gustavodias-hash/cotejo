"""Synthetic catalog of two fictional suppliers, used only by the demo mode.

EANs use the GS1 prefixes 200 to 299, reserved for internal use, so they never
match a real product. Prices, stock and lead times come from plain arithmetic
on the position of each product: every run sees the same values.
"""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from core.gtin import ean_check_digit
from core.i18n import Language, current_language
from core.models import Warehouse
from core.text import comparable
from demo.i18n import text

SUPPLIER_A = "demo-supplier-a"
SUPPLIER_B = "demo-supplier-b"

# The saved example run used the first revision; the portals show the second.
PREVIOUS_REVISION = 0
CURRENT_REVISION = 1

# Category, SKU prefix and the reference price in reais of its products. The names
# are in the catalog of texts, as product.01 to product.60 in this same order.
_CATALOG = (
    ("tools", "FER", "18.90 42.50 39.90 36.75 21.40 33.20 12.90 8.60 27.80 19.95"),
    ("protection", "EPI", "48.90 9.80 2.35 32.00 54.60 4.15 17.30 98.50 23.70 29.90"),
    ("electrical", "ELE", "189.00 14.90 16.80 7.90 6.45 38.20 62.40 24.90 11.60 45.30"),
    ("packaging", "EMB", "3.20 5.75 68.90 41.30 36.40 19.80 13.25 10.90 27.60 22.10"),
    ("cleaning", "LIM", "21.90 58.70 9.95 18.40 14.60 33.90 11.20 44.80 16.30 52.90"),
    ("office", "ESC", "28.90 39.50 47.20 31.70 6.90 5.40 13.80 35.60 42.90 87.40"),
)

_WAREHOUSES = {
    SUPPLIER_A: ("north", "central", "south"),
    SUPPLIER_B: ("coast", "highlands"),
}


@dataclass(frozen=True)
class Product:
    number: int
    ean: str
    sku: str
    # Key of the name and key of the category, the same in every language.
    key: str
    category: str
    reference_price: Decimal

    @property
    def description(self) -> str:
        return self.name(current_language())

    def name(self, language) -> str:
        return text.texts[language][self.key]


@dataclass(frozen=True)
class CatalogEntry:
    """One product as one supplier sells it."""

    product: Product
    price: Decimal
    lead_time_days: int
    quantities: tuple[tuple[str, int], ...]
    has_quote: bool
    has_datasheet: bool

    @property
    def warehouses(self):
        return tuple(
            Warehouse(text(f"warehouse.{key}"), quantity)
            for key, quantity in self.quantities
        )

    @property
    def stock(self):
        return sum(quantity for _key, quantity in self.quantities)


def synthetic_ean(index):
    """Build a valid EAN-13 with a prefix from 200 to 299."""
    base = f"{200 + index * 7 % 100}{41000 + index * 137:05d}{index + 1:04d}"
    return base + ean_check_digit(base)


def _build_products() -> tuple[Product, ...]:
    products: list[Product] = []
    for category, prefix, prices in _CATALOG:
        for position, price in enumerate(prices.split(), 1):
            index = len(products)
            products.append(
                Product(
                    number=1001 + index,
                    ean=synthetic_ean(index),
                    sku=f"{prefix}-{position:03d}",
                    key=f"product.{index + 1:02d}",
                    category=category,
                    reference_price=Decimal(price),
                )
            )
    return tuple(products)


PRODUCTS = _build_products()
CATEGORIES = tuple(category for category, _prefix, _prices in _CATALOG)


def catalog(supplier, revision=CURRENT_REVISION):
    """Return what a supplier sells; a few products belong to only one of them."""
    return tuple(
        _build_entry(supplier, index, product, revision)
        for index, product in enumerate(PRODUCTS)
        if (index % 15 != 14 if supplier == SUPPLIER_A else index % 12 != 10)
    )


def _build_entry(supplier, index, product, revision):
    first = supplier == SUPPLIER_A
    percentage = 95 + index * 7 % 13 if first else 94 + index * 11 % 15
    if revision and (index + (0 if first else 2)) % 5 == 0:
        percentage += index * 13 % 9 - 4
    price = (product.reference_price * percentage / 100).quantize(
        Decimal("0.01"), ROUND_HALF_UP
    )
    return CatalogEntry(
        product=product,
        price=price,
        lead_time_days=2 + index * 3 % 7 if first else 1 + index * 5 % 9,
        quantities=tuple(
            (key, _quantity(first, index, position, revision))
            for position, key in enumerate(_WAREHOUSES[supplier])
        ),
        has_quote=index % 13 != 6,
        has_datasheet=index % 8 != 5,
    )


def _quantity(first, index, position, revision):
    if first and (index % 9 == 4 or (revision and index % 17 == 3)):
        return 0
    if not first and (index % 11 == 7 and not (revision and index == 18)):
        return 0
    quantity = (index * 37 + position * 53) % 19 * 10 + 10
    if revision and position == 0 and (index + first) % 4 == 1:
        quantity = max(0, quantity + (index % 5 - 2) * 10)
    return quantity


def search_entries(entries, term):
    """Match a whole EAN or SKU, or every word of a name in one language.

    Return the entries and the language of the names to show, which is the one of
    the search: a spreadsheet works with the program in any language.
    """
    active = current_language()
    wanted = comparable(term)
    if not wanted:
        return list(entries), active
    exact = [
        entry
        for entry in entries
        if wanted in (entry.product.ean, comparable(entry.product.sku))
    ]
    if exact:
        return exact, active

    words = wanted.split()
    languages = sorted(Language, key=lambda language: language != active)
    found: dict[Language, list[CatalogEntry]] = {name: [] for name in languages}
    for language in languages:
        for entry in entries:
            name = comparable(entry.product.name(language))
            if name == wanted:
                return [entry], language
            if all(word in name for word in words):
                found[language].append(entry)
    language = next((name for name in languages if found[name]), active)
    return found[language], language
