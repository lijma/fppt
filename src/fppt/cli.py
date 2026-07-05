"""fppt CLI entry point."""

from __future__ import annotations

import json
from pathlib import Path

import click

from fppt import __version__
from fppt.adapters import ADAPTERS, SUPPORTED_AGENTS
from fppt.project import (
    ProjectError,
    create_project,
    init_workspace,
    list_projects,
    resolve_project,
)

PROJECT_DIR_HELP = "Workspace root directory. Defaults to the current directory; fppt only uses <root>/.fppt and never searches ~/.fppt."


def _resolve_project(workspace: Path, project: str | None) -> Path:
    try:
        return resolve_project(workspace.resolve(), project).path
    except ProjectError as exc:
        click.secho(f"⚠ {exc}", fg="yellow", err=True)
        raise SystemExit(1) from exc


def _display_path(path: Path, root: Path) -> str:
    return str(path.relative_to(root)) if path.is_relative_to(root) else str(path)


@click.group()
@click.version_option(__version__, prog_name="fppt")
def main():
    """fppt — YAML-first HTML presentation decks.

    fppt always works from the current workspace root: ./.fppt.
    It does not read or search ~/.fppt.

    \b
    Typical flow:
      fppt init
      fppt project create my-talk --title "My Talk"
      fppt theme list
      fppt deck init my-talk --project my-talk
      fppt deck validate my-talk --project my-talk
      fppt deck build my-talk --project my-talk
      fppt deck check my-talk --project my-talk
    """


@main.command()
@click.option("--project-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), default=".", help=PROJECT_DIR_HELP)
def init(project_dir: Path):
    """Initialize a .fppt workspace."""
    root = project_dir.resolve()
    if (root / ".fppt").exists():
        click.secho("⚠ .fppt/ already exists, skipping initialization.", fg="yellow")
        return
    init_workspace(root)
    click.secho("✓ fppt workspace initialized", fg="green", bold=True)
    click.echo(".fppt/")
    click.echo("Next: fppt project create <deck-topic>")


@main.command()
@click.argument("agent", type=click.Choice(SUPPORTED_AGENTS, case_sensitive=False))
@click.option("--project-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), default=".", help=PROJECT_DIR_HELP)
def enable(agent: str, project_dir: Path):
    """Install fppt deck skill into an AI agent platform."""
    root = project_dir.resolve()
    created = ADAPTERS[agent]().install(root)
    click.secho(f"✓ fppt skills installed for {agent}", fg="green", bold=True)
    for path in created:
        click.echo(path.relative_to(root))


@main.group()
def project():
    """Manage projects inside .fppt."""


@project.command("list")
@click.option("--project-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), default=".", help=PROJECT_DIR_HELP)
@click.option("--json-output", is_flag=True, default=False)
def project_list(project_dir: Path, json_output: bool):
    """List fppt projects."""
    root = project_dir.resolve()
    try:
        rows = [
            {"name": item.name, "title": item.title, "path": str(item.path.relative_to(root))}
            for item in list_projects(root)
        ]
    except ProjectError as exc:
        click.secho(f"⚠ {exc}", fg="yellow", err=True)
        raise SystemExit(1) from exc
    if json_output:
        click.echo(json.dumps({"projects": rows}, indent=2, ensure_ascii=False))
        return
    if not rows:
        click.echo("No projects found. Run 'fppt project create <name>'.")
        return
    for row in rows:
        click.echo(f"  {row['name']}  {row['title']}")


@project.command("create")
@click.argument("name")
@click.option("--title", default="")
@click.option("--project-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), default=".", help=PROJECT_DIR_HELP)
def project_create(name: str, title: str, project_dir: Path):
    """Create an fppt project."""
    root = project_dir.resolve()
    try:
        created = create_project(root, name, title=title or None)
    except (ProjectError, FileExistsError) as exc:
        click.secho(f"⚠ {exc}", fg="yellow", err=True)
        raise SystemExit(1) from exc
    click.secho(f"✓ Project '{created.name}' created", fg="green", bold=True)
    click.echo(created.path.relative_to(root))


@project.command("info")
@click.option("--project", "project_name", default=None)
@click.option("--project-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), default=".", help=PROJECT_DIR_HELP)
def project_info(project_name: str | None, project_dir: Path):
    """Show resolved fppt project paths."""
    root = project_dir.resolve()
    try:
        item = resolve_project(root, project_name)
    except ProjectError as exc:
        click.secho(f"⚠ {exc}", fg="yellow", err=True)
        raise SystemExit(1) from exc
    click.echo(f"name: {item.name}")
    click.echo(f"deck: {item.deck_dir.relative_to(root)}")


@main.group()
def deck():
    """Manage presentation decks.

    Deck commands read YAML from:
      .fppt/projects/<project>/decks/<deck-id>.yaml

    Always pass --project when multiple projects exist.
    """


@deck.command("init")
@click.argument("deck_id")
@click.option("--project", "project_name", default=None, help="Project name/slug under .fppt/projects/.")
@click.option("--project-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), default=".", help=PROJECT_DIR_HELP)
def deck_init_cmd(deck_id: str, project_name: str | None, project_dir: Path):
    """Create .fppt/projects/PROJECT/decks/DECK_ID.yaml."""
    from fppt.deck import deck_init

    root = project_dir.resolve()
    project_path = _resolve_project(root, project_name)
    try:
        path = deck_init(project_path, deck_id)
    except (FileExistsError, RuntimeError) as exc:
        click.secho(f"⚠ {exc}", fg="yellow", err=True)
        raise SystemExit(1) from exc
    click.secho(f"✓ Deck '{deck_id}' created", fg="green", bold=True)
    click.echo(path.relative_to(root))


@deck.command("validate")
@click.argument("deck_id")
@click.option("--project", "project_name", default=None, help="Project name/slug under .fppt/projects/.")
@click.option("--project-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), default=".", help=PROJECT_DIR_HELP)
def deck_validate_cmd(deck_id: str, project_name: str | None, project_dir: Path):
    """Validate deck YAML.

    \b
    Usage:
      fppt deck validate DECK_ID --project PROJECT
    """
    from fppt.deck import deck_validate

    root = project_dir.resolve()
    errors, warnings = deck_validate(_resolve_project(root, project_name), deck_id)
    for warning in warnings:
        click.secho(f"  ⚠ {warning}", fg="yellow")
    for error in errors:
        click.secho(f"  ✗ {error}", fg="red")
    if errors:
        raise SystemExit(1)
    click.secho("✓ deck source is valid", fg="green", bold=True)


@deck.command("build")
@click.argument("deck_id")
@click.option("--project", "project_name", default=None, help="Project name/slug under .fppt/projects/.")
@click.option("--project-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), default=".", help=PROJECT_DIR_HELP)
def deck_build_cmd(deck_id: str, project_name: str | None, project_dir: Path):
    """Build static shell and presentation pages from deck YAML.

    \b
    Usage:
      fppt deck build DECK_ID --project PROJECT
    """
    from fppt.deck import deck_build

    root = project_dir.resolve()
    try:
        path = deck_build(_resolve_project(root, project_name), deck_id)
    except RuntimeError as exc:
        click.secho(f"⚠ {exc}", fg="yellow", err=True)
        raise SystemExit(1) from exc
    click.secho(f"✓ Deck '{deck_id}' built", fg="green", bold=True)
    click.echo(path.relative_to(root))


@deck.command("check")
@click.argument("deck_id")
@click.option("--project", "project_name", default=None, help="Project name/slug under .fppt/projects/.")
@click.option("--project-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), default=".", help=PROJECT_DIR_HELP)
def deck_check_cmd(deck_id: str, project_name: str | None, project_dir: Path):
    """Check deck source and build output.

    \b
    Usage:
      fppt deck check DECK_ID --project PROJECT
    """
    from fppt.deck import deck_check

    root = project_dir.resolve()
    errors, warnings = deck_check(_resolve_project(root, project_name), deck_id)
    for warning in warnings:
        click.secho(f"  ⚠ {warning}", fg="yellow")
    for error in errors:
        click.secho(f"  ✗ {error}", fg="red")
    if errors:
        raise SystemExit(1)
    click.secho("✓ deck check passed", fg="green", bold=True)


@main.group()
def theme():
    """Manage fppt theme prompt templates."""


@theme.command("list")
@click.option("--project-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), default=".", help=PROJECT_DIR_HELP)
@click.option("--json-output", is_flag=True, default=False)
def theme_list_cmd(project_dir: Path, json_output: bool):
    """List fppt package and workspace theme prompt templates."""
    from fppt.theme import list_available_theme_templates

    root = project_dir.resolve()
    workspace_root = root if (root / ".fppt").exists() else None
    templates = list_available_theme_templates(workspace_root)
    rows = [
        {
            "id": template.id,
            "label": template.label,
            "prompt": template.prompt,
            "path": _display_path(template.path, root) if template.path else "",
        }
        for template in templates
    ]
    if json_output:
        click.echo(json.dumps({"themes": rows}, indent=2, ensure_ascii=False))
        return
    for row in rows:
        click.echo(f"  {row['id']}  {row['label']}")


@theme.command("create")
@click.argument("theme_id")
@click.option("--label", default="")
@click.option("--prompt", default="")
@click.option("--project-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), default=".", help=PROJECT_DIR_HELP)
def theme_create_cmd(theme_id: str, label: str, prompt: str, project_dir: Path):
    """Create a custom workspace theme prompt template."""
    from fppt.theme import ThemeError, create_theme_template, workspace_themes_dir

    root = project_dir.resolve()
    try:
        init_workspace_path = root / ".fppt"
        if not init_workspace_path.exists():
            raise ProjectError(".fppt/ not found. Run 'fppt init' first.")
        path = create_theme_template(theme_id, label=label, prompt=prompt, theme_root=workspace_themes_dir(root))
    except (FileExistsError, ThemeError) as exc:
        click.secho(f"⚠ {exc}", fg="yellow", err=True)
        raise SystemExit(1) from exc
    except ProjectError as exc:
        click.secho(f"⚠ {exc}", fg="yellow", err=True)
        raise SystemExit(1) from exc
    click.secho(f"✓ Theme '{theme_id}' created", fg="green", bold=True)
    click.echo(_display_path(path, root))


@main.group()
def preference():
    """Manage workspace-level presentation preferences."""


@preference.command("list")
@click.option("--project-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), default=".", help=PROJECT_DIR_HELP)
@click.option("--json-output", is_flag=True, default=False)
def preference_list_cmd(project_dir: Path, json_output: bool):
    """List remembered user preferences."""
    from fppt.preference import PreferenceError, list_preferences

    root = project_dir.resolve()
    try:
        rows = [
            {"id": item.id, "text": item.text, "created_at": item.created_at}
            for item in list_preferences(root)
        ]
    except (PreferenceError, ProjectError) as exc:
        click.secho(f"⚠ {exc}", fg="yellow", err=True)
        raise SystemExit(1) from exc
    if json_output:
        click.echo(json.dumps({"preferences": rows}, indent=2, ensure_ascii=False))
        return
    if not rows:
        click.echo("No preferences found. Run 'fppt preference add <text>'.")
        return
    for row in rows:
        click.echo(f"  {row['id']}  {row['text']}")


@preference.command("add")
@click.argument("text")
@click.option("--project-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), default=".", help=PROJECT_DIR_HELP)
def preference_add_cmd(text: str, project_dir: Path):
    """Add a workspace-level presentation preference."""
    from fppt.preference import PreferenceError, add_preference

    root = project_dir.resolve()
    try:
        created = add_preference(root, text)
    except (PreferenceError, ProjectError) as exc:
        click.secho(f"⚠ {exc}", fg="yellow", err=True)
        raise SystemExit(1) from exc
    click.secho(f"✓ Preference '{created.id}' added", fg="green", bold=True)
    click.echo(created.text)


@preference.command("delete")
@click.argument("preference_id")
@click.option("--project-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), default=".", help=PROJECT_DIR_HELP)
def preference_delete_cmd(preference_id: str, project_dir: Path):
    """Delete a workspace-level presentation preference."""
    from fppt.preference import PreferenceError, delete_preference

    root = project_dir.resolve()
    try:
        deleted = delete_preference(root, preference_id)
    except (PreferenceError, ProjectError) as exc:
        click.secho(f"⚠ {exc}", fg="yellow", err=True)
        raise SystemExit(1) from exc
    click.secho(f"✓ Preference '{deleted.id}' deleted", fg="green", bold=True)


if __name__ == "__main__":  # pragma: no cover
    main()
