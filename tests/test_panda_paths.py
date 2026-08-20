"""Guard-rail: no Panda3D load may receive a raw OS path.

A Windows path such as ``C:\\Users\\gu\\AppData\\Local\\BodyDash\\sfx\\jump.wav``
is rejected by Panda3D, which silently cost us the accented UI font and
would have cost the sound effects and the history charts too.
"""

import re
from pathlib import Path

APP = Path(__file__).resolve().parent.parent / "src" / "bodydash" / "app"

#: loader.loadX(...) calls that read a file from the real filesystem.
DISK_LOADERS = ("loadFont", "loadSfx", "loadMusic", "loadTexture")


def test_disk_loaders_always_convert_the_path():
    offenders = []
    for source in APP.glob("*.py"):
        if source.name == "panda_paths.py":
            continue
        for number, line in enumerate(source.read_text(encoding="utf-8").splitlines(), 1):
            for name in DISK_LOADERS:
                match = re.search(rf"\.{name}\(([^)]*)", line)
                if match and "panda_path" not in match.group(1):
                    offenders.append(f"{source.name}:{number}: {line.strip()}")
    assert not offenders, "chamadas sem panda_path():\n" + "\n".join(offenders)
