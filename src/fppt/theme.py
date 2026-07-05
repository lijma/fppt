"""fppt presentation theme templates.

Themes are package-level and workspace-level prompt templates plus render
tokens. AI agents choose and apply the prompt intent in deck YAML; the CLI reads
the same theme package to render deterministic static HTML.
"""

from __future__ import annotations

import re
import os
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import Any

import yaml


class ThemeError(RuntimeError):
    """Raised for user-actionable theme failures."""


@dataclass(frozen=True)
class ThemeTemplate:
    """A presentation theme template."""

    id: str
    label: str
    prompt: str
    tokens: dict[str, str]
    path: Path | None = None

    def to_public_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "label": self.label,
            "prompt": self.prompt,
            "tokens": self.tokens,
        }


def theme_id(value: str) -> str:
    clean = re.sub(r"[^a-zA-Z0-9_-]+", "-", value.strip().lower()).strip("-")
    if not clean:
        raise ThemeError("Theme id cannot be empty.")
    return clean


def package_themes_dir() -> Path:
    """Return the developer-managed fppt package theme directory."""
    return Path(str(resources.files("fppt").joinpath("themes")))


def configured_themes_dir() -> Path:
    """Return the active package/developer fppt theme library directory."""
    configured = os.environ.get("FPPT_THEME_DIR")
    return Path(configured).expanduser() if configured else package_themes_dir()


def workspace_themes_dir(workspace_root: Path) -> Path:
    return workspace_root / ".fppt" / "themes"


def project_workspace_root(project_dir: Path) -> Path | None:
    resolved = project_dir.resolve()
    if resolved.parent.name == "projects" and resolved.parent.parent.name == ".fppt":
        return resolved.parent.parent.parent
    return None


def themes_dir(theme_root: Path | None = None) -> Path:
    return theme_root or configured_themes_dir()


def theme_path(raw_id: str, theme_root: Path | None = None) -> Path:
    return themes_dir(theme_root) / f"{theme_id(raw_id)}.yaml"


def write_theme_template(template: ThemeTemplate, theme_root: Path | None = None) -> Path:
    path = theme_path(template.id, theme_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "version": 1,
        "id": template.id,
        "label": template.label,
        "prompt": template.prompt,
        "tokens": template.tokens,
    }
    path.write_text(yaml.safe_dump(payload, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return path


def create_theme_template(raw_id: str, *, label: str = "", prompt: str = "", theme_root: Path | None = None) -> Path:
    clean_id = theme_id(raw_id)
    path = theme_path(clean_id, theme_root)
    if path.exists():
        raise FileExistsError(f"Theme '{clean_id}' already exists.")
    resolved_prompt = prompt or "Describe the desired visual style, tone, layout, and presentation feel."
    template = ThemeTemplate(
        id=clean_id,
        label=label or clean_id.replace("-", " ").title(),
        prompt=resolved_prompt,
        tokens=infer_tokens_from_prompt(resolved_prompt),
    )
    return write_theme_template(template, theme_root)


def list_theme_templates(theme_root: Path | None = None) -> list[ThemeTemplate]:
    """Load fppt theme templates from the package theme directory."""
    paths = sorted(themes_dir(theme_root).glob("*.yaml"))
    return [_load_theme(path) for path in paths]


def list_workspace_theme_templates(workspace_root: Path) -> list[ThemeTemplate]:
    return list_theme_templates(workspace_themes_dir(workspace_root))


def list_available_theme_templates(workspace_root: Path | None = None) -> list[ThemeTemplate]:
    templates = list_theme_templates()
    if workspace_root is None:
        return templates
    by_id = {template.id: template for template in templates}
    for template in list_workspace_theme_templates(workspace_root):
        by_id[template.id] = template
    return sorted(by_id.values(), key=lambda template: template.id)


def load_theme_catalog(project_dir: Path | None = None, selected_ids: list[str] | None = None) -> list[dict[str, Any]]:
    workspace_root = project_workspace_root(project_dir) if project_dir else None
    templates = list_available_theme_templates(workspace_root)
    if selected_ids:
        wanted = {theme_id(item) for item in selected_ids}
        selected = [template for template in templates if template.id in wanted]
        if selected:
            templates = selected
    return [template.to_public_dict() for template in templates]


def infer_tokens_from_prompt(prompt: str) -> dict[str, str]:
    colors = list(dict.fromkeys(re.findall(r"#[0-9a-fA-F]{6}\b", prompt)))
    if not colors:
        return _keyword_tokens(prompt)
    primary = colors[0]
    light = max(colors, key=_luminance)
    dark = min(colors, key=_luminance)
    secondary = colors[2] if len(colors) >= 3 else primary
    return {
        "background": light,
        "foreground": dark,
        "muted": dark,
        "body": dark,
        "accent": primary,
        "hot": secondary,
        "panel": "#ffffff" if light.lower() == dark.lower() else light,
        "panelBorder": primary,
        "chipBg": light,
        "chipText": primary,
    }


def _keyword_tokens(prompt: str) -> dict[str, str]:
    normalized = prompt.lower()
    if any(keyword in normalized for keyword in ("ghibli", "miyazaki", "宫崎", "吉卜力", "水彩", "手绘")):
        return {
            "background": "linear-gradient(135deg,#f7efd2,#dcefc8 48%,#b8d8c6)",
            "foreground": "#314231",
            "muted": "#6f7e62",
            "body": "#41513d",
            "accent": "#78a85a",
            "hot": "#d79a56",
            "panel": "rgba(255,250,229,.72)",
            "panelBorder": "rgba(120,168,90,.38)",
            "chipBg": "rgba(255,246,202,.76)",
            "chipText": "#4f7d4f",
        }
    if any(keyword in normalized for keyword in ("warm", "editorial", "paper", "quiet", "calm", "柔和", "温暖", "淡雅")):
        return {
            "background": "#fbfaf7",
            "foreground": "#17202a",
            "muted": "#667085",
            "body": "#344054",
            "accent": "#1b8a8f",
            "hot": "#c2410c",
            "panel": "#ffffff",
            "panelBorder": "#d9e2e7",
            "chipBg": "#e8f5f6",
            "chipText": "#0f6f78",
        }
    return {}


def _luminance(hex_color: str) -> float:
    value = hex_color.lstrip("#")
    red = int(value[0:2], 16)
    green = int(value[2:4], 16)
    blue = int(value[4:6], 16)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def _load_theme(path: Path) -> ThemeTemplate:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        raise ThemeError(f"Invalid theme YAML {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ThemeError(f"Theme source must be a YAML mapping: {path}")
    clean_id = theme_id(str(data.get("id") or path.stem))
    prompt = str(data.get("prompt") or "")
    tokens = data.get("tokens", {})
    if not isinstance(tokens, dict):
        raise ThemeError(f"Theme tokens must be a mapping: {path}")
    resolved_tokens = {str(key): str(value) for key, value in tokens.items()}
    if not resolved_tokens:
        resolved_tokens = infer_tokens_from_prompt(prompt)
    return ThemeTemplate(
        id=clean_id,
        label=str(data.get("label") or clean_id.replace("-", " ").title()),
        prompt=prompt,
        tokens=resolved_tokens,
        path=path,
    )
