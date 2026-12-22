"""Best offers among the suppliers that have the item in stock."""

import math
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal

from core.models import Offer


@dataclass(frozen=True)
class Comparison:
    best_price: Offer | None = None
    best_lead_time: Offer | None = None


def _lead_time(offer: Offer) -> float:
    return math.inf if offer.lead_time_days is None else offer.lead_time_days


def _price(offer: Offer) -> Decimal | float:
    return math.inf if offer.price is None else offer.price


def compare_offers(offers: Iterable[Offer]) -> Comparison:
    """Break price ties by lead time, and lead time ties by price."""
    available = [offer for offer in offers if offer.in_stock]
    return Comparison(
        best_price=min(
            (offer for offer in available if offer.price is not None),
            key=lambda offer: (offer.price, _lead_time(offer)),
            default=None,
        ),
        best_lead_time=min(
            (offer for offer in available if offer.lead_time_days is not None),
            key=lambda offer: (offer.lead_time_days, _price(offer)),
            default=None,
        ),
    )
