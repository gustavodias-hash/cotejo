# Cotejo

Cotejo looks up stock, price and lead time for a spreadsheet of items on supplier portals that have no API.

**English** · [Português](README.pt-BR.md)

[![Tests](https://github.com/gustavodias-hash/cotejo/actions/workflows/tests.yml/badge.svg)](https://github.com/gustavodias-hash/cotejo/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

![Batch of 25 items looked up in two simulated suppliers](docs/screenshots/lookup-batch-desktop-light.gif)

> The suppliers, portals and products in this repository are fictional.

Some suppliers only show stock and prices on their website, behind a login, one product at a time. Cotejo reads a spreadsheet of items, searches each one on the portals you choose and puts the answers side by side in a new workbook. The interface is in Brazilian Portuguese.

## Try it

On 64-bit Windows, download the `.zip` from the [latest release](https://github.com/gustavodias-hash/cotejo/releases/latest), extract it and run this in a terminal opened in its folder:

```powershell
.\Cotejo.exe --demo
```

The program is not signed, so Windows may show a warning the first time. To check that the `.zip` was built by this repository, use the [GitHub CLI](https://cli.github.com/) in the folder of the download:

```powershell
gh attestation verify (Get-Item Cotejo-*-windows-x64.zip) -R gustavodias-hash/cotejo
```

To run it from the source code, with Python 3.14:

```bash
git clone https://github.com/gustavodias-hash/cotejo.git
cd cotejo
python -m pip install -r requirements.txt
python main.py --demo
```

The demo starts two supplier sites on your own computer and needs no account. The file dialog opens in a folder with sample spreadsheets; start with `itens-reposicao.xlsx`.

## Features

- Search by EAN-13 or SKU, falling back to the description, for one item or a whole XLSX, XLS or ODS file
- Best price and shortest lead time among the suppliers that have the item in stock
- Suggested order quantity, when the spreadsheet has current stock, minimum stock and daily usage
- History of runs, with the prices and stock that changed since the previous one
- Quotes and datasheets in PDF, saved to a folder or with the first page sent to the printer
- Command line for scheduled runs

## Screenshots

![Finished batch, with the best offer for each item](docs/screenshots/lookup-batch-desktop-light.webp)

![Offers of two suppliers for one item, in the dark theme](docs/screenshots/lookup-item-desktop-dark.webp)

## How it works

Cotejo talks to the portals with direct HTTPS requests and fills in their forms, with no browser to install. Each portal is described by a JSON profile with its paths, fields and selectors, so a new supplier needs no new code. A failed page is requested again, but a form that may already have taken effect is not sent twice. All requests to a portal share one rate limit. When you stop a batch, it finishes the current step and keeps the items already answered.

## Order quantity

```text
reorder point      = daily usage × lead time + minimum stock
suggested quantity = reorder point + daily usage × 30 − current stock
```

The lead time comes from the supplier with the best price, and nothing is suggested while the stock is above the reorder point. With 12 units in stock, a minimum of 20, a usage of 4 per day and a lead time of 5 days, the reorder point is 4 × 5 + 20 = 40 and the suggestion is 40 + 4 × 30 − 12 = 148 units.

## Headless mode

```bash
python -m cotejo batch --demo --input demo/samples/itens-reposicao.xlsx --output output/resultado.xlsx
```

It exits with 0 when the batch is complete, 1 when it fails, 2 when an argument or setting is wrong and 130 when it is interrupted.

## Configuration

To use a real portal, copy [.env.example](.env.example) to `.env` with its address and account, and describe its pages in a file in `profiles/`. The variables, the sections of a profile and a step-by-step guide are in [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md#configuration). Printing needs Windows and [SumatraPDF](https://www.sumatrapdfreader.org/).

Cotejo does not collect data or send any to the author, and passwords stay in the Windows Credential Manager or in the `.env` file of your own computer.

## Development

CI runs the tests on Windows and Ubuntu, including whole batches against the simulated portals. The project structure, the checks and the build are in [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).

## How it was built

I designed the tool and defined its rules. The code was written with AI coding agents, mainly Claude Code, and I reviewed each change.

## License

MIT © 2026 [Gustavo Abreu Dias](https://github.com/gustavodias-hash). The Windows package also includes Python, Qt and PySide6 (LGPLv3) and the libraries in [requirements.txt](requirements.txt), each under its own license.
