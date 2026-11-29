#!/usr/bin/env python3
"""Stop hook: the agent may not finish a turn with a failing quality gate.

When code (not just docs) has changed relative to HEAD or the upstream branch, run
`scripts/verify`. If it fails, block the stop and feed the failure back to Claude. To avoid
infinite loops, a second consecutive stop (stop_hook_active) is always allowed, but Claude is told
to report the failure honestly.
"""

from __future__ import annotations

import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import project_dir, read_input  # noqa: E402

DOC_SUFFIXES = (".md", ".mdx", ".txt", ".png", ".jpg", ".jpeg", ".gif", ".svg")
TIMEOUT_SECONDS = int(os.environ.get("VIBE_VERIFY_TIMEOUT", "900"))


def git(*args: str) -> str:
    try:
        return subprocess.run(
            ["git", *args], cwd=project_dir(), capture_output=True, text=True, timeout=15
        ).stdout
    except Exception:  # noqa: BLE001
        return ""


def changed_files() -> set[str]:
    files: set[str] = set()
    for line in git("status", "--porcelain").splitlines():
        if len(line) > 3:
            files.add(line[3:].split(" -> ")[-1].strip('"'))
    upstream = git("rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}").strip()
    if upstream:
        files.update(git("diff", "--name-only", f"{upstream}...HEAD").split())
    return files


def main() -> None:
    try:
        data = read_input()
    except Exception:  # noqa: BLE001
        data = {}

    verify = os.path.join(project_dir(), "scripts", "verify")
    if not os.path.isfile(verify):
        return

    code_changes = [f for f in changed_files() if not f.lower().endswith(DOC_SUFFIXES)]
    if not code_changes:
        return

    try:
        result = subprocess.run(
            ["bash", verify], cwd=project_dir(), capture_output=True, text=True, timeout=TIMEOUT_SECONDS
        )
        ok, output = result.returncode == 0, (result.stdout + result.stderr)
    except subprocess.TimeoutExpired:
        ok, output = False, f"scripts/verify timed out after {TIMEOUT_SECONDS}s."

    if ok:
        return

    tail = "\n".join(output.strip().splitlines()[-40:])
    if data.get("stop_hook_active"):
        # Already blocked once; allow stopping but make sure the failure is reported.
        print(
            "Quality gate is still failing. You MUST tell the Product Owner plainly that the checks "
            "fail, why, and what is needed — never claim the work is done."
        )
        return

    sys.stderr.write(
        "🛑 Quality gate failed (scripts/verify). Fix the problems before finishing. If you are "
        "intentionally pausing (e.g. waiting for a decision from the Product Owner), say clearly that "
        "the checks currently fail and why.\n--- last output ---\n" + tail + "\n"
    )
    sys.exit(2)


if __name__ == "__main__":
    main()
