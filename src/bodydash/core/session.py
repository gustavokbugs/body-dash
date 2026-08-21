"""GameSession -- the engine-agnostic heart of a run.

The renderer feeds it ``update(dt, movement_events)`` and reads the
resulting state.  Nothing here touches Panda3D, MediaPipe or the disk, so
the whole game can be simulated headless at any framerate.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from . import collision, constants as C
from .events import GameEvent, MovementEvent, MovementType
from .generation import ObstacleGenerator
from .levels import (
    CAMPAIGN,
    GameMode,
    Level,
    LevelGoal,
    endless_difficulty,
    endless_speed,
    level_curve,
    level_progress,
)
from .metrics import BodyProfile, MetricsAccumulator, RunMetrics
from .obstacles import Obstacle
from .player import PlayerController, VerticalState
from .score import ScoreKeeper


class SessionState(str, Enum):
    RUNNING = "RUNNING"
    PAUSED = "PAUSED"
    TRACKING_LOST = "TRACKING_LOST"
    FROZEN = "FROZEN"          # tutorial waits for the correct movement
    GAME_OVER = "GAME_OVER"
    LEVEL_COMPLETE = "LEVEL_COMPLETE"


@dataclass
class SessionConfig:
    mode: GameMode = GameMode.ENDLESS
    level: Level | None = None
    seed: int | None = None
    body: BodyProfile = field(default_factory=BodyProfile)
    #: Experimental knee-high running locomotion.
    running_locomotion: bool = False
    #: Tracking-loss grace period before the game auto-pauses.
    tracking_grace: float = 0.75
    #: Countdown after tracking is recovered.
    resume_countdown: float = 2.0
    #: Fixed speed, used by the tutorial so every lesson is comfortable.
    speed_override: float | None = None


@dataclass
class HudState:
    lives: int = C.STARTING_LIVES
    score: int = 0
    distance: float = 0.0
    speed: float = 0.0
    combo: int = 0
    multiplier: int = 1
    lane: int = C.LANE_CENTER
    elapsed: float = 0.0
    goal_progress: float = 0.0
    goal_text: str = ""
    invulnerable: bool = False


class GameSession:
    def __init__(self, config: SessionConfig | None = None) -> None:
        self.config = config or SessionConfig()
        self.player = PlayerController()
        self.score = ScoreKeeper()
        self.metrics = MetricsAccumulator(self.config.body)
        self.generator = ObstacleGenerator(
            seed=self.config.seed,
            speed_cap=(
                C.MAX_SPEED + C.RUN_SPEED_BONUS
                if self.config.running_locomotion
                else C.MAX_SPEED
            ),
        )
        self.obstacles: list[Obstacle] = []
        self.state = SessionState.RUNNING
        self.player_z = 0.0
        self.distance = 0.0
        self.elapsed = 0.0
        self.speed = C.BASE_SPEED
        self.difficulty = 0.0
        self.run_bonus = 0.0
        self.events: list[tuple[GameEvent, dict]] = []
        self.result: RunMetrics | None = None
        self.hud = HudState()
        self._tracking_lost_since: float | None = None
        #: Seconds still to burn on the "voltamos!" countdown.  Kept on its
        #: own clock so a tracking loss cannot advance a timed level.
        self._resume_countdown: float = 0.0
        self._running_signal = 0.0
        self._prime()

    # ------------------------------------------------------------------
    def _prime(self) -> None:
        level = self.config.level
        if self.config.mode is GameMode.LEVEL and level is not None:
            self.difficulty, self.speed = level_curve(level, 0.0)
        else:
            self.difficulty = endless_difficulty(0.0)
            self.speed = endless_speed(0.0)
        if self.config.speed_override is not None:
            self.speed = self.config.speed_override
        self.generator.set_difficulty(self.difficulty)
        self._spawn_ahead()
        self._sync_hud()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    @property
    def lives(self) -> int:
        return self.player.state.lives

    @property
    def finished(self) -> bool:
        return self.state in (SessionState.GAME_OVER, SessionState.LEVEL_COMPLETE)

    def pause(self) -> None:
        # Pausing must also work while the game is frozen waiting for the
        # camera, otherwise losing tracking makes the run impossible to quit.
        if self.state in (SessionState.RUNNING, SessionState.TRACKING_LOST):
            self.state = SessionState.PAUSED

    def resume(self) -> None:
        if self.state is SessionState.PAUSED:
            self.state = SessionState.RUNNING

    def freeze(self) -> None:
        if self.state is SessionState.RUNNING:
            self.state = SessionState.FROZEN

    def unfreeze(self) -> None:
        if self.state is SessionState.FROZEN:
            self.state = SessionState.RUNNING

    # ------------------------------------------------------------------
    def update(self, dt: float, movement_events: list[MovementEvent] | None = None) -> None:
        movement_events = movement_events or []
        dt = max(0.0, min(0.1, dt))  # clamp: never let a hitch teleport the player

        self._handle_tracking(movement_events, dt)

        if self.state in (SessionState.GAME_OVER, SessionState.LEVEL_COMPLETE):
            return

        # Movement is always applied so the player can act during a freeze
        # (that is exactly how the tutorial unblocks itself).
        for event in movement_events:
            self._apply_movement(event)

        if self.state in (SessionState.PAUSED, SessionState.TRACKING_LOST):
            self.player.update(0.0)
            self._sync_hud()
            return

        if self.state is SessionState.FROZEN:
            self.player.update(dt)  # animations keep running, the world does not
            self._drain_player_events()
            self._sync_hud()
            return

        self._update_speed(dt)
        step = self.speed * dt

        self.player.update(dt)
        self.player_z += step
        self.distance += step
        self.elapsed += dt

        self.score.add_distance(step)
        self.score.update(self.elapsed)
        moving = self.speed > 0.5
        self.metrics.tick(dt, self.speed, moving)
        self.metrics.add_distance(step)

        self._update_difficulty()
        self._spawn_ahead()
        self._resolve_obstacles()
        self._check_collisions()
        self._cull_obstacles()
        self._drain_player_events()
        self.events.extend(self.score.drain_events())
        self._check_goal()
        self._sync_hud()

    # ------------------------------------------------------------------
    def _apply_movement(self, event: MovementEvent) -> None:
        t = event.type
        if t is MovementType.STEP:
            self.metrics.on_step(self.elapsed, event.confidence)
            return
        if t is MovementType.RUNNING:
            # RUNNING is a continuous signal, not a discrete step: counting it
            # here would inflate the step counter by one per frame.
            self._running_signal = float(event.data.get("intensity", 1.0))
            return
        if t in (MovementType.TRACKING_LOST, MovementType.TRACKING_RECOVERED):
            return

        before_lane = self.player.state.target_lane()
        before_vertical = self.player.state.vertical
        changed = self.player.handle(event)
        if not changed:
            return
        if t in (MovementType.LEFT_STEP, MovementType.RIGHT_STEP):
            if self.player.state.target_lane() != before_lane:
                self.metrics.on_lateral()
        elif t is MovementType.JUMP and before_vertical is not VerticalState.JUMPING:
            self.metrics.on_jump()
        elif t is MovementType.SQUAT and before_vertical is not VerticalState.CROUCHING:
            self.metrics.on_squat()

    # ------------------------------------------------------------------
    def _handle_tracking(self, movement_events: list[MovementEvent], dt: float) -> None:
        for event in movement_events:
            if event.type is MovementType.TRACKING_LOST and self._tracking_lost_since is None:
                self._tracking_lost_since = self.elapsed
                self.metrics.on_tracking_lost()
                self.events.append((GameEvent.TRACKING_LOST, {}))
            elif event.type is MovementType.TRACKING_RECOVERED and self._tracking_lost_since is not None:
                self._tracking_lost_since = None
                self._resume_countdown = self.config.resume_countdown
                self.events.append((GameEvent.TRACKING_RECOVERED, {}))

        if self._tracking_lost_since is not None:
            self.metrics.add_tracking_lost_time(dt)
            if (
                self.elapsed - self._tracking_lost_since >= self.config.tracking_grace
                and self.state is SessionState.RUNNING
            ):
                self.state = SessionState.TRACKING_LOST
        elif self.state is SessionState.TRACKING_LOST:
            self._resume_countdown = max(0.0, self._resume_countdown - dt)
            if self._resume_countdown <= 0.0:
                self.state = SessionState.RUNNING

    # ------------------------------------------------------------------
    def _update_speed(self, dt: float) -> None:
        level = self.config.level
        if self.config.mode is GameMode.LEVEL and level is not None:
            progress = level_progress(level, self.distance, self.elapsed)
            _, base = level_curve(level, progress)
        else:
            base = endless_speed(self.distance)
        if self.config.speed_override is not None:
            base = self.config.speed_override

        if self.config.running_locomotion:
            target = C.RUN_SPEED_BONUS * max(0.0, min(1.0, self._running_signal))
            k = min(1.0, dt * C.RUN_SPEED_LERP)
            self.run_bonus += (target - self.run_bonus) * k
            self._running_signal *= max(0.0, 1.0 - dt * 1.2)  # decays without input
        else:
            self.run_bonus = 0.0

        # The automatic floor is guaranteed: the experimental running mode
        # can only ever *add* speed, never remove it (PRD rule 8).
        self.speed = min(C.MAX_SPEED + C.RUN_SPEED_BONUS, base + max(0.0, self.run_bonus))

    def _update_difficulty(self) -> None:
        level = self.config.level
        if self.config.mode is GameMode.LEVEL and level is not None:
            progress = level_progress(level, self.distance, self.elapsed)
            self.difficulty, _ = level_curve(level, progress)
        else:
            self.difficulty = endless_difficulty(self.distance)
        self.generator.set_difficulty(self.difficulty)

    # ------------------------------------------------------------------
    def _spawn_ahead(self) -> None:
        if self.config.mode is GameMode.TUTORIAL:
            return
        limit = self.player_z + C.SPAWN_AHEAD_DISTANCE
        new = self.generator.generate_until(limit, self.speed)
        self.obstacles.extend(new)

    def _cull_obstacles(self) -> None:
        cut = self.player_z - C.DESPAWN_BEHIND_DISTANCE
        if len(self.obstacles) > 24:
            self.obstacles = [o for o in self.obstacles if o.z_max >= cut]

    # ------------------------------------------------------------------
    def _resolve_obstacles(self) -> None:
        dodged = 0
        for obstacle in self.obstacles:
            if obstacle.resolved:
                continue
            if obstacle.z_max < self.player_z - C.PLAYER_HALF_DEPTH:
                obstacle.resolved = True
                if not obstacle.hit:
                    dodged += 1
        if dodged:
            self.score.register_dodge(self.elapsed, dodged)
            self.metrics.on_dodge(dodged)
            self.events.append((GameEvent.OBSTACLE_DODGED, {"count": dodged}))

    def _check_collisions(self) -> None:
        hits = collision.check_all(self.player.state, self.player_z, self.obstacles)
        if not hits:
            return
        landed = False
        for hit in hits:
            hit.obstacle.hit = True
            hit.obstacle.resolved = True
            if not landed and self.player.take_hit():
                landed = True
        if landed and self.config.mode is GameMode.TUTORIAL:
            # The tutorial demonstrates losing a life but must never end.
            self.player.state.lives = max(1, self.player.state.lives)
        if landed:
            self.score.register_hit()
            self.metrics.on_hit()
            self.events.append((GameEvent.OBSTACLE_HIT, {"lives": self.lives}))

    # ------------------------------------------------------------------
    def _drain_player_events(self) -> None:
        for event, payload in self.player.drain_events():
            self.events.append((event, payload))
            if event is GameEvent.GAME_OVER:
                self._finish(SessionState.GAME_OVER)

    def _check_goal(self) -> None:
        if self.state is not SessionState.RUNNING:
            return
        level = self.config.level
        if self.config.mode is not GameMode.LEVEL or level is None:
            return
        if level_progress(level, self.distance, self.elapsed) >= 1.0 and self.lives > 0:
            self.events.append((GameEvent.LEVEL_COMPLETE, {"level": level.index}))
            self._finish(SessionState.LEVEL_COMPLETE)

    def _finish(self, state: SessionState) -> None:
        self.state = state
        self.result = self.metrics.finalize(self.score.state.score, self.score.state.best_combo)

    # ------------------------------------------------------------------
    def _sync_hud(self) -> None:
        s = self.player.state
        level = self.config.level
        hud = self.hud
        hud.lives = s.lives
        hud.score = int(self.score.state.score)
        hud.distance = self.distance
        hud.speed = self.speed
        hud.combo = self.score.state.combo
        hud.multiplier = self.score.state.multiplier
        hud.lane = s.lane
        hud.elapsed = self.elapsed
        hud.invulnerable = s.is_invulnerable()
        if self.config.mode is GameMode.LEVEL and level is not None:
            hud.goal_progress = level_progress(level, self.distance, self.elapsed)
            if level.goal is LevelGoal.DISTANCE:
                hud.goal_text = f"{int(self.distance)} / {int(level.target)} m"
            else:
                remaining = max(0.0, level.target - self.elapsed)
                hud.goal_text = f"{remaining:0.0f}s restantes"
        else:
            hud.goal_progress = 0.0
            hud.goal_text = ""

    # ------------------------------------------------------------------
    def drain_events(self) -> list[tuple[GameEvent, dict]]:
        out = self.events
        self.events = []
        return out

    def visible_obstacles(self, ahead: float = C.SPAWN_AHEAD_DISTANCE) -> list[Obstacle]:
        lo = self.player_z - C.DESPAWN_BEHIND_DISTANCE
        hi = self.player_z + ahead
        return [o for o in self.obstacles if lo <= o.z <= hi]

    def snapshot(self) -> dict:
        """Compact state dump used by the debug overlay and by tests."""
        s = self.player.state
        return {
            "state": self.state.value,
            "mode": self.config.mode.value,
            "level": self.config.level.index if self.config.level else None,
            "z": round(self.player_z, 2),
            "distance": round(self.distance, 2),
            "elapsed": round(self.elapsed, 2),
            "speed": round(self.speed, 2),
            "difficulty": round(self.difficulty, 3),
            "lane": s.lane,
            "lane_pos": round(s.lane_pos, 2),
            "vertical": s.vertical.value,
            "y": round(s.y, 2),
            "height": round(s.height, 2),
            "lives": s.lives,
            "invulnerable": s.is_invulnerable(),
            "score": int(self.score.state.score),
            "combo": self.score.state.combo,
            "obstacles": len(self.obstacles),
            "gen": {
                "accepted": self.generator.stats.accepted,
                "rejected": self.generator.stats.rejected,
                "fallbacks": self.generator.stats.fallbacks,
            },
        }


def build_session(
    mode: GameMode,
    level_index: int | None = None,
    seed: int | None = None,
    body: BodyProfile | None = None,
    running_locomotion: bool = False,
) -> GameSession:
    level = None
    if mode is GameMode.LEVEL:
        level = next((l for l in CAMPAIGN if l.index == level_index), CAMPAIGN[0])
    return GameSession(
        SessionConfig(
            mode=mode,
            level=level,
            seed=seed,
            body=body or BodyProfile(),
            running_locomotion=running_locomotion,
        )
    )
