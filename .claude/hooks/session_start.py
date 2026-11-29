#!/usr/bin/env python3
"""SessionStart hook: give Claude a short orientation about the project state.

Output on stdout is added to Claude's context.
"""

from __future__ import annotations

import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import project_dir  # noqa: E402

BRIEF_UNFILLED_MARKER = "<!-- vibe:brief-unfilled -->"


def read(path: str) -> str:
    try:
        with open(os.path.join(project_dir(), path), encoding="utf-8") as fh:
            return fh.read()
    except OSError:
        return ""


def section_items(text: str, heading: str, limit: int) -> list[str]:
    match = re.search(rf"^## {heading}\b.*?$(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
    if not match:
        return []
    items = [line.strip() for line in match.group(1).splitlines() if re.match(r"\s*- \[[ x]\]", line)]
    return items[:limit]


def main() -> None:
    lines = ["[vibe-templater] Project orientation:"]
    brief = read("docs/product/brief.md")
    if not brief or BRIEF_UNFILLED_MARKER in brief:
        lines.append(
            "- The product brief is NOT filled in yet: this project has not been set up. When the "
            "Product Owner describes what they want to build, use the `kickoff` skill (/kickoff)."
        )
    else:
        tier = re.search(r"Scale tier[^\n]*?:\s*\**([^\n*]+)", brief)
        if tier:
            lines.append(f"- Scale tier: {tier.group(1).strip()}")

    backlog = read("backlog/BACKLOG.md")
    now = section_items(backlog, "Now", 2)
    nxt = section_items(backlog, "Next", 3)
    if now:
        lines.append("- In progress: " + " | ".join(now))
    if nxt:
        lines.append("- Next in backlog: " + " | ".join(nxt))

    if not os.path.isfile(os.path.join(project_dir(), "scripts", "verify")):
        lines.append("- WARNING: scripts/verify is missing; the quality gate is not set up.")

    lines.append("- Follow CLAUDE.md: clarify → confirm → plan → build → verify → review → report.")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
