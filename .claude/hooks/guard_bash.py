#!/usr/bin/env python3
"""PreToolUse guard for Bash commands.

- DENY: actions that are never acceptable (destroying the machine/repo, force-pushing, bypassing
  hooks, reading secret files, committing secrets).
- ASK:  actions that are sometimes legitimate but risky or outward-facing (deploys, publishing,
  destructive database commands, piping downloads into a shell, changing guardrail files). The
  human must confirm.
"""

from __future__ import annotations

import os
import re
import shlex
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import allow, ask, block, find_secrets, is_secret_file, project_dir, run_guarded  # noqa: E402

PROTECTED_BRANCHES = {"main", "master", "production", "prod"}

# (regex, reason) — never allowed
DENY_RULES: list[tuple[str, str]] = [
    (
        r"\brm\s+(-[a-zA-Z]*\s+)*-[a-zA-Z]*[rR][a-zA-Z]*\s+(-[a-zA-Z-]+\s+)*(/|~|\$HOME|\*|\.|\.\.|\.git)(/?\*?)?(\s|$|;|&|\|)",
        "Recursive delete of the root, home, current directory or .git is never allowed.",
    ),
    (r"\bgit\s+push\b.*\s(--force(?!-with-lease)|-f)(\s|$)", "Force-push rewrites shared history. Use a normal push or --force-with-lease on your own branch."),
    (r"\bgit\s+push\b.*\s\+\S+", "Force-push via '+refspec' rewrites shared history."),
    (r"--no-verify\b", "Bypassing git hooks (--no-verify) is not allowed. Fix the failing check instead."),
    (r"\bgit\s+config\b.*\bcore\.hooksPath\b", "Changing the git hooks path would bypass quality checks."),
    (r"\bmkfs(\.\w+)?\b|\bdd\s+.*\bof=/dev/", "Low-level disk operations are never allowed."),
    (r":\(\)\s*\{\s*:\|:&\s*\};:", "Fork bomb."),
    (r"\bchmod\s+(-R\s+)?777\b", "World-writable permissions are insecure."),
    (r"\bprintenv\b|^\s*env\s*($|\|)|\bexport\s+-p\b|\bset\s*\|\s*grep", "Dumping environment variables can expose secrets."),
]

# (regex, reason) — require human confirmation
ASK_RULES: list[tuple[str, str]] = [
    (r"\b(vercel|netlify)\b.*--prod", "Production deployment. Only proceed if the Product Owner approved this release."),
    (r"\b(fly|flyctl)\s+deploy\b|\brailway\s+up\b|\brender\s+deploy\b", "Deployment to a hosting provider."),
    (r"\b(terraform|tofu)\s+(apply|destroy)\b|\bpulumi\s+(up|destroy)\b|\bcdk\s+(deploy|destroy)\b", "Infrastructure change."),
    (r"\bkubectl\s+(apply|delete|scale|rollout)\b|\bhelm\s+(install|upgrade|uninstall)\b", "Cluster change."),
    (r"\baws\s+.*\b(delete|terminate|rm|put|create|update)\b|\bgcloud\s+.*\b(delete|deploy|create)\b|\baz\s+.*\b(delete|create|deploy)\b", "Cloud resource change."),
    (r"\b(npm|pnpm|yarn)\s+publish\b|\b(twine|uv)\s+publish\b|\bpoetry\s+publish\b|\bcargo\s+publish\b|\bgem\s+push\b", "Publishing a package publicly."),
    (r"\beas\s+(submit|update)\b|\bfastlane\b", "Submitting or updating a mobile app for users."),
    (r"\bDROP\s+(TABLE|DATABASE|SCHEMA)\b|\bTRUNCATE\b|\bDELETE\s+FROM\b(?![^;]*\bWHERE\b)", "Destructive database statement."),
    (r"\bprisma\s+migrate\s+reset\b|--force-reset\b|\bdrizzle-kit\s+(push|drop)\b|\bdb:(drop|reset)\b|\bflush\b.*--noinput", "Command can wipe a database."),
    (r"\bstripe\b.*\b(--live|live_)", "Stripe live-mode action."),
    (r"(curl|wget)\b[^|]*\|\s*(sudo\s+)?(ba|z)?sh\b", "Piping a download straight into a shell runs unreviewed code."),
    (r"\bgit\s+reset\s+--hard\b|\bgit\s+clean\s+-[a-zA-Z]*f|\bgit\s+checkout\s+--\s+\.|\bgit\s+restore\s+\.", "This discards uncommitted work."),
    (r"\bgit\s+(branch\s+-D|push\s+\S+\s+--delete|push\s+\S+\s+:)", "Deleting a branch."),
    (r"\bgh\s+(repo\s+delete|release\s+delete|secret\s+set)\b", "Changes GitHub repository settings or secrets."),
    (
        # Approving or starting a deployment is the Product Owner's button: no starting,
        # approving or re-running workflow runs, and no changing environments, secrets or
        # variables through the API either (ADR-0004).
        r"\bgh\s+(workflow\s+run|run\s+rerun|variable\s+(set|delete)|secret\s+delete)\b"
        r"|\bgh\s+api\b.*/(dispatches|pending_deployments|environments|rerun|actions/(secrets|variables))\b"
        r"|\bgh\s+api\s+graphql\b.*\bapproveDeployments\b",
        "Starting, approving or re-running a GitHub workflow run, or changing an environment, a secret or a variable.",
    ),
    (r"\bsudo\b", "Running with administrator rights."),
    (
        r"(\brm\b|\bmv\b|\bcp\b|\bsed\s+-i|\bperl\s+-[a-z]*i|\btee\b|\bchmod\b|\btruncate\b|>)[^;&|]*"
        r"(\.claude/(settings[^/\s]*\.json|hooks/)|scripts/verify|\.github/workflows/)",
        "This modifies a guardrail file (Claude settings, hooks, quality gate or CI).",
    ),
]


def current_branch() -> str:
    try:
        return subprocess.run(
            ["git", "symbolic-ref", "--short", "-q", "HEAD"],
            cwd=project_dir(), capture_output=True, text=True, timeout=5,
        ).stdout.strip()
    except Exception:  # noqa: BLE001
        return ""


def check_push_to_protected(command: str) -> None:
    if os.environ.get("VIBE_ALLOW_PUSH_TO_MAIN") == "1":
        return
    for segment in re.split(r"&&|\|\||;|\|", command):
        if not re.search(r"\bgit\s+push\b", segment):
            continue
        try:
            tokens = shlex.split(segment)
        except ValueError:
            tokens = segment.split()
        idx = tokens.index("push") if "push" in tokens else -1
        args = [t for t in tokens[idx + 1:] if not t.startswith("-")]
        refspecs = args[1:] if len(args) >= 2 else []
        targets = {r.split(":")[-1].removeprefix("refs/heads/") for r in refspecs}
        if not refspecs:
            targets = {current_branch()}
        hit = targets & PROTECTED_BRANCHES
        if hit:
            block(
                f"Direct push to protected branch '{sorted(hit)[0]}'. Work on a feature branch and open a "
                "pull request so CI and review run first. (For personal Tier 0 projects the Product "
                "Owner may set VIBE_ALLOW_PUSH_TO_MAIN=1 in .claude/settings.json env.)"
            )


HEREDOC_RE = re.compile(r"<<-?\s*(['\"]?)(\w+)\1([^\n]*)\n.*?\n\s*\2\s*(?=\n|$)", re.DOTALL)


def strip_heredoc_bodies(command: str) -> str:
    """Heredoc bodies are file *content*, not paths. Keep the opening line (redirect targets)."""
    return HEREDOC_RE.sub(lambda m: m.group(3), command)


def check_secret_file_access(command: str) -> None:
    command = strip_heredoc_bodies(command)
    try:
        tokens = shlex.split(command, posix=True)
    except ValueError:
        tokens = command.split()
    for tok in tokens:
        for part in re.split(r"[=<>]", tok):
            part = part.strip("'\"`()[]{},;:")
            if part and is_secret_file(part):
                block(
                    f"Command references a secret file ('{part}'). Secrets must never be read or "
                    "printed. Use .env.example for documentation and ask the Product Owner to set "
                    "real values themselves."
                )


def check_commit_for_secrets(command: str) -> None:
    if not re.search(r"\bgit\s+commit\b", command):
        return
    cwd = project_dir()
    try:
        names = subprocess.run(
            ["git", "diff", "--cached", "--name-only"], cwd=cwd, capture_output=True, text=True, timeout=10
        ).stdout.split()
        diff = subprocess.run(
            ["git", "diff", "--cached", "-U0"], cwd=cwd, capture_output=True, text=True, timeout=20
        ).stdout
    except Exception:  # noqa: BLE001
        return
    bad_files = [n for n in names if is_secret_file(n)]
    if bad_files:
        block(f"Staged files contain secrets: {', '.join(bad_files)}. Unstage them (git restore --staged).")
    added = "\n".join(line[1:] for line in diff.splitlines() if line.startswith("+") and not line.startswith("+++"))
    secrets = find_secrets(added)
    if secrets:
        block(
            f"Staged changes appear to contain secrets ({', '.join(secrets)}). Remove them, load them "
            "from environment variables instead, and tell the Product Owner if a real secret leaked "
            "(it must then be rotated)."
        )


def main(data: dict) -> None:
    command = (data.get("tool_input") or {}).get("command", "") or ""
    if not command.strip():
        allow()

    for pattern, reason in DENY_RULES:
        if re.search(pattern, command, re.IGNORECASE | re.MULTILINE):
            block(reason)

    check_secret_file_access(command)
    check_push_to_protected(command)
    check_commit_for_secrets(command)

    for pattern, reason in ASK_RULES:
        if re.search(pattern, command, re.IGNORECASE):
            ask(reason)

    allow()


if __name__ == "__main__":
    run_guarded(main)
