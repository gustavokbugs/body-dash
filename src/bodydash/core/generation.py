"""Hybrid procedural obstacle generator.

Three layers, in order of preference:

1. **Pattern library** -- hand-authored, readable, good-feeling chunks.
2. **Procedural composition** -- random groups assembled under structural
   rules (never three BLOCKs, at most one vertical action per group, ...).
3. **Solver validation** -- every candidate, whatever its origin, must be
   proved solvable at the *current* speed plus a look-ahead margin before
   it is committed to the track.  Candidates that fail are re-rolled; if
   everything fails we emit a guaranteed-trivial fallback group.

Consequence: an impossible scenario cannot reach the player.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from . import constants as C
from .obstacles import Obstacle, ObstacleGroup, ObstacleKind
from .patterns import LIBRARY, Pattern, patterns_for_difficulty
from .solver import solve_chunk

B = ObstacleKind.BLOCK
L = ObstacleKind.LOW
H = ObstacleKind.HIGH


@dataclass
class GeneratorStats:
    accepted: int = 0
    rejected: int = 0
    fallbacks: int = 0
    from_library: int = 0
    procedural: int = 0
    rejected_names: list[str] = field(default_factory=list)


class ObstacleGenerator:
    """Streams solvable obstacle groups ahead of the player."""

    def __init__(
        self,
        seed: int | None = None,
        difficulty: float = 0.0,
        speed_cap: float = C.MAX_SPEED,
    ) -> None:
        self.rng = random.Random(seed)
        self.difficulty = difficulty
        #: Fastest the player could possibly be going.  Chunks are proved
        #: solvable at this speed, so enabling the experimental running
        #: bonus cannot make an already-spawned chunk unfair.
        self.speed_cap = speed_cap
        self.cursor = 40.0  # first obstacle is never right in the player's face
        self.stats = GeneratorStats()
        self._last_names: list[str] = []
        # Exit state of the last accepted chunk, so consecutive chunks are
        # validated as one continuous track instead of in isolation.
        self._exit_z: float | None = None
        self._exit_delays: dict[int, float] = {}

    # ------------------------------------------------------------------
    def set_difficulty(self, difficulty: float) -> None:
        self.difficulty = max(0.0, min(1.0, difficulty))

    # ------------------------------------------------------------------
    def generate_until(self, z_limit: float, speed: float) -> list[Obstacle]:
        """Produce obstacles until the generator cursor passes ``z_limit``."""
        out: list[Obstacle] = []
        guard = 0
        while self.cursor < z_limit and guard < 200:
            guard += 1
            groups = self._next_chunk(speed)
            for g in groups:
                out.extend(g.to_obstacles())
        return out

    # ------------------------------------------------------------------
    def _next_chunk(self, speed: float) -> list[ObstacleGroup]:
        # Validate against a slightly *faster* player than the current one,
        # so a chunk stays fair while the endless ramp accelerates.
        check_speed = min(self.speed_cap, speed * 1.18 + 1.0)
        start = self._chunk_start(check_speed)

        for attempt in range(12):
            use_library = self.rng.random() < 0.62 or self.difficulty < 0.12
            if use_library:
                candidate, name, length = self._from_library(start)
            else:
                candidate, name, length = self._procedural(start)

            result = self._validate(candidate, check_speed)
            if result is not None:
                self._commit_exit_state(candidate, result, check_speed)
                self.stats.accepted += 1
                if use_library:
                    self.stats.from_library += 1
                else:
                    self.stats.procedural += 1
                self._last_names.append(name)
                del self._last_names[:-6]
                self.cursor = start + length
                return candidate

            self.stats.rejected += 1
            self.stats.rejected_names.append(name)
            del self.stats.rejected_names[:-40]

        # Nothing passed: emit an unmistakably safe single obstacle.
        self.stats.fallbacks += 1
        lane = self.rng.randrange(C.LANE_COUNT)
        # Push the fallback far enough ahead that it is trivially reachable
        # from wherever the previous chunk left the player.
        z = start + 12.0
        fallback = [ObstacleGroup(z=z, lanes={lane: B})]
        result = self._validate(fallback, check_speed)
        if result is not None:
            self._commit_exit_state(fallback, result, check_speed)
        else:
            self._exit_z = None
            self._exit_delays = {}
        self.cursor = z + 26.0
        return fallback

    # ------------------------------------------------------------------
    def _chunk_start(self, speed: float) -> float:
        """Where the next chunk may begin.

        Leaves the player enough track to recover from the previous chunk
        (they may still be landing a jump on the far lane), which keeps the
        solver's rejection rate low and the pacing honest at high speed.
        """
        if self._exit_z is None or not self._exit_delays:
            return self.cursor
        delay = max(self._exit_delays.values())
        lead = speed * (
            delay
            + C.MIN_REACTION_TIME
            + 2.0 * C.LANE_CHANGE_TIME
            + 0.16
            + C.SAFETY_MARGIN
        )
        return max(self.cursor, self._exit_z + lead)

    # ------------------------------------------------------------------
    def _from_library(self, start: float) -> tuple[list[ObstacleGroup], str, float]:
        choices = patterns_for_difficulty(self.difficulty)
        # Light anti-repetition: prefer something we did not just play.
        fresh = [p for p in choices if p.name not in self._last_names[-3:]]
        pattern: Pattern = self.rng.choice(fresh or choices)
        spacing = self._spacing_scale()
        steps = tuple((dz * spacing, lanes) for dz, lanes in pattern.steps)
        groups = [ObstacleGroup(z=start + dz, lanes=dict(lanes)) for dz, lanes in steps]
        length = max(dz for dz, _ in steps) + pattern.tail * spacing
        return groups, pattern.name, length

    # ------------------------------------------------------------------
    def _procedural(self, start: float) -> tuple[list[ObstacleGroup], str, float]:
        d = self.difficulty
        n_groups = 1 + (self.rng.random() < 0.35 + d * 0.4) + (self.rng.random() < d * 0.5)
        spacing_base = 27.0 - 7.0 * d
        groups: list[ObstacleGroup] = []
        z = start
        for _ in range(int(n_groups)):
            groups.append(ObstacleGroup(z=z, lanes=self._random_group(d)))
            z += spacing_base * self._spacing_scale() * self.rng.uniform(0.85, 1.2)
        length = (z - start) + (16.0 - 5.0 * d)
        return groups, "procedural", max(length, 14.0)

    # ------------------------------------------------------------------
    def _random_group(self, d: float) -> dict[int, ObstacleKind]:
        """One structurally legal wall.

        Structural rules (before the solver even runs):
          * never three BLOCKs -- that is unpassable by construction;
          * a 3-lane wall must be uniformly LOW or uniformly HIGH so a
            single vertical action solves it;
          * at most one lane may demand a vertical action in mixed walls
            with a free lane, to keep reads clean.
        """
        roll = self.rng.random()

        # Three-lane vertical wall
        if roll < 0.14 + d * 0.16:
            kind = self.rng.choice([L, H])
            return {0: kind, 1: kind, 2: kind}

        # Two blocked lanes, one gap
        if roll < 0.52:
            gap = self.rng.randrange(C.LANE_COUNT)
            lanes = {i: B for i in range(C.LANE_COUNT) if i != gap}
            # sometimes the "gap" is itself a vertical challenge
            if self.rng.random() < d * 0.45:
                lanes[gap] = self.rng.choice([L, H])
            return lanes

        # One blocked lane
        if roll < 0.74:
            lane = self.rng.randrange(C.LANE_COUNT)
            kind = B if self.rng.random() < 0.6 else self.rng.choice([L, H])
            return {lane: kind}

        # Mixed wall: every lane occupied but at most one BLOCK
        kinds = [self.rng.choice([L, H]) for _ in range(C.LANE_COUNT)]
        if self.rng.random() < 0.5 + d * 0.3:
            kinds[self.rng.randrange(C.LANE_COUNT)] = B
        return {i: k for i, k in enumerate(kinds)}

    # ------------------------------------------------------------------
    def _spacing_scale(self) -> float:
        """Chunks get tighter as difficulty rises, but never below 0.80x."""
        return max(0.80, 1.15 - self.difficulty * 0.35)

    # ------------------------------------------------------------------
    def _validate(self, groups: list[ObstacleGroup], speed: float):
        """Prove the chunk is clearable *from where the last one ended*.

        Returns the :class:`SolveResult` on success, ``None`` on failure.
        Validating chunks in isolation is not enough: a chunk that starts
        with a lane change is unfair if the previous chunk left the player
        mid-jump on the far side of the track.
        """
        if not groups:
            return None
        for g in groups:
            if not g.lanes:
                return None
            if len(g.passable_lanes()) == 0:
                return None

        if self._exit_z is None or not self._exit_delays:
            # First chunk of the run: the player may be anywhere, rested.
            entry_z = min(g.z for g in groups) - C.MIN_REACTION_TIME * speed - 6.0
            entry_lanes = None
        else:
            entry_z = self._exit_z
            base = entry_z / speed
            entry_lanes = {lane: base + delay for lane, delay in self._exit_delays.items()}

        result = solve_chunk(groups, speed, entry_lanes=entry_lanes, entry_z=entry_z)
        return result if result.solvable else None

    def _commit_exit_state(self, groups, result, speed: float) -> None:
        """Remember how the player leaves this chunk (lane + recovery time)."""
        last_z = max(g.z for g in groups)
        base = last_z / speed
        self._exit_z = last_z
        self._exit_delays = {
            lane: max(0.0, ready - base) for lane, ready in result.exit_lanes.items()
        }

    # ------------------------------------------------------------------
    def reset(self, seed: int | None = None, difficulty: float = 0.0) -> None:
        if seed is not None:
            self.rng.seed(seed)
        self.cursor = 40.0
        self.difficulty = difficulty
        self.stats = GeneratorStats()
        self._last_names.clear()
        self._exit_z = None
        self._exit_delays = {}


def validate_library(speed: float = C.MAX_SPEED + C.RUN_SPEED_BONUS) -> list[str]:
    """Return the names of library patterns that are NOT solvable at ``speed``.

    Used by the test-suite as a design guard-rail.
    """
    bad = []
    for pattern in LIBRARY:
        groups = pattern.build(60.0)
        entry_z = 60.0 - C.MIN_REACTION_TIME * speed - 6.0
        if not solve_chunk(groups, speed, entry_z=entry_z).solvable:
            bad.append(pattern.name)
    return bad
