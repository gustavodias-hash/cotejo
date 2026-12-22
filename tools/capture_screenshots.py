"""Run the demo batches in the real application and save the images.

Usage: ``python -m tools.capture_screenshots``. Everything is rendered off
screen: no window appears. The screenshots and the GIF of the lookup batch, made
of frames of the same window, go to ``docs/screenshots/``, once per language. The
names of the ones in Portuguese end in ``-pt``.
"""

import os
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

os.environ["QT_QPA_PLATFORM"] = "offscreen"
if os.name == "nt":
    # The offscreen platform does not look for the fonts of Windows by itself.
    fonts = Path(os.environ["SystemRoot"]) / "Fonts"
    os.environ.setdefault("QT_QPA_FONTDIR", str(fonts))

from PIL import Image  # noqa: E402
from PySide6.QtCore import QEventLoop, QSettings, Qt, QTimer  # noqa: E402
from PySide6.QtGui import QImage  # noqa: E402

from config.paths import APPLICATION_DIRECTORY  # noqa: E402
from core.activity_log import LogLevel  # noqa: E402
from core.app_state import app_state  # noqa: E402
from core.i18n import Language, current_language  # noqa: E402
from demo import spreadsheets  # noqa: E402
from demo.dataset import PRODUCTS  # noqa: E402
from demo.runtime import start_demo  # noqa: E402
from ui.application import Application  # noqa: E402
from ui.screens import lookup_screen  # noqa: E402
from ui.theme import LIGHT_COLORS, Theme  # noqa: E402

SCREENSHOTS_DIRECTORY = APPLICATION_DIRECTORY / "docs" / "screenshots"
DESKTOP_SIZE = (1440, 860)
SHORT_SIZE = (1440, 560)
WEBP_QUALITY = 90
TIMEOUT_SECONDS = 60
GIF_WIDTH = 960
GIF_COLORS = 96
NAME_ENDINGS = {Language.ENGLISH: "", Language.PORTUGUESE: "-pt"}
SWATCHES = ("primary", "success", "warning", "danger")
SWATCH_HEIGHT = 120
FRAME_MILLISECONDS = 100
FIRST_FRAME_MILLISECONDS = 1200
LAST_FRAME_MILLISECONDS = 4000


def image_path(name, theme, extension):
    ending = NAME_ENDINGS[current_language()]
    return SCREENSHOTS_DIRECTORY / f"{name}-desktop-{theme}{ending}.{extension}"


def pause(milliseconds):
    loop = QEventLoop()
    QTimer.singleShot(milliseconds, loop.quit)
    loop.exec()


def finish(screen, each_step=lambda: pause(50)):
    deadline = time.monotonic() + TIMEOUT_SECONDS
    while screen.runner.busy:
        if time.monotonic() > deadline:
            raise TimeoutError("The demo operation did not finish.")
        each_step()
    if any(entry.level == LogLevel.ERROR for entry in screen.log_panel.entries):
        raise RuntimeError(screen.log_panel.text())


def choose(screen, sample):
    screen.input_selector.set_path(sample)
    while screen.input_selector.runner.busy:
        pause(20)


class Photographer:
    def __init__(self, application):
        self.application = application
        self.window = application.window

    def shoot(self, name, themes=tuple(Theme)):
        for theme in themes:
            self.application.theme_manager.set_theme(theme)
            pause(150)
            path = image_path(name, theme, "webp")
            if not self.window.grab().save(str(path), "WEBP", WEBP_QUALITY):
                raise OSError(f"Could not write {path.name}")
            print(f"{path.name}: {path.stat().st_size // 1024} KB")
        self.application.theme_manager.set_theme(Theme.LIGHT)


class Recorder:
    """Turn successive renderings of the window into an animated GIF."""

    def __init__(self, window):
        self.window = window
        self.frames = []
        self.durations = []

    def add(self, milliseconds=FRAME_MILLISECONDS):
        image = (
            self.window.grab()
            .toImage()
            .scaledToWidth(GIF_WIDTH, Qt.TransformationMode.SmoothTransformation)
            .convertToFormat(QImage.Format.Format_RGBA8888)
        )
        size = (image.width(), image.height())
        frame = Image.frombytes("RGBA", size, bytes(image.constBits())).convert("RGB")
        if self.frames and self.frames[-1] == frame:
            self.durations[-1] += milliseconds
            return
        self.frames.append(frame)
        self.durations.append(milliseconds)

    def step(self):
        pause(FRAME_MILLISECONDS)
        self.add()

    def _palette(self):
        """One palette for every frame avoids flicker.

        It comes from the last frame and from blocks of the theme colors, also
        lightened: the texts in color are too thin to get a place by themselves.
        """
        last = self.frames[-1]
        sheet = Image.new("RGB", (last.width, last.height + SWATCH_HEIGHT))
        sheet.paste(last)
        surface = Image.new("RGB", (1, 1), LIGHT_COLORS["surface"])
        colors = [
            Image.blend(Image.new("RGB", (1, 1), LIGHT_COLORS[name]), surface, light)
            for name in SWATCHES
            for light in (0, 0.25, 0.5, 0.75)
        ]
        width = last.width // len(colors)
        for index, color in enumerate(colors):
            block = color.resize((width, SWATCH_HEIGHT))
            sheet.paste(block, (index * width, last.height))
        return sheet.quantize(GIF_COLORS)

    def save(self, path):
        palette = self._palette()
        frames = [
            frame.quantize(palette=palette, dither=Image.Dither.NONE)
            for frame in self.frames
        ]
        frames[0].save(
            path,
            save_all=True,
            append_images=frames[1:],
            duration=self.durations,
            loop=0,
            optimize=True,
        )
        print(f"{path.name}: {len(frames)} frames, {path.stat().st_size // 1024} KB")


def run_lookup(window, photographer):
    screen = window.pages["lookup"]
    window.navigate("lookup")
    screen.term_entry.setText(PRODUCTS[21].ean)
    screen.search_button.click()
    finish(screen)
    window.resize(*SHORT_SIZE)
    photographer.shoot("lookup-item")
    window.resize(*DESKTOP_SIZE)

    screen.term_entry.clear()
    screen.log_panel.clear()
    choose(screen, spreadsheets.sample_path("replenishment"))
    target = app_state.settings.result_file_path
    dialog = SimpleNamespace(getSaveFileName=lambda *_arguments: (target, ""))
    setattr(lookup_screen, "QFileDialog", dialog)
    recorder = Recorder(window)
    screen.operation.execute_button.click()
    # The layout settles before the first frame, which stays longer.
    pause(FRAME_MILLISECONDS)
    recorder.add(FIRST_FRAME_MILLISECONDS)
    finish(screen, recorder.step)
    pause(150)
    recorder.add(LAST_FRAME_MILLISECONDS)
    recorder.save(image_path("lookup-batch", Theme.LIGHT, "gif"))
    photographer.shoot("lookup-batch")


def run_documents(window, photographer):
    screen = window.pages["documents"]
    window.navigate("documents")
    choose(screen, spreadsheets.sample_path("documents"))
    screen.operation.execute_button.click()
    finish(screen)
    photographer.shoot("documents-batch")


def capture(language):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as directory:
        # A clean folder makes the history show only the runs of the captures.
        portals = start_demo(app_state.settings, Path(directory) / "output")
        app_state.settings.apply_language(language)
        try:
            ini_file = str(Path(directory) / "theme.ini")
            application = Application(
                ["Cotejo"], QSettings(ini_file, QSettings.Format.IniFormat)
            )
            window = application.window
            window.show()
            window.setMinimumSize(0, 0)
            window.resize(*DESKTOP_SIZE)
            photographer = Photographer(application)
            pause(300)

            run_lookup(window, photographer)
            run_documents(window, photographer)
            window.navigate("history")
            photographer.shoot("history")
            window.navigate("settings")
            window.resize(*SHORT_SIZE)
            photographer.shoot("settings")

            window.close()
            while not window._can_close:
                pause(50)
        finally:
            portals.stop()


def main():
    SCREENSHOTS_DIRECTORY.mkdir(parents=True, exist_ok=True)
    for language in Language:
        capture(language)


if __name__ == "__main__":
    main()
