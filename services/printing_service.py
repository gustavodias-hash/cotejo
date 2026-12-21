"""First page extraction and printing through SumatraPDF."""

import io
import logging
import os
import re
import shutil
import subprocess
import sys
import time
from enum import Enum
from pathlib import Path

from pypdf import PdfReader, PdfWriter, Transformation

from core.app_state import app_state
from core.text import comparable

try:
    import win32print
except ImportError:
    # pywin32 exists only on Windows; printing_supported() reports it.
    win32print = None

logger = logging.getLogger(__name__)

PRINT_TIMEOUT_SECONDS = 60
A4_WIDTH = 595
A4_HEIGHT = 842


class PrintFailureReason(Enum):
    UNSUPPORTED_PLATFORM = "unsupported_platform"
    PDF_UNAVAILABLE = "pdf_unavailable"
    PRINTER_UNAVAILABLE = "printer_unavailable"
    EXECUTABLE_UNAVAILABLE = "executable_unavailable"
    TIMEOUT = "timeout"
    INITIALIZATION = "initialization"
    NONZERO_EXIT = "nonzero_exit"
    EXECUTION = "execution"


_FAILURE_MESSAGES = {
    PrintFailureReason.UNSUPPORTED_PLATFORM: (
        "A impressão funciona somente no Windows. "
        "Em outros sistemas, use o modo demo (--demo)."
    ),
    PrintFailureReason.PDF_UNAVAILABLE: "O PDF da página não foi encontrado.",
    PrintFailureReason.PRINTER_UNAVAILABLE: "Não há impressora instalada.",
    PrintFailureReason.EXECUTABLE_UNAVAILABLE: (
        "O SumatraPDF não foi encontrado; confira SUMATRA_PATH."
    ),
    PrintFailureReason.TIMEOUT: "A impressora não respondeu a tempo.",
    PrintFailureReason.INITIALIZATION: "O SumatraPDF não pôde ser iniciado.",
    PrintFailureReason.NONZERO_EXIT: "O SumatraPDF encerrou com falha.",
    PrintFailureReason.EXECUTION: "Falha inesperada ao imprimir.",
}


class PrintingError(Exception):
    def __init__(self, reason, message=None):
        self.reason = reason
        super().__init__(message or _FAILURE_MESSAGES[reason])


def failure_message(reason):
    return _FAILURE_MESSAGES[reason]


def _printing_error(reason):
    return PrintingError(reason, failure_message(reason))


def printing_supported():
    return sys.platform == "win32" and win32print is not None


def _normalize_path(path):
    return os.path.abspath(os.path.expanduser(os.path.expandvars(str(path).strip())))


def _common_sumatra_paths():
    candidates = []
    seen = set()

    for env_var in ("LOCALAPPDATA", "ProgramFiles", "ProgramFiles(x86)"):
        root = os.getenv(env_var)
        if not root:
            continue

        candidate = os.path.join(root, "SumatraPDF", "SumatraPDF.exe")
        key = os.path.normcase(os.path.normpath(candidate))
        if key not in seen:
            seen.add(key)
            candidates.append(candidate)

    return candidates


def resolve_print_executable(configured_path=None):
    try:
        if configured_path is None:
            configured_path = getattr(app_state.settings, "sumatra_path", None)

        if configured_path is not None:
            if not str(configured_path).strip():
                raise _printing_error(PrintFailureReason.EXECUTABLE_UNAVAILABLE)

            candidate = _normalize_path(configured_path)
            if os.path.isfile(candidate):
                return candidate
            raise _printing_error(PrintFailureReason.EXECUTABLE_UNAVAILABLE)

        path_candidate = shutil.which("SumatraPDF.exe")
        if path_candidate and os.path.isfile(path_candidate):
            return path_candidate

        for candidate in _common_sumatra_paths():
            if os.path.isfile(candidate):
                return candidate

        raise _printing_error(PrintFailureReason.EXECUTABLE_UNAVAILABLE)

    except PrintingError:
        raise
    except Exception as exc:
        raise _printing_error(PrintFailureReason.EXECUTION) from exc


def list_printers():
    if not printing_supported():
        return []

    printers = []
    try:
        for printer in win32print.EnumPrinters(2):
            printers.append(printer[2])
    except Exception:
        return []
    return printers


def get_default_printer():
    if not printing_supported():
        return None

    try:
        return win32print.GetDefaultPrinter()
    except Exception:
        return None


def extract_first_page(content, destination):
    """Write the first page of a PDF to ``destination``, scaled to fit A4.

    The content comes from a portal, so it may be damaged or hostile. Return
    False when it cannot be read as a PDF.
    """
    try:
        writer = PdfWriter()
        page = writer.add_page(PdfReader(io.BytesIO(content)).pages[0])
        width = float(page.mediabox.width)
        height = float(page.mediabox.height)
        scale = min(A4_WIDTH / width, A4_HEIGHT / height)
        left = (A4_WIDTH - width * scale) / 2
        bottom = (A4_HEIGHT - height * scale) / 2
        page.add_transformation(Transformation().scale(scale).translate(left, bottom))
        page.mediabox.lower_left = (0, 0)
        page.mediabox.upper_right = (A4_WIDTH, A4_HEIGHT)

        output = io.BytesIO()
        writer.write(output)
    except Exception:
        logger.debug("First page not extracted", exc_info=True)
        return False

    Path(destination).write_bytes(output.getvalue())
    return True


def print_pdf(
    pdf_path,
    printer=None,
    executable_path=None,
    timeout=PRINT_TIMEOUT_SECONDS,
):
    """Send a PDF to a Windows printer through SumatraPDF."""
    if not printing_supported():
        raise _printing_error(PrintFailureReason.UNSUPPORTED_PLATFORM)

    if not os.path.isfile(pdf_path):
        raise _printing_error(PrintFailureReason.PDF_UNAVAILABLE)

    if not printer:
        printer = get_default_printer()

    if not printer:
        raise _printing_error(PrintFailureReason.PRINTER_UNAVAILABLE)

    try:
        executable = resolve_print_executable(executable_path)
        result = subprocess.run(
            [
                executable,
                "-print-to",
                printer,
                "-print-settings",
                "fit",
                "-silent",
                pdf_path,
            ],
            capture_output=True,
            text=True,
            timeout=timeout,
            shell=False,
        )

        if result.returncode != 0:
            raise _printing_error(PrintFailureReason.NONZERO_EXIT)

        time.sleep(2)  # let the spooler read the file before cleanup
        return True

    except PrintingError:
        raise
    except subprocess.TimeoutExpired as exc:
        raise _printing_error(PrintFailureReason.TIMEOUT) from exc
    except (FileNotFoundError, OSError) as exc:
        raise _printing_error(PrintFailureReason.INITIALIZATION) from exc
    except Exception as exc:
        raise _printing_error(PrintFailureReason.EXECUTION) from exc


def pdf_file_name(name):
    """Build a plain file name that cannot leave the chosen folder."""
    slug = re.sub(r"[^a-z0-9]+", "-", comparable(name)).strip("-")
    return f"{slug or 'documento'}.pdf"
