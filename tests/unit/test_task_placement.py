"""PO 2026-12-01 (option B): map labels never cover each other, stay on the map, and a label
moved off its point is joined to it by a thin line; heights are never dropped."""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import pytest
from matplotlib.axes import Axes
from matplotlib.text import Annotation

from comp_prep.task.placement import Label, _overlap, place_labels

BOX = {"bbox": {"facecolor": "white", "edgecolor": "black", "boxstyle": "round,pad=0.2"}}


def _axes() -> Axes:
    fig = plt.figure(figsize=(4, 4))
    ax = fig.add_axes((0.05, 0.05, 0.9, 0.9))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 10)
    ax.set_aspect("equal")
    return ax


def test_crowded_heights_do_not_cover_each_other_and_stay_on_the_map() -> None:
    ax = _axes()
    labels = [Label(5 + 0.05 * i, 5, f"{2000 + 10 * i} m", 0, {"fontsize": 8, **BOX})
              for i in range(12)]  # fmt: skip

    placed = place_labels(ax, labels)

    assert len(placed) == 12  # a height is never dropped
    frame = ax.get_window_extent()
    for i, a in enumerate(placed):
        assert frame.x0 <= a.box.x0 and a.box.x1 <= frame.x1
        assert frame.y0 <= a.box.y0 and a.box.y1 <= frame.y1
        for b in placed[i + 1 :]:
            assert _overlap(a.box, b.box) == 0
    assert any(p.leader for p in placed)  # some had to move: joined by a line
    lines = [t for t in ax.texts if isinstance(t, Annotation) and t.arrow_patch is not None]
    assert len(lines) == sum(p.leader for p in placed)
    plt.close("all")


def test_a_lone_label_sits_next_to_its_point_without_a_line() -> None:
    ax = _axes()
    (placed,) = place_labels(ax, [Label(5, 5, "2470 m", 0, {"fontsize": 8, **BOX})])
    assert not placed.leader and placed.offset_pt[0] == 0 and placed.offset_pt[1] > 0
    plt.close("all")


def test_important_labels_are_placed_first_and_small_ones_dropped_when_full() -> None:
    ax = _axes()
    big = {"fontsize": 40, **BOX}
    labels = [Label(5, 5, "field", 5, {"fontsize": 6}, droppable=True)]
    labels += [Label(x, y, "8888 m", 0, big) for x in (2, 5, 8) for y in (2, 5, 8)]

    placed = place_labels(ax, labels)

    texts = [p.label.text for p in placed]
    assert texts.count("8888 m") == 9 and "field" not in texts
    assert placed[0].label.priority == 0
    plt.close("all")


def test_a_label_near_the_edge_moves_inside() -> None:
    ax = _axes()
    (placed,) = place_labels(ax, [Label(5, 9.95, "2470 m", 0, {"fontsize": 8, **BOX})])
    frame = ax.get_window_extent()
    assert placed.box.y1 <= frame.y1 and placed.offset_pt[1] < 0  # below its point
    plt.close("all")


@pytest.mark.parametrize("fontsize", [6, 8, 12])
def test_label_size_follows_the_font(fontsize: int) -> None:
    ax = _axes()
    (placed,) = place_labels(ax, [Label(5, 5, "2470 m", 0, {"fontsize": fontsize, **BOX})])
    assert placed.box.height == pytest.approx(fontsize * 100 / 72 * 1.9, rel=0.35)
    plt.close("all")
