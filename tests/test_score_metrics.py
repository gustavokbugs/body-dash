"""Score, combo and the fitness metrics engine."""

import pytest

from bodydash.core import constants as C
from bodydash.core.events import GameEvent
from bodydash.core.metrics import BodyProfile, MetricsAccumulator
from bodydash.core.score import ScoreKeeper


# --------------------------------------------------------------- score
def test_distance_awards_points():
    keeper = ScoreKeeper()
    keeper.add_distance(100.0)
    assert keeper.state.score == pytest.approx(100.0 * C.SCORE_PER_METER)


def test_dodges_award_points_and_build_a_combo():
    keeper = ScoreKeeper()
    for i in range(C.COMBO_STEP):
        keeper.register_dodge(i * 0.5)
    assert keeper.state.combo == C.COMBO_STEP
    assert keeper.state.multiplier == 2
    assert keeper.state.score > 0


def test_multiplier_is_capped():
    keeper = ScoreKeeper()
    for i in range(C.COMBO_STEP * (C.COMBO_MAX_MULTIPLIER + 4)):
        keeper.register_dodge(i * 0.1)
    assert keeper.state.multiplier == C.COMBO_MAX_MULTIPLIER


def test_hit_resets_the_combo():
    keeper = ScoreKeeper()
    for i in range(C.COMBO_STEP * 2):
        keeper.register_dodge(i * 0.1)
    keeper.register_hit()
    assert keeper.state.combo == 0
    assert keeper.state.multiplier == 1
    assert GameEvent.COMBO_LOST in [e for e, _ in keeper.events]


def test_combo_decays_after_the_grace_period():
    keeper = ScoreKeeper()
    keeper.register_dodge(0.0)
    keeper.update(C.COMBO_GRACE_TIME * 0.5)
    assert keeper.state.combo == 1
    keeper.update(C.COMBO_GRACE_TIME * 1.5)
    assert keeper.state.combo == 0


def test_best_combo_is_remembered():
    keeper = ScoreKeeper()
    for i in range(7):
        keeper.register_dodge(i * 0.1)
    keeper.register_hit()
    assert keeper.state.best_combo == 7


# ------------------------------------------------------------- metrics
def body():
    return BodyProfile(weight_kg=80.0, height_cm=180.0, age=30, sex="M")


def run_metrics(seconds=120.0, speed=10.0, steps=0):
    accumulator = MetricsAccumulator(body())
    dt = 1 / 60
    for i in range(int(seconds / dt)):
        accumulator.tick(dt, speed, moving=True)
        accumulator.add_distance(speed * dt)
    for i in range(steps):
        accumulator.on_step(i * (seconds / max(1, steps)), confidence=0.9)
    return accumulator.finalize(1000.0, 5)


def test_duration_and_distance_are_accumulated():
    metrics = run_metrics(60.0, 10.0)
    assert metrics.duration == pytest.approx(60.0, rel=0.02)
    assert metrics.distance == pytest.approx(600.0, rel=0.02)


def test_calories_are_plausible_for_a_two_minute_session():
    metrics = run_metrics(120.0, 10.0)
    # 2 minutes of moderate activity for an 80 kg adult: roughly 10-40 kcal
    assert 5.0 < metrics.calories < 60.0


def test_calories_scale_with_body_mass():
    light = MetricsAccumulator(BodyProfile(weight_kg=50.0))
    heavy = MetricsAccumulator(BodyProfile(weight_kg=110.0))
    for accumulator in (light, heavy):
        for _ in range(600):
            accumulator.tick(1 / 60, 10.0, True)
    assert heavy.finalize(0, 0).calories > light.finalize(0, 0).calories


def test_calories_scale_with_intensity():
    slow = MetricsAccumulator(body())
    fast = MetricsAccumulator(body())
    for _ in range(600):
        slow.tick(1 / 60, C.BASE_SPEED, True)
        fast.tick(1 / 60, C.MAX_SPEED, True)
    assert fast.finalize(0, 0).calories > slow.finalize(0, 0).calories


def test_detected_steps_are_used_when_plentiful():
    metrics = run_metrics(60.0, 10.0, steps=200)
    assert metrics.steps_source == "detected"
    assert metrics.steps == 200


def test_steps_fall_back_to_an_estimate_when_detection_is_sparse():
    metrics = run_metrics(60.0, 10.0, steps=2)
    assert metrics.steps_source == "estimated"
    assert metrics.steps > 0


def test_cadence_stays_in_a_human_range():
    for seconds in (10.0, 60.0, 300.0):
        metrics = run_metrics(seconds, 10.0)
        assert 0 < metrics.cadence_spm < 260, (seconds, metrics.cadence_spm)


def test_steps_do_not_depend_on_the_virtual_distance():
    """The track scrolls by itself, so distance says nothing about steps."""
    slow = run_metrics(60.0, C.BASE_SPEED)
    fast = run_metrics(60.0, C.MAX_SPEED)
    assert abs(slow.steps - fast.steps) < slow.steps  # same order of magnitude


def test_counters_are_recorded():
    accumulator = MetricsAccumulator(body())
    accumulator.tick(1.0, 10.0, True)
    accumulator.on_jump()
    accumulator.on_jump()
    accumulator.on_squat()
    accumulator.on_lateral()
    accumulator.on_dodge(3)
    accumulator.on_hit()
    metrics = accumulator.finalize(500.0, 9)
    assert (metrics.jumps, metrics.squats, metrics.lateral_moves) == (2, 1, 1)
    assert metrics.obstacles_dodged == 3
    assert metrics.obstacles_hit == 1 and metrics.lives_lost == 1
    assert metrics.best_combo == 9


def test_zero_duration_does_not_explode():
    metrics = MetricsAccumulator(body()).finalize(0.0, 0)
    assert metrics.calories == 0.0
    assert metrics.cadence_spm == 0.0
