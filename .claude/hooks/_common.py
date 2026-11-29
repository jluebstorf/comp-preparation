"""Shared helpers for vibe-templater guardrail hooks.

Hooks receive the tool call as JSON on stdin. Exit code 2 blocks the action and shows stderr to
Claude. Printing a JSON object with hookSpecificOutput.permissionDecision = "ask" makes Claude Code
ask the human for confirmation instead.

Design rule: hooks FAIL CLOSED. If a guard crashes, it blocks with an explanation rather than
silently allowing the action.
"""

from __future__ import annotations

import json
import os
import re
import sys
import traceback
from typing import Callable, NoReturn

# ---------------------------------------------------------------------------
# Secret files: never read, edit, print or commit these.
# ---------------------------------------------------------------------------
_SECRET_FILE_PATTERNS = [
    r"(^|/)\.env$",
    r"(^|/)\.env\.(?!example$|sample$|template$)[^/]+$",  # .env.local, .env.production …
    r"(^|/)[^/]*\.pem$",
    r"(^|/)[^/]*\.key$",
    r"(^|/)[^/]*\.p12$",
    r"(^|/)[^/]*\.pfx$",
    r"(^|/)id_(rsa|dsa|ecdsa|ed25519)(\.pub)?$",
    r"(^|/)\.aws/credentials$",
    r"(^|/)\.ssh/",
    r"(^|/)\.netrc$",
    r"(^|/)\.pgpass$",
    r"(^|/)secrets?\.(json|ya?ml|toml)$",
    r"(^|/)service[-_]?account[^/]*\.json$",
    r"(^|/)\.secrets?/",
]
_SECRET_FILE_RE = re.compile("|".join(_SECRET_FILE_PATTERNS), re.IGNORECASE)


def is_secret_file(path: str) -> bool:
    if not path:
        return False
    normalized = path.replace("\\", "/")
    # Public keys are fine to read.
    if normalized.endswith(".pub") and "/.ssh/" not in normalized:
        return False
    return bool(_SECRET_FILE_RE.search(normalized))


# ---------------------------------------------------------------------------
# Secret values: block writing these into files / commits.
# ---------------------------------------------------------------------------
SECRET_VALUE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("Private key", re.compile(r"-----BEGIN (RSA |EC |DSA |OPENSSH |PGP |ENCRYPTED )?PRIVATE KEY-----")),
    ("AWS access key", re.compile(r"\b(AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("Stripe live secret key", re.compile(r"\b(sk|rk)_live_[0-9a-zA-Z]{16,}\b")),
    ("GitHub token", re.compile(r"\b(ghp|gho|ghu|ghs|ghr)_[0-9A-Za-z]{30,}\b|\bgithub_pat_[0-9A-Za-z_]{40,}\b")),
    ("Slack token", re.compile(r"\bxox[abprs]-[0-9A-Za-z-]{10,}\b")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b")),
    ("Anthropic API key", re.compile(r"\bsk-ant-[0-9A-Za-z_\-]{20,}\b")),
    ("OpenAI API key", re.compile(r"\bsk-(proj-)?[0-9A-Za-z_\-]{32,}\b")),
    ("SendGrid key", re.compile(r"\bSG\.[0-9A-Za-z_\-]{16,}\.[0-9A-Za-z_\-]{16,}\b")),
    ("JWT-like token", re.compile(r"\beyJ[0-9A-Za-z_\-]{10,}\.eyJ[0-9A-Za-z_\-]{10,}\.[0-9A-Za-z_\-]{10,}\b")),
    (
        "Database URL with password",
        re.compile(r"\b(postgres(ql)?|mysql|mongodb(\+srv)?|redis|amqp)://[^\s:/@]+:(?!password@|PASSWORD@|\*+@|<)[^\s@/]{6,}@"),
    ),
]


def find_secrets(text: str) -> list[str]:
    if not text:
        return []
    found = []
    for name, pattern in SECRET_VALUE_PATTERNS:
        if pattern.search(text):
            found.append(name)
    return found


# ---------------------------------------------------------------------------
# I/O helpers
# ---------------------------------------------------------------------------
def read_input() -> dict:
    raw = sys.stdin.read()
    if not raw.strip():
        return {}
    return json.loads(raw)


def project_dir() -> str:
    return os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()


def block(reason: str) -> NoReturn:
    """Deny the action. Claude sees the reason and must adapt."""
    sys.stderr.write(f"🛑 BLOCKED by vibe-templater guardrail: {reason}\n")
    sys.exit(2)


def ask(reason: str) -> NoReturn:
    """Require explicit human confirmation for the action."""
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "ask",
                    "permissionDecisionReason": f"⚠️ Guardrail: {reason}",
                }
            }
        )
    )
    sys.exit(0)


def allow() -> NoReturn:
    sys.exit(0)


def run_guarded(main: Callable[[dict], None]) -> None:
    """Run a guard; fail closed on unexpected errors."""
    try:
        main(read_input())
    except SystemExit:
        raise
    except Exception:  # noqa: BLE001 - we want to catch everything and fail closed
        sys.stderr.write(
            "🛑 BLOCKED: a vibe-templater guardrail hook crashed, so the action was blocked for "
            "safety. Tell the Product Owner and fix the hook (do not disable it).\n"
            + traceback.format_exc()
        )
        sys.exit(2)
