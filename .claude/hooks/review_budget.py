#!/usr/bin/env python3
"""PreToolUse hook for sub-agent launches: a hard stop on review runs per session (ADR-0004).

Review loops that never converge cost hours. The review rules (at most two rounds per reviewer,
only Critical/Important findings block) keep them short; this hook makes sure they end. It counts
launches of the reviewer agents per Claude Code session. Up to the limit they start normally;
every launch beyond it asks the Product Owner first, with the count, so a long feature can still
get its reviews with one click.

The limit is VIBE_MAX_REVIEWS_PER_SESSION (default 12, set in .claude/settings.json "env").
Counts live in .claude/state/ (git-ignored), one file per session.
"""

from __future__ import annotations

import json
import os
import re
import sys
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import ask, project_dir  # noqa: E402

REVIEWERS = {
    "code-reviewer",
    "qa-reviewer",
    "security-reviewer",
    "architecture-reviewer",
    "ux-reviewer",
    "silent-failure-hunter",
}
DEFAULT_LIMIT = 12


def limit() -> int:
    try:
        return max(1, int(os.environ.get("VIBE_MAX_REVIEWS_PER_SESSION", DEFAULT_LIMIT)))
    except ValueError:
        return DEFAULT_LIMIT


def counter_path(session_id: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9_-]", "_", session_id or "unknown")[:80]
    return os.path.join(project_dir(), ".claude", "state", f"review-count-{safe}.json")


def bump(path: str, reviewer: str) -> dict:
    try:
        with open(path, encoding="utf-8") as fh:
            state = json.load(fh)
    except (OSError, ValueError):
        state = {"total": 0, "by_reviewer": {}}
    state["total"] = int(state.get("total", 0)) + 1
    by = state.setdefault("by_reviewer", {})
    by[reviewer] = int(by.get(reviewer, 0)) + 1
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(state, fh)
    return state


def main() -> None:
    raw = sys.stdin.read()
    data = json.loads(raw) if raw.strip() else {}
    reviewer = str((data.get("tool_input") or {}).get("subagent_type") or "")
    if reviewer not in REVIEWERS:
        return
    state = bump(counter_path(str(data.get("session_id") or "")), reviewer)
    total, cap = state["total"], limit()
    if total > cap:
        ask(
            f"Review run {total} in this session (limit {cap}; {reviewer} run "
            f"{state['by_reviewer'][reviewer]} times). Reviews may be looping. Approve only if this "
            "run is needed; otherwise the agent should report what is still open (ADR-0004)."
        )


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception:  # noqa: BLE001 - a broken counter must not silently allow endless runs
        ask("the review-limit hook failed, so this review run needs your approval.\n" + traceback.format_exc())
    sys.exit(0)
