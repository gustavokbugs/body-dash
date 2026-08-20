"""Shared fixtures.

Every test that touches disk gets its own throwaway data directory, so the
suite never sees (or damages) a real player's profile.
"""

import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))


@pytest.fixture()
def data_dir(tmp_path, monkeypatch):
    target = tmp_path / "data"
    target.mkdir()
    monkeypatch.setenv("BODYDASH_HOME", str(target))
    return target


@pytest.fixture()
def db(data_dir):
    from bodydash.data.db import open_database

    database = open_database()
    yield database
    database.close()


@pytest.fixture()
def repos(db):
    from bodydash.data.profiles import ProfileRepository
    from bodydash.data.runs import RunRepository

    return ProfileRepository(db), RunRepository(db)


@pytest.fixture()
def calibrated_recognizer():
    """A recogniser calibrated against the synthetic neutral stance."""
    from bodydash.pose.calibration import CalibrationSession
    from bodydash.pose.fake_provider import FakePoseProvider
    from bodydash.pose.recognizer import MovementRecognizer

    provider = FakePoseProvider([], fps=60.0)
    session = CalibrationSession.create("quick")
    t = 0.0
    while not session.done:
        session.feed(provider.frame_at(t))
        t += 1 / 60
    return MovementRecognizer(session.result), session.result


def feed(recognizer, provider, start: float, end: float, fps: float = 60.0):
    """Push a slice of a scripted provider through a recogniser."""
    events = []
    t = start
    step = 1.0 / fps
    while t < end:
        events.extend(recognizer.update(provider.frame_at(t), t))
        t += step
    return events


def types(events):
    return [e.type.value for e in events]
