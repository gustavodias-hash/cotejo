"""Write the sample spreadsheets: ``python -m demo.spreadsheets``."""

from pathlib import Path

import pandas as pd

from demo.dataset import NOTICE, PRODUCTS

SAMPLES_DIRECTORY = Path(__file__).resolve().parent / "samples"
REPLENISHMENT = "itens-reposicao.xlsx"
SIMPLE_LIST = "itens-simples.ods"
DOCUMENTS = "itens-documentos.xlsx"

REPLENISHMENT_COLUMNS = (
    "EAN",
    "SKU",
    "DESCRIÇÃO",
    "ESTOQUE ATUAL",
    "ESTOQUE MÍNIMO",
    "CONSUMO DIÁRIO",
)
SIMPLE_COLUMNS = ("EAN", "DESCRIÇÃO")

# No supplier has this product in stock.
SOLD_OUT_INDEX = 40
UNKNOWN_ITEM = "Produto que nenhum fornecedor vende"


def replenishment_rows():
    """Cover text, numeric, missing and invalid EANs plus an unknown item."""
    rows = []
    for position in range(24):
        # A step of seven visits all the categories.
        index = SOLD_OUT_INDEX if position == 23 else position * 7 % len(PRODUCTS)
        product = PRODUCTS[index]
        rows.append(
            [
                product.ean,
                product.sku,
                product.description,
                position * 11 % 60,
                15 + position * 7 % 20,
                1 + position * 3 % 8,
            ]
        )
    rows[0][0] = int(rows[0][0])
    rows[1][0] = f"{rows[1][0][0]} {rows[1][0][1:7]} {rows[1][0][7:]}"
    rows[2][0] = ""
    rows[3][:2] = ["", ""]
    rows[4][:2] = [rows[4][0][:-1] + str((int(rows[4][0][-1]) + 1) % 10), ""]
    rows[5][5] = 0.5
    rows.append(["", "", UNKNOWN_ITEM, 10, 5, 1])
    return rows


def simple_rows():
    """Every product, with no stock columns."""
    return [[product.ean, product.description] for product in PRODUCTS]


def document_rows():
    """Repeat one item on purpose."""
    order = (0, 11, 22, 6, 33, 5, 44, 0, 55, 17)
    return [[PRODUCTS[i].ean, PRODUCTS[i].description] for i in order]


def _write(path, columns, rows):
    title = [NOTICE, *[""] * (len(columns) - 1)]
    frame = pd.DataFrame([title, list(columns), *rows], dtype=object)
    if path.suffix == ".ods":
        frame.to_excel(path, index=False, header=False, engine="odf")
    else:
        frame.to_excel(path, index=False, header=False, engine="openpyxl")


def write_samples(directory=SAMPLES_DIRECTORY):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    _write(directory / REPLENISHMENT, REPLENISHMENT_COLUMNS, replenishment_rows())
    _write(directory / SIMPLE_LIST, SIMPLE_COLUMNS, simple_rows())
    _write(directory / DOCUMENTS, SIMPLE_COLUMNS, document_rows())


if __name__ == "__main__":
    write_samples()
