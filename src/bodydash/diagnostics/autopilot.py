"""Autopilot -- a bot that plays the game.

It exists for validation, not for cheating: if a competent player cannot
clear the track, the autopilot cannot either, so a long autopilot run
without losing a life is strong evidence that generation, collision and
the player state machine agree with each other.

It is also what powers ``python -m bodydash.tools.simulate``.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..core import constants as C
from ..core.events import MovementEvent, MovementType
from ..core.obstacles import Action, Obstacle
from ..core.player import VerticalState
from ..core.session import GameSession

#: Time before contact at which the bot triggers each action.
JUMP_LEAD = 0.34
CROUCH_LEAD = 0.20
#: How early the bot starts thinking about a group.
PLAN_HORIZON = 2.4


@dataclass
class _Group:
    z: float          # front edge (z_min) -- where contact starts
    z_max: float      # back edge -- where the player is finally clear
    actions: dict[int, Action]

    def passable(self) -> list[int]:
        return [lane for lane, action in self.actions.items() if action is not Action.IMPOSSIBLE]


def _group_obstacles(obstacles: list[Obstacle], player_z: float) -> list[_Group]:
    """Group obstacles into walls, keeping any wall the player still overlaps."""
    buckets: dict[int, dict[int, Action]] = {}
    z_min: dict[int, float] = {}
    z_max: dict[int, float] = {}
    for obstacle in obstacles:
        # Only drop a wall once the player is completely past it: while the
        # boxes still overlap in depth, changing lane into it is a hit.
        if obstacle.z_max < player_z - C.PLAYER_HALF_DEPTH:
            continue
        key = int(round(obstacle.z / 2.0))
        entry = buckets.setdefault(key, {})
        z_min[key] = min(z_min.get(key, obstacle.z_min), obstacle.z_min)
        z_max[key] = max(z_max.get(key, obstacle.z_max), obstacle.z_max)
        entry[obstacle.lane] = obstacle.required_action
    groups = []
    for key in sorted(buckets, key=lambda k: z_min[k]):
        actions = {lane: buckets[key].get(lane, Action.NONE) for lane in range(C.LANE_COUNT)}
        groups.append(_Group(z=z_min[key], z_max=z_max[key], actions=actions))
    return groups


class Autopilot:
    """Chooses lanes and vertical actions from the current world state."""

    def __init__(self, skill: float = 1.0) -> None:
        #: 0..1 -- 1 plays perfectly, lower values react late on purpose.
        self.skill = max(0.0, min(1.0, skill))
        self.target_lane: int | None = None
        self._last_lateral = -99.0

    # ------------------------------------------------------------------
    def decide(self, session: GameSession) -> list[MovementEvent]:
        state = session.player.state
        now = state.time
        speed = max(1e-3, session.speed)
        groups = _group_obstacles(session.obstacles, session.player_z)
        events: list[MovementEvent] = []

        if not groups:
            self.target_lane = None
            return events

        first = groups[0]
        ttc = (first.z - session.player_z) / speed

        # While the player's box still overlaps a wall, lane changes are
        # forbidden -- sliding sideways into a neighbouring block is a hit.
        crossing = first.z_max >= session.player_z - C.PLAYER_HALF_DEPTH and ttc <= 0.0
        planning = groups[1:] if crossing else groups
        if not planning:
            self.target_lane = None
            return events

        target_group = planning[0]
        plan_ttc = (target_group.z - session.player_z) / speed
        if plan_ttc > PLAN_HORIZON and not crossing:
            return events

        current = state.target_lane()
        lane = current if crossing else self._choose_lane(current, planning)
        self.target_lane = lane

        # ---- lateral -------------------------------------------------
        if lane != current and now - self._last_lateral >= 0.06:
            self._last_lateral = now
            mtype = MovementType.LEFT_STEP if lane < current else MovementType.RIGHT_STEP
            events.append(MovementEvent(mtype, timestamp=now, data={"bot": True}))

        # ---- vertical ------------------------------------------------
        # The action is re-sent every frame inside the window instead of
        # being fired once: the player controller may legitimately refuse
        # it (still recovering from the previous jump/crouch), and a bot
        # that assumed success would walk straight into the obstacle.
        action = first.actions.get(state.lane if crossing else lane, Action.NONE)
        lead = JUMP_LEAD if action is Action.JUMP else CROUCH_LEAD
        lead *= 0.6 + 0.4 * self.skill
        exit_ttc = (first.z_max - session.player_z) / speed
        if action is Action.JUMP and ttc <= lead and exit_ttc > -0.05:
            if state.vertical is not VerticalState.JUMPING:
                events.append(MovementEvent(MovementType.JUMP, timestamp=now, data={"bot": True}))
        elif action is Action.CROUCH and ttc <= lead and exit_ttc > -0.05:
            events.append(MovementEvent(MovementType.SQUAT, timestamp=now, data={"bot": True}))
        return events

    # ------------------------------------------------------------------
    def _choose_lane(self, current: int, groups: list[_Group]) -> int:
        """Pick the cheapest lane that also keeps the next group open."""
        first = groups[0]
        options = first.passable()
        if not options:
            return current  # cannot happen with a validated generator

        def cost(lane: int) -> tuple[float, float, int]:
            switch = abs(lane - current)
            action = first.actions[lane]
            vertical_cost = 0.0 if action is Action.NONE else (0.35 if action is Action.CROUCH else 0.5)
            # look one group ahead so we do not corner ourselves
            lookahead = 0.0
            if len(groups) > 1:
                nxt = groups[1]
                nxt_options = nxt.passable()
                if nxt_options:
                    lookahead = min(abs(lane - l) for l in nxt_options) * 0.3
                    if nxt.actions.get(lane, Action.NONE) is Action.IMPOSSIBLE:
                        lookahead += 0.2
            return (switch * 1.0 + vertical_cost + lookahead, abs(lane - C.LANE_CENTER) * 0.05, lane)

        return min(options, key=cost)

    def reset(self) -> None:
        self.target_lane = None
        self._last_lateral = -99.0
