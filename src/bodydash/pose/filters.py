"""Signal smoothing helpers.

Low latency matters more than perfect smoothness here, so the default is a
1-Euro filter: heavy smoothing while the signal is quiet, almost no lag
when the player moves fast.
"""

from __future__ import annotations

import math


class LowPass:
    def __init__(self) -> None:
        self.value: float | None = None

    def __call__(self, x: float, alpha: float) -> float:
        if self.value is None:
            self.value = x
        else:
            self.value = alpha * x + (1.0 - alpha) * self.value
        return self.value

    def reset(self) -> None:
        self.value = None


class OneEuroFilter:
    """Casiez et al. 1-Euro filter."""

    def __init__(
        self,
        freq: float = 30.0,
        min_cutoff: float = 1.2,
        beta: float = 0.35,
        d_cutoff: float = 1.0,
    ) -> None:
        self.freq = freq
        self.min_cutoff = min_cutoff
        self.beta = beta
        self.d_cutoff = d_cutoff
        self._x = LowPass()
        self._dx = LowPass()
        self._last_time: float | None = None
        self._last_value: float | None = None

    @staticmethod
    def _alpha(cutoff: float, freq: float) -> float:
        tau = 1.0 / (2.0 * math.pi * max(1e-6, cutoff))
        te = 1.0 / max(1e-6, freq)
        return 1.0 / (1.0 + tau / te)

    def __call__(self, x: float, timestamp: float) -> float:
        if self._last_time is not None:
            dt = timestamp - self._last_time
            if dt > 1e-6:
                self.freq = 1.0 / dt
        self._last_time = timestamp

        prev = self._last_value if self._last_value is not None else x
        dx = (x - prev) * self.freq
        edx = self._dx(dx, self._alpha(self.d_cutoff, self.freq))
        cutoff = self.min_cutoff + self.beta * abs(edx)
        out = self._x(x, self._alpha(cutoff, self.freq))
        self._last_value = x
        return out

    def reset(self) -> None:
        self._x.reset()
        self._dx.reset()
        self._last_time = None
        self._last_value = None


class Derivative:
    """Time derivative with a light EMA, used for jump take-off detection."""

    def __init__(self, smoothing: float = 0.5) -> None:
        self.smoothing = smoothing
        self._last: tuple[float, float] | None = None
        self.value = 0.0

    def __call__(self, x: float, timestamp: float) -> float:
        if self._last is not None:
            t0, x0 = self._last
            dt = timestamp - t0
            if dt > 1e-6:
                raw = (x - x0) / dt
                self.value = self.smoothing * raw + (1.0 - self.smoothing) * self.value
        self._last = (timestamp, x)
        return self.value

    def reset(self) -> None:
        self._last = None
        self.value = 0.0


class RunningStats:
    """Windowed mean used for slow baseline drift correction."""

    def __init__(self, window: float = 4.0) -> None:
        self.window = window
        self._samples: list[tuple[float, float]] = []

    def add(self, value: float, timestamp: float) -> None:
        self._samples.append((timestamp, value))
        cut = timestamp - self.window
        while self._samples and self._samples[0][0] < cut:
            self._samples.pop(0)

    @property
    def mean(self) -> float:
        if not self._samples:
            return 0.0
        return sum(v for _, v in self._samples) / len(self._samples)

    @property
    def count(self) -> int:
        return len(self._samples)

    def reset(self) -> None:
        self._samples.clear()
