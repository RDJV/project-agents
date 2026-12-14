"""Tests for the scripts of the generate-project-agents skill.

Run from the repository root:  python -m unittest discover -s tests -v
Standard library only.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fixtures  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
PLUGIN = REPO / "project-agents"
SCRIPTS = PLUGIN / "skills" / "generate-project-agents" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import _paths  # noqa: E402
import scan_project  # noqa: E402


def run(script: str, *args) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)],
                          capture_output=True, text=True, encoding="utf-8")


def scan(root: Path) -> dict:
    with tempfile.TemporaryDirectory() as out_dir:
        out = Path(out_dir) / "scan.json"
        result = run("scan_project.py", root, "--out", out)
        assert result.returncode == 0, result.stdout + result.stderr
        return json.loads(out.read_text(encoding="utf-8"))


def manifest_check(root: Path) -> dict:
    result = run("manifest.py", "check", root)
    assert result.returncode == 0, result.stdout + result.stderr
    return json.loads(result.stdout)


def tree(root: Path) -> dict:
    """Every file under root with a hash of its bytes."""
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file()}


class TempProject(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name).resolve()

    def tearDown(self):
        self._tmp.cleanup()


class ExistingTeamWithoutManifest(TempProject):
    """A hand-built Dutch team of six agents and four skills, no manifest: the scenario from the field."""

    def setUp(self):
        super().setUp()
        fixtures.dutch_team(self.root)
        self.before = tree(self.root)
        self.project = scan(self.root)["projects"][0]
        self.claude = self.project["claude"]

    def test_team_state_is_unmanaged_in_scan_and_manifest_check(self):
        self.assertEqual(self.claude["team_state"], "unmanaged")
        check = manifest_check(self.root)
        self.assertEqual(check["team_state"], "unmanaged")
        self.assertFalse(check["has_manifest"])
        self.assertEqual(len(check["user_owned"]), 6)
        self.assertEqual(len(check["user_owned_skills"]), 4)

    def test_scan_and_manifest_check_write_nothing(self):
        manifest_check(self.root)
        run("scan_project.py", self.root, "--commands")
        self.assertEqual(tree(self.root), self.before)
        self.assertFalse((self.root / ".claude" / "generate-project-agents.json").exists())

    def test_language_is_dutch_with_high_confidence(self):
        language = self.claude["conventions"]["language"]
        self.assertEqual(language["detected"], "nl")
        self.assertEqual(language["confidence"], "high")

    def test_report_path_convention_is_found_with_its_source(self):
        patterns = {e["pattern"]: e for e in self.claude["conventions"]["report_paths"]}
        self.assertIn("docs/<agent-name>/YYYY-MM-DD-<onderwerp>.md", patterns)
        self.assertTrue(patterns["docs/<agent-name>/YYYY-MM-DD-<onderwerp>.md"]["source"].startswith("CLAUDE.md:"))

    def test_project_versioning_scheme_and_changelog_are_found(self):
        versioning = self.claude["conventions"]["versioning"]
        self.assertEqual(versioning["scheme"], "X.Y")
        self.assertEqual(versioning["changelogs"], [".claude/CHANGELOG.md"])
        self.assertEqual(versioning["generator_markers"], 0)
        self.assertEqual(len(versioning["version_lines"]), 6)

    def test_finding_id_prefixes_are_given_as_leads(self):
        ids = {h["id"] for h in self.claude["conventions"]["finding_id_hints"]}
        self.assertTrue({"R1", "T1", "S1", "E1"} <= ids, ids)

    def test_guarding_test_is_found(self):
        guards = {g["file"]: g for g in self.claude["guard_tests"]}
        self.assertIn("tests/agents.test.ts", guards)
        self.assertEqual(guards["tests/agents.test.ts"]["guards"], "agents")
        self.assertNotIn("tests/prijs.test.ts", guards)
        self.assertEqual(self.claude["guard_scripts"], ["check:agents"])

    def test_drizzle_migrations_are_found_through_the_config(self):
        self.assertEqual(self.project["migration_dirs"], ["drizzle"])
        migration = self.project["migrations"][0]
        self.assertEqual((migration["tool"], migration["files"], migration["config"]),
                         ("Drizzle Kit", 7, "drizzle.config.ts"))
        self.assertIn("Drizzle Kit", self.project["signals"]["migrations"])

    def test_skills_and_agents_are_reported_with_descriptions(self):
        skills = {s["name"]: s for s in self.claude["skill_details"]}
        self.assertEqual(set(skills), {"bouw", "retro", "release", "db"})
        self.assertIn("Verbetert de agents", skills["retro"]["description"])
        agents = {a["name"]: a for a in self.claude["agent_details"]}
        self.assertEqual(len(agents), 6)
        self.assertEqual(agents["planner"]["model"], "opus")
        self.assertFalse(any(a["generated"] for a in agents.values()))

    def test_scripts_missing_from_claude_md_are_listed(self):
        missing = self.project["package_scripts_not_in_claude_md"]
        self.assertIn("db:migrate", missing)
        self.assertIn("typecheck", missing)
        self.assertNotIn("test", missing)
        self.assertNotIn("lint", missing)

    def test_validator_does_not_hold_hand_built_agents_to_the_contract(self):
        result = run("validate_agents.py", self.root / ".claude" / "agents")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("0 error(s)", result.stdout)
        self.assertEqual(tree(self.root), self.before)

    def test_adopt_registers_the_team_and_changes_no_other_file(self):
        result = run("manifest.py", "adopt", self.root)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        after = tree(self.root)
        self.assertEqual(set(after) - set(self.before), {".claude/generate-project-agents.json"})
        self.assertEqual({k: v for k, v in after.items() if k in self.before}, self.before)
        check = manifest_check(self.root)
        self.assertEqual(check["team_state"], "adopted")
        self.assertEqual(len(check["adopted"]), 10)
        self.assertEqual(len(check["user_owned"]), 6)
        self.assertEqual(check["settings"]["team_mode"], "adopted")
        refused = run("manifest.py", "record", self.root, ".claude/agents/reviewer.md")
        self.assertEqual(refused.returncode, 1)
        self.assertIn("adopted", refused.stdout)

    def test_generated_agent_next_to_the_team_makes_it_mixed(self):
        fixtures.write(self.root, ".claude/agents/code-reviewer.md", fixtures.generated_agent())
        self.assertEqual(manifest_check(self.root)["team_state"], "mixed")


class Languages(unittest.TestCase):
    def test_english(self):
        text = ("This agent reviews the changes that are made in this project. You must read the conventions "
                "before you start, and you should not change files that are not part of your task. ") * 3
        self.assertEqual(scan_project.detect_language([text])["detected"], "en")
        self.assertEqual(scan_project.detect_language([text])["confidence"], "high")

    def test_german(self):
        text = ("Dieser Agent prüft die Änderungen und schreibt einen Bericht. Das ist nicht für den Code "
                "gedacht, und er wird nur nach einer Änderung mit dem Plan verglichen, wenn eine Datei fehlt. ") * 3
        self.assertEqual(scan_project.detect_language([text])["detected"], "de")

    def test_code_and_commands_do_not_count_as_prose(self):
        text = "```bash\nthe and with this that are not from when you your must should\n```\n" * 10
        self.assertEqual(scan_project.detect_language([text])["confidence"], "none")

    def test_too_little_text_gives_no_answer(self):
        self.assertIsNone(scan_project.detect_language(["Korte tekst van een agent."])["detected"])

    def test_two_languages_in_balance_give_low_confidence(self):
        dutch = "Het is een agent van het project en hij wordt niet voor de code gebruikt, maar ook voor de tests. "
        english = "This is the agent that you must use when the tests are not there, and you should read this. "
        self.assertEqual(scan_project.detect_language([(dutch + english) * 4])["confidence"], "low")


class ProjectOwnedVersioning(TempProject):
    def setUp(self):
        super().setUp()
        self.agent = fixtures.write(self.root, ".claude/agents/code-reviewer.md", fixtures.generated_agent())
        self.assertEqual(run("manifest.py", "record", self.root, ".claude/agents/*.md").returncode, 0)

    def change(self):
        self.agent.write_text(self.agent.read_text(encoding="utf-8").replace("built with Vite", "built with Vite 6"),
                              encoding="utf-8")

    def test_semver_is_the_default_and_demands_a_bump(self):
        self.change()
        result = run("manifest.py", "record", self.root, ".claude/agents/*.md")
        self.assertEqual(result.returncode, 1)
        self.assertIn("Bump it first", result.stdout)
        self.assertEqual(run("manifest.py", "bump", self.root, ".claude/agents/code-reviewer.md", "patch").returncode, 0)
        self.assertEqual(run("manifest.py", "record", self.root, ".claude/agents/*.md").returncode, 0)
        self.assertEqual(manifest_check(self.root)["agent_versions"], {"code-reviewer": "1.0.1"})

    def test_project_versioning_makes_the_bump_optional(self):
        result = run("manifest.py", "setting", self.root, "versioning=project", "changelog=.claude/CHANGELOG.md")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.change()
        result = run("manifest.py", "record", self.root, ".claude/agents/*.md")
        self.assertEqual(result.returncode, 0, result.stdout)
        check = manifest_check(self.root)
        self.assertEqual(check["unchanged"], [".claude/agents/code-reviewer.md"])
        self.assertEqual(check["settings"]["versioning"], "project")
        bump = run("manifest.py", "bump", self.root, ".claude/agents/code-reviewer.md", "minor")
        self.assertEqual(bump.returncode, 0)
        self.assertIn(".claude/CHANGELOG.md", bump.stdout)

    def test_bump_refuses_a_hand_built_agent(self):
        fixtures.dutch_team(self.root)
        result = run("manifest.py", "bump", self.root, ".claude/agents/reviewer.md")
        self.assertEqual(result.returncode, 1)
        self.assertIn("project's own scheme", result.stdout)

    def test_settings_are_validated(self):
        self.assertEqual(run("manifest.py", "setting", self.root, "versioning=calver").returncode, 2)
        self.assertEqual(run("manifest.py", "setting", self.root, "report_pattern=docs/<date>.md").returncode, 2)
        self.assertEqual(run("manifest.py", "setting", self.root, "language=Nederlands").returncode, 2)
        self.assertEqual(run("manifest.py", "setting", self.root, "language=nl").returncode, 0)
        self.assertEqual(run("manifest.py", "setting", self.root, "language=").returncode, 0)
        self.assertNotIn("language", manifest_check(self.root)["settings"])

    def test_validator_follows_the_project_report_pattern(self):
        agents = self.root / ".claude" / "agents"
        self.assertEqual(run("validate_agents.py", agents).returncode, 0)
        pattern = "report_pattern=docs/<agent>/<date>-<subject>.md"
        self.assertEqual(run("manifest.py", "setting", self.root, pattern).returncode, 0)
        result = run("validate_agents.py", agents)
        self.assertEqual(result.returncode, 1)
        self.assertIn("report_pattern", result.stdout)
        self.agent.write_text(fixtures.generated_agent(report_path="docs/code-reviewer/<date>-<subject>.md"),
                              encoding="utf-8")
        result = run("validate_agents.py", agents)
        self.assertEqual(result.returncode, 0, result.stdout)


class MigrationConfigs(TempProject):
    def migrations(self) -> dict:
        return {m["dir"]: m for m in scan(self.root)["projects"][0]["migrations"]}

    def test_prisma_counts_one_migration_per_folder(self):
        fixtures.write(self.root, "package.json", '{"name": "app", "devDependencies": {"prisma": "^5"}}')
        fixtures.write(self.root, "prisma/schema.prisma", "datasource db {}\n")
        for name in ("20240101_init", "20240202_orders"):
            fixtures.write(self.root, f"prisma/migrations/{name}/migration.sql", "SELECT 1;\n")
        fixtures.write(self.root, "prisma/migrations/migration_lock.toml", 'provider = "postgresql"\n')
        found = self.migrations()
        self.assertEqual((found["prisma/migrations"]["tool"], found["prisma/migrations"]["files"]), ("Prisma", 2))

    def test_knex_directory_comes_from_the_knexfile(self):
        fixtures.write(self.root, "package.json", '{"name": "app", "dependencies": {"knex": "^3"}}')
        fixtures.write(self.root, "knexfile.js", "module.exports = { migrations: { directory: './db/steps' } };\n")
        fixtures.write(self.root, "db/steps/001_init.js", "exports.up = () => {};\n")
        found = self.migrations()
        self.assertEqual((found["db/steps"]["tool"], found["db/steps"]["files"]), ("Knex", 1))

    def test_alembic_versions_come_from_alembic_ini(self):
        fixtures.write(self.root, "pyproject.toml", '[project]\nname = "app"\ndependencies = ["alembic"]\n')
        fixtures.write(self.root, "alembic.ini", "[alembic]\nscript_location = dbsteps\n")
        fixtures.write(self.root, "dbsteps/env.py", "")
        fixtures.write(self.root, "dbsteps/versions/a1_init.py", "")
        fixtures.write(self.root, "dbsteps/versions/b2_orders.py", "")
        found = self.migrations()
        self.assertEqual((found["dbsteps/versions"]["tool"], found["dbsteps/versions"]["files"]), ("Alembic", 2))

    def test_flyway_location_comes_from_flyway_conf(self):
        fixtures.write(self.root, "pom.xml", "<project><artifactId>app</artifactId></project>\n")
        fixtures.write(self.root, "flyway.conf", "flyway.locations=filesystem:sql/steps\n")
        fixtures.write(self.root, "sql/steps/V1__init.sql", "SELECT 1;\n")
        found = self.migrations()
        self.assertEqual((found["sql/steps"]["tool"], found["sql/steps"]["files"]), ("Flyway", 1))

    def test_conventional_directory_still_found_without_a_config(self):
        fixtures.write(self.root, "pom.xml", "<project><artifactId>app</artifactId></project>\n")
        fixtures.write(self.root, "src/main/resources/db/migration/V1__init.sql", "SELECT 1;\n")
        self.assertEqual(self.migrations()["src/main/resources/db/migration"]["tool"], "Flyway")


class ApplyEdits(TempProject):
    def setUp(self):
        super().setUp()
        self.agent = fixtures.write(self.root, ".claude/agents/reviewer.md",
                                    "Versie: reviewer 1.2\n\nDraai `npm run lint`.\nDraai `npm run test`.\n",
                                    newline="\r\n")
        fixtures.write(self.root, ".claude/CHANGELOG.md", "# Changelog\n")
        fixtures.write(self.root, ".claude/agents/oud.md", "oud\n")
        self.edits = self.root / "audit.edits.json"
        self.write_edits({
            "audit_report": "docs/team-audit/2026-12-14-team-audit.md",
            "edits": [
                {"id": "A1", "file": ".claude/agents/reviewer.md", "old": "npm run lint", "new": "pnpm lint"},
                {"id": "A2", "file": ".claude/agents/reviewer.md", "old": "npm run test", "new": "pnpm test"},
                {"id": "A3", "file": ".claude/agents/nieuw.md", "create": True, "new": "nieuw\n"},
                {"id": "A4", "file": ".claude/agents/oud.md", "delete": True},
            ],
            "follow_up": [
                {"for": ["A1", "A2"], "file": ".claude/agents/reviewer.md",
                 "old": "Versie: reviewer 1.2", "new": "Versie: reviewer 1.3"},
                {"for": ["A1", "A2"], "file": ".claude/CHANGELOG.md", "old": "# Changelog\n",
                 "new": "# Changelog\n\n- reviewer 1.3: A1, A2\n"},
            ],
        })

    def write_edits(self, data: dict):
        self.edits.write_text(json.dumps(data), encoding="utf-8")

    def test_dry_run_writes_nothing_and_shows_a_diff(self):
        before = tree(self.root)
        result = run("apply_edits.py", self.root, self.edits, "--dry-run")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("+Draai `pnpm lint`.", result.stdout)
        self.assertIn("A1: would apply", result.stdout)
        self.assertEqual(tree(self.root), before)

    def test_apply_by_finding_id(self):
        result = run("apply_edits.py", self.root, self.edits, "--ids", "A1")
        self.assertEqual(result.returncode, 0, result.stdout)
        raw = self.agent.read_bytes().decode("utf-8")
        self.assertIn("pnpm lint", raw)
        self.assertIn("npm run test", raw)
        self.assertIn("Versie: reviewer 1.3", raw)
        self.assertEqual(raw.count("\r\n"), raw.count("\n"), "CRLF line endings must be kept")
        self.assertTrue((self.root / ".claude/agents/oud.md").exists())
        self.assertFalse((self.root / ".claude/agents/nieuw.md").exists())
        self.assertIn("A2 was not applied", result.stdout)

    def test_apply_everything(self):
        result = run("apply_edits.py", self.root, self.edits)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("pnpm test", self.agent.read_text(encoding="utf-8"))
        self.assertEqual((self.root / ".claude/agents/nieuw.md").read_text(encoding="utf-8"), "nieuw\n")
        self.assertFalse((self.root / ".claude/agents/oud.md").exists())
        self.assertIn("reviewer 1.3: A1, A2", (self.root / ".claude/CHANGELOG.md").read_text(encoding="utf-8"))
        self.assertNotIn("warning", result.stdout)

    def test_appends_keep_their_order_and_follow_their_own_finding(self):
        self.write_edits({
            "edits": [
                {"id": "A1", "file": ".claude/agents/reviewer.md", "old": "npm run lint", "new": "pnpm lint"},
                {"id": "A2", "file": ".claude/agents/reviewer.md", "old": "npm run test", "new": "pnpm test"},
                {"id": "A3", "file": ".claude/agents/oud.md", "old": "oud", "new": "ouder"},
            ],
            "follow_up": [
                {"for": ["A1"], "file": ".claude/CHANGELOG.md", "append": True, "new": "- reviewer 1.3: lint"},
                {"for": ["A2"], "file": ".claude/CHANGELOG.md", "append": True, "new": "- reviewer 1.4: test"},
                {"for": ["A3"], "file": ".claude/CHANGELOG.md", "append": True, "new": "- oud 1.1: tekst"},
            ],
        })
        result = run("apply_edits.py", self.root, self.edits, "--ids", "A1,A3")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertNotIn("warning", result.stdout)
        self.assertEqual((self.root / ".claude/CHANGELOG.md").read_text(encoding="utf-8"),
                         "# Changelog\n- reviewer 1.3: lint\n- oud 1.1: tekst\n")
        self.write_edits({"edits": [{"id": "A1", "file": "bestaat-niet.md", "append": True, "new": "x"}]})
        self.assertEqual(run("apply_edits.py", self.root, self.edits).returncode, 1)

    def test_nothing_is_written_when_one_finding_fails(self):
        self.write_edits({"edits": [
            {"id": "A1", "file": ".claude/agents/reviewer.md", "old": "npm run lint", "new": "pnpm lint"},
            {"id": "A2", "file": ".claude/agents/reviewer.md", "old": "Draai", "new": "Start"},
        ]})
        before = tree(self.root)
        result = run("apply_edits.py", self.root, self.edits)
        self.assertEqual(result.returncode, 1)
        self.assertIn("occurs 2 times", result.stdout)
        self.assertEqual(tree(self.root), before)
        result = run("apply_edits.py", self.root, self.edits, "--skip-failed")
        self.assertEqual(result.returncode, 1)
        self.assertIn("pnpm lint", self.agent.read_text(encoding="utf-8"))

    def test_files_outside_the_root_and_unknown_ids_are_refused(self):
        self.write_edits({"edits": [{"id": "A1", "file": "../elders.md", "create": True, "new": "x"}]})
        result = run("apply_edits.py", self.root, self.edits)
        self.assertEqual(result.returncode, 1)
        self.assertIn("outside the project root", result.stdout)
        self.assertFalse((self.root.parent / "elders.md").exists())
        result = run("apply_edits.py", self.root, self.edits, "--ids", "A9")
        self.assertEqual(result.returncode, 1)
        self.assertIn("A9: not in the edits file", result.stdout)


class PathStyles(unittest.TestCase):
    def test_windows_accepts_git_bash_cygwin_and_wsl_paths(self):
        for given in ("/c/Users/me/project", "/cygdrive/c/Users/me/project", "/mnt/c/Users/me/project",
                      '"C:/Users/me/project"'):
            self.assertEqual(_paths.norm_text(given, windows=True), "C:/Users/me/project")
        self.assertEqual(_paths.norm_text("C:\\Users\\me", windows=True), "C:\\Users\\me")
        self.assertEqual(_paths.norm_text("/i", windows=True), "I:/")

    def test_windows_maps_tmp_to_the_system_temp_directory(self):
        mapped = _paths.norm_text("/tmp/scan.json", windows=True)
        self.assertTrue(mapped.endswith("/scan.json"))
        self.assertEqual(mapped[:-len("/scan.json")], tempfile.gettempdir().replace("\\", "/"))

    def test_posix_accepts_backslashes_in_a_relative_path(self):
        self.assertEqual(_paths.norm_text(".claude\\agents\\reviewer.md", windows=False), ".claude/agents/reviewer.md")
        self.assertEqual(_paths.norm_text("/home/me/project", windows=False), "/home/me/project")

    def test_commands_are_given_for_both_shells(self):
        commands = _paths.command_lines(REPO)
        self.assertIn("; ", commands["powershell_chain"])
        self.assertIn(" && ", commands["bash_chain"])
        self.assertNotIn("\\", commands["scan"])

    def test_scan_out_auto_prints_the_file_it_wrote(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixtures.dutch_team(Path(tmp))
            result = run("scan_project.py", tmp, "--out", "auto")
            self.assertEqual(result.returncode, 0, result.stderr)
            written = Path(result.stdout.splitlines()[0].split("Scan written to ")[1].split(" (")[0])
            self.assertTrue(written.is_file())
            self.assertIn("Team state: unmanaged (6 agents, 4 skills); language: nl", result.stdout)
            written.unlink()


class FeedbackDrafts(TempProject):
    """Feedback goes to a public issue tracker, so the check must catch what identifies the project."""

    SCRIPT = PLUGIN / "skills" / "feedback" / "scripts" / "feedback.py"
    CLEAN = """# Scanner misses a migration folder that only the tool config names

Kind: improvement
Plugin version: 1.5.0
Run: audit

## Context

A TypeScript and React app with a hand-built team of six agents, written in Dutch.

## What happened

The scan reported no migration folders although the project keeps seven migrations.

## Requested improvements

1. **Read the tool config.** Find the folder through the config file of the migration tool.

## Consent

The user read this text and approved posting it. Quotes from project files: none.
"""

    def feedback(self, *args) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(self.SCRIPT), *map(str, args)],
                              capture_output=True, text=True, encoding="utf-8")

    def draft(self, text: str) -> Path:
        path = self.root.parent / f"{self.root.name}-draft.md"
        path.write_text(text, encoding="utf-8")
        self.addCleanup(lambda: [p.unlink() for p in (path, path.with_name(path.stem + ".body.md")) if p.exists()])
        return path

    def test_new_draft_is_written_outside_the_project(self):
        fixtures.dutch_team(self.root)
        before = tree(self.root)
        result = self.feedback("new", "idea")
        self.assertEqual(result.returncode, 0, result.stderr)
        draft = Path(result.stdout.splitlines()[0].split("Draft: ")[1])
        self.addCleanup(draft.unlink)
        self.assertNotIn(self.root, draft.resolve().parents)
        self.assertIn("Kind: idea", draft.read_text(encoding="utf-8"))
        self.assertEqual(tree(self.root), before)
        unfilled = self.feedback("check", draft)
        self.assertEqual(unfilled.returncode, 1)
        self.assertIn("unfilled", unfilled.stdout)

    def test_clean_draft_passes(self):
        fixtures.dutch_team(self.root)
        result = self.feedback("check", self.draft(self.CLEAN), "--root", self.root)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("0 to fix", result.stdout)

    def test_project_name_path_email_and_secret_block_the_draft(self):
        fixtures.dutch_team(self.root)
        leaky = self.CLEAN.replace("A TypeScript and React app", "The kassa-app of Bakkerij Jansen") + (
            "\nSee C:/Users/piet/code/kassa/drizzle and mail piet@bakkerij.example.\n"
            "The token was api_key = abcd1234efgh5678.\nTicket WINKEL-412 has the details.\n")
        result = self.feedback("check", self.draft(leaky), "--root", self.root, "--name", "Jansen")
        self.assertEqual(result.returncode, 1)
        for needle in ("names 'kassa-app'", "names 'Jansen'", "absolute path", "e-mail address piet@bakkerij.example",
                       "secret or credential", "WINKEL-412 looks like a ticket key"):
            self.assertIn(needle, result.stdout)

    def test_link_points_at_the_plugin_repository_and_posts_nothing(self):
        result = self.feedback("link", self.draft(self.CLEAN))
        self.assertEqual(result.returncode, 0, result.stderr)
        repo = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["repository"]
        self.assertIn(f"Repository: {repo}", result.stdout)
        self.assertIn("Title: [feedback] Scanner misses a migration folder", result.stdout)
        self.assertIn(f"{repo}/issues/new?title=%5Bfeedback%5D", result.stdout)
        self.assertIn("gh issue create --repo RDJV/project-agents", result.stdout)

    def test_feedback_can_be_switched_off_per_project(self):
        self.assertEqual(run("manifest.py", "setting", self.root, "feedback=never").returncode, 0)
        self.assertEqual(manifest_check(self.root)["settings"]["feedback"], "never")
        self.assertEqual(run("manifest.py", "setting", self.root, "feedback=always").returncode, 2)


class PluginFiles(unittest.TestCase):
    def test_helper_agent_meets_the_contract_and_carries_the_plugin_version(self):
        helper = PLUGIN / "agents" / "agent-team-builder.md"
        result = run("validate_agents.py", helper)
        self.assertEqual(result.returncode, 0, result.stdout)
        version = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]
        self.assertIn(f"skill={version} -->", helper.read_text(encoding="utf-8"))
        self.assertEqual(run("manifest.py", "version").stdout.strip(), version)

    def test_skill_documents_the_existing_team_mode(self):
        skill = (PLUGIN / "skills" / "generate-project-agents" / "SKILL.md").read_text(encoding="utf-8")
        reference = (PLUGIN / "skills" / "generate-project-agents" / "references" / "existing-team.md")
        self.assertTrue(reference.is_file())
        for needle in ("unmanaged", "Audit only", "audit-only recipe", "apply_edits.py", "Open points are the user's"):
            self.assertIn(needle, skill)
        self.assertNotIn("{{", reference.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
