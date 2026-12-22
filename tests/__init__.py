"""Test suite; run it with ``python -m unittest discover -s tests -t .``.

The environment is set before any import that reads it: no window, and no
``.env`` file, data folder or password vault of the person who runs the tests.
The texts are in Portuguese on any computer.
"""

import atexit
import os
import sys
import tempfile
from pathlib import Path

from core.i18n import use_language

_data_directory = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
atexit.register(_data_directory.cleanup)

# The tests of the texts say the other language themselves.
use_language("pt-BR")

os.environ["QT_QPA_PLATFORM"] = "offscreen"
if sys.platform == "win32":
    # The offscreen platform has no fonts by itself, and the layout depends on them.
    fonts = Path(os.environ["SystemRoot"]) / "Fonts"
    os.environ.setdefault("QT_QPA_FONTDIR", str(fonts))
os.environ["PYTHON_DOTENV_DISABLED"] = "1"
os.environ["PYTHON_KEYRING_BACKEND"] = "keyring.backends.null.Keyring"
os.environ["COTEJO_DATA_DIR"] = _data_directory.name
