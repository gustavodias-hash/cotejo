"""Build the Windows package, check it and write its SHA-256.

Usage: ``python -m tools.build_release [--tag v1.2.0]``. The folder ``dist/``
receives a .zip and a .sha256 file. The package is extracted to a temporary
folder and must pass ``--smoke-test`` there, off screen.
"""

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from config.paths import APPLICATION_DIRECTORY
from cotejo import __version__

PROGRAM = "Cotejo"
BUILD_DIRECTORY = APPLICATION_DIRECTORY / "build"
DIST_DIRECTORY = APPLICATION_DIRECTORY / "dist"
PROFILES = ("demo-supplier-a.json", "demo-supplier-b.json")
DATA_DIRECTORIES = ("demo/assets", "demo/samples", "ui/resources/icons")
# Found only at run time: the readers that pandas loads by name and the package
# opened through importlib.resources.
HIDDEN_IMPORTS = ("openpyxl", "xlrd", "ui.resources")
# openpyxl and pandas use these only if they are installed, as they are here.
EXCLUDED_MODULES = ("PIL", "tkinter")
BUILD_TIMEOUT_SECONDS = 540
SMOKE_TEST_TIMEOUT_SECONDS = 120

VERSION_FILE = """\
VSVersionInfo(
  ffi=FixedFileInfo(filevers={numbers}, prodvers={numbers}),
  kids=[
    StringFileInfo([StringTable("040904B0", [
      StringStruct("CompanyName", "Gustavo Abreu Dias"),
      StringStruct("FileDescription", "Cotejo"),
      StringStruct("FileVersion", "{version}"),
      StringStruct("LegalCopyright", "MIT License, Gustavo Abreu Dias"),
      StringStruct("ProductName", "Cotejo"),
      StringStruct("ProductVersion", "{version}"),
    ])]),
    VarFileInfo([VarStruct("Translation", [1033, 1200])]),
  ],
)
"""


def write_icon(path):
    """Convert the SVG icon in memory; nothing is shown."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PIL import Image
    from PySide6.QtGui import QGuiApplication, QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer

    application = QGuiApplication.instance() or QGuiApplication([])
    source = APPLICATION_DIRECTORY / "ui" / "resources" / "icons" / "app.svg"
    image = QImage(256, 256, QImage.Format.Format_RGBA8888)
    image.fill(0)
    painter = QPainter(image)
    QSvgRenderer(str(source)).render(painter)
    painter.end()
    Image.frombytes("RGBA", (256, 256), bytes(image.constBits())).save(
        path, sizes=[(size, size) for size in (16, 24, 32, 48, 64, 128, 256)]
    )
    del application


def run_pyinstaller():
    BUILD_DIRECTORY.mkdir(exist_ok=True)
    icon = BUILD_DIRECTORY / "app.ico"
    write_icon(icon)
    version_file = BUILD_DIRECTORY / "version.txt"
    numbers = (*(int(part) for part in __version__.split(".")), 0)
    version_file.write_text(
        VERSION_FILE.format(numbers=numbers, version=__version__), encoding="utf-8"
    )
    command = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--windowed"]
    command += ["--name", PROGRAM, "--log-level", "WARN"]
    command += ["--icon", str(icon), "--version-file", str(version_file)]
    command += ["--distpath", str(DIST_DIRECTORY), "--workpath", str(BUILD_DIRECTORY)]
    command += ["--specpath", str(BUILD_DIRECTORY), "--collect-submodules", "odf"]
    # keyring finds the vault of Windows through its metadata.
    command += ["--collect-submodules", "keyring.backends"]
    command += ["--copy-metadata", "keyring"]
    for directory in DATA_DIRECTORIES:
        source = APPLICATION_DIRECTORY / directory
        command += ["--add-data", f"{source}{os.pathsep}{directory}"]
    for module in HIDDEN_IMPORTS:
        command += ["--hidden-import", module]
    for module in EXCLUDED_MODULES:
        command += ["--exclude-module", module]
    command.append(str(APPLICATION_DIRECTORY / "main.py"))
    subprocess.run(
        command, cwd=APPLICATION_DIRECTORY, timeout=BUILD_TIMEOUT_SECONDS, check=True
    )


def add_editable_files(program_directory):
    """Copy what a person may read or change to the side of the .exe."""
    profiles = program_directory / "profiles"
    profiles.mkdir()
    for name in PROFILES:
        shutil.copy2(APPLICATION_DIRECTORY / "profiles" / name, profiles)
    for name in (".env.example", "LICENSE", "CHANGELOG.md"):
        shutil.copy2(APPLICATION_DIRECTORY / name, program_directory)


def write_package(program_directory):
    package = DIST_DIRECTORY / f"{PROGRAM}-v{__version__}-windows-x64.zip"
    with zipfile.ZipFile(package, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(program_directory.rglob("*")):
            if path.is_file():
                archive.write(path, path.relative_to(DIST_DIRECTORY))
    return package


def check_package(package):
    """Run the extracted program far from the project files."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as directory:
        with zipfile.ZipFile(package) as archive:
            archive.extractall(directory)
        program_directory = Path(directory) / PROGRAM
        result = subprocess.run(
            [str(program_directory / f"{PROGRAM}.exe"), "--smoke-test"],
            cwd=directory,
            env={**os.environ, "QT_QPA_PLATFORM": "offscreen"},
            timeout=SMOKE_TEST_TIMEOUT_SECONDS,
            check=False,
        )
        if result.returncode != 0:
            errors = program_directory / "smoke-test-error.log"
            details = errors.read_text(encoding="utf-8") if errors.is_file() else ""
            raise SystemExit(f"Smoke test failed ({result.returncode}).\n{details}")


def write_checksum(package):
    digest = hashlib.sha256(package.read_bytes()).hexdigest()
    target = package.with_name(f"{package.name}.sha256")
    target.write_text(f"{digest}  {package.name}\n", encoding="ascii", newline="\n")
    return digest


def main(argv=None):
    parser = argparse.ArgumentParser(description="Build the Windows package.")
    parser.add_argument("--tag", help="stop if this tag is not the current version")
    arguments = parser.parse_args(argv)
    if arguments.tag and arguments.tag != f"v{__version__}":
        parser.error(f"{arguments.tag} does not match version {__version__}")
    if os.name != "nt":
        parser.error("the package can be built only on Windows")

    run_pyinstaller()
    program_directory = DIST_DIRECTORY / PROGRAM
    add_editable_files(program_directory)
    package = write_package(program_directory)
    check_package(package)
    print("Smoke test: passed")
    print(f"Package: {package.name} ({package.stat().st_size / 1024 / 1024:.1f} MB)")
    print(f"SHA-256: {write_checksum(package)}")


if __name__ == "__main__":
    main()
