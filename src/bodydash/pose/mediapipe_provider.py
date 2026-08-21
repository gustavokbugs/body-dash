"""MediaPipe Pose implementation of :class:`PoseProvider`.

Runs the camera grab + inference on a background thread so that a slow
frame never stalls the render loop.  The game always reads the newest
result and never waits.

Adaptive load control
---------------------
If inference cannot keep up, the provider automatically drops to a
cheaper model complexity and/or a smaller input resolution instead of
letting the game stutter (PRD performance requirement).
"""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass

import numpy as np

from .backends import PoseBackend, create_backend, legacy_model_present
from .camera import CameraInfo, enumerate_cameras, open_capture, pick_best
from .provider import PoseFrame, PoseProvider

log = logging.getLogger(__name__)


@dataclass
class MediaPipeConfig:
    camera_index: int = -1          # -1 = pick the best automatically
    width: int = 1280
    height: int = 720
    target_fps: float = 30.0
    #: 0 = lite, 1 = full, 2 = heavy.  1 is the sweet spot on a GTX 1650 class machine.
    model_complexity: int = 1
    min_detection_confidence: float = 0.5
    min_tracking_confidence: float = 0.5
    smooth_landmarks: bool = True
    #: Downscale sent to the model.  Smaller = faster, less precise.
    inference_width: int = 480
    #: Enable automatic quality reduction under load.
    adaptive: bool = True
    #: Mirror the preview image (does not affect landmark maths).
    mirror_preview: bool = True
    #: Keep the last BGR frame around for the debug overlay.
    keep_preview: bool = True
    #: Backend preference: auto | legacy | tasks.
    backend: str = "auto"


class MediaPipePoseProvider(PoseProvider):
    name = "mediapipe"

    def __init__(self, config: MediaPipeConfig | None = None) -> None:
        self.config = config or MediaPipeConfig()
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._latest: PoseFrame | None = None
        self._consumed = True
        self._preview: np.ndarray | None = None
        self._error: str | None = None
        self._camera: CameraInfo | None = None
        self._t0 = 0.0
        self._infer_ms = 0.0
        self._degraded = 0
        self._reload_model = False
        self._backend_kind = "none"

    # ------------------------------------------------------------------
    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    @property
    def error(self) -> str | None:
        return self._error

    @property
    def camera(self) -> CameraInfo | None:
        return self._camera

    def preview(self) -> np.ndarray | None:
        with self._lock:
            return None if self._preview is None else self._preview.copy()

    def drop_preview(self) -> None:
        """Forget the last kept frame.

        Without this, switching the preview off leaves the final image in
        memory and every later reader gets a frozen picture served as live.
        """
        with self._lock:
            self._preview = None

    # ------------------------------------------------------------------
    def start(self) -> None:
        if self.running:
            return
        self._stop.clear()
        self._error = None
        self._t0 = time.perf_counter()
        self._thread = threading.Thread(target=self._loop, name="pose", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
        self._thread = None

    def poll(self) -> PoseFrame | None:
        with self._lock:
            if self._latest is None or self._consumed:
                return None
            self._consumed = True
            return self._latest

    def latest(self) -> PoseFrame | None:
        with self._lock:
            return self._latest

    def info(self) -> dict:
        return {
            "provider": self.name,
            "running": self.running,
            "camera": self._camera.label if self._camera else None,
            "inference_ms": round(self._infer_ms, 1),
            "backend": self._backend_kind,
            "model_complexity": self.config.model_complexity,
            "inference_width": self.config.inference_width,
            "degraded": self._degraded,
            "error": self._error,
        }

    # ------------------------------------------------------------------
    def _resolve_camera(self) -> int:
        if self.config.camera_index >= 0:
            self._camera = CameraInfo(
                index=self.config.camera_index,
                width=self.config.width,
                height=self.config.height,
                fps=self.config.target_fps,
            )
            return self.config.camera_index
        cameras = enumerate_cameras()
        best = pick_best(cameras)
        if best is None:
            raise RuntimeError("Nenhuma webcam encontrada")
        self._camera = best
        return best.index

    # ------------------------------------------------------------------
    def _loop(self) -> None:  # pragma: no cover - needs a real camera
        cap = None
        backend: PoseBackend | None = None
        try:
            import cv2

            index = self._resolve_camera()
            cap = open_capture(index, self.config.width, self.config.height, self.config.target_fps)
            backend = self._make_backend()
            self._backend_kind = backend.kind

            slow_frames = 0
            while not self._stop.is_set():
                if self._reload_model:
                    self._reload_model = False
                    backend.close()
                    backend = self._make_backend()
                    self._backend_kind = backend.kind
                grabbed_at = time.perf_counter()
                ok, bgr = cap.read()
                if not ok or bgr is None:
                    self._publish_lost(grabbed_at)
                    time.sleep(0.02)
                    continue

                h, w = bgr.shape[:2]
                target_w = max(160, int(self.config.inference_width))
                if w > target_w:
                    scale = target_w / w
                    small = cv2.resize(bgr, (target_w, int(h * scale)), interpolation=cv2.INTER_AREA)
                else:
                    small = bgr

                rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)
                t_infer = time.perf_counter()
                points, tracked, confidence = backend.process(
                    rgb, int((grabbed_at - self._t0) * 1000.0)
                )
                infer = time.perf_counter() - t_infer
                self._infer_ms = 0.85 * self._infer_ms + 0.15 * infer * 1000.0

                frame = PoseFrame(
                    timestamp=grabbed_at - self._t0,
                    points=points,
                    tracked=tracked,
                    confidence=confidence,
                    width=w,
                    height=h,
                    latency=time.perf_counter() - grabbed_at,
                )
                with self._lock:
                    self._latest = frame
                    self._consumed = False
                    if self.config.keep_preview:
                        self._preview = cv2.flip(small, 1) if self.config.mirror_preview else small

                # --- adaptive load control ---------------------------
                if self.config.adaptive:
                    budget = 1.0 / max(10.0, self.config.target_fps)
                    if infer > budget * 1.35:
                        slow_frames += 1
                    else:
                        slow_frames = max(0, slow_frames - 1)
                    if slow_frames > 20:
                        slow_frames = 0
                        self._degrade()
        except Exception as exc:
            self._error = str(exc)
            log.exception("pose thread falhou: %s", exc)
        finally:
            try:
                if backend is not None:
                    backend.close()
            except Exception:
                pass
            try:
                if cap is not None:
                    cap.release()
            except Exception:
                pass

    # ------------------------------------------------------------------
    def _make_backend(self) -> PoseBackend:
        return create_backend(
            model_complexity=self.config.model_complexity,
            smooth_landmarks=self.config.smooth_landmarks,
            min_detection_confidence=self.config.min_detection_confidence,
            min_tracking_confidence=self.config.min_tracking_confidence,
            prefer=self.config.backend,
        )

    # ------------------------------------------------------------------
    def _degrade(self) -> None:  # pragma: no cover - runtime tuning
        """Trade accuracy for latency, never the other way round.

        Resolution is reduced first because it is free; the model is only
        swapped when the lighter weights are already on disk, since the
        game must never need the network.
        """
        if self.config.inference_width > 384:
            self.config.inference_width = 384
        elif self.config.inference_width > 288:
            self.config.inference_width = 288
        elif self.config.model_complexity > 0 and legacy_model_present(0):
            self.config.model_complexity = 0
            self._reload_model = True
            log.warning("pose: reduzindo model_complexity para 0 (desempenho)")
        else:
            return
        self._degraded += 1
        log.warning("pose: modo degradado #%s (%s)", self._degraded, self.info())

    def _publish_lost(self, t: float) -> None:  # pragma: no cover
        with self._lock:
            self._latest = PoseFrame.empty(t - self._t0)
            self._consumed = False
