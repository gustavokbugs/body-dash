"""Regressions for bugs found by reviewing and by running the real build.

Each test here failed before its fix.  They are kept together so the story
of *why* the code looks the way it does stays attached to the code.
"""

from __future__ import annotations

import numpy as np

from bodydash.core import constants as C
from bodydash.core.events import MovementEvent, MovementType
from bodydash.core.levels import GameMode
from bodydash.core.player import PlayerController, VerticalState
from bodydash.core.session import SessionState, build_session


# --------------------------------------------------------------------------
# A one-frame blip in the depth signal used to stand the player up
# --------------------------------------------------------------------------
def _hold_crouch(controller: PlayerController, seconds: float, blip_at: float | None = None):
    """Feed continuous SQUAT for `seconds`, optionally with one stray SQUAT_END.

    Returns the height at every frame, so a character that pops up and back
    down is visible -- checking only the final state would miss it, because
    the very next SQUAT starts a fresh crouch.
    """
    dt = 1 / 60
    heights = []
    for _ in range(int(seconds / dt)):
        now = controller.state.time
        if blip_at is not None and abs(now - blip_at) < dt / 2:
            controller.handle(MovementEvent(MovementType.SQUAT_END, timestamp=now))
        else:
            controller.handle(MovementEvent(MovementType.SQUAT, timestamp=now))
        controller.update(dt)
        heights.append(controller.state.height)
    return heights


def test_a_held_crouch_stays_down():
    controller = PlayerController()
    heights = _hold_crouch(controller, 1.5)
    assert controller.state.vertical is VerticalState.CROUCHING
    assert controller.state.height == C.PLAYER_CROUCH_HEIGHT
    # once down (the blend takes ~0.14 s), it must never come back up
    assert max(heights[20:]) == C.PLAYER_CROUCH_HEIGHT


def test_a_stray_squat_end_does_not_pop_the_player_up():
    """The recogniser can emit one SQUAT_END on a noisy frame.

    Before the fix that single event latched `_crouch_released`, so the
    character stood up ~0.3 s later and immediately crouched again -- a
    visible pop, and a lost life if it happened under a HIGH obstacle.
    Checking only the end state hides it, because the next SQUAT starts a
    new crouch; the whole height trace is what shows the bug.
    """
    controller = PlayerController()
    heights = _hold_crouch(controller, 1.5, blip_at=0.12)
    assert controller.state.vertical is VerticalState.CROUCHING
    popped = [h for h in heights[20:] if h > C.PLAYER_CROUCH_HEIGHT + 1e-6]
    assert not popped, f"personagem levantou {len(popped)} quadros no meio do agachamento"


def test_a_real_stand_up_still_ends_the_crouch():
    """The fix must not turn a genuine release into a stuck crouch."""
    controller = PlayerController()
    controller.handle(MovementEvent(MovementType.SQUAT, timestamp=0.0))
    controller.update(1 / 60)
    controller.handle(MovementEvent(MovementType.SQUAT_END, timestamp=controller.state.time))
    for _ in range(60):
        controller.update(1 / 60)
    assert controller.state.vertical is VerticalState.GROUND


# --------------------------------------------------------------------------
# Losing the camera must not make a run impossible to quit
# --------------------------------------------------------------------------
def _lose_tracking(session) -> None:
    lost = MovementEvent(MovementType.TRACKING_LOST, timestamp=0.0)
    session.update(1 / 60, [lost])
    for _ in range(120):
        session.update(1 / 60)


def test_a_run_can_be_quit_while_tracking_is_lost():
    session = build_session(GameMode.ENDLESS, seed=7)
    _lose_tracking(session)
    assert session.state is SessionState.TRACKING_LOST

    session.pause()
    assert session.state is SessionState.PAUSED, "ESC/P ficavam sem efeito e a partida travava"


def test_pausing_during_tracking_loss_survives_recovery():
    """Recovering the camera must not silently un-pause the game."""
    session = build_session(GameMode.ENDLESS, seed=7)
    _lose_tracking(session)
    session.pause()
    session.update(1 / 60, [MovementEvent(MovementType.TRACKING_RECOVERED, timestamp=0.0)])
    for _ in range(200):
        session.update(1 / 60)
    assert session.state is SessionState.PAUSED


# --------------------------------------------------------------------------
# Off-frame landmarks used to paint a band across the preview
# --------------------------------------------------------------------------
def test_landmarks_outside_the_frame_do_not_smear_the_preview():
    from bodydash.pose.fake_provider import render_preview
    from bodydash.pose.provider import LANDMARK_COUNT, PoseFrame

    points = np.zeros((LANDMARK_COUNT, 4), dtype=np.float32)
    points[:, 3] = 0.0
    points[0] = (-0.02, 0.5, 0.0, 0.9)      # off the left edge
    points[1] = (0.5, -0.05, 0.0, 0.9)      # above the top edge
    frame = PoseFrame(timestamp=0.0, points=points, tracked=True)

    image = render_preview(frame, size=(320, 240))
    lit = int(((image == (90, 220, 255)).all(axis=2)).sum())
    assert lit <= 18, f"{lit} pixels pintados; um marcador off-frame virou faixa"


def test_visible_landmarks_are_still_drawn():
    from bodydash.pose.fake_provider import render_preview
    from bodydash.pose.provider import LANDMARK_COUNT, PoseFrame

    points = np.zeros((LANDMARK_COUNT, 4), dtype=np.float32)
    points[0] = (0.5, 0.5, 0.0, 0.9)
    frame = PoseFrame(timestamp=0.0, points=points, tracked=True)
    image = render_preview(frame, size=(320, 240))
    assert ((image == (90, 220, 255)).all(axis=2)).sum() >= 4


# --------------------------------------------------------------------------
# Panda3D caches textures by path, so charts need fresh names
# --------------------------------------------------------------------------
def test_each_chart_render_writes_new_file_names(tmp_path):
    """Reusing score.png left the player looking at the previous filter."""
    from bodydash.app import charts

    first = charts.render_all([], [], [], directory=tmp_path)
    second = charts.render_all([], [], [], directory=tmp_path)

    assert first and second
    for key, path in second.items():
        assert path != first[key], f"{key} reaproveitou o nome do arquivo"


def test_old_chart_files_are_cleaned_up(tmp_path):
    from bodydash.app import charts

    for _ in range(4):
        charts.render_all([], [], [], directory=tmp_path)
    stems = {p.stem.rsplit("-", 1)[-1] for p in tmp_path.glob("*.png")}
    assert len(stems) == 1, f"lixo acumulado: {sorted(tmp_path.glob('*.png'))}"
