"""Command-line entry point. Sub-commands are added feature by feature."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path

from comp_prep import __version__

DATA_DIR = Path("data")
CHECKED_LIST = Path("landables") / "checked.csv"
SECTIONS_DIR = Path("sections")
ROUTES_DIR = Path("routes")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="comp-prep",
        description="Analyse past Rieti gliding competitions (personal use only).",
    )
    parser.add_argument("--version", action="version", version=f"comp-prep {__version__}")
    commands = parser.add_subparsers(dest="command")
    catalogue = commands.add_parser(
        "catalogue",
        help="build the competition catalogue from saved SoaringSpot pages and flight logs",
    )
    catalogue.add_argument(
        "inbox",
        nargs="?",
        type=Path,
        default=DATA_DIR / "inbox",
        help="folder with one sub-folder per competition (default: data/inbox)",
    )
    catalogue.add_argument(
        "--wingspan",
        type=float,
        default=None,
        help="limit flight counts and the missing-logs list to gliders of this span, e.g. 15",
    )
    catalogue.add_argument(
        "--out",
        type=Path,
        default=DATA_DIR / "catalogue",
        help="output folder; must be inside data/ (default: data/catalogue)",
    )
    flights = commands.add_parser(
        "flights", help="split matched flight logs into climbs and glides; day wind and climb tops"
    )
    flights.add_argument("inbox", nargs="?", type=Path, default=DATA_DIR / "inbox")
    flights.add_argument("--out", type=Path, default=DATA_DIR / "flights")
    flights.add_argument(
        "--compare",
        nargs="+",
        metavar="FILE",
        help="flight log file names (e.g. 68F_TM.igc) to put on the SeeYou comparison page",
    )
    geo = commands.add_parser(
        "geo", help="load terrain, airspace, turnpoints and landable fields; list suspicious fields"
    )
    geo.add_argument("inbox", nargs="?", type=Path, default=DATA_DIR / "inbox")
    geo.add_argument("--out", type=Path, default=DATA_DIR / "geo")
    geo.add_argument("--cup", type=Path, help="organisers' waypoint file (default: newest)")
    geo.add_argument("--airspace", type=Path, help="organisers' OpenAir file (default: newest)")
    geo.add_argument(
        "--checked",
        type=Path,
        default=CHECKED_LIST,
        help=f"your list of checked landable fields (default: {CHECKED_LIST})",
    )
    geo.add_argument(
        "--ratings",
        type=Path,
        help="streckenflug.at field catalogue (.cupx/.cup; default: newest in "
        "data/inbox/streckenflug-*/)",
    )
    geo.add_argument(
        "--offline", action="store_true", help="never download; use only terrain tiles on disk"
    )
    cards = commands.add_parser(
        "cards", help="safety-height cards for the key crossings (sections/sections.csv)"
    )
    cards.add_argument("inbox", nargs="?", type=Path, default=DATA_DIR / "inbox")
    cards.add_argument("--out", type=Path, default=DATA_DIR / "cards")
    cards.add_argument("--sections", type=Path, default=SECTIONS_DIR / "sections.csv")
    cards.add_argument("--assumptions", type=Path, default=SECTIONS_DIR / "assumptions.toml")
    cards.add_argument(
        "--lines-from",
        type=Path,
        help="a KML file saved in Google Earth: move the crossings to its lines first",
    )
    cards.add_argument(
        "--checked",
        type=Path,
        default=CHECKED_LIST,
        help=f"your list of checked landable fields (default: {CHECKED_LIST})",
    )
    routes = commands.add_parser(
        "routes", help="maps and routes with commit heights from the 15 m flights (spec 005)"
    )
    routes.add_argument("inbox", nargs="?", type=Path, default=DATA_DIR / "inbox")
    routes.add_argument("--out", type=Path, default=DATA_DIR / "routes")
    routes.add_argument("--settings", type=Path, default=ROUTES_DIR / "settings.toml")
    routes.add_argument(
        "--assumptions",
        type=Path,
        default=SECTIONS_DIR / "assumptions.toml",
        help="safety assumptions for commit heights (same as the cards)",
    )
    routes.add_argument(
        "--checked",
        type=Path,
        default=CHECKED_LIST,
        help=f"your list of checked landable fields (default: {CHECKED_LIST})",
    )
    _add_task_parser(commands)
    return parser


def _add_task_parser(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    task = commands.add_parser(
        "task", help="route options and critical heights for the day's task file (spec 006)"
    )
    task.add_argument("file", type=Path, help="the day's task: SeeYou .cup with a task or .tsk")
    task.add_argument("--out", type=Path, default=DATA_DIR / "tasks" / "out")
    task.add_argument("--routes", type=Path, default=DATA_DIR / "routes" / "network.json",
                      help="network file written by comp-prep routes")  # fmt: skip
    task.add_argument("--assumptions", type=Path, default=SECTIONS_DIR / "assumptions.toml")
    task.add_argument("--checked", type=Path, default=CHECKED_LIST)
    task.add_argument("--inbox", type=Path, default=DATA_DIR / "inbox")
    task.add_argument("--finish-min", type=float, metavar="M_MSL",
                      help="minimum finish height from the briefing (m MSL)")  # fmt: skip
    task.add_argument("--speed", type=float, metavar="KMH",
                      help="AAT: your expected task speed in km/h (default: the fast 15 m "
                      "pilots' typical past AAT speed)")  # fmt: skip


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "catalogue":
        return run_catalogue(args.inbox, args.out, args.wingspan)
    if args.command == "flights":
        return run_flights(args.inbox, args.out, args.compare or [])
    if args.command == "geo":
        return run_geo_command(args)
    if args.command == "cards":
        return run_cards_command(args)
    if args.command == "routes":
        return run_routes_command(args)
    if args.command == "task":
        return run_task_command(args)
    print(
        "comp-prep is set up. Commands: catalogue, flights, geo, cards, routes, task "
        "(see comp-prep --help)."
    )
    return 0


def run_catalogue(inbox: Path, out: Path, wingspan: float | None) -> int:
    # Imported here so `comp-prep --version` stays fast.
    import duckdb

    from comp_prep.catalogue.builder import GliderFilter, build_catalogue, missing_report
    from comp_prep.catalogue.report import summary_lines, write_missing_page
    from comp_prep.catalogue.store import write_catalogue

    data_root = DATA_DIR.resolve()
    if not out.resolve().is_relative_to(data_root):
        print(
            f"Refusing to write outside {DATA_DIR}/: pilot data must stay in the git-ignored "
            "data folder."
        )
        return 2
    if not inbox.is_dir():
        if not inbox.resolve().is_relative_to(data_root):
            print(f"{inbox} does not exist.")
            return 2
        inbox.mkdir(parents=True, exist_ok=True)
        print(
            f"Created {inbox}/. Put one folder per competition in it, e.g. "
            f"{inbox}/cim-2026/ with sub-folders pages/, igc/ and downloads/."
        )
        return 0
    if inbox.resolve().is_relative_to(data_root):  # never create folders elsewhere
        for competition in (p for p in inbox.iterdir() if p.is_dir()):
            for sub in ("pages", "igc", "downloads"):
                (competition / sub).mkdir(exist_ok=True)

    catalogue = build_catalogue(inbox)
    glider_filter = GliderFilter(wingspan)
    missing = missing_report(catalogue, glider_filter)
    try:
        write_catalogue(catalogue, out / "catalogue.duckdb")
        write_missing_page(catalogue, missing, out / "missing.html", glider_filter)
    except duckdb.IOException as error:
        print(
            f"Could not write the catalogue to {out}/ ({error}). If another program has "
            "catalogue.duckdb open, close it and run the command again."
        )
        return 1
    except (OSError, duckdb.Error) as error:
        print(f"Could not write the catalogue to {out}/ ({error}). Please report this message.")
        return 1
    for line in summary_lines(catalogue, glider_filter, missing):
        print(line)
    print(f"Catalogue written to {out / 'catalogue.duckdb'}; checklist: {out / 'missing.html'}")
    return 1 if catalogue.problems else 0


def run_flights(inbox: Path, out: Path, compare: list[str]) -> int:
    from comp_prep.catalogue.builder import build_catalogue
    from comp_prep.flights.daystats import day_climb_tops, day_winds
    from comp_prep.flights.processing import process_flights
    from comp_prep.flights.report import summary_lines, write_compare_page
    from comp_prep.flights.store import write_flights

    if not out.resolve().is_relative_to(DATA_DIR.resolve()):
        print(f"Refusing to write outside {DATA_DIR}/: flight data must stay in the data folder.")
        return 2
    if not inbox.is_dir():
        print(f"{inbox} does not exist. Put the saved pages and flight logs there first.")
        return 2
    catalogue = build_catalogue(inbox)
    run = process_flights(catalogue, inbox)
    if catalogue.problems:
        print(
            f"Note: the catalogue reports {len(catalogue.problems)} skipped file(s); run "
            "`comp-prep catalogue` to see them. Those flight logs are not processed."
        )
    if not run.flights:
        print("No flight could be processed; the previous results were kept.")
        for file, reason in run.problems:
            print(f"    - {file}: {reason}")
        return 1
    climbs = run.dated_climbs()
    winds, tops = day_winds(climbs), day_climb_tops(climbs)
    write_flights(run, winds, tops, out / "flights.duckdb")
    for line in summary_lines(run, winds, tops):
        print(line)
    print(f"Results written to {out / 'flights.duckdb'}")
    exit_code = 1 if run.problems or catalogue.problems else 0
    if compare:
        wanted = {name.rsplit("/", 1)[-1] for name in compare}
        chosen = [f for f in run.flights if f.file.rsplit("/", 1)[-1] in wanted]
        names = [f.file.rsplit("/", 1)[-1] for f in chosen]
        doubles = sorted({n for n in names if names.count(n) > 1})
        if doubles:
            print(f"Note: {', '.join(doubles)} exists in more than one competition; all are shown")
        missing = wanted - set(names)
        if missing:
            print(f"Not found among processed flights: {', '.join(sorted(missing))}")
            exit_code = 1
        write_compare_page(chosen, out / "compare.html")
        print(f"Comparison page: {out / 'compare.html'}")
    return exit_code


def run_geo_command(args: argparse.Namespace) -> int:
    from comp_prep.geo.run import run_geo

    if not args.out.resolve().is_relative_to(DATA_DIR.resolve()):
        print(f"Refusing to write outside {DATA_DIR}/: the database and terrain stay local.")
        return 2
    return run_geo(
        inbox=args.inbox,
        out=args.out,
        checked_path=args.checked,
        cup=args.cup,
        airspace=args.airspace,
        offline=args.offline,
        terrain_dir=DATA_DIR / "terrain",
        ratings=args.ratings,
    )


def run_cards_command(args: argparse.Namespace) -> int:
    from comp_prep.cards.run import import_lines, run_cards

    out = args.out.resolve()
    if not out.is_relative_to(DATA_DIR.resolve()) or out.is_relative_to(
        (DATA_DIR / "inbox").resolve()
    ):
        print(
            f"Refusing to write outside {DATA_DIR}/ or into {DATA_DIR}/inbox/ (saved pages there "
            "are committed): the cards use flight data and stay local. Use e.g. data/cards."
        )
        return 2
    if args.lines_from is not None:
        code = import_lines(args.lines_from, args.sections)
        if code:
            return code
    return run_cards(
        sections_path=args.sections,
        settings_path=args.assumptions,
        geo_db=DATA_DIR / "geo" / "geo.duckdb",
        checked_path=args.checked,
        flights_db=DATA_DIR / "flights" / "flights.duckdb",
        inbox=args.inbox,
        terrain_dir=DATA_DIR / "terrain",
        out=args.out,
    )


def run_routes_command(args: argparse.Namespace) -> int:
    from comp_prep.routes.run import run_routes

    out = args.out.resolve()
    if not out.is_relative_to(DATA_DIR.resolve()) or out.is_relative_to(
        (DATA_DIR / "inbox").resolve()
    ):
        print(
            f"Refusing to write outside {DATA_DIR}/ or into {DATA_DIR}/inbox/ (saved pages there "
            "are committed): the maps use other pilots' flights and stay local. Use data/routes."
        )
        return 2
    return run_routes(
        settings_path=args.settings,
        flights_db=DATA_DIR / "flights" / "flights.duckdb",
        catalogue_db=DATA_DIR / "catalogue" / "catalogue.duckdb",
        geo_db=DATA_DIR / "geo" / "geo.duckdb",
        inbox=args.inbox,
        terrain_dir=DATA_DIR / "terrain",
        out=args.out,
        safety_settings_path=args.assumptions,
        checked_path=args.checked,
    )


def run_task_command(args: argparse.Namespace) -> int:
    from comp_prep.task.run import organisers_cup, run_task

    out = args.out.resolve()
    if not out.is_relative_to(DATA_DIR.resolve()) or out.is_relative_to(
        (DATA_DIR / "inbox").resolve()
    ):
        print(
            f"Refusing to write outside {DATA_DIR}/ or into {DATA_DIR}/inbox/ (saved pages there "
            "are committed): the sheet uses other pilots' flights and stays local. Use "
            "data/tasks/out."
        )
        return 2
    return run_task(
        task_file=args.file,
        network_path=args.routes,
        flights_db=DATA_DIR / "flights" / "flights.duckdb",
        geo_db=DATA_DIR / "geo" / "geo.duckdb",
        checked_path=args.checked,
        safety_settings_path=args.assumptions,
        terrain_dir=DATA_DIR / "terrain",
        organisers_cup=organisers_cup(args.inbox),
        out=args.out,
        finish_min_m_msl=args.finish_min,
        speed_kmh=args.speed,
    )


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
