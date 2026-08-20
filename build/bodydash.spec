# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for the Windows build of BodyDash.

Build it with ``build\\build.bat`` (or ``pyinstaller build/bodydash.spec``
from the repository root).

The three heavy dependencies each need help:

* **panda3d** ships its renderer, audio and model files as data + plugin
  DLLs that are loaded at runtime, so they are collected wholesale;
* **mediapipe** carries its ``.tflite`` weights and ``.binarypb`` graphs as
  package data -- without them the pose thread dies on first use;
* **cv2** needs its binary extension plus the loader shim.
"""

import os
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_submodules

SPEC_DIR = Path(os.path.abspath(SPECPATH))
ROOT = SPEC_DIR.parent
SRC = ROOT / "src"
ENTRY = SPEC_DIR / "launcher.py"   # see launcher.py for why

binaries = []
datas = []
hiddenimports = []

#: Sub-packages that are excluded below; collect_all() would otherwise list
#: them as hidden imports and PyInstaller would log an error for each one.
EXCLUDED_PREFIXES = (
    "jax",
    "jaxlib",
    "scipy",
    "ml_dtypes",
    "tensorflow",
    "torch",
    "pandas",
    "sounddevice",
    "mediapipe.model_maker",
    "mediapipe.tasks.python.genai",
    "mediapipe.tasks.python.text",
    "mediapipe.tasks.python.audio",
)


def _keep(name: str) -> bool:
    return not any(name == p or name.startswith(p + ".") for p in EXCLUDED_PREFIXES)

for package in ("panda3d", "direct", "mediapipe"):
    try:
        package_datas, package_binaries, package_hidden = collect_all(package)
        datas += package_datas
        binaries += package_binaries
        hiddenimports += [name for name in package_hidden if _keep(name)]
    except Exception as exc:  # pragma: no cover - build time only
        print(f"[spec] aviso: nao foi possivel coletar {package}: {exc}")

try:
    datas += collect_data_files("cv2")
    hiddenimports += [name for name in collect_submodules("cv2") if _keep(name)]
except Exception as exc:  # pragma: no cover
    print(f"[spec] aviso: cv2 nao coletado: {exc}")

# matplotlib only needs the Agg backend and its font/data files.
try:
    datas += collect_data_files("matplotlib")
    hiddenimports += ["matplotlib.backends.backend_agg"]
except Exception as exc:  # pragma: no cover
    print(f"[spec] aviso: matplotlib nao coletado: {exc}")

hiddenimports += [
    "panda3d.core",
    "panda3d.direct",
    "direct.showbase.ShowBase",
    "direct.gui.DirectGui",
    "direct.gui.OnscreenText",
    "direct.gui.OnscreenImage",
    "bodydash",
    "bodydash.app.game_app",
    "bodydash.pose.mediapipe_provider",
    "bodydash.pose.backends",
]

# Bundled assets (pose .task models, if the user fetched them).
assets = SRC / "bodydash" / "assets"
if assets.is_dir():
    datas.append((str(assets), "bodydash/assets"))

icon = SPEC_DIR / "icon.ico"
version_file = SPEC_DIR / "version_info.txt"

a = Analysis(
    [str(ENTRY)],
    pathex=[str(SRC)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        # MediaPipe's wheel advertises model-maker / GenAI extras that pull
        # in JAX, SciPy and TensorFlow.  Pose estimation needs none of them
        # and they account for ~450 MB of the bundle.
        *EXCLUDED_PREFIXES,
        "tkinter",
        "PyQt5",
        "PyQt6",
        "PySide2",
        "PySide6",
        "IPython",
        "jupyter",
        "pytest",
        "notebook",
    ],
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="BodyDash",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,          # no console window in the shipped build
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(icon) if icon.is_file() else None,
    version=str(version_file) if version_file.is_file() and sys.platform.startswith("win") else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="BodyDash",
)
