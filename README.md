# Cotejo

A desktop app for people who buy from suppliers whose portals have no API. It reads a spreadsheet of items, looks up stock, price and lead time on each portal and puts the answers side by side in a new workbook. **[Download it for Windows](https://github.com/gustavodias-hash/cotejo/releases/latest)**; the demo mode needs no account.

**English** · [Português](README.pt-BR.md)

[![Tests](https://github.com/gustavodias-hash/cotejo/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/gustavodias-hash/cotejo/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

![Batch of 25 items looked up in two simulated suppliers](docs/screenshots/lookup-batch-desktop-light.gif)

> The suppliers, portals and products in this repository are fictional.

## Try the demo

On 64-bit Windows, extract the downloaded `.zip` and run this in its folder:

```powershell
.\Cotejo.exe --demo
```

It starts two supplier sites on your own computer. The file dialog opens on the sample spreadsheets; start with `replenishment-items.xlsx`.

The program is not signed, so Windows may show a warning. To check that this repository built the `.zip`, use the [GitHub CLI](https://cli.github.com/) in the folder of the download:

```powershell
gh attestation verify (Get-Item Cotejo-*-windows-x64.zip) -R gustavodias-hash/cotejo
```

## What you get

- Search by EAN-13, SKU or description, for one item or a whole XLSX, XLS or ODS file
- Best price and shortest lead time among the suppliers with stock, and a [suggested order quantity](docs/DEVELOPMENT.md#order-quantity)
- History of runs, with the prices and stock that changed since the previous one
- Quotes and datasheets in PDF, saved or printed
- [Command line](docs/DEVELOPMENT.md#command-line) for scheduled runs
- Interface and workbooks in English or Portuguese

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

Cotejo signs in, fills in the search form and reads the answer over HTTPS, with no browser to install.

- **A profile, not code, for each portal.** Paths, fields and selectors stay in a JSON file, checked when it is loaded. A [new supplier](docs/DEVELOPMENT.md#real-portals) needs no new code.
- **One thread for each supplier.** Each one keeps its own session and request limit. A batch of 200 items went [from 41 to 30 seconds](docs/performance.md).
- **No form sent twice by accident.** A page that fails is requested again. A form that may have taken effect is not, unless the profile allows it.

Saved passwords go to the Windows Credential Manager, and Cotejo collects no data. Use it only on portals where you have an account and whose terms allow automated access.

## Development

It uses Python 3.14, PySide6 (Qt), Requests, pandas and openpyxl.

```bash
git clone https://github.com/gustavodias-hash/cotejo.git
cd cotejo
python -m pip install -r requirements.txt
python main.py --demo
```

Settings, tests and build: [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).

I defined the product and its rules, tested each version and decided what shipped. The code was written with AI coding agents, mainly Claude Code.

## License

MIT © 2026 [Gustavo Abreu Dias](https://github.com/gustavodias-hash). The Windows package also includes Python, Qt and PySide6 (LGPLv3) and the libraries in [requirements.txt](requirements.txt), each under its own license.
