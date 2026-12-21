import csv
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from core.activity_log import LogEntry, LogLevel, export_log
from tests.support import RecordedLog

ENTRIES = (
    LogEntry(LogLevel.INFO, "Lote iniciado; 2 itens", datetime(2026, 5, 4, 8, 30, 1)),
    LogEntry(LogLevel.ERROR, "Falha na conexão", datetime(2026, 5, 4, 8, 30, 2)),
)


class ActivityLogTests(unittest.TestCase):
    def test_each_method_uses_its_level(self):
        log = RecordedLog()
        log.info("a")
        log.warning("b")
        log.error("c")
        self.assertEqual(
            [(entry.level.value, entry.message) for entry in log.entries],
            [("info", "a"), ("aviso", "b"), ("erro", "c")],
        )

    def test_line_shows_time_and_level(self):
        self.assertEqual(str(ENTRIES[1]), "08:30:02 [erro] Falha na conexão")


class ExportTests(unittest.TestCase):
    def export(self, name):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / name
            export_log(ENTRIES, path)
            return path.read_bytes()

    def test_csv_opens_in_excel_and_keeps_separators_inside_messages(self):
        content = self.export("log.CSV").decode("utf-8-sig")
        rows = list(csv.reader(content.splitlines(), delimiter=";"))
        self.assertEqual(rows[0], ["DATA E HORA", "NÍVEL", "MENSAGEM"])
        self.assertEqual(
            rows[1], ["2026-05-04 08:30:01", "info", "Lote iniciado; 2 itens"]
        )
        self.assertTrue(self.export("log.csv").startswith(b"\xef\xbb\xbf"))

    def test_text_has_one_line_per_entry(self):
        lines = self.export("log.txt").decode("utf-8").splitlines()
        self.assertEqual(lines[0], "2026-05-04 08:30:01 [info] Lote iniciado; 2 itens")
        self.assertEqual(len(lines), 2)


if __name__ == "__main__":
    unittest.main()
