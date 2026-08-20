"""Collision between the virtual character and the obstacles.

Collision is evaluated on the *character state* (lane position, feet
height, body height) -- never on a 3D reconstruction of the real player.
That keeps the physics deterministic and testable with a fake pose source.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import constants as C
from .obstacles import Obstacle
from .player import PlayerState

#: Half width of an obstacle box.  Slightly smaller than half the lane
#: pitch so that a completed lane change always clears.
OBSTACLE_HALF_WIDTH = 0.78


@dataclass(frozen=True)
class Hit:
    obstacle: Obstacle
    penetration: float


def lateral_overlap(state: PlayerState, obstacle: Obstacle) -> float:
    """Signed overlap (meters) between player and obstacle on the X axis."""
    ox = C.LANE_X[obstacle.lane]
    dx = abs(state.x - ox)
    return (C.PLAYER_HALF_WIDTH + OBSTACLE_HALF_WIDTH) - dx


def vertical_overlap(state: PlayerState, obstacle: Obstacle) -> float:
    lo, hi = obstacle.span
    return min(state.top, hi) - max(state.bottom, lo)


def depth_overlap(player_z: float, obstacle: Obstacle) -> float:
    lo = player_z - C.PLAYER_HALF_DEPTH
    hi = player_z + C.PLAYER_HALF_DEPTH
    return min(hi, obstacle.z_max) - max(lo, obstacle.z_min)


def check(state: PlayerState, player_z: float, obstacle: Obstacle) -> Hit | None:
    """Return a :class:`Hit` when the boxes intersect on all three axes."""
    if obstacle.hit:
        return None
    dz = depth_overlap(player_z, obstacle)
    if dz <= 0.0:
        return None
    dx = lateral_overlap(state, obstacle)
    if dx <= 0.0:
        return None
    dy = vertical_overlap(state, obstacle)
    if dy <= 0.0:
        return None
    return Hit(obstacle=obstacle, penetration=min(dx, dy, dz))


def check_all(
    state: PlayerState, player_z: float, obstacles: list[Obstacle]
) -> list[Hit]:
    hits = []
    for obstacle in obstacles:
        if obstacle.z_max < player_z - 2.0 or obstacle.z_min > player_z + 3.0:
            continue
        hit = check(state, player_z, obstacle)
        if hit is not None:
            hits.append(hit)
    return hits
