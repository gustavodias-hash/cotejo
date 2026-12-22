import io
import os
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from pypdf import PdfReader

from config.settings import ApplicationSettings
from core.app_state import app_state
from demo.dataset import SUPPLIER_A, catalog
from demo.i18n import notice
from demo.pdf import build_quote
from services import printing_service
from services.printing_service import (
    PRINT_TIMEOUT_SECONDS,
    PrintFailureReason,
    PrintingError,
    extract_first_page,
    get_default_printer,
    list_printers,
    pdf_file_name,
    print_pdf,
    resolve_print_executable,
)

CONFIGURED_PATH = os.path.join("X:\\", "configuracao-sintetica", "SumatraPDF.exe")
PATH_EXECUTABLE = os.path.join("Y:\\", "path-sintetico", "SumatraPDF.exe")
SYNTHETIC_PDF_PATH = os.path.join("X:\\", "temporario", "pagina.pdf")
SYNTHETIC_PRINTER = "Impressora sintética"


class PrintFailureReasonTests(unittest.TestCase):
    def test_values_are_preserved(self):
        self.assertEqual(PrintFailureReason.PDF_UNAVAILABLE.value, "pdf_unavailable")
        self.assertEqual(
            PrintFailureReason.PRINTER_UNAVAILABLE.value,
            "printer_unavailable",
        )
        self.assertEqual(
            PrintFailureReason.EXECUTABLE_UNAVAILABLE.value,
            "executable_unavailable",
        )
        self.assertEqual(PrintFailureReason.TIMEOUT.value, "timeout")
        self.assertEqual(PrintFailureReason.INITIALIZATION.value, "initialization")
        self.assertEqual(PrintFailureReason.NONZERO_EXIT.value, "nonzero_exit")
        self.assertEqual(PrintFailureReason.EXECUTION.value, "execution")


@unittest.skipUnless(sys.platform == "win32", "real printing is Windows only")
class PrintExecutableResolverTests(unittest.TestCase):
    def test_valid_explicit_path(self):
        with (
            patch("services.printing_service.os.path.isfile", return_value=True),
            patch("services.printing_service.shutil.which") as which,
        ):
            result = resolve_print_executable(CONFIGURED_PATH)

        self.assertEqual(result, printing_service._normalize_path(CONFIGURED_PATH))
        which.assert_not_called()

    def test_valid_shared_configuration_is_used(self):
        with (
            patch.object(
                app_state.settings, "sumatra_path", CONFIGURED_PATH, create=True
            ),
            patch("services.printing_service.os.path.isfile", return_value=True),
            patch("services.printing_service.shutil.which") as which,
        ):
            result = resolve_print_executable()

        self.assertEqual(result, printing_service._normalize_path(CONFIGURED_PATH))
        which.assert_not_called()

    def test_invalid_explicit_path(self):
        with patch("services.printing_service.os.path.isfile", return_value=False):
            with self.assertRaises(PrintingError) as context:
                resolve_print_executable(CONFIGURED_PATH)

        self.assertEqual(
            context.exception.reason, PrintFailureReason.EXECUTABLE_UNAVAILABLE
        )

    def test_invalid_explicit_path_does_not_try_path(self):
        with (
            patch("services.printing_service.os.path.isfile", return_value=False),
            patch("services.printing_service.shutil.which") as which,
        ):
            with self.assertRaises(PrintingError):
                resolve_print_executable(CONFIGURED_PATH)

        which.assert_not_called()

    def test_invalid_shared_configuration_does_not_try_path(self):
        with (
            patch.object(
                app_state.settings, "sumatra_path", CONFIGURED_PATH, create=True
            ),
            patch("services.printing_service.os.path.isfile", return_value=False),
            patch("services.printing_service.shutil.which") as which,
        ):
            with self.assertRaises(PrintingError) as context:
                resolve_print_executable()

        self.assertEqual(
            context.exception.reason, PrintFailureReason.EXECUTABLE_UNAVAILABLE
        )
        which.assert_not_called()

    def test_empty_explicit_path_fails_without_fallback(self):
        with (
            patch.object(
                app_state.settings, "sumatra_path", CONFIGURED_PATH, create=True
            ),
            patch("services.printing_service.shutil.which") as which,
            patch("services.printing_service._common_sumatra_paths") as common_paths,
            patch("services.printing_service.os.path.isfile") as isfile,
        ):
            with self.assertRaises(PrintingError) as context:
                resolve_print_executable("")

        self.assertEqual(
            context.exception.reason, PrintFailureReason.EXECUTABLE_UNAVAILABLE
        )
        which.assert_not_called()
        common_paths.assert_not_called()
        isfile.assert_not_called()

    def test_whitespace_explicit_path_fails_without_fallback(self):
        with (
            patch.object(
                app_state.settings, "sumatra_path", CONFIGURED_PATH, create=True
            ),
            patch("services.printing_service.shutil.which") as which,
            patch("services.printing_service._common_sumatra_paths") as common_paths,
            patch("services.printing_service.os.path.isfile") as isfile,
        ):
            with self.assertRaises(PrintingError) as context:
                resolve_print_executable("   ")

        self.assertEqual(
            context.exception.reason, PrintFailureReason.EXECUTABLE_UNAVAILABLE
        )
        which.assert_not_called()
        common_paths.assert_not_called()
        isfile.assert_not_called()

    def test_empty_shared_configuration_fails_without_fallback(self):
        with (
            patch.object(app_state.settings, "sumatra_path", "", create=True),
            patch("services.printing_service.shutil.which") as which,
            patch("services.printing_service._common_sumatra_paths") as common_paths,
            patch("services.printing_service.os.path.isfile") as isfile,
        ):
            with self.assertRaises(PrintingError) as context:
                resolve_print_executable()

        self.assertEqual(
            context.exception.reason, PrintFailureReason.EXECUTABLE_UNAVAILABLE
        )
        which.assert_not_called()
        common_paths.assert_not_called()
        isfile.assert_not_called()

    def test_whitespace_shared_configuration_fails_without_fallback(self):
        with (
            patch.object(app_state.settings, "sumatra_path", "   ", create=True),
            patch("services.printing_service.shutil.which") as which,
            patch("services.printing_service._common_sumatra_paths") as common_paths,
            patch("services.printing_service.os.path.isfile") as isfile,
        ):
            with self.assertRaises(PrintingError) as context:
                resolve_print_executable()

        self.assertEqual(
            context.exception.reason, PrintFailureReason.EXECUTABLE_UNAVAILABLE
        )
        which.assert_not_called()
        common_paths.assert_not_called()
        isfile.assert_not_called()

    def test_resolver_technical_failure_is_sanitized(self):
        exc = RuntimeError("detalhe-tecnico-resolver")
        with (
            patch.object(app_state.settings, "sumatra_path", None, create=True),
            patch("services.printing_service.shutil.which", side_effect=exc),
        ):
            with self.assertRaises(PrintingError) as context:
                resolve_print_executable()

        self.assertEqual(context.exception.reason, PrintFailureReason.EXECUTION)
        self.assertIs(context.exception.__cause__, exc)
        self.assertNotIn("detalhe-tecnico-resolver", str(context.exception))

    def test_path_resolve(self):
        with (
            patch.object(app_state.settings, "sumatra_path", None, create=True),
            patch(
                "services.printing_service.shutil.which", return_value=PATH_EXECUTABLE
            ),
            patch("services.printing_service.os.path.isfile", return_value=True),
        ):
            result = resolve_print_executable()

        self.assertEqual(result, PATH_EXECUTABLE)

    def test_invalid_path_continues_to_fallback(self):
        root = os.path.join("X:\\", "local-sintetico")
        expected = os.path.join(root, "SumatraPDF", "SumatraPDF.exe")

        def valid_file(path):
            return path == expected

        with (
            patch.object(app_state.settings, "sumatra_path", None, create=True),
            patch.dict(os.environ, {"LOCALAPPDATA": root}, clear=True),
            patch(
                "services.printing_service.shutil.which", return_value=PATH_EXECUTABLE
            ),
            patch("services.printing_service.os.path.isfile", side_effect=valid_file),
        ):
            result = resolve_print_executable()

        self.assertEqual(result, expected)

    def _assert_env_resolution(self, env_var):
        root = os.path.join("X:\\", f"{env_var}-sintetico")
        expected = os.path.join(root, "SumatraPDF", "SumatraPDF.exe")

        with (
            patch.object(app_state.settings, "sumatra_path", None, create=True),
            patch.dict(os.environ, {env_var: root}, clear=True),
            patch("services.printing_service.shutil.which", return_value=None),
            patch(
                "services.printing_service.os.path.isfile",
                side_effect=lambda path: path == expected,
            ),
        ):
            result = resolve_print_executable()

        self.assertEqual(result, expected)

    def test_localappdata_resolve(self):
        self._assert_env_resolution("LOCALAPPDATA")

    def test_programfiles_resolve(self):
        self._assert_env_resolution("ProgramFiles")

    def test_programfiles_x86_resolve(self):
        self._assert_env_resolution("ProgramFiles(x86)")

    def test_no_candidate(self):
        with (
            patch.object(app_state.settings, "sumatra_path", None, create=True),
            patch.dict(os.environ, {}, clear=True),
            patch("services.printing_service.shutil.which", return_value=None),
            patch("services.printing_service.os.path.isfile", return_value=False),
        ):
            with self.assertRaises(PrintingError) as context:
                resolve_print_executable()

        self.assertEqual(
            context.exception.reason, PrintFailureReason.EXECUTABLE_UNAVAILABLE
        )


@unittest.skipUnless(sys.platform == "win32", "real printing is Windows only")
class PrintPdfTests(unittest.TestCase):
    def _run_success_case(self, **kwargs):
        completed = SimpleNamespace(returncode=0, stdout="", stderr="")
        with (
            patch("services.printing_service.os.path.isfile", return_value=True),
            patch(
                "services.printing_service.subprocess.run", return_value=completed
            ) as run,
            patch("services.printing_service.time.sleep") as sleep,
        ):
            result = print_pdf(
                SYNTHETIC_PDF_PATH,
                SYNTHETIC_PRINTER,
                executable_path=CONFIGURED_PATH,
                **kwargs,
            )
        return result, run, sleep

    def test_missing_pdf(self):
        with patch("services.printing_service.os.path.isfile", return_value=False):
            with self.assertRaises(PrintingError) as context:
                print_pdf(SYNTHETIC_PDF_PATH, SYNTHETIC_PRINTER)

        self.assertEqual(context.exception.reason, PrintFailureReason.PDF_UNAVAILABLE)

    def test_printer_passed_directly(self):
        with patch("services.printing_service.get_default_printer") as default_printer:
            _, run, _ = self._run_success_case()

        default_printer.assert_not_called()
        self.assertIn(SYNTHETIC_PRINTER, run.call_args.args[0])

    def test_default_printer_fallback(self):
        completed = SimpleNamespace(returncode=0, stdout="", stderr="")
        with (
            patch("services.printing_service.os.path.isfile", return_value=True),
            patch(
                "services.printing_service.get_default_printer",
                return_value=SYNTHETIC_PRINTER,
            ),
            patch(
                "services.printing_service.subprocess.run", return_value=completed
            ) as run,
            patch("services.printing_service.time.sleep"),
        ):
            result = print_pdf(SYNTHETIC_PDF_PATH, executable_path=CONFIGURED_PATH)

        self.assertTrue(result)
        self.assertIn(SYNTHETIC_PRINTER, run.call_args.args[0])

    def test_without_printer(self):
        with (
            patch("services.printing_service.os.path.isfile", return_value=True),
            patch("services.printing_service.get_default_printer", return_value=None),
        ):
            with self.assertRaises(PrintingError) as context:
                print_pdf(SYNTHETIC_PDF_PATH)

        self.assertEqual(
            context.exception.reason, PrintFailureReason.PRINTER_UNAVAILABLE
        )

    def test_subprocess_receives_safe_contract_and_default_timeout(self):
        result, run, sleep = self._run_success_case()

        self.assertTrue(result)
        command = run.call_args.args[0]
        self.assertIsInstance(command, list)
        self.assertEqual(command[0], CONFIGURED_PATH)
        self.assertIn("-print-to", command)
        self.assertIn("-print-settings", command)
        self.assertIn("fit", command)
        self.assertIn("-silent", command)
        self.assertFalse(run.call_args.kwargs["shell"])
        self.assertEqual(run.call_args.kwargs["timeout"], PRINT_TIMEOUT_SECONDS)
        sleep.assert_called_once_with(2)

    def test_custom_timeout(self):
        _, run, _ = self._run_success_case(timeout=7)
        self.assertEqual(run.call_args.kwargs["timeout"], 7)

    def test_nonzero_exit(self):
        completed = SimpleNamespace(
            returncode=1, stdout="saida-interna", stderr="stderr-interno-sensivel"
        )
        with (
            patch("services.printing_service.os.path.isfile", return_value=True),
            patch("services.printing_service.subprocess.run", return_value=completed),
        ):
            with self.assertRaises(PrintingError) as context:
                print_pdf(
                    SYNTHETIC_PDF_PATH,
                    SYNTHETIC_PRINTER,
                    executable_path=CONFIGURED_PATH,
                )

        self.assertEqual(context.exception.reason, PrintFailureReason.NONZERO_EXIT)
        self.assertNotIn("stderr-interno-sensivel", str(context.exception))

    def _assert_subprocess_exception(self, exc, reason):
        with (
            patch("services.printing_service.os.path.isfile", return_value=True),
            patch("services.printing_service.subprocess.run", side_effect=exc),
        ):
            with self.assertRaises(PrintingError) as context:
                print_pdf(
                    SYNTHETIC_PDF_PATH,
                    SYNTHETIC_PRINTER,
                    executable_path=CONFIGURED_PATH,
                )

        self.assertEqual(context.exception.reason, reason)
        self.assertIs(context.exception.__cause__, exc)
        self.assertNotIn(SYNTHETIC_PDF_PATH, str(context.exception))
        return context.exception

    def test_timeout(self):
        exc = subprocess.TimeoutExpired(
            cmd=["comando-sintetico"], timeout=PRINT_TIMEOUT_SECONDS
        )
        self._assert_subprocess_exception(exc, PrintFailureReason.TIMEOUT)

    def test_file_not_found_during_initialization(self):
        self._assert_subprocess_exception(
            FileNotFoundError("path-interno"), PrintFailureReason.INITIALIZATION
        )

    def test_oserror_during_initialization(self):
        self._assert_subprocess_exception(
            OSError("detalhe-interno"), PrintFailureReason.INITIALIZATION
        )

    def test_unexpected_exception(self):
        exc = RuntimeError("detalhe-tecnico-interno")
        result = self._assert_subprocess_exception(exc, PrintFailureReason.EXECUTION)
        self.assertNotIn("detalhe-tecnico-interno", str(result))


@unittest.skipUnless(sys.platform == "win32", "real printing is Windows only")
class Win32PrintTests(unittest.TestCase):
    def test_list_printers(self):
        result = [
            (0, "descrição", "Impressora A", "comentário"),
            (0, "descrição", "Impressora B", "comentário"),
        ]
        with patch(
            "services.printing_service.win32print.EnumPrinters", return_value=result
        ):
            self.assertEqual(list_printers(), ["Impressora A", "Impressora B"])

    def test_list_printers_failure(self):
        with patch(
            "services.printing_service.win32print.EnumPrinters",
            side_effect=RuntimeError("detalhe-tecnico"),
        ):
            self.assertEqual(list_printers(), [])

    def test_get_default_printer(self):
        with patch(
            "services.printing_service.win32print.GetDefaultPrinter",
            return_value=SYNTHETIC_PRINTER,
        ):
            self.assertEqual(get_default_printer(), SYNTHETIC_PRINTER)

    def test_get_default_printer_failure(self):
        with patch(
            "services.printing_service.win32print.GetDefaultPrinter",
            side_effect=RuntimeError("detalhe-tecnico"),
        ):
            self.assertIsNone(get_default_printer())


class UnsupportedPlatformTests(unittest.TestCase):
    def setUp(self):
        self.platform_patch = patch(
            "services.printing_service.printing_supported", return_value=False
        )
        self.platform_patch.start()
        self.addCleanup(self.platform_patch.stop)

    def test_print_explains_that_it_needs_windows(self):
        with patch("services.printing_service.subprocess.run") as run:
            with self.assertRaises(PrintingError) as context:
                print_pdf(SYNTHETIC_PDF_PATH, SYNTHETIC_PRINTER)

        self.assertEqual(
            context.exception.reason, PrintFailureReason.UNSUPPORTED_PLATFORM
        )
        self.assertIn("somente no Windows", str(context.exception))
        run.assert_not_called()

    def test_printer_queries_return_nothing(self):
        self.assertEqual(list_printers(), [])
        self.assertIsNone(get_default_printer())


class FirstPageTests(unittest.TestCase):
    def test_first_page_is_kept_and_fits_a4(self):
        document = build_quote("Fornecedor", catalog(SUPPLIER_A)[0])
        self.assertEqual(len(PdfReader(io.BytesIO(document)).pages), 2)
        with TemporaryDirectory() as directory:
            page = Path(directory) / "pagina.pdf"
            self.assertTrue(extract_first_page(document, page))
            (saved,) = PdfReader(io.BytesIO(page.read_bytes())).pages
        self.assertEqual([round(value) for value in saved.mediabox], [0, 0, 595, 842])
        self.assertIn(notice(), saved.extract_text())

    def test_damaged_content_is_refused_without_creating_a_file(self):
        with TemporaryDirectory() as directory:
            page = Path(directory) / "pagina.pdf"
            for content in (b"", b"%PDF-1.4 truncado", b"<html></html>"):
                with self.subTest(content=content):
                    self.assertFalse(extract_first_page(content, page))
            self.assertFalse(page.exists())

    def test_malformed_content_cannot_hang_the_program(self):
        """A comment with no line end was an endless loop (CVE-2023-36464)."""
        document = b"%PDF-1.4\n"
        positions = []
        for number, body in enumerate(
            (
                b"<< /Type /Catalog /Pages 2 0 R >>",
                b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
                b"<< /Type /Page /Parent 2 0 R /Resources << >> /Contents 4 0 R"
                b" /MediaBox [0 0 595 842] >>",
                b"<< /Length 9 >>\nstream\n% comment\nendstream",
            ),
            1,
        ):
            positions.append(b"%010d 00000 n \n" % len(document))
            document += b"%d 0 obj\n%s\nendobj\n" % (number, body)
        document += b"xref\n0 5\n0000000000 65535 f \n%strailer\n%s%d\n%%%%EOF\n" % (
            b"".join(positions),
            b"<< /Root 1 0 R /Size 5 >>\nstartxref\n",
            len(document),
        )
        code = (
            "import sys; from services.printing_service import extract_first_page;"
            "extract_first_page(sys.stdin.buffer.read(), sys.argv[1])"
        )
        with TemporaryDirectory() as directory:
            # Another process, because a thread in a loop could not be stopped.
            subprocess.run(
                [sys.executable, "-c", code, str(Path(directory) / "pagina.pdf")],
                cwd=Path(__file__).resolve().parents[1],
                input=document,
                timeout=30,
                check=True,
            )

    def test_file_name_cannot_leave_the_folder(self):
        self.assertEqual(pdf_file_name("../Cotação: FER 001"), "cotacao-fer-001.pdf")
        self.assertEqual(pdf_file_name(" "), "documento.pdf")


class ApplicationSettingsPrintingTests(unittest.TestCase):
    def test_sumatra_path_defined(self):
        environment = {
            "USERPROFILE": os.path.join("X:\\", "perfil-sintetico"),
            "SUMATRA_PATH": CONFIGURED_PATH,
        }
        with patch.dict(os.environ, environment, clear=True):
            config = ApplicationSettings()

        self.assertEqual(config.sumatra_path, CONFIGURED_PATH)

    def test_sumatra_path_missing(self):
        environment = {
            "USERPROFILE": os.path.join("X:\\", "perfil-sintetico"),
        }
        with patch.dict(os.environ, environment, clear=True):
            config = ApplicationSettings()

        self.assertIsNone(config.sumatra_path)


if __name__ == "__main__":
    unittest.main()
