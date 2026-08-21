"""The application: window, screens, input, game loop.

This is the only module that knows about both the gameplay core and the
pose pipeline.  It wires them together following the flow required by the
PRD:

    Camera -> PoseProvider -> MovementRecognizer -> MovementEvent
           -> PlayerController -> GameWorld
"""

from __future__ import annotations

import logging
import time
from pathlib import Path

from direct.showbase.ShowBase import ShowBase
from panda3d.core import ClockObject, WindowProperties

from .. import APP_NAME, __version__
from ..core.events import GameEvent, MovementEvent, MovementType
from ..core.levels import GameMode, get_level
from ..core.metrics import BodyProfile
from ..core.session import GameSession, SessionState, build_session
from ..core.tutorial import TutorialRunner
from ..data import config as config_module
from ..data import paths
from ..data.db import open_database
from ..data.profiles import Profile, ProfileRepository
from ..data.runs import RunRepository
from ..diagnostics import logging_setup
from ..pose.calibration import Calibration, CalibrationSession, default_calibration_from_frame
from ..data.config import CAMERA_PREVIEW_CORNERS, CAMERA_PREVIEW_SIZES
from ..pose.camera import CameraInfo, enumerate_cameras
from ..pose.provider import PoseFrame, PoseProvider
from ..pose.recognizer import MovementRecognizer, RecognizerConfig
from . import charts, fonts, screens
from .audio import SoundBank
from .debug_overlay import DebugOverlay
from .camera_view import SIZES as PREVIEW_SIZES, CameraView
from .hud import Hud
from .world import World

log = logging.getLogger(__name__)

SCREEN_CLASSES = (
    screens.SplashScreen,
    screens.ProfileSelectScreen,
    screens.ProfileFormScreen,
    screens.CalibrationScreen,
    screens.MainMenuScreen,
    screens.LevelSelectScreen,
    screens.HistoryScreen,
    screens.SettingsScreen,
    screens.CameraScreen,
    screens.ResultsScreen,
    screens.RunDetailsScreen,
    screens.ConfirmDialog,
)


class BodyDashApp(ShowBase):
    def __init__(
        self,
        settings=None,
        pose_provider: PoseProvider | None = None,
        headless: bool = False,
        db_path: Path | None = None,
        no_pose: bool = False,
    ) -> None:
        self.settings = settings or config_module.load()
        self.headless = headless
        self.no_pose = no_pose
        super().__init__()
        self.disableMouse()

        props = WindowProperties()
        props.setTitle(f"{APP_NAME} {__version__}")
        try:
            self.win.requestProperties(props)
        except Exception:  # pragma: no cover - offscreen buffers have no props
            pass

        globalClock = ClockObject.getGlobalClock()
        globalClock.setMode(ClockObject.MNormal)

        fonts.load(self.loader)

        # --- data ------------------------------------------------------
        self.db = open_database(db_path)
        self.profiles = ProfileRepository(self.db)
        self.runs = RunRepository(self.db)
        self.profile: Profile | None = None
        self.records: dict = {}
        self.chart_paths: dict[str, Path] = {}

        # --- pose ------------------------------------------------------
        self.provider: PoseProvider | None = pose_provider
        self._owns_provider = pose_provider is None
        self.recognizer = MovementRecognizer(
            Calibration(), RecognizerConfig(invert_lateral=self.settings.invert_lateral)
        )
        self.available_cameras: list[CameraInfo] = []
        self.last_frame: PoseFrame | None = None
        self.pose_error: str | None = None

        # --- presentation ---------------------------------------------
        self.camLens.setFov(self.settings.fov)
        self.camLens.setNear(0.12)
        self.camLens.setFar(260.0)
        self.world = World(self)
        self.hud = Hud(self)
        self.hud.hide()
        self.debug = DebugOverlay(self)
        self.debug.set_visible(self.settings.debug_mode)
        # Live camera picture-in-picture, shown during play.
        self.camera_pip = CameraView(
            self,
            width=PREVIEW_SIZES.get(self.settings.camera_preview, 0.22),
            corner=self.settings.camera_preview_corner,
            show_skeleton=self.settings.camera_preview_skeleton,
            show_label=False,
            max_fps=20.0,
        )
        #: Newest camera image, refreshed at most `_preview_interval` per second
        #: and shared by every widget that wants to draw it.
        self._preview_image = None
        self._preview_at = 0.0
        self._preview_interval = 1.0 / 20.0
        self.sounds = SoundBank(self.loader, self.settings.sfx_enabled, self.settings.sfx_volume)
        self.sounds.load()

        # --- screens ---------------------------------------------------
        self.screens: dict[str, screens.Screen] = {}
        for cls in SCREEN_CLASSES:
            self.screens[cls.name] = cls(self)
        self.current_screen: str | None = None

        # --- game state ------------------------------------------------
        self.session: GameSession | None = None
        self.tutorial: TutorialRunner | None = None
        self.calibration: CalibrationSession | None = None
        self._calibration_after: str = "menu"
        self._pending_mode: tuple[GameMode, int | None] = (GameMode.ENDLESS, None)
        self._run_started_at = 0.0
        self._init_step = 0
        self._init_started = time.perf_counter()
        self._pending_keyboard: list[MovementEvent] = []
        self._crouch_key = False
        self._quit_requested = False
        self._shutting_down = False

        self._bind_keys()
        self.goto("splash")
        self.taskMgr.add(self._tick, "bodydash-tick", sort=10)

    # ==================================================================
    # Screens
    # ==================================================================
    def goto(self, name: str, **kwargs) -> None:
        if name not in self.screens:
            log.error("tela desconhecida: %s", name)
            return
        if self.current_screen and self.current_screen != name:
            self.screens[self.current_screen].hide()
        self.current_screen = name
        self._sync_pip_visibility()
        self.screens[name].show(**kwargs)
        self.hud.hide()

    def hide_all_screens(self) -> None:
        if self.current_screen:
            self.screens[self.current_screen].hide()
            self.current_screen = None

    @property
    def splash(self) -> screens.SplashScreen:
        return self.screens["splash"]  # type: ignore[return-value]

    # ==================================================================
    # Startup sequence
    # ==================================================================
    def _init_sequence(self) -> None:
        """Runs one step per frame so the splash screen keeps animating."""
        step = self._init_step
        if step == 0:
            self.splash.set_status("Preparando dados...", 0.10, str(paths.data_dir()))
        elif step == 2:
            self.splash.set_status("Gerando efeitos sonoros...", 0.25)
        elif step == 4:
            self.splash.set_status("Procurando câmeras...", 0.40)
        elif step == 5:
            if self._owns_provider and not self.no_pose:
                self.available_cameras = enumerate_cameras()
                log.info("cameras encontradas: %s", [c.label for c in self.available_cameras])
        elif step == 6:
            self.splash.set_status("Iniciando reconhecimento de pose...", 0.60)
        elif step == 7:
            self._start_pose()
        elif step == 9:
            self.splash.set_status("Carregando perfis...", 0.85)
        elif step >= 11:
            self.splash.set_status("Pronto", 1.0, self._pose_detail())
            self._after_init()
            return
        self._init_step += 1

    def _pose_detail(self) -> str:
        if self.pose_error:
            return f"Câmera indisponível: {self.pose_error}"
        if self.provider is None:
            return "Sem provedor de pose"
        info = self.provider.info()
        return f"{info.get('provider')} | {info.get('camera') or 'camera padrao'}"

    def _after_init(self) -> None:
        last = self.settings.last_profile_id
        profile = self.profiles.get(last) if last else None
        if profile is not None:
            self.select_profile(profile.id, from_startup=True)
        else:
            self.goto("profile-select")

    # ------------------------------------------------------------------
    def _start_pose(self) -> None:
        if self.no_pose:
            self.pose_error = self.pose_error or "camera desligada (--no-pose)"
            return
        if self.provider is not None:
            if not self.provider.running:
                self.provider.start()
            return
        try:
            from ..pose.mediapipe_provider import MediaPipeConfig, MediaPipePoseProvider

            config = MediaPipeConfig(
                camera_index=self.settings.camera_index,
                width=self.settings.camera_width,
                height=self.settings.camera_height,
                inference_width=self.settings.inference_width,
                model_complexity=self.settings.model_complexity,
                backend=self.settings.pose_backend,
                keep_preview=self._wants_preview(),
            )
            provider = MediaPipePoseProvider(config)
            provider.start()
            self.provider = provider
            self.pose_error = None
        except Exception as exc:
            self.pose_error = str(exc)
            log.error("nao foi possivel iniciar a camera: %s", exc)
            self.provider = None

    # ------------------------------------------------------------------
    # Camera preview / camera chooser
    # ------------------------------------------------------------------
    def _wants_preview(self) -> bool:
        """True when *someone* needs the camera image right now.

        The picture-in-picture is only one of the consumers: the calibration
        screen and the camera chooser show the image unconditionally, and the
        debug overlay draws it too.  Asking the provider to stop keeping
        frames while any of those is on screen would leave them showing "sem
        imagem" -- which, for the camera chooser, defeats its whole purpose.
        """
        if self.settings.camera_preview != "off" or self.settings.debug_mode:
            return True
        return self._screen_camera_view() is not None

    def _screen_camera_view(self):
        """The camera widget of the current screen, when it is showing."""
        screen = self.screens.get(self.current_screen or "")
        view = getattr(screen, "view", None)
        return view if view is not None and view.visible else None

    def apply_camera_preview_settings(self) -> None:
        """Push the current settings into the widgets and the provider."""
        size = PREVIEW_SIZES.get(self.settings.camera_preview, 0.22)
        self.camera_pip.show_skeleton = self.settings.camera_preview_skeleton
        self.camera_pip.configure(width=size, corner=self.settings.camera_preview_corner)
        if self.settings.camera_preview == "off":
            self.camera_pip.hide()
        self._sync_preview_capture()
        self._sync_pip_visibility()

    def _sync_preview_capture(self) -> None:
        """Keep the provider's ``keep_preview`` in step with what is on screen.

        Called every frame because the answer changes with the current screen
        and with F3, neither of which goes through the settings handlers.
        """
        provider = self.provider
        config = getattr(provider, "config", None)
        if config is None or not hasattr(config, "keep_preview"):
            return
        wanted = self._wants_preview()
        if config.keep_preview != wanted:
            config.keep_preview = wanted
            if not wanted:
                # Drop the last frame, otherwise a stale image keeps being
                # served as if it were live.
                drop = getattr(provider, "drop_preview", None)
                if drop is not None:
                    drop()

    def _sync_pip_visibility(self) -> None:
        """The picture-in-picture belongs to gameplay, not to the menus.

        Gameplay has no screen of its own -- it is "all screens hidden plus
        the HUD" -- so an active session is what decides this.
        """
        playing = (
            self.session is not None
            and self.calibration is None
            and self.settings.camera_preview != "off"
        )
        self.camera_pip.set_visible(playing)

    def _grab_preview(self):
        """Newest camera image, throttled so we ask the provider once a frame."""
        provider = self.provider
        if provider is None:
            return None
        now = time.perf_counter()
        if now - self._preview_at < self._preview_interval and self._preview_image is not None:
            return self._preview_image
        self._preview_at = now
        try:
            self._preview_image = provider.preview()
        except Exception:
            self._preview_image = None
        return self._preview_image

    def _update_camera_views(self, frame: PoseFrame | None) -> None:
        """Feed every visible camera widget from a single grab."""
        self._sync_pip_visibility()
        self._sync_preview_capture()
        views = []
        if self.camera_pip.visible:
            views.append(self.camera_pip)
        view = self._screen_camera_view()
        if view is not None:
            # The chooser always draws the skeleton: seeing it is the point.
            view.show_skeleton = (
                self.current_screen == "camera" or self.settings.camera_preview_skeleton
            )
            views.append(view)
        if not views:
            return
        image = self._grab_preview()
        pose = frame or self.last_frame
        for widget in views:
            widget.update(image, pose)

    def camera_status_text(self) -> str:
        """One line describing what the pose pipeline is currently doing."""
        if self.no_pose:
            return "Câmera desligada (--no-pose). Jogue pelo teclado."
        if self.pose_error:
            return f"Câmera indisponível: {self.pose_error}"
        provider = self.provider
        if provider is None:
            return "Nenhum provedor de câmera ativo."
        info = provider.info()
        chosen = self.settings.camera_index
        label = info.get("camera") or ("automática" if chosen < 0 else f"índice {chosen}")
        parts = [f"Em uso: {label}"]
        if info.get("backend") and info.get("backend") != "none":
            parts.append(f"modelo {info['backend']}")
        if info.get("inference_ms"):
            parts.append(f"{info['inference_ms']:.0f} ms/quadro")
        parts.append("rastreando" if self.recognizer.tracking_ok else "sem rastreamento")
        return " · ".join(parts)

    def choose_camera(self, index: int) -> None:
        """Select a camera (``-1`` = automatic) and restart the pipeline."""
        self.settings.camera_index = int(index)
        self.save_settings()
        self.restart_pose()
        screen = self.screens.get("camera")
        if screen is not None:
            screen.refresh()

    def rescan_cameras(self) -> None:
        if self.no_pose:
            return
        self.available_cameras = enumerate_cameras()
        log.info("cameras encontradas: %s", [c.label for c in self.available_cameras])
        screen = self.screens.get("camera")
        if screen is not None:
            screen.refresh()

    def camera_back(self) -> None:
        self.goto("settings" if self.profile is not None else "menu")

    # ------------------------------------------------------------------
    def restart_pose(self) -> None:
        if not self._owns_provider:
            return
        if self.provider is not None:
            try:
                self.provider.stop()
            except Exception:
                pass
            self.provider = None
        self._start_pose()

    # ==================================================================
    # Profiles
    # ==================================================================
    def select_profile(self, profile_id: int, is_new: bool = False, from_startup: bool = False) -> None:
        profile = self.profiles.get(profile_id)
        if profile is None:
            self.goto("profile-select")
            return
        self.profile = profile
        self.settings.last_profile_id = profile.id
        self.save_settings()
        self.profiles.touch(profile.id)
        self.records = self.runs.records(profile.id)
        if profile.calibration is not None:
            self.recognizer.set_calibration(profile.calibration)

        if not profile.has_calibration():
            # A brand new profile calibrates first, then the tutorial decision
            # is taken again in _after_profile_ready().
            self.start_calibration("quick", after="profile-ready")
            return
        self._after_profile_ready(force_tutorial=is_new)

    def _after_profile_ready(self, force_tutorial: bool = False) -> None:
        """Where a calibrated profile goes: tutorial on the first run, else menu."""
        profile = self.profile
        if profile is None:
            self.goto("profile-select")
            return
        if force_tutorial or (self.settings.tutorial_on_first_run and not profile.tutorial_done):
            self.start_tutorial()
            return
        self.goto("menu")

    def reload_profile(self) -> None:
        if self.profile is not None:
            self.profile = self.profiles.get(self.profile.id)

    def goto_profile_select(self) -> None:
        self.goto("profile-select")

    def goto_profile_create(self) -> None:
        self.goto("profile-form", profile=None)

    def edit_profile(self) -> None:
        self.goto("profile-form", profile=self.profile)

    def confirm_delete_profile(self, profile: Profile) -> None:
        self.goto(
            "confirm",
            message=f"Excluir o perfil '{profile.name}' e todo o historico dele?",
            on_yes=lambda: self._delete_profile(profile.id),
            return_to="profile-select",
        )

    def confirm_delete_current_profile(self) -> None:
        if self.profile is not None:
            self.confirm_delete_profile(self.profile)

    def _delete_profile(self, profile_id: int) -> None:
        self.profiles.delete(profile_id, confirm=True)
        if self.profile and self.profile.id == profile_id:
            self.profile = None
            self.settings.last_profile_id = None
            self.save_settings()
        self.goto("profile-select")

    def settings_back(self) -> None:
        self.goto("menu" if self.profile else "profile-select")

    # ==================================================================
    # Calibration
    # ==================================================================
    def start_calibration(self, mode: str = "quick", after: str = "menu") -> None:
        self.calibration = CalibrationSession.create(mode)
        self._calibration_after = after
        self.recognizer.reset_filters()
        self.goto("calibration")

    def start_calibration_full(self) -> None:
        self.start_calibration("full", after="settings")

    def calibration_skip_stage(self) -> None:
        if self.calibration is not None:
            self.calibration.skip_stage()
            if self.calibration.done:
                self._finish_calibration()

    def calibration_cancel(self) -> None:
        self.calibration = None
        self.goto("menu" if self.profile and self.profile.has_calibration() else "profile-select")

    def _feed_calibration(self, frame: PoseFrame | None) -> None:
        session = self.calibration
        if session is None:
            return
        if frame is not None:
            session.feed(frame)
        screen = self.screens["calibration"]
        now = frame.timestamp if frame else 0.0
        tracked = bool(frame and frame.tracked)
        status = "Corpo detectado" if tracked else "Nao consigo ver voce - ajuste o enquadramento"
        screen.set_stage(session.prompt, session.progress(now), status)  # type: ignore[attr-defined]
        if session.done:
            self._finish_calibration()

    def _finish_calibration(self) -> None:
        session = self.calibration
        self.calibration = None
        calibration = session.result if session else None
        if calibration is None or not calibration.is_valid():
            if self.last_frame is not None:
                calibration = default_calibration_from_frame(self.last_frame)
        if calibration is None:
            log.warning("calibracao falhou; mantendo valores padrao")
            self.goto("menu" if self.profile else "profile-select")
            return

        self.recognizer.set_calibration(calibration)
        if self.profile is not None:
            self.profiles.save_calibration(self.profile.id, calibration)
            self.reload_profile()
        self.sounds.play("calibrated")

        if self._calibration_after == "profile-ready":
            self._after_profile_ready()
        else:
            self.goto(self._calibration_after)

    # ==================================================================
    # Game flow
    # ==================================================================
    def _body(self) -> BodyProfile:
        return self.profile.body() if self.profile else BodyProfile()

    def start_endless(self) -> None:
        self._pending_mode = (GameMode.ENDLESS, None)
        self._begin_session()

    def start_level(self, index: int) -> None:
        self._pending_mode = (GameMode.LEVEL, index)
        self._begin_session()

    def replay(self) -> None:
        mode, index = self._pending_mode
        if mode is GameMode.TUTORIAL:
            self.start_tutorial()
        else:
            self._begin_session()

    def _begin_session(self) -> None:
        mode, index = self._pending_mode
        self.tutorial = None
        self.session = build_session(
            mode,
            level_index=index,
            body=self._body(),
            running_locomotion=self.settings.running_locomotion,
        )
        self.world.reset()
        self._run_started_at = time.time()
        self.hide_all_screens()
        self.hud.show()
        self.hud.set_hint(self._controls_hint())
        self.sounds.play("start")

    def start_tutorial(self) -> None:
        self._pending_mode = (GameMode.TUTORIAL, None)
        self.tutorial = TutorialRunner(self._body())
        self.session = self.tutorial.session
        self.world.reset()
        self._run_started_at = time.time()
        self.hide_all_screens()
        self.hud.show()
        self.hud.set_hint("ESC para pular o tutorial")
        self.sounds.play("start")

    def _controls_hint(self) -> str:
        if self.settings.keyboard_fallback:
            return "Corpo: passo lateral / salto / agachamento   |   Teclado: setas, espaço, ctrl   |   P pausa, F3 debug"
        return "Passo lateral, salto e agachamento   |   P pausa, F3 debug"

    # ------------------------------------------------------------------
    def _finish_run(self) -> None:
        session = self.session
        if session is None or session.result is None:
            return
        metrics = session.result
        mode = session.config.mode
        record = False

        if self.profile is not None and mode is not GameMode.TUTORIAL:
            result = "COMPLETE" if session.state is SessionState.LEVEL_COMPLETE else "GAME_OVER"
            record = self.runs.is_personal_best(self.profile.id, metrics.score, mode.value)
            self.runs.save(
                self.profile.id,
                mode,
                result,
                metrics,
                level_index=session.config.level.index if session.config.level else None,
            )
            if session.state is SessionState.LEVEL_COMPLETE and session.config.level is not None:
                nxt = session.config.level.index + 1
                if get_level(nxt) is not None:
                    self.profiles.unlock_level(self.profile.id, nxt)
            self.reload_profile()
            self.records = self.runs.records(self.profile.id)

        if mode is GameMode.TUTORIAL and self.profile is not None:
            self.profiles.mark_tutorial_done(self.profile.id)
            self.reload_profile()

        if session.state is SessionState.LEVEL_COMPLETE:
            self.sounds.play("victory")
            title, subtitle = "Fase concluida!", session.config.level.name if session.config.level else ""
        else:
            self.sounds.play("game_over")
            title, subtitle = "Game Over", "Endless" if mode is GameMode.ENDLESS else "Fase"

        self.session = None
        self.tutorial = None
        self.hud.hide()
        self.goto("results", title=title, subtitle=subtitle, metrics=metrics, record=record)

    def abandon_run(self) -> None:
        """Drop the current run without recording it and go back to the menu."""
        self.session = None
        self.tutorial = None
        self.hud.hide()
        self.goto("menu" if self.profile is not None else "profile-select")

    def _finish_tutorial(self) -> None:
        if self.profile is not None:
            self.profiles.mark_tutorial_done(self.profile.id)
            self.reload_profile()
        self.session = None
        self.tutorial = None
        self.hud.hide()
        self.sounds.play("victory")
        self.goto("menu")

    # ==================================================================
    # Input
    # ==================================================================
    def _bind_keys(self) -> None:
        self.accept("escape", self._on_escape)
        self.accept("p", self._toggle_pause)
        self.accept("f3", self._toggle_debug)
        self.accept("f5", self.start_calibration_full)
        for key, movement in (
            ("arrow_left", MovementType.LEFT_STEP),
            ("a", MovementType.LEFT_STEP),
            ("arrow_right", MovementType.RIGHT_STEP),
            ("d", MovementType.RIGHT_STEP),
            ("space", MovementType.JUMP),
            ("arrow_up", MovementType.JUMP),
            ("w", MovementType.JUMP),
        ):
            self.accept(key, self._keyboard_event, [movement])
        for key in ("control", "lcontrol", "rcontrol", "arrow_down", "s"):
            self.accept(key, self._crouch_down)
            self.accept(key + "-up", self._crouch_up)

    def _keyboard_event(self, movement: MovementType) -> None:
        if not self.settings.keyboard_fallback or self.session is None:
            return
        self._pending_keyboard.append(MovementEvent(movement, timestamp=time.perf_counter()))

    def _crouch_down(self) -> None:
        if self.settings.keyboard_fallback and self.session is not None:
            self._crouch_key = True

    def _crouch_up(self) -> None:
        self._crouch_key = False

    def _on_escape(self) -> None:
        if self.tutorial is not None:
            self.tutorial.skip()
            self._finish_tutorial()
            return
        if self.session is not None:
            if self.session.state in (SessionState.PAUSED, SessionState.TRACKING_LOST):
                self.abandon_run()
            else:
                self.session.pause()
            return
        if self.current_screen in ("menu", "splash"):
            self.quit_game()
        elif self.current_screen == "profile-select":
            self.quit_game()
        else:
            self.goto("menu" if self.profile else "profile-select")

    def _toggle_pause(self) -> None:
        if self.session is None:
            return
        if self.session.state is SessionState.PAUSED:
            self.session.resume()
        else:
            self.session.pause()

    def _toggle_debug(self) -> None:
        visible = self.debug.toggle()
        self.settings.debug_mode = visible
        self.save_settings()

    # ==================================================================
    # Main loop
    # ==================================================================
    def _tick(self, task):
        if self._shutting_down:
            return task.done
        dt = ClockObject.getGlobalClock().getDt()

        if self.current_screen == "splash":
            self._init_sequence()
            return task.cont

        frame = self._poll_pose()
        movements = self._collect_movements(frame)

        if self.calibration is not None:
            self._feed_calibration(frame)
        elif self.tutorial is not None:
            self.tutorial.update(dt, movements)
            self._consume_events()
            self._render_game(dt)
            if self.tutorial.completed:
                self._finish_tutorial()
        elif self.session is not None:
            self.session.update(dt, movements)
            self._consume_events()
            self._render_game(dt)
            if self.session is not None and self.session.finished:
                self._finish_run()

        if self.current_screen:
            self.screens[self.current_screen].update(dt)
        self._update_camera_views(frame)
        self._update_debug(frame, dt)
        return task.cont

    # ------------------------------------------------------------------
    def _poll_pose(self) -> PoseFrame | None:
        if self.provider is None:
            return None
        frame = self.provider.poll()
        if frame is not None:
            self.last_frame = frame
        return frame

    def _collect_movements(self, frame: PoseFrame | None) -> list[MovementEvent]:
        now = time.perf_counter()
        events: list[MovementEvent] = []
        if self.provider is not None:
            events.extend(self.recognizer.update(frame, now))
        if self.settings.keyboard_fallback:
            events.extend(self._pending_keyboard)
            self._pending_keyboard = []
            if self._crouch_key:
                events.append(MovementEvent(MovementType.SQUAT, timestamp=now, data={"keyboard": True}))
        return events

    # ------------------------------------------------------------------
    def _consume_events(self) -> None:
        session = self.session
        if session is None:
            return
        names = []
        for event, payload in session.drain_events():
            names.append(event.value)
            if event is GameEvent.LANE_CHANGED:
                self.sounds.play("lane")
            elif event is GameEvent.JUMPED:
                self.sounds.play("jump")
            elif event is GameEvent.CROUCHED:
                self.sounds.play("crouch")
            elif event is GameEvent.OBSTACLE_HIT:
                self.sounds.play("hit")
            elif event is GameEvent.LIFE_LOST:
                self.sounds.play("life_lost")
            elif event is GameEvent.COMBO_UP:
                self.sounds.play("combo")
            elif event is GameEvent.TRACKING_LOST:
                self.sounds.play("tracking_lost")
            elif event is GameEvent.TRACKING_RECOVERED:
                self.sounds.play("tracking_ok")
            elif event is GameEvent.TUTORIAL_STEP:
                self.hud.set_message(payload.get("text", ""), "Faça o movimento para continuar")
        if names:
            self.debug.note_events(names)

    # ------------------------------------------------------------------
    def _render_game(self, dt: float) -> None:
        session = self.session
        if session is None:
            return
        state = session.player.state
        eye = state.y + state.height * 0.94
        self.world.update(state.x, session.player_z, eye, session.obstacles)
        self.hud.update(session, dt)
        if self.tutorial is not None and not self.tutorial.frozen:
            self.hud.clear_message()

    # ------------------------------------------------------------------
    def _update_debug(self, frame: PoseFrame | None, dt: float) -> None:
        if not self.debug.visible:
            return
        snapshot = self.session.snapshot() if self.session else {}
        info = self.provider.info() if self.provider else {"provider": "nenhum"}
        preview = self._grab_preview()
        fps = ClockObject.getGlobalClock().getAverageFrameRate()
        self.debug.update(
            snapshot,
            self.recognizer.debug.as_dict(),
            info,
            self.recognizer.thresholds(),
            frame or self.last_frame,
            fps,
            preview,
        )

    # ==================================================================
    # History helpers
    # ==================================================================
    def render_charts(self, runs) -> None:
        if self.profile is None:
            return
        try:
            self.chart_paths = charts.render_all(
                runs,
                self.runs.daily_activity(self.profile.id, 60),
                self.profiles.weight_history(self.profile.id),
            )
        except Exception as exc:  # pragma: no cover - matplotlib fallback
            log.warning("nao foi possivel gerar graficos: %s", exc)
            self.chart_paths = {}

    def show_run_details(self, run) -> None:
        self.goto("run-details", run=run)

    def delete_run(self, run_id: int) -> None:
        self.runs.delete(run_id)
        if self.profile:
            self.records = self.runs.records(self.profile.id)
        self.goto("history")

    def confirm_clear_history(self) -> None:
        if self.profile is None:
            return
        self.goto(
            "confirm",
            message="Apagar TODAS as partidas deste perfil?",
            on_yes=self._clear_history,
            return_to="history",
        )

    def _clear_history(self) -> None:
        if self.profile is not None:
            self.runs.delete_all(self.profile.id, confirm=True)

    # ==================================================================
    # Misc
    # ==================================================================
    def tracking_status_text(self) -> str:
        if self.pose_error:
            return f"Câmera indisponível: {self.pose_error} (teclado continua funcionando)"
        if self.provider is None:
            return "Sem câmera — usando teclado"
        if self.recognizer.tracking_ok:
            return "Câmera pronta — corpo detectado"
        return "Câmera pronta — posicione-se na frente dela"

    def diagnostics_line(self) -> str:
        report = logging_setup.environment_report()
        parts = [f"{key}: {value}" for key, value in report.items() if key != "pose_backends"]
        return " | ".join(parts)

    def save_settings(self) -> None:
        try:
            config_module.save(self.settings)
        except Exception as exc:  # pragma: no cover
            log.warning("nao foi possivel salvar as configuracoes: %s", exc)

    def quit_game(self) -> None:
        self._quit_requested = True
        self.shutdown_resources()
        self.userExit()

    def shutdown_resources(self) -> None:
        if self._shutting_down:
            return
        # Stop the game task *before* closing the database: a task still in
        # flight would otherwise hit a closed connection during teardown.
        self._shutting_down = True
        try:
            self.taskMgr.remove("bodydash-tick")
        except Exception:
            pass
        try:
            if self.provider is not None and self._owns_provider:
                self.provider.stop()
        except Exception:
            pass
        try:
            self.save_settings()
        except Exception:
            pass
        try:
            self.db.close()
        except Exception:
            pass
