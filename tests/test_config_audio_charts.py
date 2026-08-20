"""Settings file, generated sound effects and history charts."""

import json

import pytest

from bodydash.data import config as config_module
from bodydash.data import paths


# ------------------------------------------------------------- settings
def test_defaults_are_used_when_no_file_exists(data_dir):
    settings = config_module.load()
    assert settings.window_width >= 800
    assert settings.camera_index == -1


def test_settings_round_trip(data_dir):
    settings = config_module.load()
    settings.fullscreen = True
    settings.sfx_volume = 0.35
    settings.camera_index = 2
    config_module.save(settings)

    reloaded = config_module.load()
    assert reloaded.fullscreen is True
    assert reloaded.sfx_volume == pytest.approx(0.35)
    assert reloaded.camera_index == 2


def test_out_of_range_values_are_clamped(data_dir):
    settings = config_module.load()
    settings.sfx_volume = 12.0
    settings.window_width = 10
    settings.log_level = "SHOUT"
    settings.pose_backend = "magic"
    config_module.save(settings)
    reloaded = config_module.load()
    assert reloaded.sfx_volume == 1.0
    assert reloaded.window_width >= 800
    assert reloaded.log_level == "INFO"
    assert reloaded.pose_backend == "auto"


def test_a_corrupt_settings_file_falls_back_to_the_backup(data_dir):
    settings = config_module.load()
    settings.fov = 88.0
    config_module.save(settings)
    settings.fov = 61.0
    config_module.save(settings)  # writes .bak with fov 88

    paths.config_path().write_text("{ this is not json", encoding="utf-8")
    reloaded = config_module.load()
    assert reloaded.fov == pytest.approx(88.0)


def test_a_corrupt_settings_file_without_backup_uses_defaults(data_dir):
    paths.config_path().write_text("@@@", encoding="utf-8")
    assert config_module.load().fov == 75.0


def test_unknown_keys_are_ignored(data_dir):
    paths.config_path().write_text(json.dumps({"fov": 80.0, "mystery": 1}), encoding="utf-8")
    assert config_module.load().fov == pytest.approx(80.0)


# ---------------------------------------------------------------- audio
def test_every_sound_effect_is_generated(data_dir):
    import wave

    from bodydash.app.audio import VOICES, generate_sounds

    directory = generate_sounds()
    for name in VOICES:
        path = directory / f"{name}.wav"
        assert path.is_file(), name
        with wave.open(str(path)) as handle:
            assert handle.getnchannels() == 1
            assert handle.getframerate() == 44100
            assert handle.getnframes() > 1000


def test_generation_is_cached(data_dir):
    from bodydash.app.audio import generate_sounds

    directory = generate_sounds()
    marker = directory / "lane.wav"
    before = marker.stat().st_mtime_ns
    generate_sounds()
    assert marker.stat().st_mtime_ns == before


def test_the_sound_bank_is_silent_without_a_loader():
    from bodydash.app.audio import SoundBank

    bank = SoundBank(loader=None)
    bank.load()
    bank.play("jump")  # must not raise


# --------------------------------------------------------------- charts
def test_charts_are_rendered_for_a_history(data_dir, repos):
    import datetime as dt

    from bodydash.app import charts
    from bodydash.core.levels import GameMode
    from bodydash.core.metrics import RunMetrics

    profiles, runs = repos
    profile = profiles.create("Grafico", 70.0)
    base = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=10)
    for i in range(6):
        runs.save(
            profile.id,
            GameMode.ENDLESS,
            "GAME_OVER",
            RunMetrics(duration=120 + i * 10, distance=500 + i * 90, score=900 + i * 200,
                       calories=18 + i, steps_estimated=200 + i * 20, cadence_spm=120 + i),
            started_at=(base + dt.timedelta(days=i)).isoformat(timespec="seconds"),
        )
    history = runs.list(profile.id)
    produced = charts.render_all(
        history, runs.daily_activity(profile.id, 30), profiles.weight_history(profile.id)
    )
    assert set(charts.METRICS) <= set(produced)
    for path in produced.values():
        assert path.is_file() and path.stat().st_size > 2000


def test_charts_handle_an_empty_history(data_dir):
    from bodydash.app import charts

    produced = charts.render_all([], [], [])
    for path in produced.values():
        assert path.is_file()
