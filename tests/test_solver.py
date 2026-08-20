"""The solvability prover."""

from bodydash.core import constants as C
from bodydash.core.obstacles import ObstacleGroup, ObstacleKind
from bodydash.core.solver import min_solvable_speed, solve_chunk

B, L, H = ObstacleKind.BLOCK, ObstacleKind.LOW, ObstacleKind.HIGH


def chunk(*steps, z0=60.0):
    return [ObstacleGroup(z=z0 + dz, lanes=dict(lanes)) for dz, lanes in steps]


def entry(groups, speed):
    return min(g.z for g in groups) - C.MIN_REACTION_TIME * speed - 6.0


def test_free_track_is_solvable():
    groups = chunk((0.0, {}))
    assert solve_chunk(groups, 10.0, entry_z=entry(groups, 10.0)).solvable


def test_three_blocked_lanes_is_impossible():
    groups = chunk((0.0, {0: B, 1: B, 2: B}))
    result = solve_chunk(groups, 10.0, entry_z=entry(groups, 10.0))
    assert not result.solvable
    assert "unreachable" in result.reason


def test_single_gap_is_solvable():
    groups = chunk((0.0, {0: B, 1: B}))
    assert solve_chunk(groups, 12.0, entry_z=entry(groups, 12.0)).solvable


def test_vertical_wall_is_solvable():
    for kind in (L, H):
        groups = chunk((0.0, {0: kind, 1: kind, 2: kind}))
        assert solve_chunk(groups, 12.0, entry_z=entry(groups, 12.0)).solvable


def test_obstacle_too_close_is_rejected():
    groups = chunk((0.0, {0: B, 1: B}), z0=10.0)
    # entering right on top of it leaves no reaction time
    assert not solve_chunk(groups, 12.0, entry_z=9.5).solvable


def test_two_walls_too_close_together_are_rejected():
    groups = chunk((0.0, {0: B, 1: B}), (2.0, {1: B, 2: B}))
    assert not solve_chunk(groups, 12.0, entry_z=entry(groups, 12.0)).solvable


def test_the_same_walls_are_fine_when_spread_out():
    groups = chunk((0.0, {0: B, 1: B}), (30.0, {1: B, 2: B}))
    assert solve_chunk(groups, 12.0, entry_z=entry(groups, 12.0)).solvable


def test_faster_speed_makes_a_chunk_harder():
    groups = chunk((0.0, {0: B, 1: B}), (14.0, {1: B, 2: B}))
    slow = solve_chunk(groups, 6.0, entry_z=entry(groups, 6.0)).solvable
    fast = solve_chunk(groups, 25.0, entry_z=entry(groups, 25.0)).solvable
    assert slow and not fast


def test_min_solvable_speed_is_monotone():
    groups = chunk((0.0, {0: B, 1: B}), (25.0, {1: B, 2: B}))
    limit = min_solvable_speed(groups)
    assert limit > 0
    assert solve_chunk(groups, limit * 0.9, entry_z=entry(groups, limit * 0.9)).solvable
    assert not solve_chunk(groups, limit * 1.3, entry_z=entry(groups, limit * 1.3)).solvable


def test_entry_state_matters():
    """A chunk reachable from any lane may be unreachable from a busy state."""
    groups = chunk((0.0, {0: B, 1: B}))
    speed = 14.0
    z0 = entry(groups, speed)
    assert solve_chunk(groups, speed, entry_z=z0).solvable
    # the player only becomes free long after the chunk starts
    busy = {2: groups[0].z / speed + 2.0}
    assert not solve_chunk(groups, speed, entry_lanes=busy, entry_z=z0).solvable


def test_exit_lanes_are_reported():
    groups = chunk((0.0, {0: B, 1: B}))
    result = solve_chunk(groups, 10.0, entry_z=entry(groups, 10.0))
    assert set(result.exit_lanes) == {2}
