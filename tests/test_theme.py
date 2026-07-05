"""Tests for fppt.theme."""

import pytest

from fppt.theme import (
    ThemeError,
    ThemeTemplate,
    configured_themes_dir,
    create_theme_template,
    infer_tokens_from_prompt,
    list_available_theme_templates,
    list_theme_templates,
    load_theme_catalog,
    project_workspace_root,
    theme_id,
    theme_path,
    themes_dir,
    workspace_themes_dir,
    write_theme_template,
)


def test_theme_id_and_paths(tmp_path):
    assert theme_id(" Neon Grid ") == "neon-grid"
    with pytest.raises(ThemeError, match="empty"):
        theme_id(" ")
    assert themes_dir(tmp_path) == tmp_path
    assert theme_path("Neon Grid", tmp_path) == tmp_path / "neon-grid.yaml"


def test_list_package_themes():
    templates = list_theme_templates()
    assert [template.id for template in templates] == ["cyberpunk", "paper"]
    assert templates[0].path is not None
    assert templates[0].path.name == "cyberpunk.yaml"
    assert "cyberpunk presentation" in templates[0].prompt


def test_configured_theme_dir(monkeypatch, tmp_path):
    monkeypatch.setenv("FPPT_THEME_DIR", str(tmp_path))
    assert configured_themes_dir() == tmp_path
    assert themes_dir() == tmp_path
    assert workspace_themes_dir(tmp_path) == tmp_path / ".fppt" / "themes"


def test_create_and_load_custom_theme(tmp_path):
    path = create_theme_template(
        "Board Room",
        label="Board Room",
        prompt="Clean executive style with #B30043, #FFE6ED, #00A4FF, and #1d2939.",
        theme_root=tmp_path,
    )
    assert path.exists()
    template = list_theme_templates(tmp_path)[0]
    assert template.id == "board-room"
    assert template.label == "Board Room"
    assert "Clean executive style" in template.prompt
    assert template.tokens["accent"] == "#B30043"
    assert template.tokens["background"] == "#FFE6ED"
    assert template.tokens["hot"] == "#00A4FF"
    assert template.tokens["foreground"] == "#1d2939"
    with pytest.raises(FileExistsError, match="board-room"):
        create_theme_template("Board Room", theme_root=tmp_path)


def test_write_theme_template_and_catalog_selection(tmp_path):
    write_theme_template(
        ThemeTemplate(
            id="studio",
            label="Studio",
            prompt="Use bright editorial layouts.",
            tokens={"background": "#fff", "foreground": "#111"},
        ),
        tmp_path,
    )
    write_theme_template(
        ThemeTemplate(id="night", label="Night", prompt="Use dark layouts.", tokens={}),
        tmp_path,
    )
    selected = load_theme_catalog(None, ["night"])
    assert [theme["id"] for theme in selected] == ["cyberpunk", "paper"]
    selected = [theme.to_public_dict() for theme in list_theme_templates(tmp_path) if theme.id == "night"]
    assert [theme["id"] for theme in selected] == ["night"]
    fallback = [theme.to_public_dict() for theme in list_theme_templates(tmp_path)]
    assert [theme["id"] for theme in fallback] == ["night", "studio"]


def test_workspace_theme_catalog_extends_package_themes(tmp_path, monkeypatch):
    package_library = tmp_path / "package-themes"
    workspace = tmp_path / "workspace"
    project_dir = workspace / ".fppt" / "projects" / "demo"
    package_library.mkdir()
    workspace_themes_dir(workspace).mkdir(parents=True)
    project_dir.mkdir(parents=True)
    monkeypatch.setenv("FPPT_THEME_DIR", str(package_library))

    write_theme_template(ThemeTemplate(id="paper", label="Package Paper", prompt="Package.", tokens={}), package_library)
    write_theme_template(ThemeTemplate(id="custom", label="Custom", prompt="Custom.", tokens={}), workspace_themes_dir(workspace))
    write_theme_template(
        ThemeTemplate(id="paper", label="Workspace Paper", prompt="Override.", tokens={"accent": "#111111"}),
        workspace_themes_dir(workspace),
    )

    assert project_workspace_root(project_dir) == workspace
    assert project_workspace_root(tmp_path) is None
    assert [template.id for template in list_available_theme_templates(workspace)] == ["custom", "paper"]
    catalog = load_theme_catalog(project_dir, ["paper"])
    assert catalog[0]["label"] == "Workspace Paper"
    assert catalog[0]["tokens"]["accent"] == "#111111"


def test_infer_tokens_from_prompt_without_colors():
    assert infer_tokens_from_prompt("No explicit color palette.") == {}


def test_infer_tokens_from_ghibli_prompt_and_legacy_empty_tokens(tmp_path):
    prompt = "宫崎骏动画风格：柔和温暖的手绘质感，淡雅水彩色调，自然元素。"
    tokens = infer_tokens_from_prompt(prompt)
    assert tokens["accent"] == "#78a85a"
    assert "linear-gradient" in tokens["background"]

    (tmp_path / "ghibli.yaml").write_text(
        f"id: ghibli\nlabel: Ghibli\nprompt: {prompt}\ntokens: {{}}\n",
        encoding="utf-8",
    )
    template = list_theme_templates(tmp_path)[0]
    assert template.id == "ghibli"
    assert template.tokens["hot"] == "#d79a56"


def test_invalid_theme_sources(tmp_path):
    (tmp_path / "bad.yaml").write_text("- nope\n", encoding="utf-8")
    with pytest.raises(ThemeError, match="mapping"):
        list_theme_templates(tmp_path)

    (tmp_path / "bad.yaml").write_text("id: bad\ntokens: []\n", encoding="utf-8")
    with pytest.raises(ThemeError, match="tokens"):
        list_theme_templates(tmp_path)

    (tmp_path / "bad.yaml").write_text("id: [", encoding="utf-8")
    with pytest.raises(ThemeError, match="Invalid theme YAML"):
        list_theme_templates(tmp_path)
