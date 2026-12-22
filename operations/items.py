"""Read a spreadsheet as soon as it is chosen, before any portal is reached."""

from pathlib import Path

from operations.context import OperationContext, Outcome
from services.item_reader import ItemSheetError, read_items


def count_items(context: OperationContext, input_file: str | Path) -> Outcome[int]:
    """Return how many items a batch would have, or why the file is refused."""
    context.check_cancelled()
    try:
        return Outcome(data=len(read_items(input_file).items))
    except ItemSheetError as exc:
        return Outcome("error", error=str(exc))
