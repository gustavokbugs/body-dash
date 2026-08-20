"""Where the game keeps its files.

Everything is local.  Nothing is ever uploaded (see PRIVACY.md).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_DIR_NAME = "BodyDash"


def _base_dir() -> Path:
    override = os.environ.get("BODYDASH_HOME")
    if override:
        return Path(override).expanduser()
    if sys.platform.startswith("win"):
        root = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
        if root:
            return Path(root) / APP_DIR_NAME
        return Path.home() / "AppData" / "Local" / APP_DIR_NAME
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_DIR_NAME
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / APP_DIR_NAME


def data_dir() -> Path:
    path = _base_dir()
    path.mkdir(parents=True, exist_ok=True)
    return path


def db_path() -> Path:
    return data_dir() / "bodydash.sqlite3"


def backup_dir() -> Path:
    path = data_dir() / "backups"
    path.mkdir(parents=True, exist_ok=True)
    return path


def log_dir() -> Path:
    path = data_dir() / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def config_path() -> Path:
    return data_dir() / "settings.json"


def charts_dir() -> Path:
    path = data_dir() / "charts"
    path.mkdir(parents=True, exist_ok=True)
    return path


def assets_dir() -> Path:
    """Bundled assets, both in a source checkout and inside a PyInstaller build."""
    bundled = getattr(sys, "_MEIPASS", None)
    if bundled:
        candidate = Path(bundled) / "bodydash" / "assets"
        if candidate.is_dir():
            return candidate
        candidate = Path(bundled) / "assets"
        if candidate.is_dir():
            return candidate
    return Path(__file__).resolve().parent.parent / "assets"
