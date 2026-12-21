"""Batch lookups without the interface, for a task scheduler or a terminal.

Exit codes: 0 completed, 1 failed, 2 wrong arguments or settings and 130
interrupted. An interruption still writes the items already answered.
"""

import argparse
import signal
import sys
import threading
from pathlib import Path

from config.profile import ProfileError
from config.settings import ApplicationSettings
from core.activity_log import LogEntry, export_log
from operations.context import OperationContext, Outcome
from operations.lookup import BatchRequest, run_batch

EXIT_CODES = {"completed": 0, "error": 1, "cancelled": 130}
CONFIGURATION_ERROR = 2

# Ctrl+C everywhere, Ctrl+Break on Windows and the usual request to end on Linux.
STOP_SIGNALS = tuple(
    getattr(signal, name)
    for name in ("SIGINT", "SIGTERM", "SIGBREAK")
    if hasattr(signal, name)
)


def parse_arguments(argv=None):
    parser = argparse.ArgumentParser(
        prog="python -m cotejo",
        description="Consulta fornecedores em lote, sem abrir a interface.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    batch = commands.add_parser(
        "batch", help="consulta uma planilha de itens e grava o resultado"
    )
    batch.add_argument(
        "--input", required=True, type=Path, help="planilha XLSX, XLS ou ODS"
    )
    batch.add_argument(
        "--output", required=True, type=Path, help="planilha de resultado (.xlsx)"
    )
    batch.add_argument(
        "--profiles",
        default="",
        help="perfis separados por vírgula; sem isso, vale a escolha salva",
    )
    batch.add_argument("--log", type=Path, help="exporta o registro (.csv ou .txt)")
    batch.add_argument(
        "--demo", action="store_true", help="usa os portais simulados deste computador"
    )
    arguments = parser.parse_args(argv)
    if arguments.output.suffix.lower() != ".xlsx":
        parser.error("--output deve terminar em .xlsx")
    return arguments


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    arguments = parse_arguments(argv)
    settings = ApplicationSettings()
    portals = None
    try:
        if arguments.demo or settings.demo_requested:
            from demo.runtime import start_demo

            portals = start_demo(settings, latency=0)
        return _run(arguments, settings)
    except ProfileError as exc:
        print(exc, file=sys.stderr)
        return CONFIGURATION_ERROR
    finally:
        if portals is not None:
            portals.stop()


def _run(arguments, settings):
    typed = [name.strip() for name in arguments.profiles.split(",") if name.strip()]
    names = typed or settings.selected_profiles()
    entries = []

    def receive(event, payload):
        if event == "log":
            entries.append(payload)
            _print_entry(payload)

    context = OperationContext(receive)
    request = BatchRequest(
        input_file=arguments.input,
        output_path=arguments.output,
        connections=settings.ready_connections(names),
        data_directory=settings.data_directory,
        notice=settings.notice,
    )
    outcome = _run_until_done(context, request)
    if outcome.error:
        context.log.error(outcome.error)
    if arguments.log is not None:
        try:
            export_log(entries, arguments.log)
        except OSError:
            context.log.error("O registro da execução não pôde ser gravado.")
    return EXIT_CODES[outcome.status]


def _run_until_done(context, request) -> Outcome:
    """Work in a thread, so the main one is always free to receive a signal."""
    outcomes = []
    worker = threading.Thread(
        target=lambda: outcomes.append(run_batch(context, request)), name="batch"
    )

    def request_stop(_signal, _frame):
        if not context.cancel_event.is_set():
            context.cancel()
            context.log.warning("Interrompendo assim que a etapa atual terminar.")

    previous = {number: signal.signal(number, request_stop) for number in STOP_SIGNALS}
    try:
        worker.start()
        while worker.is_alive():
            worker.join(timeout=0.2)
    finally:
        for number, handler in previous.items():
            signal.signal(number, handler)
    return outcomes[0]


def _print_entry(entry: LogEntry):
    # One write per line: the suppliers answer in different threads.
    print(f"{entry}\n", end="", flush=True)
