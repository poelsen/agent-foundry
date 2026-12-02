#!/usr/bin/env python3
"""Validate agent-foundry repo integrity.

Usage:
    python3 tools/validate.py              # Static checks + smoke test
    python3 tools/validate.py --tarball X  # Also validate release tarball
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

# Import setup.py registries
sys.path.insert(0, str(REPO_ROOT / "tools"))
import setup as setup_module  # noqa: E402


def parse_frontmatter(text: str) -> dict | None:
    """Parse YAML frontmatter between --- delimiters. Returns None if absent."""
    if not text.startswith("---"):
        return None
    end = text.find("---", 3)
    if end == -1:
        return None
    fm: dict[str, str] = {}
    for line in text[3:end].strip().splitlines():
        if ":" in line:
            key, _, val = line.partition(":")
            fm[key.strip()] = val.strip().strip('"').strip("'")
    return fm


class Validator:
    def __init__(self, repo_root: Path) -> None:
        self.root = repo_root
        self.errors: list[str] = []
        self.warnings: list[str] = []
        self.checks_run = 0

    def error(self, msg: str) -> None:
        self.errors.append(msg)

    def warn(self, msg: str) -> None:
        self.warnings.append(msg)

    def check(self, name: str) -> None:
        self.checks_run += 1
        print(f"  [{self.checks_run}] {name}")

    # ── Group 1: Static checks ──────────────────────────────────────

    def check_json_files(self) -> None:
        self.check("JSON validity")
        for rel in ["common/mcp/mcp-servers.json"]:
            path = self.root / rel
            if not path.exists():
                self.error(f"Missing JSON file: {rel}")
                continue
            try:
                json.loads(path.read_text())
            except json.JSONDecodeError as e:
                self.error(f"Invalid JSON in {rel}: {e}")

    def check_markdown_rules(self) -> None:
        self.check("Markdown: rules")
        for d in [self.root / "common" / "rules", self.root / "common" / "rule-library"]:
            for md in sorted(d.rglob("*.md")):
                if md.name == "README.md":
                    continue
                text = md.read_text().strip()
                if not text:
                    self.error(f"Empty markdown: {md.relative_to(self.root)}")
                    continue
                first_line = text.lstrip().split("\n", 1)[0]
                if not first_line.startswith("#"):
                    self.error(f"No H1 header: {md.relative_to(self.root)}")

    def check_markdown_commands(self) -> None:
        self.check("Markdown: commands")
        for md in sorted((self.root / "cli" / "claude" / "commands").glob("*.md")):
            text = md.read_text().strip()
            if not text:
                self.error(f"Empty command file: {md.name}")
                continue
            first_line = text.lstrip().split("\n", 1)[0]
            if not first_line.startswith("#"):
                self.error(f"No H1 header in command: {md.name}")

    def check_markdown_agents(self) -> None:
        self.check("Markdown: agents (frontmatter)")
        required_keys = {"name", "description", "tools", "model"}
        agents_dir = self.root / "cli" / "claude" / "agents"
        if not agents_dir.is_dir():
            self.error("Missing cli/claude/agents/ directory")
            return
        for md in sorted(agents_dir.glob("*.md")):
            text = md.read_text()
            fm = parse_frontmatter(text)
            if fm is None:
                self.error(f"Agent missing frontmatter: {md.name}")
                continue
            missing = required_keys - set(fm.keys())
            if missing:
                self.error(f"Agent {md.name} missing frontmatter keys: {', '.join(sorted(missing))}")
            # Every agent gets every tool; limits are stated in the task's brief.
            lacking = {"Write", "Edit"} - {t.strip() for t in fm.get("tools", "").split(",")}
            if "tools" in fm and lacking:
                self.error(f"Agent {md.name} lacks tools: {', '.join(sorted(lacking))}")

    def check_markdown_skills(self) -> None:
        self.check("Markdown: skills (frontmatter)")
        skills_dir = self.root / "cli" / "claude" / "skills"
        for skill_dir in sorted(skills_dir.iterdir()):
            if not skill_dir.is_dir():
                continue
            if skill_dir.name.startswith("_"):
                continue
            skill_md = skill_dir / "SKILL.md"
            if not skill_md.exists():
                self.error(f"Skill directory {skill_dir.name}/ missing SKILL.md")
                continue
            text = skill_md.read_text()
            fm = parse_frontmatter(text)
            if fm is None:
                self.error(f"Skill {skill_dir.name}/SKILL.md missing frontmatter")

    def check_registry_base_rules(self) -> None:
        self.check("Registry: BASE_RULES")
        for rule in setup_module.BASE_RULES:
            path = self.root / "common" / "rules" / rule
            if not path.exists():
                self.error(f"BASE_RULES references missing file: common/rules/{rule}")

    def check_block_size(self) -> None:
        """Print the rendered AGENTS.md block size for a default Python
        project, so a PR shows what it adds to every session."""
        self.check("Rendered block size (default Python project)")
        from foundry import shared
        from foundry.adapters import Selections

        sel = Selections(
            base=list(setup_module.BASE_RULES),
            modular={"lang": ["python.md"], "templates": ["scripts.md"],
                     "platform": ["github.md"], "security": ["sandbox.md"]},
            agents=[], skills=[], hooks=[], plugins=[], mcp_servers=[],
            langs={"python.md"}, project_name="demo", version="dev",
        )
        block, files = shared.render_agents_block(sel)
        scoped = [r for r in files if r.paths]
        print(f"      always on: {len(block.encode('utf-8'))} bytes, "
              f"{len(block) // 4} tokens approx")
        print(f"      scoped to files: {sum(len(r.body.encode('utf-8')) for r in scoped)} bytes "
              f"in {len(scoped)} rule(s)")

    def check_registry_modular_rules(self) -> None:
        self.check("Registry: MODULAR_RULES")
        for category, rules in setup_module.MODULAR_RULES.items():
            for rule in rules:
                path = self.root / "common" / "rule-library" / category / rule
                if not path.exists():
                    self.error(f"MODULAR_RULES references missing file: common/rule-library/{category}/{rule}")

    def check_registry_hooks(self) -> None:
        self.check("Registry: HOOK_SCRIPTS")
        for script in setup_module.HOOK_SCRIPTS:
            path = self.root / "cli" / "claude" / "hooks" / "library" / script
            if not path.exists():
                self.error(f"HOOK_SCRIPTS references missing file: cli/claude/hooks/library/{script}")
            elif not os.access(path, os.X_OK):
                self.error(f"Hook script not executable: cli/claude/hooks/library/{script}")
        guard = self.root / "cli" / "claude" / "hooks" / "bash-output-guard.py"
        if not os.access(guard, os.X_OK):
            self.error("Hook script missing or not executable: cli/claude/hooks/bash-output-guard.py")

    def check_registry_skills(self) -> None:
        self.check("Registry: SKILLS")
        for skill in setup_module.SKILLS:
            skill_md = self.root / "cli" / "claude" / "skills" / skill / "SKILL.md"
            if not skill_md.exists():
                self.error(f"SKILLS references missing: cli/claude/skills/{skill}/SKILL.md")

    def check_registry_portability(self) -> None:
        """Portable skills and Claude-only rules must name shipped files."""
        self.check("Registry: portability sets")
        for skill in sorted(setup_module.PORTABLE_SKILLS):
            if skill not in setup_module.SKILLS:
                self.error(f"PORTABLE_SKILLS entry not in SKILLS: {skill}")
        for rule in sorted(setup_module.CLAUDE_ONLY_RULES):
            if rule not in setup_module.BASE_RULES:
                self.error(f"CLAUDE_ONLY_RULES entry not in BASE_RULES: {rule}")

    def check_review_process_reviewers(self) -> None:
        """Verify reviewer names in review-process skill resolve to real
        agents/skills. Catches typos like 'architect-pyton' in routing tables.
        Skips wildcards (regex `[a-z0-9-]` cannot capture `*`).
        """
        self.check("Review-process reviewer references")
        skill_dir = self.root / "cli" / "claude" / "skills" / "review-process"
        if not skill_dir.is_dir():
            return

        backtick = re.compile(r"`([a-z][a-z0-9-]+)`")
        agent_prefixes = (
            "code-reviewer-", "security-reviewer-", "refactor-cleaner-", "e2e-test-",
        )
        skill_names = {
            "megamind-deep", "megamind-adversarial",
            "megamind-creative", "megamind-financial",
            "gui-threading", "python-qt-gui",
            "copilot-cli", "codex-cli", "agy-cli",
        }

        existing_agents = {p.stem for p in (self.root / "cli" / "claude" / "agents").glob("*.md")}
        existing_skills = {
            d.name for d in (self.root / "cli" / "claude" / "skills").iterdir()
            if d.is_dir() and (d / "SKILL.md").exists()
        }

        seen: set[tuple[str, str]] = set()
        for md in sorted(skill_dir.rglob("*.md")):
            text = md.read_text()
            for m in backtick.finditer(text):
                token = m.group(1)
                if any(token.startswith(p) and len(token) > len(p)
                       for p in agent_prefixes):
                    key = (md.name, token)
                    if key in seen:
                        continue
                    seen.add(key)
                    if token not in existing_agents:
                        self.error(
                            f"Review-process {md.name}: backticked agent "
                            f"`{token}` has no matching agents/{token}.md"
                        )
                elif token in skill_names:
                    key = (md.name, token)
                    if key in seen:
                        continue
                    seen.add(key)
                    if token not in existing_skills:
                        self.error(
                            f"Review-process {md.name}: backticked skill "
                            f"`{token}` has no matching skills/{token}/SKILL.md"
                        )

    def check_version(self) -> None:
        self.check("Version (file or git tag)")
        ver_path = self.root / "VERSION"
        if ver_path.exists():
            ver = ver_path.read_text().strip()
            if not re.match(r"^\d{4}\.\d{2}\.\d{2}(\.\d+)?$", ver):
                self.error(f"VERSION doesn't match CalVer pattern: '{ver}'")
            return
        # No VERSION file — check git tag
        try:
            result = subprocess.run(
                ["git", "-C", str(self.root), "describe", "--tags", "--abbrev=0"],
                capture_output=True, text=True, timeout=5,
            )
            if result.returncode != 0:
                self.warn("No VERSION file and no git tags — version will be 'dev'")
        except (FileNotFoundError, subprocess.TimeoutExpired):
            self.warn("No VERSION file and git not available — version will be 'dev'")

    def check_setup_parse(self) -> None:
        self.check("setup.py syntax")
        setup_path = self.root / "tools" / "setup.py"
        try:
            compile(setup_path.read_text(), str(setup_path), "exec")
        except SyntaxError as e:
            self.error(f"setup.py syntax error: {e}")

    def check_setup_version(self) -> None:
        self.check("setup.py version command")
        result = subprocess.run(
            [sys.executable, str(self.root / "tools" / "setup.py"), "version"],
            capture_output=True, text=True, timeout=10,
        )
        if result.returncode != 0:
            self.error(f"setup.py version failed (rc={result.returncode}): {result.stderr.strip()}")

    # ── Group 2: Smoke test ──────────────────────────────────────────

    def check_smoke_test(self) -> None:
        self.check("Smoke test: setup.py init --non-interactive")
        tmpdir = Path(tempfile.mkdtemp(prefix="agent-foundry-test-"))
        try:
            result = subprocess.run(
                [sys.executable, str(self.root / "tools" / "setup.py"),
                 "init", str(tmpdir), "--non-interactive"],
                capture_output=True, text=True, timeout=30,
            )
            if result.returncode != 0:
                self.error(f"Smoke test failed (rc={result.returncode}):\n{result.stderr}\n{result.stdout}")
                return

            claude_dir = tmpdir / ".claude"

            # VERSION
            ver_file = claude_dir / "VERSION"
            if not ver_file.exists():
                self.error("Smoke: .claude/VERSION not created")
            else:
                ver = ver_file.read_text().strip()
                if ver != "dev" and not re.match(r"^\d{4}\.\d{2}\.\d{2}(\.\d+)?$", ver):
                    self.error(f"Smoke: .claude/VERSION invalid: '{ver}'")

            # setup-manifest.json
            manifest_file = claude_dir / "setup-manifest.json"
            if not manifest_file.exists():
                self.error("Smoke: .claude/setup-manifest.json not created")
            else:
                try:
                    manifest = json.loads(manifest_file.read_text())
                except json.JSONDecodeError as e:
                    self.error(f"Smoke: setup-manifest.json invalid JSON: {e}")
                    manifest = None
                if manifest:
                    required_keys = {"version", "config_repo", "repo_url", "base_rules",
                                     "modular_rules", "hooks", "agents", "skills", "plugins"}
                    missing = required_keys - set(manifest.keys())
                    if missing:
                        self.error(f"Smoke: manifest missing keys: {', '.join(sorted(missing))}")

            # settings.json
            settings_file = claude_dir / "settings.json"
            if not settings_file.exists():
                self.error("Smoke: .claude/settings.json not created")
            else:
                try:
                    json.loads(settings_file.read_text())
                except json.JSONDecodeError as e:
                    self.error(f"Smoke: settings.json invalid JSON: {e}")

            # Rules — non-interactive with no manifest defaults to all base rules:
            # the Claude-only ones in .claude/rules/, the rest in AGENTS.md
            rules_dir = claude_dir / "rules"
            agents_md = tmpdir / "AGENTS.md"
            agents_text = agents_md.read_text() if agents_md.exists() else ""
            if not rules_dir.is_dir():
                self.error("Smoke: .claude/rules/ not created")
            if not agents_text:
                self.error("Smoke: AGENTS.md not created at project root")
            for rule in setup_module.BASE_RULES:
                if rule in setup_module.CLAUDE_ONLY_RULES:
                    if not (rules_dir / rule).exists():
                        self.error(f"Smoke: Claude-only rule not in .claude/rules/: {rule}")
                elif f"<!-- rule: {rule} -->" not in agents_text and f"foundry-{rule}" not in agents_text:
                    self.error(f"Smoke: base rule not in AGENTS.md: {rule}")

            # Commands
            commands_dir = claude_dir / "commands"
            if not commands_dir.is_dir():
                self.error("Smoke: .claude/commands/ not created")
            else:
                source_cmds = {f.name for f in (self.root / "cli" / "claude" / "commands").glob("*.md")}
                deployed_cmds = {f.name for f in commands_dir.glob("*.md")}
                missing_cmds = source_cmds - deployed_cmds
                if missing_cmds:
                    self.error(f"Smoke: commands not deployed: {', '.join(sorted(missing_cmds))}")

            # Claude Code skips AGENTS.md while a CLAUDE.md exists
            if (tmpdir / "CLAUDE.md").exists():
                self.error("Smoke: CLAUDE.md created — it would hide AGENTS.md from Claude Code")

        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)

    # ── Group 3: Tarball validation ──────────────────────────────────

    def check_tarball(self, tarball_path: Path) -> None:
        self.check(f"Tarball: {tarball_path.name}")
        if not tarball_path.exists():
            self.error(f"Tarball not found: {tarball_path}")
            return

        tmpdir = Path(tempfile.mkdtemp(prefix="agent-foundry-tarball-"))
        try:
            with tarfile.open(tarball_path, "r:gz") as tf:
                tf.extractall(tmpdir)

            # Find the extracted directory (should be agent-foundry-<version>/)
            extracted = list(tmpdir.iterdir())
            if len(extracted) != 1 or not extracted[0].is_dir():
                self.error("Tarball should contain exactly one top-level directory")
                return
            root = extracted[0]

            # Check expected contents
            expected = ["VERSION", "common/rules", "common/rule-library", "common/mcp",
                        "cli/claude/agents", "cli/claude/skills",
                        "cli/claude/hooks", "tools/setup.py"]
            for item in expected:
                path = root / item
                if not path.exists():
                    self.error(f"Tarball missing: {item}")

            # VERSION in tarball must be valid CalVer
            ver_file = root / "VERSION"
            if ver_file.exists():
                ver = ver_file.read_text().strip()
                if not re.match(r"^\d{4}\.\d{2}\.\d{2}(\.\d+)?$", ver):
                    self.error(f"Tarball VERSION doesn't match CalVer: '{ver}'")

            # Smoke test from tarball
            self.check("Tarball smoke test")
            project_dir = Path(tempfile.mkdtemp(prefix="agent-foundry-tarball-proj-"))
            try:
                result = subprocess.run(
                    [sys.executable, str(root / "tools" / "setup.py"),
                     "init", str(project_dir), "--non-interactive"],
                    capture_output=True, text=True, timeout=30,
                )
                if result.returncode != 0:
                    self.error(f"Tarball smoke test failed (rc={result.returncode}):\n{result.stderr}\n{result.stdout}")
                elif not (project_dir / ".claude" / "VERSION").exists():
                    self.error("Tarball smoke test: .claude/VERSION not created")
            finally:
                shutil.rmtree(project_dir, ignore_errors=True)

        except tarfile.TarError as e:
            self.error(f"Tarball extraction failed: {e}")
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)

    # ── Runner ───────────────────────────────────────────────────────

    def run_all(self, tarball: Path | None = None) -> bool:
        print("=== Static checks ===")
        self.check_json_files()
        self.check_markdown_rules()
        self.check_markdown_commands()
        self.check_markdown_agents()
        self.check_markdown_skills()
        self.check_registry_base_rules()
        self.check_block_size()
        self.check_registry_modular_rules()
        self.check_registry_hooks()
        self.check_registry_skills()
        self.check_registry_portability()
        self.check_review_process_reviewers()
        self.check_version()
        self.check_setup_parse()
        self.check_setup_version()

        print("\n=== Smoke test ===")
        self.check_smoke_test()

        if tarball:
            print("\n=== Tarball validation ===")
            self.check_tarball(tarball)

        # Summary
        print(f"\n{'=' * 40}")
        if self.errors:
            print(f"FAILED: {len(self.errors)} error(s), {(self.warnings and len(self.warnings)) or 0} warning(s)")
            for e in self.errors:
                print(f"  ERROR: {e}")
            for w in self.warnings:
                print(f"  WARN:  {w}")
            return False
        else:
            print(f"OK: {self.checks_run} checks passed, {len(self.warnings)} warning(s)")
            for w in self.warnings:
                print(f"  WARN:  {w}")
            return True


def main() -> None:
    tarball = None
    args = sys.argv[1:]
    if "--tarball" in args:
        idx = args.index("--tarball")
        if idx + 1 < len(args):
            tarball = Path(args[idx + 1]).resolve()
        else:
            print("Error: --tarball requires a path argument")
            sys.exit(1)

    v = Validator(REPO_ROOT)
    ok = v.run_all(tarball=tarball)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
