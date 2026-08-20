"""The playable tutorial."""

import pytest

from bodydash.core.events import GameEvent, MovementEvent, MovementType
from bodydash.core.tutorial import TutorialRunner

EXPECTED = {
    "RIGHT_STEP": MovementType.RIGHT_STEP,
    "LEFT_STEP": MovementType.LEFT_STEP,
    "JUMP": MovementType.JUMP,
    "SQUAT": MovementType.SQUAT,
}


def play(delay_frames: int = 0, dt: float = 1 / 60, limit: int = 60000) -> TutorialRunner:
    tutorial = TutorialRunner()
    pending = None
    for frame in range(limit):
        if tutorial.completed:
            break
        events = []
        step = tutorial.current
        if tutorial.frozen and step is not None and step.key in EXPECTED:
            if pending is None:
                pending = frame + delay_frames
            elif frame >= pending:
                events = [MovementEvent(EXPECTED[step.key])]
                pending = None
        tutorial.update(dt, events)
    return tutorial


def test_tutorial_freezes_the_world_until_the_movement_is_made():
    tutorial = TutorialRunner()
    for _ in range(4000):
        tutorial.update(1 / 60)
        if tutorial.frozen:
            break
    assert tutorial.frozen
    distance = tutorial.session.player_z
    for _ in range(300):
        tutorial.update(1 / 60)
    assert tutorial.session.player_z == pytest.approx(distance)
    assert tutorial.current.key == "RIGHT_STEP"


def test_the_correct_movement_unfreezes_it():
    tutorial = TutorialRunner()
    for _ in range(4000):
        tutorial.update(1 / 60)
        if tutorial.frozen:
            break
    tutorial.update(1 / 60, [MovementEvent(MovementType.RIGHT_STEP)])
    assert not tutorial.frozen
    assert tutorial.steps[0].done


def test_a_wrong_movement_does_not_unfreeze_it():
    tutorial = TutorialRunner()
    for _ in range(4000):
        tutorial.update(1 / 60)
        if tutorial.frozen:
            break
    tutorial.update(1 / 60, [MovementEvent(MovementType.JUMP)])
    assert tutorial.frozen


@pytest.mark.parametrize("delay", [0, 5, 12])
def test_a_player_who_follows_the_instructions_finishes_unharmed(delay):
    tutorial = play(delay)
    assert tutorial.completed
    assert all(step.done for step in tutorial.steps)
    assert tutorial.session.lives == 3
    assert tutorial.session.metrics.m.obstacles_hit == 0


def test_every_skill_is_taught():
    tutorial = TutorialRunner()
    keys = {step.key for step in tutorial.steps}
    assert {"LEFT_STEP", "RIGHT_STEP", "JUMP", "SQUAT", "LIVES", "RUN"} <= keys


def test_informational_steps_advance_on_their_own():
    tutorial = play()
    lives_step = next(s for s in tutorial.steps if s.key == "LIVES")
    assert lives_step.done


def test_the_tutorial_can_be_skipped():
    tutorial = TutorialRunner()
    tutorial.skip()
    assert tutorial.completed
    assert all(step.done for step in tutorial.steps)
    assert GameEvent.TUTORIAL_DONE in [e for e, _ in tutorial.session.events]


def test_the_tutorial_never_ends_in_game_over():
    tutorial = TutorialRunner()
    for _ in range(6000):
        tutorial.update(1 / 60)  # a player who does nothing at all
        if tutorial.completed:
            break
    assert tutorial.session.state.value != "GAME_OVER"
    assert tutorial.session.lives >= 1


def test_the_tutorial_can_be_replayed():
    tutorial = play()
    assert tutorial.completed
    tutorial.restart()
    assert not tutorial.completed
    assert not any(step.done for step in tutorial.steps)
