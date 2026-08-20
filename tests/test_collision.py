"""Collision between the character state and obstacle boxes."""

from bodydash.core import collision, constants as C
from bodydash.core.obstacles import Obstacle, ObstacleKind
from bodydash.core.player import PlayerState, VerticalState


def player(lane=C.LANE_CENTER, vertical=VerticalState.GROUND, y=0.0, height=None):
    state = PlayerState(lane=lane, lane_pos=float(lane), vertical=vertical, y=y)
    state.height = height if height is not None else (
        C.PLAYER_CROUCH_HEIGHT if vertical is VerticalState.CROUCHING else C.PLAYER_STAND_HEIGHT
    )
    return state


def test_block_in_the_same_lane_is_a_hit():
    obstacle = Obstacle(z=10.0, lane=C.LANE_CENTER, kind=ObstacleKind.BLOCK)
    assert collision.check(player(), 10.0, obstacle) is not None


def test_block_in_another_lane_is_not_a_hit():
    obstacle = Obstacle(z=10.0, lane=C.LANE_LEFT, kind=ObstacleKind.BLOCK)
    assert collision.check(player(C.LANE_CENTER), 10.0, obstacle) is None


def test_low_barrier_is_cleared_at_the_apex_of_a_jump():
    obstacle = Obstacle(z=10.0, lane=C.LANE_CENTER, kind=ObstacleKind.LOW)
    assert collision.check(player(), 10.0, obstacle) is not None
    airborne = player(vertical=VerticalState.JUMPING, y=C.JUMP_HEIGHT)
    assert collision.check(airborne, 10.0, obstacle) is None


def test_low_barrier_still_hits_a_shallow_jump():
    obstacle = Obstacle(z=10.0, lane=C.LANE_CENTER, kind=ObstacleKind.LOW)
    shallow = player(vertical=VerticalState.JUMPING, y=0.20)
    assert collision.check(shallow, 10.0, obstacle) is not None


def test_high_barrier_is_cleared_by_crouching():
    obstacle = Obstacle(z=10.0, lane=C.LANE_CENTER, kind=ObstacleKind.HIGH)
    assert collision.check(player(), 10.0, obstacle) is not None
    crouched = player(vertical=VerticalState.CROUCHING)
    assert collision.check(crouched, 10.0, obstacle) is None


def test_high_barrier_hits_a_jumping_player():
    obstacle = Obstacle(z=10.0, lane=C.LANE_CENTER, kind=ObstacleKind.HIGH)
    airborne = player(vertical=VerticalState.JUMPING, y=C.JUMP_HEIGHT)
    assert collision.check(airborne, 10.0, obstacle) is not None


def test_no_collision_before_or_after_the_obstacle():
    obstacle = Obstacle(z=10.0, lane=C.LANE_CENTER, kind=ObstacleKind.BLOCK)
    assert collision.check(player(), 5.0, obstacle) is None
    assert collision.check(player(), 15.0, obstacle) is None


def test_completed_lane_change_clears_the_neighbouring_obstacle():
    obstacle = Obstacle(z=10.0, lane=C.LANE_CENTER, kind=ObstacleKind.BLOCK)
    assert collision.check(player(C.LANE_RIGHT), 10.0, obstacle) is None


def test_mid_lane_change_can_still_clip():
    obstacle = Obstacle(z=10.0, lane=C.LANE_CENTER, kind=ObstacleKind.BLOCK)
    sliding = player()
    sliding.lane_pos = 1.35  # part way towards the right lane
    assert collision.check(sliding, 10.0, obstacle) is not None


def test_already_hit_obstacles_do_not_hit_twice():
    obstacle = Obstacle(z=10.0, lane=C.LANE_CENTER, kind=ObstacleKind.BLOCK)
    obstacle.hit = True
    assert collision.check(player(), 10.0, obstacle) is None


def test_check_all_only_looks_at_nearby_obstacles():
    obstacles = [
        Obstacle(z=10.0, lane=C.LANE_CENTER, kind=ObstacleKind.BLOCK),
        Obstacle(z=200.0, lane=C.LANE_CENTER, kind=ObstacleKind.BLOCK),
    ]
    hits = collision.check_all(player(), 10.0, obstacles)
    assert len(hits) == 1
    assert hits[0].obstacle.z == 10.0
