"""SQLite persistence: profiles, runs, migrations, backup and recovery."""

import sqlite3

import pytest

from bodydash.core.levels import GameMode
from bodydash.core.metrics import RunMetrics
from bodydash.data import paths
from bodydash.data.db import SCHEMA_VERSION, DatabaseError, open_database
from bodydash.data.profiles import ProfileRepository
from bodydash.data.runs import RunRepository
from bodydash.pose.calibration import Calibration


def sample_metrics(**kwargs):
    defaults = dict(
        duration=120.0, distance=900.0, score=1500.0, lives_lost=2, obstacles_hit=2,
        obstacles_dodged=40, jumps=8, squats=6, lateral_moves=15,
        steps_estimated=300, steps_source="estimated", calories=25.0,
        avg_speed=9.0, max_speed=12.0, cadence_spm=140.0, best_combo=12,
    )
    defaults.update(kwargs)
    return RunMetrics(**defaults)


# ------------------------------------------------------------- profiles
def test_create_and_read_a_profile(repos):
    profiles, _ = repos
    created = profiles.create("Ana", 62.0, 165.0, 28, "F")
    fetched = profiles.get(created.id)
    assert fetched.name == "Ana"
    assert fetched.body().weight_kg == 62.0
    assert fetched.unlocked_level == 1
    assert fetched.tutorial_done is False


def test_duplicate_names_are_rejected(repos):
    profiles, _ = repos
    profiles.create("Ana")
    with pytest.raises(ValueError):
        profiles.create("Ana")


def test_empty_names_are_rejected(repos):
    profiles, _ = repos
    with pytest.raises(ValueError):
        profiles.create("   ")


def test_out_of_range_body_values_are_clamped(repos):
    profiles, _ = repos
    created = profiles.create("Extremo", 900.0, 5.0, 900, "X")
    assert 20.0 <= created.weight_kg <= 300.0
    assert 90.0 <= created.height_cm <= 250.0
    assert 5 <= created.age <= 110
    assert created.sex == "O"


def test_calibration_is_persisted(repos):
    profiles, _ = repos
    created = profiles.create("Cal")
    calibration = Calibration(center_x=0.42, shoulder_width=0.19, torso=0.26, samples=90, mode="full")
    profiles.save_calibration(created.id, calibration)
    reloaded = profiles.get(created.id)
    assert reloaded.has_calibration()
    assert reloaded.calibration.center_x == pytest.approx(0.42)
    assert reloaded.calibration.mode == "full"


def test_corrupt_calibration_json_does_not_break_loading(repos, db):
    profiles, _ = repos
    created = profiles.create("Quebrado")
    db.execute("UPDATE profiles SET calibration = ? WHERE id = ?", ("{not json", created.id))
    reloaded = profiles.get(created.id)
    assert reloaded is not None
    assert not reloaded.has_calibration()


def test_weight_history_records_changes(repos):
    profiles, _ = repos
    created = profiles.create("Peso", 80.0)
    created.weight_kg = 78.5
    profiles.update(created)
    created.weight_kg = 77.0
    profiles.update(created)
    history = profiles.weight_history(created.id)
    assert [round(w, 1) for _, w in history] == [80.0, 78.5, 77.0]


def test_unchanged_weight_does_not_add_history(repos):
    profiles, _ = repos
    created = profiles.create("Estavel", 80.0)
    profiles.update(created)
    assert len(profiles.weight_history(created.id)) == 1


def test_deleting_a_profile_requires_confirmation(repos):
    profiles, _ = repos
    created = profiles.create("Temp")
    with pytest.raises(ValueError):
        profiles.delete(created.id)
    assert profiles.get(created.id) is not None


def test_deleting_a_profile_removes_its_runs(repos):
    profiles, runs = repos
    created = profiles.create("Temp")
    runs.save(created.id, GameMode.ENDLESS, "GAME_OVER", sample_metrics())
    assert profiles.delete(created.id, confirm=True)
    assert profiles.get(created.id) is None
    assert runs.list(created.id) == []


def test_level_unlocking_only_moves_forward(repos):
    profiles, _ = repos
    created = profiles.create("Prog")
    profiles.unlock_level(created.id, 4)
    profiles.unlock_level(created.id, 2)
    assert profiles.get(created.id).unlocked_level == 4


# ----------------------------------------------------------------- runs
def test_runs_are_saved_and_listed(repos):
    profiles, runs = repos
    profile = profiles.create("Runner")
    run_id = runs.save(profile.id, GameMode.ENDLESS, "GAME_OVER", sample_metrics())
    stored = runs.get(run_id)
    assert stored.score == 1500.0
    assert stored.steps == 300
    assert stored.metrics["jumps"] == 8
    assert len(runs.list(profile.id)) == 1


def test_runs_can_be_filtered_by_mode_and_level(repos):
    profiles, runs = repos
    profile = profiles.create("Runner")
    runs.save(profile.id, GameMode.ENDLESS, "GAME_OVER", sample_metrics())
    runs.save(profile.id, GameMode.LEVEL, "COMPLETE", sample_metrics(), level_index=3)
    assert len(runs.list(profile.id, mode="ENDLESS")) == 1
    assert len(runs.list(profile.id, mode="LEVEL")) == 1
    assert len(runs.list(profile.id, level_index=3)) == 1
    assert len(runs.list(profile.id, level_index=9)) == 0


def test_runs_can_be_filtered_by_period(repos):
    import datetime as dt

    profiles, runs = repos
    profile = profiles.create("Runner")
    old = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=90)).isoformat(timespec="seconds")
    runs.save(profile.id, GameMode.ENDLESS, "GAME_OVER", sample_metrics(), started_at=old)
    runs.save(profile.id, GameMode.ENDLESS, "GAME_OVER", sample_metrics())
    assert len(runs.list(profile.id, since_days=7)) == 1
    assert len(runs.list(profile.id)) == 2


def test_individual_runs_can_be_deleted(repos):
    profiles, runs = repos
    profile = profiles.create("Runner")
    first = runs.save(profile.id, GameMode.ENDLESS, "GAME_OVER", sample_metrics())
    runs.save(profile.id, GameMode.ENDLESS, "GAME_OVER", sample_metrics())
    assert runs.delete(first)
    assert len(runs.list(profile.id)) == 1


def test_clearing_history_requires_confirmation(repos):
    profiles, runs = repos
    profile = profiles.create("Runner")
    runs.save(profile.id, GameMode.ENDLESS, "GAME_OVER", sample_metrics())
    with pytest.raises(ValueError):
        runs.delete_all(profile.id)
    assert runs.delete_all(profile.id, confirm=True) == 1


def test_totals_and_records(repos):
    profiles, runs = repos
    profile = profiles.create("Runner")
    runs.save(profile.id, GameMode.ENDLESS, "GAME_OVER", sample_metrics(score=1000))
    runs.save(profile.id, GameMode.ENDLESS, "GAME_OVER", sample_metrics(score=2200))
    runs.save(profile.id, GameMode.LEVEL, "COMPLETE", sample_metrics(score=1800), level_index=2)
    totals = runs.totals(profile.id)
    assert totals["runs"] == 3
    assert totals["best_score"] == 2200
    records = runs.records(profile.id)
    assert records["endless"]["score"] == 2200
    assert records["levels"][2]["wins"] == 1
    assert runs.is_personal_best(profile.id, 2500, "ENDLESS")
    assert not runs.is_personal_best(profile.id, 100, "ENDLESS")


def test_daily_activity_groups_by_day(repos):
    profiles, runs = repos
    profile = profiles.create("Runner")
    runs.save(profile.id, GameMode.ENDLESS, "GAME_OVER", sample_metrics())
    runs.save(profile.id, GameMode.ENDLESS, "GAME_OVER", sample_metrics())
    daily = runs.daily_activity(profile.id, 30)
    assert len(daily) == 1
    assert daily[0][1] > 0


# ----------------------------------------------- migrations and recovery
def test_a_fresh_database_is_at_the_current_schema(db):
    assert int(db.get_meta("schema_version")) == SCHEMA_VERSION


def test_an_old_database_is_migrated(data_dir):
    """A v1 file (without the tracking columns) must upgrade cleanly."""
    path = paths.db_path()
    connection = sqlite3.connect(str(path))
    connection.executescript(
        """
        CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE profiles (
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE,
            weight_kg REAL NOT NULL DEFAULT 70.0, height_cm REAL NOT NULL DEFAULT 172.0,
            age INTEGER NOT NULL DEFAULT 30, sex TEXT NOT NULL DEFAULT 'O',
            created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
            calibration TEXT, settings TEXT,
            tutorial_done INTEGER NOT NULL DEFAULT 0, unlocked_level INTEGER NOT NULL DEFAULT 1);
        CREATE TABLE weight_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT, profile_id INTEGER NOT NULL,
            weight_kg REAL NOT NULL, recorded_at TEXT NOT NULL);
        CREATE TABLE runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT, profile_id INTEGER NOT NULL,
            started_at TEXT NOT NULL, mode TEXT NOT NULL, level_index INTEGER,
            result TEXT NOT NULL, score REAL NOT NULL DEFAULT 0, distance REAL NOT NULL DEFAULT 0,
            duration REAL NOT NULL DEFAULT 0, lives_lost INTEGER NOT NULL DEFAULT 0,
            obstacles_hit INTEGER NOT NULL DEFAULT 0, obstacles_dodged INTEGER NOT NULL DEFAULT 0,
            steps INTEGER NOT NULL DEFAULT 0, steps_source TEXT NOT NULL DEFAULT 'estimated',
            calories REAL NOT NULL DEFAULT 0, avg_speed REAL NOT NULL DEFAULT 0,
            max_speed REAL NOT NULL DEFAULT 0, jumps INTEGER NOT NULL DEFAULT 0,
            squats INTEGER NOT NULL DEFAULT 0, lateral_moves INTEGER NOT NULL DEFAULT 0,
            cadence_spm REAL NOT NULL DEFAULT 0, best_combo INTEGER NOT NULL DEFAULT 0,
            metrics TEXT);
        INSERT INTO meta VALUES ('schema_version', '1');
        INSERT INTO profiles VALUES (1,'Antigo',70,172,30,'O','2024-01-01','2024-01-01',NULL,'{}',1,3);
        INSERT INTO runs (profile_id, started_at, mode, result, score)
            VALUES (1, '2024-01-01T10:00:00+00:00', 'ENDLESS', 'GAME_OVER', 777);
        """
    )
    connection.commit()
    connection.close()

    database = open_database()
    try:
        assert int(database.get_meta("schema_version")) == SCHEMA_VERSION
        columns = {row["name"] for row in database.query("PRAGMA table_info(runs)")}
        assert "tracking_lost_events" in columns
        profiles = ProfileRepository(database)
        runs = RunRepository(database)
        old = profiles.get_by_name("Antigo")
        assert old is not None and old.unlocked_level == 3
        stored = runs.list(old.id)
        assert len(stored) == 1 and stored[0].score == 777
        assert stored[0].tracking_lost_events == 0
    finally:
        database.close()


def test_a_newer_schema_is_refused(data_dir):
    database = open_database()
    database.set_meta("schema_version", str(SCHEMA_VERSION + 5))
    database.close()
    with pytest.raises(DatabaseError):
        open_database()


def test_a_backup_is_written_on_open(data_dir):
    database = open_database()
    ProfileRepository(database).create("Backup")
    database.close()
    open_database().close()
    backups = list(paths.backup_dir().glob("*.sqlite3"))
    assert backups


def test_a_corrupt_database_is_recovered_from_backup(data_dir):
    database = open_database()
    ProfileRepository(database).create("Sobrevivente")
    database.backup()
    database.close()

    # scribble over the file
    with open(paths.db_path(), "r+b") as handle:
        handle.seek(0)
        handle.write(b"NOT-A-SQLITE-FILE" * 40)

    recovered = open_database()
    try:
        assert recovered.recovered_from is not None
        assert ProfileRepository(recovered).get_by_name("Sobrevivente") is not None
    finally:
        recovered.close()
    assert list(paths.data_dir().glob("*.corrupt-*"))


def test_a_corrupt_database_without_backups_starts_clean(data_dir):
    open_database().close()
    for backup in paths.backup_dir().glob("*.sqlite3"):
        backup.unlink()
    with open(paths.db_path(), "r+b") as handle:
        handle.seek(0)
        handle.write(b"GARBAGE" * 400)
    database = open_database()
    try:
        assert ProfileRepository(database).count() == 0
    finally:
        database.close()


def test_data_survives_a_close_and_reopen(data_dir):
    database = open_database()
    profiles = ProfileRepository(database)
    runs = RunRepository(database)
    profile = profiles.create("Persistente", 75.0)
    runs.save(profile.id, GameMode.ENDLESS, "GAME_OVER", sample_metrics())
    profiles.unlock_level(profile.id, 5)
    database.close()

    database = open_database()
    try:
        profiles = ProfileRepository(database)
        runs = RunRepository(database)
        reloaded = profiles.get_by_name("Persistente")
        assert reloaded is not None
        assert reloaded.unlocked_level == 5
        assert len(runs.list(reloaded.id)) == 1
    finally:
        database.close()
