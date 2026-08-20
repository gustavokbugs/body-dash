"""Debug mode overlay (F3).

Shows everything the PRD asks for: landmarks, confidence, recognised
events, player state, thresholds, current lane, speed, FPS, tracking
status and pose latency -- plus the live camera image when available.
"""

from __future__ import annotations

import numpy as np
from direct.gui.OnscreenImage import OnscreenImage
from direct.gui.OnscreenText import OnscreenText
from panda3d.core import (
    LineSegs,
    NodePath,
    Texture,
    TextNode,
    TransparencyAttrib,
)

from ..pose.provider import POSE_EDGES, PoseFrame

PANEL_X = 0.05
PANEL_Y = 0.74
SKELETON_W = 0.34
SKELETON_H = 0.34


class DebugOverlay:
    def __init__(self, base) -> None:
        self.base = base
        self.root = base.aspect2d.attachNewNode("debug")
        self.root.hide()
        self.visible = False
        a = base.getAspectRatio()

        self.text = OnscreenText(
            text="",
            parent=self.root,
            pos=(-a + PANEL_X, PANEL_Y),
            scale=0.036,
            fg=(0.75, 0.95, 0.80, 1.0),
            align=TextNode.ALeft,
            mayChange=True,
            shadow=(0, 0, 0, 0.8),
        )
        self.skeleton_root: NodePath = self.root.attachNewNode("skeleton")
        self.skeleton_root.setPos(a - SKELETON_W - 0.08, 0, -0.55)
        self._skeleton_node: NodePath | None = None

        self.preview: OnscreenImage | None = None
        self._texture = Texture("camera-preview")
        self._preview_shape: tuple[int, int] | None = None
        self._events: list[str] = []

    # ------------------------------------------------------------------
    def toggle(self) -> bool:
        self.visible = not self.visible
        if self.visible:
            self.root.show()
        else:
            self.root.hide()
        return self.visible

    def set_visible(self, visible: bool) -> None:
        self.visible = visible
        (self.root.show if visible else self.root.hide)()

    # ------------------------------------------------------------------
    def note_events(self, names: list[str]) -> None:
        for name in names:
            self._events.append(name)
        del self._events[:-6]

    # ------------------------------------------------------------------
    def update(
        self,
        session_snapshot: dict,
        recognizer_debug: dict,
        provider_info: dict,
        thresholds: dict,
        frame: PoseFrame | None,
        render_fps: float,
        preview: np.ndarray | None = None,
    ) -> None:
        if not self.visible:
            return

        lines = [
            "== BODYDASH DEBUG ==",
            f"render fps {render_fps:6.1f}   pose fps {recognizer_debug.get('fps', 0):5.1f}"
            f"   latencia {recognizer_debug.get('latency_ms', 0):5.1f} ms",
            f"provider  {provider_info.get('provider')}/{provider_info.get('backend', '-')}"
            f"  inf {provider_info.get('inference_ms', 0)} ms  degradado {provider_info.get('degraded', 0)}",
            f"camera    {provider_info.get('camera')}",
            "",
            f"tracking  {'OK ' if recognizer_debug.get('tracked') else 'PERDIDO'}"
            f"  visib {recognizer_debug.get('visibility', 0):.2f}",
            f"offset    {recognizer_debug.get('offset', 0):+.2f}  (limiar {thresholds.get('step', 0):.2f}"
            f" / solta {thresholds.get('step_release', 0):.2f})  centro {recognizer_debug.get('center_x', 0):.3f}",
            f"subida    {recognizer_debug.get('hip_rise', 0):+.2f}  vel {recognizer_debug.get('hip_velocity', 0):+.2f}"
            f"  (salto {thresholds.get('jump', 0):.2f} / {thresholds.get('jump_velocity', 0):.2f})",
            f"agacham.  {recognizer_debug.get('squat_depth', 0):+.2f}  (limiar {thresholds.get('squat_depth', 0):.2f})",
            f"joelhos   E {recognizer_debug.get('knee_left', 0):+.2f}  D {recognizer_debug.get('knee_right', 0):+.2f}"
            f"  cadencia {recognizer_debug.get('cadence', 0):.0f}",
            "",
            f"estado    {session_snapshot.get('state')}  modo {session_snapshot.get('mode')}"
            f"  fase {session_snapshot.get('level')}",
            f"faixa     {session_snapshot.get('lane')} (pos {session_snapshot.get('lane_pos')})"
            f"  vertical {session_snapshot.get('vertical')}  y {session_snapshot.get('y')}",
            f"vidas     {session_snapshot.get('lives')}  invul {session_snapshot.get('invulnerable')}"
            f"  score {session_snapshot.get('score')}  combo {session_snapshot.get('combo')}",
            f"velocid.  {session_snapshot.get('speed')} m/s  dificuldade {session_snapshot.get('difficulty')}"
            f"  dist {session_snapshot.get('distance')} m",
            f"gerador   {session_snapshot.get('gen')}  obstaculos {session_snapshot.get('obstacles')}",
            "",
            "eventos:  " + " ".join(self._events[-6:]),
        ]
        self.text.setText("\n".join(lines))
        self._draw_skeleton(frame)
        if preview is not None:
            self._draw_preview(preview)

    # ------------------------------------------------------------------
    def _draw_skeleton(self, frame: PoseFrame | None) -> None:
        if self._skeleton_node is not None:
            self._skeleton_node.removeNode()
            self._skeleton_node = None
        if frame is None or not frame.tracked:
            return

        segs = LineSegs("pose")
        segs.setThickness(2.0)

        def to_screen(index: int) -> tuple[float, float]:
            x, y = frame.xy(index)
            # normalised image (y down) -> local overlay space
            return (x * SKELETON_W, (1.0 - y) * SKELETON_H)

        for a_idx, b_idx in POSE_EDGES:
            va = frame.visibility(a_idx)
            vb = frame.visibility(b_idx)
            alpha = max(0.15, min(1.0, (va + vb) * 0.5))
            segs.setColor(0.35, 0.85, 1.0, alpha)
            ax, ay = to_screen(a_idx)
            bx, by = to_screen(b_idx)
            segs.moveTo(ax, 0, ay)
            segs.drawTo(bx, 0, by)

        # joints
        for index in range(frame.points.shape[0]):
            visibility = frame.visibility(index)
            if visibility < 0.3:
                continue
            x, y = to_screen(index)
            segs.setColor(1.0, 0.82, 0.3, min(1.0, visibility))
            segs.moveTo(x - 0.004, 0, y)
            segs.drawTo(x + 0.004, 0, y)

        self._skeleton_node = self.skeleton_root.attachNewNode(segs.create())

    # ------------------------------------------------------------------
    def _draw_preview(self, image: np.ndarray) -> None:
        try:
            height, width = image.shape[:2]
            if self._preview_shape != (width, height):
                self._texture.setup2dTexture(width, height, Texture.TUnsignedByte, Texture.FRgb)
                self._preview_shape = (width, height)
                if self.preview is not None:
                    self.preview.destroy()
                a = self.base.getAspectRatio()
                self.preview = OnscreenImage(
                    image=self._texture,
                    parent=self.root,
                    pos=(a - 0.30, 0, 0.62),
                    scale=(0.26, 1, 0.26 * height / max(1, width)),
                )
                self.preview.setTransparency(TransparencyAttrib.MAlpha)
            # Panda expects BGR bottom-up, which is exactly OpenCV's layout flipped.
            self._texture.setRamImage(np.flipud(image).tobytes())
        except Exception:  # pragma: no cover - preview is cosmetic
            pass

    # ------------------------------------------------------------------
    def destroy(self) -> None:
        if self.preview is not None:
            self.preview.destroy()
        self.root.removeNode()
