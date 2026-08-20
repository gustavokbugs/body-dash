"""Font handling.

Panda3D's built-in font does not cover accented Latin characters, and the
whole UI is in Portuguese, so a TrueType font is mandatory in practice.

Order of preference:

1. the font bundled in ``assets/fonts`` -- always present, including in the
   frozen Windows build, which is what makes accents reliable;
2. a system font, when the bundled one is missing (source checkouts that
   skipped the asset);
3. Panda3D's built-in font, with :func:`tr` stripping the accents so the UI
   degrades to readable ASCII instead of tofu boxes.
"""

from __future__ import annotations

import logging
import sys
import unicodedata
from pathlib import Path

from .panda_paths import panda_path

log = logging.getLogger(__name__)

WINDOWS_CANDIDATES = (
    r"C:\Windows\Fonts\segoeui.ttf",
    r"C:\Windows\Fonts\calibri.ttf",
    r"C:\Windows\Fonts\arial.ttf",
    r"C:\Windows\Fonts\tahoma.ttf",
)
POSIX_CANDIDATES = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/TTF/DejaVuSans.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans.ttf",
    "/Library/Fonts/Arial.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
)

def bundled_font() -> Path | None:
    """The font shipped with the game, if it is there.

    Works both from a source checkout and from the frozen build, where the
    assets live under ``sys._MEIPASS``.
    """
    roots = [Path(__file__).resolve().parent.parent]
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        roots.append(Path(meipass) / "bodydash")
        roots.append(Path(meipass))
    for root in roots:
        path = root / "assets" / "fonts" / "DejaVuSans.ttf"
        if path.is_file():
            return path
    return None


_font = None
_unicode_ok = False
_loaded = False


def candidates() -> tuple[str, ...]:
    system = WINDOWS_CANDIDATES if sys.platform.startswith("win") else POSIX_CANDIDATES
    bundled = bundled_font()
    return ((str(bundled),) + system) if bundled else system


def load(loader) -> object | None:
    """Load the best available UI font.  Safe to call more than once."""
    global _font, _unicode_ok, _loaded
    if _loaded:
        return _font
    _loaded = True
    for path in candidates():
        if not Path(path).is_file():
            continue
        try:
            # Panda3D uses its own path syntax and treats a backslash as an
            # escape, so a Windows path like C:\Windows\Fonts\segoeui.ttf
            # must be converted before it can be loaded.
            font = loader.loadFont(panda_path(path))
        except Exception as exc:  # pragma: no cover - font dependent
            log.debug("fonte %s falhou: %s", path, exc)
            continue
        if font is None or not font.isValid():
            log.debug("fonte %s carregou mas nao e valida", path)
            continue
        try:
            font.setPixelsPerUnit(64)
            font.setPageSize(512, 512)
        except Exception:
            pass
        _font = font
        _unicode_ok = True
        log.info("fonte da interface: %s", path)
        return _font
    log.warning(
        "nenhuma fonte TrueType carregou (tentadas: %s); acentos serao removidos",
        ", ".join(candidates()),
    )
    return None


def font():
    return _font


def unicode_ok() -> bool:
    return _unicode_ok


def strip_accents(text: str) -> str:
    normalised = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in normalised if not unicodedata.combining(ch))


def tr(text: str) -> str:
    """Prepare a UI string for the currently loaded font."""
    if _unicode_ok:
        return text
    return strip_accents(text)
