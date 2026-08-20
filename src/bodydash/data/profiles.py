"""Player profiles: identity, body data, calibration, progress, weight history."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field

from ..core.metrics import BodyProfile
from ..pose.calibration import Calibration
from .db import Database, utcnow

log = logging.getLogger(__name__)

VALID_SEX = ("M", "F", "O")


@dataclass
class Profile:
    id: int
    name: str
    weight_kg: float = 70.0
    height_cm: float = 172.0
    age: int = 30
    sex: str = "O"
    created_at: str = ""
    updated_at: str = ""
    calibration: Calibration | None = None
    settings: dict = field(default_factory=dict)
    tutorial_done: bool = False
    unlocked_level: int = 1

    def body(self) -> BodyProfile:
        return BodyProfile(
            weight_kg=self.weight_kg,
            height_cm=self.height_cm,
            age=self.age,
            sex=self.sex,
        )

    def has_calibration(self) -> bool:
        return self.calibration is not None and self.calibration.is_valid()


def _row_to_profile(row) -> Profile:
    calibration = None
    if row["calibration"]:
        try:
            calibration = Calibration.from_dict(json.loads(row["calibration"]))
        except (json.JSONDecodeError, TypeError) as exc:
            log.warning("calibracao invalida no perfil %s: %s", row["id"], exc)
    settings = {}
    if row["settings"]:
        try:
            settings = json.loads(row["settings"])
        except json.JSONDecodeError:
            settings = {}
    return Profile(
        id=row["id"],
        name=row["name"],
        weight_kg=row["weight_kg"],
        height_cm=row["height_cm"],
        age=row["age"],
        sex=row["sex"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        calibration=calibration,
        settings=settings,
        tutorial_done=bool(row["tutorial_done"]),
        unlocked_level=row["unlocked_level"],
    )


class ProfileRepository:
    def __init__(self, db: Database) -> None:
        self.db = db

    # ------------------------------------------------------------------
    def list(self) -> list[Profile]:
        return [_row_to_profile(r) for r in self.db.query("SELECT * FROM profiles ORDER BY updated_at DESC")]

    def get(self, profile_id: int) -> Profile | None:
        row = self.db.one("SELECT * FROM profiles WHERE id = ?", (profile_id,))
        return _row_to_profile(row) if row else None

    def get_by_name(self, name: str) -> Profile | None:
        row = self.db.one("SELECT * FROM profiles WHERE name = ?", (name.strip(),))
        return _row_to_profile(row) if row else None

    def count(self) -> int:
        row = self.db.one("SELECT COUNT(*) AS n FROM profiles")
        return int(row["n"]) if row else 0

    # ------------------------------------------------------------------
    def create(
        self,
        name: str,
        weight_kg: float = 70.0,
        height_cm: float = 172.0,
        age: int = 30,
        sex: str = "O",
    ) -> Profile:
        name = name.strip()
        if not name:
            raise ValueError("O nome do perfil nao pode ficar vazio.")
        if len(name) > 32:
            raise ValueError("O nome do perfil deve ter no maximo 32 caracteres.")
        if self.get_by_name(name) is not None:
            raise ValueError(f"Ja existe um perfil chamado '{name}'.")
        sex = sex.upper() if sex.upper() in VALID_SEX else "O"
        weight_kg = _clamp(weight_kg, 20.0, 300.0, "peso")
        height_cm = _clamp(height_cm, 90.0, 250.0, "altura")
        age = int(_clamp(age, 5, 110, "idade"))

        now = utcnow()
        cursor = self.db.execute(
            "INSERT INTO profiles(name, weight_kg, height_cm, age, sex, created_at, updated_at, "
            "calibration, settings, tutorial_done, unlocked_level) "
            "VALUES(?,?,?,?,?,?,?,NULL,'{}',0,1)",
            (name, weight_kg, height_cm, age, sex, now, now),
        )
        profile_id = int(cursor.lastrowid)
        self.add_weight(profile_id, weight_kg)
        profile = self.get(profile_id)
        assert profile is not None
        return profile

    # ------------------------------------------------------------------
    def update(self, profile: Profile) -> Profile:
        weight = _clamp(profile.weight_kg, 20.0, 300.0, "peso")
        previous = self.get(profile.id)
        self.db.execute(
            "UPDATE profiles SET name=?, weight_kg=?, height_cm=?, age=?, sex=?, updated_at=?, "
            "calibration=?, settings=?, tutorial_done=?, unlocked_level=? WHERE id=?",
            (
                profile.name.strip(),
                weight,
                _clamp(profile.height_cm, 90.0, 250.0, "altura"),
                int(_clamp(profile.age, 5, 110, "idade")),
                profile.sex.upper() if profile.sex.upper() in VALID_SEX else "O",
                utcnow(),
                json.dumps(profile.calibration.as_dict()) if profile.calibration else None,
                json.dumps(profile.settings, ensure_ascii=False),
                int(bool(profile.tutorial_done)),
                int(profile.unlocked_level),
                profile.id,
            ),
        )
        if previous is not None and abs(previous.weight_kg - weight) > 1e-6:
            self.add_weight(profile.id, weight)
        updated = self.get(profile.id)
        assert updated is not None
        return updated

    def save_calibration(self, profile_id: int, calibration: Calibration) -> None:
        self.db.execute(
            "UPDATE profiles SET calibration=?, updated_at=? WHERE id=?",
            (json.dumps(calibration.as_dict()), utcnow(), profile_id),
        )

    def mark_tutorial_done(self, profile_id: int) -> None:
        self.db.execute(
            "UPDATE profiles SET tutorial_done=1, updated_at=? WHERE id=?", (utcnow(), profile_id)
        )

    def unlock_level(self, profile_id: int, level_index: int) -> None:
        self.db.execute(
            "UPDATE profiles SET unlocked_level = MAX(unlocked_level, ?), updated_at=? WHERE id=?",
            (int(level_index), utcnow(), profile_id),
        )

    def touch(self, profile_id: int) -> None:
        self.db.execute("UPDATE profiles SET updated_at=? WHERE id=?", (utcnow(), profile_id))

    # ------------------------------------------------------------------
    def delete(self, profile_id: int, confirm: bool = False) -> bool:
        """Delete a profile and everything attached to it.

        ``confirm`` must be True -- the UI asks the player first.
        """
        if not confirm:
            raise ValueError("A exclusao de perfil exige confirmacao explicita.")
        self.db.execute("DELETE FROM runs WHERE profile_id = ?", (profile_id,))
        self.db.execute("DELETE FROM weight_history WHERE profile_id = ?", (profile_id,))
        cursor = self.db.execute("DELETE FROM profiles WHERE id = ?", (profile_id,))
        return cursor.rowcount > 0

    # ------------------------------------------------------------------
    def add_weight(self, profile_id: int, weight_kg: float, recorded_at: str | None = None) -> None:
        self.db.execute(
            "INSERT INTO weight_history(profile_id, weight_kg, recorded_at) VALUES(?,?,?)",
            (profile_id, _clamp(weight_kg, 20.0, 300.0, "peso"), recorded_at or utcnow()),
        )

    def weight_history(self, profile_id: int) -> list[tuple[str, float]]:
        rows = self.db.query(
            "SELECT recorded_at, weight_kg FROM weight_history WHERE profile_id = ? ORDER BY recorded_at",
            (profile_id,),
        )
        return [(r["recorded_at"], r["weight_kg"]) for r in rows]


def _clamp(value: float, lo: float, hi: float, label: str) -> float:
    try:
        value = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Valor invalido para {label}.") from exc
    if value != value:  # NaN
        raise ValueError(f"Valor invalido para {label}.")
    return max(lo, min(hi, value))
