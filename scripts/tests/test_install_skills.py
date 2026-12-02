# Test specification for install-skills.
#
# The public seam is the install-skills command: exit code, stdout, stderr,
# and the symbolic links under --home. One behavior per test.

import importlib.machinery
import json
import os
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path

from support import install_scripts

TESTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS_DIR.parent))
import skill_source  # noqa: E402
REPO_ROOT = TESTS_DIR.parents[1]
SCRIPT = REPO_ROOT / "scripts" / "install-skills"
NAME = "install-skills"
DESTINATIONS = (".claude/skills", ".cursor/skills")
CHECK_NEXT = (
    "run without --check to install the links; "
    "conflicting entries must be removed by hand."
)


def run_build(root: Path, home: Path, *extra: str) -> subprocess.CompletedProcess:
    """Run install-skills. The fixtures are Japanese editions, so --lang ja is
    passed unless the test passes its own --lang."""
    lang = [] if "--lang" in extra else ["--lang", "ja"]
    return subprocess.run(
        [sys.executable, str(install_scripts(root) / NAME), "--home", str(home),
         *lang, *extra],
        capture_output=True, text=True,
    )


EDITION_ONLY = [{"path": "skills.{lang}"}]


def write_sources(root: Path, sources: list) -> None:
    (root / "skill-sources.json").write_text(json.dumps(sources), encoding="utf-8")


def make_dirs() -> tuple[Path, Path]:
    """A fixture repository whose only source is its own skills.<lang>."""
    root = Path(tempfile.mkdtemp(prefix="install-skills-test-")).resolve()
    home = Path(tempfile.mkdtemp(prefix="install-skills-home-")).resolve()
    write_sources(root, EDITION_ONLY)
    return root, home


def write_skill(root: Path, name: str, description: str = "A skill.", lang: str = "ja") -> None:
    skill = root / f"skills.{lang}" / name
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text(
        f"---\nname: {name}\ndescription: {description}\n---\n\nbody\n",
        encoding="utf-8",
    )
    (skill / "notes.md").write_text("aux\n", encoding="utf-8")


def link_paths(names: list[str], destinations: tuple[str, ...] = DESTINATIONS) -> list[str]:
    paths = []
    for name in names:
        for dest in destinations:
            paths.append(f"{dest}/{name}")
    return paths


def install_report(home: Path, names: list[str], destinations: tuple[str, ...] = DESTINATIONS,
                   sources: str = "skills.ja") -> str:
    paths = link_paths(names, destinations)
    summary = f"installed {len(names)} skills from {sources} under {home}"
    return summary + "\n" + "".join(f"{path}\n" for path in paths)


def check_report(home: Path, names: list[str], destinations: tuple[str, ...] = DESTINATIONS) -> str:
    paths = link_paths(names, destinations)
    summary = (
        f"checked {len(paths)} links from skills.ja under {home}; "
        "all match; wrote nothing"
    )
    return summary + "\n" + "".join(f"{path}\n" for path in paths)


class FreshInstallTest(unittest.TestCase):
    def test_links_every_skill_at_both_destinations(self):
        root, home = make_dirs()
        self.addCleanup(shutil.rmtree, root, True)
        self.addCleanup(shutil.rmtree, home, True)
        write_skill(root, "alpha")
        write_skill(root, "beta")

        result = run_build(root, home)

        self.assertEqual(result.returncode, 0, msg=result.stderr)
        self.assertEqual(result.stdout, install_report(home, ["alpha", "beta"]))
        self.assertEqual(result.stderr, "")
        for name in ("alpha", "beta"):
            target = root / "skills.ja" / name
            for dest in DESTINATIONS:
                link = home / dest / name
                self.assertTrue(link.is_symlink(), msg=f"{dest}/{name} is not a symlink")
                self.assertEqual(link.readlink(), target)
                self.assertEqual((link / "notes.md").read_text(encoding="utf-8"), "aux\n")

    def test_relative_script_path_still_links_with_an_absolute_target(self):
        root, home = make_dirs()
        self.addCleanup(shutil.rmtree, root, True)
        self.addCleanup(shutil.rmtree, home, True)
        write_skill(root, "alpha")
        install_scripts(root)

        result = subprocess.run(
            [sys.executable, "scripts/install-skills", "--home", str(home), "--lang", "ja"],
            cwd=root,
            capture_output=True,
            text=True,
        )

        link = home / ".claude" / "skills" / "alpha"
        self.assertEqual(result.returncode, 0, msg=result.stderr)
        self.assertTrue(link.readlink().is_absolute(), msg=link.readlink())
        self.assertEqual((link / "notes.md").read_text(encoding="utf-8"), "aux\n")


def home_entries(home: Path) -> dict:
    entries = {}
    for path in sorted(home.rglob("*")):
        rel = path.relative_to(home).as_posix()
        if path.is_symlink():
            entries[rel] = ("symlink", path.readlink())
        elif path.is_dir():
            entries[rel] = ("dir",)
        else:
            entries[rel] = ("file", path.read_bytes())
    return entries


class IdempotencyTest(unittest.TestCase):
    def test_second_run_creates_repairs_and_removes_nothing(self):
        root, home = make_dirs()
        self.addCleanup(shutil.rmtree, root, True)
        self.addCleanup(shutil.rmtree, home, True)
        write_skill(root, "alpha")
        self.assertEqual(run_build(root, home).returncode, 0)
        before = home_entries(home)

        result = run_build(root, home)

        self.assertEqual(result.returncode, 0, msg=result.stderr)
        self.assertEqual(result.stdout, install_report(home, ["alpha"]))
        self.assertEqual(result.stderr, "")
        self.assertNotIn("removed:", result.stdout)
        self.assertEqual(home_entries(home), before)


class CheckModeTest(unittest.TestCase):
    def test_check_passes_on_installed_state_and_writes_nothing(self):
        root, home = make_dirs()
        self.addCleanup(shutil.rmtree, root, True)
        self.addCleanup(shutil.rmtree, home, True)
        write_skill(root, "alpha")
        self.assertEqual(run_build(root, home).returncode, 0)
        before = home_entries(home)

        result = run_build(root, home, "--check")

        self.assertEqual(result.returncode, 0, msg=result.stderr)
        self.assertEqual(result.stdout, check_report(home, ["alpha"]))
        self.assertEqual(result.stderr, "")
        self.assertEqual(home_entries(home), before)

    def test_check_names_a_missing_link(self):
        root, home = make_dirs()
        self.addCleanup(shutil.rmtree, root, True)
        self.addCleanup(shutil.rmtree, home, True)
        write_skill(root, "alpha")
        self.assertEqual(run_build(root, home).returncode, 0)
        (home / ".claude" / "skills" / "alpha").unlink()
        before = home_entries(home)

        result = run_build(root, home, "--check")

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertEqual(
            result.stderr,
            "links do not match skills.ja. --check changes nothing.\n"
            "missing: .claude/skills/alpha\n"
            "run without --check to install the links; "
            "conflicting entries must be removed by hand.\n",
        )
        self.assertEqual(home_entries(home), before)

    def test_check_names_a_wrong_target(self):
        root, home = make_dirs()
        self.addCleanup(shutil.rmtree, root, True)
        self.addCleanup(shutil.rmtree, home, True)
        write_skill(root, "alpha")
        write_skill(root, "beta")
        self.assertEqual(run_build(root, home).returncode, 0)
        wrong = home / ".cursor" / "skills" / "alpha"
        wrong.unlink()
        wrong.symlink_to(root / "skills.ja" / "beta")
        before = home_entries(home)

        result = run_build(root, home, "--check")

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertEqual(
            result.stderr,
            "links do not match skills.ja. --check changes nothing.\n"
            "differs: .cursor/skills/alpha\n"
            "run without --check to install the links; "
            "conflicting entries must be removed by hand.\n",
        )
        self.assertEqual(home_entries(home), before)

    def test_check_names_a_stale_link(self):
        root, home = make_dirs()
        self.addCleanup(shutil.rmtree, root, True)
        self.addCleanup(shutil.rmtree, home, True)
        write_skill(root, "alpha")
        write_skill(root, "beta")
        self.assertEqual(run_build(root, home).returncode, 0)
        shutil.rmtree(root / "skills.ja" / "beta")
        before = home_entries(home)

        result = run_build(root, home, "--check")

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertEqual(
            result.stderr,
            "links do not match skills.ja. --check changes nothing.\n"
            "stale: .claude/skills/beta\n"
            "stale: .cursor/skills/beta\n"
            "run without --check to install the links; "
            "conflicting entries must be removed by hand.\n",
        )
        self.assertEqual(home_entries(home), before)

    def test_check_names_a_conflicting_directory(self):
        root, home = make_dirs()
        self.addCleanup(shutil.rmtree, root, True)
        self.addCleanup(shutil.rmtree, home, True)
        write_skill(root, "alpha")
        self.assertEqual(run_build(root, home).returncode, 0)
        link = home / ".claude" / "skills" / "alpha"
        link.unlink()
        link.mkdir()
        (link / "owned.txt").write_text("keep\n", encoding="utf-8")
        before = home_entries(home)

        result = run_build(root, home, "--check")

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertEqual(
            result.stderr,
            "links do not match skills.ja. --check changes nothing.\n"
            "conflict: .claude/skills/alpha\n"
            "run without --check to install the links; "
            "conflicting entries must be removed by hand.\n",
        )
        self.assertEqual(home_entries(home), before)

    def test_check_names_a_missing_destination_directory_once(self):
        root, home = make_dirs()
        self.addCleanup(shutil.rmtree, root, True)
        self.addCleanup(shutil.rmtree, home, True)
        write_skill(root, "alpha")
        write_skill(root, "beta")
        before = home_entries(home)

        result = run_build(root, home, "--check")

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertEqual(
            result.stderr,
            "links do not match skills.ja. --check changes nothing.\n"
            "missing: .claude/skills\n"
            "missing: .cursor/skills\n"
            "run without --check to install the links; "
            "conflicting entries must be removed by hand.\n",
        )
        self.assertNotIn("alpha", result.stderr)
        self.assertNotIn("beta", result.stderr)
        self.assertEqual(home_entries(home), before)

    def test_check_names_a_foreign_symlink_as_a_conflict(self):
        root, home = make_dirs()
        outside = Path(tempfile.mkdtemp(prefix="install-skills-outside-"))
        self.addCleanup(shutil.rmtree, root, True)
        self.addCleanup(shutil.rmtree, home, True)
        self.addCleanup(shutil.rmtree, outside, True)
        write_skill(root, "alpha")
        (home / ".claude" / "skills").mkdir(parents=True)
        (home / ".cursor" / "skills").mkdir(parents=True)
        (home / ".claude" / "skills" / "alpha").symlink_to(outside)
        (home / ".cursor" / "skills" / "alpha").symlink_to(root / "skills.ja" / "alpha")
        before = home_entries(home)

        result = run_build(root, home, "--check")

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertEqual(
            result.stderr,
            "links do not match skills.ja. --check changes nothing.\n"
            "conflict: .claude/skills/alpha\n"
            "run without --check to install the links; "
            "conflicting entries must be removed by hand.\n",
        )
        self.assertEqual(home_entries(home), before)


class InvalidInputTest(unittest.TestCase):
    def test_missing_skills_dir(self):
        root, home = make_dirs()
        self.addCleanup(shutil.rmtree, root, True)
        self.addCleanup(shutil.rmtree, home, True)
        before = home_entries(home)

        result = run_build(root, home)

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertEqual(result.stderr, "skills.ja: missing skills.ja. create skills.ja\n")
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(home_entries(home), before)

    def test_missing_skill_md(self):
        root, home = make_dirs()
        self.addCleanup(shutil.rmtree, root, True)
        self.addCleanup(shutil.rmtree, home, True)
        (root / "skills.ja" / "alpha").mkdir(parents=True)
        before = home_entries(home)

        result = run_build(root, home)

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertEqual(result.stderr, "alpha: missing SKILL.md. create SKILL.md\n")
        self.assertEqual(home_entries(home), before)

    def test_missing_description(self):
        root, home = make_dirs()
        self.addCleanup(shutil.rmtree, root, True)
        self.addCleanup(shutil.rmtree, home, True)
        skill = root / "skills.ja" / "alpha"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text("---\nname: alpha\n---\n\nbody\n", encoding="utf-8")
        before = home_entries(home)

        result = run_build(root, home)

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertEqual(
            result.stderr,
            "alpha: missing description. add a non-empty description\n",
        )
        self.assertEqual(home_entries(home), before)

    def test_empty_description(self):
        root, home = make_dirs()
        self.addCleanup(shutil.rmtree, root, True)
        self.addCleanup(shutil.rmtree, home, True)
        skill = root / "skills.ja" / "alpha"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text(
            "---\nname: alpha\ndescription:\n---\n\nbody\n",
            encoding="utf-8",
        )
        before = home_entries(home)

        result = run_build(root, home)

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertEqual(
            result.stderr,
            "alpha: description is empty. set description to a non-empty string\n",
        )
        self.assertEqual(home_entries(home), before)

    def test_name_does_not_match_directory(self):
        root, home = make_dirs()
        self.addCleanup(shutil.rmtree, root, True)
        self.addCleanup(shutil.rmtree, home, True)
        skill = root / "skills.ja" / "alpha"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text(
            "---\nname: other\ndescription: A skill.\n---\n\nbody\n",
            encoding="utf-8",
        )
        before = home_entries(home)

        result = run_build(root, home)

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertEqual(
            result.stderr,
            'alpha: name "other" does not match the directory. set name to alpha\n',
        )
        self.assertEqual(home_entries(home), before)

    def test_synced_name_is_reserved(self):
        root, home = make_dirs()
        self.addCleanup(shutil.rmtree, root, True)
        self.addCleanup(shutil.rmtree, home, True)
        write_skill(root, "synced")
        before = home_entries(home)

        result = run_build(root, home)

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertEqual(
            result.stderr,
            'synced: name "synced" is reserved. rename the skill\n',
        )
        self.assertEqual(home_entries(home), before)

    def test_synced_name_is_reserved_regardless_of_case(self):
        root, home = make_dirs()
        self.addCleanup(shutil.rmtree, root, True)
        self.addCleanup(shutil.rmtree, home, True)
        skill = root / "skills.ja" / "Synced"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text(
            "---\nname: Synced\ndescription: A skill.\n---\n\nbody\n",
            encoding="utf-8",
        )
        before = home_entries(home)

        result = run_build(root, home)

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertEqual(
            result.stderr,
            'Synced: name "Synced" is reserved. rename the skill\n',
        )
        self.assertEqual(home_entries(home), before)

    def test_missing_name(self):
        root, home = make_dirs()
        self.addCleanup(shutil.rmtree, root, True)
        self.addCleanup(shutil.rmtree, home, True)
        skill = root / "skills.ja" / "alpha"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text(
            "---\ndescription: A skill.\n---\n\nbody\n",
            encoding="utf-8",
        )
        before = home_entries(home)

        result = run_build(root, home)

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertEqual(result.stderr, "alpha: missing name. add a non-empty name\n")
        self.assertEqual(home_entries(home), before)

    def test_empty_name(self):
        root, home = make_dirs()
        self.addCleanup(shutil.rmtree, root, True)
        self.addCleanup(shutil.rmtree, home, True)
        skill = root / "skills.ja" / "alpha"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text(
            "---\nname:\ndescription: A skill.\n---\n\nbody\n",
            encoding="utf-8",
        )
        before = home_entries(home)

        result = run_build(root, home)

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertEqual(result.stderr, "alpha: name is empty. set name to alpha\n")
        self.assertEqual(home_entries(home), before)

    def test_frontmatter_line_without_a_colon(self):
        root, home = make_dirs()
        self.addCleanup(shutil.rmtree, root, True)
        self.addCleanup(shutil.rmtree, home, True)
        skill = root / "skills.ja" / "alpha"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text(
            "---\nname: alpha\nbroken line\ndescription: A skill.\n---\n\nbody\n",
            encoding="utf-8",
        )
        before = home_entries(home)

        result = run_build(root, home)

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertEqual(
            result.stderr,
            "alpha: SKILL.md line 3 has no colon. write it as key: value\n",
        )
        self.assertEqual(home_entries(home), before)

    def test_frontmatter_without_a_closing_marker(self):
        root, home = make_dirs()
        self.addCleanup(shutil.rmtree, root, True)
        self.addCleanup(shutil.rmtree, home, True)
        skill = root / "skills.ja" / "alpha"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text(
            "---\nname: alpha\ndescription: A skill.\n",
            encoding="utf-8",
        )
        before = home_entries(home)

        result = run_build(root, home)

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertEqual(
            result.stderr,
            "alpha: SKILL.md frontmatter has no closing ---. "
            "add --- after the frontmatter\n",
        )
        self.assertEqual(home_entries(home), before)

    def test_frontmatter_with_a_duplicate_key(self):
        root, home = make_dirs()
        self.addCleanup(shutil.rmtree, root, True)
        self.addCleanup(shutil.rmtree, home, True)
        skill = root / "skills.ja" / "alpha"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text(
            "---\nname: alpha\ndescription: A skill.\ndescription: Another.\n---\n\nbody\n",
            encoding="utf-8",
        )
        before = home_entries(home)

        result = run_build(root, home)

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertEqual(
            result.stderr,
            'alpha: duplicate key "description" in SKILL.md. keep one description line\n',
        )
        self.assertEqual(home_entries(home), before)

    def test_valid_sibling_changes_nothing(self):
        root, home = make_dirs()
        self.addCleanup(shutil.rmtree, root, True)
        self.addCleanup(shutil.rmtree, home, True)
        write_skill(root, "alpha")
        (root / "skills.ja" / "beta").mkdir(parents=True)
        stale_dir = home / ".claude" / "skills"
        stale_dir.mkdir(parents=True)
        (stale_dir / "gamma").symlink_to(root / "skills.ja" / "gamma")
        before = home_entries(home)

        result = run_build(root, home)

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertEqual(result.stderr, "beta: missing SKILL.md. create SKILL.md\n")
        self.assertEqual(home_entries(home), before)


class SimpleFrontmatterTest(unittest.TestCase):
    def install(self, frontmatter: str):
        root, home = make_dirs()
        self.addCleanup(shutil.rmtree, root, True)
        self.addCleanup(shutil.rmtree, home, True)
        skill = root / "skills.ja" / "alpha"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text(f"---\n{frontmatter}---\n\nbody\n", encoding="utf-8")
        result = run_build(root, home)
        self.assertEqual(result.returncode, 0, msg=result.stderr)
        self.assertEqual(result.stdout, install_report(home, ["alpha"]))

    def test_a_blank_frontmatter_line_is_skipped(self):
        self.install("name: alpha\n\ndescription: A skill.\n")

    def test_a_value_may_contain_a_colon(self):
        frontmatter = "name: alpha\ndescription: Use when: a, b.\n"
        parsed = skill_source.parse_skill_md(f"---\n{frontmatter}---\n\nbody\n", "alpha")
        self.assertEqual(parsed.description, "Use when: a, b.")
        self.install(frontmatter)


class ExtraFrontmatterTest(unittest.TestCase):
    def test_other_frontmatter_keys_are_installed(self):
        root, home = make_dirs()
        self.addCleanup(shutil.rmtree, root, True)
        self.addCleanup(shutil.rmtree, home, True)
        skill = root / "skills.ja" / "alpha"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text(
            "---\nname: alpha\ndescription: A skill.\n"
            "disable-model-invocation: true\n---\n\nbody\n",
            encoding="utf-8",
        )

        result = run_build(root, home)

        self.assertEqual(result.returncode, 0, msg=result.stderr)
        self.assertEqual(result.stdout, install_report(home, ["alpha"]))
        self.assertEqual(
            (home / ".claude" / "skills" / "alpha").readlink(),
            root / "skills.ja" / "alpha",
        )


class UnownedEntriesTest(unittest.TestCase):
    def setUp(self):
        self.root, self.home = make_dirs()
        self.outside = Path(tempfile.mkdtemp(prefix="install-skills-outside-"))
        self.addCleanup(shutil.rmtree, self.root, True)
        self.addCleanup(shutil.rmtree, self.home, True)
        self.addCleanup(shutil.rmtree, self.outside, True)
        write_skill(self.root, "alpha")
        claude = self.home / ".claude" / "skills"
        cursor = self.home / ".cursor" / "skills"
        claude.mkdir(parents=True)
        cursor.mkdir(parents=True)
        synced = claude / "synced"
        synced.mkdir()
        (synced / "kept.md").write_text("synced\n", encoding="utf-8")
        (claude / "other").symlink_to(self.outside)
        (cursor / "notes.txt").write_text("file\n", encoding="utf-8")

    def unowned(self) -> dict:
        keep = {
            ".claude/skills/synced",
            ".claude/skills/synced/kept.md",
            ".claude/skills/other",
            ".cursor/skills/notes.txt",
        }
        return {key: value for key, value in home_entries(self.home).items() if key in keep}

    def test_successful_run_leaves_unowned_entries_unchanged(self):
        before = self.unowned()
        result = run_build(self.root, self.home)
        self.assertEqual(result.returncode, 0, msg=result.stderr)
        self.assertEqual(self.unowned(), before)
        self.assertEqual(
            (self.home / ".claude" / "skills" / "alpha").readlink(),
            self.root / "skills.ja" / "alpha",
        )

    def test_failed_run_leaves_unowned_entries_unchanged(self):
        (self.root / "skills.ja" / "beta").mkdir()
        before = home_entries(self.home)
        result = run_build(self.root, self.home)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(home_entries(self.home), before)


# Pinned on purpose (ADR-0002, "ピンを上げる手順"): moving the upstream pin or
# adding an own skill must fail here, so the change is reviewed by hand. The
# names are literal, not read from plugin.json, so a broken manifest or
# skill-sources.json cannot make expectation and result agree by accident.
OWN_SKILLS = ["claude-dispatch", "git", "operator-ux", "performance", "ui-ux"]
UPSTREAM_SKILLS = [
    "ask-matt", "code-review", "codebase-design", "diagnosing-bugs", "domain-modeling",
    "grill-me", "grill-with-docs", "grilling", "handoff", "implement", "implement-spec",
    "improve-codebase-architecture", "pr", "prototype", "research", "retro",
    "setup-matt-pocock-skills", "tdd", "teach", "to-questionnaire", "to-spec",
    "to-tickets", "triage", "wait-what", "wayfinder", "wizard", "writing-for-agents",
]
PINNED_SKILL_COUNT = 32
assert len(OWN_SKILLS) + len(UPSTREAM_SKILLS) == PINNED_SKILL_COUNT


def real_supply(lang: str) -> dict[str, Path]:
    """Skill name -> directory, resolved by install-skills itself from the
    repository's skill-sources.json."""
    loader = importlib.machinery.SourceFileLoader("install_skills_real", str(SCRIPT))
    module = types.ModuleType(loader.name)
    loader.exec_module(module)
    sources = module.read_sources(REPO_ROOT, lang)
    assert not isinstance(sources, str), sources
    skills, errors = module.supplied_skills(sources)
    assert not errors, errors
    return {skill.name: skill for skill in skills}


def real_source_labels(lang: str) -> str:
    return f"skills.{lang}, vendor/mattpocock-skills"


class RealSkillsTest(unittest.TestCase):
    def test_real_skills_are_the_pinned_own_and_upstream_names(self):
        for lang in ("ja", "en"):
            with self.subTest(lang=lang):
                self.assertEqual(sorted(real_supply(lang)), sorted(OWN_SKILLS + UPSTREAM_SKILLS))

    def test_real_skills_link_into_a_temporary_home(self):
        for lang in ("ja", "en"):
            with self.subTest(lang=lang):
                home = Path(tempfile.mkdtemp(prefix="install-skills-home-")).resolve()
                self.addCleanup(shutil.rmtree, home, True)
                supply = real_supply(lang)
                names = sorted(supply)

                result = run_build(REPO_ROOT, home, "--lang", lang)

                self.assertEqual(result.returncode, 0, msg=result.stderr)
                self.assertEqual(
                    result.stdout,
                    install_report(home, names, sources=real_source_labels(lang)),
                )
                self.assertEqual(result.stderr, "")
                for name in names:
                    for dest in DESTINATIONS:
                        link = home / dest / name
                        self.assertTrue(link.is_symlink(), msg=f"{dest}/{name}")
                        self.assertEqual(link.readlink(), supply[name])
                        self.assertTrue((link / "SKILL.md").is_file(), msg=name)

    def test_installs_from_the_repository_containing_the_script_regardless_of_cwd(self):
        home = Path(tempfile.mkdtemp(prefix="install-skills-home-")).resolve()
        elsewhere = Path(tempfile.mkdtemp(prefix="install-skills-cwd-"))
        self.addCleanup(shutil.rmtree, home, True)
        self.addCleanup(shutil.rmtree, elsewhere, True)
        supply = real_supply("ja")
        names = sorted(supply)

        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--home", str(home), "--lang", "ja"],
            cwd=elsewhere,
            capture_output=True, text=True,
        )

        self.assertEqual(result.returncode, 0, msg=result.stderr)
        self.assertEqual(
            result.stdout,
            install_report(home, names, sources=real_source_labels("ja")),
        )
        self.assertEqual(result.stderr, "")
        for name in names:
            for dest in DESTINATIONS:
                link = home / dest / name
                self.assertEqual(link.readlink(), supply[name].resolve())


class NormalRunTest(unittest.TestCase):
    def test_removes_stale_links(self):
        root, home = make_dirs()
        self.addCleanup(shutil.rmtree, root, True)
        self.addCleanup(shutil.rmtree, home, True)
        write_skill(root, "alpha")
        write_skill(root, "beta")
        self.assertEqual(run_build(root, home).returncode, 0)
        shutil.rmtree(root / "skills.ja" / "beta")

        result = run_build(root, home)

        self.assertEqual(result.returncode, 0, msg=result.stderr)
        self.assertEqual(
            result.stdout,
            install_report(home, ["alpha"])
            + "removed: .claude/skills/beta\n"
            + "removed: .cursor/skills/beta\n",
        )
        self.assertEqual(result.stderr, "")
        self.assertFalse(os.path.lexists(home / ".claude" / "skills" / "beta"))
        self.assertFalse(os.path.lexists(home / ".cursor" / "skills" / "beta"))
        alpha = root / "skills.ja" / "alpha"
        self.assertEqual((home / ".claude" / "skills" / "alpha").readlink(), alpha)
        self.assertEqual((home / ".cursor" / "skills" / "alpha").readlink(), alpha)

    def test_repairs_links_broken_by_moving_the_repository(self):
        root, home = make_dirs()
        self.addCleanup(shutil.rmtree, home, True)
        write_skill(root, "alpha")
        self.assertEqual(run_build(root, home).returncode, 0)
        moved = root.parent / f"{root.name}-moved"
        shutil.move(root, moved)
        self.addCleanup(shutil.rmtree, moved, True)
        old = root / "skills.ja" / "alpha"
        self.assertEqual((home / ".claude" / "skills" / "alpha").readlink(), old)

        result = run_build(moved, home)

        target = moved / "skills.ja" / "alpha"
        self.assertEqual(result.returncode, 0, msg=result.stderr)
        self.assertEqual(result.stdout, install_report(home, ["alpha"]))
        self.assertEqual(result.stderr, "")
        self.assertEqual((home / ".claude" / "skills" / "alpha").readlink(), target)
        self.assertEqual((home / ".cursor" / "skills" / "alpha").readlink(), target)
        self.assertEqual((home / ".claude" / "skills" / "alpha" / "notes.md").read_text(encoding="utf-8"), "aux\n")

    def test_removes_stale_links_that_still_point_at_the_old_repository(self):
        root, home = make_dirs()
        self.addCleanup(shutil.rmtree, home, True)
        write_skill(root, "alpha")
        write_skill(root, "beta")
        self.assertEqual(run_build(root, home).returncode, 0)
        moved = root.parent / f"{root.name}-moved"
        shutil.move(root, moved)
        self.addCleanup(shutil.rmtree, moved, True)
        shutil.rmtree(moved / "skills.ja" / "beta")

        result = run_build(moved, home)

        target = moved / "skills.ja" / "alpha"
        self.assertEqual(result.returncode, 0, msg=result.stderr)
        self.assertEqual(
            result.stdout,
            install_report(home, ["alpha"])
            + "removed: .claude/skills/beta\n"
            + "removed: .cursor/skills/beta\n",
        )
        self.assertEqual((home / ".claude" / "skills" / "alpha").readlink(), target)
        self.assertFalse(os.path.lexists(home / ".claude" / "skills" / "beta"))
        self.assertFalse(os.path.lexists(home / ".cursor" / "skills" / "beta"))

    def test_conflict_blocks_the_run_and_changes_nothing(self):
        root, home = make_dirs()
        self.addCleanup(shutil.rmtree, root, True)
        self.addCleanup(shutil.rmtree, home, True)
        write_skill(root, "alpha")
        write_skill(root, "beta")
        write_skill(root, "gamma")
        self.assertEqual(run_build(root, home).returncode, 0)
        shutil.rmtree(root / "skills.ja" / "gamma")
        wrong = home / ".cursor" / "skills" / "alpha"
        wrong.unlink()
        wrong.symlink_to(root / "skills.ja" / "beta")
        blocked = home / ".claude" / "skills" / "alpha"
        blocked.unlink()
        blocked.mkdir()
        (blocked / "owned.txt").write_text("keep\n", encoding="utf-8")
        before = home_entries(home)

        result = run_build(root, home)

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertEqual(
            result.stderr,
            "alpha: conflict at .claude/skills/alpha. "
            "remove the conflicting entry by hand\n",
        )
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(home_entries(home), before)

    def test_foreign_symlink_is_a_conflict_and_changes_nothing(self):
        root, home = make_dirs()
        outside = Path(tempfile.mkdtemp(prefix="install-skills-outside-"))
        self.addCleanup(shutil.rmtree, root, True)
        self.addCleanup(shutil.rmtree, home, True)
        self.addCleanup(shutil.rmtree, outside, True)
        write_skill(root, "alpha")
        write_skill(root, "beta")
        (home / ".claude" / "skills").mkdir(parents=True)
        (home / ".claude" / "skills" / "alpha").symlink_to(outside)
        before = home_entries(home)

        result = run_build(root, home)

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertEqual(
            result.stderr,
            "alpha: conflict at .claude/skills/alpha. "
            "remove the conflicting entry by hand\n",
        )
        self.assertEqual(home_entries(home), before)


class LangTest(unittest.TestCase):
    """--lang picks the edition skills.<lang>; the default is en."""

    def setUp(self):
        self.root, self.home = make_dirs()
        self.addCleanup(shutil.rmtree, self.root, True)
        self.addCleanup(shutil.rmtree, self.home, True)
        write_skill(self.root, "alpha")
        write_skill(self.root, "beta")
        write_skill(self.root, "alpha", lang="en")

    def test_default_links_the_english_edition(self):
        result = subprocess.run(
            [sys.executable, str(install_scripts(self.root) / NAME), "--home", str(self.home)],
            capture_output=True, text=True,
        )

        self.assertEqual(result.returncode, 0, msg=result.stderr)
        self.assertEqual(
            result.stdout,
            install_report(self.home, ["alpha"]).replace("skills.ja", "skills.en"),
        )
        for dest in DESTINATIONS:
            self.assertEqual(
                (self.home / dest / "alpha").readlink(), self.root / "skills.en" / "alpha")
            self.assertFalse((self.home / dest / "beta").exists())

    def test_a_link_to_the_other_edition_is_repaired_and_checked_as_differs(self):
        self.assertEqual(run_build(self.root, self.home).returncode, 0)

        check = run_build(self.root, self.home, "--lang", "en", "--check")
        self.assertEqual(check.returncode, 1)
        self.assertEqual(
            check.stderr,
            "links do not match skills.en. --check changes nothing.\n"
            "differs: .claude/skills/alpha\n"
            "differs: .cursor/skills/alpha\n"
            "stale: .claude/skills/beta\n"
            "stale: .cursor/skills/beta\n"
            f"{CHECK_NEXT}\n",
        )

        fixed = run_build(self.root, self.home, "--lang", "en")
        self.assertEqual(fixed.returncode, 0, msg=fixed.stderr)
        self.assertIn("removed: .claude/skills/beta", fixed.stdout)
        for dest in DESTINATIONS:
            self.assertEqual(
                (self.home / dest / "alpha").readlink(), self.root / "skills.en" / "alpha")
            self.assertFalse((self.home / dest / "beta").is_symlink())
        self.assertTrue((self.root / "skills.ja" / "beta").is_dir())

        again = run_build(self.root, self.home, "--lang", "en", "--check")
        self.assertEqual(again.returncode, 0, msg=again.stderr)

    def test_a_missing_edition_changes_nothing(self):
        result = run_build(self.root, self.home, "--lang", "fr")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stderr, "skills.fr: missing skills.fr. create skills.fr\n")
        self.assertFalse((self.home / ".claude").exists())

    def test_a_repeated_lang_changes_nothing(self):
        result = run_build(self.root, self.home, "--lang", "en", "--lang", "ja")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(
            result.stderr, "lang: --lang was given more than once. pass it once\n")
        self.assertFalse((self.home / ".claude").exists())

    def test_a_value_that_is_not_a_language_code_changes_nothing(self):
        result = run_build(self.root, self.home, "--lang", "../x")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        self.assertEqual(
            result.stderr,
            'lang: "../x" is not a language code. '
            "pass --lang with letters, digits, - or _, such as en or ja\n",
        )
        self.assertFalse((self.home / ".claude").exists())
        self.assertFalse((self.home / ".cursor").exists())


class ToolSelectionTest(unittest.TestCase):
    def test_cursor_installs_only_the_cursor_destination(self):
        root, home = make_dirs()
        self.addCleanup(shutil.rmtree, root, True)
        self.addCleanup(shutil.rmtree, home, True)
        write_skill(root, "alpha")
        write_skill(root, "beta")

        result = run_build(root, home, "--tool", "cursor")

        cursor = (".cursor/skills",)
        self.assertEqual(result.returncode, 0, msg=result.stderr)
        self.assertEqual(result.stdout, install_report(home, ["alpha", "beta"], cursor))
        self.assertEqual(result.stderr, "")
        self.assertFalse((home / ".claude").exists())
        for name in ("alpha", "beta"):
            link = home / ".cursor" / "skills" / name
            self.assertEqual(link.readlink(), root / "skills.ja" / name)

    def test_claude_installs_only_the_claude_destination(self):
        root, home = make_dirs()
        self.addCleanup(shutil.rmtree, root, True)
        self.addCleanup(shutil.rmtree, home, True)
        write_skill(root, "alpha")

        result = run_build(root, home, "--tool", "claude")

        claude = (".claude/skills",)
        self.assertEqual(result.returncode, 0, msg=result.stderr)
        self.assertEqual(result.stdout, install_report(home, ["alpha"], claude))
        self.assertEqual(result.stderr, "")
        self.assertFalse((home / ".cursor").exists())
        self.assertEqual(
            (home / ".claude" / "skills" / "alpha").readlink(),
            root / "skills.ja" / "alpha",
        )

    def test_conflict_on_the_unselected_side_does_not_block(self):
        root, home = make_dirs()
        self.addCleanup(shutil.rmtree, root, True)
        self.addCleanup(shutil.rmtree, home, True)
        write_skill(root, "alpha")
        blocked = home / ".claude" / "skills" / "alpha"
        blocked.parent.mkdir(parents=True)
        blocked.mkdir()
        (blocked / "owned.txt").write_text("keep\n", encoding="utf-8")

        def claude_entries() -> dict:
            return {
                key: value
                for key, value in home_entries(home).items()
                if key == ".claude" or key.startswith(".claude/")
            }

        before = claude_entries()

        result = run_build(root, home, "--tool", "cursor")

        self.assertEqual(result.returncode, 0, msg=result.stderr)
        self.assertEqual(
            (home / ".cursor" / "skills" / "alpha").readlink(),
            root / "skills.ja" / "alpha",
        )
        self.assertEqual(claude_entries(), before)

    def test_check_names_only_the_selected_destination(self):
        root, home = make_dirs()
        self.addCleanup(shutil.rmtree, root, True)
        self.addCleanup(shutil.rmtree, home, True)
        write_skill(root, "alpha")
        before = home_entries(home)

        result = run_build(root, home, "--check", "--tool", "cursor")

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertEqual(
            result.stderr,
            "links do not match skills.ja. --check changes nothing.\n"
            "missing: .cursor/skills\n"
            "run without --check to install the links; "
            "conflicting entries must be removed by hand.\n",
        )
        self.assertNotIn(".claude", result.stderr)
        self.assertEqual(home_entries(home), before)

    def test_unknown_tool_changes_nothing(self):
        root, home = make_dirs()
        self.addCleanup(shutil.rmtree, root, True)
        self.addCleanup(shutil.rmtree, home, True)
        (home / "marker.txt").write_text("keep\n", encoding="utf-8")
        before = home_entries(home)

        result = run_build(root, home, "--tool", "both")

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertEqual(
            result.stderr,
            'tool: unknown tool "both". pass --tool cursor or --tool claude\n',
        )
        self.assertEqual(home_entries(home), before)

    def test_repeated_tool_changes_nothing(self):
        root, home = make_dirs()
        self.addCleanup(shutil.rmtree, root, True)
        self.addCleanup(shutil.rmtree, home, True)
        write_skill(root, "alpha")
        (home / "marker.txt").write_text("keep\n", encoding="utf-8")
        before = home_entries(home)

        result = run_build(root, home, "--tool", "cursor", "--tool", "claude")

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertEqual(
            result.stderr,
            "tool: --tool was given more than once. pass it once\n",
        )
        self.assertEqual(home_entries(home), before)

    def test_synced_is_an_ordinary_skill_for_cursor_only(self):
        root, home = make_dirs()
        self.addCleanup(shutil.rmtree, root, True)
        self.addCleanup(shutil.rmtree, home, True)
        write_skill(root, "synced")

        result = run_build(root, home, "--tool", "cursor")

        self.assertEqual(result.returncode, 0, msg=result.stderr)
        self.assertEqual(result.stdout, install_report(home, ["synced"], (".cursor/skills",)))
        self.assertEqual(
            (home / ".cursor" / "skills" / "synced").readlink(),
            root / "skills.ja" / "synced",
        )
        self.assertFalse((home / ".claude").exists())

    def test_claude_still_rejects_synced(self):
        root, home = make_dirs()
        self.addCleanup(shutil.rmtree, root, True)
        self.addCleanup(shutil.rmtree, home, True)
        write_skill(root, "synced")
        before = home_entries(home)

        result = run_build(root, home, "--tool", "claude")

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(
            result.stderr,
            'synced: name "synced" is reserved. rename the skill\n',
        )
        self.assertEqual(home_entries(home), before)

    def test_removes_stale_links_only_on_the_selected_side(self):
        root, home = make_dirs()
        self.addCleanup(shutil.rmtree, root, True)
        self.addCleanup(shutil.rmtree, home, True)
        write_skill(root, "alpha")
        write_skill(root, "beta")
        self.assertEqual(run_build(root, home).returncode, 0)
        shutil.rmtree(root / "skills.ja" / "beta")
        claude_beta = home / ".claude" / "skills" / "beta"

        result = run_build(root, home, "--tool", "cursor")

        self.assertEqual(result.returncode, 0, msg=result.stderr)
        self.assertIn("removed: .cursor/skills/beta\n", result.stdout)
        self.assertNotIn("removed: .claude/skills/beta", result.stdout)
        self.assertFalse(os.path.lexists(home / ".cursor" / "skills" / "beta"))
        self.assertTrue(claude_beta.is_symlink())
        self.assertEqual(claude_beta.readlink(), root / "skills.ja" / "beta")

    def test_repairs_only_the_selected_side(self):
        root, home = make_dirs()
        self.addCleanup(shutil.rmtree, home, True)
        write_skill(root, "alpha")
        self.assertEqual(run_build(root, home).returncode, 0)
        moved = root.parent / f"{root.name}-moved"
        shutil.move(root, moved)
        self.addCleanup(shutil.rmtree, moved, True)
        old = root / "skills.ja" / "alpha"

        result = run_build(moved, home, "--tool", "cursor")

        self.assertEqual(result.returncode, 0, msg=result.stderr)
        self.assertEqual(
            (home / ".cursor" / "skills" / "alpha").readlink(),
            moved / "skills.ja" / "alpha",
        )
        self.assertEqual((home / ".claude" / "skills" / "alpha").readlink(), old)

    def test_check_passes_for_the_selected_destination(self):
        root, home = make_dirs()
        self.addCleanup(shutil.rmtree, root, True)
        self.addCleanup(shutil.rmtree, home, True)
        write_skill(root, "alpha")
        self.assertEqual(run_build(root, home, "--tool", "cursor").returncode, 0)
        before = home_entries(home)

        result = run_build(root, home, "--check", "--tool", "cursor")

        self.assertEqual(result.returncode, 0, msg=result.stderr)
        self.assertEqual(
            result.stdout,
            check_report(home, ["alpha"], (".cursor/skills",)),
        )
        self.assertEqual(result.stderr, "")
        self.assertEqual(home_entries(home), before)


UPSTREAM = "vendor/up"
WITH_UPSTREAM = [
    {"path": "skills.{lang}"},
    {"path": UPSTREAM, "manifest": ".claude-plugin/plugin.json", "exclude": ["gamma"]},
]


def write_upstream(root: Path, listed: list[str], unlisted: tuple[str, ...] = ()) -> None:
    """An upstream checkout: skills under skills/<group>/<name>, the listed
    ones named in its plugin.json."""
    base = root / UPSTREAM
    for name in [*listed, *unlisted]:
        skill = base / "skills" / "group" / name
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text(
            f"---\nname: {name}\ndescription: Upstream.\n---\n\nbody\n", encoding="utf-8",
        )
    manifest = base / ".claude-plugin" / "plugin.json"
    manifest.parent.mkdir(parents=True)
    manifest.write_text(
        json.dumps({"skills": [f"./skills/group/{name}" for name in listed]}),
        encoding="utf-8",
    )


def upstream_target(root: Path, name: str) -> Path:
    return root / UPSTREAM / "skills" / "group" / name


class SourcesTest(unittest.TestCase):
    """skill-sources.json lists where skills come from: this repository's
    edition and upstream checkouts selected by their manifest."""

    def setUp(self):
        self.root, self.home = make_dirs()
        self.addCleanup(shutil.rmtree, self.root, True)
        self.addCleanup(shutil.rmtree, self.home, True)
        write_sources(self.root, WITH_UPSTREAM)
        write_skill(self.root, "alpha")

    def assert_fails_without_change(self, result, stderr: str) -> None:
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        self.assertEqual(result.stderr, stderr)
        self.assertEqual(home_entries(self.home), {})

    def test_links_listed_upstream_skills_except_excluded_ones(self):
        write_upstream(self.root, ["beta", "gamma"], unlisted=("draft",))

        result = run_build(self.root, self.home)

        self.assertEqual(result.returncode, 0, msg=result.stderr)
        self.assertEqual(
            result.stdout.splitlines()[0],
            f"installed 2 skills from skills.ja, {UPSTREAM} under {self.home}",
        )
        for dest in DESTINATIONS:
            directory = self.home / dest
            self.assertEqual((directory / "alpha").readlink(), self.root / "skills.ja" / "alpha")
            self.assertEqual((directory / "beta").readlink(), upstream_target(self.root, "beta"))
            self.assertFalse((directory / "gamma").exists())
            self.assertFalse((directory / "draft").exists())
        self.assertEqual(run_build(self.root, self.home, "--check").returncode, 0)

    def test_same_name_in_two_sources_names_the_own_side_to_rename(self):
        write_upstream(self.root, ["alpha", "gamma"])

        result = run_build(self.root, self.home)

        self.assert_fails_without_change(
            result,
            f"alpha: supplied by both skills.ja and {UPSTREAM}. rename the skill in skills.ja\n",
        )

    def test_uninitialized_submodule_says_to_initialize_it(self):
        (self.root / UPSTREAM).mkdir(parents=True)

        result = run_build(self.root, self.home)

        self.assert_fails_without_change(
            result,
            f"{UPSTREAM}: missing .claude-plugin/plugin.json. run git submodule update --init\n",
        )

    def test_manifest_entry_that_is_missing(self):
        write_upstream(self.root, ["gamma"])
        manifest = self.root / UPSTREAM / ".claude-plugin" / "plugin.json"
        manifest.write_text(json.dumps({"skills": ["./skills/group/gamma", "./skills/gone"]}))

        result = run_build(self.root, self.home)

        self.assert_fails_without_change(
            result,
            f'{UPSTREAM}: .claude-plugin/plugin.json lists "./skills/gone", which is missing. fix the pin\n',
        )

    def test_exclude_must_name_a_listed_skill(self):
        write_upstream(self.root, ["beta"])

        result = run_build(self.root, self.home)

        self.assert_fails_without_change(
            result,
            f'{UPSTREAM}: exclude names "gamma", which .claude-plugin/plugin.json does not list. '
            "remove it from exclude\n",
        )

    def test_missing_sources_file(self):
        (self.root / "skill-sources.json").unlink()

        result = run_build(self.root, self.home)

        self.assert_fails_without_change(
            result,
            "skill-sources.json: missing skill-sources.json. create it at the repository root\n",
        )

    def test_unknown_key(self):
        write_sources(self.root, [{"path": "skills.{lang}", "lang": "ja"}])

        result = run_build(self.root, self.home)

        self.assert_fails_without_change(
            result,
            'skill-sources.json: unknown key "lang". use only exclude, manifest, path\n',
        )

    def test_path_outside_the_repository(self):
        write_sources(self.root, [{"path": "../elsewhere"}])

        result = run_build(self.root, self.home)

        self.assert_fails_without_change(
            result,
            'skill-sources.json: path "../elsewhere" leaves the repository. '
            "use a relative path inside the repository\n",
        )

    def test_a_skill_moving_from_the_edition_to_upstream_is_relinked(self):
        write_skill(self.root, "beta")
        write_sources(self.root, EDITION_ONLY)
        self.assertEqual(run_build(self.root, self.home).returncode, 0)
        shutil.rmtree(self.root / "skills.ja" / "beta")
        write_upstream(self.root, ["beta", "gamma"])
        write_sources(self.root, WITH_UPSTREAM)

        check = run_build(self.root, self.home, "--check")
        result = run_build(self.root, self.home)

        self.assertEqual(check.returncode, 1)
        self.assertIn("differs: .claude/skills/beta\n", check.stderr)
        self.assertEqual(result.returncode, 0, msg=result.stderr)
        for dest in DESTINATIONS:
            self.assertEqual(
                (self.home / dest / "beta").readlink(), upstream_target(self.root, "beta"),
            )

    def test_newly_excluded_upstream_skill_is_removed_as_stale(self):
        write_upstream(self.root, ["beta", "gamma"])
        self.assertEqual(run_build(self.root, self.home).returncode, 0)
        sources = json.loads(json.dumps(WITH_UPSTREAM))
        sources[1]["exclude"] = ["gamma", "beta"]
        write_sources(self.root, sources)

        result = run_build(self.root, self.home)

        self.assertEqual(result.returncode, 0, msg=result.stderr)
        self.assertIn("removed: .claude/skills/beta\n", result.stdout)
        self.assertFalse((self.home / ".claude" / "skills" / "beta").is_symlink())

    def test_upstream_links_broken_by_moving_the_repository_are_repaired(self):
        write_upstream(self.root, ["beta", "gamma"])
        self.assertEqual(run_build(self.root, self.home).returncode, 0)
        moved = self.root.parent / f"{self.root.name}-moved"
        shutil.move(self.root, moved)
        self.addCleanup(shutil.rmtree, moved, True)

        result = run_build(moved, self.home)

        self.assertEqual(result.returncode, 0, msg=result.stderr)
        self.assertEqual(
            (self.home / ".claude" / "skills" / "beta").readlink(), upstream_target(moved, "beta"),
        )


if __name__ == "__main__":
    unittest.main()
