# Changelog

All notable changes to this project are recorded in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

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

[1.0.0]: https://github.com/gustavodias-hash/cotejo/releases/tag/v1.0.0
