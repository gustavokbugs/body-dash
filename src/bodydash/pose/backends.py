"""MediaPipe backend abstraction.

MediaPipe changed its Python API: the ``mediapipe.solutions.pose`` module
was removed in the 0.10.30+ line in favour of the Tasks API, which needs
an external ``.task`` model file.  The game supports both:

* **legacy** (``mediapipe.solutions.pose``) -- preferred, because the
  ``pose_landmark_full.tflite`` weights ship inside the wheel, so the game
  works with zero network access, exactly as the PRD requires;
* **tasks** (``mediapipe.tasks.python.vision.PoseLandmarker``) -- used when
  only the new API is available; needs ``assets/models/*.task``, which
  ``scripts/fetch_model.py`` downloads once at install time.

Whichever backend is active, the output is always a ``(33, 4)`` array.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path

import numpy as np

from .provider import LANDMARK_COUNT

log = logging.getLogger(__name__)

#: Where a Tasks-API model is looked up, in order.
MODEL_DIRS = (
    Path(__file__).resolve().parent.parent / "assets" / "models",
    Path.cwd() / "assets" / "models",
)
MODEL_NAMES = {
    0: "pose_landmarker_lite.task",
    1: "pose_landmarker_full.task",
    2: "pose_landmarker_heavy.task",
}


class BackendUnavailable(RuntimeError):
    pass


def find_task_model(complexity: int = 1) -> Path | None:
    order = [complexity] + [c for c in (1, 0, 2) if c != complexity]
    for c in order:
        for directory in MODEL_DIRS:
            candidate = directory / MODEL_NAMES[c]
            if candidate.is_file():
                return candidate
    return None


def legacy_available() -> bool:
    try:
        import mediapipe as mp
    except Exception:
        return False
    return hasattr(mp, "solutions") and hasattr(mp.solutions, "pose")


def tasks_available() -> bool:
    try:
        import mediapipe.tasks.python.vision  # noqa: F401
    except Exception:
        return False
    return True


def legacy_model_present(complexity: int) -> bool:
    """True when the tflite weights for ``complexity`` are already on disk.

    MediaPipe downloads the *lite* and *heavy* pose models on first use;
    only *full* ships in the wheel.  The game refuses to switch to a model
    it would have to fetch from the internet.
    """
    try:
        import mediapipe as mp
    except Exception:
        return False
    base = Path(os.path.dirname(mp.__file__)) / "modules" / "pose_landmark"
    names = {0: "pose_landmark_lite.tflite", 1: "pose_landmark_full.tflite", 2: "pose_landmark_heavy.tflite"}
    return (base / names.get(complexity, "")).is_file()


class PoseBackend:
    """Common interface: ``process(rgb) -> (points, tracked, confidence)``."""

    kind = "none"

    def process(self, rgb: np.ndarray, timestamp_ms: int) -> tuple[np.ndarray, bool, float]:
        raise NotImplementedError

    def close(self) -> None:
        pass


class LegacyBackend(PoseBackend):
    kind = "legacy"

    def __init__(
        self,
        model_complexity: int = 1,
        smooth_landmarks: bool = True,
        min_detection_confidence: float = 0.5,
        min_tracking_confidence: float = 0.5,
    ) -> None:
        import mediapipe as mp

        if not legacy_model_present(model_complexity):
            log.warning(
                "modelo de complexidade %s nao esta local; usando 1 (full, embutido)",
                model_complexity,
            )
            model_complexity = 1
        self.model_complexity = model_complexity
        self._pose = mp.solutions.pose.Pose(
            model_complexity=model_complexity,
            smooth_landmarks=smooth_landmarks,
            min_detection_confidence=min_detection_confidence,
            min_tracking_confidence=min_tracking_confidence,
        )

    def process(self, rgb: np.ndarray, timestamp_ms: int) -> tuple[np.ndarray, bool, float]:
        result = self._pose.process(rgb)
        points = np.zeros((LANDMARK_COUNT, 4), dtype=np.float32)
        if result.pose_landmarks is None:
            return points, False, 0.0
        for i, lm in enumerate(result.pose_landmarks.landmark[:LANDMARK_COUNT]):
            points[i] = (lm.x, lm.y, lm.z, lm.visibility)
        return points, True, float(np.mean(points[:, 3]))

    def close(self) -> None:
        try:
            self._pose.close()
        except Exception:
            pass


class TasksBackend(PoseBackend):
    kind = "tasks"

    def __init__(
        self,
        model_complexity: int = 1,
        min_detection_confidence: float = 0.5,
        min_tracking_confidence: float = 0.5,
    ) -> None:
        from mediapipe.tasks.python import BaseOptions
        from mediapipe.tasks.python.vision import (
            PoseLandmarker,
            PoseLandmarkerOptions,
            RunningMode,
        )

        model = find_task_model(model_complexity)
        if model is None:
            raise BackendUnavailable(
                "Modelo .task nao encontrado. Rode scripts/fetch_model.py uma vez "
                "com internet, ou instale mediapipe<0.10.30."
            )
        self.model_path = model
        options = PoseLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=str(model)),
            running_mode=RunningMode.VIDEO,
            num_poses=1,
            min_pose_detection_confidence=min_detection_confidence,
            min_tracking_confidence=min_tracking_confidence,
        )
        self._landmarker = PoseLandmarker.create_from_options(options)

    def process(self, rgb: np.ndarray, timestamp_ms: int) -> tuple[np.ndarray, bool, float]:
        import mediapipe as mp

        image = mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb))
        result = self._landmarker.detect_for_video(image, int(timestamp_ms))
        points = np.zeros((LANDMARK_COUNT, 4), dtype=np.float32)
        if not result.pose_landmarks:
            return points, False, 0.0
        for i, lm in enumerate(result.pose_landmarks[0][:LANDMARK_COUNT]):
            visibility = getattr(lm, "visibility", 1.0)
            points[i] = (lm.x, lm.y, lm.z, visibility)
        return points, True, float(np.mean(points[:, 3]))

    def close(self) -> None:
        try:
            self._landmarker.close()
        except Exception:
            pass


def create_backend(
    model_complexity: int = 1,
    smooth_landmarks: bool = True,
    min_detection_confidence: float = 0.5,
    min_tracking_confidence: float = 0.5,
    prefer: str = "auto",
) -> PoseBackend:
    """Build the best available backend.

    ``prefer`` may be ``auto``, ``legacy`` or ``tasks``.
    """
    order: list[str]
    if prefer == "legacy":
        order = ["legacy", "tasks"]
    elif prefer == "tasks":
        order = ["tasks", "legacy"]
    else:
        order = ["legacy", "tasks"]

    errors = []
    for kind in order:
        try:
            if kind == "legacy" and legacy_available():
                return LegacyBackend(
                    model_complexity, smooth_landmarks, min_detection_confidence, min_tracking_confidence
                )
            if kind == "tasks" and tasks_available():
                return TasksBackend(model_complexity, min_detection_confidence, min_tracking_confidence)
        except Exception as exc:
            errors.append(f"{kind}: {exc}")
    raise BackendUnavailable(
        "Nenhum backend do MediaPipe disponivel. " + " | ".join(errors)
        if errors
        else "MediaPipe nao esta instalado."
    )
