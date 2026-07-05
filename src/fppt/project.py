"""fppt workspace project model."""

from __future__ import annotations

import csv
import datetime
import json
import re
from dataclasses import dataclass
from pathlib import Path

from fppt import __version__
WORKSPACE_NAME = ".fppt"
PROJECTS_CSV = "projects.csv"


class ProjectError(RuntimeError):
    """Raised for user-actionable fppt workspace failures."""


@dataclass(frozen=True)
class FpptProject:
    """A named presentation project inside an fppt workspace."""

    name: str
    path: Path
    title: str = ""

    @property
    def deck_dir(self) -> Path:
        return self.path


def slugify_project_name(name: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", name.strip().lower()).strip("-")
    if not slug:
        raise ProjectError("Project name cannot be empty.")
    return slug


def workspace_dir(root: Path) -> Path:
    return root / WORKSPACE_NAME


def projects_dir(root: Path) -> Path:
    return workspace_dir(root) / "projects"


def projects_csv_path(root: Path) -> Path:
    return workspace_dir(root) / PROJECTS_CSV


def ensure_workspace(root: Path) -> Path:
    workspace = workspace_dir(root)
    if not workspace.exists():
        raise ProjectError(".fppt/ not found. Run 'fppt init' first.")
    return workspace


def init_workspace(root: Path) -> Path:
    from fppt.preference import ensure_preference_store

    workspace = workspace_dir(root)
    if workspace.exists():
        raise FileExistsError(".fppt/ already exists")
    workspace.mkdir(parents=True)
    projects_dir(root).mkdir(parents=True)
    (workspace / "config.json").write_text(
        json.dumps({"version": __version__, "schema": 1, "workspace": "fppt"}, indent=2) + "\n",
        encoding="utf-8",
    )
    (workspace / ".gitignore").write_text(
        "# Generated decks\n/projects/*/build/\n",
        encoding="utf-8",
    )
    _write_projects_index(root, [])
    ensure_preference_store(root)
    return workspace


def create_project(root: Path, name: str, *, title: str | None = None) -> FpptProject:
    ensure_workspace(root)
    slug = slugify_project_name(name)
    path = projects_dir(root) / slug
    if path.exists():
        raise FileExistsError(f"Project '{slug}' already exists.")
    for subdir in (path / "decks", path / "build"):
        subdir.mkdir(parents=True, exist_ok=True)
    metadata = {
        "version": 1,
        "name": slug,
        "title": title or slug,
        "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    }
    (path / "project.json").write_text(
        json.dumps(metadata, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    _write_projects_index(root, _read_projects_index(root) + [metadata])
    return FpptProject(slug, path, str(metadata["title"]))


def list_projects(root: Path) -> list[FpptProject]:
    ensure_workspace(root)
    seen: set[str] = set()
    projects: list[FpptProject] = []
    for row in _read_projects_index(root):
        name = str(row.get("name", "")).strip()
        path = projects_dir(root) / name
        if name and name not in seen and path.exists():
            projects.append(FpptProject(name, path, str(row.get("title") or name)))
            seen.add(name)
    for path in sorted(projects_dir(root).glob("*")):
        if path.is_dir() and path.name not in seen:
            meta = load_project_metadata(path)
            projects.append(FpptProject(path.name, path, str(meta.get("title") or path.name)))
            seen.add(path.name)
    return sorted(projects, key=lambda project: project.name)


def resolve_project(root: Path, name: str | None = None) -> FpptProject:
    projects = list_projects(root)
    if not projects:
        raise ProjectError("No fppt projects found. Run 'fppt project create <name>'.")
    if name:
        slug = slugify_project_name(name)
        for project in projects:
            if project.name == slug:
                return project
        raise ProjectError(f"Project '{slug}' not found.")
    if len(projects) == 1:
        return projects[0]
    raise ProjectError("Multiple fppt projects found. Pass --project <name>.")


def load_project_metadata(project_path: Path) -> dict:
    metadata_path = project_path / "project.json"
    if not metadata_path.exists():
        return {}
    try:
        return json.loads(metadata_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ProjectError(f"Invalid {metadata_path}: {exc}") from exc


def _read_projects_index(root: Path) -> list[dict]:
    path = projects_csv_path(root)
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _write_projects_index(root: Path, rows: list[dict]) -> None:
    path = projects_csv_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = ["name", "title", "created_at"]
    deduped: dict[str, dict] = {}
    for row in rows:
        name = str(row.get("name", "")).strip()
        if name:
            deduped[name] = {field: str(row.get(field) or "") for field in fieldnames}
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(deduped.values())
