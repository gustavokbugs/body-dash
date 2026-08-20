"""Solvability solver.

The PRD forbids ever generating an impossible scenario.  Rather than
trusting the generator's heuristics, every candidate chunk is *proved*
solvable by this module before it is allowed on the track.

Model
-----
The player is described by ``(lane, ready_time)``: which lane they are in
and the earliest time they can start the next action.  Walking the groups
front to back and keeping, for every lane, the smallest ``ready_time`` we
can achieve, gives an exact forward reachability search (the state space
is only 3 lanes wide, and ``ready_time`` is monotone, so keeping the
minimum per lane is lossless).

A transition into group *i* is feasible when the time available since the
player was last busy covers:

    reaction + lateral travel + vertical preparation + safety margin
"""

from __future__ import annotations

from dataclasses import dataclass

from . import constants as C
from .obstacles import Action, ObstacleGroup

#: Lead time needed for the vertical action to be *effective* at the moment
#: of crossing (derived from the jump parabola / crouch blend in player.py).
JUMP_PREP = 0.16
CROUCH_PREP = 0.16

#: How long the player stays committed after crossing with each action.
#: Worst case: the action was started as late as ``*_PREP`` allows, so it
#: only finishes ``duration - prep`` after the crossing, plus the recovery
#: cooldown enforced by :class:`~bodydash.core.player.PlayerController`.
JUMP_TAIL = C.JUMP_DURATION - JUMP_PREP + C.VERTICAL_RECOVERY
CROUCH_TAIL = C.CROUCH_DURATION - CROUCH_PREP + C.VERTICAL_RECOVERY


@dataclass
class SolveResult:
    solvable: bool
    exit_lanes: dict[int, float]  # lane -> earliest ready time
    failed_group: int = -1
    reason: str = ""

    def __bool__(self) -> bool:  # pragma: no cover - convenience
        return self.solvable


def _prep_and_tail(action: Action) -> tuple[float, float]:
    if action is Action.JUMP:
        return JUMP_PREP, JUMP_TAIL
    if action is Action.CROUCH:
        return CROUCH_PREP, CROUCH_TAIL
    return 0.0, 0.0


def solve_chunk(
    groups: list[ObstacleGroup],
    speed: float,
    entry_lanes: dict[int, float] | None = None,
    entry_z: float = 0.0,
    reaction: float = C.MIN_REACTION_TIME,
    margin: float = C.SAFETY_MARGIN,
) -> SolveResult:
    """Prove (or disprove) that ``groups`` can be cleared at ``speed``.

    Parameters
    ----------
    groups:
        Groups sorted by increasing ``z``.
    speed:
        Conservative (i.e. highest expected) forward speed, m/s.
    entry_lanes:
        ``lane -> ready_time`` the player may enter the chunk with.
        Defaults to "any lane, ready at ``entry_z``".
    entry_z:
        Track position the entry state refers to.
    """
    if speed <= 0.0:
        return SolveResult(False, {}, reason="non-positive speed")

    t_of = lambda z: z / speed  # noqa: E731

    if entry_lanes is None:
        entry_lanes = {lane: t_of(entry_z) for lane in range(C.LANE_COUNT)}
    reach: dict[int, float] = dict(entry_lanes)

    if not reach:
        return SolveResult(False, {}, reason="no entry lane")

    ordered = sorted(groups, key=lambda g: g.z)
    prev_t = t_of(entry_z)

    for idx, group in enumerate(ordered):
        t_i = t_of(group.z)
        actions = group.actions()
        nxt: dict[int, float] = {}

        for lane, ready in reach.items():
            start = max(ready, prev_t)
            for target in range(C.LANE_COUNT):
                action = actions[target]
                if action is Action.IMPOSSIBLE:
                    continue
                lateral = abs(target - lane) * C.LANE_CHANGE_TIME
                prep, tail = _prep_and_tail(action)
                needed = reaction + lateral + prep + margin
                if t_i - start + 1e-9 < needed:
                    continue
                ready_after = t_i + tail
                if target not in nxt or ready_after < nxt[target]:
                    nxt[target] = ready_after

        if not nxt:
            return SolveResult(
                False,
                {},
                failed_group=idx,
                reason=f"group {idx} ({group.signature()}) unreachable at {speed:.1f} m/s",
            )
        reach = nxt
        prev_t = t_i

    return SolveResult(True, reach)


def min_solvable_speed(groups: list[ObstacleGroup], hi: float = 60.0) -> float:
    """Highest speed at which ``groups`` is still solvable (binary search).

    Useful for tests and for the difficulty tuner: a chunk is only allowed
    on the track when the current speed is comfortably below this value.
    """
    lo = 0.1
    if not solve_chunk(groups, lo):
        return 0.0
    for _ in range(40):
        mid = (lo + hi) * 0.5
        if solve_chunk(groups, mid):
            lo = mid
        else:
            hi = mid
    return lo
