# Cotejo

A desktop app that looks up stock, price and lead time for a spreadsheet of items, on supplier portals that have no API.

**English** · [Português](README.pt-BR.md)

[![Tests](https://github.com/gustavodias-hash/cotejo/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/gustavodias-hash/cotejo/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

**[Download for Windows](https://github.com/gustavodias-hash/cotejo/releases/latest)**, with a demo mode that needs no account

![Batch of 25 items looked up in two simulated suppliers](docs/screenshots/lookup-batch-desktop-light.gif)

> The suppliers, portals and products in this repository are fictional.

Some suppliers only show stock and prices on their website, behind a login, one product at a time. Cotejo reads a spreadsheet of items, searches each one on the portals you choose and puts the answers side by side in a new workbook. The interface is in English and Brazilian Portuguese.

**Stack:** Python, PySide6 (Qt), Requests, pandas, openpyxl and PyInstaller.

## Try it

On 64-bit Windows, download the `.zip` from the [latest release](https://github.com/gustavodias-hash/cotejo/releases/latest), extract it and run this in a terminal opened in its folder:

```powershell
.\Cotejo.exe --demo
```

The program is not signed, so Windows may show a warning the first time. To check that this repository built the `.zip`, run this in the folder of the download, with the [GitHub CLI](https://cli.github.com/):

```powershell
gh attestation verify (Get-Item Cotejo-*-windows-x64.zip) -R gustavodias-hash/cotejo
```

The demo starts two supplier sites on your own computer. The file dialog opens in a folder with sample spreadsheets; start with `replenishment-items.xlsx`. The program follows the language of the system, and the EN and PT buttons at the top change it at any moment. To run it from the source code, see [Development](#development).

## Features

- Search by EAN-13 or SKU, falling back to the description, for one item or a whole XLSX, XLS or ODS file
- Best price and shortest lead time among the suppliers that have the item in stock
- Suggested order quantity, when the spreadsheet has current stock, minimum stock and daily usage
- History of runs, with the prices and stock that changed since the previous one
- Quotes and datasheets in PDF, saved to a folder or with the first page sent to the printer
- Command line for scheduled runs
- Interface, workbooks and demo in English or Portuguese, with light and dark themes

## Screenshots

<table>
  <tr>
    <td width="50%">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/lookup-batch-desktop-dark.webp">
        <img src="docs/screenshots/lookup-batch-desktop-light.webp" alt="Finished batch, with the best offer for each item">
      </picture>
      <br><sub>Finished batch</sub>
    </td>
    <td width="50%">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/history-desktop-dark.webp">
        <img src="docs/screenshots/history-desktop-light.webp" alt="History of runs, with the changes of price and stock">
      </picture>
      <br><sub>History and changes</sub>
    </td>
  </tr>
  <tr>
    <td width="50%">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/lookup-item-desktop-dark.webp">
        <img src="docs/screenshots/lookup-item-desktop-light.webp" alt="Offers of two suppliers for one item">
      </picture>
      <br><sub>One item</sub>
    </td>
    <td width="50%">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/settings-desktop-dark.webp">
        <img src="docs/screenshots/settings-desktop-light.webp" alt="Settings, with the accounts of the suppliers">
      </picture>
      <br><sub>Settings</sub>
    </td>
  </tr>
</table>

## How it works

```mermaid
flowchart LR
    I["Spreadsheet of items"] --> C["Cotejo"]
    C <-->|"profile A"| A["Portal of supplier A"]
    C <-->|"profile B"| B["Portal of supplier B"]
    C --> O["Workbook with offers<br/>and changes"]
```

Cotejo signs in to each portal, fills in its search form and reads the answer with direct HTTPS requests, so there is no browser to install. Each portal is described by a JSON profile with its paths, fields and selectors. When you stop a batch, it finishes the current step and keeps the items already answered.

### Order quantity

```text
reorder point      = daily usage × lead time + minimum stock
suggested quantity = reorder point + daily usage × 30 − current stock
```

The lead time comes from the supplier with the best price, and nothing is suggested while the stock is above the reorder point. With 12 units in stock, a minimum of 20, a usage of 4 per day and a lead time of 5 days, the reorder point is 4 × 5 + 20 = 40 and the suggestion is 40 + 4 × 30 − 12 = 148 units.

### Command line

```bash
python -m cotejo batch --demo --input demo/samples/en/replenishment-items.xlsx --output output/results.xlsx
```

It exits with 0 when the batch is complete, 1 when it fails, 2 when an argument or setting is wrong and 130 when it is interrupted. `--lang en` or `--lang pt-BR` sets the language of the messages and of the workbook.

### Real portals

Copy [.env.example](.env.example) to `.env` with the address and the account of the portal, and describe its pages in a file in `profiles/`. The [step-by-step guide](docs/DEVELOPMENT.md#create-a-portal-profile) covers both. Use only portals where you have an account and whose terms allow automated access. Printing needs Windows and [SumatraPDF](https://www.sumatrapdfreader.org/).

## Technical decisions

- **Profiles instead of code.** Everything that is particular to a portal stays in its JSON file, which is checked when it is loaded, so a new supplier needs no new code.
- **One thread for each supplier.** The suppliers answer at the same time, and each one keeps its own session and request limit. In a batch of 200 items, this took the time from 41 to 30 seconds.
- **No form sent twice by accident.** A page that fails is requested again, but a form that may already have taken effect is not, unless the profile says that repeating it is harmless.
- **Table cells inside Qt.** A batch may have thousands of rows. With 5,000 items, the longest pause of the window went from 710 to 139 ms.
- **Passwords in the vault of the system.** On Windows they go to the Credential Manager, and never to a log or to a file of the program.

The measurements are in [docs/performance.md](docs/performance.md).

## Quality

- **Tests:** on each push, CI runs whole batches against the simulated portals, on Windows and Linux, and checks the interface, the types, the style and the dependencies.
- **Security:** portals only over HTTPS, size limits for every page and file, and releases that can be traced to this repository.
- **Privacy:** Cotejo does not collect data or send any to the author.

## Development

With Python 3.14:

```bash
git clone https://github.com/gustavodias-hash/cotejo.git
cd cotejo
python -m pip install -r requirements.txt
python main.py --demo
```

The settings, the tests, the project structure and the build are in [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).

## How it was built

I designed the tool and defined its rules. The code was written with AI coding agents, mainly Claude Code, and I reviewed each change.

## License

MIT © 2026 [Gustavo Abreu Dias](https://github.com/gustavodias-hash). The Windows package also includes Python, Qt and PySide6 (LGPLv3) and the libraries in [requirements.txt](requirements.txt), each under its own license.
