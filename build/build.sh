#!/usr/bin/env bash
# Build de desenvolvimento (Linux/macOS).  A entrega oficial e Windows:
# use build/build.bat.  Este script serve para validar o spec e rodar os
# testes/smoke em CI.
set -euo pipefail
cd "$(dirname "$0")/.."

python3 -m venv .venv 2>/dev/null || true
# shellcheck disable=SC1091
source .venv/bin/activate 2>/dev/null || true

python -m pip install --upgrade pip >/dev/null
python -m pip install -r requirements-dev.txt
python -m pip install -e .

echo "== testes =="
python -m pytest -q

echo "== smoke =="
python -m bodydash.tools.smoke

echo "== pyinstaller =="
rm -rf dist/BodyDash build/pyinstaller
pyinstaller --noconfirm --clean --workpath build/pyinstaller --distpath dist build/bodydash.spec

echo "Build concluido: dist/BodyDash/"
