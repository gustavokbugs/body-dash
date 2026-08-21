"""Player state machine.

Consumes abstract :class:`MovementEvent` objects and maintains the virtual
character's state: lane, lateral interpolation, vertical pose, jump arc,
invulnerability.  Collision is later evaluated against *this* state, never
against a 3D reconstruction of the real body (PRD requirement).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from . import constants as C
from .events import GameEvent, MovementEvent, MovementType


class VerticalState(str, Enum):
    GROUND = "GROUND"
    JUMPING = "JUMPING"
    CROUCHING = "CROUCHING"


@dataclass
class PlayerState:
    """Everything the collision system and the renderer need to know."""

    lane: int = C.LANE_CENTER
    #: Continuous lane coordinate (0..2) used for smooth lateral motion.
    lane_pos: float = float(C.LANE_CENTER)
    vertical: VerticalState = VerticalState.GROUND
    #: Height of the *feet* above the ground.
    y: float = 0.0
    height: float = C.PLAYER_STAND_HEIGHT
    lives: int = C.STARTING_LIVES
    invulnerable_until: float = -1.0
    time: float = 0.0

    # --- transient animation bookkeeping -------------------------------
    _lane_from: float = field(default=float(C.LANE_CENTER), repr=False)
    _lane_to: int = field(default=C.LANE_CENTER, repr=False)
    _lane_t0: float = field(default=-1.0, repr=False)
    _vertical_t0: float = field(default=-1.0, repr=False)
    #: Crouch stays down while ``time < _crouch_hold_until``; each SQUAT
    #: event pushes this forward by ``CROUCH_HOLD_GRACE``.
    _crouch_hold_until: float = field(default=0.0, repr=False)
    #: True once the player explicitly stood back up (SQUAT_END).
    _crouch_released: bool = field(default=False, repr=False)
    _busy_until: float = field(default=0.0, repr=False)

    @property
    def x(self) -> float:
        """World X position interpolated between lane centres."""
        p = max(0.0, min(float(C.LANE_COUNT - 1), self.lane_pos))
        i = int(p)
        if i >= C.LANE_COUNT - 1:
            return C.LANE_X[-1]
        frac = p - i
        return C.LANE_X[i] * (1.0 - frac) + C.LANE_X[i + 1] * frac

    @property
    def top(self) -> float:
        return self.y + self.height

    @property
    def bottom(self) -> float:
        return self.y

    def target_lane(self) -> int:
        """Lane the player is heading to (or already in)."""
        return self._lane_to if self._lane_t0 >= 0.0 else self.lane

    def is_invulnerable(self) -> bool:
        return self.time < self.invulnerable_until

    def is_alive(self) -> bool:
        return self.lives > 0


class PlayerController:
    """Applies movement events and advances the player's animation state."""

    def __init__(self, state: PlayerState | None = None) -> None:
        self.state = state or PlayerState()
        self.events: list[tuple[GameEvent, dict]] = []

    # ------------------------------------------------------------------
    # Event intake
    # ------------------------------------------------------------------
    def handle(self, event: MovementEvent) -> bool:
        """Apply one movement event.  Returns True if it changed the state."""
        s = self.state
        t = s.time

        if event.type is MovementType.LEFT_STEP:
            return self._change_lane(s.target_lane() - 1, t)
        if event.type is MovementType.RIGHT_STEP:
            return self._change_lane(s.target_lane() + 1, t)
        if event.type is MovementType.JUMP:
            return self._jump(t)
        if event.type is MovementType.SQUAT:
            return self._crouch(t)
        if event.type is MovementType.SQUAT_END:
            s._crouch_hold_until = 0.0
            s._crouch_released = True
            return False
        return False

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------
    def _change_lane(self, target: int, t: float) -> bool:
        s = self.state
        target = max(0, min(C.LANE_COUNT - 1, target))
        if target == s.target_lane():
            return False
        s._lane_from = s.lane_pos
        s._lane_to = target
        s._lane_t0 = t
        self.events.append((GameEvent.LANE_CHANGED, {"lane": target}))
        return True

    def _jump(self, t: float) -> bool:
        s = self.state
        if s.vertical is VerticalState.JUMPING:
            return False
        if t < s._busy_until:
            return False
        s.vertical = VerticalState.JUMPING
        s._vertical_t0 = t
        s._crouch_hold_until = 0.0
        s._crouch_released = False
        s.height = C.PLAYER_STAND_HEIGHT
        self.events.append((GameEvent.JUMPED, {}))
        return True

    def _crouch(self, t: float) -> bool:
        s = self.state
        if s.vertical is VerticalState.JUMPING:
            return False
        if s.vertical is VerticalState.CROUCHING:
            s._crouch_hold_until = t + C.CROUCH_HOLD_GRACE  # still down
            # A new SQUAT means the player is down *now*, so an earlier
            # SQUAT_END (a one-frame blip in the depth signal) must not keep
            # standing the character up from under them.
            s._crouch_released = False
            return False
        if t < s._busy_until:
            return False
        s.vertical = VerticalState.CROUCHING
        s._vertical_t0 = t
        s._crouch_hold_until = t + C.CROUCH_HOLD_GRACE
        s._crouch_released = False
        self.events.append((GameEvent.CROUCHED, {}))
        return True

    # ------------------------------------------------------------------
    # Simulation
    # ------------------------------------------------------------------
    def update(self, dt: float) -> None:
        s = self.state
        s.time += dt
        t = s.time

        # ---- lateral ---------------------------------------------------
        if s._lane_t0 >= 0.0:
            span = abs(s._lane_to - s._lane_from)
            duration = max(1e-6, span * C.LANE_CHANGE_TIME)
            k = (t - s._lane_t0) / duration
            if k >= 1.0:
                s.lane_pos = float(s._lane_to)
                s.lane = s._lane_to
                s._lane_t0 = -1.0
            else:
                k = _ease(k)
                s.lane_pos = s._lane_from + (s._lane_to - s._lane_from) * k
                # The gameplay lane flips at the halfway point so that
                # collision follows what the player visually occupies.
                s.lane = s._lane_to if k >= 0.5 else int(round(s._lane_from))

        # ---- vertical --------------------------------------------------
        if s.vertical is VerticalState.JUMPING:
            k = (t - s._vertical_t0) / C.JUMP_DURATION
            if k >= 1.0:
                s.vertical = VerticalState.GROUND
                s.y = 0.0
                s.height = C.PLAYER_STAND_HEIGHT
                s._busy_until = t + C.VERTICAL_RECOVERY
            else:
                # symmetric parabola: 4h * k * (1-k)
                s.y = 4.0 * C.JUMP_HEIGHT * k * (1.0 - k)
                s.height = C.PLAYER_STAND_HEIGHT
        elif s.vertical is VerticalState.CROUCHING:
            elapsed = t - s._vertical_t0
            # Still receiving SQUAT events means the player is still low, so
            # the character stays down (up to a cap) instead of bobbing up
            # and down underneath them.  Silence means they stood up.
            held = t < s._crouch_hold_until
            if s._crouch_released:
                # The player visibly stood back up: honour only the minimum.
                done = elapsed >= C.CROUCH_MIN_TIME
            else:
                done = elapsed >= C.CROUCH_MAX_HOLD or (
                    not held and elapsed >= C.CROUCH_DURATION
                )
            if done:
                s.vertical = VerticalState.GROUND
                s.y = 0.0
                s.height = C.PLAYER_STAND_HEIGHT
                s._crouch_hold_until = 0.0
                s._crouch_released = False
                s._busy_until = t + C.VERTICAL_RECOVERY
            else:
                # quick down, slow up
                blend = min(1.0, elapsed / 0.14)
                s.height = (
                    C.PLAYER_STAND_HEIGHT
                    + (C.PLAYER_CROUCH_HEIGHT - C.PLAYER_STAND_HEIGHT) * blend
                )
                s.y = 0.0
        else:
            s.y = 0.0
            s.height = C.PLAYER_STAND_HEIGHT

    # ------------------------------------------------------------------
    def take_hit(self) -> bool:
        """Consume one life.  Returns True if the hit actually landed."""
        s = self.state
        if s.is_invulnerable():
            return False
        s.lives -= 1
        s.invulnerable_until = s.time + C.INVULNERABILITY_TIME
        self.events.append((GameEvent.LIFE_LOST, {"lives": s.lives}))
        if s.lives <= 0:
            self.events.append((GameEvent.GAME_OVER, {}))
        return True

    def drain_events(self) -> list[tuple[GameEvent, dict]]:
        out = self.events
        self.events = []
        return out

    def reset(self) -> None:
        self.state = PlayerState()
        self.events = []


def _ease(k: float) -> float:
    """Smoothstep easing, keeps lateral motion readable but snappy."""
    k = max(0.0, min(1.0, k))
    return k * k * (3.0 - 2.0 * k)
