"""End-to-end smoke test of the real application, without a screen.

Drives ``BodyDashApp`` through the whole flow required by the PRD's
"MVP ready" criterion:

    profile -> calibration -> tutorial -> endless -> movements -> obstacles
    -> lives/Game Over -> distance level -> time level -> results
    -> history + charts -> close and reopen without losing data
    -> recalibration

It renders offscreen with a synthetic PoseProvider, so it needs no
webcam, no GPU and no display.  Run it with::

    python -m bodydash.tools.smoke
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

STEPS: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> bool:
    STEPS.append((name, ok, detail))
    mark = "PASS" if ok else "FAIL"
    print(f"[{mark}] {name}" + (f"  -- {detail}" if detail else ""))
    return ok


def _pump(app, frames: int = 1) -> None:
    for _ in range(frames):
        app.taskMgr.step()


def _pump_until(app, predicate, limit: int = 4000) -> bool:
    for _ in range(limit):
        app.taskMgr.step()
        if predicate():
            return True
    return False


def build_app(data_dir: Path, provider=None, headless: bool = True):
    os.environ["BODYDASH_HOME"] = str(data_dir)
    from panda3d.core import loadPrcFileData

    if headless:
        loadPrcFileData("smoke", "window-type offscreen\naudio-library-name null\nwin-size 640 400\n")
    from ..app.game_app import BodyDashApp
    from ..data import config as config_module

    settings = config_module.load()
    settings.window_width, settings.window_height = 640, 400
    return BodyDashApp(settings=settings, pose_provider=provider, headless=headless)


def _short_level(level, distance: float | None = None, seconds: float | None = None):
    """A copy of ``level`` with a shorter goal, for fast smoke runs."""
    import dataclasses

    from ..core.levels import LevelGoal

    if distance is not None:
        return dataclasses.replace(level, goal=LevelGoal.DISTANCE, target=distance)
    return dataclasses.replace(level, goal=LevelGoal.TIME, target=seconds or 8.0)


def make_provider():
    from ..pose.fake_provider import FakePoseProvider
    from ..pose.synthetic import Action

    # A long, repeating routine so calibration and gameplay both see motion.
    script: list[Action] = []
    t = 3.0
    while t < 900.0:
        script += [
            Action("left", t, 0.5),
            Action("right", t + 1.1, 0.5),
            Action("jump", t + 2.2, 0.45),
            Action("squat", t + 3.3, 0.5, hold=0.3),
            Action("run", t + 4.4, 1.4, cadence=150),
        ]
        t += 6.0
    # realtime=True keeps the synthetic camera on the same clock as the game
    # loop, exactly like a real webcam.
    return FakePoseProvider(script, fps=30.0, realtime=True)


def run(keep: bool = False) -> int:
    from ..core.events import MovementEvent
    from ..core.session import SessionState

    data_dir = Path(tempfile.mkdtemp(prefix="bodydash-smoke-"))
    print(f"pasta de dados temporaria: {data_dir}\n")
    started = time.perf_counter()
    app = None
    try:
        app = build_app(data_dir, provider=make_provider())

        # ---------------------------------------------------------- boot
        check("aplicacao inicializa", app is not None)
        ok = _pump_until(app, lambda: app.current_screen == "profile-select", 400)
        check("splash -> selecao de perfil", ok, f"tela={app.current_screen}")

        # ------------------------------------------------------- profile
        profile = app.profiles.create("SmokeTester", 78.0, 175.0, 33, "M")
        check("perfil criado", profile.id > 0, profile.name)
        app.select_profile(profile.id)
        check("perfil sem calibracao vai para calibracao", app.current_screen == "calibration")

        # --------------------------------------------------- calibration
        ok = _pump_until(app, lambda: app.current_screen != "calibration", 3000)
        calibrated = app.profiles.get(profile.id)
        check("calibracao rapida concluida", ok and calibrated.has_calibration(),
              f"qualidade={calibrated.calibration.quality:.2f}" if calibrated.has_calibration() else "")
        check("calibracao usa o corpo do jogador",
              calibrated.has_calibration() and calibrated.calibration.shoulder_width > 0.05,
              f"ombros={calibrated.calibration.shoulder_width:.3f}")

        # ------------------------------------------------------ tutorial
        check("tutorial inicia apos calibracao", app.tutorial is not None,
              f"tela={app.current_screen}")
        frozen_seen = {"value": False}

        def tutorial_tick():
            if app.tutorial is None:
                return True
            if app.tutorial.frozen:
                frozen_seen["value"] = True
                step = app.tutorial.current
                if step is not None and step.expected is not None:
                    app._pending_keyboard.append(
                        MovementEvent(step.expected, timestamp=time.perf_counter())
                    )
            return False

        tutorial_deadline = time.perf_counter() + 80.0
        while time.perf_counter() < tutorial_deadline:
            if tutorial_tick():
                break
            app.taskMgr.step()
        check("tutorial congela e espera o movimento", frozen_seen["value"])
        check("tutorial concluido", app.tutorial is None, f"tela={app.current_screen}")
        check("tutorial marcado no perfil", bool(app.profiles.get(profile.id).tutorial_done))

        # ------------------------------------------------------- endless
        app.goto("menu")
        app.start_endless()
        check("endless inicia direto ao clicar Jogar", app.session is not None)
        _pump(app, 60)
        moved = {"lane": False, "jump": False, "crouch": False}
        start_lane = app.session.player.state.lane
        deadline = time.perf_counter() + 22.0
        while time.perf_counter() < deadline:
            if app.session is None:
                break
            state = app.session.player.state
            if state.lane != start_lane:
                moved["lane"] = True
            if state.vertical.value == "JUMPING":
                moved["jump"] = True
            if state.vertical.value == "CROUCHING":
                moved["crouch"] = True
            app.taskMgr.step()
            if all(moved.values()):
                break
        check("movimento lateral pela camera", moved["lane"])
        check("salto pela camera", moved["jump"])
        check("agachamento pela camera", moved["crouch"])
        check("obstaculos gerados", app.session is not None and len(app.session.obstacles) > 0,
              f"{len(app.session.obstacles) if app.session else 0} na pista")

        # --------------------------------------------- lives / game over
        if app.session is not None:
            for _ in range(3):
                app.session.player.state.invulnerable_until = -1.0
                app.session.player.take_hit()
                app.session.update(1 / 60)
            ok = _pump_until(app, lambda: app.current_screen == "results", 400)
            check("3 colisoes = Game Over + resultados", ok, f"tela={app.current_screen}")
        runs = app.runs.list(profile.id)
        check("partida endless salva no historico", len(runs) == 1,
              f"{len(runs)} registro(s)")
        if runs:
            metrics = runs[0]
            check("metricas fitness estimadas",
                  metrics.calories > 0 and metrics.steps > 0 and 0 < metrics.cadence_spm < 260,
                  f"{metrics.calories:.1f} kcal, {metrics.steps} passos, "
                  f"{metrics.cadence_spm:.0f} spm ({metrics.steps_source})")

        # ------------------------------------------------ distance level
        app.goto("menu")
        app.start_level(1)
        check("fase por distancia inicia", app.session is not None)
        if app.session is not None:
            session = app.session
            # Shorten the goal so the smoke test stays quick; the mechanism
            # exercised (goal -> LEVEL_COMPLETE -> unlock) is the real one.
            session.config.level = _short_level(session.config.level, distance=60.0)
            session.player.state.invulnerable_until = 1e9  # focus on the goal
            ok = _pump_until(
                app,
                lambda: app.current_screen == "results" or app.session is None,
                12000,
            )
            check("fase por distancia concluida", ok and session.state is SessionState.LEVEL_COMPLETE,
                  session.state.value)
        unlocked = app.profiles.get(profile.id).unlocked_level
        check("proxima fase desbloqueada", unlocked >= 2, f"nivel {unlocked}")

        # ---------------------------------------------------- time level
        app.goto("menu")
        app.start_level(2)
        if app.session is not None:
            session = app.session
            session.config.level = _short_level(session.config.level, seconds=8.0)
            session.player.state.invulnerable_until = 1e9
            ok = _pump_until(app, lambda: app.session is None, 12000)
            check("fase por tempo concluida", ok and session.state is SessionState.LEVEL_COMPLETE,
                  session.state.value)

        # ------------------------------------------------------- history
        app.goto("history")
        _pump(app, 6)
        check("tela de historico abre", app.current_screen == "history")
        chart_files = [p for p in app.chart_paths.values() if p.exists()]
        check("graficos gerados", len(chart_files) >= 6, f"{len(chart_files)} arquivos")
        all_runs = app.runs.list(profile.id)
        before = len(all_runs)
        if all_runs:
            app.delete_run(all_runs[-1].id)
        check("exclusao individual de partida", len(app.runs.list(profile.id)) == before - 1)

        # ------------------------------------------------------ settings
        app.goto("settings")
        _pump(app, 4)
        check("tela de configuracoes abre", app.current_screen == "settings")

        # -------------------------------------------------- recalibrate
        app.start_calibration_full()
        # The full flow measures five poses in real time (~15 s), so this
        # waits on the wall clock rather than on a frame count.
        recal_deadline = time.perf_counter() + 45.0
        ok = False
        while time.perf_counter() < recal_deadline:
            app.taskMgr.step()
            if app.current_screen != "calibration":
                ok = True
                break
        recalibrated = app.profiles.get(profile.id)
        check("recalibracao completa funciona", ok and recalibrated.has_calibration(),
              f"modo={recalibrated.calibration.mode}")

        # ------------------------------------------------ camera screen
        app.goto("camera")
        _pump(app, 3)
        check("tela de camera abre", app.current_screen == "camera")
        camera_screen = app.screens["camera"]
        check("tela de camera mostra a imagem ao vivo", camera_screen.view.visible)
        check("tela de camera lista opcoes", len(camera_screen._rows) >= 1,
              f"{len(camera_screen._rows)} opcao(oes)")
        check("status da camera descreve o pipeline",
              "Em uso" in app.camera_status_text() or "indispon" in app.camera_status_text(),
              app.camera_status_text()[:60])
        app.choose_camera(-1)
        _pump(app, 2)
        check("selecionar camera automatica funciona", app.settings.camera_index == -1)
        uploaded = camera_screen.view._shape
        check("imagem da camera chega na textura", uploaded is not None, f"{uploaded}")
        app.camera_back()
        _pump(app, 2)
        check("voltar da tela de camera", app.current_screen != "camera")

        # ------------------------------------------- camera picture-in-picture
        app.settings.camera_preview = "medio"
        app.settings.camera_preview_corner = "superior-esquerdo"
        app.apply_camera_preview_settings()
        app.start_endless()
        _pump(app, 5)
        check("imagem da camera aparece durante o jogo", app.camera_pip.visible)
        check("PiP respeita o canto escolhido",
              app.camera_pip.corner == "superior-esquerdo", app.camera_pip.corner)
        check("PiP recebe pixels", app.camera_pip._shape is not None, f"{app.camera_pip._shape}")
        app.settings.camera_preview = "off"
        app.apply_camera_preview_settings()
        _pump(app, 2)
        check("PiP pode ser desligado", not app.camera_pip.visible)
        app.settings.camera_preview = "pequeno"
        app.apply_camera_preview_settings()
        app.abandon_run()
        _pump(app, 3)
        check("PiP some fora do jogo", not app.camera_pip.visible, f"tela={app.current_screen}")

        # ------------------------------------------------- debug overlay
        app.debug.set_visible(True)
        _pump(app, 4)
        check("modo debug renderiza", app.debug.visible)
        app.debug.set_visible(False)

        # ------------------------------------------- close and reopen
        saved_runs = len(app.runs.list(profile.id))
        app.shutdown_resources()
        app.destroy()
        app = None

        app2 = build_app(data_dir, provider=make_provider(), headless=True)
        _pump_until(app2, lambda: app2.current_screen not in (None, "splash"), 400)
        reopened = app2.profiles.get_by_name("SmokeTester")
        check("perfil persiste apos reabrir", reopened is not None)
        check("calibracao persiste apos reabrir", reopened is not None and reopened.has_calibration())
        check("historico persiste apos reabrir",
              reopened is not None and len(app2.runs.list(reopened.id)) == saved_runs,
              f"{saved_runs} partidas")
        check("progresso de fases persiste", reopened is not None and reopened.unlocked_level >= 2)
        app2.shutdown_resources()
        app2.destroy()
        app = None

    finally:
        if app is not None:
            try:
                app.shutdown_resources()
                app.destroy()
            except Exception:
                pass
        if not keep:
            shutil.rmtree(data_dir, ignore_errors=True)

    failed = [name for name, ok, _ in STEPS if not ok]
    print("\n" + "=" * 68)
    print(f"{len(STEPS) - len(failed)}/{len(STEPS)} verificacoes passaram "
          f"em {time.perf_counter() - started:.1f}s")
    if failed:
        print("FALHAS: " + ", ".join(failed))
    print("=" * 68)
    return 1 if failed else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Smoke test completo do BodyDash")
    parser.add_argument("--keep", action="store_true", help="mantem a pasta de dados temporaria")
    args = parser.parse_args(argv)
    return run(keep=args.keep)


if __name__ == "__main__":
    sys.exit(main())
