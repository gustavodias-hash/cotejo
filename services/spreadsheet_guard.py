"""Limits of the input spreadsheet, checked before the file is really read.

XLSX and ODS files are ZIP archives of XML. A small one can expand to gigabytes
of XML, or to millions of cells with a single "repeat" attribute, so the XML is
scanned in parts, without building any table.
"""

import posixpath
import re
import zipfile
from pathlib import Path
from typing import NoReturn
from xml.parsers import expat

from core.i18n import text

MAXIMUM_FILE_MEGABYTES = 20
MAXIMUM_UNPACKED_MEGABYTES = 200
MAXIMUM_ENTRIES = 5_000
MAXIMUM_ROWS = 100_000
# The reader makes every row as wide as the widest one.
MAXIMUM_CELLS = 20_000_000

MEGABYTE = 1024 * 1024
PART_BYTES = 256 * 1024

_OFFICE = "urn:oasis:names:tc:opendocument:xmlns:office:1.0"
_TABLE = "urn:oasis:names:tc:opendocument:xmlns:table:1.0"
_SHEET = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_LINK = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


class SpreadsheetLimitError(Exception):
    """The spreadsheet passes a limit; the message is safe to show."""


class _EnoughError(Exception):
    """The first sheet has ended, so the rest of the XML does not matter."""


def too_many_rows() -> str:
    return text("sheet.too_many_rows", thousands=MAXIMUM_ROWS // 1000)


def check_spreadsheet(path: str | Path) -> None:
    """Refuse a spreadsheet that is too big; the content is not validated here."""
    path = Path(path)
    if path.stat().st_size > MAXIMUM_FILE_MEGABYTES * MEGABYTE:
        raise SpreadsheetLimitError(
            text("sheet.too_large", limit=MAXIMUM_FILE_MEGABYTES)
        )
    # The XLS format itself stops at 65,536 rows and 256 columns.
    if path.suffix.lower() == ".xls":
        return

    with zipfile.ZipFile(path) as archive:
        entries = archive.infolist()
        # The archive never returns more than the size that it declares.
        unpacked = sum(entry.file_size for entry in entries)
        if len(entries) > MAXIMUM_ENTRIES:
            raise SpreadsheetLimitError(text("sheet.too_many_parts"))
        if unpacked > MAXIMUM_UNPACKED_MEGABYTES * MEGABYTE:
            raise SpreadsheetLimitError(
                text("sheet.unpacked_too_large", limit=MAXIMUM_UNPACKED_MEGABYTES)
            )
        if path.suffix.lower() == ".ods":
            _scan(archive, "content.xml", _OdsCounter())
            return
        sheet = _first_sheet(archive)
        # The reader has its own limit of rows for an unusual structure.
        if sheet is not None:
            _scan(archive, sheet, _XlsxCounter())


class _Counter:
    """Follow the last row and the last column that have a value."""

    def __init__(self) -> None:
        self.row = 0
        self.widest = 0

    def add(self, row: int, column: int) -> None:
        self.widest = max(self.widest, column)
        if row > MAXIMUM_ROWS:
            raise SpreadsheetLimitError(too_many_rows())
        if row * self.widest > MAXIMUM_CELLS:
            raise SpreadsheetLimitError(text("sheet.too_many_columns"))

    def start(self, name: str, attributes: dict[str, str]) -> None:
        raise NotImplementedError

    def end(self, name: str) -> None:
        pass


class _XlsxCounter(_Counter):
    def __init__(self) -> None:
        super().__init__()
        self.column = 0

    def start(self, name: str, attributes: dict[str, str]) -> None:
        if name == f"{_SHEET} row":
            # Never back, so repeated numbers cannot hide rows.
            self.row = max(self.row + 1, int(attributes.get("r", 0)))
            self.column = 0
        elif name == f"{_SHEET} c":
            self.column += 1
            letters = re.match(r"[A-Z]{1,3}", attributes.get("r", ""))
            if letters is not None:
                self.column = _column_number(letters.group())
        elif name in (f"{_SHEET} v", f"{_SHEET} is"):
            self.add(self.row, self.column)


class _OdsCounter(_Counter):
    """Blank rows and cells count only when a value comes after them."""

    def __init__(self) -> None:
        super().__init__()
        self.repeat = 1
        self.column = 0
        self.last_value = 0

    def start(self, name: str, attributes: dict[str, str]) -> None:
        if name == f"{_TABLE} table-row":
            self.repeat = _repeat(attributes, "rows")
            self.column = self.last_value = 0
        elif name in (f"{_TABLE} table-cell", f"{_TABLE} covered-table-cell"):
            self.column += _repeat(attributes, "columns")
            if f"{_OFFICE} value-type" in attributes:
                self.last_value = self.column

    def end(self, name: str) -> None:
        if name == f"{_TABLE} table-row":
            self.row += self.repeat
            if self.last_value:
                self.add(self.row, self.last_value)
        elif name == f"{_TABLE} table":
            raise _EnoughError


class _Collector:
    """Keep the attributes of one kind of element."""

    def __init__(self, tag: str) -> None:
        self.tag = tag
        self.found: list[dict[str, str]] = []

    def start(self, name: str, attributes: dict[str, str]) -> None:
        if name.rpartition(" ")[2] == self.tag:
            self.found.append(attributes)

    def end(self, name: str) -> None:
        pass


def _first_sheet(archive: zipfile.ZipFile) -> str | None:
    """Return the entry of the first sheet, the only one that is read."""
    names = set(archive.namelist())
    if not {"xl/workbook.xml", "xl/_rels/workbook.xml.rels"} <= names:
        return None
    sheets, links = _Collector("sheet"), _Collector("Relationship")
    _scan(archive, "xl/workbook.xml", sheets)
    _scan(archive, "xl/_rels/workbook.xml.rels", links)
    targets = {
        link.get("Id"): posixpath.normpath(
            posixpath.join("/xl", link.get("Target", ""))
        ).lstrip("/")
        for link in links.found
        if link.get("Type", "").endswith("/worksheet")
    }
    for sheet in sheets.found:
        target = targets.get(sheet.get(f"{_LINK} id"))
        if target in names:
            return target
    return None


def _scan(archive: zipfile.ZipFile, name: str, reader: _Counter | _Collector) -> None:
    parser = expat.ParserCreate(namespace_separator=" ")
    parser.StartElementHandler = reader.start
    parser.EndElementHandler = reader.end
    parser.StartDoctypeDeclHandler = _refuse_doctype
    with archive.open(name) as file:
        try:
            while part := file.read(PART_BYTES):
                parser.Parse(part)
            parser.Parse(b"", True)
        except _EnoughError:
            pass


def _refuse_doctype(*_arguments: object) -> NoReturn:
    """No spreadsheet program writes one, and it could define endless entities."""
    raise ValueError("DOCTYPE in a spreadsheet")


def _repeat(attributes: dict[str, str], kind: str) -> int:
    return max(0, int(attributes.get(f"{_TABLE} number-{kind}-repeated", 1)))


def _column_number(letters: str) -> int:
    number = 0
    for letter in letters:
        number = number * 26 + ord(letter) - ord("A") + 1
    return number
