"""Synthetic skeleton generator.

Produces MediaPipe-shaped landmark arrays for a virtual person, so the
whole pose pipeline (features -> calibration -> recogniser) can be tested
without a camera, and so the game can be played from a script in CI.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .provider import LANDMARK_COUNT, LM, PoseFrame

# Neutral standing pose, normalised image coordinates (y grows downwards).
NEUTRAL = {
    "head_y": 0.13,
    "shoulder_y": 0.30,
    "hip_y": 0.55,
    "knee_y": 0.75,
    "ankle_y": 0.93,
    "center_x": 0.50,
    "shoulder_half": 0.090,
    "hip_half": 0.060,
    "foot_half": 0.055,
}

#: How far (in normalised x) a full lateral step moves the body.
STEP_AMPLITUDE = 0.130
#: Vertical translation at the apex of a jump.
JUMP_AMPLITUDE = 0.075
#: How much the shoulders drop at the bottom of a crouch.
CROUCH_AMPLITUDE = 0.135


@dataclass
class BodyPose:
    """Abstract description of what the virtual person is doing."""

    lateral: float = 0.0       # -1 (their right) .. +1 (their left)
    lift: float = 0.0          # 0..1 jump progress (whole body rises)
    crouch: float = 0.0        # 0..1 crouch amount
    knee_left: float = 0.0     # 0..1 knee raise
    knee_right: float = 0.0
    visibility: float = 0.98
    noise: float = 0.0


def build_landmarks(pose: BodyPose, rng: np.random.Generator | None = None) -> np.ndarray:
    """Return a ``(33, 4)`` landmark array for ``pose``."""
    n = NEUTRAL
    pts = np.zeros((LANDMARK_COUNT, 4), dtype=np.float32)

    dx = pose.lateral * STEP_AMPLITUDE
    dy = -pose.lift * JUMP_AMPLITUDE           # up is negative y
    crouch = pose.crouch * CROUCH_AMPLITUDE

    cx = n["center_x"] + dx
    shoulder_y = n["shoulder_y"] + dy + crouch * 0.92
    hip_y = n["hip_y"] + dy + crouch
    knee_y = n["knee_y"] + dy + crouch * 0.18
    ankle_y = n["ankle_y"] + dy
    head_y = n["head_y"] + dy + crouch * 0.88

    def put(idx: int, x: float, y: float, vis: float | None = None) -> None:
        pts[int(idx)] = (x, y, 0.0, pose.visibility if vis is None else vis)

    # head
    put(LM.NOSE, cx, head_y)
    for idx in (LM.LEFT_EYE_INNER, LM.LEFT_EYE, LM.LEFT_EYE_OUTER):
        put(idx, cx + 0.02, head_y - 0.01)
    for idx in (LM.RIGHT_EYE_INNER, LM.RIGHT_EYE, LM.RIGHT_EYE_OUTER):
        put(idx, cx - 0.02, head_y - 0.01)
    put(LM.LEFT_EAR, cx + 0.035, head_y)
    put(LM.RIGHT_EAR, cx - 0.035, head_y)
    put(LM.MOUTH_LEFT, cx + 0.015, head_y + 0.03)
    put(LM.MOUTH_RIGHT, cx - 0.015, head_y + 0.03)

    # torso
    put(LM.LEFT_SHOULDER, cx + n["shoulder_half"], shoulder_y)
    put(LM.RIGHT_SHOULDER, cx - n["shoulder_half"], shoulder_y)
    put(LM.LEFT_HIP, cx + n["hip_half"], hip_y)
    put(LM.RIGHT_HIP, cx - n["hip_half"], hip_y)

    # arms (bent, roughly at the sides -- not used by the recogniser)
    elbow_y = shoulder_y + 0.11
    wrist_y = shoulder_y + 0.20
    put(LM.LEFT_ELBOW, cx + n["shoulder_half"] + 0.02, elbow_y)
    put(LM.RIGHT_ELBOW, cx - n["shoulder_half"] - 0.02, elbow_y)
    put(LM.LEFT_WRIST, cx + n["shoulder_half"] + 0.03, wrist_y)
    put(LM.RIGHT_WRIST, cx - n["shoulder_half"] - 0.03, wrist_y)
    for idx in (LM.LEFT_PINKY, LM.LEFT_INDEX, LM.LEFT_THUMB):
        put(idx, cx + n["shoulder_half"] + 0.035, wrist_y + 0.02)
    for idx in (LM.RIGHT_PINKY, LM.RIGHT_INDEX, LM.RIGHT_THUMB):
        put(idx, cx - n["shoulder_half"] - 0.035, wrist_y + 0.02)

    # legs: a raised knee pulls both the knee and the ankle upwards
    leg_span = n["ankle_y"] - n["knee_y"]
    kl = pose.knee_left * (n["knee_y"] - hip_y) * 0.85
    kr = pose.knee_right * (n["knee_y"] - hip_y) * 0.85
    lky = knee_y - kl
    rky = knee_y - kr
    put(LM.LEFT_KNEE, cx + n["hip_half"], lky)
    put(LM.RIGHT_KNEE, cx - n["hip_half"], rky)

    lay = lky + leg_span * (1.0 - pose.knee_left * 0.55) + pose.crouch * 0.0
    ray = rky + leg_span * (1.0 - pose.knee_right * 0.55)
    lay = min(lay, ankle_y) if pose.knee_left > 0 else ankle_y
    ray = min(ray, ankle_y) if pose.knee_right > 0 else ankle_y
    put(LM.LEFT_ANKLE, cx + n["hip_half"], lay)
    put(LM.RIGHT_ANKLE, cx - n["hip_half"], ray)
    put(LM.LEFT_HEEL, cx + n["hip_half"] - 0.01, lay + 0.012)
    put(LM.RIGHT_HEEL, cx - n["hip_half"] + 0.01, ray + 0.012)
    put(LM.LEFT_FOOT_INDEX, cx + n["hip_half"] + n["foot_half"], lay + 0.018)
    put(LM.RIGHT_FOOT_INDEX, cx - n["hip_half"] - n["foot_half"], ray + 0.018)

    if pose.noise > 0.0:
        gen = rng or np.random.default_rng(0)
        pts[:, :2] += gen.normal(0.0, pose.noise, size=(LANDMARK_COUNT, 2)).astype(np.float32)

    return pts


def make_frame(
    pose: BodyPose,
    timestamp: float,
    tracked: bool = True,
    rng: np.random.Generator | None = None,
) -> PoseFrame:
    if not tracked:
        return PoseFrame.empty(timestamp)
    return PoseFrame(
        timestamp=timestamp,
        points=build_landmarks(pose, rng),
        tracked=True,
        confidence=pose.visibility,
        latency=0.012,
    )


# --------------------------------------------------------------------------
# Action scripting
# --------------------------------------------------------------------------
@dataclass
class Action:
    """A scripted movement, played back over a fixed duration."""

    kind: str  # idle | left | right | jump | squat | run | lost
    start: float
    duration: float = 0.45
    #: For ``run``: steps per minute.
    cadence: float = 150.0
    #: For ``squat``: how long the player stays down.
    hold: float = 0.0

    @property
    def end(self) -> float:
        return self.start + self.duration + self.hold


def pose_at(actions: list[Action], t: float, rng: np.random.Generator | None = None) -> tuple[BodyPose, bool]:
    """Blend all active actions into a single :class:`BodyPose`."""
    pose = BodyPose()
    tracked = True
    for action in actions:
        if not (action.start <= t <= action.end):
            continue
        local = t - action.start
        if action.kind == "lost":
            tracked = False
        elif action.kind in ("left", "right"):
            k = math.sin(math.pi * min(1.0, local / action.duration))
            sign = 1.0 if action.kind == "left" else -1.0
            pose.lateral += sign * k
        elif action.kind == "jump":
            k = math.sin(math.pi * min(1.0, local / action.duration))
            pose.lift = max(pose.lift, k)
            pose.knee_left = max(pose.knee_left, k * 0.35)
            pose.knee_right = max(pose.knee_right, k * 0.35)
        elif action.kind == "squat":
            ramp = 0.18
            if local < ramp:
                k = local / ramp
            elif local < action.duration + action.hold - ramp:
                k = 1.0
            else:
                k = max(0.0, (action.duration + action.hold - local) / ramp)
            pose.crouch = max(pose.crouch, min(1.0, k))
        elif action.kind == "run":
            phase = local * (action.cadence / 60.0) * math.pi
            pose.knee_left = max(pose.knee_left, max(0.0, math.sin(phase)))
            pose.knee_right = max(pose.knee_right, max(0.0, math.sin(phase + math.pi)))
    pose.lateral = max(-1.0, min(1.0, pose.lateral))
    return pose, tracked
