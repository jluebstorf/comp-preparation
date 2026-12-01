"""Spec 006 AC4-AC7: what the sheet says (label words, reasons, computed marks, date, disclaimer).

The text is checked on the page-building functions; the PDF itself is checked in
``test_task_run.py``. Synthetic network from ``test_task_planner``.
"""

from __future__ import annotations

import matplotlib.pyplot as plt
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
