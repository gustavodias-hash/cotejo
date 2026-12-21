"""Test suite; run it with ``python -m unittest discover -s tests -t .``.

The environment is set before any import: no window, no ``.env`` file and no
data folder of the person who runs the tests.
"""

import atexit
import os
import tempfile

_data_directory = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
atexit.register(_data_directory.cleanup)

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["PYTHON_DOTENV_DISABLED"] = "1"
os.environ["COTEJO_DATA_DIR"] = _data_directory.name
