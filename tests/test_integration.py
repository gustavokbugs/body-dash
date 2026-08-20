"""Integration: a competent player must be able to survive the game.

The autopilot uses only the public movement events, so if it can clear
kilometres of track without losing a life then generation, collision, the
player state machine and the solver all agree with each other.
"""

import pytest

from bodydash.core import constants as C
from bodydash.core.events import MovementEvent, MovementType
from bodydash.core.levels import CAMPAIGN, GameMode
from bodydash.core.session import SessionState, build_session
from bodydash.diagnostics.autopilot import Autopilot


def play(session, distance_limit=3000.0, max_frames=250000, dt=1 / 90, running=False):
    bot = Autopilot()
    frames = 0
    while not session.finished and session.distance < distance_limit and frames < max_frames:
        events = bot.decide(session)
        if running:
            events.append(
                MovementEvent(
                    MovementType.RUNNING,
                    timestamp=session.player.state.time,
                    data={"intensity": 1.0},
                )
            )
        session.update(dt, events)
        frames += 1
    return session


@pytest.mark.parametrize("seed", range(6))
def test_the_bot_clears_three_kilometres_untouched(seed):
    session = play(build_session(GameMode.ENDLESS, seed=seed))
    assert session.distance >= 3000.0
    assert session.lives == C.STARTING_LIVES, session.snapshot()
    assert session.metrics.m.obstacles_dodged > 100


@pytest.mark.parametrize("seed", [11, 12])
def test_the_bot_survives_at_top_speed_with_the_running_bonus(seed):
    session = build_session(GameMode.ENDLESS, seed=seed, running_locomotion=True)
    play(session, distance_limit=4000.0, running=True)
    assert session.speed > C.MAX_SPEED  # the bonus really was applied
    assert session.lives == C.STARTING_LIVES, session.snapshot()


@pytest.mark.parametrize("level", CAMPAIGN, ids=[f"L{l.index:02d}" for l in CAMPAIGN])
def test_every_campaign_level_is_beatable(level):
    session = build_session(GameMode.LEVEL, level_index=level.index, seed=level.index * 13)
    play(session, distance_limit=1e9, dt=1 / 60)
    assert session.state is SessionState.LEVEL_COMPLETE, session.snapshot()
    assert session.lives >= 1


def test_a_passive_player_eventually_loses():
    """Doing nothing must not be a winning strategy."""
    session = build_session(GameMode.ENDLESS, seed=99)
    for _ in range(20000):
        session.update(1 / 60)
        if session.finished:
            break
    assert session.state is SessionState.GAME_OVER


def test_the_generator_never_falls_back_during_a_long_run():
    session = play(build_session(GameMode.ENDLESS, seed=21), distance_limit=5000.0)
    assert session.generator.stats.fallbacks == 0
    assert session.generator.stats.accepted > 50


def test_metrics_of_a_full_run_are_coherent():
    session = play(build_session(GameMode.ENDLESS, seed=31), distance_limit=2000.0)
    metrics = session.metrics.finalize(session.score.state.score, session.score.state.best_combo)
    assert metrics.duration > 60
    assert metrics.distance >= 2000.0
    assert metrics.calories > 0
    assert 0 < metrics.cadence_spm < 260
    assert metrics.jumps + metrics.squats + metrics.lateral_moves > 20
    assert metrics.obstacles_dodged > metrics.obstacles_hit
