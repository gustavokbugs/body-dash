"""Abstract movement events.

This module is the *only* contract between the pose pipeline and the
gameplay.  ``MovementRecognizer`` produces ``MovementEvent`` objects, and
``PlayerController`` consumes them.  Gameplay code must never import
MediaPipe, OpenCV or any camera API.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class MovementType(str, Enum):
    """Abstract actions the game understands."""

    LEFT_STEP = "LEFT_STEP"
    RIGHT_STEP = "RIGHT_STEP"
    JUMP = "JUMP"
    SQUAT = "SQUAT"
    SQUAT_END = "SQUAT_END"
    RUNNING = "RUNNING"
    IDLE = "IDLE"
    TRACKING_LOST = "TRACKING_LOST"
    TRACKING_RECOVERED = "TRACKING_RECOVERED"
    STEP = "STEP"  # a single foot strike, used for the step counter


@dataclass(frozen=True)
class MovementEvent:
    """A discrete action detected from the body (or the keyboard fallback)."""

    type: MovementType
    #: Monotonic timestamp (seconds) of the frame that produced the event.
    timestamp: float = 0.0
    #: 0..1 detector confidence.
    confidence: float = 1.0
    #: Free-form extra data (intensity, cadence, source, ...).
    data: dict = field(default_factory=dict)

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return f"<{self.type.value} t={self.timestamp:.3f} c={self.confidence:.2f}>"


class GameEvent(str, Enum):
    """Gameplay level notifications, used by HUD / audio / metrics."""

    LANE_CHANGED = "LANE_CHANGED"
    JUMPED = "JUMPED"
    CROUCHED = "CROUCHED"
    OBSTACLE_HIT = "OBSTACLE_HIT"
    OBSTACLE_DODGED = "OBSTACLE_DODGED"
    LIFE_LOST = "LIFE_LOST"
    GAME_OVER = "GAME_OVER"
    LEVEL_COMPLETE = "LEVEL_COMPLETE"
    COMBO_UP = "COMBO_UP"
    COMBO_LOST = "COMBO_LOST"
    TRACKING_LOST = "TRACKING_LOST"
    TRACKING_RECOVERED = "TRACKING_RECOVERED"
    TUTORIAL_STEP = "TUTORIAL_STEP"
    TUTORIAL_DONE = "TUTORIAL_DONE"
