"""MovementRecognizer -- landmarks in, abstract movement events out.

Design notes
------------
* Everything is normalised by the player's own body (shoulder width and
  torso length), so distance to the camera does not change the feel.
* 1-Euro smoothing keeps the latency low while removing landmark jitter.
* Every discrete action has hysteresis *and* a debounce window, which is
  what stops a single noisy step from firing three lane changes.
* Baselines drift slowly towards the player's resting posture, so people
  who wander around the room during a long session stay calibrated
  (adaptive thresholds).
"""

from __future__ import annotations

from dataclasses import dataclass

from ..core.events import MovementEvent, MovementType
from .calibration import Calibration
from .features import PoseFeatures, extract_features
from .filters import Derivative, OneEuroFilter, RunningStats
from .provider import PoseFrame


@dataclass
class RecognizerConfig:
    #: Set True when the camera image is already mirrored (selfie view).
    invert_lateral: bool = False
    lateral_debounce: float = 0.20
    jump_debounce: float = 0.55
    squat_debounce: float = 0.35
    #: Seconds without a usable frame before TRACKING_LOST is emitted.
    lost_grace: float = 0.35
    #: Seconds of good frames required before TRACKING_RECOVERED.
    recover_grace: float = 0.25
    #: Enable knee-lift running detection (experimental locomotion).
    detect_running: bool = True
    #: Slowly re-centre the neutral baseline (adaptive thresholds).
    adaptive_baseline: bool = True
    baseline_rate: float = 0.06


@dataclass
class RecognizerDebug:
    offset: float = 0.0
    zone: int = 0
    hip_rise: float = 0.0
    hip_velocity: float = 0.0
    squat_depth: float = 0.0
    knee_left: float = 0.0
    knee_right: float = 0.0
    cadence: float = 0.0
    tracked: bool = False
    visibility: float = 0.0
    fps: float = 0.0
    latency_ms: float = 0.0
    center_x: float = 0.5
    last_event: str = ""

    def as_dict(self) -> dict:
        return dict(self.__dict__)


class MovementRecognizer:
    def __init__(
        self,
        calibration: Calibration | None = None,
        config: RecognizerConfig | None = None,
    ) -> None:
        self.calib = calibration or Calibration()
        self.config = config or RecognizerConfig()
        self.debug = RecognizerDebug()

        self._hip_x = OneEuroFilter(min_cutoff=1.4, beta=0.5)
        self._body_y = OneEuroFilter(min_cutoff=1.4, beta=0.5)
        self._hip_dy = Derivative(smoothing=0.6)
        self._baseline_x = RunningStats(window=5.0)
        self._baseline_body = RunningStats(window=5.0)

        self._zone = 0
        self._squatting = False
        self._last_lateral = -99.0
        self._last_jump = -99.0
        self._last_squat = -99.0
        self._last_frame_time: float | None = None
        self._good_since: float | None = None
        self._bad_since: float | None = None
        #: Wall-clock time of the last usable frame.  Kept separately from
        #: the frame timestamps because the render loop ticks faster than
        #: the camera: "no new frame this tick" must not look like a loss.
        self._last_good_wall: float | None = None
        self._tracking_ok = False
        self._step_leg: str | None = None
        self._step_times: list[float] = []
        self._fps_ema = 0.0
        self._center_x: float | None = None
        self._body_ref: float | None = None

    # ------------------------------------------------------------------
    def set_calibration(self, calibration: Calibration) -> None:
        self.calib = calibration
        self._center_x = calibration.center_x
        self._body_ref = calibration.body_y
        self.reset_filters()

    def reset_filters(self) -> None:
        self._hip_x.reset()
        self._body_y.reset()
        self._hip_dy.reset()
        self._baseline_x.reset()
        self._baseline_body.reset()
        self._zone = 0
        self._squatting = False
        self._step_times.clear()
        self._step_leg = None

    # ------------------------------------------------------------------
    def update(self, frame: PoseFrame | None, now: float | None = None) -> list[MovementEvent]:
        """Feed one frame.

        ``frame`` may be ``None``: the render loop runs faster than the
        camera, so most ticks simply have nothing new.  That is *not* a
        tracking loss -- only a long silence is.
        """
        events: list[MovementEvent] = []

        if frame is None:
            wall = now if now is not None else (self._last_good_wall or 0.0)
            self._observe_silence(wall, events)
            return events

        t = frame.timestamp
        wall = now if now is not None else t
        if self._last_frame_time is not None:
            dt = t - self._last_frame_time
            if dt > 1e-4:
                self._fps_ema = 0.85 * self._fps_ema + 0.15 * (1.0 / dt) if self._fps_ema else 1.0 / dt
        self._last_frame_time = t
        self.debug.fps = self._fps_ema
        self.debug.latency_ms = frame.latency * 1000.0

        features = extract_features(frame) if frame.tracked else None
        if features is None or features.visibility < self.calib.min_visibility:
            self.debug.tracked = False
            self.debug.visibility = features.visibility if features else 0.0
            self._observe_bad_frame(t, wall, events)
            return events

        self.debug.tracked = True
        self.debug.visibility = features.visibility
        self._observe_good_frame(t, wall, events)

        if self._center_x is None:
            self._center_x = self.calib.center_x
        if self._body_ref is None:
            self._body_ref = self.calib.body_y

        hip_x = self._hip_x(features.hip_x, t)
        body_y = self._body_y(features.body_y, t)
        hip_v = -self._hip_dy(body_y, t)  # positive when the body rises

        torso = max(1e-4, self.calib.torso)
        sw = max(1e-4, self.calib.shoulder_width)

        offset = (hip_x - self._center_x) / sw
        if self.config.invert_lateral:
            offset = -offset
        # One signed signal drives both vertical actions: positive = the
        # whole body went up (jump), negative = it went down (squat).
        hip_rise = (self._body_ref - body_y) / torso
        squat_depth = -hip_rise

        self.debug.offset = offset
        self.debug.hip_rise = hip_rise
        self.debug.hip_velocity = hip_v / torso
        self.debug.squat_depth = squat_depth
        self.debug.knee_left = features.knee_lift_left(self.calib.knee_y)
        self.debug.knee_right = features.knee_lift_right(self.calib.knee_y)
        self.debug.center_x = self._center_x

        self._detect_lateral(offset, t, events)
        self._detect_vertical(features, hip_rise, hip_v / torso, squat_depth, t, events)
        if self.config.detect_running:
            self._detect_running(features, t, events)

        self._update_baselines(features, hip_x, body_y, offset, squat_depth, t)

        if events:
            self.debug.last_event = events[-1].type.value
        return events

    # ------------------------------------------------------------------
    def _detect_lateral(self, offset: float, t: float, events: list[MovementEvent]) -> None:
        enter = self.calib.step_threshold
        exitt = self.calib.step_release

        zone = self._zone
        if zone == 0:
            if offset >= enter:
                zone = 1
            elif offset <= -enter:
                zone = -1
        elif zone == 1:
            if offset < exitt:
                zone = 0
                if offset <= -enter:
                    zone = -1
        elif zone == -1:
            if offset > -exitt:
                zone = 0
                if offset >= enter:
                    zone = 1

        if zone == self._zone:
            return
        previous, self._zone = self._zone, zone
        if zone == 0:
            return
        if t - self._last_lateral < self.config.lateral_debounce:
            return
        self._last_lateral = t
        # offset > 0 means the player moved to *their* left in an unmirrored
        # camera image (MediaPipe x grows towards the camera's right).
        mtype = MovementType.LEFT_STEP if zone > 0 else MovementType.RIGHT_STEP
        confidence = min(1.0, abs(offset) / max(1e-6, enter))
        events.append(
            MovementEvent(
                mtype,
                timestamp=t,
                confidence=confidence,
                data={"offset": offset, "from_zone": previous},
            )
        )

    # ------------------------------------------------------------------
    def _detect_vertical(
        self,
        features: PoseFeatures,
        hip_rise: float,
        hip_velocity: float,
        squat_depth: float,
        t: float,
        events: list[MovementEvent],
    ) -> None:
        torso = max(1e-4, self.calib.torso)
        both_feet_up = (
            min(
                self.calib.ankle_y - features.ankle_left_y,
                self.calib.ankle_y - features.ankle_right_y,
            )
            / torso
        )

        # ---- jump ----------------------------------------------------
        jumping = (
            hip_rise >= self.calib.jump_threshold
            and hip_velocity >= self.calib.jump_velocity
            and both_feet_up >= 0.08
            and squat_depth <= 0.05
            and not self._squatting
        )
        if jumping and t - self._last_jump >= self.config.jump_debounce:
            self._last_jump = t
            events.append(
                MovementEvent(
                    MovementType.JUMP,
                    timestamp=t,
                    confidence=min(1.0, hip_rise / max(1e-6, self.calib.jump_threshold)),
                    data={"rise": hip_rise, "velocity": hip_velocity},
                )
            )
            return

        # ---- squat ---------------------------------------------------
        airborne_lockout = t - self._last_jump < self.config.jump_debounce
        if not self._squatting:
            if (
                squat_depth >= self.calib.squat_threshold
                and not airborne_lockout
                and hip_rise < self.calib.jump_threshold * 0.5
                and t - self._last_squat >= self.config.squat_debounce
            ):
                self._squatting = True
                self._last_squat = t
                events.append(
                    MovementEvent(
                        MovementType.SQUAT,
                        timestamp=t,
                        confidence=min(
                            1.0, squat_depth / max(1e-6, self.calib.squat_threshold)
                        ),
                        data={"depth": squat_depth},
                    )
                )
            return

        if squat_depth <= self.calib.squat_release:
            self._squatting = False
            events.append(
                MovementEvent(
                    MovementType.SQUAT_END, timestamp=t, data={"depth": squat_depth}
                )
            )
        else:
            # keep the crouch alive while the player stays low
            events.append(
                MovementEvent(
                    MovementType.SQUAT,
                    timestamp=t,
                    confidence=0.9,
                    data={"depth": squat_depth, "hold": True},
                )
            )

    # ------------------------------------------------------------------
    def _detect_running(
        self, features: PoseFeatures, t: float, events: list[MovementEvent]
    ) -> None:
        threshold = self.calib.knee_lift_threshold
        left = features.knee_lift_left(self.calib.knee_y)
        right = features.knee_lift_right(self.calib.knee_y)

        leg: str | None = None
        if left >= threshold and left > right:
            leg = "L"
        elif right >= threshold and right > left:
            leg = "R"

        if leg is not None and leg != self._step_leg:
            self._step_leg = leg
            self._step_times.append(t)
            del self._step_times[:-10]
            events.append(
                MovementEvent(
                    MovementType.STEP,
                    timestamp=t,
                    confidence=features.visibility,
                    data={"leg": leg},
                )
            )
        elif leg is None and max(left, right) < threshold * 0.6:
            self._step_leg = None

        cadence = self._cadence()
        self.debug.cadence = cadence
        if cadence >= 70.0:
            intensity = max(0.0, min(1.0, (cadence - 70.0) / 90.0))
            events.append(
                MovementEvent(
                    MovementType.RUNNING,
                    timestamp=t,
                    confidence=features.visibility,
                    data={"cadence": cadence, "intensity": intensity},
                )
            )

    def _cadence(self) -> float:
        if len(self._step_times) < 3:
            return 0.0
        window = self._step_times[-6:]
        span = window[-1] - window[0]
        if span <= 1e-3:
            return 0.0
        cadence = (len(window) - 1) / span * 60.0
        # A step older than 1.5 s means the player stopped.
        if self._last_frame_time and self._last_frame_time - window[-1] > 1.5:
            return 0.0
        return cadence

    # ------------------------------------------------------------------
    def _update_baselines(
        self,
        features: PoseFeatures,
        hip_x: float,
        body_y: float,
        offset: float,
        squat_depth: float,
        t: float,
    ) -> None:
        if not self.config.adaptive_baseline:
            return
        # Only learn while the player is in a neutral posture.
        if abs(offset) < self.calib.step_release * 0.8 and not self._squatting:
            self._baseline_x.add(hip_x, t)
            if self._baseline_x.count > 12 and self._center_x is not None:
                self._center_x += (self._baseline_x.mean - self._center_x) * self.config.baseline_rate
        if abs(squat_depth) <= 0.08 and not self._squatting:
            self._baseline_body.add(body_y, t)
            if self._baseline_body.count > 12 and self._body_ref is not None:
                self._body_ref += (
                    self._baseline_body.mean - self._body_ref
                ) * self.config.baseline_rate

    # ------------------------------------------------------------------
    def _observe_good_frame(self, t: float, wall: float, events: list[MovementEvent]) -> None:
        self._bad_since = None
        self._last_good_wall = wall
        if self._good_since is None:
            self._good_since = t
        if not self._tracking_ok and t - self._good_since >= self.config.recover_grace:
            self._tracking_ok = True
            events.append(MovementEvent(MovementType.TRACKING_RECOVERED, timestamp=t))

    def _observe_bad_frame(self, t: float, wall: float, events: list[MovementEvent]) -> None:
        """A frame arrived but the body is not usable in it."""
        self._good_since = None
        if self._bad_since is None:
            self._bad_since = t
        if self._tracking_ok and t - self._bad_since >= self.config.lost_grace:
            self._lose_tracking(t, events)
        self.debug.tracked = False

    def _observe_silence(self, wall: float, events: list[MovementEvent]) -> None:
        """No new frame this tick -- normal, unless it lasts too long."""
        if self._last_good_wall is None:
            return
        if self._tracking_ok and wall - self._last_good_wall >= self.config.lost_grace:
            self._lose_tracking(self._last_frame_time or wall, events)
            self.debug.tracked = False

    def _lose_tracking(self, t: float, events: list[MovementEvent]) -> None:
        self._tracking_ok = False
        self._good_since = None
        self._squatting = False
        self._zone = 0
        events.append(MovementEvent(MovementType.TRACKING_LOST, timestamp=t))

    # ------------------------------------------------------------------
    @property
    def tracking_ok(self) -> bool:
        return self._tracking_ok

    def thresholds(self) -> dict:
        return {
            "step": self.calib.step_threshold,
            "step_release": self.calib.step_release,
            "jump": self.calib.jump_threshold,
            "jump_velocity": self.calib.jump_velocity,
            "squat_depth": self.calib.squat_threshold,
            "squat_release": self.calib.squat_release,
            "knee_lift": self.calib.knee_lift_threshold,
        }
