"""Synthetic SoaringSpot pages with the same structure as real saved pages (spec 001).

All names, clubs and numbers are invented; no real pilot data belongs in tests/.
"""

from __future__ import annotations

import html
import json
from dataclasses import dataclass

SLUG = "test-cup-rieti-2026"
HEAD = (
    "<!DOCTYPE html><html><head><script>var soaringspot = {'locale': 'en_gb', 'contest': 777};"
    "</script><title>Soaring Spot :: Test Cup</title></head><body>"
    '<div class="contest-title"><div class="container"><div class="row"><div class="col-lg-12">'
    f'<h1><a href="/en_gb/{SLUG}/">Test Cup</a></h1><div>'
    '<span class="location"><i></i> Rieti, Italy, </span><span> </span>'
    '<span class="date"><i></i> 5 August 2026 - 15 August 2026</span></div></div></div></div>'
    '</div><div class="container">'
)
TAIL = "</div></body></html>"


def overview_html(classes: dict[str, list[tuple[str, str]]]) -> str:
    """classes: slug -> list of (dd/mm/yyyy, kind) with kind 'task:N', 'cancelled:N', 'none'."""
    blocks = []
    for slug, rows in classes.items():
        body = []
        for day, kind in rows:
            iso = "-".join(reversed(day.split("/")))
            if kind == "none":
                body.append(f'<tr><td>{day}</td><td class="no-task" colspan="3">No task</td></tr>')
                continue
            state, number = kind.split(":")
            css = ' class="cancelled"' if state == "cancelled" else ""
            base = f"/en_gb/{SLUG}"
            body.append(
                f'<tr><td>{day}</td><td{css}><a href="{base}/tasks/{slug}/task-{number}-on-{iso}">'
                f'Task {number}</a></td><td><a href="{base}/results/{slug}/task-{number}-on-'
                f'{iso}/daily">Daily</a></td><td>Total</td></tr>'
            )
        blocks.append(
            f'<div class="left"><table class="result-overview"><thead><tr><th colspan="4">'
            f'<a href="/en_gb/{SLUG}/results/{slug}">{slug.title()}</a></th></tr></thead>'
            f"<tbody>{''.join(body)}</tbody></table></div>"
        )
    return HEAD + "<h2>Tasks &amp; Results</h2>" + "".join(blocks) + TAIL


def pilots_html(rows: list[tuple[str, str, str, str, str, str]]) -> str:
    body = "".join(
        "<tr>" + "".join(f"<td>{html.escape(v)}</td>" for v in row) + "</tr>" for row in rows
    )
    return (
        HEAD + '<h2>Pilots</h2><table class="pilot"><thead><tr><th>CN</th><th>Contestant</th>'
        "<th>Club</th><th>Glider</th><th>Class</th><th>Handicap</th></tr></thead>"
        f"<tbody>{body}</tbody></table>" + TAIL
    )


@dataclass
class Row:
    rank: str
    cn: str
    pilot: str
    glider: str
    handicap: str = "115"
    speed: str = "120.00 km/h"
    distance: str = "300.00 km"
    points: str = "1,000"
    flight_id: str | None = "777-1001"
    penalty: str | None = None
    time_s: int = 9000


def _row(row: Row) -> str:
    if row.flight_id:
        popover = html.escape(
            f'<a href="/en_gb/download-contest-flight/{row.flight_id}?dl=1">Download IGC</a>',
            quote=True,
        )
        cn = f'<a data-toggle="popover" data-content="{popover}">{row.cn}</a>'
    else:
        cn = row.cn
    speed_cell = f'<td data-value="1">{row.speed}</td>' if row.speed else '<td data-value="0"></td>'
    penalty = (
        f'<i class="fa fa-warning penalty-points" data-content="{html.escape(row.penalty)}"></i>'
        if row.penalty
        else ""
    )
    time_cell = (
        f'<td data-value="{row.time_s}">2:30:00</td>' if row.speed else '<td data-value="0"></td>'
    )
    return (
        f"<tr><td>{row.rank}</td><td></td><td>{cn}</td>"
        f'<td class="contestant"><div class="flag"></div> {html.escape(row.pilot)}</td>'
        f"<td>Club X</td><td>{html.escape(row.glider)}</td><td>{row.handicap}</td>"
        f'<td data-value="1">13:00:00</td><td data-value="1">15:30:00</td>{time_cell}'
        f'{speed_cell}<td data-value="1">{row.distance}</td>'
        f'<td class="points" data-value="1">{row.points} {penalty}</td></tr>'
    )


def daily_html(
    cls: str,
    number: int,
    iso_day: str,
    rows: list[Row],
    *,
    title: str | None = None,
    distance: str = "320.23 km",
    task_info: str = "Racing Task, Maximum Points: 1000",
    turnpoints: str = "009START9 - 062Roccaraso - 000RietiFin",
    comments: list[tuple[str, str]] | None = None,
    legend: bool = True,
    headers: list[str] | None = None,
) -> str:
    path = f"/en_gb/{SLUG}/results/{cls}/task-{number}-on-{iso_day}/daily"
    title = title or f"Official results for {cls.title()} on task {number} (day)"
    columns = headers or [
        "#",
        "OP",
        "CN",
        "Contestant",
        "Club",
        "Glider",
        "Handicap",
        "Start",
        "Finish",
        "Time",
        "Speed",
        "Distance",
        "Points",
    ]
    comment_html = "".join(
        f'<div class="result-comment"><span>{cn}</span><span> - {html.escape(text)}</span></div>'
        for cn, text in (comments or [])
    )
    legend_html = (
        '<div class="legend"><span>DNF</span><span> = Did not fly</span></div>'
        '<div class="legend"><span>DNS</span><span> = Did not start</span></div>'
        if legend
        else ""
    )
    return (
        HEAD + f'<div class="row"><div class="col-lg-12 title-action"><h2 class="pull-left">{title}'
        "</h2></div></div>"
        + f'<ul class="nav task-navigation"><li><a href="/en_gb/{SLUG}/tasks/{cls}/task-{number}-'
        f'on-{iso_day}">Task</a></li><li class="active"><a href="{path}">Daily</a></li></ul>'
        + f'<div class="result-info task-turnpoints"><i></i> <span>Turnpoints:</span>'
        f"<span>{turnpoints}</span></div>"
        + f'<div class="result-info task-distance"><i></i> <span>Task distance:</span> '
        f"<span><strong> {distance} </strong></span></div>"
        + f'<div class="result-info task-info"><i></i> <span>Task info:</span><span>{task_info}'
        "</span></div>"
        + '<table class="result-daily"><thead><tr>'
        + "".join(f"<th>{c}</th>" for c in columns)
        + "</tr></thead><tbody>"
        + "".join(_row(r) for r in rows)
        + "</tbody></table>"
        + legend_html
        + comment_html
        + TAIL
    )


def task_html(cls: str, number: int, iso_day: str) -> str:
    data = {
        "task_date": iso_day,
        "qnh": 1014,
        "no_start": f"{iso_day}T13:41:00",
        "task_points": [
            {
                "name": "009START9",
                "latitude": 0.739510548480431,
                "longitude": 0.226781392575344,
                "type": "start",
                "elevation": 408,
            },
            {
                "name": "000RietiFin",
                "latitude": 0.740537965633438,
                "longitude": 0.224255610259499,
                "type": "finish",
                "elevation": 391,
            },
        ],
    }
    path = f"/en_gb/{SLUG}/tasks/{cls}/task-{number}-on-{iso_day}"
    return (
        HEAD
        + f'<ul class="nav task-navigation"><li class="active"><a href="{path}">Task</a></li></ul>'
        + '<table class="task"><thead><tr><th>Turnpoint</th><th>Distance</th><th>Direction</th>'
        "<th>Observation zone</th></tr></thead><tbody>"
        "<tr><td>009START9</td><td>13.59 km</td><td>298.8°</td><td>Line 10.00 km</td></tr>"
        "<tr><td>000RietiFin</td><td>10.82 km</td><td>154.6°</td><td>Cylinder R=5.00 km</td></tr>"
        "</tbody></table><h3>Task notes</h3><p>QNH: 1014 hPa<br />"
        "Minimum altitude when crossing Finish Ring: 600m AMSL<br /></p>"
        '<div class="task-info task-excluded-airspaces"><span>Inactive airspaces:</span> '
        "<span><strong>Zone A</strong></span></div>"
        + f"<script>var taskData = Map.SoaringSpot.taskNormalize({json.dumps(data)}, [{{}}]);"
        "</script>" + TAIL
    )


def igc_text(ddmmyy: str, glider: str, cid: str) -> str:
    return (
        "AXXXTEST:1\n"
        f"HFDTE{ddmmyy}\n"
        "HFPLTPILOTINCHARGE:Test Pilot\n"
        f"HFGTYGLIDERTYPE:{glider}\n"
        f"HFCIDCOMPETITIONID:{cid}\n"
        "B1038584225321N01251261EA003860044000500600369000161920000103440101\n"
    )
