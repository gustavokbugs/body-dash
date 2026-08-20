"""Fitness metrics engine.

Everything here is an *estimate* derived from gameplay and pose signals.
It is explicitly not a medical measurement -- see PRIVACY.md and the
in-game disclaimer.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

from . import constants as C


@dataclass
class BodyProfile:
    """The anthropometric inputs the calorie model needs."""

    weight_kg: float = 70.0
    height_cm: float = 172.0
    age: int = 30
    sex: str = "O"  # "M", "F" or "O" (unspecified / other)

    @property
    def height_m(self) -> float:
        return max(0.5, self.height_cm / 100.0)

    def stride_m(self) -> float:
        """Rough stride length used when step detection is not reliable."""
        return max(0.45, 0.413 * self.height_m)


@dataclass
class RunMetrics:
    duration: float = 0.0
    distance: float = 0.0
    score: float = 0.0
    lives_lost: int = 0
    obstacles_hit: int = 0
    obstacles_dodged: int = 0
    jumps: int = 0
    squats: int = 0
    lateral_moves: int = 0
    steps_detected: int = 0
    steps_estimated: int = 0
    steps_source: str = "estimated"
    calories: float = 0.0
    avg_speed: float = 0.0
    max_speed: float = 0.0
    cadence_spm: float = 0.0
    best_combo: int = 0
    active_time: float = 0.0
    tracking_lost_events: int = 0
    tracking_lost_time: float = 0.0

    @property
    def steps(self) -> int:
        return self.steps_detected if self.steps_source == "detected" else self.steps_estimated

    def as_dict(self) -> dict:
        d = asdict(self)
        d["steps"] = self.steps
        return d


class MetricsAccumulator:
    """Collects gameplay + pose signals and produces a :class:`RunMetrics`."""

    #: Below this ratio of detected/expected steps we fall back to estimation.
    DETECTION_TRUST = 0.55
    #: Steps per second assumed for a moderately active player when the
    #: knee-lift detector cannot be trusted.  Deliberately conservative.
    ESTIMATED_RATE = 1.5

    def __init__(self, body: BodyProfile | None = None) -> None:
        self.body = body or BodyProfile()
        self.m = RunMetrics()
        self._speed_integral = 0.0
        self._step_times: list[float] = []
        self._motion_time = 0.0
        self._intensity_integral = 0.0
        self._confident_steps = 0
        self._total_steps_seen = 0

    # ------------------------------------------------------------------
    def tick(self, dt: float, speed: float, moving: bool) -> None:
        m = self.m
        m.duration += dt
        self._speed_integral += speed * dt
        m.max_speed = max(m.max_speed, speed)
        if moving:
            m.active_time += dt
            self._motion_time += dt
        # Normalised intensity 0..1 relative to the speed band.
        span = max(1e-6, C.MAX_SPEED - C.BASE_SPEED * 0.5)
        intensity = max(0.0, min(1.4, (speed - C.BASE_SPEED * 0.5) / span))
        self._intensity_integral += intensity * dt

    def add_distance(self, meters: float) -> None:
        self.m.distance += meters

    # ------------------------------------------------------------------
    def on_step(self, timestamp: float, confidence: float = 1.0) -> None:
        self._total_steps_seen += 1
        self.m.steps_detected += 1
        if confidence >= 0.6:
            self._confident_steps += 1
        self._step_times.append(timestamp)
        del self._step_times[:-40]

    def on_jump(self) -> None:
        self.m.jumps += 1

    def on_squat(self) -> None:
        self.m.squats += 1

    def on_lateral(self) -> None:
        self.m.lateral_moves += 1

    def on_hit(self) -> None:
        self.m.obstacles_hit += 1
        self.m.lives_lost += 1

    def on_dodge(self, count: int = 1) -> None:
        self.m.obstacles_dodged += count

    def on_tracking_lost(self) -> None:
        self.m.tracking_lost_events += 1

    def add_tracking_lost_time(self, dt: float) -> None:
        self.m.tracking_lost_time += dt

    # ------------------------------------------------------------------
    def instantaneous_cadence(self) -> float:
        """Steps per minute over the last few detected steps."""
        if len(self._step_times) < 3:
            return 0.0
        window = self._step_times[-8:]
        span = window[-1] - window[0]
        if span <= 1e-3:
            return 0.0
        return (len(window) - 1) / span * 60.0

    # ------------------------------------------------------------------
    def finalize(self, score: float, best_combo: int) -> RunMetrics:
        m = self.m
        m.score = score
        m.best_combo = best_combo
        m.avg_speed = self._speed_integral / m.duration if m.duration > 0 else 0.0

        # --- steps -----------------------------------------------------
        # The forward distance is *virtual* (the track scrolls on its own),
        # so it says nothing about how much the player actually moved.
        # Steps therefore come from the knee-lift detector when it is
        # trustworthy, and from an activity-based estimate otherwise.
        expected = max(1.0, m.duration * 2.4)  # ~144 spm while running in place
        trust = self._confident_steps / expected
        m.steps_source = "detected" if trust >= self.DETECTION_TRUST else "estimated"

        active = max(0.0, m.active_time or m.duration)
        if self._confident_steps >= 5:
            rate = self._confident_steps / max(1e-6, active)
        else:
            intensity = self._intensity_integral / m.duration if m.duration > 0 else 0.0
            rate = self.ESTIMATED_RATE * (0.6 + 0.7 * min(1.0, intensity))
        m.steps_estimated = int(round(rate * active))

        minutes = m.duration / 60.0
        if minutes > 0:
            avg_intensity = self._intensity_integral / m.duration
            met = 3.5 + 6.5 * min(1.0, avg_intensity)
            # Keiser/ACSM style: kcal/min = MET * 3.5 * kg / 200
            m.calories = met * 3.5 * self.body.weight_kg / 200.0 * minutes
            # Sex/age refinement (Harris-Benedict flavoured correction).
            factor = 1.0
            if self.body.sex.upper() == "F":
                factor *= 0.92
            elif self.body.sex.upper() == "M":
                factor *= 1.04
            if self.body.age > 40:
                factor *= max(0.85, 1.0 - (self.body.age - 40) * 0.004)
            m.calories *= factor
        m.calories = round(max(0.0, m.calories), 1)

        if m.duration > 0:
            steps = m.steps
            m.cadence_spm = steps / (m.duration / 60.0) if steps else 0.0
        return m

    def reset(self, body: BodyProfile | None = None) -> None:
        if body is not None:
            self.body = body
        self.m = RunMetrics()
        self._speed_integral = 0.0
        self._step_times.clear()
        self._motion_time = 0.0
        self._intensity_integral = 0.0
        self._confident_steps = 0
        self._total_steps_seen = 0
