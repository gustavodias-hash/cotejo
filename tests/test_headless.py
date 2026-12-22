"""Headless mode, end to end against both simulated portals."""

import contextlib
import io
import os
import signal
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from openpyxl import load_workbook

from config.paths import APPLICATION_DIRECTORY
from config.settings import ApplicationSettings
from cotejo import cli
from demo import spreadsheets
from demo.dataset import SUPPLIER_A, SUPPLIER_B
from demo.runtime import start_demo
from services.history_service import CANCELLED, COMPLETED, HistoryService
from tests.support import NetworkGuardMixin

SAMPLE = spreadsheets.SAMPLES_DIRECTORY / spreadsheets.REPLENISHMENT


class HeadlessTests(NetworkGuardMixin, unittest.TestCase):
    def setUp(self):
        super().setUp()
        temporary = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.output = self.directory / "resultado.xlsx"
        self.data = self.directory / "dados"

        def start(settings, latency):
            return start_demo(settings, self.data, latency)

        demo = patch("demo.runtime.start_demo", start)
        demo.start()
        self.addCleanup(demo.stop)

    def run_cli(self, *extra, sample=SAMPLE, demo=True):
        arguments = ["batch", "--input", str(sample), "--output", str(self.output)]
        arguments += ["--lang", "pt-BR"]
        self.stdout, self.stderr = io.StringIO(), io.StringIO()
        with (
            contextlib.redirect_stdout(self.stdout),
            contextlib.redirect_stderr(self.stderr),
        ):
            return cli.main([*arguments, *(["--demo"] if demo else []), *extra])

    def sheet(self, name):
        workbook = load_workbook(self.output)
        self.addCleanup(workbook.close)
        titles, *rows = workbook[name].iter_rows(values_only=True)
        return [dict(zip(titles, row, strict=True)) for row in rows]

    def test_complete_batch_with_both_suppliers(self):
        log = self.directory / "registro.csv"
        code = self.run_cli(
            "--profiles", f"{SUPPLIER_A}, {SUPPLIER_B}", "--log", str(log)
        )
        self.assertEqual(code, 0, self.stderr.getvalue())

        items = self.sheet("Itens")
        self.assertEqual(len(items), 25)
        situations = {row["SITUAÇÃO"] for row in items}
        self.assertLessEqual(
            {"Repor", "Estoque suficiente", "Não encontrado"}, situations
        )
        self.assertIn("Sem estoque nos fornecedores", situations)
        self.assertEqual(len(self.sheet("Comparação")), 50)
        self.assertTrue(self.sheet("Mudanças"))
        self.assertIn("[info] Lote concluído: 25 itens.", self.stdout.getvalue())
        self.assertIn("Lote concluído", log.read_text(encoding="utf-8-sig"))

        latest, example = HistoryService(self.data).list_runs()
        self.assertEqual((latest.status, latest.item_count), (COMPLETED, 25))
        self.assertTrue(latest.changes)
        self.assertEqual(example.changes, ())

    def test_second_run_finds_no_changes(self):
        self.assertEqual(self.run_cli("--profiles", SUPPLIER_A), 0)
        self.assertEqual(self.run_cli("--profiles", SUPPLIER_A), 0)
        (row,) = self.sheet("Mudanças")
        self.assertEqual(row["ITEM"], "Nenhuma mudança desde a execução anterior.")

    def test_saved_choice_is_used_without_profiles(self):
        settings = ApplicationSettings()
        settings.preferences.profiles = [SUPPLIER_B]
        settings.preferences.save(self.data)
        self.assertEqual(self.run_cli(), 0)
        suppliers = {row["FORNECEDOR"] for row in self.sheet("Comparação")}
        self.assertEqual(suppliers, {"Maruvira Distribuidora (demo)"})

    def test_stop_signals_save_the_partial_result(self):
        for number in cli.STOP_SIGNALS:
            with self.subTest(signal=number.name):
                self.output.unlink(missing_ok=True)
                before = signal.getsignal(number)
                show = cli._print_entry
                raised = []

                def interrupt(entry, number=number, raised=raised, show=show):
                    show(entry)
                    if "Repor" in entry.message and not raised:
                        raised.append(True)
                        # Only the main thread runs the handler, as in Ctrl+C.
                        signal.raise_signal(number)

                with patch.object(cli, "_print_entry", interrupt):
                    code = self.run_cli()
                self.assertEqual(code, 130)
                self.assertIn("Interrompendo", self.stdout.getvalue())
                self.assertLess(len(self.sheet("Itens")), 25)
                self.assertEqual(signal.getsignal(number), before)
                latest = HistoryService(self.data).list_runs()[0]
                self.assertEqual(latest.status, CANCELLED)

    def test_failures_return_one(self):
        code = self.run_cli(sample=self.directory / "ausente.xlsx")
        self.assertEqual(code, 1)
        self.assertIn("[erro] A planilha de itens", self.stdout.getvalue())
        self.assertFalse(self.output.exists())

    def test_configuration_problems_return_two(self):
        self.assertEqual(self.run_cli("--profiles", "ausente"), 2)
        self.assertIn("Perfil não encontrado", self.stderr.getvalue())
        with patch.dict(os.environ, {"COTEJO_DATA_DIR": str(self.data)}):
            self.assertEqual(self.run_cli("--profiles", SUPPLIER_A, demo=False), 2)
        self.assertIn("COTEJO_DEMO_SUPPLIER_A_URL", self.stderr.getvalue())

    def test_wrong_arguments_return_two(self):
        self.output = self.directory / "resultado.csv"
        with self.assertRaises(SystemExit) as caught:
            self.run_cli()
        self.assertEqual(caught.exception.code, 2)

    def test_module_runs_without_loading_the_interface(self):
        code = (
            "import sys, cotejo.cli, demo.runtime;"
            "sys.exit(any(name.startswith('PySide6') for name in sys.modules))"
        )
        result = subprocess.run(
            [sys.executable, "-c", code],
            cwd=APPLICATION_DIRECTORY,
            capture_output=True,
            timeout=60,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
