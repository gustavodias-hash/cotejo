"""Synthetic catalog of two fictional suppliers, used only by the demo mode.

EANs use the GS1 prefixes 200 to 299, reserved for internal use, so they never
match a real product. Prices, stock and lead times come from plain arithmetic
on the position of each product: every run sees the same values.
"""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from core.gtin import ean_check_digit
from core.models import Warehouse
from core.text import comparable

NOTICE = "DADOS FICTÍCIOS"

SUPPLIER_A = "demo-supplier-a"
SUPPLIER_B = "demo-supplier-b"

# The saved example run used the first revision; the portals show the second.
PREVIOUS_REVISION = 0
CURRENT_REVISION = 1

# Category, SKU prefix and its products with a reference price in reais.
_CATALOG = (
    (
        "Ferramentas",
        "FER",
        (
            ("Chave combinada 13 mm", "18.90"),
            ("Jogo de chaves Allen 9 peças", "42.50"),
            ("Martelo de unha 27 mm", "39.90"),
            ("Alicate universal 8 polegadas", "36.75"),
            ("Trena de aço 5 m", "21.40"),
            ("Nível de alumínio 40 cm", "33.20"),
            ("Estilete com lâmina de 18 mm", "12.90"),
            ("Broca de aço rápido 6 mm", "8.60"),
            ("Serra manual para metal", "27.80"),
            ("Chave de fenda isolada 5 mm", "19.95"),
        ),
    ),
    (
        "Proteção individual",
        "EPI",
        (
            ("Luva nitrílica tamanho M caixa com 100", "48.90"),
            ("Óculos de proteção incolor", "9.80"),
            ("Protetor auricular de silicone", "2.35"),
            ("Capacete de segurança branco", "32.00"),
            ("Máscara respiratória dobrável caixa com 20", "54.60"),
            ("Luva de algodão pigmentada par", "4.15"),
            ("Avental impermeável de PVC", "17.30"),
            ("Bota de segurança número 41", "98.50"),
            ("Colete refletivo laranja", "23.70"),
            ("Protetor facial transparente", "29.90"),
        ),
    ),
    (
        "Elétrica",
        "ELE",
        (
            ("Cabo flexível 2,5 mm rolo com 100 m", "189.00"),
            ("Disjuntor monopolar 20 A", "14.90"),
            ("Tomada dupla 10 A branca", "16.80"),
            ("Lâmpada LED 9 W branca", "7.90"),
            ("Fita isolante preta 20 m", "6.45"),
            ("Extensão elétrica 5 m", "38.20"),
            ("Refletor LED 50 W", "62.40"),
            ("Conector de emenda pacote com 50", "24.90"),
            ("Canaleta adesiva 2 m", "11.60"),
            ("Sensor de presença para teto", "45.30"),
        ),
    ),
    (
        "Embalagem",
        "EMB",
        (
            ("Caixa de papelão 30 x 20 x 15 cm", "3.20"),
            ("Fita adesiva transparente 45 mm", "5.75"),
            ("Plástico bolha rolo com 50 m", "68.90"),
            ("Filme stretch 500 mm", "41.30"),
            ("Envelope de segurança pacote com 100", "36.40"),
            ("Etiqueta térmica rolo com 500", "19.80"),
            ("Saco plástico 20 x 30 cm pacote com 100", "13.25"),
            ("Barbante de algodão 250 g", "10.90"),
            ("Cantoneira de papelão pacote com 25", "27.60"),
            ("Aplicador de fita adesiva", "22.10"),
        ),
    ),
    (
        "Limpeza",
        "LIM",
        (
            ("Detergente neutro 5 litros", "21.90"),
            ("Pano multiuso rolo com 300", "58.70"),
            ("Álcool 70% 1 litro", "9.95"),
            ("Vassoura de nylon com cabo", "18.40"),
            ("Balde plástico 12 litros", "14.60"),
            ("Saco de lixo 100 litros pacote com 50", "33.90"),
            ("Esponja dupla face pacote com 10", "11.20"),
            ("Rodo de alumínio 60 cm", "44.80"),
            ("Papel toalha interfolha caixa com 1000", "16.30"),
            ("Desengraxante industrial 5 litros", "52.90"),
        ),
    ),
    (
        "Escritório",
        "ESC",
        (
            ("Papel A4 resma com 500 folhas", "28.90"),
            ("Caneta esferográfica azul caixa com 50", "39.50"),
            ("Pasta suspensa pacote com 25", "47.20"),
            ("Grampeador de mesa para 25 folhas", "31.70"),
            ("Marcador para quadro branco preto", "6.90"),
            ("Bloco adesivo 76 x 76 mm", "5.40"),
            ("Tesoura de aço 21 cm", "13.80"),
            ("Organizador de mesa com 3 divisórias", "35.60"),
            ("Calculadora de mesa 12 dígitos", "42.90"),
            ("Quadro branco 90 x 60 cm", "87.40"),
        ),
    ),
)

_WAREHOUSES = {
    SUPPLIER_A: ("CD Norte", "CD Central", "CD Sul"),
    SUPPLIER_B: ("Depósito Litoral", "Depósito Serra"),
}


@dataclass(frozen=True)
class Product:
    number: int
    ean: str
    sku: str
    description: str
    category: str
    reference_price: Decimal


@dataclass(frozen=True)
class CatalogEntry:
    """One product as one supplier sells it."""

    product: Product
    price: Decimal
    lead_time_days: int
    warehouses: tuple[Warehouse, ...]
    has_quote: bool
    has_datasheet: bool

    @property
    def stock(self):
        return sum(warehouse.quantity for warehouse in self.warehouses)


def synthetic_ean(index):
    """Build a valid EAN-13 with a prefix from 200 to 299."""
    base = f"{200 + index * 7 % 100}{41000 + index * 137:05d}{index + 1:04d}"
    return base + ean_check_digit(base)


def _build_products():
    products = []
    for category, prefix, rows in _CATALOG:
        for position, (description, price) in enumerate(rows, 1):
            index = len(products)
            products.append(
                Product(
                    number=1001 + index,
                    ean=synthetic_ean(index),
                    sku=f"{prefix}-{position:03d}",
                    description=description,
                    category=category,
                    reference_price=Decimal(price),
                )
            )
    return tuple(products)


PRODUCTS = _build_products()
CATEGORIES = tuple(category for category, _prefix, _rows in _CATALOG)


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
        warehouses=tuple(
            Warehouse(name, _quantity(first, index, position, revision))
            for position, name in enumerate(_WAREHOUSES[supplier])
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
    """Match a whole EAN or SKU, or every word of a description."""
    wanted = comparable(term)
    if not wanted:
        return list(entries)
    exact = [
        entry
        for entry in entries
        if wanted in (entry.product.ean, comparable(entry.product.sku))
    ]
    if exact:
        return exact
    words = wanted.split()
    return [
        entry
        for entry in entries
        if all(word in comparable(entry.product.description) for word in words)
    ]
