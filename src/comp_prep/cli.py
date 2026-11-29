"""Command-line entry point. Sub-commands are added feature by feature."""

from __future__ import annotations

import argparse
from collections.abc import Sequence

from comp_prep import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="comp-prep",
        description="Analyse past Rieti gliding competitions (personal use only).",
    )
    parser.add_argument("--version", action="version", version=f"comp-prep {__version__}")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    build_parser().parse_args(argv)
    print("comp-prep is set up. No analysis commands yet; see backlog/BACKLOG.md.")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
