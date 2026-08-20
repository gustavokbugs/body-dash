"""GameSession: modes, lives, goals, pause and tracking loss."""

import pytest

from bodydash.core import constants as C
from bodydash.core.events import GameEvent, MovementEvent, MovementType
from bodydash.core.levels import CAMPAIGN, GameMode, LevelGoal
from bodydash.core.session import SessionState, build_session
from bodydash.diagnostics.autopilot import Autopilot


def advance(session, seconds, dt=1 / 60, events=None):
    for _ in range(int(seconds / dt)):
        session.update(dt, list(events or []))


def test_endless_starts_running_immediately():
    session = build_session(GameMode.ENDLESS, seed=1)
    assert session.state is SessionState.RUNNING
    advance(session, 1.0)
    assert session.distance > 0
    assert session.obstacles


def test_endless_speeds_up_over_distance():
    session = build_session(GameMode.ENDLESS, seed=1)
    start = session.speed
    session.distance = 2000.0
    session.update(1 / 60)
    assert session.speed > start


def test_endless_speed_is_capped():
    session = build_session(GameMode.ENDLESS, seed=1)
    session.distance = 100000.0
    session.update(1 / 60)
    assert session.speed <= C.MAX_SPEED + 1e-6


def test_three_hits_end_the_run():
    session = build_session(GameMode.ENDLESS, seed=2)
    for _ in range(C.STARTING_LIVES):
        session.player.state.invulnerable_until = -1.0
        session.player.take_hit()
        session.update(1 / 60)
    assert session.state is SessionState.GAME_OVER
    assert session.result is not None
    assert session.result.lives_lost >= 0


def test_pause_freezes_the_world():
    session = build_session(GameMode.ENDLESS, seed=3)
    advance(session, 0.5)
    distance = session.distance
    session.pause()
    advance(session, 1.0)
    assert session.distance == pytest.approx(distance)
    session.resume()
    advance(session, 0.5)
    assert session.distance > distance


def test_movement_events_reach_the_player():
    session = build_session(GameMode.ENDLESS, seed=4)
    session.update(1 / 60, [MovementEvent(MovementType.RIGHT_STEP)])
    advance(session, 0.5)
    assert session.player.state.lane == C.LANE_RIGHT


def test_dodging_awards_score_and_counts_metrics():
    session = build_session(GameMode.ENDLESS, seed=5)
    bot = Autopilot()
    for _ in range(4000):
        session.update(1 / 60, bot.decide(session))
        if session.metrics.m.obstacles_dodged > 3:
            break
    assert session.metrics.m.obstacles_dodged > 3
    assert session.score.state.score > 0


def test_tracking_loss_pauses_and_recovers():
    session = build_session(GameMode.ENDLESS, seed=6)
    advance(session, 0.5)
    session.update(1 / 60, [MovementEvent(MovementType.TRACKING_LOST)])
    advance(session, session.config.tracking_grace + 0.2)
    assert session.state is SessionState.TRACKING_LOST
    distance = session.distance
    advance(session, 0.5)
    assert session.distance == pytest.approx(distance)

    session.update(1 / 60, [MovementEvent(MovementType.TRACKING_RECOVERED)])
    advance(session, session.config.resume_countdown + 0.3)
    assert session.state is SessionState.RUNNING
    advance(session, 0.3)
    assert session.distance > distance


def test_tracking_loss_is_recorded_in_the_metrics():
    session = build_session(GameMode.ENDLESS, seed=6)
    session.update(1 / 60, [MovementEvent(MovementType.TRACKING_LOST)])
    advance(session, 1.0)
    assert session.metrics.m.tracking_lost_events == 1
    assert session.metrics.m.tracking_lost_time > 0


@pytest.mark.parametrize("index", [1, 3, 5])
def test_distance_levels_complete_when_the_goal_is_reached(index):
    session = build_session(GameMode.LEVEL, level_index=index, seed=index)
    session.player.state.invulnerable_until = 1e9
    bot = Autopilot()
    for _ in range(200000):
        session.update(1 / 60, bot.decide(session))
        if session.finished:
            break
    assert session.state is SessionState.LEVEL_COMPLETE
    assert session.distance >= session.config.level.target


@pytest.mark.parametrize("index", [2, 4])
def test_time_levels_complete_when_the_clock_runs_out(index):
    session = build_session(GameMode.LEVEL, level_index=index, seed=index)
    session.player.state.invulnerable_until = 1e9
    bot = Autopilot()
    for _ in range(200000):
        session.update(1 / 60, bot.decide(session))
        if session.finished:
            break
    assert session.state is SessionState.LEVEL_COMPLETE
    assert session.elapsed >= session.config.level.target


def test_level_is_not_completed_without_lives():
    level = CAMPAIGN[0]
    session = build_session(GameMode.LEVEL, level_index=level.index, seed=1)
    session.distance = level.target + 10
    for _ in range(C.STARTING_LIVES):
        session.player.state.invulnerable_until = -1.0
        session.player.take_hit()
    session.update(1 / 60)
    assert session.state is SessionState.GAME_OVER


def test_campaign_has_both_goal_kinds_and_grows_in_difficulty():
    goals = {level.goal for level in CAMPAIGN}
    assert goals == {LevelGoal.DISTANCE, LevelGoal.TIME}
    difficulties = [level.end_difficulty for level in CAMPAIGN]
    assert difficulties == sorted(difficulties)


def test_snapshot_exposes_the_debug_fields():
    session = build_session(GameMode.ENDLESS, seed=7)
    advance(session, 0.3)
    snapshot = session.snapshot()
    for key in ("state", "lane", "vertical", "lives", "speed", "difficulty", "gen"):
        assert key in snapshot


def test_events_are_drained_once():
    session = build_session(GameMode.ENDLESS, seed=8)
    session.update(1 / 60, [MovementEvent(MovementType.JUMP)])
    first = session.drain_events()
    assert GameEvent.JUMPED in [e for e, _ in first]
    assert session.drain_events() == []
