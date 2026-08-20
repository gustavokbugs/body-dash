"""Headless gameplay simulator.

Runs the autopilot over many seeds with no window, no camera and no GPU,
and reports whether the generated track is actually clearable.  This is
the fastest way to check a balance change::

    python -m bodydash.tools.simulate --seeds 20 --distance 5000
    python -m bodydash.tools.simulate --levels
"""

from __future__ import annotations

import argparse
import statistics
import sys
import time

from ..core import constants as C
from ..core.events import MovementEvent, MovementType
from ..core.levels import CAMPAIGN, GameMode
from ..core.session import SessionState, build_session
from ..diagnostics.autopilot import Autopilot


def run_endless(seed: int, distance: float, dt: float, skill: float, running: bool) -> dict:
    session = build_session(GameMode.ENDLESS, seed=seed, running_locomotion=running)
    bot = Autopilot(skill=skill)
    frames = 0
    limit = int(distance / (C.BASE_SPEED * dt) * 3) + 20000
    while not session.finished and session.distance < distance and frames < limit:
        events = bot.decide(session)
        if running:
            events.append(
                MovementEvent(
                    MovementType.RUNNING,
                    timestamp=session.player.state.time,
                    data={"intensity": 1.0},
                )
            )
        session.update(dt, events)
        frames += 1
    metrics = session.result or session.metrics.finalize(
        session.score.state.score, session.score.state.best_combo
    )
    stats = session.generator.stats
    return {
        "seed": seed,
        "distance": session.distance,
        "lives": session.lives,
        "hits": metrics.obstacles_hit,
        "dodged": metrics.obstacles_dodged,
        "speed": session.speed,
        "score": int(metrics.score),
        "accepted": stats.accepted,
        "rejected": stats.rejected,
        "fallbacks": stats.fallbacks,
        "from_library": stats.from_library,
        "procedural": stats.procedural,
        "frames": frames,
    }


def run_level(index: int, seed: int, dt: float, skill: float) -> dict:
    session = build_session(GameMode.LEVEL, level_index=index, seed=seed)
    bot = Autopilot(skill=skill)
    frames = 0
    while not session.finished and frames < 400000:
        session.update(dt, bot.decide(session))
        frames += 1
    return {
        "level": index,
        "state": session.state.value,
        "won": session.state is SessionState.LEVEL_COMPLETE,
        "distance": session.distance,
        "elapsed": session.elapsed,
        "lives": session.lives,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Simulador headless do BodyDash")
    parser.add_argument("--seeds", type=int, default=10)
    parser.add_argument("--distance", type=float, default=4000.0)
    parser.add_argument("--fps", type=float, default=90.0)
    parser.add_argument("--skill", type=float, default=1.0, help="0..1 - quao bem o bot joga")
    parser.add_argument("--running", action="store_true", help="liga a locomocao experimental")
    parser.add_argument("--levels", action="store_true", help="roda a campanha inteira")
    args = parser.parse_args(argv)

    dt = 1.0 / max(15.0, args.fps)
    started = time.perf_counter()

    if args.levels:
        print(f"{'fase':>5} {'resultado':>16} {'dist':>8} {'tempo':>7} {'vidas':>6}")
        print("-" * 48)
        failures = 0
        for level in CAMPAIGN:
            row = run_level(level.index, level.index * 13, dt, args.skill)
            failures += 0 if row["won"] else 1
            print(
                f"{row['level']:>5} {row['state']:>16} {row['distance']:>8.0f} "
                f"{row['elapsed']:>7.1f} {row['lives']:>6}"
            )
        print("-" * 48)
        print(f"{len(CAMPAIGN) - failures}/{len(CAMPAIGN)} fases vencidas "
              f"em {time.perf_counter() - started:.1f}s")
        return 1 if failures else 0

    print(f"{'seed':>5} {'dist':>8} {'vidas':>6} {'hits':>5} {'desv':>6} "
          f"{'vel':>6} {'aceitos':>8} {'rejeit':>7} {'fallb':>6}")
    print("-" * 68)
    rows = []
    for seed in range(args.seeds):
        row = run_endless(seed, args.distance, dt, args.skill, args.running)
        rows.append(row)
        print(
            f"{row['seed']:>5} {row['distance']:>8.0f} {row['lives']:>6} {row['hits']:>5} "
            f"{row['dodged']:>6} {row['speed']:>6.1f} {row['accepted']:>8} "
            f"{row['rejected']:>7} {row['fallbacks']:>6}"
        )
    print("-" * 68)
    damaged = [r for r in rows if r["lives"] < C.STARTING_LIVES]
    total_rejected = sum(r["rejected"] for r in rows)
    total_accepted = sum(r["accepted"] for r in rows)
    print(f"seeds com dano:      {len(damaged)}/{len(rows)}")
    print(f"distancia mediana:   {statistics.median(r['distance'] for r in rows):.0f} m")
    print(f"taxa de rejeicao:    {total_rejected / max(1, total_accepted + total_rejected):.1%}")
    print(f"fallbacks:           {sum(r['fallbacks'] for r in rows)}")
    print(f"biblioteca/procedural: {sum(r['from_library'] for r in rows)}/"
          f"{sum(r['procedural'] for r in rows)}")
    print(f"tempo:               {time.perf_counter() - started:.1f}s")
    return 1 if damaged else 0


if __name__ == "__main__":
    sys.exit(main())
