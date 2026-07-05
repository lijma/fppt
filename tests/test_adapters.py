"""Tests for fppt adapters."""

from fppt.adapters import (
    ADAPTERS,
    SUPPORTED_AGENTS,
    ClaudeAdapter,
    CodexAdapter,
    CursorAdapter,
    OpenClawAdapter,
    OpenCodeAdapter,
    QwenCodeAdapter,
    TraeAdapter,
)
from fppt.skills import INSTRUCTION, SKILLS


def test_supported_agents_registered():
    assert set(ADAPTERS) == set(SUPPORTED_AGENTS)


def test_skill_registry_is_deck_only():
    assert list(SKILLS) == ["deck"]
    assert SKILLS["deck"]["name"] == "fppt-deck"
    assert "fppt deck build" in INSTRUCTION
    assert "Critical rule" in INSTRUCTION
    assert "presentation design step" in INSTRUCTION
    assert "never inspect or create\n`~/.fppt`" in INSTRUCTION
    assert "fppt --help" in INSTRUCTION
    assert "FPPT does not support\n`~/.fppt`" in SKILLS["deck"]["content"]
    assert "Non-Negotiable Build Rule" in SKILLS["deck"]["content"]
    assert "presentations/<deck-id>/<theme-id>.html" in SKILLS["deck"]["content"]
    assert "Ask whether the user has reference examples" in SKILLS["deck"]["content"]
    assert "offer to web search" in SKILLS["deck"]["content"]
    assert "Do not default to globbing" in INSTRUCTION
    assert "without the\n   user's explicit direction" in SKILLS["deck"]["content"]
    assert "FPPT shell contract" in SKILLS["deck"]["content"]
    assert "read `location.hash`" in SKILLS["deck"]["content"]
    assert "hashchange" in SKILLS["deck"]["content"]
    assert "authored UI smoke loop" in SKILLS["deck"]["content"]


def test_cursor_adapter(tmp_path):
    created = CursorAdapter().install(tmp_path)
    assert (tmp_path / ".cursor" / "rules" / "fppt.mdc").exists()
    assert any(path.name == "fppt-deck.mdc" for path in created)


def test_claude_adapter_idempotent(tmp_path):
    adapter = ClaudeAdapter()
    adapter.install(tmp_path)
    adapter.install(tmp_path)
    content = (tmp_path / "CLAUDE.md").read_text(encoding="utf-8")
    assert content.count("fppt:skills") == 2


def test_claude_adapter_appends_and_handles_missing_end_marker(tmp_path):
    claude = tmp_path / "CLAUDE.md"
    claude.write_text("# Existing\n", encoding="utf-8")
    ClaudeAdapter().install(tmp_path)
    assert "# Existing" in claude.read_text(encoding="utf-8")

    claude.write_text("# Existing\n<!-- fppt:skills -->\nold", encoding="utf-8")
    ClaudeAdapter().install(tmp_path)
    content = claude.read_text(encoding="utf-8")
    assert "old" not in content
    assert "fppt-deck" in content


def test_trae_adapter(tmp_path):
    created = TraeAdapter().install(tmp_path)
    assert created == [tmp_path / ".trae" / "project_rules.md"]
    assert "fppt-deck" in created[0].read_text(encoding="utf-8")


def test_agents_md_adapters(tmp_path):
    qwen_created = QwenCodeAdapter().install(tmp_path)
    assert qwen_created == [tmp_path / "AGENTS.md"]
    assert "fppt-deck" not in (tmp_path / "AGENTS.md").read_text(encoding="utf-8")

    OpenCodeAdapter().install(tmp_path)
    assert (tmp_path / ".opencode" / "skills" / "fppt-deck" / "SKILL.md").exists()

    OpenClawAdapter().install(tmp_path)
    assert (tmp_path / ".openclaw" / "skills" / "fppt-deck" / "SKILL.md").exists()

    agents = tmp_path / "AGENTS.md"
    agents.write_text("# Existing\n", encoding="utf-8")
    OpenCodeAdapter().install(tmp_path)
    assert "# Existing" in agents.read_text(encoding="utf-8")

    agents.write_text("# Existing\n<!-- fppt:skills -->\nold", encoding="utf-8")
    OpenCodeAdapter().install(tmp_path)
    content = agents.read_text(encoding="utf-8")
    assert "\nold\n" not in content
    assert "fppt-deck" in content


def test_codex_adapter(tmp_path):
    created = CodexAdapter().install(tmp_path)
    assert (tmp_path / ".codex" / "skills" / "fppt-deck" / "SKILL.md").exists()
    assert (tmp_path / "AGENTS.md") in created
    agents = tmp_path / "AGENTS.md"
    content = agents.read_text(encoding="utf-8")
    assert "fppt:skills" in content
    assert "fppt-deck" in content
    assert ".codex/skills/fppt-deck/SKILL.md" in content


def test_codex_adapter_idempotent(tmp_path):
    adapter = CodexAdapter()
    adapter.install(tmp_path)
    adapter.install(tmp_path)
    content = (tmp_path / "AGENTS.md").read_text(encoding="utf-8")
    assert content.count("fppt:skills") == 2


def test_codex_adapter_preserves_existing_content(tmp_path):
    agents = tmp_path / "AGENTS.md"
    agents.write_text("# Existing\n", encoding="utf-8")
    CodexAdapter().install(tmp_path)
    assert "# Existing" in agents.read_text(encoding="utf-8")

    agents.write_text("# Existing\n<!-- fppt:skills -->\nold", encoding="utf-8")
    CodexAdapter().install(tmp_path)
    content = agents.read_text(encoding="utf-8")
    assert "\nold\n" not in content
    assert "fppt-deck" in content
