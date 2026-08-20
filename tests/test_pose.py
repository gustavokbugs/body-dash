"""Pose pipeline: features, calibration and movement recognition."""

import pytest

from conftest import feed, types
from bodydash.core.events import MovementType
from bodydash.pose.calibration import Calibration, CalibrationSession
from bodydash.pose.fake_provider import FakePoseProvider, ManualPoseProvider
from bodydash.pose.features import extract_features
from bodydash.pose.provider import LM, PoseFrame
from bodydash.pose.recognizer import MovementRecognizer, RecognizerConfig
from bodydash.pose.synthetic import BodyPose, make_frame


# ------------------------------------------------------------- features
def test_features_are_extracted_from_a_neutral_body():
    frame = make_frame(BodyPose(), 0.0)
    features = extract_features(frame)
    assert features is not None
    assert 0.0 < features.shoulder_width < 0.5
    assert features.hip_y > features.shoulder_y  # y grows downwards
    assert features.ankle_y > features.hip_y


def test_untracked_frames_have_no_features():
    assert extract_features(PoseFrame.empty(0.0)) is None


def test_crouching_lowers_the_body_anchor():
    stand = extract_features(make_frame(BodyPose(), 0.0))
    crouch = extract_features(make_frame(BodyPose(crouch=1.0), 0.0))
    assert crouch.body_y > stand.body_y


def test_jumping_raises_the_body_anchor():
    stand = extract_features(make_frame(BodyPose(), 0.0))
    jump = extract_features(make_frame(BodyPose(lift=1.0), 0.0))
    assert jump.body_y < stand.body_y


def test_stepping_moves_the_hips_sideways():
    centre = extract_features(make_frame(BodyPose(), 0.0))
    left = extract_features(make_frame(BodyPose(lateral=1.0), 0.0))
    right = extract_features(make_frame(BodyPose(lateral=-1.0), 0.0))
    assert left.hip_x > centre.hip_x > right.hip_x


def test_features_survive_missing_ankles():
    pose = BodyPose()
    frame = make_frame(pose, 0.0)
    frame.points[LM.LEFT_ANKLE][3] = 0.0
    frame.points[LM.RIGHT_ANKLE][3] = 0.0
    assert extract_features(frame) is not None


# ---------------------------------------------------------- calibration
def test_quick_calibration_measures_the_body(calibrated_recognizer):
    _, calibration = calibrated_recognizer
    assert calibration.is_valid()
    assert calibration.mode == "quick"
    assert calibration.samples > 10
    assert calibration.quality > 0.5
    assert 0.05 < calibration.shoulder_width < 0.4


def test_full_calibration_derives_thresholds_from_the_player():
    from bodydash.pose.synthetic import Action

    script = [
        Action("left", 2.4, 1.2),
        Action("right", 5.4, 1.2),
        Action("jump", 8.4, 0.6),
        Action("squat", 11.4, 0.8, hold=0.4),
    ]
    provider = FakePoseProvider(script, fps=60.0)
    session = CalibrationSession.create("full")
    t = 0.0
    while not session.done and t < 40.0:
        session.feed(provider.frame_at(t))
        t += 1 / 60
    calibration = session.result
    assert calibration.is_valid()
    assert calibration.mode == "full"
    assert 0.2 < calibration.step_threshold < 1.0
    assert 0.05 < calibration.jump_threshold < 0.5
    assert 0.1 < calibration.squat_threshold < 0.8


def test_calibration_round_trips_through_a_dict(calibrated_recognizer):
    _, calibration = calibrated_recognizer
    restored = Calibration.from_dict(calibration.as_dict())
    assert restored.as_dict() == calibration.as_dict()


def test_calibration_ignores_unknown_keys():
    restored = Calibration.from_dict({"center_x": 0.4, "bogus": 123})
    assert restored.center_x == 0.4


def test_skipping_every_stage_yields_an_invalid_calibration():
    session = CalibrationSession.create("full")
    for _ in range(10):
        session.skip_stage()
    assert session.done
    assert not session.result.is_valid()


# ----------------------------------------------------------- recogniser
SCRIPT_START = 3.0


def scripted(kind, **kwargs):
    from bodydash.pose.synthetic import Action

    return FakePoseProvider([Action(kind, SCRIPT_START, **kwargs)], fps=60.0)


@pytest.mark.parametrize(
    "kind,expected",
    [("left", MovementType.LEFT_STEP), ("right", MovementType.RIGHT_STEP)],
)
def test_lateral_steps_are_recognised(calibrated_recognizer, kind, expected):
    recognizer, _ = calibrated_recognizer
    provider = scripted(kind, duration=0.5)
    events = feed(recognizer, provider, 0.0, 6.0)
    detected = [e for e in events if e.type is expected]
    assert len(detected) == 1
    assert detected[0].confidence > 0.5


def test_a_single_step_does_not_fire_twice(calibrated_recognizer):
    recognizer, _ = calibrated_recognizer
    provider = scripted("left", duration=0.9)
    events = feed(recognizer, provider, 0.0, 8.0)
    assert types(events).count("LEFT_STEP") == 1


def test_jump_is_recognised(calibrated_recognizer):
    recognizer, _ = calibrated_recognizer
    provider = scripted("jump", duration=0.45)
    events = feed(recognizer, provider, 0.0, 6.0)
    assert types(events).count("JUMP") == 1


def test_squat_is_recognised_and_released(calibrated_recognizer):
    recognizer, _ = calibrated_recognizer
    provider = scripted("squat", duration=0.5, hold=0.5)
    names = types(feed(recognizer, provider, 0.0, 6.0))
    assert "SQUAT" in names
    assert names.count("SQUAT_END") == 1


def test_running_in_place_produces_steps_not_jumps(calibrated_recognizer):
    recognizer, _ = calibrated_recognizer
    provider = scripted("run", duration=4.0, cadence=150)
    events = feed(recognizer, provider, 0.0, 8.0)
    names = types(events)
    assert names.count("JUMP") == 0
    assert names.count("SQUAT") == 0
    assert names.count("STEP") >= 5
    running = [e for e in events if e.type is MovementType.RUNNING]
    assert running and running[-1].data["cadence"] > 80


def test_standing_still_produces_no_movement(calibrated_recognizer):
    recognizer, _ = calibrated_recognizer
    provider = FakePoseProvider([], fps=60.0)
    names = types(feed(recognizer, provider, 0.0, 10.0))
    for movement in ("LEFT_STEP", "RIGHT_STEP", "JUMP", "SQUAT", "TRACKING_LOST"):
        assert movement not in names


@pytest.mark.parametrize("noise", [0.0, 0.004, 0.008])
def test_recognition_is_robust_to_landmark_noise(noise):
    from bodydash.pose.synthetic import Action

    script = [
        Action("left", 3.0, 0.5),
        Action("right", 4.5, 0.5),
        Action("jump", 6.0, 0.45),
        Action("squat", 8.0, 0.5, hold=0.5),
    ]
    provider = FakePoseProvider(script, fps=60.0, noise=noise)
    session = CalibrationSession.create("quick")
    t = 0.0
    while not session.done:
        session.feed(provider.frame_at(t))
        t += 1 / 60
    recognizer = MovementRecognizer(session.result)
    names = types(feed(recognizer, provider, 0.0, 12.0))
    assert names.count("LEFT_STEP") == 1
    assert names.count("RIGHT_STEP") == 1
    assert names.count("JUMP") == 1
    assert names.count("SQUAT_END") == 1


def test_tracking_is_lost_and_recovered(calibrated_recognizer):
    from bodydash.pose.synthetic import Action

    recognizer, _ = calibrated_recognizer
    provider = FakePoseProvider([Action("lost", 3.0, 2.0)], fps=60.0)
    names = types(feed(recognizer, provider, 0.0, 8.0))
    assert names.count("TRACKING_LOST") == 1
    assert names.count("TRACKING_RECOVERED") == 2  # initial acquisition + recovery


def test_a_render_tick_without_a_new_frame_is_not_a_loss(calibrated_recognizer):
    """The render loop runs faster than the camera; that is normal."""
    recognizer, _ = calibrated_recognizer
    provider = FakePoseProvider([], fps=30.0)
    events = []
    t = 0.0
    for i in range(600):  # 10 s at 60 Hz, camera only every other tick
        frame = provider.frame_at(t) if i % 2 == 0 else None
        events.extend(recognizer.update(frame, t))
        t += 1 / 60
    assert "TRACKING_LOST" not in types(events)
    assert recognizer.tracking_ok


def test_a_long_camera_silence_is_a_loss(calibrated_recognizer):
    recognizer, _ = calibrated_recognizer
    provider = FakePoseProvider([], fps=60.0)
    events = feed(recognizer, provider, 0.0, 2.0)
    assert recognizer.tracking_ok
    t = 2.0
    for _ in range(120):
        events.extend(recognizer.update(None, t))
        t += 1 / 60
    assert "TRACKING_LOST" in types(events)


def test_inverted_lateral_setting_swaps_the_sides(calibrated_recognizer):
    _, calibration = calibrated_recognizer
    recognizer = MovementRecognizer(calibration, RecognizerConfig(invert_lateral=True))
    provider = scripted("left", duration=0.5)
    names = types(feed(recognizer, provider, 0.0, 6.0))
    assert "RIGHT_STEP" in names
    assert "LEFT_STEP" not in names


def test_manual_provider_supports_frame_by_frame_control():
    provider = ManualPoseProvider(fps=60.0)
    provider.start()
    provider.set(BodyPose(crouch=1.0))
    frame = provider.poll()
    assert frame is not None and frame.tracked
    provider.set(BodyPose(), tracked=False)
    assert provider.poll().tracked is False
    provider.stop()
    assert provider.poll() is None
