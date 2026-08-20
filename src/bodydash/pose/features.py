"""Body features derived from raw landmarks.

Keeping this separate from the recogniser means calibration and the
recogniser share exactly the same definitions, and both can be unit tested
against synthetic skeletons.
"""

from __future__ import annotations

from dataclasses import dataclass

from .provider import LM, PoseFrame


@dataclass(frozen=True)
class PoseFeatures:
    timestamp: float
    hip_x: float
    hip_y: float
    shoulder_x: float
    shoulder_y: float
    #: Mid-point between shoulders and hips -- the body's vertical anchor.
    body_y: float
    ankle_y: float
    ankle_left_y: float
    ankle_right_y: float
    knee_left_y: float
    knee_right_y: float
    shoulder_width: float
    #: Vertical shoulder-to-hip distance.
    torso: float
    #: Vertical shoulder-to-ankle distance ("how tall the player looks").
    stature: float
    visibility: float

    def knee_lift_left(self, reference_knee_y: float) -> float:
        """How far the left knee is raised above its neutral height.

        0.0 while standing, ~0.8 when the knee reaches hip height.
        """
        return (reference_knee_y - self.knee_left_y) / max(1e-6, self.torso)

    def knee_lift_right(self, reference_knee_y: float) -> float:
        return (reference_knee_y - self.knee_right_y) / max(1e-6, self.torso)


def extract_features(frame: PoseFrame) -> PoseFeatures | None:
    """Compute :class:`PoseFeatures`, or ``None`` if the frame is unusable."""
    if not frame.tracked:
        return None

    sx, sy = frame.midpoint(LM.LEFT_SHOULDER, LM.RIGHT_SHOULDER)
    hx, hy = frame.midpoint(LM.LEFT_HIP, LM.RIGHT_HIP)

    lsx, _ = frame.xy(LM.LEFT_SHOULDER)
    rsx, _ = frame.xy(LM.RIGHT_SHOULDER)
    shoulder_width = abs(lsx - rsx)
    if shoulder_width < 1e-4:
        return None

    # Ankles are the least reliable landmarks; fall back to the knees plus
    # an anatomical offset when they are not visible.
    la_vis = frame.visibility(LM.LEFT_ANKLE)
    ra_vis = frame.visibility(LM.RIGHT_ANKLE)
    _, lay = frame.xy(LM.LEFT_ANKLE)
    _, ray = frame.xy(LM.RIGHT_ANKLE)
    _, lky = frame.xy(LM.LEFT_KNEE)
    _, rky = frame.xy(LM.RIGHT_KNEE)

    if max(la_vis, ra_vis) >= 0.4:
        ankle_left_y, ankle_right_y = lay, ray
        ankle_y = (lay + ray) * 0.5
    else:
        knee_mid = (lky + rky) * 0.5
        ankle_y = knee_mid + (knee_mid - hy)  # mirror hip->knee below the knee
        ankle_left_y = lky + (lky - hy)
        ankle_right_y = rky + (rky - hy)

    torso = abs(hy - sy)
    if torso < 1e-4:
        return None
    stature = abs(ankle_y - sy)
    if stature < 1e-4:
        return None

    visibility = min(
        frame.visibility(LM.LEFT_SHOULDER),
        frame.visibility(LM.RIGHT_SHOULDER),
        frame.visibility(LM.LEFT_HIP),
        frame.visibility(LM.RIGHT_HIP),
    )

    return PoseFeatures(
        timestamp=frame.timestamp,
        hip_x=hx,
        hip_y=hy,
        shoulder_x=sx,
        shoulder_y=sy,
        body_y=(sy + hy) * 0.5,
        ankle_y=ankle_y,
        ankle_left_y=ankle_left_y,
        ankle_right_y=ankle_right_y,
        knee_left_y=lky,
        knee_right_y=rky,
        shoulder_width=shoulder_width,
        torso=torso,
        stature=stature,
        visibility=visibility,
    )
