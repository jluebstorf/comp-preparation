#!/usr/bin/env python3
"""PreToolUse guard for file tools (Read, Edit, Write, MultiEdit, NotebookEdit, Grep).

- DENY reading or writing secret files (.env, keys, credentials).
- DENY writing content that contains secret values (API keys, private keys, DB passwords).
- ASK before modifying guardrail files (Claude settings and hooks), so the agent can never
  silently weaken its own guardrails.
"""

from __future__ import annotations

import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import allow, ask, block, find_secrets, is_secret_file, project_dir, run_guarded  # noqa: E402

WRITE_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
GUARDRAIL_FILE_RE = re.compile(r"(^|/)\.claude/(settings(\.local)?\.json|hooks/)")


def relpath(path: str) -> str:
    if not path:
        return ""
    try:
        return os.path.relpath(os.path.abspath(path), project_dir()).replace("\\", "/")
    except ValueError:
        return path.replace("\\", "/")


def new_content(tool: str, tool_input: dict) -> str:
    if tool == "Write":
        return tool_input.get("content", "") or ""
    if tool == "Edit":
        return tool_input.get("new_string", "") or ""
    if tool == "MultiEdit":
        return "\n".join((e or {}).get("new_string", "") or "" for e in tool_input.get("edits", []) or [])
    if tool == "NotebookEdit":
        return tool_input.get("new_source", "") or ""
    return ""


def main(data: dict) -> None:
    tool = data.get("tool_name", "")
    tool_input = data.get("tool_input") or {}
    path = tool_input.get("file_path") or tool_input.get("notebook_path") or tool_input.get("path") or ""
    rel = relpath(path) if path else ""

    if path and is_secret_file(rel or path):
        block(
            f"'{rel or path}' is a secret file. The agent must never read or write real secrets. "
            "Document variables in .env.example (placeholders only) and ask the Product Owner to fill "
            "in real values themselves."
        )

    if tool in WRITE_TOOLS:
        secrets = find_secrets(new_content(tool, tool_input))
        if secrets:
            block(
                f"The content you are writing to '{rel}' looks like it contains secrets "
                f"({', '.join(secrets)}). Read them from environment variables instead and use "
                "placeholders in examples (e.g. sk_test_xxx, postgres://user:password@localhost)."
            )
        if GUARDRAIL_FILE_RE.search(rel):
            ask(
                f"The agent wants to modify a guardrail file ('{rel}'). Only approve if you asked for "
                "this change and it does not weaken a protection."
            )

    allow()


if __name__ == "__main__":
    run_guarded(main)
