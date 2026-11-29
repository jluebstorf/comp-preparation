#!/usr/bin/env python3
"""Validate that the vibe-templater guardrail structure is intact.

Fails if required files are missing, skills/agents have invalid frontmatter, or the hook wiring in
.claude/settings.json was removed. Runs as part of scripts/verify and CI.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

REQUIRED_FILES = [
    "CLAUDE.md",
    "README.md",
    "CHANGELOG.md",
    ".gitignore",
    ".env.example",
    ".claude/settings.json",
    ".claude/hooks/_common.py",
    ".claude/hooks/guard_bash.py",
    ".claude/hooks/guard_files.py",
    ".claude/hooks/post_edit.py",
    ".claude/hooks/quality_gate.py",
    ".claude/hooks/session_start.py",
    ".claude/hooks/review_budget.py",
    ".claude/skills/feature/review-rules.md",
    "backlog/BACKLOG.md",
    "docs/product/brief.md",
    "docs/specs/_TEMPLATE.md",
    "docs/decisions/_TEMPLATE.md",
    ".github/workflows/ci.yml",
    ".github/pull_request_template.md",
    "scripts/verify",
    ".gitleaks.toml",
    ".claude/skills/feature/team-mode.md",
    ".claude/skills/architecture/executable-guardrails.md",
]

REQUIRED_SKILLS = [
    "kickoff", "feature", "backlog", "status", "audit", "release", "explain",
    "requirements-engineering", "decision-making", "architecture", "security", "testing",
    "code-quality", "ux-design", "data-privacy", "compliance", "deployment-ops",
    "documentation", "cost-estimation", "payments", "mobile", "challenge", "docs-freshness",
    "design-system", "design-audit",
]
REVIEWER_AGENTS = [
    "security-reviewer", "qa-reviewer", "architecture-reviewer", "ux-reviewer",
    "code-reviewer", "silent-failure-hunter",
]
CODER_AGENTS = ["developer"]
REQUIRED_RULES = ["github-workflows", "docs-and-backlog"]

REQUIRED_HOOKS = {
    "SessionStart": ["session_start.py"],
    "PreToolUse": ["guard_bash.py", "guard_files.py", "review_budget.py"],
    "PostToolUse": ["post_edit.py"],
    "Stop": ["quality_gate.py"],
}

FRONTMATTER_RE = re.compile(r"\A---\n(.*?)\n---\n", re.DOTALL)


def frontmatter(path: Path) -> dict[str, str]:
    match = FRONTMATTER_RE.match(path.read_text(encoding="utf-8"))
    if not match:
        return {}
    fields = {}
    for line in match.group(1).splitlines():
        if ":" in line and not line.startswith(" "):
            key, _, value = line.partition(":")
            fields[key.strip()] = value.strip()
    return fields


def frontmatter_paths(path: Path) -> list[str]:
    match = FRONTMATTER_RE.match(path.read_text(encoding="utf-8"))
    if not match or "paths:" not in match.group(1):
        return []
    return re.findall(r"^\s+-\s+\"?([^\"\n]+)", match.group(1), re.MULTILINE)


def main() -> int:
    errors: list[str] = []

    for rel in REQUIRED_FILES:
        if not (ROOT / rel).is_file():
            errors.append(f"missing required file: {rel}")

    verify = ROOT / "scripts/verify"
    if verify.is_file() and not (verify.stat().st_mode & 0o111):
        errors.append("scripts/verify is not executable (chmod +x scripts/verify)")

    for name in REQUIRED_SKILLS:
        path = ROOT / ".claude/skills" / name / "SKILL.md"
        if not path.is_file():
            errors.append(f"missing skill: {name}")
            continue
        fm = frontmatter(path)
        if fm.get("name") != name:
            errors.append(f"skill {name}: frontmatter 'name' must be '{name}'")
        if len(fm.get("description", "")) < 40:
            errors.append(f"skill {name}: description missing or too short")

    for name in REVIEWER_AGENTS + CODER_AGENTS:
        path = ROOT / ".claude/agents" / f"{name}.md"
        if not path.is_file():
            errors.append(f"missing agent: {name}")
            continue
        fm = frontmatter(path)
        if fm.get("name") != name or not fm.get("description"):
            errors.append(f"agent {name}: invalid frontmatter")
        if name in REVIEWER_AGENTS and any(t in fm.get("tools", "") for t in ("Edit", "Write")):
            errors.append(f"agent {name}: reviewers must be read-only (no Edit/Write tools)")

    for name in REQUIRED_RULES:
        path = ROOT / ".claude/rules" / f"{name}.md"
        if not path.is_file():
            errors.append(f"missing rule: {name}")
        elif not frontmatter_paths(path):
            errors.append(f"rule {name}: needs a 'paths:' list in its frontmatter")

    settings_path = ROOT / ".claude/settings.json"
    if settings_path.is_file():
        try:
            settings = json.loads(settings_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            errors.append(f".claude/settings.json is not valid JSON: {exc}")
            settings = {}
        hooks = settings.get("hooks", {})
        for event, scripts in REQUIRED_HOOKS.items():
            wired = json.dumps(hooks.get(event, []))
            for script in scripts:
                if script not in wired:
                    errors.append(f"hook {script} is not wired to {event} in .claude/settings.json")

    if errors:
        print("Template validation FAILED:")
        for err in errors:
            print(f"  ✗ {err}")
        return 1
    print("Template validation passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
