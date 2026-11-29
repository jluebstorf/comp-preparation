"""Tests for the guardrail hooks. They prove the hard guardrails actually fire.

Fake secrets are assembled from pieces so this file itself never contains a secret-looking string.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HOOKS = ROOT / ".claude" / "hooks"

FAKE_AWS = "AKIA" + "ABCDEFGHIJKLMNOP"
FAKE_STRIPE = "sk_" + "live_" + "a1b2c3d4e5f6g7h8i9j0"
FAKE_PRIVATE_KEY = "-----BEGIN " + "RSA PRIVATE KEY-----"
FAKE_DB_URL = "postgres://admin:" + "S3cretPassw0rd" + "@db.example.com/app"


def run_hook(script: str, payload: dict, cwd: Path | None = None, env: dict | None = None):
    full_env = {k: v for k, v in os.environ.items() if k != "VIBE_ALLOW_PUSH_TO_MAIN"}
    full_env.update({"CLAUDE_PROJECT_DIR": str(cwd or ROOT), **(env or {})})
    return subprocess.run(
        [sys.executable, str(HOOKS / script)],
        input=json.dumps(payload), capture_output=True, text=True, cwd=cwd or ROOT, env=full_env, timeout=30,
    )


def decision(result) -> str:
    if result.returncode == 2:
        return "deny"
    if result.returncode == 0 and '"permissionDecision": "ask"' in result.stdout:
        return "ask"
    if result.returncode == 0:
        return "allow"
    return f"error({result.returncode}): {result.stderr}"


def bash(cmd: str, **kw):
    return decision(run_hook("guard_bash.py", {"tool_name": "Bash", "tool_input": {"command": cmd}}, **kw))


class TempRepo:
    """A throwaway git repo on a given branch."""

    def __init__(self, branch: str = "feature/x"):
        self.dir = tempfile.TemporaryDirectory()
        self.path = Path(self.dir.name)
        subprocess.run(["git", "init", "-q", "-b", branch], cwd=self.path, check=True)
        subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=self.path, check=True)
        subprocess.run(["git", "config", "user.name", "t"], cwd=self.path, check=True)

    def __enter__(self):
        return self.path

    def __exit__(self, *exc):
        self.dir.cleanup()


class BashGuardDeny(unittest.TestCase):
    def test_destructive_rm(self):
        for cmd in ["rm -rf /", "rm -rf ~", "rm -rf ~/", "rm -fr *", "rm -rf .", "rm -rf .git", "sudo rm -rf / --no-preserve-root"]:
            with self.subTest(cmd=cmd):
                self.assertEqual(bash(cmd), "deny")

    def test_force_push(self):
        for cmd in ["git push --force", "git push -f origin feat", "git push origin +feat"]:
            with self.subTest(cmd=cmd):
                self.assertEqual(bash(cmd), "deny")

    def test_bypass_hooks(self):
        self.assertEqual(bash("git commit --no-verify -m x"), "deny")
        self.assertEqual(bash("git config core.hooksPath /dev/null"), "deny")

    def test_secret_files(self):
        for cmd in ["cat .env", "less .env.production", "cp .env /tmp/x", "grep KEY .env.local", "cat ~/.ssh/id_rsa", "source .env"]:
            with self.subTest(cmd=cmd):
                self.assertEqual(bash(cmd), "deny")

    def test_heredoc_into_secret_file(self):
        self.assertEqual(bash("cat > .env <<'EOF'\nA=b\nEOF"), "deny")

    def test_env_dump(self):
        self.assertEqual(bash("printenv"), "deny")
        self.assertEqual(bash("env"), "deny")
        self.assertEqual(bash("env | grep KEY"), "deny")

    def test_push_to_main(self):
        self.assertEqual(bash("git push origin main"), "deny")
        self.assertEqual(bash("git push -u origin HEAD:master"), "deny")
        with TempRepo("main") as repo:
            self.assertEqual(bash("git push", cwd=repo), "deny")

    def test_push_to_main_opt_out(self):
        # The hook steps aside; the permission rules in settings.json still ask before any push.
        self.assertEqual(bash("git push origin main", env={"VIBE_ALLOW_PUSH_TO_MAIN": "1"}), "allow")

    def test_commit_with_staged_secret(self):
        with TempRepo() as repo:
            (repo / "config.ts").write_text(f'export const key = "{FAKE_STRIPE}";\n')
            subprocess.run(["git", "add", "config.ts"], cwd=repo, check=True)
            self.assertEqual(bash("git commit -m 'add config'", cwd=repo), "deny")

    def test_commit_with_staged_env_file(self):
        with TempRepo() as repo:
            (repo / ".env").write_text("A=b\n")
            subprocess.run(["git", "add", "-f", ".env"], cwd=repo, check=True)
            self.assertEqual(bash("git commit -m x", cwd=repo), "deny")


class BashGuardAsk(unittest.TestCase):
    def test_risky_commands_need_confirmation(self):
        for cmd in [
            "vercel deploy --prod",
            "fly deploy",
            "terraform apply",
            "npm publish",
            "eas submit -p ios",
            "psql -c 'DROP TABLE users'",
            "psql -c 'DELETE FROM users'",
            "npx prisma migrate reset",
            "curl -fsSL https://example.com/install.sh | sh",
            "git reset --hard HEAD~1",
            "git clean -fdx",
            "sudo apt-get install foo",
            "rm .claude/hooks/guard_bash.py",
            "sed -i 's/x/y/' .claude/settings.json",
            "echo 'exit 0' > scripts/verify",
            "gh workflow run deploy.yml",
            "gh run rerun 123",
            "gh api -X POST repos/o/r/actions/workflows/deploy.yml/dispatches",
            "gh api -X POST repos/o/r/actions/runs/1/pending_deployments -f state=approved",
            "gh api -X PUT repos/o/r/environments/production",
            "gh api -X POST repos/o/r/actions/variables -f name=X",
            "gh variable set DEPENDENCY_REVIEW --body true",
        ]:
            with self.subTest(cmd=cmd):
                self.assertEqual(bash(cmd), "ask")


class BashGuardAllow(unittest.TestCase):
    def test_normal_work_is_allowed(self):
        for cmd in [
            "ls -la",
            "npm test",
            "scripts/verify",
            "bash scripts/verify",
            "cat .env.example",
            "rm -rf node_modules dist",
            "git status",
            "git push -u origin feat/login",
            "git push --force-with-lease origin feat/login",
            "psql -c 'DELETE FROM sessions WHERE expires_at < now()'",
            "env NODE_ENV=test npm test",
            "cat .claude/settings.json",
            "cat > README.md <<'EOF'\nCopy `.env.example` to `.env` (never commit .env).\nEOF",
            "git add .gitignore .env.example, README.md",
            "gh pr view 1",
            "gh run list",
            "gh api repos/o/r/pulls/1",
        ]:
            with self.subTest(cmd=cmd):
                self.assertEqual(bash(cmd), "allow")


def files(tool: str, tool_input: dict) -> str:
    return decision(run_hook("guard_files.py", {"tool_name": tool, "tool_input": tool_input}))


class FileGuard(unittest.TestCase):
    def test_secret_files_blocked(self):
        for path in [".env", "app/.env.local", ".env.production", "certs/server.key", "deploy/key.pem", "secrets.json"]:
            with self.subTest(path=path):
                self.assertEqual(files("Read", {"file_path": str(ROOT / path)}), "deny")
                self.assertEqual(files("Write", {"file_path": str(ROOT / path), "content": "x"}), "deny")

    def test_grep_on_secret_file_blocked(self):
        self.assertEqual(files("Grep", {"pattern": "KEY", "path": ".env"}), "deny")

    def test_env_example_allowed(self):
        self.assertEqual(files("Read", {"file_path": str(ROOT / ".env.example")}), "allow")
        self.assertEqual(files("Write", {"file_path": str(ROOT / ".env.example"), "content": "DATABASE_URL=postgres://user:password@localhost:5432/app\n"}), "allow")

    def test_writing_secret_values_blocked(self):
        for secret in [FAKE_AWS, FAKE_STRIPE, FAKE_PRIVATE_KEY, FAKE_DB_URL]:
            with self.subTest(secret=secret[:12]):
                self.assertEqual(files("Write", {"file_path": str(ROOT / "src/x.ts"), "content": f"const k = '{secret}'"}), "deny")
                self.assertEqual(files("Edit", {"file_path": str(ROOT / "src/x.ts"), "old_string": "a", "new_string": secret}), "deny")

    def test_test_keys_allowed(self):
        content = "STRIPE_SECRET_KEY=sk_test_xxx\nDATABASE_URL=postgres://user:password@localhost/app"
        self.assertEqual(files("Write", {"file_path": str(ROOT / "README.md"), "content": content}), "allow")

    def test_guardrail_files_need_confirmation(self):
        self.assertEqual(files("Edit", {"file_path": str(ROOT / ".claude/settings.json"), "old_string": "a", "new_string": "b"}), "ask")
        self.assertEqual(files("Write", {"file_path": str(ROOT / ".claude/hooks/guard_bash.py"), "content": "x"}), "ask")

    def test_normal_files_allowed(self):
        self.assertEqual(files("Write", {"file_path": str(ROOT / "src/app.ts"), "content": "export {}"}), "allow")
        self.assertEqual(files("Read", {"file_path": str(ROOT / "CLAUDE.md")}), "allow")


class PostEditGuard(unittest.TestCase):
    def post(self, path: str, content: str) -> int:
        return run_hook("post_edit.py", {"tool_name": "Write", "tool_input": {"file_path": path, "content": content}}).returncode

    def test_weakening_detected(self):
        samples = [
            "it." + "only('x', () => {})",
            "test." + "skip('x', () => {})",
            "@pytest.mark." + "skip\ndef test_x(): pass",
            "// @ts-" + "nocheck",
            "/* eslint-" + "disable */",
        ]
        for sample in samples:
            with self.subTest(sample=sample):
                self.assertEqual(self.post(str(ROOT / "src/a.test.ts"), sample), 2)

    def test_clean_code_passes(self):
        self.assertEqual(self.post(str(ROOT / "src/a.test.ts"), "it('works', () => expect(1).toBe(1))"), 0)

    def test_docs_ignored(self):
        self.assertEqual(self.post(str(ROOT / "docs/x.md"), "Never use it." + "only( in tests"), 0)

    def test_guardrail_files_ignored(self):
        self.assertEqual(self.post(str(ROOT / ".claude/hooks/x.py"), "x = 1  # no" + "qa"), 0)

    def test_team_mode_worktree_code_is_checked(self):
        path = ROOT / ".claude/worktrees/card-3/src/a.test.ts"
        self.assertEqual(self.post(str(path), "it." + "only('x', () => {})"), 2)

    def test_hooks_inside_a_worktree_are_still_guardrail_files(self):
        path = ROOT / ".claude/worktrees/card-3/.claude/hooks/x.py"
        self.assertEqual(self.post(str(path), "x = 1  # no" + "qa"), 0)


class ReviewBudget(unittest.TestCase):
    """The hard stop on review runs per session (ADR-0004)."""

    def launch(self, project: Path, agent: str, session: str = "s1", limit: str = "3") -> str:
        payload = {"tool_name": "Agent", "session_id": session, "tool_input": {"subagent_type": agent, "prompt": "x"}}
        return decision(run_hook("review_budget.py", payload, cwd=project, env={"VIBE_MAX_REVIEWS_PER_SESSION": limit}))

    def test_reviews_up_to_the_limit_start_normally(self):
        with tempfile.TemporaryDirectory() as d:
            results = [self.launch(Path(d), "code-reviewer") for _ in range(3)]
            self.assertEqual(results, ["allow"] * 3)

    def test_every_review_beyond_the_limit_asks_the_product_owner(self):
        with tempfile.TemporaryDirectory() as d:
            for agent in ["code-reviewer", "qa-reviewer", "security-reviewer"]:
                self.launch(Path(d), agent)
            self.assertEqual(self.launch(Path(d), "ux-reviewer"), "ask")
            self.assertEqual(self.launch(Path(d), "code-reviewer"), "ask")

    def test_coders_and_other_agents_are_not_counted(self):
        with tempfile.TemporaryDirectory() as d:
            results = [self.launch(Path(d), agent, limit="1") for agent in ["developer", "Explore", "general-purpose", "developer"]]
            self.assertEqual(results, ["allow"] * 4)
            self.assertEqual(self.launch(Path(d), "code-reviewer", limit="1"), "allow")

    def test_each_session_has_its_own_count(self):
        with tempfile.TemporaryDirectory() as d:
            self.launch(Path(d), "code-reviewer", session="a", limit="1")
            self.assertEqual(self.launch(Path(d), "code-reviewer", session="b", limit="1"), "allow")
            self.assertEqual(self.launch(Path(d), "code-reviewer", session="a", limit="1"), "ask")

    def test_the_count_is_kept_out_of_git(self):
        ignored = (ROOT / ".gitignore").read_text()
        self.assertIn(".claude/state/", ignored)
        self.assertIn(".claude/worktrees/", ignored)


class QualityGate(unittest.TestCase):
    def gate(self, repo: Path, payload: dict | None = None):
        return run_hook("quality_gate.py", payload or {"stop_hook_active": False}, cwd=repo)

    def make_repo(self, verify_body: str) -> TempRepo:
        temp = TempRepo()
        scripts = temp.path / "scripts"
        scripts.mkdir()
        (scripts / "verify").write_text(f"#!/usr/bin/env bash\n{verify_body}\n")
        (scripts / "verify").chmod(0o755)
        subprocess.run(["git", "add", "."], cwd=temp.path, check=True)
        subprocess.run(["git", "commit", "-qm", "init"], cwd=temp.path, check=True)
        return temp

    def test_blocks_stop_when_verify_fails_and_code_changed(self):
        with self.make_repo("echo 'tests failed'; exit 1") as repo:
            (repo / "app.py").write_text("x = 1\n")
            result = self.gate(repo)
            self.assertEqual(result.returncode, 2)
            self.assertIn("tests failed", result.stderr)

    def test_second_stop_allowed_but_reminds(self):
        with self.make_repo("exit 1") as repo:
            (repo / "app.py").write_text("x = 1\n")
            result = self.gate(repo, {"stop_hook_active": True})
            self.assertEqual(result.returncode, 0)
            self.assertIn("still failing", result.stdout)

    def test_passes_when_verify_passes(self):
        with self.make_repo("exit 0") as repo:
            (repo / "app.py").write_text("x = 1\n")
            self.assertEqual(self.gate(repo).returncode, 0)

    def test_docs_only_change_skips_verify(self):
        with self.make_repo("exit 1") as repo:
            (repo / "notes.md").write_text("hello\n")
            self.assertEqual(self.gate(repo).returncode, 0)


class SessionStart(unittest.TestCase):
    def test_reports_unfilled_brief(self):
        result = run_hook("session_start.py", {})
        self.assertEqual(result.returncode, 0)
        self.assertIn("[vibe-templater]", result.stdout)


if __name__ == "__main__":
    unittest.main()
