"""Activity log with levels, shown on the screen and in the terminal."""

import csv
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from pathlib import Path

from core.i18n import Language, current_language, text


class LogLevel(StrEnum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"

    @property
    def label(self) -> str:
        return text(f"log.{self}")


@dataclass(frozen=True)
class LogEntry:
    level: LogLevel
    message: str
    time: datetime = field(default_factory=datetime.now)
    # The level stays in the language of the message.
    label: str = ""

    def __post_init__(self) -> None:
        if not self.label:
            object.__setattr__(self, "label", self.level.label)

    def __str__(self) -> str:
        return f"{self.time:%H:%M:%S} [{self.label}] {self.message}"


class ActivityLog:
    """Send entries to one receiver.

    Messages are read by people: they never carry raw exceptions, passwords or
    full paths. Technical details go to the ``logging`` module instead.
    """

    def __init__(self, receive: Callable[[LogEntry], None]):
        self._receive = receive

    def info(self, message: str) -> None:
        self._receive(LogEntry(LogLevel.INFO, message))

    def warning(self, message: str) -> None:
        self._receive(LogEntry(LogLevel.WARNING, message))

    def error(self, message: str) -> None:
        self._receive(LogEntry(LogLevel.ERROR, message))


def export_log(entries: Iterable[LogEntry], path: str | Path) -> None:
    """Write a CSV that opens in Excel, or plain text for any other extension.

    Excel separates the columns by the decimal separator that the language leaves
    free: a semicolon in Portuguese and a comma in English.
    """
    path = Path(path)
    if path.suffix.lower() == ".csv":
        with path.open("w", encoding="utf-8-sig", newline="") as file:
            portuguese = current_language() == Language.PORTUGUESE
            writer = csv.writer(file, delimiter=";" if portuguese else ",")
            columns = ("log.column_time", "log.column_level", "log.column_message")
            writer.writerow([text(key) for key in columns])
            for entry in entries:
                time = entry.time.isoformat(sep=" ", timespec="seconds")
                writer.writerow((time, entry.label, entry.message))
        return
    lines = "".join(f"{entry.time:%Y-%m-%d} {entry}\n" for entry in entries)
    path.write_text(lines, encoding="utf-8")
