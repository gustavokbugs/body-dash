"""Path conversion for Panda3D.

Panda3D does not take operating-system paths: it uses its own syntax where
``/`` is the separator and ``\\`` is an escape character.  On Windows that
means a perfectly valid path such as ``C:\\Users\\gu\\AppData\\...`` is
rejected outright, and a forward-slashed ``C:/Users/...`` is rejected too --
it has to become ``/c/Users/...``.

Every load that starts from a real file on disk (fonts, sound effects,
chart images) must therefore go through :func:`panda_path`.  Resources
addressed by Panda's virtual file system (``models/box``) must not.
"""

from __future__ import annotations

from pathlib import Path

from panda3d.core import Filename


def panda_path(path: str | Path) -> str:
    """Convert an OS path into the string form Panda3D accepts.

    Returned as ``str`` on purpose: several ``loader`` methods reject a
    ``Filename`` object with a ``TypeError``.
    """
    return str(Filename.fromOsSpecific(str(path)))
