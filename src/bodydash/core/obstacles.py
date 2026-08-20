"""Obstacle model.

An *obstacle* occupies one lane, a depth range along the track and a
vertical span.  An *obstacle group* is a set of obstacles sharing the same
track position -- that is how "2 lanes blocked leaving one gap" or
"3 lanes with a vertical solution" are expressed.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field
from enum import Enum

from . import constants as C


class ObstacleKind(str, Enum):
    #: Full height wall: the only way past is another lane.
    BLOCK = "BLOCK"
    #: Low barrier: jump over it.
    LOW = "LOW"
    #: Overhead beam: duck under it.
    HIGH = "HIGH"


#: Required player action for each kind.
class Action(str, Enum):
    NONE = "NONE"
    JUMP = "JUMP"
    CROUCH = "CROUCH"
    IMPOSSIBLE = "IMPOSSIBLE"


KIND_ACTION = {
    ObstacleKind.BLOCK: Action.IMPOSSIBLE,
    ObstacleKind.LOW: Action.JUMP,
    ObstacleKind.HIGH: Action.CROUCH,
}

KIND_SPAN = {
    ObstacleKind.BLOCK: C.BLOCK_SPAN,
    ObstacleKind.LOW: C.LOW_SPAN,
    ObstacleKind.HIGH: C.HIGH_SPAN,
}

KIND_DEPTH = {
    ObstacleKind.BLOCK: C.BLOCK_DEPTH,
    ObstacleKind.LOW: C.LOW_DEPTH,
    ObstacleKind.HIGH: C.HIGH_DEPTH,
}

_ids = itertools.count(1)


@dataclass
class Obstacle:
    """A single collidable box on the track."""

    z: float
    lane: int
    kind: ObstacleKind
    id: int = field(default_factory=lambda: next(_ids))
    #: Set once the player has passed it, so it is only scored once.
    resolved: bool = False
    hit: bool = False

    @property
    def span(self) -> tuple[float, float]:
        return KIND_SPAN[self.kind]

    @property
    def depth(self) -> float:
        return KIND_DEPTH[self.kind]

    @property
    def z_min(self) -> float:
        return self.z - self.depth * 0.5

    @property
    def z_max(self) -> float:
        return self.z + self.depth * 0.5

    @property
    def required_action(self) -> Action:
        return KIND_ACTION[self.kind]

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return f"<Obstacle {self.kind.value} lane={self.lane} z={self.z:.1f}>"


@dataclass
class ObstacleGroup:
    """Obstacles that share a track position, i.e. one "wall" the player meets."""

    z: float
    #: lane index -> kind.  Missing lanes are free.
    lanes: dict[int, ObstacleKind]

    def actions(self) -> dict[int, Action]:
        return {
            lane: KIND_ACTION[self.lanes[lane]] if lane in self.lanes else Action.NONE
            for lane in range(C.LANE_COUNT)
        }

    def passable_lanes(self) -> set[int]:
        return {
            lane
            for lane, action in self.actions().items()
            if action is not Action.IMPOSSIBLE
        }

    def to_obstacles(self) -> list[Obstacle]:
        return [Obstacle(z=self.z, lane=lane, kind=kind) for lane, kind in sorted(self.lanes.items())]

    def signature(self) -> str:
        return "".join(
            self.lanes[i].value[0] if i in self.lanes else "."
            for i in range(C.LANE_COUNT)
        )
