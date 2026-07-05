"""Tests for fppt CLI."""

import json

from click.testing import CliRunner

from fppt import __version__
from fppt.cli import main
from fppt.project import init_workspace


CLI_VALID_DECK = """\
version: 1
meta:
  title: Demo
  author: Team
  language: en
requirements:
  - intro
sections:
  - id: opening
    label: Opening
    meceRole: Set context.
    slides:
      - id: intro
        title: Intro
        requirementTags: ["intro"]
      - id: agenda
        title: Agenda
  - id: body
    label: Body
    meceRole: Explain the work.
    slides:
      - id: context
        title: Context
      - id: demo
        title: Demo
      - id: close
        title: Close
"""


def test_version():
    result = CliRunner().invoke(main, ["--version"])
    assert result.exit_code == 0
    assert __version__ in result.output


def test_help_shows_workspace_and_validate_usage():
    runner = CliRunner()
    result = runner.invoke(main, ["--help"], prog_name="fppt")
    assert result.exit_code == 0
    assert "./.fppt" in result.output
    assert "does not read" in result.output
    assert "~/.fppt" in result.output
    assert "fppt deck validate my-talk --project my-talk" in result.output

    validate_help = runner.invoke(main, ["deck", "validate", "--help"], prog_name="fppt")
    assert validate_help.exit_code == 0
    assert "Usage: fppt deck validate [OPTIONS] DECK_ID" in validate_help.output
    assert "fppt deck validate DECK_ID --project PROJECT" in validate_help.output
    assert "Workspace root directory" in validate_help.output
    assert "Defaults to the current" in validate_help.output
    assert "searches ~/.fppt" in validate_help.output


def test_init_and_project_commands(tmp_path):
    runner = CliRunner()
    assert runner.invoke(main, ["init", "--project-dir", str(tmp_path)]).exit_code == 0
    assert (tmp_path / ".fppt" / "projects").is_dir()
    assert (tmp_path / ".fppt" / "preference.csv").read_text(encoding="utf-8") == "id,text,created_at\n"
    assert not (tmp_path / ".fppt" / "projects" / "default").exists()
    assert "already exists" in runner.invoke(main, ["init", "--project-dir", str(tmp_path)]).output

    list_result = runner.invoke(main, ["project", "list", "--project-dir", str(tmp_path)])
    assert "No projects found" in list_result.output
    json_result = runner.invoke(main, ["project", "list", "--json-output", "--project-dir", str(tmp_path)])
    assert json.loads(json_result.output)["projects"] == []

    create = runner.invoke(main, ["project", "create", "Sales Deck", "--title", "Sales", "--project-dir", str(tmp_path)])
    assert create.exit_code == 0
    assert "sales-deck" in create.output
    list_after_create = runner.invoke(main, ["project", "list", "--project-dir", str(tmp_path)])
    assert "sales-deck  Sales" in list_after_create.output

    info = runner.invoke(main, ["project", "info", "--project", "sales-deck", "--project-dir", str(tmp_path)])
    assert info.exit_code == 0
    assert "deck:" in info.output


def test_project_errors(tmp_path):
    runner = CliRunner()
    result = runner.invoke(main, ["project", "list", "--project-dir", str(tmp_path)])
    assert result.exit_code != 0
    assert "fppt init" in result.output

    init_workspace(tmp_path)
    runner.invoke(main, ["project", "create", "demo", "--project-dir", str(tmp_path)])
    duplicate = runner.invoke(main, ["project", "create", "demo", "--project-dir", str(tmp_path)])
    assert duplicate.exit_code != 0
    assert "already exists" in duplicate.output
    missing = runner.invoke(main, ["project", "info", "--project", "missing", "--project-dir", str(tmp_path)])
    assert missing.exit_code != 0
    assert "not found" in missing.output


def test_theme_commands(tmp_path, monkeypatch):
    monkeypatch.setenv("FPPT_THEME_DIR", str(tmp_path / "theme-library"))
    runner = CliRunner()
    init_workspace(tmp_path)
    runner.invoke(main, ["project", "create", "Agent Skill Deck", "--project-dir", str(tmp_path)])

    listed = runner.invoke(main, ["theme", "list", "--project-dir", str(tmp_path)])
    assert listed.exit_code == 0
    assert listed.output == ""
    assert not (tmp_path / ".fppt" / "projects" / "agent-skill-deck" / "themes").exists()
    assert not (tmp_path / ".fppt" / "themes").exists()

    json_result = runner.invoke(main, ["theme", "list", "--json-output", "--project-dir", str(tmp_path)])
    assert json.loads(json_result.output)["themes"] == []

    created = runner.invoke(
        main,
        [
            "theme",
            "create",
            "Executive Blue",
            "--label",
            "Executive Blue",
            "--prompt",
            "Calm executive presentation.",
            "--project-dir",
            str(tmp_path),
        ],
    )
    assert created.exit_code == 0
    assert "executive-blue.yaml" in created.output
    assert (tmp_path / ".fppt" / "themes" / "executive-blue.yaml").exists()

    listed_after_create = runner.invoke(main, ["theme", "list", "--project-dir", str(tmp_path)])
    assert "executive-blue  Executive Blue" in listed_after_create.output

    duplicate = runner.invoke(main, ["theme", "create", "Executive Blue", "--project-dir", str(tmp_path)])
    assert duplicate.exit_code != 0
    assert "already exists" in duplicate.output


def test_theme_commands_require_workspace(tmp_path):
    result = CliRunner().invoke(main, ["theme", "list", "--project-dir", str(tmp_path)])
    assert result.exit_code == 0

    create = CliRunner().invoke(main, ["theme", "create", "demo", "--project-dir", str(tmp_path)])
    assert create.exit_code != 0
    assert "fppt init" in create.output


def test_preference_commands(tmp_path):
    runner = CliRunner()
    init_workspace(tmp_path)

    empty = runner.invoke(main, ["preference", "list", "--project-dir", str(tmp_path)])
    assert empty.exit_code == 0
    assert "No preferences found" in empty.output

    add = runner.invoke(
        main,
        ["preference", "add", "Prefer concise slide copy.", "--project-dir", str(tmp_path)],
    )
    assert add.exit_code == 0
    assert "pref-001" in add.output

    listed = runner.invoke(main, ["preference", "list", "--project-dir", str(tmp_path)])
    assert "pref-001  Prefer concise slide copy." in listed.output

    json_result = runner.invoke(main, ["preference", "list", "--json-output", "--project-dir", str(tmp_path)])
    assert json.loads(json_result.output)["preferences"][0]["id"] == "pref-001"

    deleted = runner.invoke(main, ["preference", "delete", "pref-001", "--project-dir", str(tmp_path)])
    assert deleted.exit_code == 0
    assert "deleted" in deleted.output

    missing = runner.invoke(main, ["preference", "delete", "pref-001", "--project-dir", str(tmp_path)])
    assert missing.exit_code != 0
    assert "not found" in missing.output

    empty_add = runner.invoke(main, ["preference", "add", " ", "--project-dir", str(tmp_path)])
    assert empty_add.exit_code != 0
    assert "empty" in empty_add.output


def test_preference_commands_require_workspace(tmp_path):
    result = CliRunner().invoke(main, ["preference", "list", "--project-dir", str(tmp_path)])
    assert result.exit_code != 0
    assert "fppt init" in result.output


def test_empty_project_list(tmp_path):
    runner = CliRunner()
    (tmp_path / ".fppt" / "projects").mkdir(parents=True)
    (tmp_path / ".fppt" / "projects.csv").write_text("name,title,created_at\n", encoding="utf-8")
    result = runner.invoke(main, ["project", "list", "--project-dir", str(tmp_path)])
    assert result.exit_code == 0
    assert "No projects found" in result.output


def test_deck_commands(tmp_path):
    runner = CliRunner()
    init_workspace(tmp_path)
    runner.invoke(main, ["project", "create", "Agent Skill Deck", "--project-dir", str(tmp_path)])
    init = runner.invoke(main, ["deck", "init", "demo", "--project-dir", str(tmp_path)])
    assert init.exit_code == 0
    assert "demo.yaml" in init.output

    source = tmp_path / ".fppt" / "projects" / "agent-skill-deck" / "decks" / "demo.yaml"
    source.write_text(CLI_VALID_DECK, encoding="utf-8")
    assert runner.invoke(main, ["deck", "validate", "demo", "--project-dir", str(tmp_path)]).exit_code == 0
    check_before = runner.invoke(main, ["deck", "check", "demo", "--project-dir", str(tmp_path)])
    assert check_before.exit_code != 0
    assert "static deck not built" in check_before.output
    build = runner.invoke(main, ["deck", "build", "demo", "--project-dir", str(tmp_path)])
    assert build.exit_code == 0
    assert "index.html" in build.output
    assert runner.invoke(main, ["deck", "check", "demo", "--project-dir", str(tmp_path)]).exit_code == 0


def test_deck_command_errors(tmp_path):
    runner = CliRunner()
    init_workspace(tmp_path)
    runner.invoke(main, ["project", "create", "Agent Skill Deck", "--project-dir", str(tmp_path)])
    runner.invoke(main, ["deck", "init", "demo", "--project-dir", str(tmp_path)])
    duplicate = runner.invoke(main, ["deck", "init", "demo", "--project-dir", str(tmp_path)])
    assert duplicate.exit_code != 0
    assert "already exists" in duplicate.output
    bad_id = runner.invoke(main, ["deck", "init", " ", "--project-dir", str(tmp_path)])
    assert bad_id.exit_code != 0
    assert "Deck id" in bad_id.output
    missing = runner.invoke(main, ["deck", "build", "missing", "--project-dir", str(tmp_path)])
    assert missing.exit_code != 0
    assert "deck source not found" in missing.output


def test_deck_validate_and_check_print_warnings(tmp_path):
    runner = CliRunner()
    init_workspace(tmp_path)
    runner.invoke(main, ["project", "create", "Agent Skill Deck", "--project-dir", str(tmp_path)])
    source = tmp_path / ".fppt" / "projects" / "agent-skill-deck" / "decks" / "warn.yaml"
    source.parent.mkdir(parents=True, exist_ok=True)
    source.write_text(
        """\
version: 1
meta:
  title: Demo
  author: Team
  language: en
requirements:
  - intro
sections:
  - id: opening
    label: Opening
    meceRole: Set context.
    slides:
      - id: intro
        requirementTags: ["intro"]
      - id: agenda
        title: Agenda
      - id: context
        title: Context
      - id: demo
        title: Demo
      - id: close
        title: Close
""",
        encoding="utf-8",
    )
    validate = runner.invoke(main, ["deck", "validate", "warn", "--project-dir", str(tmp_path)])
    assert validate.exit_code == 0
    assert "has no title" in validate.output
    runner.invoke(main, ["deck", "build", "warn", "--project-dir", str(tmp_path)])
    check = runner.invoke(main, ["deck", "check", "warn", "--project-dir", str(tmp_path)])
    assert check.exit_code == 0
    assert "has no title" in check.output


def test_deck_validate_prints_errors(tmp_path):
    runner = CliRunner()
    init_workspace(tmp_path)
    runner.invoke(main, ["project", "create", "Agent Skill Deck", "--project-dir", str(tmp_path)])
    source = tmp_path / ".fppt" / "projects" / "agent-skill-deck" / "decks" / "bad.yaml"
    source.parent.mkdir(parents=True, exist_ok=True)
    source.write_text("meta: {}", encoding="utf-8")
    result = runner.invoke(main, ["deck", "validate", "bad", "--project-dir", str(tmp_path)])
    assert result.exit_code != 0
    assert "meta.title" in result.output


def test_deck_commands_require_workspace(tmp_path):
    result = CliRunner().invoke(main, ["deck", "validate", "demo", "--project-dir", str(tmp_path)])
    assert result.exit_code != 0
    assert "fppt init" in result.output


def test_enable_installs_deck_skill(tmp_path):
    result = CliRunner().invoke(main, ["enable", "copilot", "--project-dir", str(tmp_path)])
    assert result.exit_code == 0
    skill = tmp_path / ".github" / "skills" / "fppt-deck" / "SKILL.md"
    assert skill.exists()
    assert "fppt Deck SOP" in skill.read_text(encoding="utf-8")


def test_enable_opencode_installs_agents_md_and_skill(tmp_path):
    result = CliRunner().invoke(main, ["enable", "opencode", "--project-dir", str(tmp_path)])
    assert result.exit_code == 0

    skill = tmp_path / ".opencode" / "skills" / "fppt-deck" / "SKILL.md"
    agents = tmp_path / "AGENTS.md"
    assert skill.exists()
    assert agents.exists()
    skill_text = skill.read_text(encoding="utf-8")
    agents_text = agents.read_text(encoding="utf-8")
    assert "fppt Deck SOP" in skill_text
    assert "fppt deck validate" in skill_text
    assert ".opencode/skills/fppt-deck/SKILL.md" in agents_text
