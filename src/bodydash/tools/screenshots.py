"""Capture the documentation screenshots.

Runs the *real* game through Panda3D's offscreen renderer, driven by the
synthetic pose provider, so the images in ``docs/screenshots`` always show
the same code path a player sees -- never a mock-up.

    python -m bodydash.tools.screenshots            # -> docs/screenshots
    python -m bodydash.tools.screenshots --out /tmp/shots
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

WIDTH, HEIGHT = 1280, 720


def _pump(app, frames: int = 1) -> None:
    from .smoke import _pump as pump

    pump(app, frames)


def _pump_until(app, predicate, limit: int = 4000) -> bool:
    from .smoke import _pump_until as pump_until

    return pump_until(app, predicate, limit)


def capture(out_dir: Path) -> int:
    from panda3d.core import loadPrcFileData

    data_dir = Path(tempfile.mkdtemp(prefix="bodydash-shots-"))
    os.environ["BODYDASH_HOME"] = str(data_dir)
    loadPrcFileData(
        "screenshots",
        f"window-type offscreen\naudio-library-name null\nwin-size {WIDTH} {HEIGHT}\n",
    )

    from ..app.game_app import BodyDashApp
    from ..core.events import MovementEvent
    from ..data import config as config_module
    from .smoke import make_provider

    out_dir.mkdir(parents=True, exist_ok=True)
    settings = config_module.load()
    settings.window_width, settings.window_height = WIDTH, HEIGHT
    settings.camera_preview = "medio"
    settings.camera_preview_corner = "inferior-direito"

    app = BodyDashApp(settings=settings, pose_provider=make_provider(), headless=True)
    shots: list[str] = []

    def shot(name: str, frames: int = 12) -> None:
        _pump(app, frames)
        path = out_dir / name
        app.win.saveScreenshot(str(path))
        shots.append(name)
        print(f"  {name}")

    try:
        shot("01-splash.png", 3)
        _pump_until(app, lambda: app.current_screen == "profile-select", 400)
        shot("02-perfis.png")

        profile = app.profiles.create("Gustavo", 78.0, 175.0, 33, "M")
        app.select_profile(profile.id)
        _pump(app, 30)
        shot("03-calibracao.png", 2)

        _pump_until(app, lambda: app.current_screen != "calibration", 3000)

        # The tutorial freezes until the right movement arrives; capture the
        # frozen instruction, then answer it so the run can continue.
        for _ in range(2500):
            if app.tutorial is None:
                break
            if app.tutorial.frozen:
                break
            _pump(app, 1)
        if app.tutorial is not None and app.tutorial.frozen:
            shot("04-tutorial.png", 2)
            step = app.tutorial.current
            if step is not None and step.expected is not None:
                app._pending_keyboard.append(
                    MovementEvent(step.expected, timestamp=time.perf_counter())
                )
        if app.tutorial is not None:
            app.tutorial.skip()
            app._finish_tutorial()
        _pump(app, 5)
        shot("05-menu.png")

        app.start_endless()
        for _ in range(150):
            _pump(app, 1)
            time.sleep(0.004)
        shot("06-gameplay.png", 2)

        app.debug.set_visible(True)
        shot("07-debug.png", 6)
        app.debug.set_visible(False)
        app.abandon_run()
        _pump(app, 3)

        app.goto("levels")
        shot("08-fases.png")
        app.goto("camera")
        shot("09-camera.png", 25)
        app.camera_back()
        _pump(app, 2)
        app.goto("settings")
        shot("10-configuracoes.png")
        app.goto("menu")
        _pump(app, 2)

        # A finished run gives the results screen and the history real data.
        app.start_endless()
        _pump_until(app, lambda: app.session is None, 12000)
        if app.current_screen == "results":
            shot("11-resultados.png")
        else:
            print("  (aviso: a partida nao terminou; sem 11-resultados.png)")
        app.goto("history")
        shot("12-historico.png", 40)
    finally:
        try:
            app.shutdown_resources()
            app.destroy()
        except Exception:
            pass
        shutil.rmtree(data_dir, ignore_errors=True)

    print(f"\n{len(shots)} capturas em {out_dir}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Gera as capturas da documentacao")
    default = Path(__file__).resolve().parents[3] / "docs" / "screenshots"
    parser.add_argument("--out", default=str(default), help="pasta de destino")
    args = parser.parse_args(argv)
    return capture(Path(args.out))


if __name__ == "__main__":
    sys.exit(main())
