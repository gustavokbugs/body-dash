"""Download the MediaPipe Tasks pose model (only needed on new MediaPipe).

The game prefers the legacy ``mediapipe.solutions.pose`` API, whose weights
ship inside the wheel -- with ``mediapipe<0.10.30`` (what requirements.txt
pins) nothing has to be downloaded and the game is fully offline.

If you install a newer MediaPipe, only the Tasks API exists and it needs an
external ``.task`` file.  Run this script **once, with internet**, before
building; the file is then bundled into the build and the game itself never
touches the network again.

    python scripts/fetch_model.py            # 'full' model
    python scripts/fetch_model.py --model lite
"""

from __future__ import annotations

import argparse
import hashlib
import sys
import urllib.request
from pathlib import Path

BASE = "https://storage.googleapis.com/mediapipe-models/pose_landmarker"
MODELS = {
    "lite": (f"{BASE}/pose_landmarker_lite/float16/latest/pose_landmarker_lite.task",
             "pose_landmarker_lite.task"),
    "full": (f"{BASE}/pose_landmarker_full/float16/latest/pose_landmarker_full.task",
             "pose_landmarker_full.task"),
    "heavy": (f"{BASE}/pose_landmarker_heavy/float16/latest/pose_landmarker_heavy.task",
              "pose_landmarker_heavy.task"),
}

TARGET_DIR = Path(__file__).resolve().parent.parent / "src" / "bodydash" / "assets" / "models"


def download(url: str, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".part")
    print(f"baixando {url}")
    with urllib.request.urlopen(url, timeout=60) as response, temporary.open("wb") as handle:
        total = int(response.headers.get("Content-Length") or 0)
        read = 0
        while True:
            chunk = response.read(1 << 16)
            if not chunk:
                break
            handle.write(chunk)
            read += len(chunk)
            if total:
                print(f"\r  {read * 100 // total:3d}%  ({read // 1024} KiB)", end="")
    print()
    temporary.replace(destination)
    digest = hashlib.sha256(destination.read_bytes()).hexdigest()
    print(f"salvo em {destination}  ({destination.stat().st_size // 1024} KiB)")
    print(f"sha256: {digest}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", choices=sorted(MODELS), default="full")
    parser.add_argument("--all", action="store_true", help="baixa lite, full e heavy")
    args = parser.parse_args(argv)

    wanted = sorted(MODELS) if args.all else [args.model]
    for name in wanted:
        url, filename = MODELS[name]
        destination = TARGET_DIR / filename
        if destination.is_file():
            print(f"{filename} ja existe, pulando")
            continue
        try:
            download(url, destination)
        except Exception as exc:
            print(f"ERRO ao baixar {name}: {exc}", file=sys.stderr)
            print(
                "Dica: com mediapipe<0.10.30 este download nao e necessario "
                "(os pesos vem no proprio pacote).",
                file=sys.stderr,
            )
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
