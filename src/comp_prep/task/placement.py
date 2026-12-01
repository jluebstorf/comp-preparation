"""Labels on the task map that never cover each other (PO 2026-12-01, option B).

Each label tries spots around its point, nearest first: above, below, right, left, then rings
farther out in eight directions. The first spot that stays inside the map and covers no label
already placed (nor any labelled point) wins; a label moved away from its point gets a thin
line to it. Labels are placed most important first. If no free spot is left, an important label
takes the spot that covers least (it is never dropped: a height must stay on the map); a label
marked ``droppable`` (a small field name) is left out instead.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from matplotlib.axes import Axes
from matplotlib.transforms import Bbox

RINGS = (1.0, 1.7, 2.5, 3.4, 4.5)  # multiples of the label's half size plus a gap
DIRECTIONS = 8
GAP_PT = 4.0
LEADER_FROM_PT = 14.0  # farther than this from its point: a thin line joins them
ANCHOR_PX = 4.0  # half size of the space kept free around each labelled point
FRAME_PAD = 0.35  # a label's frame reaches this many font sizes beyond its text


@dataclass
class Label:
    x: float  # data coordinates of the point it belongs to
    y: float
    text: str
    priority: int  # lower = placed first
    style: dict[str, Any] = field(default_factory=dict)  # fontsize, weight, color, bbox ...
    droppable: bool = False


@dataclass
class Placed:
    label: Label
    box: Bbox  # display coordinates, padded
    offset_pt: tuple[float, float]
    leader: bool


def _candidates(half_w: float, half_h: float) -> list[tuple[float, float]]:
    """Offsets (points) of the label's centre, nearest first."""
    w, h = half_w + GAP_PT, half_h + GAP_PT
    out = [(0.0, h), (0.0, -h), (w, 0.0), (-w, 0.0)]
    for ring in RINGS[1:]:
        for i in range(DIRECTIONS):
            a = 2 * math.pi * i / DIRECTIONS + math.pi / 2
            out.append((ring * w * math.cos(a), ring * h * math.sin(a)))
    return out


def _overlap(a: Bbox, b: Bbox) -> float:
    dx = min(a.x1, b.x1) - max(a.x0, b.x0)
    dy = min(a.y1, b.y1) - max(a.y0, b.y0)
    return dx * dy if dx > 0 and dy > 0 else 0.0


def _inside(box: Bbox, frame: Bbox) -> bool:
    return bool(
        box.x0 >= frame.x0 and box.y0 >= frame.y0 and box.x1 <= frame.x1 and box.y1 <= frame.y1
    )


def place_labels(ax: Axes, labels: list[Label]) -> list[Placed]:
    """Draw ``labels`` on ``ax`` without overlaps where possible; returns where each went.
    Call it after the map's limits and aspect are final."""
    fig = ax.figure
    ax.apply_aspect()  # an equal aspect moves the map only when drawn: settle it first
    renderer = fig.canvas.get_renderer()  # type: ignore[attr-defined]
    frame = ax.get_window_extent(renderer)
    to_px = fig.dpi / 72.0
    taken: list[Bbox] = []
    for label in labels:  # keep every labelled point itself uncovered
        px, py = ax.transData.transform((label.x, label.y))
        taken.append(Bbox.from_extents(px - ANCHOR_PX, py - ANCHOR_PX, px + ANCHOR_PX,
                                       py + ANCHOR_PX))  # fmt: skip
    anchors = list(taken)
    placed: list[Placed] = []
    for label in sorted(labels, key=lambda lab: lab.priority):
        px, py = ax.transData.transform((label.x, label.y))
        probe = ax.annotate(label.text, (label.x, label.y), xytext=(0, 0),
                            textcoords="offset points", ha="center", va="center",
                            **label.style)  # fmt: skip
        text = probe.get_window_extent(renderer)  # the text only: its frame is sized on draw
        probe.remove()
        pad = FRAME_PAD * float(label.style.get("fontsize", 8)) * to_px  # the frame around it
        size = Bbox.from_extents(text.x0 - pad, text.y0 - pad, text.x1 + pad, text.y1 + pad)
        half_w, half_h = size.width / 2 / to_px, size.height / 2 / to_px
        own = next((a for a in anchors if a.contains(px, py)), None)
        best: tuple[tuple[bool, float, int], tuple[float, float], Bbox] | None = None
        for i, (dx, dy) in enumerate(_candidates(half_w, half_h)):
            cx, cy = px + dx * to_px, py + dy * to_px
            box = Bbox.from_extents(cx - size.width / 2, cy - size.height / 2,
                                    cx + size.width / 2, cy + size.height / 2)  # fmt: skip
            covered = sum(_overlap(box, t) for t in taken if t is not own)
            score = (not _inside(box, frame), covered, i)
            if best is None or score < best[0]:
                best = (score, (dx, dy), box)
            if score[0] is False and covered == 0:
                break
        if best is None:  # there is always at least one candidate spot
            raise ValueError("no spot tried for a label")
        (outside, covered, _), (dx, dy), box = best
        if (outside or covered > 0) and label.droppable:
            continue
        leader = math.hypot(dx, dy) > LEADER_FROM_PT
        style = dict(label.style)
        if leader:
            style["arrowprops"] = {"arrowstyle": "-", "lw": 0.5, "color": "#444444",
                                   "shrinkA": 0, "shrinkB": 2}  # fmt: skip
        ax.annotate(label.text, (label.x, label.y), xytext=(dx, dy), textcoords="offset points",
                    ha="center", va="center", annotation_clip=False, **style)  # fmt: skip
        taken.append(box)
        placed.append(Placed(label, box, (dx, dy), leader))
    return placed
