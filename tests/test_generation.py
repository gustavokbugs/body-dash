"""Procedural generation: variety with a hard safety guarantee."""

import pytest

from bodydash.core import constants as C
from bodydash.core.generation import ObstacleGenerator, validate_library
from bodydash.core.obstacles import Action, ObstacleKind
from bodydash.core.patterns import LIBRARY, patterns_for_difficulty
from bodydash.core.solver import solve_chunk


def group_obstacles(obstacles):
    """Rebuild lane->kind groups from a flat obstacle list."""
    groups: dict[float, dict[int, ObstacleKind]] = {}
    for obstacle in obstacles:
        groups.setdefault(round(obstacle.z, 3), {})[obstacle.lane] = obstacle.kind
    return [(z, groups[z]) for z in sorted(groups)]


def test_the_whole_pattern_library_is_solvable_at_top_speed():
    assert validate_library(C.MAX_SPEED) == []
    assert validate_library(C.MAX_SPEED + C.RUN_SPEED_BONUS) == []


def test_pattern_difficulties_are_in_range():
    assert all(0.0 <= p.difficulty <= 1.0 for p in LIBRARY)


def test_difficulty_selection_never_returns_empty():
    for d in (0.0, 0.25, 0.5, 0.75, 1.0):
        assert patterns_for_difficulty(d)


@pytest.mark.parametrize("seed", range(6))
def test_generated_groups_are_never_fully_blocked(seed):
    generator = ObstacleGenerator(seed=seed, difficulty=0.9)
    obstacles = generator.generate_until(4000.0, C.MAX_SPEED)
    for _, lanes in group_obstacles(obstacles):
        blocked = [k for k in lanes.values() if k is ObstacleKind.BLOCK]
        assert len(blocked) < C.LANE_COUNT
        assert len(lanes) <= C.LANE_COUNT


@pytest.mark.parametrize("seed", range(6))
@pytest.mark.parametrize("difficulty", [0.0, 0.5, 1.0])
def test_every_generated_group_leaves_a_passable_lane(seed, difficulty):
    generator = ObstacleGenerator(seed=seed, difficulty=difficulty)
    obstacles = generator.generate_until(3000.0, C.MAX_SPEED)
    assert obstacles
    for _, lanes in group_obstacles(obstacles):
        actions = {
            lane: (
                Action.IMPOSSIBLE
                if lanes.get(lane) is ObstacleKind.BLOCK
                else Action.NONE
            )
            for lane in range(C.LANE_COUNT)
        }
        assert any(a is not Action.IMPOSSIBLE for a in actions.values())


@pytest.mark.parametrize("seed", range(4))
def test_the_whole_generated_track_is_provably_solvable(seed):
    """Not just each chunk: the full stream, end to end, at max speed."""
    from bodydash.core.obstacles import ObstacleGroup

    generator = ObstacleGenerator(seed=seed, difficulty=1.0)
    obstacles = generator.generate_until(3000.0, C.MAX_SPEED)
    groups = [ObstacleGroup(z=z, lanes=lanes) for z, lanes in group_obstacles(obstacles)]
    entry_z = groups[0].z - C.MIN_REACTION_TIME * C.MAX_SPEED - 6.0
    result = solve_chunk(groups, C.MAX_SPEED, entry_z=entry_z)
    assert result.solvable, result.reason


def test_obstacles_start_far_enough_ahead():
    generator = ObstacleGenerator(seed=1)
    obstacles = generator.generate_until(300.0, C.BASE_SPEED)
    first = min(o.z for o in obstacles)
    assert first >= C.BASE_SPEED * C.MIN_REACTION_TIME


def test_difficulty_increases_obstacle_density():
    easy = ObstacleGenerator(seed=7, difficulty=0.05).generate_until(3000.0, C.BASE_SPEED)
    hard = ObstacleGenerator(seed=7, difficulty=0.95).generate_until(3000.0, C.BASE_SPEED)
    assert len(hard) > len(easy)


def test_generator_is_deterministic_for_a_seed():
    a = ObstacleGenerator(seed=42, difficulty=0.6).generate_until(2000.0, 12.0)
    b = ObstacleGenerator(seed=42, difficulty=0.6).generate_until(2000.0, 12.0)
    assert [(o.z, o.lane, o.kind) for o in a] == [(o.z, o.lane, o.kind) for o in b]


def test_generator_does_not_fall_back_in_normal_conditions():
    generator = ObstacleGenerator(seed=3, difficulty=0.8)
    generator.generate_until(4000.0, C.MAX_SPEED)
    assert generator.stats.fallbacks == 0
    assert generator.stats.accepted > 20


def test_reset_clears_state():
    generator = ObstacleGenerator(seed=5, difficulty=0.5)
    generator.generate_until(1000.0, 10.0)
    generator.reset(seed=5, difficulty=0.5)
    assert generator.cursor == 40.0
    assert generator.stats.accepted == 0
