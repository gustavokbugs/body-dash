"""PoseProvider -- the boundary between the camera world and the game.

Gameplay code depends only on this module.  MediaPipe, OpenCV and the
webcam live behind it, so the whole game can run against
:class:`~bodydash.pose.fake_provider.FakePoseProvider` with no
hardware at all.
"""

from __future__ import annotations

import abc
from dataclasses import dataclass, field
from enum import IntEnum

import numpy as np


class LM(IntEnum):
    """MediaPipe Pose landmark indices (33-point topology)."""

    NOSE = 0
    LEFT_EYE_INNER = 1
    LEFT_EYE = 2
    LEFT_EYE_OUTER = 3
    RIGHT_EYE_INNER = 4
    RIGHT_EYE = 5
    RIGHT_EYE_OUTER = 6
    LEFT_EAR = 7
    RIGHT_EAR = 8
    MOUTH_LEFT = 9
    MOUTH_RIGHT = 10
    LEFT_SHOULDER = 11
    RIGHT_SHOULDER = 12
    LEFT_ELBOW = 13
    RIGHT_ELBOW = 14
    LEFT_WRIST = 15
    RIGHT_WRIST = 16
    LEFT_PINKY = 17
    RIGHT_PINKY = 18
    LEFT_INDEX = 19
    RIGHT_INDEX = 20
    LEFT_THUMB = 21
    RIGHT_THUMB = 22
    LEFT_HIP = 23
    RIGHT_HIP = 24
    LEFT_KNEE = 25
    RIGHT_KNEE = 26
    LEFT_ANKLE = 27
    RIGHT_ANKLE = 28
    LEFT_HEEL = 29
    RIGHT_HEEL = 30
    LEFT_FOOT_INDEX = 31
    RIGHT_FOOT_INDEX = 32


LANDMARK_COUNT = 33

#: Landmarks that must be visible for the frame to be considered usable.
CORE_LANDMARKS = (
    LM.LEFT_SHOULDER,
    LM.RIGHT_SHOULDER,
    LM.LEFT_HIP,
    LM.RIGHT_HIP,
)

#: Skeleton edges, used by the debug overlay.
POSE_EDGES: tuple[tuple[int, int], ...] = (
    (LM.LEFT_SHOULDER, LM.RIGHT_SHOULDER),
    (LM.LEFT_SHOULDER, LM.LEFT_ELBOW),
    (LM.LEFT_ELBOW, LM.LEFT_WRIST),
    (LM.RIGHT_SHOULDER, LM.RIGHT_ELBOW),
    (LM.RIGHT_ELBOW, LM.RIGHT_WRIST),
    (LM.LEFT_SHOULDER, LM.LEFT_HIP),
    (LM.RIGHT_SHOULDER, LM.RIGHT_HIP),
    (LM.LEFT_HIP, LM.RIGHT_HIP),
    (LM.LEFT_HIP, LM.LEFT_KNEE),
    (LM.LEFT_KNEE, LM.LEFT_ANKLE),
    (LM.LEFT_ANKLE, LM.LEFT_FOOT_INDEX),
    (LM.RIGHT_HIP, LM.RIGHT_KNEE),
    (LM.RIGHT_KNEE, LM.RIGHT_ANKLE),
    (LM.RIGHT_ANKLE, LM.RIGHT_FOOT_INDEX),
)


@dataclass
class PoseFrame:
    """One processed camera frame.

    ``points`` is a ``(33, 4)`` float array of ``[x, y, z, visibility]`` in
    normalised image coordinates: ``x`` and ``y`` in ``0..1`` with ``y``
    growing downwards, exactly like MediaPipe returns them.
    """

    timestamp: float
    points: np.ndarray
    tracked: bool = True
    confidence: float = 1.0
    width: int = 640
    height: int = 480
    #: Latency between grabbing the frame and finishing inference, seconds.
    latency: float = 0.0
    meta: dict = field(default_factory=dict)

    @staticmethod
    def empty(timestamp: float) -> "PoseFrame":
        return PoseFrame(
            timestamp=timestamp,
            points=np.zeros((LANDMARK_COUNT, 4), dtype=np.float32),
            tracked=False,
            confidence=0.0,
        )

    def xy(self, index: int) -> tuple[float, float]:
        p = self.points[int(index)]
        return float(p[0]), float(p[1])

    def visibility(self, index: int) -> float:
        return float(self.points[int(index)][3])

    def midpoint(self, a: int, b: int) -> tuple[float, float]:
        pa = self.points[int(a)]
        pb = self.points[int(b)]
        return float((pa[0] + pb[0]) * 0.5), float((pa[1] + pb[1]) * 0.5)

    def core_visibility(self) -> float:
        return float(min(self.visibility(i) for i in CORE_LANDMARKS))


class PoseProvider(abc.ABC):
    """Produces :class:`PoseFrame` objects.  Implementations must be non-blocking."""

    name: str = "abstract"

    @abc.abstractmethod
    def start(self) -> None:
        ...

    @abc.abstractmethod
    def stop(self) -> None:
        ...

    @abc.abstractmethod
    def poll(self) -> PoseFrame | None:
        """Return the newest frame, or ``None`` if nothing new is ready."""

    @property
    def running(self) -> bool:
        return False

    def preview(self):
        """Latest camera image as a BGR ``numpy`` array, or ``None``.

        Providers that have no image (or have it switched off) return
        ``None``; every consumer must cope with that.
        """
        return None

    def info(self) -> dict:
        return {"provider": self.name, "running": self.running}

    # Context-manager sugar -------------------------------------------
    def __enter__(self) -> "PoseProvider":
        self.start()
        return self

    def __exit__(self, *exc) -> None:
        self.stop()
