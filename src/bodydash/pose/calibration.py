"""Per-user calibration.

Everything the recogniser needs is expressed relative to the player's own
body, so people of different heights, distances from the camera and camera
angles all get comparable thresholds.

Two flows are supported:

``quick``
    Only the neutral stance is measured (a couple of seconds).  Thresholds
    fall back to body-relative defaults.  This is what a brand new profile
    gets before the menu.

``full``
    Neutral + one sample of each movement.  Thresholds are set at a
    fraction of the amplitude the player actually produced.
"""

from __future__ import annotations

import statistics
from dataclasses import asdict, dataclass, field
from enum import Enum

from .features import PoseFeatures, extract_features
from .provider import PoseFrame


@dataclass
class Calibration:
    """Body reference + movement thresholds."""

    # --- neutral stance reference ------------------------------------
    center_x: float = 0.5
    hip_y: float = 0.62
    shoulder_y: float = 0.38
    body_y: float = 0.50
    ankle_y: float = 0.95
    knee_y: float = 0.78
    shoulder_width: float = 0.22
    torso: float = 0.24
    stature: float = 0.57

    # --- thresholds (all body-relative, dimensionless) ---------------
    step_threshold: float = 0.55       # lateral offset / shoulder width
    step_release: float = 0.30         # hysteresis, must come back inside
    jump_threshold: float = 0.13       # upward hip travel / torso
    jump_velocity: float = 0.45        # torso-lengths per second, upward
    squat_threshold: float = 0.30      # downward body travel / torso
    squat_release: float = 0.18
    knee_lift_threshold: float = 0.30  # knee lift / torso, for running

    # --- quality ------------------------------------------------------
    min_visibility: float = 0.55
    quality: float = 0.0
    mode: str = "quick"
    samples: int = 0

    def as_dict(self) -> dict:
        return asdict(self)

    @staticmethod
    def from_dict(data: dict) -> "Calibration":
        known = {f for f in Calibration().as_dict()}
        return Calibration(**{k: v for k, v in data.items() if k in known})

    def is_valid(self) -> bool:
        return self.samples > 0 and self.shoulder_width > 0.01 and self.torso > 0.01


class CalibStage(str, Enum):
    NEUTRAL = "NEUTRAL"
    STEP_LEFT = "STEP_LEFT"
    STEP_RIGHT = "STEP_RIGHT"
    JUMP = "JUMP"
    SQUAT = "SQUAT"
    DONE = "DONE"


STAGE_PROMPTS: dict[CalibStage, str] = {
    CalibStage.NEUTRAL: "Fique de pé, parado, com o corpo inteiro visível.",
    CalibStage.STEP_LEFT: "Dê um passo lateral para a ESQUERDA e volte.",
    CalibStage.STEP_RIGHT: "Dê um passo lateral para a DIREITA e volte.",
    CalibStage.JUMP: "Dê um SALTO.",
    CalibStage.SQUAT: "AGACHE e volte a ficar de pé.",
    CalibStage.DONE: "Calibração concluída.",
}

QUICK_STAGES = (CalibStage.NEUTRAL,)
FULL_STAGES = (
    CalibStage.NEUTRAL,
    CalibStage.STEP_LEFT,
    CalibStage.STEP_RIGHT,
    CalibStage.JUMP,
    CalibStage.SQUAT,
)

#: Seconds spent collecting each stage.
STAGE_SECONDS: dict[CalibStage, float] = {
    CalibStage.NEUTRAL: 2.2,
    CalibStage.STEP_LEFT: 3.0,
    CalibStage.STEP_RIGHT: 3.0,
    CalibStage.JUMP: 3.0,
    CalibStage.SQUAT: 3.0,
}


@dataclass
class CalibrationSession:
    """Drives the calibration UI and produces a :class:`Calibration`."""

    mode: str = "quick"
    stages: tuple[CalibStage, ...] = field(default=QUICK_STAGES)
    index: int = 0
    started_at: float | None = None
    _buffers: dict[CalibStage, list[PoseFeatures]] = field(default_factory=dict)
    _rejected: int = 0
    result: Calibration | None = None

    @staticmethod
    def create(mode: str = "quick") -> "CalibrationSession":
        stages = FULL_STAGES if mode == "full" else QUICK_STAGES
        return CalibrationSession(mode=mode, stages=stages)

    # ------------------------------------------------------------------
    @property
    def stage(self) -> CalibStage:
        if self.index >= len(self.stages):
            return CalibStage.DONE
        return self.stages[self.index]

    @property
    def prompt(self) -> str:
        return STAGE_PROMPTS[self.stage]

    @property
    def done(self) -> bool:
        return self.stage is CalibStage.DONE

    def progress(self, now: float) -> float:
        if self.done:
            return 1.0
        if self.started_at is None:
            return 0.0
        total = STAGE_SECONDS[self.stage]
        return max(0.0, min(1.0, (now - self.started_at) / total))

    # ------------------------------------------------------------------
    def feed(self, frame: PoseFrame) -> None:
        """Consume one camera frame."""
        if self.done:
            return
        if self.started_at is None:
            self.started_at = frame.timestamp

        if not frame.tracked or frame.core_visibility() < 0.4:
            self._rejected += 1
        else:
            features = extract_features(frame)
            if features is not None:
                self._buffers.setdefault(self.stage, []).append(features)

        if frame.timestamp - self.started_at >= STAGE_SECONDS[self.stage]:
            self._next_stage()

    def _next_stage(self) -> None:
        self.index += 1
        self.started_at = None
        if self.done:
            self.result = self._compute()

    def skip_stage(self) -> None:
        self._next_stage()

    # ------------------------------------------------------------------
    def _compute(self) -> Calibration:
        neutral = self._buffers.get(CalibStage.NEUTRAL, [])
        calib = Calibration(mode=self.mode)
        if not neutral:
            calib.samples = 0
            calib.quality = 0.0
            return calib

        med = lambda vals: statistics.median(vals) if vals else 0.0  # noqa: E731
        calib.center_x = med([f.hip_x for f in neutral])
        calib.hip_y = med([f.hip_y for f in neutral])
        calib.shoulder_y = med([f.shoulder_y for f in neutral])
        calib.body_y = med([f.body_y for f in neutral])
        calib.ankle_y = med([f.ankle_y for f in neutral])
        calib.knee_y = med([(f.knee_left_y + f.knee_right_y) * 0.5 for f in neutral])
        calib.shoulder_width = max(0.04, med([f.shoulder_width for f in neutral]))
        calib.torso = max(0.04, med([f.torso for f in neutral]))
        calib.stature = max(0.08, med([f.stature for f in neutral]))
        calib.samples = len(neutral)

        # Stability of the neutral stance drives the quality score.
        try:
            jitter = statistics.pstdev([f.hip_x for f in neutral]) / calib.shoulder_width
        except statistics.StatisticsError:
            jitter = 0.0
        visibility = med([f.visibility for f in neutral])
        calib.quality = max(0.0, min(1.0, visibility * (1.0 - min(1.0, jitter * 6.0))))

        # --- amplitude derived thresholds (full mode only) ------------
        left = self._buffers.get(CalibStage.STEP_LEFT, [])
        right = self._buffers.get(CalibStage.STEP_RIGHT, [])
        amps = []
        if left:
            amps.append(max(abs(f.hip_x - calib.center_x) for f in left))
        if right:
            amps.append(max(abs(f.hip_x - calib.center_x) for f in right))
        if amps:
            amp = sum(amps) / len(amps) / calib.shoulder_width
            if amp > 0.25:
                calib.step_threshold = max(0.30, min(0.95, amp * 0.55))
                calib.step_release = calib.step_threshold * 0.55

        jump = self._buffers.get(CalibStage.JUMP, [])
        if jump:
            rise = max(0.0, calib.hip_y - min(f.hip_y for f in jump)) / calib.torso
            if rise > 0.06:
                calib.jump_threshold = max(0.06, min(0.45, rise * 0.5))

        squat = self._buffers.get(CalibStage.SQUAT, [])
        if squat:
            depth = (max(f.body_y for f in squat) - calib.body_y) / calib.torso
            if depth > 0.10:
                calib.squat_threshold = max(0.12, min(0.80, depth * 0.5))
                calib.squat_release = calib.squat_threshold * 0.6

        return calib


def default_calibration_from_frame(frame: PoseFrame) -> Calibration | None:
    """Single-frame calibration -- used as an emergency fallback."""
    features = extract_features(frame)
    if features is None:
        return None
    calib = Calibration(mode="fallback", samples=1, quality=0.3)
    calib.center_x = features.hip_x
    calib.hip_y = features.hip_y
    calib.shoulder_y = features.shoulder_y
    calib.body_y = features.body_y
    calib.ankle_y = features.ankle_y
    calib.knee_y = (features.knee_left_y + features.knee_right_y) * 0.5
    calib.shoulder_width = max(0.04, features.shoulder_width)
    calib.torso = max(0.04, features.torso)
    calib.stature = max(0.08, features.stature)
    return calib
