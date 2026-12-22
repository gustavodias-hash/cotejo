"""Batch lookups without the interface, for a task scheduler or a terminal.

Exit codes: 0 completed, 1 failed, 2 wrong arguments or settings and 130
interrupted. An interruption still writes the items already answered.
"""

import argparse
import signal
import sys
import threading
from collections.abc import Sequence
from pathlib import Path
from types import FrameType

from config.profile import ProfileError
from config.settings import ApplicationSettings
from core.activity_log import LogEntry, export_log
from core.i18n import Language, text
from operations.context import OperationContext, Outcome
from operations.lookup import BatchRequest, BatchResult, run_batch

EXIT_CODES = {"completed": 0, "error": 1, "cancelled": 130}
CONFIGURATION_ERROR = 2

# Ctrl+C everywhere, Ctrl+Break on Windows and the usual request to end on Linux.
STOP_SIGNALS = tuple(
    getattr(signal, name)
    for name in ("SIGINT", "SIGTERM", "SIGBREAK")
    if hasattr(signal, name)
)


def requested_language(argv: Sequence[str] | None = None) -> str | None:
    """Find ``--lang`` before the real parser, whose help is in that language."""
    parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    parser.add_argument("--lang", nargs="?")
    language: str | None = parser.parse_known_args(argv)[0].lang
    return language


def parse_arguments(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m cotejo",
        description=text("cli.description"),
    )
    commands = parser.add_subparsers(dest="command", required=True)
    batch = commands.add_parser("batch", help=text("cli.batch"))
    batch.add_argument("--input", required=True, type=Path, help=text("cli.input"))
    batch.add_argument("--output", required=True, type=Path, help=text("cli.output"))
    batch.add_argument(
        "--profiles",
        default="",
        help=text("cli.profiles"),
    )
    batch.add_argument("--log", type=Path, help=text("cli.log"))
    batch.add_argument("--demo", action="store_true", help=text("cli.demo"))
    batch.add_argument(
        "--lang", choices=[str(name) for name in Language], help=text("cli.language")
    )
    arguments = parser.parse_args(argv)
    if arguments.output.suffix.lower() != ".xlsx":
        parser.error(text("cli.output_type"))
    return arguments


def main(argv: Sequence[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    settings = ApplicationSettings()
    settings.apply_language(requested_language(argv))
    arguments = parse_arguments(argv)
    portals = None
    try:
        if arguments.demo or settings.demo_requested:
            from demo.runtime import start_demo

            portals = start_demo(settings, latency=0)
        # The demo mode has its own saved choices.
        settings.apply_language(arguments.lang)
        return _run(arguments, settings)
    except ProfileError as exc:
        print(exc, file=sys.stderr)
        return CONFIGURATION_ERROR
    finally:
        if portals is not None:
            portals.stop()


def _run(arguments: argparse.Namespace, settings: ApplicationSettings) -> int:
    typed = [name.strip() for name in arguments.profiles.split(",") if name.strip()]
    names = typed or settings.selected_profiles()
    entries: list[LogEntry] = []

    def receive(event: str, payload: object) -> None:
        if event == "log" and isinstance(payload, LogEntry):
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
            context.log.error(text("cli.log_not_saved"))
    return EXIT_CODES[outcome.status]


def _run_until_done(
    context: OperationContext, request: BatchRequest
) -> Outcome[BatchResult]:
    """Work in a thread, so the main one is always free to receive a signal."""
    outcomes: list[Outcome[BatchResult]] = []
    worker = threading.Thread(
        target=lambda: outcomes.append(run_batch(context, request)), name="batch"
    )

    def request_stop(_signal: int, _frame: FrameType | None) -> None:
        if not context.cancel_event.is_set():
            context.cancel()
            context.log.warning(text("cli.stopping"))

    previous = {number: signal.signal(number, request_stop) for number in STOP_SIGNALS}
    try:
        worker.start()
        while worker.is_alive():
            worker.join(timeout=0.2)
    finally:
        for number, handler in previous.items():
            signal.signal(number, handler)
    return outcomes[0]


def _print_entry(entry: LogEntry) -> None:
    # One write per line: the suppliers answer in different threads.
    print(f"{entry}\n", end="", flush=True)
