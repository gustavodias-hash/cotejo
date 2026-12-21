"""Activity log with levels, shown on the screen and in the terminal."""

import csv
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from pathlib import Path


class LogLevel(StrEnum):
    INFO = "info"
    WARNING = "aviso"
    ERROR = "erro"


@dataclass(frozen=True)
class LogEntry:
    level: LogLevel
    message: str
    time: datetime = field(default_factory=datetime.now)

    def __str__(self):
        return f"{self.time:%H:%M:%S} [{self.level}] {self.message}"


class ActivityLog:
    """Send entries to one receiver.

    Messages are read by people: they never carry raw exceptions, passwords or
    full paths. Technical details go to the ``logging`` module instead.
    """

    def __init__(self, receive: Callable[[LogEntry], None]):
        self._receive = receive

    def info(self, message: str):
        self._receive(LogEntry(LogLevel.INFO, message))

    def warning(self, message: str):
        self._receive(LogEntry(LogLevel.WARNING, message))

    def error(self, message: str):
        self._receive(LogEntry(LogLevel.ERROR, message))


def export_log(entries: Iterable[LogEntry], path: str | Path):
    """Write a CSV that opens in Excel, or plain text for any other extension."""
    path = Path(path)
    if path.suffix.lower() == ".csv":
        with path.open("w", encoding="utf-8-sig", newline="") as file:
            writer = csv.writer(file, delimiter=";")
            writer.writerow(("DATA E HORA", "NÍVEL", "MENSAGEM"))
            for entry in entries:
                time = entry.time.isoformat(sep=" ", timespec="seconds")
                writer.writerow((time, entry.level.value, entry.message))
        return
    lines = "".join(f"{entry.time:%Y-%m-%d} {entry}\n" for entry in entries)
    path.write_text(lines, encoding="utf-8")
