"""Game modes and the linear level campaign."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from . import constants as C


class GameMode(str, Enum):
    ENDLESS = "ENDLESS"
    LEVEL = "LEVEL"
    TUTORIAL = "TUTORIAL"


class LevelGoal(str, Enum):
    DISTANCE = "DISTANCE"
    TIME = "TIME"


@dataclass(frozen=True)
class Level:
    index: int
    name: str
    goal: LevelGoal
    #: meters for DISTANCE levels, seconds for TIME levels
    target: float
    start_difficulty: float
    end_difficulty: float
    start_speed: float
    end_speed: float

    @property
    def id(self) -> str:
        return f"L{self.index:02d}"

    def describe(self) -> str:
        if self.goal is LevelGoal.DISTANCE:
            return f"Percorra {int(self.target)} m"
        return f"Sobreviva {int(self.target)} s"


CAMPAIGN: tuple[Level, ...] = (
    Level(1, "Primeiros Passos", LevelGoal.DISTANCE, 400, 0.05, 0.15, 7.5, 8.5),
    Level(2, "Corredor", LevelGoal.TIME, 60, 0.10, 0.25, 8.0, 9.0),
    Level(3, "Desvio Duplo", LevelGoal.DISTANCE, 700, 0.20, 0.35, 8.5, 10.0),
    Level(4, "Salto Alto", LevelGoal.TIME, 90, 0.28, 0.45, 9.0, 10.5),
    Level(5, "Passagem Estreita", LevelGoal.DISTANCE, 1000, 0.35, 0.55, 9.5, 11.5),
    Level(6, "Ritmo", LevelGoal.TIME, 120, 0.45, 0.62, 10.0, 12.0),
    Level(7, "Labirinto", LevelGoal.DISTANCE, 1400, 0.52, 0.72, 10.5, 13.0),
    Level(8, "Zigue-Zague", LevelGoal.TIME, 150, 0.60, 0.80, 11.0, 13.5),
    Level(9, "Sem Fôlego", LevelGoal.DISTANCE, 1800, 0.68, 0.88, 11.5, 14.5),
    Level(10, "Desafio Final", LevelGoal.TIME, 180, 0.75, 1.00, 12.0, 15.5),
)


def get_level(index: int) -> Level | None:
    for level in CAMPAIGN:
        if level.index == index:
            return level
    return None


def level_progress(level: Level, distance: float, elapsed: float) -> float:
    """0..1 progress towards the level goal."""
    if level.goal is LevelGoal.DISTANCE:
        return min(1.0, distance / level.target) if level.target else 1.0
    return min(1.0, elapsed / level.target) if level.target else 1.0


# --------------------------------------------------------------------------
# Difficulty ramps
# --------------------------------------------------------------------------
def endless_difficulty(distance: float) -> float:
    """Endless difficulty ramp: reaches 1.0 around 2.5 km."""
    return min(1.0, distance / 2500.0)


def endless_speed(distance: float) -> float:
    return min(C.MAX_SPEED, C.BASE_SPEED + distance * C.SPEED_RAMP_PER_METER)


def level_curve(level: Level, progress: float) -> tuple[float, float]:
    """(difficulty, speed) at ``progress`` (0..1) through ``level``."""
    p = max(0.0, min(1.0, progress))
    difficulty = level.start_difficulty + (level.end_difficulty - level.start_difficulty) * p
    speed = level.start_speed + (level.end_speed - level.start_speed) * p
    return difficulty, min(C.MAX_SPEED, speed)
