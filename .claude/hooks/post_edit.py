#!/usr/bin/env python3
"""PostToolUse hook for Edit/Write/MultiEdit.

1. Runs the project's formatter on the changed file if `scripts/format` exists.
2. Detects attempts to weaken guardrails in the written content (skipped/focused tests, blanket
   lint/type suppressions, lowered thresholds) and feeds a warning back to Claude, which must then
   justify the change to the Product Owner or revert it.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import project_dir, read_input  # noqa: E402

WEAKENING_PATTERNS: list[tuple[str, str]] = [
    (r"\b(it|test|describe)\.(only|skip)\s*\(|\b(xit|xdescribe|fit|fdescribe)\s*\(", "skipped or focused test"),
    (r"@pytest\.mark\.(skip|xfail)|pytest\.skip\(|@unittest\.skip", "skipped test"),
    (r"\btest\.todo\s*\(", "test marked as todo"),
    (r"/\*\s*eslint-disable\s*\*/|^\s*//\s*eslint-disable\s*$", "file-wide ESLint disable"),
    (r"@ts-nocheck|@ts-ignore\b", "TypeScript check suppression"),
    (r"#\s*type:\s*ignore\s*$|#\s*mypy:\s*ignore-errors|#\s*pyright:\s*basic", "Python type check suppression"),
    (r"#\s*noqa\s*$|#\s*ruff:\s*noqa\s*$", "blanket lint suppression"),
    (r"--passWithNoTests|\|\|\s*true\b|continue-on-error:\s*true", "check forced to pass"),
]


def added_text(data: dict) -> str:
    ti = data.get("tool_input") or {}
    tool = data.get("tool_name", "")
    if tool == "Write":
        return ti.get("content", "") or ""
    if tool == "Edit":
        return ti.get("new_string", "") or ""
    if tool == "MultiEdit":
        return "\n".join((e or {}).get("new_string", "") or "" for e in ti.get("edits", []) or [])
    return ""


def is_guardrail_file(path: str) -> bool:
    """True for files under .claude/ (hooks, skills). Team-mode coders work in git worktrees
    under .claude/worktrees/<name>/: their files are application code and are checked."""
    normalized = path.replace("\\", "/")
    inside = re.sub(r"^.*/\.claude/worktrees/[^/]+/", "/", normalized)  # greedy: innermost worktree
    return "/.claude/" in inside


def run_formatter(path: str) -> None:
    fmt = os.path.join(project_dir(), "scripts", "format")
    if path and os.path.isfile(fmt) and os.access(fmt, os.X_OK) and os.path.isfile(path):
        try:
            subprocess.run([fmt, path], cwd=project_dir(), capture_output=True, timeout=60)
        except Exception:  # noqa: BLE001 - formatting is best effort
            pass


def main() -> None:
    try:
        data = read_input()
    except Exception:  # noqa: BLE001
        return
    path = (data.get("tool_input") or {}).get("file_path", "")
    run_formatter(path)

    # Docs and the guardrail files themselves may legitimately mention these patterns.
    if path.endswith((".md", ".mdx", ".txt")) or is_guardrail_file(path):
        return
    text = added_text(data)
    hits = sorted({label for pattern, label in WEAKENING_PATTERNS if re.search(pattern, text, re.MULTILINE)})
    if hits:
        sys.stderr.write(
            f"⚠️ Guardrail warning for {path}: the change introduces {', '.join(hits)}. "
            "Weakening tests or checks is forbidden by CLAUDE.md §1.3. Revert it, or if it is truly "
            "necessary (e.g. a narrowly-scoped suppression with a comment explaining why), explicitly "
            "tell the Product Owner in your report and add a backlog item to remove it.\n"
        )
        sys.exit(2)


if __name__ == "__main__":
    main()
