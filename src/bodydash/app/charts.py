"""History charts.

Rendered with matplotlib (Agg backend, no GUI toolkit) to PNG files that
the game then displays as textures.  Charts are cached per profile and
re-rendered only when the run history changes.
"""

from __future__ import annotations

import itertools
import logging
from datetime import datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

from ..data import paths  # noqa: E402
from ..data.runs import RunRecord  # noqa: E402

log = logging.getLogger(__name__)

# Dark palette matching the in-game HUD.
BG = "#101418"
FG = "#e6edf3"
GRID = "#242c33"
ACCENT = "#4da3ff"
ACCENT_2 = "#ffb454"
ACCENT_3 = "#6ee7a8"

METRICS: dict[str, tuple[str, str, str]] = {
    # key: (attribute, title, unit)
    "score": ("score", "Score", "pts"),
    "distance": ("distance", "Distância", "m"),
    "duration": ("duration", "Duração", "min"),
    "calories": ("calories", "Calorias", "kcal"),
    "steps": ("steps", "Passos", ""),
    "cadence": ("cadence_spm", "Cadência", "passos/min"),
}


def _style(ax) -> None:
    ax.set_facecolor(BG)
    ax.grid(True, color=GRID, linewidth=0.8, alpha=0.9)
    ax.set_axisbelow(True)
    ax.tick_params(colors=FG, labelsize=8)
    for spine in ax.spines.values():
        spine.set_color(GRID)
    ax.title.set_color(FG)
    ax.xaxis.label.set_color(FG)
    ax.yaxis.label.set_color(FG)


def _new_figure(width: float = 7.2, height: float = 3.2):
    fig, ax = plt.subplots(figsize=(width, height), dpi=110)
    fig.patch.set_facecolor(BG)
    _style(ax)
    return fig, ax


def _save(fig, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, facecolor=BG, edgecolor="none")
    plt.close(fig)
    return path


def _values(runs: list[RunRecord], attribute: str) -> tuple[list[datetime], list[float]]:
    ordered = sorted(runs, key=lambda r: r.started_at)
    xs = [r.when for r in ordered]
    ys = []
    for r in ordered:
        value = float(getattr(r, attribute, 0.0) or 0.0)
        if attribute == "duration":
            value /= 60.0
        ys.append(value)
    return xs, ys


def metric_chart(runs: list[RunRecord], metric: str, out: Path | None = None) -> Path | None:
    """Line chart of one metric across the runs, plus a running average."""
    if metric not in METRICS:
        return None
    attribute, title, unit = METRICS[metric]
    xs, ys = _values(runs, attribute)
    path = out or (paths.charts_dir() / f"{metric}.png")
    fig, ax = _new_figure()
    if not xs:
        ax.text(0.5, 0.5, "Sem dados ainda", color=FG, ha="center", va="center", fontsize=13)
        ax.set_xticks([])
        ax.set_yticks([])
        return _save(fig, path)

    ax.plot(xs, ys, color=ACCENT, marker="o", markersize=3.5, linewidth=1.8, label=title)
    if len(ys) >= 4:
        window = max(2, min(7, len(ys) // 3))
        avg = [sum(ys[max(0, i - window + 1): i + 1]) / len(ys[max(0, i - window + 1): i + 1]) for i in range(len(ys))]
        ax.plot(xs, avg, color=ACCENT_2, linewidth=1.4, linestyle="--", label=f"media ({window})")
        legend = ax.legend(facecolor=BG, edgecolor=GRID, fontsize=8)
        for text in legend.get_texts():
            text.set_color(FG)
    ax.set_title(f"{title}" + (f" ({unit})" if unit else ""), fontsize=11)
    _format_dates(ax, xs)
    return _save(fig, path)


def activity_chart(daily: list[tuple[str, float, float]], out: Path | None = None) -> Path:
    """Bar chart of minutes played per day, with calories on a second axis."""
    path = out or (paths.charts_dir() / "activity.png")
    fig, ax = _new_figure()
    if not daily:
        ax.text(0.5, 0.5, "Sem atividade registrada", color=FG, ha="center", va="center", fontsize=13)
        ax.set_xticks([])
        ax.set_yticks([])
        return _save(fig, path)

    days = [datetime.fromisoformat(d) for d, _, _ in daily]
    minutes = [m for _, m, _ in daily]
    calories = [c for _, _, c in daily]
    ax.bar(days, minutes, color=ACCENT, width=0.7, label="minutos")
    ax.set_ylabel("minutos")
    twin = ax.twinx()
    twin.plot(days, calories, color=ACCENT_3, marker="o", markersize=3.5, linewidth=1.6, label="kcal")
    twin.set_ylabel("kcal", color=FG)
    twin.tick_params(colors=FG, labelsize=8)
    for spine in twin.spines.values():
        spine.set_color(GRID)
    ax.set_title("Atividade diária", fontsize=11)
    _format_dates(ax, days)
    return _save(fig, path)


def weight_chart(history: list[tuple[str, float]], out: Path | None = None) -> Path:
    path = out or (paths.charts_dir() / "weight.png")
    fig, ax = _new_figure(height=2.6)
    if not history:
        ax.text(0.5, 0.5, "Sem histórico de peso", color=FG, ha="center", va="center", fontsize=13)
        ax.set_xticks([])
        ax.set_yticks([])
        return _save(fig, path)
    xs = [datetime.fromisoformat(d) for d, _ in history]
    ys = [w for _, w in history]
    ax.plot(xs, ys, color=ACCENT_2, marker="o", markersize=4, linewidth=1.8)
    ax.set_title("Peso (kg)", fontsize=11)
    _format_dates(ax, xs)
    return _save(fig, path)


def _format_dates(ax, xs) -> None:
    if not xs:
        return
    seconds = (max(xs) - min(xs)).total_seconds()
    if seconds <= 1.0:
        # Every run has the same timestamp (imported or generated data):
        # dates would collapse into one tick, so drop them entirely.
        ax.set_xticks([])
        return
    if seconds > 86400 * 2:
        fmt = "%d/%m"
    elif seconds > 3600:
        fmt = "%d/%m %H:%M"
    else:
        fmt = "%H:%M"
    ax.xaxis.set_major_formatter(mdates.DateFormatter(fmt))
    for label in ax.get_xticklabels():
        label.set_rotation(20)
        label.set_horizontalalignment("right")


#: Bumped on every render so each batch of charts gets its own file names.
_render_counter = itertools.count(1)


def render_all(runs: list[RunRecord], daily, weights, directory: Path | None = None) -> dict[str, Path]:
    """Render every chart used by the history screen.

    Each call writes to fresh file names.  Panda3D's TexturePool caches
    textures by path and never re-reads a file that changed on disk, so
    reusing ``score.png`` would leave the player looking at the previous
    filter's chart forever.  Older batches are deleted as we go.
    """
    base = directory or paths.charts_dir()
    stamp = next(_render_counter)
    _clean_previous(base, stamp)

    out: dict[str, Path] = {}
    for metric in METRICS:
        path = metric_chart(runs, metric, base / f"{metric}-{stamp}.png")
        if path:
            out[metric] = path
    out["activity"] = activity_chart(daily, base / f"activity-{stamp}.png")
    out["weight"] = weight_chart(weights, base / f"weight-{stamp}.png")
    return out


def _clean_previous(base: Path, stamp: int) -> None:
    """Remove chart images from earlier renders, keeping the folder small."""
    try:
        base.mkdir(parents=True, exist_ok=True)
        for path in base.glob("*.png"):
            suffix = path.stem.rsplit("-", 1)[-1]
            if not suffix.isdigit() or int(suffix) < stamp:
                path.unlink(missing_ok=True)
    except OSError as exc:  # pragma: no cover - housekeeping only
        log.debug("nao foi possivel limpar graficos antigos: %s", exc)
