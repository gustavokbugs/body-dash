#!/usr/bin/env bash
# Cross-build BodyDash.exe on Linux, using a real Windows CPython under Wine.
#
# PyInstaller cannot cross-compile: it inspects the *running* interpreter to
# decide what to bundle.  So instead of faking it, this script runs a genuine
# Windows Python 3.11 inside Wine and lets PyInstaller do its normal job --
# the resulting binary is a real PE32+ executable, byte for byte what the
# same command would produce on a Windows machine.
#
# This is how dist/BodyDash was built.  On an actual Windows box, just use
# build\build.bat instead; you do not need any of this.
set -euo pipefail

WINPY_DIR="${WINPY_DIR:-/opt/winpy}"
export WINEPREFIX="${WINEPREFIX:-/opt/wineprefix}"
export WINEARCH=win64
export WINEDEBUG=-all
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WHEELS="${WHEELS:-/tmp/winwheels}"
PYVER=3.11.13
PBS_TAG=20250902

command -v wine >/dev/null || { echo "instale o wine: apt-get install -y wine64 xvfb"; exit 1; }

# 1. a real Windows interpreter -------------------------------------------
if [ ! -x "$WINPY_DIR/python/python.exe" ]; then
  echo ">> baixando CPython ${PYVER} para Windows"
  mkdir -p "$WINPY_DIR" && cd "$WINPY_DIR"
  curl -sSL -o winpy.tar.gz \
    "https://github.com/astral-sh/python-build-standalone/releases/download/${PBS_TAG}/cpython-${PYVER}%2B${PBS_TAG}-x86_64-pc-windows-msvc-install_only_stripped.tar.gz"
  tar xzf winpy.tar.gz
fi

# 2. Windows wheels, fetched from PyPI by platform tag ---------------------
echo ">> baixando wheels win_amd64"
mkdir -p "$WHEELS"
pip download --only-binary=:all: --platform win_amd64 --python-version 3.11 -d "$WHEELS" \
  "panda3d>=1.10.14,<1.11" "mediapipe==0.10.21" "opencv-python==4.9.0.80" \
  "numpy>=1.24,<2.0" "matplotlib>=3.7,<4.0" "pyinstaller>=6.3,<7.0" \
  pefile pywin32-ctypes setuptools packaging

# 3. install them into the Wine interpreter --------------------------------
echo ">> instalando dependencias no python do Wine"
wineboot --init >/dev/null 2>&1 || true
# NOTE: pipe the output.  Redirecting Wine's stdout straight to a file makes
# CPython die with "init_sys_streams: can't initialize sys standard streams".
xvfb-run -a wine "$WINPY_DIR/python/python.exe" -m pip install --no-index \
  --find-links="$(printf 'Z:%s' "${WHEELS//\//\\}")" \
  panda3d mediapipe opencv-python numpy matplotlib pyinstaller 2>&1 | tail -3

# 4. build -----------------------------------------------------------------
echo ">> PyInstaller"
winpath() { printf 'Z:%s' "${1//\//\\}"; }
rm -rf "$ROOT/dist" "$ROOT/build/work"
xvfb-run -a wine "$WINPY_DIR/python/python.exe" -m PyInstaller \
  --noconfirm --clean \
  --distpath "$(winpath "$ROOT/dist")" \
  --workpath "$(winpath "$ROOT/build/work")" \
  "$(winpath "$ROOT/build/bodydash.spec")" 2>&1 | tail -5

# 5. verify the binary actually runs ---------------------------------------
echo ">> validando o executavel"
cd "$ROOT/dist/BodyDash"
xvfb-run -a wine ./BodyDash.exe --selftest --data-dir 'Z:\tmp\bodydash-buildcheck' 2>&1 | tail -12
xvfb-run -a wine ./BodyDash.exe --fake-pose --headless --smoke-frames 600 \
  --data-dir 'Z:\tmp\bodydash-buildcheck' 2>&1 | grep -iE "fonte da interface|efeitos carregados|smoke test"

echo
echo "pronto: $ROOT/dist/BodyDash/BodyDash.exe"
