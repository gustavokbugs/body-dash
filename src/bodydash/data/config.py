"""Global application settings.

Stored as JSON next to the database.  Written atomically (temp file +
``os.replace``) with a ``.bak`` kept, so a crash mid-write can never leave
the player with an unreadable settings file.
"""

from __future__ import annotations

import json
import logging
import os
import tempfile
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from . import paths

log = logging.getLogger(__name__)

#: Vocabulary for the live camera preview.  Declared here (and not in the
#: widget) so that loading settings never has to import Panda3D.
CAMERA_PREVIEW_SIZES = ("off", "pequeno", "medio", "grande")
CAMERA_PREVIEW_CORNERS = (
    "inferior-direito",
    "inferior-esquerdo",
    "superior-direito",
    "superior-esquerdo",
)


@dataclass
class Settings:
    # --- video ---------------------------------------------------------
    fullscreen: bool = False
    window_width: int = 1280
    window_height: int = 720
    vsync: bool = True
    fov: float = 75.0
    #: Size of the live camera picture-in-picture: off | pequeno | medio | grande.
    camera_preview: str = "pequeno"
    #: Which corner it sits in.
    camera_preview_corner: str = "inferior-direito"
    #: Draw the detected skeleton on top of the preview.
    camera_preview_skeleton: bool = True

    # --- camera / pose --------------------------------------------------
    camera_index: int = -1              # -1 = automatic
    camera_width: int = 1280
    camera_height: int = 720
    inference_width: int = 480
    model_complexity: int = 1
    invert_lateral: bool = False
    pose_backend: str = "auto"

    # --- gameplay -------------------------------------------------------
    running_locomotion: bool = False    # experimental
    keyboard_fallback: bool = True
    tutorial_on_first_run: bool = True

    # --- audio ----------------------------------------------------------
    sfx_enabled: bool = True
    sfx_volume: float = 0.8

    # --- diagnostics ----------------------------------------------------
    debug_mode: bool = False
    log_level: str = "INFO"

    # --- misc -----------------------------------------------------------
    last_profile_id: int | None = None
    language: str = "pt-BR"
    extras: dict = field(default_factory=dict)

    # ------------------------------------------------------------------
    def as_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Settings":
        known = {f.name: f for f in fields(cls)}
        kwargs = {}
        for key, value in (data or {}).items():
            if key not in known:
                continue
            try:
                kwargs[key] = value
            except Exception:
                continue
        settings = cls(**kwargs)
        settings.validate()
        return settings

    def validate(self) -> None:
        self.window_width = int(max(800, min(3840, self.window_width)))
        self.window_height = int(max(600, min(2160, self.window_height)))
        self.fov = float(max(55.0, min(100.0, self.fov)))
        self.sfx_volume = float(max(0.0, min(1.0, self.sfx_volume)))
        self.inference_width = int(max(256, min(1280, self.inference_width)))
        self.model_complexity = int(max(0, min(2, self.model_complexity)))
        if self.log_level not in ("DEBUG", "INFO", "WARNING", "ERROR"):
            self.log_level = "INFO"
        if self.pose_backend not in ("auto", "legacy", "tasks"):
            self.pose_backend = "auto"
        if self.camera_preview not in CAMERA_PREVIEW_SIZES:
            self.camera_preview = "pequeno"
        if self.camera_preview_corner not in CAMERA_PREVIEW_CORNERS:
            self.camera_preview_corner = "inferior-direito"


def load(path: Path | None = None) -> Settings:
    target = path or paths.config_path()
    for candidate in (target, target.with_suffix(target.suffix + ".bak")):
        if not candidate.is_file():
            continue
        try:
            with candidate.open("r", encoding="utf-8") as handle:
                return Settings.from_dict(json.load(handle))
        except (json.JSONDecodeError, OSError, TypeError) as exc:
            log.warning("settings ilegiveis em %s (%s); tentando backup", candidate.name, exc)
    return Settings()


def save(settings: Settings, path: Path | None = None) -> Path:
    """Atomic write: temp file in the same directory, fsync, then replace."""
    settings.validate()
    target = path or paths.config_path()
    target.parent.mkdir(parents=True, exist_ok=True)

    if target.is_file():
        try:
            backup = target.with_suffix(target.suffix + ".bak")
            backup.write_bytes(target.read_bytes())
        except OSError as exc:
            log.warning("nao foi possivel criar settings.bak: %s", exc)

    handle = tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=str(target.parent), prefix=".settings-", suffix=".tmp", delete=False
    )
    try:
        json.dump(settings.as_dict(), handle, indent=2, ensure_ascii=False)
        handle.flush()
        os.fsync(handle.fileno())
    finally:
        handle.close()
    os.replace(handle.name, target)
    return target
