"""Spec 006 AC1: reading the day's task file (SeeYou .cup task, XCSoar .tsk). Synthetic files."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from comp_prep.geo.cup import turnpoint_names
from comp_prep.task.cupfile import parse_cup_task, read_cup_task
from comp_prep.task.model import (
    CYLINDER,
    FINISH,
    LINE,
    SECTOR,
    START,
    SYMMETRIC,
    TURN,
    TaskFileError,
)
from comp_prep.task.tskfile import parse_tsk, read_task

HEADER = "name,code,country,lat,lon,elev,style,rwdir,rwlen,freq,desc"
POINTS = [
    '"RIETI","RIETI",IT,4225.782N,01250.934E,391.0m,4,,,,',
    '"START9","S9",IT,4227.000N,01251.000E,400.0m,1,,,,',
    '"NORTH","N",IT,4300.000N,01250.000E,900.0m,1,,,,',
    '"EAST","E",IT,4230.000N,01330.000E,800.0m,1,,,,',
    '"FIN","FIN",IT,4225.782N,01250.934E,391.0m,1,,,,',
]
TASK_LINE = '"Day 1","RIETI","START9","NORTH","EAST","FIN","RIETI"'
ZONES = [
    "ObsZone=0,Style=2,R1=5000m,A1=180,Line=1",
    "ObsZone=1,Style=1,R1=500m,A1=180",
    "ObsZone=2,Style=1,R1=2km,A1=180",
    "ObsZone=3,Style=3,R1=3000m,A1=180",
]


def _cup(*task_rows: str, points: list[str] | None = None) -> str:
    rows = [HEADER, *(POINTS if points is None else points), "-----Related Tasks-----"]
    return "\n".join([*rows, *task_rows]) + "\n"


def test_racing_task_gives_start_turnpoints_finish_with_their_zones() -> None:
    task = parse_cup_task(_cup(TASK_LINE, *ZONES))

    assert task.name == "Day 1"
    assert [p.name for p in task.points] == ["START9", "NORTH", "EAST", "FIN"]
    assert [p.role for p in task.points] == [START, TURN, TURN, FINISH]
    assert task.points[0].zone.kind == LINE and task.points[0].zone.radius_m == 5000
    assert task.points[1].zone.kind == CYLINDER and task.points[1].zone.radius_m == 500
    assert task.points[2].zone.radius_m == 2000  # "2km"
    assert task.points[1].lat_deg == pytest.approx(43.0)
    assert not task.aat and task.task_time_s is None
    assert task.distance_m == pytest.approx(sum(task.leg_lengths_m()))
    assert len(task.turnpoints) == 2


def test_zone_text_reads_like_the_briefing() -> None:
    task = parse_cup_task(_cup(TASK_LINE, *ZONES))
    assert [p.zone.text() for p in task.points] == [
        "line 10 km", "cylinder 0.5 km", "cylinder 2 km", "cylinder 3 km",
    ]  # fmt: skip


def test_sector_zone_is_kept_as_a_sector() -> None:
    zones = [ZONES[0], "ObsZone=1,Style=1,R1=3000m,A1=45", ZONES[2], ZONES[3]]
    task = parse_cup_task(_cup(TASK_LINE, *zones))
    assert task.points[1].zone.kind == SECTOR
    assert task.points[1].zone.text() == "sector 3 km"


def test_point_lines_in_the_task_override_the_waypoint_list() -> None:
    text = _cup(TASK_LINE, *ZONES, 'Point=1,"NORTH","N",IT,4310.000N,01250.000E,900.0m,1,,,,')
    task = parse_cup_task(text)
    assert task.points[1].lat_deg == pytest.approx(43.0 + 10 / 60)


def test_missing_zone_is_assumed_and_warned() -> None:
    task = parse_cup_task(_cup(TASK_LINE, *ZONES[:3]))
    assert task.points[-1].zone.kind == CYLINDER
    assert any("FIN: no observation zone" in w for w in task.warnings)


def test_task_time_makes_it_an_assigned_area_task() -> None:
    task = parse_cup_task(_cup(TASK_LINE, "Options,NoStart=12:00:00,TaskTime=03:00:00", *ZONES))
    assert task.aat and task.task_time_s == 3 * 3600


def test_aat_flag_on_a_zone_makes_it_an_assigned_area_task() -> None:
    zones = [ZONES[0], "ObsZone=1,Style=1,R1=20000m,A1=180,AAT=1", ZONES[2], ZONES[3]]
    assert parse_cup_task(_cup(TASK_LINE, *zones)).aat


@pytest.mark.parametrize(
    ("text", "message"),
    [
        (HEADER + "\n" + "\n".join(POINTS) + "\n", "no task section"),
        (_cup(), "task section is empty"),
        (_cup(TASK_LINE, '"Day 2","RIETI","START9","NORTH","FIN","RIETI"'), "holds 2 tasks"),
        (_cup('"Day 1","RIETI","START9","NOWHERE","FIN","RIETI"'), "'NOWHERE' is in the task"),
        (_cup('"Day 1","RIETI","START9","FIN","RIETI"'), "lists 4 point(s)"),
        (_cup(TASK_LINE, "ObsZone=x,Style=1,R1=500m"), "has no point number"),
        (_cup(TASK_LINE, "ObsZone=1,Style=1,R1=fivekm,A1=180"), "cannot be read"),
        (_cup(TASK_LINE, "ObsZone=1,Style=1,R1=0m,A1=180"), "size of 0 m"),
        (_cup(TASK_LINE, 'Point=1,"NORTH","N",IT,99.000N,01250.000E,900m,1'), "cannot be read"),
        (_cup(TASK_LINE, "Options,TaskTime=three"), "not in the form hh:mm:ss"),
    ],
)
def test_unusable_task_files_are_refused_with_the_reason(text: str, message: str) -> None:
    with pytest.raises(TaskFileError, match=re.escape(message)):
        parse_cup_task(text)


def test_task_time_in_hours_and_minutes() -> None:
    task = parse_cup_task(_cup(TASK_LINE, "Options,TaskTime=02:30", *ZONES))
    assert task.task_time_s == 2.5 * 3600


def test_alternative_starts_and_empty_lines_are_ignored() -> None:
    task = parse_cup_task(_cup(TASK_LINE, "", "STARTS=START9", *ZONES))
    assert len(task.points) == 4


def test_cup_task_and_turnpoint_names_read_from_files(tmp_path: Path) -> None:
    path = tmp_path / "day.cup"
    path.write_text(_cup(TASK_LINE, *ZONES), encoding="utf-8")
    assert read_cup_task(path).name == "Day 1"
    assert read_task(path).name == "Day 1"
    assert turnpoint_names(path) == {"RIETI", "START9", "NORTH", "EAST", "FIN"}


def test_too_big_cup_task_file_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "big.cup"
    path.write_bytes(b"x" * 5_000_001)
    with pytest.raises(TaskFileError, match="much smaller"):
        read_cup_task(path)


# --- XCSoar .tsk ---------------------------------------------------------------------------------

TSK = """<?xml version="1.0" encoding="UTF-8"?>
<Task type="{type}" name="Day 2"{extra}>
  <Point type="Start"><Waypoint name="START9"><Location latitude="42.45" longitude="12.85"/>
    </Waypoint><ObservationZone type="Line" length="10000"/></Point>
  <Point type="{tp}"><Waypoint name="NORTH"><Location latitude="43.0" longitude="12.83"/>
    </Waypoint><ObservationZone type="{oz}" radius="1000"/></Point>
  <Point type="Finish"><Waypoint name="FIN"><Location latitude="42.43" longitude="12.85"/>
    </Waypoint><ObservationZone type="Cylinder" radius="3000"/></Point>
</Task>
"""


def _tsk(type_: str = "RT", tp: str = "Turn", oz: str = "Cylinder", extra: str = "") -> str:
    return TSK.format(type=type_, tp=tp, oz=oz, extra=extra)


def test_xcsoar_racing_task_is_read() -> None:
    task = parse_tsk(_tsk())
    assert task.name == "Day 2" and not task.aat
    assert [p.role for p in task.points] == [START, TURN, FINISH]
    assert task.points[0].zone.kind == LINE and task.points[0].zone.radius_m == 5000
    assert task.points[1].zone.kind == CYLINDER and task.points[1].zone.radius_m == 1000


def test_xcsoar_other_zone_shapes_are_sectors() -> None:
    assert parse_tsk(_tsk(oz="FAISector")).points[1].zone.kind == SECTOR


@pytest.mark.parametrize(
    ("kw", "aat"),
    [({"type_": "AAT", "extra": ' aat_min_time="10800"'}, True), ({"tp": "Area"}, True),
     ({}, False)],
)  # fmt: skip
def test_xcsoar_area_tasks_are_recognised(kw: dict[str, str], aat: bool) -> None:
    task = parse_tsk(_tsk(**kw))
    assert task.aat is aat
    if "extra" in kw:
        assert task.task_time_s == 10800


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("<Task", "not readable XML"),
        ("<Waypoints/>", "not one XCSoar task"),
        ('<Task><Point type="Start"/></Task>', "has no type, waypoint or position"),
        (_tsk().replace('latitude="43.0"', 'latitude="93.0"'), "impossible"),
        (_tsk().replace('latitude="43.0"', 'latitude="north"'), "not a number"),
        (_tsk().replace('type="Start"', 'type="Turn"', 1), "begin with a start"),
        (_tsk(oz="Keyhole").replace('radius="1000"', ""), "cannot be read"),
        (_tsk().replace('<ObservationZone type="Cylinder" radius="1000"/>', ""), "no observation"),
        (
            '<?xml version="1.0"?><!DOCTYPE t [<!ENTITY a "x">]><Task>&a;</Task>',
            "not readable XML",
        ),
    ],
)
def test_unusable_xcsoar_files_are_refused(text: str, message: str) -> None:
    with pytest.raises(TaskFileError, match=message):
        parse_tsk(text)


def test_read_task_by_suffix_and_refuses_others(tmp_path: Path) -> None:
    tsk = tmp_path / "day.tsk"
    tsk.write_text(_tsk(), encoding="utf-8")
    assert read_task(tsk).name == "Day 2"
    other = tmp_path / "day.txt"
    other.write_text("x", encoding="utf-8")
    with pytest.raises(TaskFileError, match=r"expected a \.cup or \.tsk"):
        read_task(other)
    with pytest.raises(TaskFileError, match="does not exist"):
        read_task(tmp_path / "missing.cup")
    big = tmp_path / "big.tsk"
    big.write_bytes(b"x" * 1_000_001)
    with pytest.raises(TaskFileError, match="much smaller"):
        read_task(big)


# --- review round 1 fixes -------------------------------------------------------------------------


def test_turnpoint_name_twice_at_different_positions_is_refused() -> None:
    points = [*POINTS, '"NORTH","N2",IT,4310.000N,01250.000E,900.0m,1,,,,']
    with pytest.raises(TaskFileError, match="'NORTH' appears 2 times"):
        parse_cup_task(_cup(TASK_LINE, *ZONES, points=points))


def test_missing_turnpoint_names_why_the_waypoint_list_failed() -> None:
    points = [POINTS[0], POINTS[1], '"NORTH","N",IT,4300.000X,01250.000E,900.0m,1,,,,',
              *POINTS[3:]]  # fmt: skip
    with pytest.raises(TaskFileError, match=r"'NORTH' is in the task .*line 4: lat"):
        parse_cup_task(_cup(TASK_LINE, *ZONES, points=points))


def test_task_with_only_point_rows_needs_no_waypoint_list() -> None:
    rows = [
        TASK_LINE, *ZONES,
        'Point=0,"START9","S9",IT,4227.000N,01251.000E,400.0m,1',
        'Point=1,"NORTH","N",IT,4300.000N,01250.000E,900.0m,1',
        'Point=2,"EAST","E",IT,4230.000N,01330.000E,800.0m,1',
        'Point=3,"FIN","FIN",IT,4225.782N,01250.934E,391.0m,1',
    ]  # fmt: skip
    task = parse_cup_task("-----Related Tasks-----\n" + "\n".join(rows) + "\n")
    assert [p.name for p in task.points] == ["START9", "NORTH", "EAST", "FIN"]


def test_zone_without_radius_is_warned() -> None:
    zones = [ZONES[0], "ObsZone=1,Style=1,A1=180", ZONES[2], ZONES[3]]
    task = parse_cup_task(_cup(TASK_LINE, *zones))
    assert any("NORTH: no zone radius in the file, assumed cylinder 0.5 km" in w
               for w in task.warnings)  # fmt: skip


def test_unicode_digit_as_point_number_is_a_plain_refusal() -> None:
    with pytest.raises(TaskFileError, match="has no point number"):
        parse_cup_task(_cup(TASK_LINE, "ObsZone=\u00b2,Style=1,R1=500m"))


def test_xcsoar_optional_start_is_named_in_the_refusal() -> None:
    text = _tsk().replace('<Point type="Finish">', '<Point type="OptionalStart"><Waypoint '
                          'name="S2"><Location latitude="42.4" longitude="12.8"/></Waypoint>'
                          '<ObservationZone type="Line" length="1000"/></Point>'
                          '<Point type="Finish">')  # fmt: skip
    with pytest.raises(TaskFileError, match="optional starts are not supported"):
        parse_tsk(text)


@pytest.mark.parametrize(
    ("extra", "value", "above_ground"),
    [(' finish_min_height="1200" finish_min_height_ref="MSL"', 1200.0, False),
     (' finish_min_height="300"', 300.0, True), (' finish_min_height="0"', None, True)],
)  # fmt: skip
def test_xcsoar_minimum_finish_height_is_read(
    extra: str, value: float | None, above_ground: bool
) -> None:
    task = parse_tsk(_tsk(extra=extra))
    assert task.finish_min_m == value
    assert task.finish_min_above_ground is above_ground


def test_impossible_minimum_finish_height_is_refused() -> None:
    with pytest.raises(TaskFileError, match="minimum finish height 9000 m is impossible"):
        parse_tsk(_tsk(extra=' finish_min_height="9000"'))


# --- AAT area shapes (spec 006 AC10) ---------------------------------------------------------


def test_cup_fixed_sector_gives_its_sides_from_direction_and_half_angle() -> None:
    # A12 points back to the point: the sector opens towards A12 + 180 (here west, 270 deg)
    zones = [ZONES[0], "ObsZone=1,Style=0,R1=20km,A1=45,A12=90,AAT=1", ZONES[2], ZONES[3]]
    zone = parse_cup_task(_cup(TASK_LINE, *zones)).points[1].zone
    assert zone.kind == SECTOR and zone.radius_m == 20000
    assert (zone.start_radial_deg, zone.end_radial_deg) == (225.0, 315.0)
    assert zone.text() == "sector 20 km 225-315 deg"


def test_cup_fixed_sector_from_a_real_rieti_task_opens_where_the_pilots_turned() -> None:
    # Rieti 2025 (070Petogna): "Style=0,R1=20000m,A1=90,A12=210"; all 19 pilots' logs turn in
    # the half around 30 deg (the catalogue: "Radial1=120, Radial2=300")
    zones = [ZONES[0], "ObsZone=1,Style=0,R1=20000m,A1=90,R2=0m,A2=0,A12=210,AAT=1", ZONES[2],
             ZONES[3]]  # fmt: skip
    zone = parse_cup_task(_cup(TASK_LINE, *zones)).points[1].zone
    assert (zone.start_radial_deg, zone.end_radial_deg) == (300.0, 120.0)


@pytest.mark.parametrize("a12", ["nan", "inf", "x"])
def test_cup_fixed_sector_with_an_unreadable_direction_has_no_sides(a12: str) -> None:
    zones = [ZONES[0], f"ObsZone=1,Style=0,R1=20km,A1=45,A12={a12},AAT=1", ZONES[2], ZONES[3]]
    zone = parse_cup_task(_cup(TASK_LINE, *zones)).points[1].zone
    assert zone.kind == SECTOR and zone.start_radial_deg is None


def test_cup_symmetric_sector_keeps_its_orientation_for_the_planner() -> None:
    zones = [ZONES[0], "ObsZone=1,Style=1,R1=20km,A1=60,AAT=1", ZONES[2], ZONES[3]]
    zone = parse_cup_task(_cup(TASK_LINE, *zones)).points[1].zone
    assert zone.kind == SECTOR and zone.orientation == SYMMETRIC and zone.half_angle_deg == 60
    assert zone.start_radial_deg is None


def test_cup_keyhole_stays_a_plain_sector() -> None:
    zones = [ZONES[0], "ObsZone=1,Style=1,R1=10km,A1=45,R2=500m,A2=180", ZONES[2], ZONES[3]]
    zone = parse_cup_task(_cup(TASK_LINE, *zones)).points[1].zone
    assert zone.kind == SECTOR and zone.orientation == "" and zone.start_radial_deg is None


def test_xcsoar_sector_and_annular_sector_give_sides_and_hole() -> None:
    sector = parse_tsk(_tsk(tp="Area", oz='Sector" start_radial="350" end_radial="80')).points[1]
    assert (sector.zone.start_radial_deg, sector.zone.end_radial_deg) == (350.0, 80.0)
    annular = parse_tsk(_tsk(tp="Area", oz='AnnularSector" inner_radius="400" start_radial="0" '
                             'end_radial="90')).points[1]  # fmt: skip
    assert annular.zone.inner_radius_m == 400.0 and annular.zone.end_radial_deg == 90.0


def test_xcsoar_mat_cylinder_is_a_cylinder() -> None:
    assert parse_tsk(_tsk(oz="MatCylinder")).points[1].zone.kind == CYLINDER


@pytest.mark.parametrize(
    "oz", ['Sector" start_radial="x" end_radial="80', 'AnnularSector" inner_radius="5000" '
           'start_radial="0" end_radial="90'],
)  # fmt: skip
def test_xcsoar_sector_without_readable_sides_is_refused(oz: str) -> None:
    with pytest.raises(TaskFileError):
        parse_tsk(_tsk(tp="Area", oz=oz))


def test_xcsoar_cylinder_without_a_radius_is_refused() -> None:
    with pytest.raises(TaskFileError):
        parse_tsk(TSK.format(type="RT", tp="Turn", oz="Cylinder", extra="").replace(
            'type="Cylinder" radius="1000"', 'type="Cylinder"'))  # fmt: skip


def test_xcsoar_mat_cylinder_without_a_radius_is_one_mile() -> None:
    task = parse_tsk(TSK.format(type="RT", tp="Turn", oz="MatCylinder", extra="").replace(
        'type="MatCylinder" radius="1000"', 'type="MatCylinder"'))  # fmt: skip
    assert task.points[1].zone.radius_m == pytest.approx(1609.344)


def test_cup_cylinder_with_an_empty_second_zone_stays_a_cylinder() -> None:
    zones = [ZONES[0], "ObsZone=1,Style=1,SpeedStyle=1,R1=18000m,A1=180,R2=0m,A2=0,AAT=1",
             ZONES[2], ZONES[3]]  # fmt: skip
    zone = parse_cup_task(_cup(TASK_LINE, *zones)).points[1].zone
    assert zone.kind == CYLINDER and zone.radius_m == 18000
