"""Switch the application settings to the simulated portals."""

from datetime import datetime, timedelta
from pathlib import Path

from config.paths import APPLICATION_DIRECTORY
from config.settings import ApplicationSettings, DemoSettings
from core.changes import SavedOffer
from core.models import Item
from demo.dataset import PREVIOUS_REVISION, catalog
from demo.portal import SITES, DemoPortals
from demo.spreadsheets import SAMPLES_DIRECTORY
from services.history_service import COMPLETED, HistoryService, SavedRun

# A short delay keeps the progress bar and the stop button observable.
INTERACTIVE_LATENCY_SECONDS = 0.03


def start_demo(
    settings: ApplicationSettings,
    output_directory: str | Path | None = None,
    latency: float = INTERACTIVE_LATENCY_SECONDS,
) -> DemoPortals:
    """Start the portals and point ``settings`` to them, ignoring any .env values."""
    output_directory = Path(output_directory or APPLICATION_DIRECTORY / "output")
    output_directory.mkdir(parents=True, exist_ok=True)
    _save_example_run(HistoryService(output_directory))

    portals = DemoPortals(latency).start()
    settings.demo = DemoSettings(
        accounts=portals.accounts,
        samples_root=SAMPLES_DIRECTORY,
        output_directory=output_directory,
    )
    settings.output_directory = output_directory
    settings.use_data_directory(output_directory)
    return portals


def _save_example_run(history):
    """Give the first batch something to compare with."""
    if history.list_runs():
        return
    offers = {
        (Item(ean=entry.product.ean).key, site.name): SavedOffer(
            entry.price, entry.stock
        )
        for site in SITES
        for entry in catalog(site.name, PREVIOUS_REVISION)
    }
    history.save(
        SavedRun(
            started_at=datetime.now() - timedelta(days=1),
            status=COMPLETED,
            input_name="demo.xlsx",
            suppliers=tuple(site.label for site in SITES),
            item_count=len({item for item, _supplier in offers}),
            offers=offers,
        )
    )
