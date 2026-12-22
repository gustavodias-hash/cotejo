# Cotejo

Desktop app (Python, PySide6) that looks up stock, price and lead time on supplier portals without an API, starting from a spreadsheet. It also downloads and prints quotes and datasheets, and has a headless mode. The suppliers, the simulated portals and all products are fictional.

## Commands

```bash
python -m pip install -r requirements-dev.txt
python main.py --demo                       # app with the simulated portals
python -m cotejo batch --demo --input demo/samples/itens-reposicao.xlsx --output output/resultado.xlsx
python -m unittest discover -s tests -t .   # all tests, offline
python -m ruff check .
python -m ruff format --check .
python -m demo.spreadsheets                 # regenerate demo/samples/
python -m tools.capture_screenshots         # regenerate docs/screenshots/ and the GIF, off screen
python main.py --smoke-test                 # open the app off screen, check it and close it
python -m tools.build_release               # .zip, smoke test and SHA-256 in dist/, Windows only
python -m tools.measure_batch               # time and memory of 5,000 items, off screen
python -m pip_audit -r requirements.txt -r requirements-dev.txt --ignore-vuln CVE-2026-137940
```

## Structure

- `main.py`: entry point of the interface.
- `cotejo/`: headless mode; never imports PySide6.
- `config/`: `paths.py` (folder of the project or of the `.exe`), `address.py` (safe portal addresses), `vault.py` (password vault), `settings.py` (environment), `preferences.py` (choices saved by the settings screen) and `profile.py` (loads and validates `profiles/<name>.json`).
- `core/`: batch engine, activity log and the rules for EAN-13, comparison, replenishment and changes.
- `operations/`: jobs shared by the screens and the headless mode; no Qt.
- `services/`: HTTP client with rate limit and retries, HTML parser, portal steps, item reader, result workbook, run history and printing.
- `portals/`: what the supplier and documents portals do with one item.
- `ui/`: screens, widgets and `operation_runner.py`, which runs the jobs in background threads.
- `demo/`: two simulated supplier sites with different markup, dataset, PDFs and sample spreadsheets.
- `tools/`: release build, measurements, screenshots, GIF and `social-preview.html`.
- `docs/`: `DEVELOPMENT.md` (environment, tests, build and how to create a portal profile), `performance.md` (measurements) and `INCIDENT.md` (what to do about a vulnerability).
- `tests/`: `test_headless.py` and `test_ui_operations.py` run from end to end against the simulated portals.

## Rules

- Portal paths, field names and selectors belong in the profile, never in the code.
- Commit only the `profiles/demo-supplier-*.json` profiles. Other profiles, `.env` and `output/` stay local.
- A POST is repeated only if the portal refused it before processing or if the profile marks the search as `repeatable`.
- Passwords go only to the vault of the system (`config/vault.py`), never to a file, a log or a message. Tests use a fake vault.
- Portal addresses use `https`; `http` is only for `127.0.0.1` and `localhost`. Everything that comes from a portal or from a spreadsheet has a size limit.
- Use only synthetic data: invented suppliers and products, EANs with the internal-use prefixes 200 to 299 and phones in the `(00) 90000-0000` format. Generated PDFs and spreadsheets carry the "DADOS FICTÍCIOS" notice.
- The simulated portals use only the standard library and listen only on `127.0.0.1`.
- Tests never reach the network or a real printer and never open a window (`QT_QPA_PLATFORM=offscreen`).
- Real printing is Windows only. Everything else must run on Linux too.
- Widgets are used only from the interface thread; operations report through signals.
- Each supplier has its own thread and session; the order of the results never depends on which one answers first.
- Requirements use exact pins (`tests/test_dependencies.py` checks them).
- The version is in `pyproject.toml`, `cotejo/__init__.py` and `CHANGELOG.md`; `tests/test_release.py` checks that they match.

## Conventions

- Code, comments, docstrings, test names and technical docs in English; interface text in Brazilian Portuguese.
- `README.md` in English and `README.pt-BR.md` in Portuguese, with the same content in the same order: Try it, Features, Screenshots, How it works, Technical decisions, Quality, Development, How it was built, License. They present the project; the settings, the tests and the build are in `docs/DEVELOPMENT.md`. Besides the version of Python, no versions or test counts, and measurements come from `docs/performance.md`. `tests/test_replenishment.py` uses the example of "Order quantity".
- Conventional Commits in English, in the imperative mood.
- Screenshots in `docs/screenshots/<screen>-desktop-<theme>.webp`, 1440 px wide, up to about 150 KB each. The GIF of the batch is 960 px wide.
- MIT license, and the discreet credit with the source link in the status bar and in the "Sobre" window.
- SemVer. A `v*` tag makes CI build a draft release with the package, its checksum and its attestation, published by hand. A published release is immutable.
- GitHub Actions are pinned by commit SHA, with the version in a comment, and only the release job has more than read permission.
