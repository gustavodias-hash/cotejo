# Development

## Environment

You need Git and Python 3.14, the version that CI validates.

```bash
git clone https://github.com/gustavodias-hash/cotejo.git
cd cotejo
python -m venv .venv
```

Activate it with `.venv\Scripts\activate` on Windows or `source .venv/bin/activate` elsewhere. On Linux without a desktop, Qt also needs the system libraries listed in [tests.yml](../.github/workflows/tests.yml).

## Project structure

```text
main.py       interface entry point
cotejo/       headless mode
config/       settings, preferences and portal profiles
core/         batch engine, EAN-13, comparison, replenishment and changes
operations/   jobs shared by the interface and the headless mode
portals/      steps of each portal for one item
services/     HTTP client, parser, spreadsheets, history and printing
ui/           PySide6 screens and widgets
demo/         simulated portals, fictional data and sample spreadsheets
profiles/     portal descriptions in JSON
tests/        unit, interface and end-to-end tests
tools/        release build, screenshots and social preview
```

The screens and the headless mode call the same functions of `operations/`, which report through a context and know nothing about Qt.

## Configuration

Copy `.env.example` to `.env`, beside `main.py` or `Cotejo.exe`. Every value is optional in the demo mode.

| Variable | Value |
|---|---|
| `COTEJO_<PROFILE>_URL` | Address of the portal, with `https://`. `http://` is accepted only for `127.0.0.1` and `localhost` |
| `COTEJO_<PROFILE>_USERNAME` | Account of the portal |
| `COTEJO_<PROFILE>_PASSWORD` | Password in plain text. Leave it empty and use the [password vault](#passwords) |
| `COTEJO_DEMO` | `1` to always start in demo mode |
| `COTEJO_DATA_DIR` | Folder of the run history and of the saved settings |
| `SUMATRA_PATH` | Full path of `SumatraPDF.exe`, if it is not found automatically |

`<PROFILE>` is the name of the file in `profiles/` without `.json`, in capital letters and with `_` in place of `-`. The sections of that file are in [Create a portal profile](#create-a-portal-profile).

### Passwords

Save the password in the vault of the system: in the settings screen, type it, check "Lembrar senha neste computador" and save. On Windows it goes to the Credential Manager, under the name `Cotejo`, and never to a file of the program. "Esquecer senha" removes it.

`.env` also accepts a password, but keeps it in plain text: anyone who can read the file can read the password. Use it only where there is no vault, such as a Linux server without a desktop, where the option does not appear.

The program uses the password typed in this session, then the one in the vault and, at last, the one in `.env`. The headless mode follows the same order, so a scheduled task must run with the same Windows account that saved the password. The demo mode never touches the vault.

### Limits

| What | Limit |
|---|---|
| Page of a portal | 5 MB, after decompression |
| PDF of a portal | 25 MB |
| Input spreadsheet | 20 MB, 200 MB after decompression and 100,000 rows |

A redirect from `https` to `http` is refused. These values are in `services/portal_http_client.py` and `services/spreadsheet_guard.py`.

### Headless options

| Option | Effect |
|---|---|
| `--input`, `--output` | Spreadsheet of items and workbook to write |
| `--profiles` | Names of the profiles, separated by commas. Without it, the choice saved in the settings screen is used |
| `--log` | Exports the log to a `.csv` or `.txt` file |
| `--demo` | Uses the simulated portals |

Ctrl+C stops the batch after the current step and saves the partial result. If the output file is open in another program, the result goes to a new file with the date and time in its name. In the Windows Task Scheduler, start `.venv\Scripts\python.exe` with these arguments and set "Start in" to the project folder.

## Dependencies

```bash
python -m pip install -r requirements-dev.txt
python -m pip check
```

- `requirements.txt` has what the program imports.
- `requirements-dev.txt` adds Ruff, PyInstaller, Pillow and pip-audit, which only the tools and the checks use.

Every requirement has an exact version. After changing one, run `tests/test_dependencies.py`, which compares the files with the imports of the code. Dependabot proposes updates every week, seven days after a version is published; security updates do not wait.

## Tests

```bash
python -m unittest discover -s tests -t .
```

The tests are offline. The interface runs with Qt's `offscreen` platform, so no window appears; set `QT_QPA_PLATFORM=offscreen` to be sure of it in your own checks too. The end-to-end tests start the simulated portals on `127.0.0.1` and refuse any other address. Nothing is sent to a printer.

To run a single file, use its module name:

```bash
python -m unittest tests.test_profile
```

## Checks

CI runs these on every push, besides the tests:

```bash
python -m ruff check .
python -m ruff format --check .
python -m pip check
python -m pip_audit -r requirements.txt -r requirements-dev.txt --ignore-vuln CVE-2026-137940
```

`pip-audit` fails if any dependency, direct or not, has a known vulnerability. An exception needs its reason and a review date in this file.

Current exception, to review on 2027-01-15:

- **CVE-2026-137940, in Pillow 13.0.0.** The flaw is in ImageMath operations, which the project does not use, and Pillow is only in the development tools, outside the `.exe`. The fix is expected in Pillow 13.1.0; when it is published, update the pin and remove `--ignore-vuln` from CI, from this file and from `CLAUDE.md`.

The interface tests also check the contrast of both themes, the smallest text size, the size of everything that can be clicked and that no screen needs to scroll in a 1366 × 768 display. The interface has no animations.

`python -m tools.measure_batch` measures a long batch. The results are in [performance.md](performance.md).

## Images

```bash
python -m tools.capture_screenshots
```

This runs the demo batches in the real interface, off screen, and rewrites the screenshots and the GIF in `docs/screenshots/`. The command that renders `docs/social-preview.png` is in [tools/social-preview.html](../tools/social-preview.html).

## Build

The package is built only on Windows:

```bash
python -m tools.build_release
```

The command:

1. runs PyInstaller, with the icon and the version of the program;
2. puts the demo profiles, `.env.example`, the license and the changelog beside the `.exe`;
3. writes `dist/Cotejo-v<version>-windows-x64.zip`;
4. extracts the `.zip` to a temporary folder and runs `Cotejo.exe --smoke-test` there, off screen;
5. writes the SHA-256 in a file beside the `.zip`.

`--smoke-test` also works with `python main.py`. It checks that the password vault of Windows is found, without writing to it, reads the sample spreadsheets, runs a batch against the simulated portals, opens the main window and the "Sobre" window, closes everything and returns 0. If something fails, it returns 1 and writes the reason to `smoke-test-error.log`, beside the program.

## Release

1. Change the version in `pyproject.toml` and `cotejo/__init__.py`, and describe it in `CHANGELOG.md`. A test checks that the three match.
2. Push to `main` and wait for CI.
3. Create and push the tag, such as `v1.1.0`. CI runs the tests again, builds the package, attests where it was built and attaches the `.zip` and the `.sha256` file to a draft release.
4. Download the `.zip` of the draft and check it in PowerShell:

   ```powershell
   Get-FileHash .\Cotejo-v1.1.0-windows-x64.zip   # the same value as in the .sha256 file
   gh attestation verify .\Cotejo-v1.1.0-windows-x64.zip -R gustavodias-hash/cotejo
   ```

5. Extract it, run `Cotejo.exe --smoke-test` with `QT_QPA_PLATFORM=offscreen`, write the notes and publish the release. A published release is immutable, so a correction is always a new version.

What to do about a vulnerability is in [INCIDENT.md](INCIDENT.md).

## Create a portal profile

A profile describes the pages of one portal, so a new supplier needs no new code. Use only portals where you have an account and whose terms allow automated access.

1. Copy `profiles/demo-supplier-a.json` (search by POST, tables) or `profiles/demo-supplier-b.json` (search by GET) to `profiles/<name>.json`. The name accepts letters, numbers, `-` and `_`, and must not start with `demo-`, which is reserved for the simulated portals.
2. Open the portal in a browser and, with the developer tools, find the values of each section:

   | Section | What to fill in |
   |---|---|
   | `limits` | `requests_per_second`, `max_attempts` and `backoff_seconds`, the first wait before a new attempt. Start low |
   | `login` | Path of the page, names of the two fields, and fragments of the address or text that show a refused login |
   | `search` | Field of the term, fixed fields, and the elements of each result: link, EAN, SKU, description and next page |
   | `details` | Elements of the price, lead time, contact and warehouses, and the decimal separator |
   | `documents` | Fragments of the links of the quote and of the datasheet. All fragments of one list must be in the link |

3. An element is described by `tag` and, if needed, `class` and `attribute`. The value comes from the text or, with `value_attribute`, from that attribute.
4. Set `search.repeatable` to `true` only if repeating the search changes nothing in the portal. Without it, a POST that may have been processed is never sent again.
5. In `.env`, set `COTEJO_<NAME>_URL` and `COTEJO_<NAME>_USERNAME`, with the name in capital letters and `_` in place of `-`.
6. Open the app, type the password in the settings screen, check the access and search one known item before running a batch.

A field with a wrong name or type is reported when the profile is loaded. The rules are in [config/profile.py](../config/profile.py), with examples in `tests/test_profile.py`. Git ignores new profiles: they stay on your computer.
