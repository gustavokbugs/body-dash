"""Entry point.

``python -m bodydash`` or the ``bodydash`` console script.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

from .. import APP_NAME, __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="bodydash", description=f"{APP_NAME} {__version__}")
    parser.add_argument("--windowed", action="store_true", help="forca modo janela")
    parser.add_argument("--fullscreen", action="store_true", help="forca tela cheia")
    parser.add_argument("--width", type=int, default=None)
    parser.add_argument("--height", type=int, default=None)
    parser.add_argument("--debug", action="store_true", help="liga o modo debug ja na inicializacao")
    parser.add_argument("--log-level", default=None, choices=["DEBUG", "INFO", "WARNING", "ERROR"])
    parser.add_argument("--camera", type=int, default=None, help="indice da webcam (-1 = automatico)")
    parser.add_argument(
        "--fake-pose",
        action="store_true",
        help="usa um provedor de pose sintetico (sem webcam) - util para testes",
    )
    parser.add_argument("--no-pose", action="store_true", help="desliga a camera; joga so com teclado")
    parser.add_argument("--headless", action="store_true", help="renderiza fora da tela (testes/CI)")
    parser.add_argument("--data-dir", default=None, help="pasta de dados alternativa")
    parser.add_argument("--smoke-frames", type=int, default=0, help="roda N quadros e sai (teste automatico)")
    parser.add_argument("--list-cameras", action="store_true", help="lista as cameras e sai")
    parser.add_argument("--diagnose", action="store_true", help="mostra o relatorio de ambiente e sai")
    parser.add_argument("--selftest", action="store_true", help="testa o backend de pose e sai")
    parser.add_argument("--version", action="version", version=f"{APP_NAME} {__version__}")
    return parser


def configure_panda(args, settings) -> None:
    """Panda3D reads its configuration before ShowBase is constructed."""
    from panda3d.core import loadPrcFileData

    width = args.width or settings.window_width
    height = args.height or settings.window_height
    fullscreen = settings.fullscreen
    if args.fullscreen:
        fullscreen = True
    if args.windowed:
        fullscreen = False

    lines = [
        f"window-title {APP_NAME}",
        f"win-size {width} {height}",
        f"fullscreen {'true' if fullscreen else 'false'}",
        f"sync-video {'true' if settings.vsync else 'false'}",
        "framebuffer-multisample true",
        "multisamples 4",
        "textures-power-2 none",
        "show-frame-rate-meter false",
        "notify-level-util error",
        "default-directnotify-level warning",
        "audio-library-name p3openal_audio",
    ]
    if args.headless:
        lines += ["window-type offscreen", "audio-library-name null"]
    loadPrcFileData("bodydash", "\n".join(lines))


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.data_dir:
        os.environ["BODYDASH_HOME"] = str(Path(args.data_dir).expanduser())

    from ..data import config as config_module
    from ..diagnostics import logging_setup

    settings = config_module.load()
    if args.log_level:
        settings.log_level = args.log_level
    if args.debug:
        settings.debug_mode = True
    if args.camera is not None:
        settings.camera_index = args.camera

    log_file = logging_setup.setup(settings.log_level)
    log = logging.getLogger("bodydash")
    log.info("%s %s", APP_NAME, __version__)

    if args.diagnose:
        report = logging_setup.environment_report()
        for key, value in report.items():
            print(f"{key:18s}: {value}")
        print(f"{'log':18s}: {log_file}")
        return 0

    if args.selftest:
        return _selftest()

    if args.list_cameras:
        from ..pose.camera import enumerate_cameras, pick_best

        cameras = enumerate_cameras()
        if not cameras:
            print("Nenhuma camera encontrada.")
            return 1
        best = pick_best(cameras)
        for camera in cameras:
            mark = " <- melhor" if best and camera.index == best.index else ""
            print(f"[{camera.index}] {camera.label}{mark}")
        return 0

    configure_panda(args, settings)

    provider = None
    if args.no_pose:
        provider = None
    elif args.fake_pose:
        from ..pose.fake_provider import FakePoseProvider
        from ..pose.synthetic import Action

        script = []
        t = 2.0
        for _ in range(60):
            script += [
                Action("left", t, 0.5),
                Action("right", t + 2.0, 0.5),
                Action("jump", t + 4.0, 0.45),
                Action("squat", t + 6.0, 0.5, hold=0.4),
            ]
            t += 8.0
        provider = FakePoseProvider(script, fps=30.0, realtime=True)

    from .game_app import BodyDashApp

    app = None
    try:
        app = BodyDashApp(
            settings=settings,
            pose_provider=provider,
            headless=args.headless,
            no_pose=args.no_pose,
        )
        if args.smoke_frames > 0:
            return _run_smoke(app, args.smoke_frames)
        app.run()
    except SystemExit:
        pass
    except Exception:
        logging.getLogger("bodydash").exception("falha fatal")
        return 1
    finally:
        if app is not None:
            try:
                app.shutdown_resources()
            except Exception:
                pass
    return 0


def _selftest() -> int:
    """Prove that the pose backend can be created and run one inference."""
    import numpy as np

    print("== teste do backend de pose ==")
    try:
        from ..pose import backends
    except Exception as exc:
        print(f"FALHA: nao foi possivel importar o modulo de backends: {exc}")
        return 1

    print(f"legacy disponivel  : {backends.legacy_available()}")
    print(f"tasks  disponivel  : {backends.tasks_available()}")
    print(f"pesos 'full' locais: {backends.legacy_model_present(1)}")
    try:
        backend = backends.create_backend(model_complexity=1)
    except Exception as exc:
        print(f"FALHA ao criar o backend: {exc}")
        return 1
    print(f"backend ativo      : {backend.kind}")
    try:
        image = np.zeros((360, 480, 3), dtype=np.uint8)
        points, tracked, confidence = backend.process(image, 0)
        print(f"inferencia         : OK (shape={points.shape}, tracked={tracked})")
    except Exception as exc:
        print(f"FALHA na inferencia: {exc}")
        return 1
    finally:
        backend.close()

    print("== teste dos efeitos sonoros ==")
    try:
        from .audio import generate_sounds

        directory = generate_sounds()
        count = len(list(directory.glob("*.wav")))
        print(f"efeitos gerados    : {count} em {directory}")
    except Exception as exc:
        print(f"FALHA ao gerar audio: {exc}")
        return 1

    print("Tudo certo.")
    return 0


def _run_smoke(app, frames: int) -> int:
    """Render N frames without entering the blocking main loop."""
    log = logging.getLogger("bodydash.smoke")
    for i in range(frames):
        app.taskMgr.step()
        if getattr(app, "_quit_requested", False):
            break
    log.info("smoke test concluido: %s quadros, tela atual = %s", frames, app.current_screen)
    print(f"SMOKE_OK frames={frames} screen={app.current_screen}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
