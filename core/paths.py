"""Read-only application assets and writable user state are separate locations."""

import os
from pathlib import Path

APP_ROOT = Path(
    os.environ.get("MOCHI_HOME", Path(__file__).resolve().parents[1])
).resolve()
DATA_ROOT = (
    Path(os.environ.get("MOCHI_DATA_DIR", APP_ROOT / ".mochi/companion"))
    .expanduser()
    .resolve()
)
CONFIG_PATH = (
    Path(os.environ.get("MOCHI_CONFIG", APP_ROOT / "avatar.toml"))
    .expanduser()
    .resolve()
)
