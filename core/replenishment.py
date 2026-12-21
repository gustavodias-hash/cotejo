"""Replenishment suggestion from the stock columns of the spreadsheet.

    reorder point      = daily usage x lead time + minimum stock
    suggested quantity = reorder point + daily usage x COVERAGE_DAYS - current stock

The quantity is zero while the current stock is above the reorder point.
"""

import math
from dataclasses import dataclass

from core.models import Item

# Days of usage that an order should cover after it arrives.
COVERAGE_DAYS = 30


@dataclass(frozen=True)
class Replenishment:
    lead_time_days: int
    reorder_point: int
    suggested_quantity: int

    @property
    def needed(self) -> bool:
        return self.suggested_quantity > 0


def suggest_replenishment(
    item: Item, lead_time_days: int | None
) -> Replenishment | None:
    """Return None when a stock column or the lead time is missing."""
    values = (item.current_stock, item.minimum_stock, item.daily_usage)
    if lead_time_days is None or any(value is None for value in values):
        return None

    reorder_point = math.ceil(item.daily_usage * lead_time_days + item.minimum_stock)
    quantity = 0
    if item.current_stock <= reorder_point:
        target = reorder_point + item.daily_usage * COVERAGE_DAYS
        quantity = max(0, math.ceil(target - item.current_stock))
    return Replenishment(lead_time_days, reorder_point, quantity)
