"""Version, packaged paths and the smoke test used by the release build."""

import os
import re
import subprocess
import sys
import tomllib
import unittest
from pathlib import Path
from unittest.mock import patch

from config.paths import APPLICATION_DIRECTORY, application_directory
from cotejo import __version__

PROJECT_ROOT = Path(__file__).resolve().parents[1]


class ReleaseTests(unittest.TestCase):
    def test_version_is_the_same_everywhere(self):
        with (PROJECT_ROOT / "pyproject.toml").open("rb") as file:
            project = tomllib.load(file)["project"]
        self.assertEqual(project["version"], __version__)
        changelog = (PROJECT_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        latest = re.search(r"^## \[(\d+\.\d+\.\d+)\]", changelog, re.MULTILINE)
        self.assertEqual(latest.group(1), __version__)

    def test_files_stay_beside_the_packaged_program(self):
        self.assertEqual(APPLICATION_DIRECTORY, PROJECT_ROOT)
        program = PROJECT_ROOT / "folder" / "Cotejo.exe"
        with (
            patch.object(sys, "frozen", True, create=True),
            patch.object(sys, "executable", str(program)),
        ):
            self.assertEqual(application_directory(), program.parent)

    def test_smoke_test_opens_and_closes_the_program(self):
        environment = {
            **os.environ,
            "QT_QPA_PLATFORM": "offscreen",
            "PYTHON_DOTENV_DISABLED": "1",
        }
        # The program must find the vault of the system, which it only reads.
        environment.pop("PYTHON_KEYRING_BACKEND")
        result = subprocess.run(
            [sys.executable, "main.py", "--smoke-test"],
            cwd=PROJECT_ROOT,
            env=environment,
            capture_output=True,
            timeout=90,
            check=False,
        )
        errors = PROJECT_ROOT / "smoke-test-error.log"
        details = errors.read_text(encoding="utf-8") if errors.is_file() else ""
        self.assertEqual(result.returncode, 0, details or result.stderr)


if __name__ == "__main__":
    unittest.main()
