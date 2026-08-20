"""Logging configuration.

Logs go to a rotating file in the user's data directory and, when a
console is attached, to stderr.  A crash handler writes the traceback to
the same place so TROUBLESHOOTING.md can point at a single folder.
"""

from __future__ import annotations

import logging
import logging.handlers
import platform
import sys
import traceback
from pathlib import Path

from ..data import paths

FORMAT = "%(asctime)s %(levelname)-7s %(name)-28s %(message)s"
_configured = False


def setup(level: str = "INFO", to_console: bool = True) -> Path:
    global _configured
    log_file = paths.log_dir() / "bodydash.log"
    if _configured:
        logging.getLogger().setLevel(getattr(logging, level, logging.INFO))
        return log_file

    root = logging.getLogger()
    root.setLevel(getattr(logging, level, logging.INFO))
    for handler in list(root.handlers):
        root.removeHandler(handler)

    file_handler = logging.handlers.RotatingFileHandler(
        log_file, maxBytes=2_000_000, backupCount=3, encoding="utf-8"
    )
    file_handler.setFormatter(logging.Formatter(FORMAT))
    root.addHandler(file_handler)

    if to_console and sys.stderr is not None:
        console = logging.StreamHandler(sys.stderr)
        console.setFormatter(logging.Formatter("%(levelname)-7s %(name)s: %(message)s"))
        root.addHandler(console)

    sys.excepthook = _excepthook
    _configured = True
    logging.getLogger(__name__).info("=" * 62)
    logging.getLogger(__name__).info(
        "BodyDash iniciando | %s %s | Python %s",
        platform.system(),
        platform.release(),
        platform.python_version(),
    )
    return log_file


def _excepthook(exc_type, exc, tb) -> None:  # pragma: no cover - crash path
    if issubclass(exc_type, KeyboardInterrupt):
        sys.__excepthook__(exc_type, exc, tb)
        return
    logging.getLogger("crash").critical(
        "Excecao nao tratada:\n%s", "".join(traceback.format_exception(exc_type, exc, tb))
    )


def environment_report() -> dict:
    """Everything worth knowing when a player reports a problem."""
    report = {
        "os": f"{platform.system()} {platform.release()} ({platform.machine()})",
        "python": platform.python_version(),
        "data_dir": str(paths.data_dir()),
    }
    for module in ("panda3d", "mediapipe", "cv2", "numpy", "matplotlib"):
        try:
            mod = __import__(module)
            report[module] = getattr(mod, "__version__", "instalado")
        except Exception as exc:
            report[module] = f"indisponivel ({type(exc).__name__})"
    try:
        from ..pose import backends

        report["pose_backends"] = {
            "legacy": backends.legacy_available(),
            "tasks": backends.tasks_available(),
            "full_model_local": backends.legacy_model_present(1),
        }
    except Exception as exc:
        report["pose_backends"] = f"erro: {exc}"
    return report
