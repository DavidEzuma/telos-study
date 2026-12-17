import os
from pathlib import Path

from platformdirs import user_data_dir

# %LOCALAPPDATA%/Telos on Windows; TELOS_DATA_DIR overrides (tests, portable installs).
DATA_DIR = Path(os.environ.get("TELOS_DATA_DIR") or user_data_dir("Telos", appauthor=False))
LIBRARY_DB = DATA_DIR / "library.sqlite"
USER_DB = DATA_DIR / "user.sqlite"
DOWNLOADS = DATA_DIR / "downloads"
