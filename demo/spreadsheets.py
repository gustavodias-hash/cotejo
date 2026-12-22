"""Write the samples of every language: ``python -m demo.spreadsheets``."""

from pathlib import Path

import pandas as pd

from core.i18n import Language, current_language
from core.i18n import text as program_text
from demo.dataset import PRODUCTS
from demo.i18n import text

SAMPLES_DIRECTORY = Path(__file__).resolve().parent / "samples"

SIMPLE_COLUMNS = ("ean", "description")
REPLENISHMENT_COLUMNS = (
    "ean",
    "sku",
    "description",
    "current_stock",
    "minimum_stock",
    "daily_usage",
)

# No supplier has this product in stock.
SOLD_OUT_INDEX = 40


def replenishment_rows(language):
    """Cover text, numeric, missing and invalid EANs plus an unknown item."""
    rows: list[list[object]] = []
    eans: list[str] = []
    for position in range(24):
        # A step of seven visits all the categories.
        index = SOLD_OUT_INDEX if position == 23 else position * 7 % len(PRODUCTS)
        product = PRODUCTS[index]
        eans.append(product.ean)
        rows.append(
            [
                product.ean,
                product.sku,
                product.name(language),
                position * 11 % 60,
                15 + position * 7 % 20,
                1 + position * 3 % 8,
            ]
        )
    rows[0][0] = int(eans[0])
    rows[1][0] = f"{eans[1][0]} {eans[1][1:7]} {eans[1][7:]}"
    rows[2][0] = ""
    rows[3][:2] = ["", ""]
    rows[4][:2] = [eans[4][:-1] + str((int(eans[4][-1]) + 1) % 10), ""]
    rows[5][5] = 0.5
    rows.append(["", "", text.texts[language]["product.unknown"], 10, 5, 1])
    return rows


def simple_rows(language):
    """Every product, with no stock columns."""
    return [[product.ean, product.name(language)] for product in PRODUCTS]


def document_rows(language):
    """Repeat one item on purpose."""
    order = (0, 11, 22, 6, 33, 5, 44, 0, 55, 17)
    return [[PRODUCTS[i].ean, PRODUCTS[i].name(language)] for i in order]


SAMPLES = {
    "replenishment": (REPLENISHMENT_COLUMNS, replenishment_rows),
    "simple": (SIMPLE_COLUMNS, simple_rows),
    "documents": (SIMPLE_COLUMNS, document_rows),
}


def sample_path(name, language=None, directory=SAMPLES_DIRECTORY):
    """Return one of ``SAMPLES``, in the active language unless another is given."""
    language = language or current_language()
    return Path(directory) / language / text.texts[language][f"sample.{name}"]


def write_samples(directory=SAMPLES_DIRECTORY):
    for language in Language:
        for name, (columns, rows) in SAMPLES.items():
            path = sample_path(name, language, directory)
            path.parent.mkdir(parents=True, exist_ok=True)
            _write(path, columns, rows(language), program_text.texts[language])


def _write(path, columns, rows, texts):
    title = [texts["app.notice"], *[""] * (len(columns) - 1)]
    titles = [texts[f"column.{column}"] for column in columns]
    frame = pd.DataFrame([title, titles, *rows], dtype=object)
    if path.suffix == ".ods":
        # The stub of pandas lists only the engines that write XLSX.
        frame.to_excel(path, index=False, header=False, engine="odf")  # type: ignore[arg-type]  # not in the stub
    else:
        frame.to_excel(path, index=False, header=False, engine="openpyxl")


if __name__ == "__main__":
    write_samples()
