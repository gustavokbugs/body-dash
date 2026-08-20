"""SQLite storage with migrations, backup and recovery.

Design decisions
----------------
* **SQLite in WAL mode.**  Writes are atomic and crash safe by design, so
  the game never has to hand-roll "write to .tmp and rename" for game data.
* **Versioned migrations.**  ``SCHEMA`` describes the current shape;
  ``MIGRATIONS`` upgrades older files step by step.  Downgrades are
  refused rather than silently corrupting data.
* **Backup + recovery.**  A rotating copy is taken on every successful
  open.  If the file fails ``PRAGMA integrity_check`` (or cannot be
  opened at all), the newest healthy backup is restored automatically and
  the broken file is kept aside as ``*.corrupt-<timestamp>``.
"""

from __future__ import annotations

import json
import logging
import shutil
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path

from . import paths

log = logging.getLogger(__name__)

SCHEMA_VERSION = 2
MAX_BACKUPS = 5

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS profiles (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    name           TEXT NOT NULL UNIQUE,
    weight_kg      REAL NOT NULL DEFAULT 70.0,
    height_cm      REAL NOT NULL DEFAULT 172.0,
    age            INTEGER NOT NULL DEFAULT 30,
    sex            TEXT NOT NULL DEFAULT 'O',
    created_at     TEXT NOT NULL,
    updated_at     TEXT NOT NULL,
    calibration    TEXT,
    settings       TEXT,
    tutorial_done  INTEGER NOT NULL DEFAULT 0,
    unlocked_level INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS weight_history (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_id  INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    weight_kg   REAL NOT NULL,
    recorded_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS runs (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_id        INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    started_at        TEXT NOT NULL,
    mode              TEXT NOT NULL,
    level_index       INTEGER,
    result            TEXT NOT NULL,
    score             REAL NOT NULL DEFAULT 0,
    distance          REAL NOT NULL DEFAULT 0,
    duration          REAL NOT NULL DEFAULT 0,
    lives_lost        INTEGER NOT NULL DEFAULT 0,
    obstacles_hit     INTEGER NOT NULL DEFAULT 0,
    obstacles_dodged  INTEGER NOT NULL DEFAULT 0,
    steps             INTEGER NOT NULL DEFAULT 0,
    steps_source      TEXT NOT NULL DEFAULT 'estimated',
    calories          REAL NOT NULL DEFAULT 0,
    avg_speed         REAL NOT NULL DEFAULT 0,
    max_speed         REAL NOT NULL DEFAULT 0,
    jumps             INTEGER NOT NULL DEFAULT 0,
    squats            INTEGER NOT NULL DEFAULT 0,
    lateral_moves     INTEGER NOT NULL DEFAULT 0,
    cadence_spm       REAL NOT NULL DEFAULT 0,
    best_combo        INTEGER NOT NULL DEFAULT 0,
    metrics           TEXT
);

CREATE INDEX IF NOT EXISTS idx_runs_profile ON runs(profile_id, started_at DESC);
CREATE INDEX IF NOT EXISTS idx_weight_profile ON weight_history(profile_id, recorded_at);
"""

#: version -> list of statements applied when upgrading *to* that version.
MIGRATIONS: dict[int, list[str]] = {
    2: [
        # v1 shipped without the tracking diagnostics columns.
        "ALTER TABLE runs ADD COLUMN tracking_lost_events INTEGER NOT NULL DEFAULT 0",
        "ALTER TABLE runs ADD COLUMN tracking_lost_time REAL NOT NULL DEFAULT 0",
    ],
}


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class DatabaseError(RuntimeError):
    pass


class Database:
    """Thin, dependency-free wrapper around the SQLite file."""

    def __init__(self, path: Path | str | None = None, auto_backup: bool = True) -> None:
        self.path = Path(path) if path is not None else paths.db_path()
        self.auto_backup = auto_backup
        self.conn: sqlite3.Connection | None = None
        self.recovered_from: Path | None = None

    # ------------------------------------------------------------------
    def open(self) -> "Database":
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            self.conn = self._connect()
            self._check_integrity()
        except Exception as exc:
            log.error("banco corrompido ou ilegivel (%s); tentando recuperar", exc)
            if not self._recover():
                raise DatabaseError(f"Nao foi possivel abrir nem recuperar {self.path}: {exc}") from exc
            self.conn = self._connect()

        self._migrate()
        if self.auto_backup:
            try:
                self.backup()
            except Exception as exc:  # backups must never break the game
                log.warning("backup falhou: %s", exc)
        return self

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.path), timeout=5.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=FULL")
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    def _check_integrity(self) -> None:
        assert self.conn is not None
        row = self.conn.execute("PRAGMA integrity_check").fetchone()
        if row is None or row[0] != "ok":
            raise DatabaseError(f"integrity_check = {row[0] if row else 'None'}")

    # ------------------------------------------------------------------
    def close(self) -> None:
        if self.conn is not None:
            try:
                self.conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            except Exception:
                pass
            self.conn.close()
            self.conn = None

    def __enter__(self) -> "Database":
        return self.open()

    def __exit__(self, *exc) -> None:
        self.close()

    # ------------------------------------------------------------------
    @property
    def c(self) -> sqlite3.Connection:
        if self.conn is None:
            raise DatabaseError("banco nao esta aberto")
        return self.conn

    def execute(self, sql: str, params: tuple | dict = ()) -> sqlite3.Cursor:
        return self.c.execute(sql, params)

    def query(self, sql: str, params: tuple | dict = ()) -> list[sqlite3.Row]:
        return list(self.c.execute(sql, params).fetchall())

    def one(self, sql: str, params: tuple | dict = ()) -> sqlite3.Row | None:
        return self.c.execute(sql, params).fetchone()

    # ------------------------------------------------------------------
    def get_meta(self, key: str, default: str | None = None) -> str | None:
        row = self.one("SELECT value FROM meta WHERE key = ?", (key,))
        return row["value"] if row else default

    def set_meta(self, key: str, value: str) -> None:
        self.execute(
            "INSERT INTO meta(key, value) VALUES(?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )

    def get_json(self, key: str, default=None):
        raw = self.get_meta(key)
        if raw is None:
            return default
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            log.warning("meta %s tem JSON invalido; usando padrao", key)
            return default

    def set_json(self, key: str, value) -> None:
        self.set_meta(key, json.dumps(value, ensure_ascii=False))

    # ------------------------------------------------------------------
    def _migrate(self) -> None:
        self.c.executescript(SCHEMA)
        current = int(self.get_meta("schema_version", "0") or 0)
        if current == 0:
            # fresh file (or a pre-versioning one that already matches)
            self.set_meta("schema_version", str(SCHEMA_VERSION))
            self._apply_missing_columns()
            return
        if current > SCHEMA_VERSION:
            raise DatabaseError(
                f"Arquivo de dados da versao {current} e mais novo que o jogo "
                f"(suporta {SCHEMA_VERSION}). Atualize o BodyDash."
            )
        for version in range(current + 1, SCHEMA_VERSION + 1):
            for statement in MIGRATIONS.get(version, []):
                try:
                    self.execute(statement)
                except sqlite3.OperationalError as exc:
                    if "duplicate column" in str(exc).lower():
                        continue
                    raise
            self.set_meta("schema_version", str(version))
            log.info("migracao aplicada: schema %s", version)

    def _apply_missing_columns(self) -> None:
        """Make sure a fresh file has every column the migrations would add."""
        existing = {row["name"] for row in self.query("PRAGMA table_info(runs)")}
        for statement in MIGRATIONS.get(2, []):
            column = statement.split("ADD COLUMN")[1].split()[0]
            if column not in existing:
                self.execute(statement)

    # ------------------------------------------------------------------
    def backup(self) -> Path | None:
        if self.conn is None or not self.path.exists():
            return None
        target = paths.backup_dir() / f"{self.path.stem}-{time.strftime('%Y%m%d-%H%M%S')}.sqlite3"
        dest = sqlite3.connect(str(target))
        try:
            self.conn.backup(dest)
        finally:
            dest.close()
        self._rotate_backups()
        return target

    def _rotate_backups(self) -> None:
        files = sorted(paths.backup_dir().glob(f"{self.path.stem}-*.sqlite3"))
        for old in files[:-MAX_BACKUPS]:
            try:
                old.unlink()
            except OSError:
                pass

    def _recover(self) -> bool:
        """Restore the newest healthy backup.  Returns True on success."""
        if self.conn is not None:
            try:
                self.conn.close()
            except Exception:
                pass
            self.conn = None

        if self.path.exists():
            broken = self.path.with_suffix(f".corrupt-{time.strftime('%Y%m%d-%H%M%S')}")
            try:
                shutil.move(str(self.path), str(broken))
                log.error("arquivo corrompido preservado em %s", broken)
            except OSError:
                pass

        for candidate in sorted(paths.backup_dir().glob(f"{self.path.stem}-*.sqlite3"), reverse=True):
            try:
                probe = sqlite3.connect(str(candidate))
                ok = probe.execute("PRAGMA integrity_check").fetchone()
                probe.close()
                if ok and ok[0] == "ok":
                    shutil.copy2(candidate, self.path)
                    self.recovered_from = candidate
                    log.warning("banco restaurado do backup %s", candidate.name)
                    return True
            except Exception:
                continue

        # No usable backup: start clean rather than refusing to launch.
        log.warning("nenhum backup utilizavel; criando banco novo")
        self.recovered_from = None
        return True


def open_database(path: Path | str | None = None, auto_backup: bool = True) -> Database:
    return Database(path, auto_backup=auto_backup).open()
