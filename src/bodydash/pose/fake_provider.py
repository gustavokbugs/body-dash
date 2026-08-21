"""FakePoseProvider -- a camera-free PoseProvider for tests and demos.

Two flavours:

``FakePoseProvider``
    Replays a list of :class:`~bodydash.pose.synthetic.Action` at a
    fixed frame rate.  Deterministic, so tests are reproducible.

``ManualPoseProvider``
    Driven frame by frame from code, useful for property-style tests.
"""

from __future__ import annotations

import time

import numpy as np

from .provider import POSE_EDGES, PoseFrame, PoseProvider
from .synthetic import Action, BodyPose, make_frame, pose_at

#: Size of the synthetic camera image produced by :meth:`preview`.
PREVIEW_SIZE = (320, 240)  # (width, height)


def _line(image, x0: int, y0: int, x1: int, y1: int, color) -> None:
    """Tiny integer line rasteriser (Bresenham), to avoid needing OpenCV."""
    height, width = image.shape[:2]
    dx = abs(x1 - x0)
    dy = -abs(y1 - y0)
    sx = 1 if x0 < x1 else -1
    sy = 1 if y0 < y1 else -1
    err = dx + dy
    for _ in range(4096):
        if 0 <= x0 < width and 0 <= y0 < height:
            image[y0, x0] = color
        if x0 == x1 and y0 == y1:
            return
        e2 = 2 * err
        if e2 >= dy:
            err += dy
            x0 += sx
        if e2 <= dx:
            err += dx
            y0 += sy


def render_preview(frame: PoseFrame, size=PREVIEW_SIZE) -> np.ndarray:
    """Draw a synthetic 'camera image' for a pose frame.

    Lets the preview widget, the camera chooser and the calibration screen
    be exercised end to end without a webcam.
    """
    width, height = size
    image = np.zeros((height, width, 3), dtype=np.uint8)
    # a soft vertical gradient so the picture is obviously an image
    ramp = np.linspace(38, 16, height, dtype=np.uint8)
    image[:, :, 0] = ramp[:, None]
    image[:, :, 1] = (ramp * 0.85).astype(np.uint8)[:, None]
    image[:, :, 2] = (ramp * 0.7).astype(np.uint8)[:, None]
    if not frame.tracked:
        return image

    def to_px(index):
        x, y = frame.xy(index)
        return int(x * width), int(y * height)

    for a, b in POSE_EDGES:
        ax, ay = to_px(a)
        bx, by = to_px(b)
        _line(image, ax, ay, bx, by, (235, 210, 120))  # BGR: light blue-ish
    for index in range(frame.points.shape[0]):
        if frame.visibility(index) < 0.3:
            continue
        x, y = to_px(index)
        # Landmarks routinely leave the frame; clamping only the low end
        # turns a 3x3 dot into a negative slice that paints half the image.
        x0, x1 = max(0, x - 1), min(width, x + 2)
        y0, y1 = max(0, y - 1), min(height, y + 2)
        if x0 >= x1 or y0 >= y1:
            continue
        image[y0:y1, x0:x1] = (90, 220, 255)
    return image


class FakePoseProvider(PoseProvider):
    name = "fake"

    def __init__(
        self,
        actions: list[Action] | None = None,
        fps: float = 30.0,
        noise: float = 0.0,
        seed: int = 0,
        realtime: bool = False,
    ) -> None:
        self.actions = actions or []
        self.fps = fps
        self.noise = noise
        self.rng = np.random.default_rng(seed)
        self.realtime = realtime
        self._t = 0.0
        self._running = False
        self._wall0 = 0.0
        self._next_t = 0.0

    # ------------------------------------------------------------------
    def start(self) -> None:
        self._running = True
        self._t = 0.0
        self._next_t = 0.0
        self._wall0 = time.perf_counter()

    def stop(self) -> None:
        self._running = False

    @property
    def running(self) -> bool:
        return self._running

    # ------------------------------------------------------------------
    def poll(self) -> PoseFrame | None:
        if not self._running:
            return None
        if self.realtime:
            # Behave like a real camera: deliver at most ``fps`` frames per
            # second of wall time and return None in between.
            now = time.perf_counter() - self._wall0
            if now < self._next_t:
                return None
            self._next_t = max(now, self._next_t + 1.0 / self.fps)
            self._t = now
            return self.frame_at(now)
        frame = self.frame_at(self._t)
        self._t += 1.0 / self.fps
        return frame

    # ------------------------------------------------------------------
    def frame_at(self, t: float) -> PoseFrame:
        pose, tracked = pose_at(self.actions, t, self.rng)
        pose.noise = self.noise
        return make_frame(pose, t, tracked=tracked, rng=self.rng)

    def advance_to(self, t: float) -> PoseFrame:
        self._t = t
        return self.frame_at(t)

    def preview(self) -> np.ndarray | None:
        if not self._running:
            return None
        return render_preview(self.frame_at(self._t))

    def info(self) -> dict:
        return {"provider": self.name, "running": self._running, "actions": len(self.actions)}


class ManualPoseProvider(PoseProvider):
    """Provider whose pose is set explicitly by the caller."""

    name = "manual"

    def __init__(self, fps: float = 30.0) -> None:
        self.pose = BodyPose()
        self.tracked = True
        self.fps = fps
        self._t = 0.0
        self._running = False

    def start(self) -> None:
        self._running = True

    def stop(self) -> None:
        self._running = False

    @property
    def running(self) -> bool:
        return self._running

    def set(self, pose: BodyPose, tracked: bool = True) -> None:
        self.pose = pose
        self.tracked = tracked

    def poll(self) -> PoseFrame | None:
        if not self._running:
            return None
        frame = make_frame(self.pose, self._t, tracked=self.tracked)
        self._t += 1.0 / self.fps
        return frame

    def preview(self) -> np.ndarray | None:
        if not self._running:
            return None
        return render_preview(make_frame(self.pose, self._t, tracked=self.tracked))

    def step(self, dt: float | None = None) -> PoseFrame:
        self._t += dt if dt is not None else 1.0 / self.fps
        return make_frame(self.pose, self._t, tracked=self.tracked)
