"""Webcam discovery and capture.

OpenCV is imported lazily so that the core game, the tests and the
headless tools never need it.
"""

from __future__ import annotations

import logging
import platform
from dataclasses import dataclass

log = logging.getLogger(__name__)

#: Resolutions we try, best first.  720p is plenty for pose estimation and
#: costs far less CPU than 1080p.
PREFERRED_RESOLUTIONS = ((1280, 720), (960, 540), (640, 480), (640, 360))


@dataclass
class CameraInfo:
    index: int
    width: int
    height: int
    fps: float
    backend: str = ""
    name: str = ""

    @property
    def label(self) -> str:
        base = self.name or f"Camera {self.index}"
        return f"{base} ({self.width}x{self.height} @ {self.fps:.0f}fps)"

    def score(self) -> float:
        """Higher is better.  Balances resolution against frame rate."""
        pixels = self.width * self.height
        # 720p60 and 1080p30 should be roughly comparable; beyond 720p the
        # extra pixels do nothing for pose accuracy, so they are discounted.
        resolution_score = min(pixels, 1280 * 720) / (1280 * 720)
        extra = max(0.0, pixels - 1280 * 720) / (1920 * 1080) * 0.15
        fps_score = min(self.fps, 60.0) / 60.0
        return resolution_score * 0.55 + fps_score * 0.45 + extra


def _backends():
    """Capture backends to try, best first.  Empty when OpenCV is missing."""
    try:
        import cv2
    except Exception:  # pragma: no cover - depends on the install
        return []

    if platform.system() == "Windows":
        # DirectShow is far quicker to open than MSMF on most webcams.
        return [("DSHOW", cv2.CAP_DSHOW), ("MSMF", cv2.CAP_MSMF), ("ANY", cv2.CAP_ANY)]
    return [("ANY", cv2.CAP_ANY)]


def enumerate_cameras(max_index: int = 6) -> list[CameraInfo]:
    """Probe camera indices and report the ones that actually deliver frames."""
    try:
        import cv2
    except Exception:
        log.warning("OpenCV nao esta disponivel; nenhuma camera detectada")
        return []

    found: list[CameraInfo] = []
    for name, backend in _backends():
        for index in range(max_index):
            if any(c.index == index for c in found):
                continue
            cap = None
            try:
                cap = cv2.VideoCapture(index, backend)
                if not cap.isOpened():
                    continue
                ok, frame = cap.read()
                if not ok or frame is None:
                    continue
                height, width = frame.shape[:2]
                fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
                if fps <= 1.0 or fps > 240.0:
                    fps = 30.0
                found.append(
                    CameraInfo(index=index, width=int(width), height=int(height), fps=float(fps), backend=name)
                )
            except Exception as exc:  # pragma: no cover - hardware dependent
                log.debug("camera %s (%s) falhou: %s", index, name, exc)
            finally:
                if cap is not None:
                    cap.release()
        if found:
            break
    return found


def pick_best(cameras: list[CameraInfo]) -> CameraInfo | None:
    if not cameras:
        return None
    return max(cameras, key=lambda c: c.score())


def open_capture(index: int, width: int = 1280, height: int = 720, fps: float = 30.0):
    """Open a capture device with the best resolution it accepts."""
    import cv2

    for name, backend in _backends():
        cap = cv2.VideoCapture(index, backend)
        if not cap.isOpened():
            cap.release()
            continue
        for w, h in ((width, height),) + PREFERRED_RESOLUTIONS:
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, w)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, h)
            cap.set(cv2.CAP_PROP_FPS, fps)
            try:
                cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)  # keep latency low
            except Exception:
                pass
            ok, frame = cap.read()
            if ok and frame is not None:
                log.info("camera %s aberta em %sx%s (%s)", index, frame.shape[1], frame.shape[0], name)
                return cap
        cap.release()
    raise RuntimeError(f"Nao foi possivel abrir a camera {index}")
