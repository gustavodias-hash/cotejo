# Changelog

All notable changes to this project are recorded in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.1.0] - 2026-12-21

### Added

- "Lembrar senha neste computador" and "Esquecer senha" in the settings, which keep the password of each supplier in the Windows Credential Manager. The option appears only where the system has a vault.
- Provenance attestation of the Windows package, which `gh attestation verify` checks.
- Statement that the program does not collect data, in the "Sobre" window and in the READMEs.
- Security policy, incident response and performance measurements in the repository.

### Changed

- The suppliers are queried at the same time, each one within its own request limit.
- The progress counts each item instead of steps of 1%.
- The table and the log stay responsive with thousands of items.
- The password typed in the session is used first, then the one in the vault and, at last, the one in `.env`. A field left empty no longer hides the password of `.env`.

### Fixed

- Messages of two lines were cut in the spreadsheet field.

### Security

- PDF files are read with pypdf. PyPDF2, no longer maintained, could enter an endless loop with a malformed file ([CVE-2023-36464](https://nvd.nist.gov/vuln/detail/CVE-2023-36464)).
- Portal addresses must use `https`; `http` is accepted only for `127.0.0.1` and `localhost`. A redirect from `https` to `http` is refused.
- Portal pages are limited to 5 MB and PDF files to 25 MB.
- Spreadsheets above 20 MB, 200 MB after decompression or 100,000 rows are refused before they are read.
- CI fails when a dependency has a known vulnerability, and the GitHub Actions are pinned by commit.

## [1.0.0] - 2026-12-21

### Added

- Lookup of stock, price and lead time on supplier portals over plain HTTP, for one item or for an XLSX, XLS or ODS spreadsheet.
- Search by EAN-13, with check digit validation, or by SKU, falling back to the description.
- Comparison of suppliers, suggested order quantity, and history of runs with the changes since the previous one.
- Quotes and datasheets in PDF, saved to a folder or with the first page printed on Windows.
- One JSON profile per portal, with its own request limit and number of attempts.
- Interruption that finishes the current step and keeps the items already answered.
- Desktop interface in Brazilian Portuguese, with light and dark themes and drag and drop of spreadsheets.
- Headless mode with documented exit codes.
- Demo mode with two simulated portals and synthetic data.
- Windows package with a SHA-256 checksum.

[1.1.0]: https://github.com/gustavodias-hash/cotejo/releases/tag/v1.1.0
[1.0.0]: https://github.com/gustavodias-hash/cotejo/releases/tag/v1.0.0
