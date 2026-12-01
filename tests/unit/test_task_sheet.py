"""Spec 006 AC4-AC7: what the sheet says (label words, reasons, computed marks, date, disclaimer).

The text is checked on the page-building functions; the PDF itself is checked in
``test_task_run.py``. Synthetic network from ``test_task_planner``.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import pytest
from test_task_planner import (
    FIELDS,
    A,
    B,
    _east,
    _leg,
    _line_network,
    _planner,
    _route,
    _task,
)

from comp_prep.task.critical import critical_points
from comp_prep.task.planner import FAST, NO_ROUTE_DATA, Option
from comp_prep.task.sheet import DISCLAIMER, _entries, _footer, _header, _summary


def _texts(entries: list[list[tuple[str, float, str, str]]]) -> list[str]:
    return [line for entry in entries for line, _, _, _ in entry]


def test_computed_caution_height_says_computed_and_caution_with_the_reason() -> None:
    planner = _planner(_task(_east(60)), _line_network(), FIELDS)
    gap = planner.result(_leg(None, A, B))
    points = critical_points(Option(FAST, [gap]))

    lines = _texts(_entries(points))

    main = next(line for line in lines if line.startswith("km 0"))
    assert "min 1800 m computed  CAUTION" in main
    assert any(line.strip() == f"CAUTION: {NO_ROUTE_DATA}" for line in lines)


def test_known_ok_height_has_no_extra_words() -> None:
    planner = _planner(_task(_east(60)), _line_network(), FIELDS)
    ok = planner.result(_leg(_route("R1", A, B)))
    main = _texts(_entries(critical_points(Option(FAST, [ok]))))[0]
    assert main == "km 0  T1 -> T2:  min 1800 m"


def test_unsafe_summary_spells_out_the_reasons_and_counts_the_rest() -> None:
    planner = _planner(_task(_east(60)), _line_network(), FIELDS)
    trap = planner.result(_leg(_route("R1", A, B, reasons=("3 of 10 pilots landed out",))))
    gap = planner.result(_leg(None, B, A))
    lines = [t for t, _, _, _ in _summary(Option(FAST, [trap, gap]))]
    assert lines[0] == "UNSAFE because:"
    assert any("T1 -> T2 (R1): trap: 3 of 10 pilots landed out" in t for t in lines)
    assert any("1 part(s) without route data" in t for t in lines)
    assert any("1 part(s) CAUTION: marked CAUTION below, with the reasons" in t for t in lines)


def test_ok_summary_says_why_it_is_ok() -> None:
    planner = _planner(_task(_east(60)), _line_network(), FIELDS)
    ok = planner.result(_leg(_route("R1", A, B)))
    assert _summary(Option(FAST, [ok]))[0][0].startswith("OK: every part has route data")


def test_header_and_footer_carry_date_label_disclaimer_and_assumptions() -> None:
    planner = _planner(_task(_east(60)), _line_network(), FIELDS)
    option = Option(FAST, [planner.result(_leg(None, A, B))])
    fig = plt.figure()
    try:
        _header(fig, _task(_east(60)), option, 1, 2, "map", "2027-08-03")
        _footer(fig, "Polar: LS3, 20 % worse.")
        texts = [t.get_text() for t in fig.texts]
    finally:
        plt.close(fig)
    assert "Test day  (sheet of 2027-08-03)" in texts
    assert "CAUTION" in texts
    assert DISCLAIMER in texts
    assert any(t.startswith("Assumptions: Polar: LS3, 20 % worse.") for t in texts)


# --- AAT (spec 006 AC12) ---------------------------------------------------------------------


def _aat_option(note: str = "") -> Option:
    from test_task_aat import _aat
    from test_task_aat import _planner as _aat_planner

    from comp_prep.task.model import CYLINDER, Zone

    (option,) = _aat_planner(_aat(Zone(CYLINDER, 15000.0))).options()
    assert option.aat is not None
    option.aat.note = note
    return option


def test_aat_table_shows_plan_time_and_per_area_nearer_planned_farther() -> None:
    from comp_prep.task.sheet import MAIN_PT, _aat_entries

    option = _aat_option()
    assert option.aat is not None
    entries = _aat_entries(option.aat)
    lines = _texts(entries)

    assert lines[0] == "AAT plan 90 km = 0:45"
    assert any("at 120 km/h (test); minimum time 0:30" in t for t in lines)
    assert "Area TP" in lines
    mains = [(t, size) for entry in entries for t, size, _, _ in entry if t.startswith(
        ("nearer", "planned", "farther"))]  # fmt: skip
    assert [t.split(":")[0] for t, _ in mains] == ["nearer", "planned", "farther"]
    assert all(size >= MAIN_PT for _, size in mains)  # AC12: main lines 12 pt
    assert mains[1][0] == "planned: by 0:23  min 1400 m"
    assert mains[0][0].startswith("nearer: -15 km -0:07  min ")
    assert mains[2][0].startswith("farther: +15 km +0:07  min ")
    assert any("be here by this time after the start" in t for t in lines)


def test_aat_note_is_in_capitals_and_marked() -> None:
    from comp_prep.task.sheet import _aat_entries

    option = _aat_option("task ends early at this speed: 9 min short")
    assert option.aat is not None
    lines = _texts(_aat_entries(option.aat))
    assert any("TASK ENDS EARLY AT THIS SPEED: 9 MIN SHORT" in t for t in lines)


def test_aat_header_says_the_planned_distance_and_time() -> None:
    from test_task_aat import _aat

    from comp_prep.task.model import CYLINDER, Zone

    option = _aat_option()
    fig = plt.figure()
    _header(fig, _aat(Zone(CYLINDER, 15000.0)), option, 1, 1, "map", "2027-08-03")
    texts = [t.get_text() for t in fig.texts]
    plt.close(fig)
    assert "AAT planned 90 km = 0:45 at 120 km/h (min. time 0:30)" in texts


def test_aat_sheet_with_a_sector_area_is_written(tmp_path: Path) -> None:
    from test_task_aat import FIELDS as AAT_FIELDS
    from test_task_aat import Flat, _aat, _network
    from test_task_aat import _planner as _aat_planner

    from comp_prep.task.model import SECTOR, Zone
    from comp_prep.task.sheet import write_sheet

    task = _aat(Zone(SECTOR, 15000.0, start_radial_deg=0.0, end_radial_deg=180.0))
    options = _aat_planner(task).options()
    pdf = tmp_path / "sheet.pdf"
    write_sheet(pdf, task, options, _network(), AAT_FIELDS, Flat(), "test", "2027-08-03")  # type: ignore[arg-type]
    assert pdf.read_bytes().startswith(b"%PDF")


def test_symmetric_sector_area_is_drawn_as_the_wedge_the_planner_uses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from matplotlib.patches import Wedge
    from test_task_aat import FIELDS as AAT_FIELDS
    from test_task_aat import Flat, _aat, _network
    from test_task_aat import _planner as _aat_planner

    import comp_prep.task.sheet as sheet
    from comp_prep.task.model import SECTOR, SYMMETRIC, Zone

    drawn: list[tuple[float, float]] = []
    real = Wedge

    def wedge(*args: object, **kw: object) -> object:
        drawn.append((float(args[2]), float(args[3])))  # type: ignore[arg-type]
        return real(*args, **kw)  # type: ignore[arg-type]

    monkeypatch.setattr("comp_prep.task.sheet.Wedge", wedge)
    task = _aat(Zone(SECTOR, 15000.0, orientation=SYMMETRIC, half_angle_deg=45.0))
    sheet.write_sheet(tmp_path / "s.pdf", task, _aat_planner(task).options(), _network(),
                      AAT_FIELDS, Flat(), "test", "2027-08-03")  # type: ignore[arg-type]  # fmt: skip
    # opened east (45-135 deg bearing) = 90-135 = -45 .. 90-45 = 45 deg anticlockwise from east
    assert drawn and drawn[0] == pytest.approx((-45.0, 45.0), abs=0.5)


def test_an_unsafe_turn_row_is_marked_unsafe_with_its_reasons() -> None:
    import dataclasses

    from comp_prep.task.aat import FARTHER
    from comp_prep.task.sheet import _aat_entries

    option = _aat_option()
    assert option.aat is not None
    area = option.aat.areas[0]
    planned = area.rows[1]
    unsafe = dataclasses.replace(planned, role=FARTHER, delta_m=20000.0, delta_s=600.0,
                                 commit_m_msl=None, no_field=True, label="UNSAFE",
                                 reasons=("no usable field reachable: too far",),
                                 be_here_s=None)  # fmt: skip
    option.aat.areas[0] = dataclasses.replace(area, rows=(planned, unsafe))
    lines = _texts(_aat_entries(option.aat))
    assert "farther: +20 km +0:10  NO FIELD  UNSAFE" in lines
    assert any("UNSAFE: no usable field reachable: too far" in t for t in lines)


def test_a_climb_area_left_twice_gets_one_box_with_both_heights_in_flying_order() -> None:
    from comp_prep.task.critical import COMMIT, PNR, CriticalPoint
    from comp_prep.task.sheet import height_boxes

    def point(kind: str, along: float, height: float | None, where_: str = "T5") -> CriticalPoint:
        return CriticalPoint(kind, along, 42.5, 13.0, where_, "leave", height, "", "OK")

    points = [point(COMMIT, 10, 2280), point(PNR, 12, None), point(COMMIT, 60, 2430),
              point(COMMIT, 30, 1900, "T6")]  # fmt: skip
    boxes = height_boxes(points)
    assert [[p.height_m_msl for p in box] for box in boxes] == [[2280, 2430], [1900]]


def test_heights_reach_the_map_as_never_dropped_boxes_with_their_marks() -> None:
    from comp_prep.task.critical import COMMIT, FEW_FIELDS, NO_FIELD, PNR, TRAP, CriticalPoint
    from comp_prep.task.sheet import (
        LABEL_COLOUR,
        PRIORITY_FIELD,
        PRIORITY_HEIGHT,
        PRIORITY_NOTE,
        PRIORITY_TURN,
        PRIORITY_TURNPOINT,
        PRIORITY_WARNING,
        _point_labels,
    )

    def point(kind: str, along: float, height: float | None, label: str = "OK",
              computed: bool = False) -> CriticalPoint:  # fmt: skip
        return CriticalPoint(kind, along, 42.5, 13.0, "T5", "leave", height, "", label,
                             computed=computed)  # fmt: skip

    points = [point(COMMIT, 10, 2280, "CAUTION", computed=True), point(PNR, 12, None),
              point(COMMIT, 60, 2430), point(NO_FIELD, 70, None, "UNSAFE"),
              point(TRAP, 80, None), point(FEW_FIELDS, 90, None)]  # fmt: skip
    fig = plt.figure()
    labels = _point_labels(fig.add_subplot(), points, lambda lat, lon: (lon, lat))
    plt.close(fig)

    heights = [lab for lab in labels if lab.priority == PRIORITY_HEIGHT]
    assert len(heights) == 1  # one box for the climb area left twice
    box = heights[0]
    assert box.text == "1st 2280 m* C\n2nd 2430 m"  # flying order, each with its own marks
    assert not box.droppable
    assert box.style["bbox"]["ls"] == "--"  # one height is computed: dashed frame
    assert box.style["bbox"]["edgecolor"] == LABEL_COLOUR["CAUTION"]  # the worse label
    assert {lab.text for lab in labels if lab.priority == PRIORITY_WARNING} == {"NO FIELD", "TRAP"}
    assert all(not lab.droppable for lab in labels)  # only field names may be dropped
    # the PO's order: heights, warnings, turnpoint names, AAT turn tags, notes, field names
    assert (PRIORITY_HEIGHT < PRIORITY_WARNING < PRIORITY_TURNPOINT < PRIORITY_TURN
            < PRIORITY_NOTE < PRIORITY_FIELD)  # fmt: skip


def test_two_points_of_no_return_at_one_spot_share_one_label() -> None:
    from comp_prep.task.critical import PNR, CriticalPoint
    from comp_prep.task.sheet import _point_labels

    def pnr(along: float, lon: float) -> CriticalPoint:
        return CriticalPoint(PNR, along, 42.5, lon, "x", "point of no return", None, "", "OK")

    fig = plt.figure()
    labels = _point_labels(fig.add_subplot(), [pnr(10, 13.0), pnr(50, 13.001), pnr(90, 13.5)],
                           lambda lat, lon: (lon, lat))  # fmt: skip
    plt.close(fig)
    assert sorted(lab.text for lab in labels) == ["PNR", "PNR x2"]
