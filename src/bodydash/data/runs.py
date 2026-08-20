"""Run history: storage, filtering, aggregation and records."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from ..core.levels import GameMode
from ..core.metrics import RunMetrics
from .db import Database, utcnow


@dataclass
class RunRecord:
    id: int
    profile_id: int
    started_at: str
    mode: str
    level_index: int | None
    result: str
    score: float
    distance: float
    duration: float
    lives_lost: int
    obstacles_hit: int
    obstacles_dodged: int
    steps: int
    steps_source: str
    calories: float
    avg_speed: float
    max_speed: float
    jumps: int
    squats: int
    lateral_moves: int
    cadence_spm: float
    best_combo: int
    tracking_lost_events: int = 0
    tracking_lost_time: float = 0.0
    metrics: dict | None = None

    @property
    def when(self) -> datetime:
        try:
            return datetime.fromisoformat(self.started_at)
        except ValueError:
            return datetime.now(timezone.utc)

    def label(self) -> str:
        when = self.when.astimezone().strftime("%d/%m %H:%M")
        if self.mode == GameMode.LEVEL.value and self.level_index:
            mode = f"F{self.level_index:02d}"
        else:
            mode = "End"
        return f"{when} | {mode} | {int(self.score)} pts | {self.distance:.0f} m"


def _row_to_run(row) -> RunRecord:
    keys = set(row.keys())
    metrics = None
    if "metrics" in keys and row["metrics"]:
        try:
            metrics = json.loads(row["metrics"])
        except json.JSONDecodeError:
            metrics = None
    return RunRecord(
        id=row["id"],
        profile_id=row["profile_id"],
        started_at=row["started_at"],
        mode=row["mode"],
        level_index=row["level_index"],
        result=row["result"],
        score=row["score"],
        distance=row["distance"],
        duration=row["duration"],
        lives_lost=row["lives_lost"],
        obstacles_hit=row["obstacles_hit"],
        obstacles_dodged=row["obstacles_dodged"],
        steps=row["steps"],
        steps_source=row["steps_source"],
        calories=row["calories"],
        avg_speed=row["avg_speed"],
        max_speed=row["max_speed"],
        jumps=row["jumps"],
        squats=row["squats"],
        lateral_moves=row["lateral_moves"],
        cadence_spm=row["cadence_spm"],
        best_combo=row["best_combo"],
        tracking_lost_events=row["tracking_lost_events"] if "tracking_lost_events" in keys else 0,
        tracking_lost_time=row["tracking_lost_time"] if "tracking_lost_time" in keys else 0.0,
        metrics=metrics,
    )


class RunRepository:
    def __init__(self, db: Database) -> None:
        self.db = db

    # ------------------------------------------------------------------
    def save(
        self,
        profile_id: int,
        mode: GameMode | str,
        result: str,
        metrics: RunMetrics,
        level_index: int | None = None,
        started_at: str | None = None,
    ) -> int:
        mode_value = mode.value if isinstance(mode, GameMode) else str(mode)
        cursor = self.db.execute(
            """
            INSERT INTO runs(
                profile_id, started_at, mode, level_index, result, score, distance, duration,
                lives_lost, obstacles_hit, obstacles_dodged, steps, steps_source, calories,
                avg_speed, max_speed, jumps, squats, lateral_moves, cadence_spm, best_combo,
                tracking_lost_events, tracking_lost_time, metrics
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                profile_id,
                started_at or utcnow(),
                mode_value,
                level_index,
                result,
                float(metrics.score),
                float(metrics.distance),
                float(metrics.duration),
                int(metrics.lives_lost),
                int(metrics.obstacles_hit),
                int(metrics.obstacles_dodged),
                int(metrics.steps),
                metrics.steps_source,
                float(metrics.calories),
                float(metrics.avg_speed),
                float(metrics.max_speed),
                int(metrics.jumps),
                int(metrics.squats),
                int(metrics.lateral_moves),
                float(metrics.cadence_spm),
                int(metrics.best_combo),
                int(metrics.tracking_lost_events),
                float(metrics.tracking_lost_time),
                json.dumps(metrics.as_dict()),
            ),
        )
        return int(cursor.lastrowid)

    # ------------------------------------------------------------------
    def list(
        self,
        profile_id: int,
        mode: str | None = None,
        level_index: int | None = None,
        since_days: int | None = None,
        limit: int | None = None,
    ) -> list[RunRecord]:
        sql = "SELECT * FROM runs WHERE profile_id = ?"
        params: list = [profile_id]
        if mode:
            sql += " AND mode = ?"
            params.append(mode)
        if level_index is not None:
            sql += " AND level_index = ?"
            params.append(level_index)
        if since_days is not None:
            cutoff = (datetime.now(timezone.utc) - timedelta(days=since_days)).isoformat(timespec="seconds")
            sql += " AND started_at >= ?"
            params.append(cutoff)
        sql += " ORDER BY started_at DESC"
        if limit:
            sql += " LIMIT ?"
            params.append(int(limit))
        return [_row_to_run(r) for r in self.db.query(sql, tuple(params))]

    def get(self, run_id: int) -> RunRecord | None:
        row = self.db.one("SELECT * FROM runs WHERE id = ?", (run_id,))
        return _row_to_run(row) if row else None

    def delete(self, run_id: int) -> bool:
        return self.db.execute("DELETE FROM runs WHERE id = ?", (run_id,)).rowcount > 0

    def delete_all(self, profile_id: int, confirm: bool = False) -> int:
        if not confirm:
            raise ValueError("Apagar todo o historico exige confirmacao.")
        return self.db.execute("DELETE FROM runs WHERE profile_id = ?", (profile_id,)).rowcount

    # ------------------------------------------------------------------
    def totals(self, profile_id: int) -> dict:
        row = self.db.one(
            """
            SELECT COUNT(*) AS runs,
                   COALESCE(SUM(distance), 0)  AS distance,
                   COALESCE(SUM(duration), 0)  AS duration,
                   COALESCE(SUM(calories), 0)  AS calories,
                   COALESCE(SUM(steps), 0)     AS steps,
                   COALESCE(MAX(score), 0)     AS best_score,
                   COALESCE(MAX(distance), 0)  AS best_distance,
                   COALESCE(MAX(best_combo),0) AS best_combo,
                   COALESCE(AVG(cadence_spm),0) AS avg_cadence
            FROM runs WHERE profile_id = ?
            """,
            (profile_id,),
        )
        return dict(row) if row else {}

    def records(self, profile_id: int) -> dict:
        """Personal bests, per mode and per level."""
        out: dict = {"endless": None, "levels": {}}
        row = self.db.one(
            "SELECT MAX(score) AS score, MAX(distance) AS distance FROM runs "
            "WHERE profile_id = ? AND mode = ?",
            (profile_id, GameMode.ENDLESS.value),
        )
        if row and row["score"] is not None:
            out["endless"] = {"score": row["score"], "distance": row["distance"]}
        for r in self.db.query(
            "SELECT level_index, MAX(score) AS score, MIN(duration) AS best_time, "
            "SUM(CASE WHEN result='COMPLETE' THEN 1 ELSE 0 END) AS wins "
            "FROM runs WHERE profile_id = ? AND mode = ? GROUP BY level_index",
            (profile_id, GameMode.LEVEL.value),
        ):
            if r["level_index"] is None:
                continue
            out["levels"][int(r["level_index"])] = {
                "score": r["score"],
                "best_time": r["best_time"],
                "wins": int(r["wins"] or 0),
            }
        return out

    def is_personal_best(self, profile_id: int, score: float, mode: str) -> bool:
        row = self.db.one(
            "SELECT MAX(score) AS best FROM runs WHERE profile_id = ? AND mode = ?",
            (profile_id, mode),
        )
        best = (row["best"] if row and row["best"] is not None else 0.0)
        return score > best

    # ------------------------------------------------------------------
    def daily_activity(self, profile_id: int, days: int = 30) -> list[tuple[str, float, float]]:
        """(date, minutes, calories) per day, for the activity chart."""
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(timespec="seconds")
        rows = self.db.query(
            "SELECT substr(started_at, 1, 10) AS day, SUM(duration) AS d, SUM(calories) AS c "
            "FROM runs WHERE profile_id = ? AND started_at >= ? GROUP BY day ORDER BY day",
            (profile_id, cutoff),
        )
        return [(r["day"], (r["d"] or 0) / 60.0, r["c"] or 0.0) for r in rows]
