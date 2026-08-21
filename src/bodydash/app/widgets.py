"""Small DirectGUI helpers so the screens stay readable."""

from __future__ import annotations

from direct.gui.DirectGui import (
    DirectButton,
    DirectCheckButton,
    DirectEntry,
    DirectFrame,
    DirectLabel,
    DirectOptionMenu,
    DirectScrolledFrame,
    DirectSlider,
)
from direct.gui.OnscreenText import OnscreenText
from panda3d.core import TextNode

from . import fonts

BG = (0.06, 0.08, 0.11, 0.94)
PANEL = (0.11, 0.14, 0.18, 0.96)
BUTTON = (0.16, 0.21, 0.28, 1.0)
BUTTON_HOVER = (0.22, 0.34, 0.48, 1.0)
BUTTON_DOWN = (0.30, 0.50, 0.72, 1.0)
BUTTON_DISABLED = (0.12, 0.14, 0.17, 1.0)
TEXT = (0.90, 0.94, 0.98, 1.0)
DIM = (0.60, 0.68, 0.76, 1.0)
ACCENT = (0.30, 0.64, 1.0, 1.0)
DANGER = (0.80, 0.28, 0.30, 1.0)
OK = (0.30, 0.68, 0.42, 1.0)


def title(parent, text, pos=(0, 0.78), scale=0.10, color=TEXT):
    return OnscreenText(
        text=fonts.tr(text),
        parent=parent,
        pos=pos,
        scale=scale,
        fg=color,
        align=TextNode.ACenter,
        font=fonts.font(),
        mayChange=True,
    )


def label(parent, text, pos, scale=0.045, color=TEXT, align=TextNode.ALeft, wordwrap=None):
    return OnscreenText(
        text=fonts.tr(text),
        parent=parent,
        pos=pos,
        scale=scale,
        fg=color,
        align=align,
        font=fonts.font(),
        mayChange=True,
        wordwrap=wordwrap,
    )


def button(parent, text, pos, command, width=8.0, scale=0.055, color=BUTTON, extra=None):
    kwargs = dict(
        text=fonts.tr(text),
        parent=parent,
        pos=(pos[0], 0, pos[1]),
        scale=scale,
        command=command,
        frameColor=(color, BUTTON_HOVER, BUTTON_DOWN, BUTTON_DISABLED),
        text_fg=TEXT,
        text_scale=0.9,
        text_pos=(0, -0.22),
        text_font=fonts.font(),
        relief=1,
        frameSize=(-width / 2, width / 2, -0.55, 0.75),
        borderWidth=(0.06, 0.06),
        pressEffect=1,
    )
    if extra:
        kwargs.update(extra)
    return DirectButton(**kwargs)


def panel(parent, frame_size, pos=(0, 0, 0), color=PANEL):
    return DirectFrame(
        parent=parent,
        frameColor=color,
        frameSize=frame_size,
        pos=pos,
        relief=1,
        borderWidth=(0.01, 0.01),
        state="normal",
    )


def entry(parent, pos, width=14, initial="", scale=0.05, numeric=False, focus_in=None):
    return DirectEntry(
        parent=parent,
        pos=(pos[0], 0, pos[1]),
        scale=scale,
        width=width,
        initialText=initial,
        numLines=1,
        focus=0,
        frameColor=(0.16, 0.19, 0.24, 1.0),
        text_fg=TEXT,
        entryFont=fonts.font(),
        focusInCommand=focus_in,
    )


def option_menu(parent, pos, items, initial=0, command=None, scale=0.05, width=8):
    return DirectOptionMenu(
        parent=parent,
        pos=(pos[0], 0, pos[1]),
        scale=scale,
        items=[fonts.tr(i) for i in items],
        initialitem=initial,
        command=command,
        text_font=fonts.font(),
        frameColor=BUTTON,
        text_fg=TEXT,
        highlightColor=BUTTON_HOVER,
        item_frameColor=BUTTON,
        item_text_fg=TEXT,
        popupMarker_frameColor=ACCENT,
        text_scale=0.85,
        item_text_scale=0.85,
        relief=1,
    )


def checkbox(parent, text, pos, value, command, scale=0.045):
    return DirectCheckButton(
        parent=parent,
        text=fonts.tr(text),
        pos=(pos[0], 0, pos[1]),
        scale=scale,
        indicatorValue=1 if value else 0,
        command=command,
        text_fg=TEXT,
        text_font=fonts.font(),
        text_align=TextNode.ALeft,
        text_pos=(1.0, -0.25),
        frameColor=BUTTON,
        boxRelief=1,
        relief=None,
    )


def set_checkbox(widget, value: bool) -> None:
    """Set a checkbox without firing its command.

    DirectCheckButton keeps the tick in ``indicatorValue`` and only redraws
    it from ``setIndicatorValue()``, so writing the option alone would leave
    the box showing the old state.
    """
    widget["indicatorValue"] = 1 if value else 0
    try:
        widget.setIndicatorValue()
    except Exception:  # pragma: no cover - depends on the DirectGUI version
        pass


def slider(parent, pos, value, range_=(0.0, 1.0), command=None, scale=0.45):
    return DirectSlider(
        parent=parent,
        pos=(pos[0], 0, pos[1]),
        scale=scale,
        value=value,
        range=range_,
        command=command,
        thumb_frameColor=ACCENT,
        frameColor=(0.18, 0.21, 0.26, 1.0),
    )


def scrolled(parent, frame_size, canvas_size, pos=(0, 0, 0)):
    return DirectScrolledFrame(
        parent=parent,
        pos=pos,
        frameSize=frame_size,
        canvasSize=canvas_size,
        frameColor=(0.09, 0.11, 0.15, 0.95),
        scrollBarWidth=0.05,
        verticalScroll_frameColor=(0.15, 0.18, 0.23, 1.0),
        verticalScroll_thumb_frameColor=ACCENT,
        manageScrollBars=True,
        autoHideScrollBars=True,
    )


def value_label(parent, text, pos, scale=0.042):
    return DirectLabel(
        parent=parent,
        text=fonts.tr(text),
        pos=(pos[0], 0, pos[1]),
        scale=scale,
        text_fg=DIM,
        text_font=fonts.font(),
        text_align=TextNode.ALeft,
        relief=None,
    )


def set_text(widget, text: str) -> None:
    """Update any of the widgets above with accent-safe text."""
    value = fonts.tr(text)
    if hasattr(widget, "setText"):
        widget.setText(value)
    else:  # DirectGui component
        widget["text"] = value
