"""Saved runs: the source of the changes report and of the history screen."""

import json
import logging
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from core.changes import Change, ChangeKind, SavedOffer, offer_key
from core.results import ItemResult

logger = logging.getLogger(__name__)

COMPLETED = "completed"
CANCELLED = "cancelled"
FAILED = "error"


@dataclass(frozen=True)
class SavedRun:
    started_at: datetime
    status: str
    input_name: str
    suppliers: tuple[str, ...]
    item_count: int
    offers: dict[tuple[str, str], SavedOffer]
    changes: tuple[Change, ...] = ()
    result_path: str = ""


def collect_offers(
    results: Iterable[ItemResult],
) -> dict[tuple[str, str], SavedOffer]:
    """Keep only what the next run needs to compare."""
    return {
        offer_key(result, offer): SavedOffer(offer.price, offer.stock)
        for result in results
        for offer in result.offers
        if offer.found
    }


class HistoryService:
    def __init__(self, data_directory: str | Path) -> None:
        self.directory = Path(data_directory) / "history"

    def save(self, run: SavedRun) -> None:
        self.directory.mkdir(parents=True, exist_ok=True)
        path = self.directory / f"run-{run.started_at:%Y%m%d-%H%M%S-%f}.json"
        text = json.dumps(_to_json(run), ensure_ascii=False, indent=1)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(text, encoding="utf-8")
        temporary.replace(path)

    def list_runs(self) -> list[SavedRun]:
        """Return the readable runs, from the newest to the oldest."""
        runs = []
        for path in self.directory.glob("run-*.json"):
            try:
                runs.append(_from_json(json.loads(path.read_text(encoding="utf-8"))))
            except (
                OSError,
                ValueError,
                KeyError,
                TypeError,
                AttributeError,
                InvalidOperation,
            ):
                logger.warning("Run file ignored: %s", path.name)
        return sorted(runs, key=lambda run: run.started_at, reverse=True)

    def last_completed(self) -> SavedRun | None:
        """Interrupted runs are partial, so they never become the reference."""
        return next((run for run in self.list_runs() if run.status == COMPLETED), None)


def _to_json(run: SavedRun) -> dict[str, object]:
    return {
        "started_at": run.started_at.isoformat(),
        "status": run.status,
        "input_name": run.input_name,
        "suppliers": list(run.suppliers),
        "item_count": run.item_count,
        "result_path": run.result_path,
        "offers": [
            {
                "item": item,
                "supplier": supplier,
                "price": None if offer.price is None else str(offer.price),
                "stock": offer.stock,
            }
            for (item, supplier), offer in run.offers.items()
        ],
        "changes": [
            {
                "item": change.item,
                "supplier": change.supplier_label,
                "kind": change.kind.value,
                "before": str(change.before),
                "after": str(change.after),
            }
            for change in run.changes
        ],
    }


def _from_json(data: Any) -> SavedRun:  # any JSON; list_runs drops a wrong shape
    return SavedRun(
        started_at=datetime.fromisoformat(data["started_at"]),
        status=data["status"],
        input_name=data["input_name"],
        suppliers=tuple(data["suppliers"]),
        item_count=int(data["item_count"]),
        result_path=data["result_path"],
        offers={
            (offer["item"], offer["supplier"]): SavedOffer(
                None if offer["price"] is None else Decimal(offer["price"]),
                offer["stock"],
            )
            for offer in data["offers"]
        },
        changes=tuple(
            Change(
                item=change["item"],
                supplier_label=change["supplier"],
                kind=ChangeKind(change["kind"]),
                before=Decimal(change["before"]),
                after=Decimal(change["after"]),
            )
            for change in data["changes"]
        ),
    )
