"""Labels on the task map that never cover each other (PO 2026-12-01, option B).

Each label tries spots around its point, nearest first (by the gap between its box and the
point). The first spot that stays inside the map, covers no label already placed (nor any
labelled point), and whose line to the point crosses no other label or line, wins; spots more
than ``LEADER_MAX_PT`` away are tried only when nothing nearer is free. A label moved away from
its point gets a dotted black line with a white edge (unlike the solid area outlines); a height
or warning also gets a ring at the point (review 2026-12-01). Labels are placed most
important first. If no free spot is left, an important label takes the spot that covers least
(it is never dropped: a height must stay on the map); a ``droppable`` label (a small field
name) is left out.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from matplotlib.axes import Axes
from matplotlib.patheffects import withStroke
from matplotlib.transforms import Bbox

RINGS = (1.0, 1.7, 2.5, 3.4, 4.5, 6.0, 8.0, 10.5)  # multiples of half size plus a gap
DIRECTIONS = 16
GAP_PT = 4.0
LEADER_GAP_PT = 6.0  # a box farther than this from its point gets a line to it
LEADER_MAX_PT = 34.0  # about 12 mm on A5: farther spots only when nothing nearer is free
ANCHOR_PT = 3.0  # half size of the space kept free around each labelled point
FOREIGN_PT = 9.0  # no label this close to another height's point (it would read as its own)
FRAME_PAD = 0.35  # a label's frame reaches this many font sizes beyond its text
LEADER_STYLE = {"arrowstyle": "-", "lw": 0.7, "color": "black", "linestyle": (0, (1.5, 1.2)),
                "shrinkA": 0, "shrinkB": 0}  # fmt: skip

Point = tuple[float, float]


@dataclass
class Label:
    x: float  # data coordinates of the point it belongs to
    y: float
    text: str
    priority: int  # lower = placed first
    style: dict[str, Any] = field(default_factory=dict)  # fontsize, weight, color, bbox ...
    droppable: bool = False
    ring: bool = False  # moved off its point: also mark the point with a ring (heights)


@dataclass
class Placed:
    label: Label
    box: Bbox  # display coordinates, padded
    offset_pt: tuple[float, float]
    leader: bool


def _candidates(half_w: float, half_h: float) -> list[tuple[float, float]]:
    """Offsets (points) of the label's centre, nearest first by the gap to the point."""
    w, h = half_w + GAP_PT, half_h + GAP_PT
    out = [(0.0, h), (0.0, -h), (w, 0.0), (-w, 0.0)]
    for ring in RINGS[1:]:
        for i in range(DIRECTIONS):
            a = 2 * math.pi * i / DIRECTIONS + math.pi / 2
            out.append((ring * w * math.cos(a), ring * h * math.sin(a)))
    order = range(len(out))  # equal gaps: above, below, right, left, then the rings
    return [
        out[i] for i in sorted(order, key=lambda i: (round(_gap(out[i], half_w, half_h), 1), i))
    ]


def _gap(offset: tuple[float, float], half_w: float, half_h: float) -> float:
    """Distance (points) from the point to the nearest edge of a box centred at ``offset``."""
    dx = max(0.0, abs(offset[0]) - half_w)
    dy = max(0.0, abs(offset[1]) - half_h)
    return math.hypot(dx, dy)


def _overlap(a: Bbox, b: Bbox) -> float:
    dx = min(a.x1, b.x1) - max(a.x0, b.x0)
    dy = min(a.y1, b.y1) - max(a.y0, b.y0)
    return dx * dy if dx > 0 and dy > 0 else 0.0


def _inside(box: Bbox, frame: Bbox) -> bool:
    return bool(
        box.x0 >= frame.x0 and box.y0 >= frame.y0 and box.x1 <= frame.x1 and box.y1 <= frame.y1
    )


def _nearest_on_box(box: Bbox, p: Point) -> Point:
    return (min(max(p[0], box.x0), box.x1), min(max(p[1], box.y0), box.y1))


def _segment_hits_box(a: Point, b: Point, box: Bbox) -> bool:
    """True if the segment a-b passes through the inside of ``box`` (Liang-Barsky)."""
    t0, t1 = 0.0, 1.0
    dx, dy = b[0] - a[0], b[1] - a[1]
    for p, q in ((-dx, a[0] - box.x0), (dx, box.x1 - a[0]), (-dy, a[1] - box.y0),
                 (dy, box.y1 - a[1])):  # fmt: skip
        if p == 0:
            if q <= 0:
                return False
            continue
        t = q / p
        if p < 0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
        if t0 >= t1:
            return False
    return t1 - t0 > 1e-9


def _box_distance(box: Bbox, p: Point) -> float:
    q = _nearest_on_box(box, p)
    return math.hypot(q[0] - p[0], q[1] - p[1])


def _segments_cross(a: Point, b: Point, c: Point, d: Point) -> bool:
    def side(p: Point, q: Point, r: Point) -> float:
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    return (side(a, b, c) * side(a, b, d) < 0) and (side(c, d, a) * side(c, d, b) < 0)


def place_labels(ax: Axes, labels: list[Label]) -> list[Placed]:
    """Draw ``labels`` on ``ax`` without overlaps where possible; returns where each went.
    Call it after the map's limits and aspect are final."""
    fig = ax.figure
    ax.apply_aspect()  # an equal aspect moves the map only when drawn: settle it first
    renderer = fig.canvas.get_renderer()  # type: ignore[attr-defined]  # Agg canvas has it
    frame = ax.get_window_extent(renderer)
    to_px = fig.dpi / 72.0
    keep = ANCHOR_PT * to_px
    anchors: list[Bbox] = []
    centres: list[Point] = []
    for label in labels:  # keep every labelled point itself uncovered
        px, py = ax.transData.transform((label.x, label.y))
        anchors.append(Bbox.from_extents(px - keep, py - keep, px + keep, py + keep))
        centres.append((float(px), float(py)))
    ringed = [k for k, label in enumerate(labels) if label.ring]  # heights and warnings
    boxes: list[Bbox] = []
    lines: list[tuple[Point, Point]] = []
    placed: list[Placed] = []
    order = sorted(range(len(labels)), key=lambda j: labels[j].priority)
    for j in order:
        label = labels[j]
        px, py = ax.transData.transform((label.x, label.y))
        anchor = (float(px), float(py))
        probe = ax.annotate(label.text, (label.x, label.y), xytext=(0, 0),
                            textcoords="offset points", ha="center", va="center",
                            **label.style)  # fmt: skip
        text = probe.get_window_extent(renderer)  # the text only: its frame is sized on draw
        probe.remove()
        pad = FRAME_PAD * float(label.style.get("fontsize", 8)) * to_px  # the frame around it
        size = Bbox.from_extents(text.x0 - pad, text.y0 - pad, text.x1 + pad, text.y1 + pad)
        half_w, half_h = size.width / 2 / to_px, size.height / 2 / to_px
        others = [a for k, a in enumerate(anchors) if k != j]
        foreign = [centres[k] for k in ringed if k != j and centres[k] != anchor]
        best: tuple[tuple[bool, float, int, bool, float], tuple[float, float], Bbox,
                    tuple[Point, Point] | None] | None = None  # fmt: skip
        for dx, dy in _candidates(half_w, half_h):
            cx, cy = px + dx * to_px, py + dy * to_px
            box = Bbox.from_extents(cx - size.width / 2, cy - size.height / 2,
                                    cx + size.width / 2, cy + size.height / 2)  # fmt: skip
            gap = _gap((dx, dy), half_w, half_h)
            line = (anchor, _nearest_on_box(box, anchor)) if gap > LEADER_GAP_PT else None
            covered = sum(_overlap(box, t) for t in boxes + others)
            own_gap = _box_distance(box, anchor)
            # a box nearer another height's point than its own (or touching it) reads as the
            # wrong height: as bad as covering a label (review 2026-12-01)
            covered += sum(1.0 for f in foreign
                           if _box_distance(box, f) < max(own_gap, FOREIGN_PT * to_px))  # fmt: skip
            crossings = sum(_segment_hits_box(a, b, box) for a, b in lines)
            if line is not None:
                crossings += sum(_segment_hits_box(*line, t) for t in boxes)  # labels only
                crossings += sum(_segments_cross(*line, a, b) for a, b in lines)
            score = (not _inside(box, frame), covered, crossings, gap > LEADER_MAX_PT, gap)
            if best is None or score < best[0]:
                best = (score, (dx, dy), box, line)
            if not score[0] and covered == 0 and crossings == 0 and gap <= LEADER_MAX_PT:
                break
        if best is None:  # there is always at least one candidate spot
            raise ValueError("no spot tried for a label")
        (outside, covered, crossings, _, _), (dx, dy), box, line = best
        if (outside or covered > 0 or crossings > 0) and label.droppable:
            continue
        style = dict(label.style)
        if line is not None:
            style["arrowprops"] = dict(LEADER_STYLE)
        note = ax.annotate(label.text, (label.x, label.y), xytext=(dx, dy),
                           textcoords="offset points", ha="center", va="center",
                           annotation_clip=False, **style)  # fmt: skip
        if line is not None:
            if note.arrow_patch is not None:
                note.arrow_patch.set_path_effects([withStroke(linewidth=2.2, foreground="white")])
            if label.ring:
                halo = [withStroke(linewidth=2.4, foreground="white")]
                ax.plot(label.x, label.y, marker="o", ms=4.5, mfc="none", mec="black", mew=1.1,
                        zorder=9, path_effects=halo)  # fmt: skip
            lines.append(line)
        boxes.append(box)
        placed.append(Placed(label, box, (dx, dy), line is not None))
    return placed
