"""Playable tutorial.

The world freezes when an obstacle gets close, shows the instruction and
only resumes once the player performs the correct movement.  It can be
skipped and replayed at any time from the menu.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .events import GameEvent, MovementEvent, MovementType
from .levels import GameMode
from .metrics import BodyProfile
from .obstacles import ObstacleGroup, ObstacleKind
from .patterns import TUTORIAL_PATTERNS
from .session import GameSession, SessionConfig, SessionState

B = ObstacleKind.BLOCK
L = ObstacleKind.LOW
H = ObstacleKind.HIGH


@dataclass
class TutorialStep:
    key: str
    title: str
    instruction: str
    expected: MovementType | None
    groups: list[ObstacleGroup] = field(default_factory=list)
    z: float = 0.0
    done: bool = False
    #: Purely informational steps auto-advance after this many seconds.
    auto_seconds: float = 0.0
    #: How far ahead of the obstacle the world freezes.  Tuned per skill so
    #: that the movement performed at unfreeze is still active on contact.
    freeze_distance: float = 5.0


#: Forward speed used during the tutorial: slow enough that every lesson
#: is comfortable, fast enough to still feel like the game.
TUTORIAL_SPEED = 6.0

#: Freeze distance per kind of lesson (meters ahead of the obstacle).
FREEZE_LANE = 5.0     # ~0.83 s: covers two lane changes with margin
FREEZE_JUMP = 2.1     # ~0.35 s: lands the apex on the obstacle
FREEZE_SQUAT = 2.4    # ~0.40 s: still crouched on contact
FREEZE_INFO = 14.0


def _steps() -> list[TutorialStep]:
    z = 45.0
    spacing = 32.0
    defs = [
        (
            "RIGHT_STEP",
            "Passo para a direita",
            "As duas faixas da esquerda estão bloqueadas.\nDê um passo lateral para a DIREITA.",
            MovementType.RIGHT_STEP,
        ),
        (
            "LEFT_STEP",
            "Passo para a esquerda",
            "Agora o caminho livre está à esquerda.\nDê um passo lateral para a ESQUERDA.",
            MovementType.LEFT_STEP,
        ),
        (
            "JUMP",
            "Salto",
            "Barreira baixa ocupando as 3 faixas.\nSALTE para passar por cima.",
            MovementType.JUMP,
        ),
        (
            "SQUAT",
            "Agachamento",
            "Barreira alta ocupando as 3 faixas.\nAGACHE para passar por baixo.",
            MovementType.SQUAT,
        ),
    ]
    freeze_by_key = {
        "RIGHT_STEP": FREEZE_LANE,
        "LEFT_STEP": FREEZE_LANE,
        "JUMP": FREEZE_JUMP,
        "SQUAT": FREEZE_SQUAT,
    }
    steps: list[TutorialStep] = []
    for key, title, instruction, expected in defs:
        pattern = TUTORIAL_PATTERNS[key]
        steps.append(
            TutorialStep(
                key=key,
                title=title,
                instruction=instruction,
                expected=expected,
                groups=pattern.build(z),
                z=z,
                freeze_distance=freeze_by_key[key],
            )
        )
        z += spacing

    steps.append(
        TutorialStep(
            key="LIVES",
            title="Vidas",
            instruction=(
                "Você tem 3 vidas. Cada colisão remove uma vida\n"
                "e dá alguns segundos de invulnerabilidade.\n"
                "Na terceira colisão a partida termina."
            ),
            expected=None,
            z=z,
            auto_seconds=4.0,
            freeze_distance=FREEZE_INFO,
        )
    )
    z += 20.0
    steps.append(
        TutorialStep(
            key="RUN",
            title="Corrida (experimental)",
            instruction=(
                "O jogo avança sozinho. Correr parado com joelhos altos\n"
                "pode aumentar a velocidade quando o modo Corrida\n"
                "estiver ligado nas configurações."
            ),
            expected=None,
            z=z,
            auto_seconds=4.0,
            freeze_distance=FREEZE_INFO,
        )
    )
    return steps


class TutorialRunner:
    """Drives a :class:`GameSession` through the scripted tutorial."""

    def __init__(self, body: BodyProfile | None = None) -> None:
        self.session = GameSession(
            SessionConfig(
                mode=GameMode.TUTORIAL,
                body=body or BodyProfile(),
                speed_override=TUTORIAL_SPEED,
            )
        )
        self.steps = _steps()
        self.index = 0
        self.current_text = ""
        self.completed = False
        self._freeze_started = -1.0
        self._install_obstacles()

    # ------------------------------------------------------------------
    def _install_obstacles(self) -> None:
        for step in self.steps:
            for group in step.groups:
                self.session.obstacles.extend(group.to_obstacles())

    @property
    def current(self) -> TutorialStep | None:
        return self.steps[self.index] if self.index < len(self.steps) else None

    @property
    def frozen(self) -> bool:
        return self.session.state is SessionState.FROZEN

    # ------------------------------------------------------------------
    def update(self, dt: float, movement_events: list[MovementEvent] | None = None) -> None:
        movement_events = movement_events or []
        step = self.current

        if step is not None and not step.done:
            reached = self.session.player_z >= step.z - step.freeze_distance
            if reached and not self.frozen:
                self.session.freeze()
                self._freeze_started = self.session.player.state.time
                self.current_text = f"{step.title}\n\n{step.instruction}"
                self.session.events.append(
                    (GameEvent.TUTORIAL_STEP, {"key": step.key, "text": self.current_text})
                )

            if self.frozen:
                if step.expected is None:
                    held = self.session.player.state.time - self._freeze_started
                    if held >= step.auto_seconds:
                        self._advance()
                elif any(e.type is step.expected for e in movement_events):
                    self._advance()

        self.session.update(dt, movement_events)

        if self.index >= len(self.steps) and not self.completed:
            # give the player a little runway, then declare victory
            last_z = self.steps[-1].z if self.steps else 0.0
            if self.session.player_z > last_z + 14.0:
                self.completed = True
                self.session.events.append((GameEvent.TUTORIAL_DONE, {}))

    # ------------------------------------------------------------------
    def _advance(self) -> None:
        step = self.current
        if step is not None:
            step.done = True
        self.index += 1
        self.current_text = ""
        self.session.unfreeze()

    def skip(self) -> None:
        for step in self.steps:
            step.done = True
        self.index = len(self.steps)
        self.completed = True
        self.session.unfreeze()
        self.session.events.append((GameEvent.TUTORIAL_DONE, {"skipped": True}))

    def restart(self) -> None:
        body = self.session.config.body
        self.__init__(body)  # type: ignore[misc]
