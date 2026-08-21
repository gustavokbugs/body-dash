"""Live camera preview widget.

The same widget serves four places:

* the small picture-in-picture in a corner during gameplay;
* the large preview on the calibration screen;
* the camera chooser;
* the debug overlay.

It owns a Panda3D texture that is re-uploaded from a BGR ``numpy`` array.
Uploads are throttled, because the render loop runs much faster than any
webcam and re-sending the same pixels would just burn bandwidth.
"""

from __future__ import annotations

import logging
import time

import numpy as np
from direct.gui.DirectGui import DirectFrame
from direct.gui.OnscreenImage import OnscreenImage
from direct.gui.OnscreenText import OnscreenText
from panda3d.core import LineSegs, NodePath, TextNode, Texture, TransparencyAttrib

from ..data.config import CAMERA_PREVIEW_CORNERS, CAMERA_PREVIEW_SIZES
from ..pose.provider import POSE_EDGES, PoseFrame
from . import fonts

log = logging.getLogger(__name__)

#: Widths (in aspect2d units) for each size name from the settings.
SIZES = dict(zip(CAMERA_PREVIEW_SIZES, (0.0, 0.22, 0.32, 0.44)))
SIZE_ORDER = CAMERA_PREVIEW_SIZES

#: Anchors, as (x sign, y sign) in aspect2d, for each corner name.
CORNERS = dict(
    zip(CAMERA_PREVIEW_CORNERS, ((1, -1), (-1, -1), (1, 1), (-1, 1)))
)
CORNER_ORDER = CAMERA_PREVIEW_CORNERS

MARGIN = 0.045


class CameraView:
    """A live camera image with an optional skeleton overlay."""

    def __init__(
        self,
        base,
        parent: NodePath | None = None,
        width: float = 0.32,
        corner: str | None = "inferior-direito",
        anchor: tuple[float, float] | None = None,
        max_fps: float = 20.0,
        show_skeleton: bool = True,
        show_label: bool = True,
    ) -> None:
        self.base = base
        self.root = (parent if parent is not None else base.aspect2d).attachNewNode("camera-view")
        self.width = width
        #: Either a corner name (anchored to the window edge) or ``None``
        #: plus an explicit ``anchor`` position, used by the full screens.
        self.corner = corner
        self.anchor = anchor
        self.max_fps = max_fps
        self.show_skeleton = show_skeleton

        self._texture = Texture("camera-view")
        self._image: OnscreenImage | None = None
        self._shape: tuple[int, int] | None = None
        self._last_upload = 0.0
        self._skeleton: NodePath | None = None
        self._holder = self.root.attachNewNode("holder")
        self._frame_bg: DirectFrame | None = None
        self._aspect = 3 / 4

        self.label: OnscreenText | None = None
        if show_label:
            self.label = OnscreenText(
                text="",
                parent=self.root,
                pos=(0, 0),
                scale=0.032,
                fg=(0.75, 0.82, 0.90, 1.0),
                align=TextNode.ACenter,
                font=fonts.font(),
                mayChange=True,
                shadow=(0, 0, 0, 0.8),
            )
        self._placeholder = OnscreenText(
            text=fonts.tr("sem imagem"),
            parent=self.root,
            pos=(0, 0),
            scale=0.036,
            fg=(0.55, 0.60, 0.68, 1.0),
            align=TextNode.ACenter,
            font=fonts.font(),
            mayChange=True,
        )
        self.root.hide()
        self._visible = False
        # Place the placeholder and the label now: without this they sit at
        # the origin until the first image arrives, so 'sem imagem' lands in
        # the middle of the screen exactly when there is no camera.
        self._relayout()

    # ------------------------------------------------------------------
    @property
    def visible(self) -> bool:
        return self._visible

    def show(self) -> None:
        self._visible = True
        self.root.show()

    def hide(self) -> None:
        self._visible = False
        self.root.hide()

    def set_visible(self, visible: bool) -> None:
        (self.show if visible else self.hide)()

    # ------------------------------------------------------------------
    def configure(
        self,
        width: float | None = None,
        corner: str | None = None,
        anchor: tuple[float, float] | None = None,
    ) -> None:
        if width is not None:
            self.width = max(0.0, width)
        if corner is not None and corner in CORNERS:
            self.corner = corner
        if anchor is not None:
            self.anchor = anchor
            self.corner = None
        self._relayout()

    def set_text(self, text: str) -> None:
        if self.label is not None:
            self.label.setText(fonts.tr(text))

    # ------------------------------------------------------------------
    def update(self, image: np.ndarray | None, frame: PoseFrame | None = None) -> None:
        """Feed the newest camera image (BGR) and, optionally, its pose."""
        if not self._visible:
            return
        if image is None:
            self._placeholder.show()
            self._clear_skeleton()
            return

        now = time.perf_counter()
        if now - self._last_upload >= 1.0 / max(1.0, self.max_fps):
            self._last_upload = now
            self._upload(image)

        if self.show_skeleton:
            self._draw_skeleton(frame)
        else:
            # Otherwise the last skeleton stays frozen over a moving image.
            self._clear_skeleton()

    # ------------------------------------------------------------------
    def _upload(self, image: np.ndarray) -> None:
        try:
            if image.ndim != 3 or image.shape[2] < 3:
                return
            height, width = image.shape[:2]
            if self._shape != (width, height):
                self._texture.setup2dTexture(width, height, Texture.TUnsignedByte, Texture.FRgb)
                self._shape = (width, height)
                self._aspect = height / max(1, width)
                self._build_image()
            # Panda stores 3-component textures as BGR and expects the rows
            # bottom-up, which is exactly OpenCV's BGR buffer flipped.
            data = np.ascontiguousarray(np.flipud(image[:, :, :3]))
            self._texture.setRamImage(data.tobytes())
            self._placeholder.hide()
        except Exception as exc:  # pragma: no cover - preview is cosmetic
            log.debug("preview da camera falhou: %s", exc)

    def _build_image(self) -> None:
        if self._image is not None:
            self._image.destroy()
            self._image = None
        if self._frame_bg is not None:
            self._frame_bg.destroy()
            self._frame_bg = None
        self._frame_bg = DirectFrame(
            parent=self._holder,
            frameColor=(0.10, 0.13, 0.18, 0.85),
            frameSize=(-1.06, 1.06, -1.06, 1.06),
            relief=1,
            borderWidth=(0.02, 0.02),
            state="normal",
        )
        self._image = OnscreenImage(image=self._texture, parent=self._holder, scale=(1.0, 1, 1.0))
        self._image.setTransparency(TransparencyAttrib.MNone)
        self._relayout()

    # ------------------------------------------------------------------
    def _relayout(self) -> None:
        half_w = self.width * 0.5
        half_h = half_w * self._aspect
        if self.corner is None and self.anchor is not None:
            x, y = self.anchor
        else:
            sign_x, sign_y = CORNERS.get(self.corner or "", (1, -1))
            aspect = self.base.getAspectRatio()
            x = sign_x * (aspect - MARGIN - half_w)
            y = sign_y * (1.0 - MARGIN - half_h)
        self._holder.setPos(x, 0, y)
        self._holder.setScale(half_w, 1, half_h)
        self._placeholder.setPos(x, y)
        if self.label is not None:
            self.label.setPos(x, y - half_h - 0.055)

    # ------------------------------------------------------------------
    def _clear_skeleton(self) -> None:
        if self._skeleton is not None:
            self._skeleton.removeNode()
            self._skeleton = None

    def _draw_skeleton(self, frame: PoseFrame | None) -> None:
        self._clear_skeleton()
        if frame is None or not frame.tracked or self._image is None:
            return
        segs = LineSegs("preview-pose")
        segs.setThickness(2.0)

        def to_local(index: int) -> tuple[float, float]:
            # normalised image -> the unit square the image occupies, with
            # the same horizontal mirror the preview uses.
            x, y = frame.xy(index)
            return (1.0 - 2.0 * x, 1.0 - 2.0 * y)

        for a_idx, b_idx in POSE_EDGES:
            alpha = max(0.2, min(1.0, (frame.visibility(a_idx) + frame.visibility(b_idx)) * 0.5))
            segs.setColor(0.30, 0.90, 1.0, alpha)
            ax, ay = to_local(a_idx)
            bx, by = to_local(b_idx)
            segs.moveTo(ax, 0, ay)
            segs.drawTo(bx, 0, by)
        self._skeleton = self._holder.attachNewNode(segs.create())
        self._skeleton.setTransparency(TransparencyAttrib.MAlpha)
        self._skeleton.setBin("fixed", 20)
        self._skeleton.setDepthTest(False)

    # ------------------------------------------------------------------
    def destroy(self) -> None:
        self._clear_skeleton()
        if self._image is not None:
            self._image.destroy()
        if self._frame_bg is not None:
            self._frame_bg.destroy()
        self.root.removeNode()
