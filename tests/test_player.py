"""PlayerController state machine."""

import pytest

from bodydash.core import constants as C
from bodydash.core.events import MovementEvent, MovementType
from bodydash.core.player import PlayerController, VerticalState


def advance(controller, seconds, dt=1 / 120):
    steps = int(seconds / dt)
    for _ in range(steps):
        controller.update(dt)


def test_starts_in_the_centre_lane():
    controller = PlayerController()
    assert controller.state.lane == C.LANE_CENTER
    assert controller.state.vertical is VerticalState.GROUND
    assert controller.state.lives == C.STARTING_LIVES


@pytest.mark.parametrize(
    "movement,expected",
    [(MovementType.LEFT_STEP, C.LANE_LEFT), (MovementType.RIGHT_STEP, C.LANE_RIGHT)],
)
def test_single_step_changes_lane(movement, expected):
    controller = PlayerController()
    controller.handle(MovementEvent(movement))
    advance(controller, C.LANE_CHANGE_TIME * 1.2)
    assert controller.state.lane == expected
    assert controller.state.x == pytest.approx(C.LANE_X[expected], abs=1e-3)


def test_player_stays_in_the_lane_after_the_step():
    controller = PlayerController()
    controller.handle(MovementEvent(MovementType.RIGHT_STEP))
    advance(controller, 3.0)
    assert controller.state.lane == C.LANE_RIGHT


def test_cannot_leave_the_track():
    controller = PlayerController()
    for _ in range(5):
        controller.handle(MovementEvent(MovementType.LEFT_STEP))
        advance(controller, C.LANE_CHANGE_TIME * 1.2)
    assert controller.state.lane == C.LANE_LEFT
    assert controller.state.lane_pos == pytest.approx(0.0)


def test_two_steps_cross_the_whole_track():
    controller = PlayerController()
    controller.handle(MovementEvent(MovementType.LEFT_STEP))
    advance(controller, C.LANE_CHANGE_TIME * 1.2)
    controller.handle(MovementEvent(MovementType.RIGHT_STEP))
    advance(controller, C.LANE_CHANGE_TIME * 1.2)
    controller.handle(MovementEvent(MovementType.RIGHT_STEP))
    advance(controller, C.LANE_CHANGE_TIME * 1.2)
    assert controller.state.lane == C.LANE_RIGHT


def test_jump_arc_rises_and_lands():
    controller = PlayerController()
    controller.handle(MovementEvent(MovementType.JUMP))
    advance(controller, C.JUMP_DURATION * 0.5)
    assert controller.state.vertical is VerticalState.JUMPING
    assert controller.state.y == pytest.approx(C.JUMP_HEIGHT, abs=0.02)
    advance(controller, C.JUMP_DURATION * 0.6)
    assert controller.state.vertical is VerticalState.GROUND
    assert controller.state.y == pytest.approx(0.0)


def test_jump_is_ignored_while_airborne():
    controller = PlayerController()
    assert controller.handle(MovementEvent(MovementType.JUMP)) is True
    advance(controller, 0.2)
    assert controller.handle(MovementEvent(MovementType.JUMP)) is False


def test_crouch_lowers_the_body_then_stands_up():
    controller = PlayerController()
    controller.handle(MovementEvent(MovementType.SQUAT))
    advance(controller, 0.2)
    assert controller.state.vertical is VerticalState.CROUCHING
    assert controller.state.height == pytest.approx(C.PLAYER_CROUCH_HEIGHT, abs=0.02)
    advance(controller, C.CROUCH_DURATION)
    assert controller.state.vertical is VerticalState.GROUND
    assert controller.state.height == pytest.approx(C.PLAYER_STAND_HEIGHT)


def test_crouch_released_early_still_honours_the_minimum_hold():
    controller = PlayerController()
    controller.handle(MovementEvent(MovementType.SQUAT))
    controller.handle(MovementEvent(MovementType.SQUAT_END))
    advance(controller, C.CROUCH_MIN_TIME * 0.5)
    assert controller.state.vertical is VerticalState.CROUCHING
    advance(controller, C.CROUCH_MIN_TIME)
    assert controller.state.vertical is VerticalState.GROUND


def test_cannot_crouch_while_jumping():
    controller = PlayerController()
    controller.handle(MovementEvent(MovementType.JUMP))
    advance(controller, 0.1)
    assert controller.handle(MovementEvent(MovementType.SQUAT)) is False


def test_hit_removes_a_life_and_grants_invulnerability():
    controller = PlayerController()
    assert controller.take_hit() is True
    assert controller.state.lives == C.STARTING_LIVES - 1
    assert controller.state.is_invulnerable()
    # a second hit inside the window is ignored
    assert controller.take_hit() is False
    assert controller.state.lives == C.STARTING_LIVES - 1


def test_invulnerability_expires():
    controller = PlayerController()
    controller.take_hit()
    advance(controller, C.INVULNERABILITY_TIME * 1.05)
    assert not controller.state.is_invulnerable()
    assert controller.take_hit() is True


def test_third_hit_ends_the_game():
    from bodydash.core.events import GameEvent

    controller = PlayerController()
    for _ in range(C.STARTING_LIVES):
        controller.state.invulnerable_until = -1.0
        controller.take_hit()
    assert controller.state.lives == 0
    assert not controller.state.is_alive()
    assert GameEvent.GAME_OVER in [e for e, _ in controller.events]
