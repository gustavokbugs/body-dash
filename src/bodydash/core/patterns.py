"""Hand-authored pattern library.

Patterns are the "designed" half of the hybrid generator.  Each pattern is
a list of ``(dz, {lane: kind})`` steps expressed relative to the pattern's
start.  They are always validated by :mod:`solver` before use, so a badly
tuned pattern can never reach the player -- it is simply rejected.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .obstacles import ObstacleGroup, ObstacleKind

B = ObstacleKind.BLOCK
L = ObstacleKind.LOW
H = ObstacleKind.HIGH


@dataclass(frozen=True)
class Pattern:
    name: str
    #: (delta z from pattern start, {lane: kind})
    steps: tuple[tuple[float, dict[int, ObstacleKind]], ...]
    #: 0..1 -- roughly how demanding the pattern is.
    difficulty: float
    #: Extra spacing appended after the pattern.
    tail: float = 14.0
    tags: tuple[str, ...] = field(default_factory=tuple)

    def build(self, z0: float) -> list[ObstacleGroup]:
        return [ObstacleGroup(z=z0 + dz, lanes=dict(lanes)) for dz, lanes in self.steps]

    @property
    def length(self) -> float:
        return max(dz for dz, _ in self.steps) + self.tail


LIBRARY: tuple[Pattern, ...] = (
    # ---------------------------------------------------------------- easy
    Pattern("single_block", ((0.0, {1: B}),), 0.05, tags=("lane",)),
    Pattern("single_block_left", ((0.0, {0: B}),), 0.05, tags=("lane",)),
    Pattern("single_block_right", ((0.0, {2: B}),), 0.05, tags=("lane",)),
    Pattern("single_low", ((0.0, {1: L}),), 0.08, tags=("jump",)),
    Pattern("single_high", ((0.0, {1: H}),), 0.10, tags=("crouch",)),
    Pattern(
        "wide_low",
        ((0.0, {0: L, 1: L, 2: L}),),
        0.18,
        tags=("jump", "vertical3"),
    ),
    Pattern(
        "wide_high",
        ((0.0, {0: H, 1: H, 2: H}),),
        0.20,
        tags=("crouch", "vertical3"),
    ),
    # ------------------------------------------------------------- medium
    Pattern(
        "gap_right",
        ((0.0, {0: B, 1: B}),),
        0.22,
        tags=("lane",),
    ),
    Pattern(
        "gap_left",
        ((0.0, {1: B, 2: B}),),
        0.22,
        tags=("lane",),
    ),
    Pattern(
        "gap_center",
        ((0.0, {0: B, 2: B}),),
        0.22,
        tags=("lane",),
    ),
    Pattern(
        "slalom",
        (
            (0.0, {0: B, 1: B}),
            (22.0, {1: B, 2: B}),
            (44.0, {0: B, 1: B}),
        ),
        0.42,
        tags=("lane",),
    ),
    Pattern(
        "jump_then_duck",
        (
            (0.0, {0: L, 1: L, 2: L}),
            (32.0, {0: H, 1: H, 2: H}),
        ),
        0.45,
        tags=("jump", "crouch", "vertical3"),
    ),
    Pattern(
        "duck_then_jump",
        (
            (0.0, {0: H, 1: H, 2: H}),
            (32.0, {0: L, 1: L, 2: L}),
        ),
        0.45,
        tags=("jump", "crouch", "vertical3"),
    ),
    Pattern(
        "corridor_low",
        (
            (0.0, {0: B, 2: B}),
            (20.0, {1: L}),
        ),
        0.40,
        tags=("lane", "jump", "combo"),
    ),
    Pattern(
        "corridor_high",
        (
            (0.0, {0: B, 2: B}),
            (20.0, {1: H}),
        ),
        0.40,
        tags=("lane", "crouch", "combo"),
    ),
    # --------------------------------------------------------------- hard
    Pattern(
        "mixed_wall_a",
        ((0.0, {0: B, 1: L, 2: B}),),
        0.50,
        tags=("lane", "jump", "combo"),
    ),
    Pattern(
        "mixed_wall_b",
        ((0.0, {0: H, 1: B, 2: L}),),
        0.58,
        tags=("lane", "jump", "crouch", "combo"),
    ),
    Pattern(
        "mixed_wall_c",
        ((0.0, {0: L, 1: H, 2: B}),),
        0.58,
        tags=("jump", "crouch", "combo"),
    ),
    Pattern(
        "staircase",
        (
            (0.0, {0: B}),
            (18.0, {1: B}),
            (36.0, {2: B}),
            (54.0, {1: B}),
        ),
        0.62,
        tags=("lane",),
    ),
    Pattern(
        "double_vertical",
        (
            (0.0, {0: L, 1: L, 2: L}),
            (32.0, {0: H, 1: H, 2: H}),
            (64.0, {0: L, 1: L, 2: L}),
        ),
        0.70,
        tags=("jump", "crouch", "vertical3"),
    ),
    Pattern(
        "zigzag_vertical",
        (
            (0.0, {0: B, 1: L}),
            (28.0, {1: H, 2: B}),
            (56.0, {0: L, 2: B}),
        ),
        0.78,
        tags=("lane", "jump", "crouch", "combo"),
    ),
    Pattern(
        "gauntlet",
        (
            (0.0, {0: B, 2: B}),
            (18.0, {1: L}),
            (48.0, {0: B, 1: B}),
            (66.0, {0: H, 1: H, 2: H}),
        ),
        0.88,
        tags=("lane", "jump", "crouch", "combo"),
    ),
)


#: Patterns used by the tutorial, keyed by the skill they teach.
TUTORIAL_PATTERNS: dict[str, Pattern] = {
    "RIGHT_STEP": Pattern("tut_right", ((0.0, {0: B, 1: B}),), 0.0, tail=22.0),
    # The player arrives in the right lane from the previous lesson, so a
    # single step to their left lands them in the free centre lane.
    "LEFT_STEP": Pattern("tut_left", ((0.0, {0: B, 2: B}),), 0.0, tail=22.0),
    "JUMP": Pattern("tut_jump", ((0.0, {0: L, 1: L, 2: L}),), 0.0, tail=22.0),
    "SQUAT": Pattern("tut_squat", ((0.0, {0: H, 1: H, 2: H}),), 0.0, tail=22.0),
}


def patterns_for_difficulty(difficulty: float, window: float = 0.32) -> list[Pattern]:
    """Patterns whose difficulty sits near ``difficulty`` (0..1)."""
    lo = max(0.0, difficulty - window)
    hi = min(1.0, difficulty + window * 0.55)
    out = [p for p in LIBRARY if lo <= p.difficulty <= hi]
    if not out:  # never leave the generator empty handed
        out = sorted(LIBRARY, key=lambda p: abs(p.difficulty - difficulty))[:4]
    return out
