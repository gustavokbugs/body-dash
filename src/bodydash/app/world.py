"""3D scene: track, obstacles, lighting and the first-person camera.

Panda3D axes: +X right, +Y forward, +Z up.  The gameplay track coordinate
``z`` maps to Panda's ``y``, and gameplay height maps to Panda's ``z``.

All scenery is pooled and recycled, so the number of nodes stays constant
however far the player runs.
"""

from __future__ import annotations

from panda3d.core import (
    AmbientLight,
    CardMaker,
    DirectionalLight,
    Fog,
    NodePath,
    Vec4,
)

from ..core import constants as C
from ..core.obstacles import Obstacle, ObstacleKind

# --------------------------------------------------------------------------
# Look and feel
# --------------------------------------------------------------------------
SKY_COLOR = (0.05, 0.07, 0.10, 1.0)
FOG_COLOR = (0.06, 0.09, 0.13)
FOG_START = 55.0
FOG_END = 135.0

GROUND_COLOR = (0.13, 0.16, 0.21, 1.0)
LANE_LINE_COLOR = (0.24, 0.34, 0.44, 1.0)
PILLAR_COLOR = (0.17, 0.23, 0.30, 1.0)

KIND_COLOR = {
    ObstacleKind.BLOCK: (0.86, 0.27, 0.30, 1.0),
    ObstacleKind.LOW: (0.98, 0.72, 0.28, 1.0),
    ObstacleKind.HIGH: (0.32, 0.78, 0.95, 1.0),
}

TILE_LENGTH = 40.0
TILE_COUNT = 6
PILLAR_SPACING = 10.0
PILLAR_COUNT = 26
PILLAR_X = 4.6
OBSTACLE_POOL = 48

TRACK_HALF_WIDTH = 5.2


def make_box(loader, parent: NodePath, color) -> NodePath:
    """A unit cube (0..1 on each axis) ready to be scaled and placed.

    The bundled model carries a placeholder texture; it is switched off so
    the flat colour coding of the obstacle kinds stays readable.
    """
    node = loader.loadModel("models/box")
    node.reparentTo(parent)
    node.setTextureOff(1)
    node.setColor(Vec4(*color))
    return node


def place_box(node: NodePath, x: float, y: float, z: float, sx: float, sy: float, sz: float) -> None:
    """Centre a unit cube at (x, y) with its base at ``z``."""
    node.setScale(sx, sy, sz)
    node.setPos(x - sx * 0.5, y - sy * 0.5, z)


class World:
    """Owns every visual node of the running track."""

    def __init__(self, base, root: NodePath | None = None) -> None:
        self.base = base
        self.root = root if root is not None else base.render.attachNewNode("world")
        self.tiles: list[NodePath] = []
        self.lines: list[NodePath] = []
        self.pillars: list[NodePath] = []
        self.obstacle_nodes: list[NodePath] = []
        self.obstacle_map: dict[int, NodePath] = {}
        self._free: list[NodePath] = []
        self._build()

    # ------------------------------------------------------------------
    def _build(self) -> None:
        base, root = self.base, self.root
        base.setBackgroundColor(*SKY_COLOR)

        fog = Fog("track-fog")
        fog.setColor(*FOG_COLOR)
        fog.setLinearRange(FOG_START, FOG_END)
        root.setFog(fog)

        ambient = AmbientLight("ambient")
        ambient.setColor(Vec4(0.58, 0.62, 0.68, 1.0))
        root.setLight(root.attachNewNode(ambient))

        key = DirectionalLight("key")
        key.setColor(Vec4(0.95, 0.97, 1.00, 1.0))
        key_np = root.attachNewNode(key)
        key_np.setHpr(35, -55, 0)
        root.setLight(key_np)

        # --- ground tiles ---------------------------------------------
        maker = CardMaker("tile")
        maker.setFrame(-TRACK_HALF_WIDTH, TRACK_HALF_WIDTH, 0, TILE_LENGTH)
        for i in range(TILE_COUNT):
            tile = root.attachNewNode(maker.generate())
            tile.setP(-90)  # lay it flat
            tile.setTextureOff(1)
            tile.setColor(Vec4(*GROUND_COLOR))
            tile.setPos(0, i * TILE_LENGTH, 0)
            self.tiles.append(tile)

        # --- lane divider lines ---------------------------------------
        line_maker = CardMaker("line")
        line_maker.setFrame(-0.05, 0.05, 0, TILE_LENGTH)
        for i in range(TILE_COUNT):
            for x in (-0.85, 0.85):
                line = root.attachNewNode(line_maker.generate())
                line.setP(-90)
                line.setTextureOff(1)
                line.setColor(Vec4(*LANE_LINE_COLOR))
                line.setPos(x, i * TILE_LENGTH, 0.01)
                self.lines.append(line)

        # --- side pillars (speed cues) --------------------------------
        for i in range(PILLAR_COUNT):
            for sign in (-1, 1):
                pillar = make_box(self.base.loader, root, PILLAR_COLOR)
                place_box(pillar, sign * PILLAR_X, i * PILLAR_SPACING, 0.0, 0.4, 0.4, 3.4)
                self.pillars.append(pillar)

        # --- obstacle pool --------------------------------------------
        for _ in range(OBSTACLE_POOL):
            node = make_box(self.base.loader, root, KIND_COLOR[ObstacleKind.BLOCK])
            node.hide()
            self.obstacle_nodes.append(node)
            self._free.append(node)

    # ------------------------------------------------------------------
    def update(self, player_x: float, player_z: float, eye_height: float, obstacles: list[Obstacle]) -> None:
        self._recycle_scenery(player_z)
        self._sync_obstacles(player_z, obstacles)
        cam = self.base.camera
        cam.setPos(player_x, player_z, eye_height)
        # A slight lean towards the middle of the track reads as "leaning
        # into the run" without disorienting the player.
        cam.lookAt(player_x * 0.15, player_z + 34.0, eye_height * 0.80)

    # ------------------------------------------------------------------
    def _recycle_scenery(self, player_z: float) -> None:
        span = TILE_LENGTH * TILE_COUNT
        behind = player_z - TILE_LENGTH
        for tile in self.tiles:
            y = tile.getY()
            while y < behind:
                y += span
            tile.setY(y)
        for index, line in enumerate(self.lines):
            y = line.getY()
            while y < behind:
                y += span
            line.setY(y)

        pillar_span = PILLAR_SPACING * PILLAR_COUNT
        behind_p = player_z - PILLAR_SPACING
        for pillar in self.pillars:
            y = pillar.getY() + pillar.getSy() * 0.5
            new_y = y
            while new_y < behind_p:
                new_y += pillar_span
            if new_y != y:
                pillar.setY(new_y - pillar.getSy() * 0.5)

    # ------------------------------------------------------------------
    def _sync_obstacles(self, player_z: float, obstacles: list[Obstacle]) -> None:
        wanted = {}
        lo = player_z - 8.0
        hi = player_z + C.SPAWN_AHEAD_DISTANCE
        for obstacle in obstacles:
            if lo <= obstacle.z <= hi:
                wanted[obstacle.id] = obstacle

        # release nodes for obstacles that left the window
        for obstacle_id in list(self.obstacle_map):
            if obstacle_id not in wanted:
                node = self.obstacle_map.pop(obstacle_id)
                node.hide()
                self._free.append(node)

        for obstacle_id, obstacle in wanted.items():
            node = self.obstacle_map.get(obstacle_id)
            if node is None:
                if not self._free:
                    continue  # pool exhausted: skip the farthest ones
                node = self._free.pop()
                self.obstacle_map[obstacle_id] = node
                node.show()
            self._apply(node, obstacle)

    def _apply(self, node: NodePath, obstacle: Obstacle) -> None:
        low, high = obstacle.span
        height = max(0.05, high - low)
        width = 1.56
        depth = obstacle.depth
        place_box(node, C.LANE_X[obstacle.lane], obstacle.z, low, width, depth, height)
        color = KIND_COLOR[obstacle.kind]
        if obstacle.hit:
            color = (color[0] * 0.35, color[1] * 0.35, color[2] * 0.35, 1.0)
        node.setColor(Vec4(*color))

    # ------------------------------------------------------------------
    def reset(self) -> None:
        for node in list(self.obstacle_map.values()):
            node.hide()
            self._free.append(node)
        self.obstacle_map.clear()
        for index, tile in enumerate(self.tiles):
            tile.setY(index * TILE_LENGTH)
        for index, line in enumerate(self.lines):
            line.setY((index // 2) * TILE_LENGTH)
        for index, pillar in enumerate(self.pillars):
            pillar.setY((index // 2) * PILLAR_SPACING - pillar.getSy() * 0.5)

    def destroy(self) -> None:
        self.root.removeNode()
