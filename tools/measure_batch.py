"""Measure a long batch in the demo mode: time, memory and interface pauses.

Usage: ``python -m tools.measure_batch [--items 5000] [--interface] [--limited]``.
The simulated portals run in another process, both with low priority, and nothing
appears on the screen.
Without ``--limited`` there is no request limit, so the time is the cost of the
program itself; with it, the limits of the demo profiles apply.
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

import pandas as pd

from config.paths import APPLICATION_DIRECTORY
from config.preferences import PortalLimits
from config.settings import Account, DemoSettings
from core.app_state import app_state
from core.i18n import text
from demo.dataset import PRODUCTS
from demo.i18n import notice
from demo.portal import DemoPortals, _PortalHandler

NO_LIMIT = 1_000_000
NOTICEABLE_MILLISECONDS = 100
TICK_MILLISECONDS = 5


def lower_priority():
    """Leave the computer free for whoever is using it."""
    if sys.platform != "win32":
        os.nice(5)
        return
    import ctypes
    from ctypes import wintypes

    below_normal = 0x4000
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    kernel32.SetPriorityClass.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    kernel32.SetPriorityClass(kernel32.GetCurrentProcess(), below_normal)


def serve_portals():
    """Answer until the main process closes the standard input."""
    # Real portals keep the connection open; one connection for each of 30,000
    # requests would also use up the ports of this computer.
    _PortalHandler.protocol_version = "HTTP/1.1"
    _PortalHandler.disable_nagle_algorithm = True
    portals = DemoPortals().start()
    accounts = {name: vars(account) for name, account in portals.accounts.items()}
    print(json.dumps(accounts), flush=True)
    sys.stdin.read()
    portals.stop()


def write_items(path, count):
    """Use an unknown SKU per line, because a repeated item is not searched again.

    Each line takes a search by SKU, another by description and the product page.
    """
    rows = [[notice(), ""], [text("column.sku"), text("column.description")]]
    rows += [
        [f"INT-{index:05d}", PRODUCTS[index % len(PRODUCTS)].description]
        for index in range(count)
    ]
    pd.DataFrame(rows).to_excel(path, index=False, header=False, engine="openpyxl")


def peak_memory():
    """Largest amount of memory used by this process, in MB."""
    if sys.platform != "win32":
        import resource

        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    import ctypes
    from ctypes import wintypes

    class Counters(ctypes.Structure):
        _fields_ = [
            ("size", wintypes.DWORD),
            ("faults", wintypes.DWORD),
            ("peak", ctypes.c_size_t),
            *((f"other{index}", ctypes.c_size_t) for index in range(7)),
        ]

    counters = Counters(size=ctypes.sizeof(Counters))
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    kernel32.K32GetProcessMemoryInfo.argtypes = (
        wintypes.HANDLE,
        ctypes.POINTER(Counters),
        wintypes.DWORD,
    )
    kernel32.K32GetProcessMemoryInfo(
        kernel32.GetCurrentProcess(), ctypes.byref(counters), counters.size
    )
    return counters.peak / 1024 / 1024


def measure_headless(sheet, output):
    from operations.context import OperationContext
    from operations.lookup import BatchRequest, run_batch

    settings = app_state.settings
    started = time.perf_counter()
    outcome = run_batch(
        OperationContext(lambda *_event: None),
        BatchRequest(
            input_file=sheet,
            output_path=output,
            connections=settings.ready_connections(settings.available_profiles()),
            data_directory=settings.data_directory,
            notice=settings.notice,
        ),
    )
    if outcome.status != "completed":
        raise SystemExit(f"Batch {outcome.status}: {outcome.error}")
    return {"seconds": time.perf_counter() - started}


def measure_interface(sheet, output):
    """Run the batch in the real window and record how long it stops answering."""
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PySide6.QtCore import QSettings, QTimer

    from ui.application import Application
    from ui.screens import lookup_screen

    ini_file = str(output.with_name("theme.ini"))
    application = Application(
        ["Cotejo"], QSettings(ini_file, QSettings.Format.IniFormat)
    )
    window = application.window
    window.show()
    dialog = SimpleNamespace(getSaveFileName=lambda *_arguments: (str(output), ""))
    setattr(lookup_screen, "QFileDialog", dialog)
    screen = window.lookup_screen
    pauses = []
    last = time.perf_counter()

    def tick():
        nonlocal last
        now = time.perf_counter()
        pauses.append((now - last) * 1000 - TICK_MILLISECONDS)
        last = now

    def run_until(condition):
        nonlocal last
        last = time.perf_counter()
        pauses.clear()
        while not condition():
            application.qt_app.processEvents()
            time.sleep(0.001)
        # The last step, which shows the final table, may be the longest one.
        tick()
        return max(pauses)

    def timed(action):
        started = time.perf_counter()
        action()
        application.qt_app.processEvents()
        return (time.perf_counter() - started) * 1000

    timer = QTimer()
    timer.timeout.connect(tick)
    timer.start(TICK_MILLISECONDS)

    screen.input_selector.set_path(sheet)
    run_until(lambda: not screen.input_selector.runner.busy)
    started = time.perf_counter()
    result = {"click_ms": timed(screen.operation.execute_button.click)}
    result["longest_pause_ms"] = run_until(lambda: not screen.runner.busy)
    result["pauses_over_100"] = sum(p > NOTICEABLE_MILLISECONDS for p in pauses)
    result["seconds"] = time.perf_counter() - started
    result["theme_ms"] = timed(application.theme_manager.toggle)
    result["history_tab_ms"] = timed(lambda: window.navigate("history"))
    result["lookup_tab_ms"] = timed(lambda: window.navigate("lookup"))
    window.close()
    run_until(lambda: window._can_close)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description="Measure a batch in the demo mode.")
    parser.add_argument("--items", type=int, default=5000)
    parser.add_argument("--interface", action="store_true", help="use the window")
    parser.add_argument(
        "--limited", action="store_true", help="keep the limits of the demo profiles"
    )
    parser.add_argument("--portals", action="store_true", help=argparse.SUPPRESS)
    arguments = parser.parse_args(argv)
    lower_priority()
    if arguments.portals:
        serve_portals()
        return

    portals = subprocess.Popen(
        [sys.executable, "-m", "tools.measure_batch", "--portals"],
        cwd=APPLICATION_DIRECTORY,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )
    stop, addresses = portals.stdin, portals.stdout
    if stop is None or addresses is None:
        raise RuntimeError("The portals started without their pipes.")
    try:
        accounts = json.loads(addresses.readline())
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temporary:
            directory = Path(temporary)
            settings = app_state.settings
            settings.demo = DemoSettings(
                {name: Account(**values) for name, values in accounts.items()},
                directory,
                directory,
            )
            settings.use_data_directory(directory)
            if not arguments.limited:
                settings.preferences.limits = {
                    name: PortalLimits(NO_LIMIT) for name in accounts
                }
            sheet = directory / "itens.xlsx"
            write_items(sheet, arguments.items)
            measure = measure_interface if arguments.interface else measure_headless
            result = measure(sheet, directory / "resultado.xlsx")
    finally:
        stop.close()
        portals.wait(timeout=10)
    # The time of the processor changes less than the clock on a busy computer.
    result["cpu_seconds"] = time.process_time()
    result["peak_mb"] = peak_memory()
    print(f"{arguments.items} items")
    for name, value in result.items():
        print(f"{name:>17}: {value:,.1f}")


if __name__ == "__main__":
    main()
