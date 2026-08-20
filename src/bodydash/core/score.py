"""Score and combo bookkeeping."""

from __future__ import annotations

from dataclasses import dataclass

from . import constants as C
from .events import GameEvent


@dataclass
class ScoreState:
    score: float = 0.0
    distance_points: float = 0.0
    dodge_points: float = 0.0
    combo: int = 0
    multiplier: int = 1
    best_combo: int = 0
    last_dodge_time: float = -999.0


class ScoreKeeper:
    def __init__(self) -> None:
        self.state = ScoreState()
        self.events: list[tuple[GameEvent, dict]] = []

    # ------------------------------------------------------------------
    def add_distance(self, meters: float) -> None:
        s = self.state
        gained = meters * C.SCORE_PER_METER
        s.distance_points += gained
        s.score += gained

    def register_dodge(self, now: float, count: int = 1) -> None:
        s = self.state
        for _ in range(count):
            s.combo += 1
            s.best_combo = max(s.best_combo, s.combo)
            new_mult = min(C.COMBO_MAX_MULTIPLIER, 1 + s.combo // C.COMBO_STEP)
            if new_mult != s.multiplier:
                s.multiplier = new_mult
                self.events.append((GameEvent.COMBO_UP, {"multiplier": new_mult}))
            gained = C.SCORE_PER_DODGE * s.multiplier
            s.dodge_points += gained
            s.score += gained
        s.last_dodge_time = now

    def register_hit(self) -> None:
        s = self.state
        if s.combo > 0:
            self.events.append((GameEvent.COMBO_LOST, {"combo": s.combo}))
        s.combo = 0
        s.multiplier = 1

    def update(self, now: float) -> None:
        s = self.state
        if s.combo > 0 and now - s.last_dodge_time > C.COMBO_GRACE_TIME:
            self.events.append((GameEvent.COMBO_LOST, {"combo": s.combo}))
            s.combo = 0
            s.multiplier = 1

    # ------------------------------------------------------------------
    def drain_events(self) -> list[tuple[GameEvent, dict]]:
        out = self.events
        self.events = []
        return out

    def reset(self) -> None:
        self.state = ScoreState()
        self.events = []
