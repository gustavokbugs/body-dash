"""Tunable gameplay constants.

Everything here is expressed in SI-ish units:
    distance -> meters
    time     -> seconds
    speed    -> meters / second

The whole simulation is deliberately engine agnostic: no Panda3D, no
MediaPipe, no OS calls.  That is what makes the game testable headless.
"""

from __future__ import annotations

# --------------------------------------------------------------------------
# Track / lanes
# --------------------------------------------------------------------------
LANE_COUNT = 3
LANE_LEFT = 0
LANE_CENTER = 1
LANE_RIGHT = 2

#: Lateral world position (X) of each lane centre, in meters.
LANE_X = (-1.7, 0.0, 1.7)

#: Half width of the player's collision box, in meters.
PLAYER_HALF_WIDTH = 0.42

#: Half depth (along the track) of the player's collision box, in meters.
PLAYER_HALF_DEPTH = 0.35

# --------------------------------------------------------------------------
# Player body / vertical geometry
# --------------------------------------------------------------------------
PLAYER_STAND_HEIGHT = 1.75
PLAYER_CROUCH_HEIGHT = 0.95

#: Eye height used by the first person camera (fraction of body height).
EYE_HEIGHT_RATIO = 0.94

# --------------------------------------------------------------------------
# Movement timings
# --------------------------------------------------------------------------
#: Seconds to slide from one lane to the neighbouring one.
LANE_CHANGE_TIME = 0.20

#: Total airborne time of a jump.
JUMP_DURATION = 0.72
#: Apex height of the jump (meters above ground).
JUMP_HEIGHT = 1.05

#: Nominal crouch time -- what the solver assumes and what a tap produces.
CROUCH_DURATION = 0.70
#: Minimum time the crouch is held even if the pose ends early.
CROUCH_MIN_TIME = 0.30
#: A player who *stays* low keeps the character crouched up to this long,
#: instead of the character popping up and down under them.
CROUCH_MAX_HOLD = 2.50
#: How long a single SQUAT event keeps the crouch "held".  The recogniser
#: re-emits SQUAT every frame while the player is low, so repeated events
#: mean "still down" and silence means "stood up".
CROUCH_HOLD_GRACE = 0.18

#: Cooldown after landing / standing up before the next vertical action.
VERTICAL_RECOVERY = 0.10

# --------------------------------------------------------------------------
# Speed / difficulty
# --------------------------------------------------------------------------
BASE_SPEED = 8.0
MAX_SPEED = 17.0
#: How much the endless mode accelerates, in m/s per meter travelled.
SPEED_RAMP_PER_METER = 0.0035

#: Experimental "running" locomotion may add at most this much on top.
RUN_SPEED_BONUS = 4.0
RUN_SPEED_LERP = 1.5  # how fast the bonus is blended in/out

# --------------------------------------------------------------------------
# Lives / damage
# --------------------------------------------------------------------------
STARTING_LIVES = 3
INVULNERABILITY_TIME = 1.4

# --------------------------------------------------------------------------
# Obstacle geometry
# --------------------------------------------------------------------------
#: Vertical span [bottom, top] of each obstacle kind, in meters.
BLOCK_SPAN = (0.0, 2.60)
LOW_SPAN = (0.0, 0.55)       # jump over it
HIGH_SPAN = (1.15, 2.60)     # duck under it

BLOCK_DEPTH = 0.80
LOW_DEPTH = 0.60
HIGH_DEPTH = 0.60

# --------------------------------------------------------------------------
# Generation safety rules ("never generate an impossible level")
# --------------------------------------------------------------------------
#: Time the human needs to see the obstacle and start reacting.
MIN_REACTION_TIME = 0.45

#: Extra safety margin applied on top of every feasibility check.
SAFETY_MARGIN = 0.12

#: Distance ahead of the player where new chunks are materialised.
SPAWN_AHEAD_DISTANCE = 120.0

#: Distance behind the player where obstacles are recycled.
DESPAWN_BEHIND_DISTANCE = 15.0

# --------------------------------------------------------------------------
# Score
# --------------------------------------------------------------------------
SCORE_PER_METER = 1.0
SCORE_PER_DODGE = 25.0
COMBO_STEP = 5             # dodges needed to raise the multiplier
COMBO_MAX_MULTIPLIER = 8
COMBO_GRACE_TIME = 6.0     # combo decays if nothing is dodged for this long

# --------------------------------------------------------------------------
# Metrics estimation
# --------------------------------------------------------------------------
#: Fallback stride length (meters) when step detection is unreliable.
DEFAULT_STRIDE = 0.72
