"""In-game HUD: lives, score, distance, combo, goal progress and messages."""

from __future__ import annotations

import math

from direct.gui.DirectGui import DirectFrame, DirectWaitBar
from direct.gui.OnscreenText import OnscreenText
from panda3d.core import TextNode

from ..core import constants as C
from ..core.session import GameSession, SessionState
from . import fonts

TEXT_COLOR = (0.90, 0.94, 0.98, 1.0)
DIM_COLOR = (0.62, 0.70, 0.78, 1.0)
WARN_COLOR = (1.0, 0.45, 0.40, 1.0)
GOOD_COLOR = (0.44, 0.90, 0.66, 1.0)
ACCENT = (0.30, 0.64, 1.0, 1.0)

LIFE_ON = (0.94, 0.32, 0.36, 1.0)
LIFE_OFF = (0.22, 0.24, 0.28, 1.0)


class Hud:
    def __init__(self, base) -> None:
        self.base = base
        self.root = base.aspect2d.attachNewNode("hud")
        a = base.getAspectRatio()

        self.score_text = OnscreenText(
            text="0",
            parent=self.root,
            pos=(a - 0.06, 0.86),
            scale=0.095,
            fg=TEXT_COLOR,
            align=TextNode.ARight,
            font=fonts.font(),
            mayChange=True,
        )
        self.score_label = OnscreenText(
            text="SCORE",
            parent=self.root,
            pos=(a - 0.06, 0.94),
            scale=0.042,
            fg=DIM_COLOR,
            align=TextNode.ARight,
            font=fonts.font(),
            mayChange=True,
        )
        self.distance_text = OnscreenText(
            text="0 m",
            parent=self.root,
            pos=(a - 0.06, 0.76),
            scale=0.055,
            fg=DIM_COLOR,
            align=TextNode.ARight,
            font=fonts.font(),
            mayChange=True,
        )
        self.speed_text = OnscreenText(
            text="",
            parent=self.root,
            pos=(a - 0.06, 0.70),
            scale=0.042,
            fg=DIM_COLOR,
            align=TextNode.ARight,
            font=fonts.font(),
            mayChange=True,
        )
        self.combo_text = OnscreenText(
            text="",
            parent=self.root,
            pos=(a - 0.06, 0.62),
            scale=0.055,
            fg=GOOD_COLOR,
            align=TextNode.ARight,
            font=fonts.font(),
            mayChange=True,
        )

        # --- lives -----------------------------------------------------
        self.lives_label = OnscreenText(
            text="VIDAS",
            parent=self.root,
            pos=(-a + 0.06, 0.94),
            scale=0.042,
            fg=DIM_COLOR,
            align=TextNode.ALeft,
            font=fonts.font(),
            mayChange=True,
        )
        self.life_pips = []
        for i in range(C.STARTING_LIVES):
            pip = DirectFrame(
                parent=self.root,
                frameColor=LIFE_ON,
                frameSize=(-0.032, 0.032, -0.032, 0.032),
                pos=(-a + 0.10 + i * 0.085, 0, 0.855),
                relief=1,
                state="normal",
            )
            self.life_pips.append(pip)

        # --- goal (levels only) ---------------------------------------
        self.goal_text = OnscreenText(
            text="",
            parent=self.root,
            pos=(0, 0.90),
            scale=0.050,
            fg=TEXT_COLOR,
            align=TextNode.ACenter,
            font=fonts.font(),
            mayChange=True,
        )
        self.goal_bar = DirectWaitBar(
            parent=self.root,
            value=0,
            range=100,
            pos=(0, 0, 0.84),
            scale=(0.42, 1, 0.32),
            barColor=ACCENT,
            frameColor=(0.15, 0.18, 0.22, 0.85),
        )
        self.goal_bar.hide()

        # --- centre message -------------------------------------------
        self.message = OnscreenText(
            text="",
            parent=self.root,
            pos=(0, 0.10),
            scale=0.075,
            fg=TEXT_COLOR,
            align=TextNode.ACenter,
            font=fonts.font(),
            mayChange=True,
            shadow=(0, 0, 0, 0.65),
        )
        self.sub_message = OnscreenText(
            text="",
            parent=self.root,
            pos=(0, -0.02),
            scale=0.048,
            fg=DIM_COLOR,
            align=TextNode.ACenter,
            font=fonts.font(),
            mayChange=True,
            shadow=(0, 0, 0, 0.65),
        )

        # --- lane indicator -------------------------------------------
        self.lane_pips = []
        for i in range(C.LANE_COUNT):
            pip = DirectFrame(
                parent=self.root,
                frameColor=(0.25, 0.28, 0.33, 0.8),
                frameSize=(-0.055, 0.055, -0.010, 0.010),
                pos=((i - 1) * 0.14, 0, -0.80),
                relief=1,
                state="normal",
            )
            self.lane_pips.append(pip)

        self.hint = OnscreenText(
            text="",
            parent=self.root,
            pos=(-a + 0.06, -0.94),
            scale=0.036,
            fg=(0.5, 0.56, 0.64, 1.0),
            align=TextNode.ALeft,
            font=fonts.font(),
            mayChange=True,
        )
        self._flash = 0.0

    # ------------------------------------------------------------------
    def update(self, session: GameSession, dt: float = 0.0) -> None:
        hud = session.hud
        self.score_text.setText(f"{hud.score:,}".replace(",", "."))
        self.distance_text.setText(f"{hud.distance:,.0f} m".replace(",", "."))
        self.speed_text.setText(f"{hud.speed * 3.6:.0f} km/h")

        if hud.combo > 0:
            self.combo_text.setText(f"x{hud.multiplier}  ({hud.combo})")
        else:
            self.combo_text.setText("")

        if hud.invulnerable:
            self._flash += dt * 9.0
        pulse = 0.55 + 0.45 * (0.5 + 0.5 * math.sin(self._flash))
        for index, pip in enumerate(self.life_pips):
            on = index < hud.lives
            color = LIFE_ON if on else LIFE_OFF
            if on and hud.invulnerable:
                color = (LIFE_ON[0] * pulse, LIFE_ON[1] * pulse, LIFE_ON[2] * pulse, 1.0)
            pip["frameColor"] = color

        for index, pip in enumerate(self.lane_pips):
            active = index == hud.lane
            pip["frameColor"] = ACCENT if active else (0.25, 0.28, 0.33, 0.8)

        if hud.goal_text:
            self.goal_text.setText(fonts.tr(hud.goal_text))
            self.goal_bar.show()
            self.goal_bar["value"] = hud.goal_progress * 100.0
        else:
            self.goal_text.setText("")
            self.goal_bar.hide()

        self._state_message(session)

    # ------------------------------------------------------------------
    def _state_message(self, session: GameSession) -> None:
        if session.state is SessionState.TRACKING_LOST:
            self.set_message("TRACKING PERDIDO", "Volte para o campo de visão da câmera", WARN_COLOR)
        elif session.state is SessionState.PAUSED:
            self.set_message("PAUSADO", "ESC para voltar ao menu, P para continuar", TEXT_COLOR)
        elif session.state is SessionState.GAME_OVER:
            self.set_message("GAME OVER", "", WARN_COLOR)
        elif session.state is SessionState.LEVEL_COMPLETE:
            self.set_message("FASE CONCLUÍDA", "", GOOD_COLOR)
        elif session.state is SessionState.RUNNING:
            self.clear_message()

    # ------------------------------------------------------------------
    def set_message(self, text: str, sub: str = "", color=TEXT_COLOR) -> None:
        self.message.setText(fonts.tr(text))
        self.message["fg"] = color
        self.sub_message.setText(fonts.tr(sub))

    def clear_message(self) -> None:
        self.message.setText("")
        self.sub_message.setText("")

    def set_hint(self, text: str) -> None:
        self.hint.setText(fonts.tr(text))

    def show(self) -> None:
        self.root.show()

    def hide(self) -> None:
        self.root.hide()

    def destroy(self) -> None:
        self.goal_bar.destroy()
        for pip in self.life_pips + self.lane_pips:
            pip.destroy()
        self.root.removeNode()
