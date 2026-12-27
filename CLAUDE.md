# Cotejo

Desktop app (Python, PySide6) that looks up stock, price and lead time on supplier portals without an API, starting from a spreadsheet. It also downloads and prints quotes and datasheets, and has a headless mode. The suppliers, the simulated portals and all products are fictional.

## Commands

```bash
python -m pip install -r requirements-dev.txt
python main.py --demo                       # app with the simulated portals
python -m cotejo batch --demo --input demo/samples/en/replenishment-items.xlsx --output output/results.xlsx
python -m unittest discover -s tests -t .   # all tests, offline
python -m ruff check .
python -m ruff format --check .
python -m mypy main.py core services operations config portals cotejo ui demo tools tests
python -m demo.spreadsheets                 # regenerate demo/samples/
python -m tools.capture_screenshots         # regenerate docs/screenshots/ and the GIFs in both languages, off screen
python main.py --smoke-test                 # open the app off screen, check it and close it
python -m tools.build_release               # .zip, smoke test and SHA-256 in dist/, Windows only
python -m tools.measure_batch               # time and memory of 5,000 items, off screen
python -m pip_audit -r requirements-lock.txt --ignore-vuln CVE-2026-137940
```

## Structure

- `main.py`: entry point of the interface.
- `cotejo/`: headless mode; never imports PySide6.
- `config/`: `paths.py` (folder of the project or of the `.exe`), `address.py` (safe portal addresses), `vault.py` (password vault), `settings.py` (environment), `language.py` (language of the run), `preferences.py` (choices saved by the settings screen) and `profile.py` (loads and validates `profiles/<name>.json`).
- `core/`: batch engine, activity log and the rules for EAN-13, comparison, replenishment and changes. `i18n.py` has the language in use, the plurals and the formats of numbers, prices and dates; `messages/` has the texts of the program, one catalog per language.
- `operations/`: jobs shared by the screens and the headless mode; no Qt.
- `services/`: HTTP client with rate limit and retries, HTML parser, portal steps, item reader, result workbook, run history and printing.
- `portals/`: what the supplier and documents portals do with one item.
- `ui/`: screens, widgets, `language.py`, which tells the open window that the language changed, and `operation_runner.py`, which runs the jobs in background threads.
- `demo/`: two simulated supplier sites with different markup, dataset, PDFs and sample spreadsheets (`samples/en/` and `samples/pt-BR/`). Its texts are in `messages/`.
- `tools/`: release build, measurements, screenshots, GIF and `social-preview.html`.
- `docs/`: `DEVELOPMENT.md` (environment, tests, build and how to create a portal profile), `performance.md` (measurements) and `INCIDENT.md` (what to do about a vulnerability).
- `tests/`: `test_headless.py` and `test_ui_operations.py` run from end to end against the simulated portals.

## Rules

- Portal paths, field names and selectors belong in the profile, never in the code.
- Commit only the `profiles/demo-supplier-*.json` profiles. Other profiles, `.env` and `output/` stay local.
- A POST is repeated only if the portal refused it before processing or if the profile marks the search as `repeatable`.
- Passwords go only to the vault of the system (`config/vault.py`), never to a file, a log or a message. Tests use a fake vault.
- Portal addresses use `https`; `http` is only for `127.0.0.1` and `localhost`. Everything that comes from a portal or from a spreadsheet has a size limit.
- Every text of the interface, of the files and of the demo comes from the catalogs, in English and in Brazilian Portuguese, and both change together. The English is written for the reader, never word by word.
- Use only synthetic data: invented suppliers and products, EANs with the internal-use prefixes 200 to 299 and phones in the `(00) 90000-0000` format. Generated PDFs and spreadsheets carry the "DADOS FICTÍCIOS" notice.
- The simulated portals use only the standard library and listen only on `127.0.0.1`.
- Tests never reach the network or a real printer and never open a window (`QT_QPA_PLATFORM=offscreen`).
- Real printing is Windows only. Everything else must run on Linux too.
- Widgets are used only from the interface thread; operations report through signals.
- Each supplier has its own thread and session; the order of the results never depends on which one answers first.
- `requirements.txt` and `requirements-dev.txt` list only the direct dependencies, with exact pins. `requirements-lock.txt` is generated from them, with every version and hash, and CI installs only from it. Never edit it by hand: the command is in `docs/DEVELOPMENT.md`, and `tests/test_dependencies.py` checks the three files.
- `mypy --strict` has no errors. The core, the services and the headless mode annotate every function; in `ui/`, `demo/`, `tools/` and `tests/` the annotation is optional. `Any`, `cast` and `# type: ignore[code]` need the reason beside them.
- The version is in `pyproject.toml`, `cotejo/__init__.py` and `CHANGELOG.md`; `tests/test_release.py` checks that they match.

## Conventions

- Code, comments, docstrings, test names and technical docs in English.
- `README.md` in English and `README.pt-BR.md` in Portuguese, with the same content in the same order and up to 400 words of text each, without counting tables, images and code. There is no fixed list of sections. They present the project; the settings, the command line, the order quantity, real portals, the tests and the build are in `docs/DEVELOPMENT.md`. Besides the version of Python, no versions or test counts, and measurements come from `docs/performance.md`. `tests/test_replenishment.py` uses the example of "Order quantity", in `docs/DEVELOPMENT.md`.
- Conventional Commits in English, in the imperative mood. One change per commit, made when it is ready and its test passes, with a title of up to 72 characters and a body, up to 3 lines, only when the reason is not obvious. Never rewrite pushed history or change a date. A push, a pull request or a release needs the author's authorization.
- Screenshots in `docs/screenshots/<screen>-desktop-<theme>.webp` in English, with `-pt` before the extension in Portuguese, 1440 px wide, up to about 150 KB each. The GIFs of the batch are 960 px wide. Each README uses the ones of its language.
- MIT license, and the discreet credit with the source link in the status bar and in the "About" window.
- SemVer. A `v*` tag makes CI build a draft release with the package, its checksum and its attestation, published by hand. Its notes have up to 80 words on what changed for the user, besides the SHA-256 and the command that checks the file. A published release is immutable.
- GitHub Actions are pinned by commit SHA, with the version in a comment, and only the release job has more than read permission.

### Shared standards

- The rules live outside this repository, in Portuguese. `../PADRAO-REPOSITORIOS.md` covers the repository itself. Before a change, read the matching file, and finish with its self-review:
  - `../DIRETRIZES-INTERFACE.md`: a screen, a style or an interface text.
  - `../DIRETRIZES-SEGURANCA.md`: code, configuration or infrastructure.
  - `../DIRETRIZES-BANCO-DADOS.md`: a schema, a migration or a query.
  - `../DIRETRIZES-ARQUITETURA.md`: a module, an API, an integration or error handling.
  - `../DIRETRIZES-TESTES.md`: any new behavior, any bug fix and the test suite.
  - `../DIRETRIZES-OPERACAO.md`: only if the next item says that operations are on.
- Interface: **Qt**, level **2**. Security: **Desktop**, level **2**. Database: none. Architecture: **Desktop and CLI**, level **2**. Tests: **Desktop and CLI**, level **2**. Operations: **off**.
- Open an `../INTERFACE-*.md`, `../SEGURANCA-*.md`, `../BANCO-*.md`, `../ARQUITETURA-*.md`, `../TESTES-*.md` or `../OPERACAO-*.md` file only when a routing table asks for it. They are a repertoire to decide from, not a checklist.
- The published look, structure and contracts of this project win. Any other exception goes in "Exceptions to the standard", with a reason, an owner and a review date.
