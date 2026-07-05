"""Tests for fppt.project."""

import json

import pytest

from fppt.project import (
    FpptProject,
    ProjectError,
    create_project,
    ensure_workspace,
    init_workspace,
    list_projects,
    load_project_metadata,
    projects_csv_path,
    projects_dir,
    resolve_project,
    slugify_project_name,
    workspace_dir,
)


def test_workspace_helpers(tmp_path):
    assert workspace_dir(tmp_path) == tmp_path / ".fppt"
    assert projects_dir(tmp_path) == tmp_path / ".fppt" / "projects"
    assert projects_csv_path(tmp_path) == tmp_path / ".fppt" / "projects.csv"


def test_project_model(tmp_path):
    project = FpptProject("demo", tmp_path / "demo", "Demo")
    assert project.deck_dir == tmp_path / "demo"


def test_slugify_project_name():
    assert slugify_project_name(" Sales Deck ") == "sales-deck"
    with pytest.raises(ProjectError, match="empty"):
        slugify_project_name(" ")


def test_init_workspace(tmp_path):
    workspace = init_workspace(tmp_path)
    assert workspace == tmp_path / ".fppt"
    assert (tmp_path / ".fppt" / "config.json").exists()
    assert (tmp_path / ".fppt" / "projects").is_dir()
    assert projects_csv_path(tmp_path).read_text(encoding="utf-8") == "name,title,created_at\n"
    assert not (tmp_path / ".fppt" / "projects" / "default").exists()
    assert "build" in (tmp_path / ".fppt" / ".gitignore").read_text(encoding="utf-8")


def test_init_workspace_rejects_existing(tmp_path):
    init_workspace(tmp_path)
    with pytest.raises(FileExistsError, match="already exists"):
        init_workspace(tmp_path)


def test_ensure_workspace_requires_init(tmp_path):
    with pytest.raises(ProjectError, match="fppt init"):
        ensure_workspace(tmp_path)


def test_create_project_and_index(tmp_path):
    init_workspace(tmp_path)
    project = create_project(tmp_path, "Partner Deck", title="Partner Deck")
    assert project.name == "partner-deck"
    meta = json.loads((project.path / "project.json").read_text(encoding="utf-8"))
    assert meta["title"] == "Partner Deck"
    assert "partner-deck" in projects_csv_path(tmp_path).read_text(encoding="utf-8")
    assert not (project.path / "themes").exists()


def test_create_project_errors(tmp_path):
    with pytest.raises(ProjectError, match="fppt init"):
        create_project(tmp_path, "demo")
    init_workspace(tmp_path)
    create_project(tmp_path, "demo")
    with pytest.raises(FileExistsError, match="demo"):
        create_project(tmp_path, "demo")


def test_list_projects_discovers_filesystem_project(tmp_path):
    init_workspace(tmp_path)
    orphan = projects_dir(tmp_path) / "orphan"
    orphan.mkdir(parents=True)
    (orphan / "project.json").write_text('{"title":"Orphan"}', encoding="utf-8")
    assert [project.name for project in list_projects(tmp_path)] == ["orphan"]


def test_list_projects_without_index_file(tmp_path):
    (tmp_path / ".fppt" / "projects" / "orphan").mkdir(parents=True)
    assert [project.name for project in list_projects(tmp_path)] == ["orphan"]


def test_list_projects_skips_missing_index_rows(tmp_path):
    init_workspace(tmp_path)
    projects_csv_path(tmp_path).write_text(
        "name,title,created_at\nmissing,Missing,today\n",
        encoding="utf-8",
    )
    assert list_projects(tmp_path) == []


def test_resolve_project_variants(tmp_path):
    init_workspace(tmp_path)
    create_project(tmp_path, "Agent Skill Deck", title="Agent Skill Deck")
    assert resolve_project(tmp_path).name == "agent-skill-deck"
    assert resolve_project(tmp_path, "Agent Skill Deck").name == "agent-skill-deck"
    with pytest.raises(ProjectError, match="not found"):
        resolve_project(tmp_path, "missing")


def test_resolve_single_non_default_and_multiple_error(tmp_path):
    init_workspace(tmp_path)
    create_project(tmp_path, "alpha")
    assert resolve_project(tmp_path).name == "alpha"
    create_project(tmp_path, "beta")
    with pytest.raises(ProjectError, match="Multiple"):
        resolve_project(tmp_path)


def test_resolve_requires_project(tmp_path):
    (tmp_path / ".fppt" / "projects").mkdir(parents=True)
    (tmp_path / ".fppt" / "projects.csv").write_text("name,title,created_at\n", encoding="utf-8")
    with pytest.raises(ProjectError, match="No fppt projects"):
        resolve_project(tmp_path)


def test_load_project_metadata(tmp_path):
    assert load_project_metadata(tmp_path) == {}
    (tmp_path / "project.json").write_text("{bad", encoding="utf-8")
    with pytest.raises(ProjectError, match="Invalid"):
        load_project_metadata(tmp_path)
