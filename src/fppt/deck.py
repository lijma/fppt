"""fppt deck artifact support.

The AI owns the point of view and YAML content. The CLI owns deterministic
structure validation, theme-aware rendering, static packaging, and quality gates.
"""

from __future__ import annotations

import datetime
import html
import json
import re
from copy import deepcopy
from pathlib import Path
from typing import Any

import yaml

from fppt.theme import load_theme_catalog


class DeckError(RuntimeError):
    """Raised for user-actionable deck failures."""


DECK_TEMPLATE = """\
version: 1
meta:
  title: "Untitled Deck"
  subtitle: ""
  author: ""
  language: en
requirements:
  - mece
  - theme
  - static-html
charts: {}
diagrams: {}
sections:
  - id: opening
    label: Opening
    meceRole: Set context and promise.
    slides:
      - id: cover
        variant: cover
        requirementTags: ["mece", "theme", "static-html"]
        title: "Untitled Deck"
        subtitle: "Write the point, then let FPPT render it."
        bullets: []
themes:
  - cyberpunk
  - paper
"""


SUPPORTED_VARIANTS = {
    "cover",
    "demo",
    "split",
    "content",
    "matrix",
    "diagram",
    "chart",
    "steps",
    "qa",
    "quote",
    "default",
    "checklist",
    "closing",
}


def _deck_dir(project_dir: Path) -> Path:
    return project_dir


def _decks_dir(project_dir: Path) -> Path:
    return _deck_dir(project_dir) / "decks"


def _build_dir(project_dir: Path) -> Path:
    return _deck_dir(project_dir) / "build"


def _authored_presentations_dir(project_dir: Path, deck_id: str) -> Path:
    return _deck_dir(project_dir) / "presentations" / _clean_deck_id(deck_id)


def _authored_presentation_path(project_dir: Path, deck_id: str, theme_id: str) -> Path:
    return _authored_presentations_dir(project_dir, deck_id) / f"{_clean_deck_id(theme_id)}.html"


def deck_init(project_dir: Path, deck_id: str) -> Path:
    """Create a deck YAML source file."""
    clean_id = _clean_deck_id(deck_id)
    path = _decks_dir(project_dir) / f"{clean_id}.yaml"
    if path.exists():
        raise FileExistsError(f"Deck '{clean_id}' already exists.")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(DECK_TEMPLATE, encoding="utf-8")
    return path


def deck_validate(project_dir: Path, deck_id: str) -> tuple[list[str], list[str]]:
    """Validate deck YAML as a presentation source of truth."""
    errors: list[str] = []
    warnings: list[str] = []
    data = _load_deck(project_dir, deck_id, errors)
    if data is None:
        return errors, warnings

    if "meta" not in data or not isinstance(data.get("meta"), dict):
        errors.append("missing required mapping: meta")
    if "sections" in data and not isinstance(data.get("sections"), list):
        errors.append("sections must be a list")
    if "slides" in data and not isinstance(data.get("slides"), list):
        errors.append("slides must be a list")
    if isinstance(data.get("slides"), list):
        for index, slide in enumerate(data["slides"]):
            if not isinstance(slide, dict):
                errors.append(f"slides[{index}] must be a mapping")

    deck = _normalize_deck(data)
    meta = deck["meta"]
    if isinstance(meta, dict) and not meta.get("title"):
        errors.append("meta.title is required")
    if isinstance(meta, dict) and not meta.get("author"):
        warnings.append("meta.author is empty; add a speaker or team name")
    if isinstance(meta, dict) and not meta.get("language"):
        warnings.append("meta.language is empty; defaulting to en is recommended")

    _validate_sections(deck, errors, warnings)
    _validate_slides(deck, errors, warnings)
    _validate_requirements(deck, errors, warnings)
    _validate_assets(deck, errors)
    return errors, warnings


def deck_build(project_dir: Path, deck_id: str) -> Path:
    """Build a static FPPT shell plus presentation pages from YAML."""
    errors, _ = deck_validate(project_dir, deck_id)
    if errors:
        raise DeckError("; ".join(errors))

    source = deck_source_path(project_dir, deck_id)
    deck = _normalize_deck(yaml.safe_load(source.read_text(encoding="utf-8")) or {})
    selected_themes = deck.get("themes") if isinstance(deck.get("themes"), list) else None
    theme_catalog = load_theme_catalog(project_dir, selected_themes)
    deck["themes"] = [str(theme["id"]) for theme in theme_catalog]
    clean_id = _clean_deck_id(deck_id)
    out_dir = _build_dir(project_dir) / clean_id
    out_dir.mkdir(parents=True, exist_ok=True)
    presentations_dir = out_dir / "presentations"
    presentations_dir.mkdir(parents=True, exist_ok=True)

    manifest = _build_manifest(deck, theme_catalog)
    for theme in theme_catalog:
        presentation_path = presentations_dir / f"{_clean_deck_id(str(theme['id']))}.html"
        authored_path = _authored_presentation_path(project_dir, deck_id, str(theme["id"]))
        if authored_path.exists():
            presentation = _render_authored_presentation_html(
                authored_path.read_text(encoding="utf-8"),
                deck,
                theme,
                manifest,
            )
        else:
            presentation = _render_presentation_html(deck, theme)
        presentation_path.write_text(presentation, encoding="utf-8")

    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    out_path = out_dir / "index.html"
    out_path.write_text(_render_shell_html(manifest), encoding="utf-8")
    return out_path


def deck_check(project_dir: Path, deck_id: str) -> tuple[list[str], list[str]]:
    """Check deck source and built HTML quality gates."""
    errors, warnings = deck_validate(project_dir, deck_id)
    if errors:
        return errors, warnings

    out_dir = _build_dir(project_dir) / _clean_deck_id(deck_id)
    shell_path = out_dir / "index.html"
    manifest_path = out_dir / "manifest.json"
    if not shell_path.exists():
        errors.append("static deck not built — run 'fppt deck build' first")
        return errors, warnings
    if not manifest_path.exists():
        errors.append("static deck missing manifest.json")
        return errors, warnings

    shell_text = shell_path.read_text(encoding="utf-8")
    shell_fragments = [
        'class="presentation-app"',
        'class="slide-navigator"',
        'id="presentButton"',
        'id="exitPresentButton"',
        'id="exportPdfButton"',
        'data-fppt-artifact="shell"',
        'id="presentationFrame"',
        "shellI18n",
        "requestFullscreen",
    ]
    for fragment in shell_fragments:
        if fragment not in shell_text:
            errors.append(f"static shell missing runtime fragment: {fragment}")
    if 'class="deck-stage"' in shell_text:
        errors.append("static shell must not contain presentation deck-stage markup")

    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        errors.append(f"static deck manifest is invalid JSON: {exc}")
        return errors, warnings

    deck = _normalize_deck(yaml.safe_load(deck_source_path(project_dir, deck_id).read_text(encoding="utf-8")) or {})
    themes = manifest.get("themes") if isinstance(manifest, dict) else []
    if not isinstance(themes, list) or not themes:
        errors.append("static deck manifest must include themes")
        return errors, warnings
    for theme in themes:
        if not isinstance(theme, dict):
            errors.append("static deck manifest theme entries must be mappings")
            continue
        presentation_path = out_dir / str(theme.get("path") or "")
        if not presentation_path.exists():
            errors.append(f"static deck missing presentation page: {theme.get('path')}")
            continue
        presentation_text = presentation_path.read_text(encoding="utf-8")
        is_authored = 'data-fppt-renderer="authored"' in presentation_text
        presentation_fragments = [
            'data-fppt-artifact="presentation"',
        ]
        if not _has_window_assignment(presentation_text, "__FPPT_DECK__"):
            errors.append(f"presentation {theme.get('id')} missing injected deck data")
        if not _has_window_assignment(presentation_text, "__FPPT_THEME__"):
            errors.append(f"presentation {theme.get('id')} missing injected theme data")
        if is_authored and not _has_window_assignment(presentation_text, "__FPPT_MANIFEST__"):
            errors.append(f"presentation {theme.get('id')} missing injected manifest data")
        if not is_authored:
            presentation_fragments.extend(['class="deck-stage"', "fitSlide"])
        elif "location.hash" not in presentation_text:
            errors.append(f"presentation {theme.get('id')} missing hash navigation support")
        elif "hashchange" not in presentation_text:
            errors.append(f"presentation {theme.get('id')} missing hashchange navigation support")
        for fragment in presentation_fragments:
            if fragment not in presentation_text:
                errors.append(f"presentation {theme.get('id')} missing runtime fragment: {fragment}")
        if 'class="presentation-app"' in presentation_text:
            errors.append(f"presentation {theme.get('id')} must not contain shell presentation-app markup")
        if str(theme.get("id") or "") not in presentation_text:
            errors.append(f"presentation {theme.get('id')} missing theme id")
        if not is_authored:
            warnings.append(
                f"presentation {theme.get('id')} used generic fallback renderer; "
                f"create presentations/{_clean_deck_id(deck_id)}/{_clean_deck_id(str(theme.get('id') or 'theme'))}.html for production decks"
            )
    for slide in deck["slides"]:
        packaged_id = json.dumps(str(slide["id"]))
        for theme in themes:
            if not isinstance(theme, dict):
                continue
            presentation_path = out_dir / str(theme.get("path") or "")
            if presentation_path.exists() and packaged_id not in presentation_path.read_text(encoding="utf-8"):
                errors.append(f"presentation {theme.get('id')} missing packaged slide data: {slide['id']}")
    return errors, warnings


def deck_source_path(project_dir: Path, deck_id: str) -> Path:
    return _decks_dir(project_dir) / f"{_clean_deck_id(deck_id)}.yaml"


def _clean_deck_id(deck_id: str) -> str:
    clean = deck_id.strip().replace(" ", "-")
    if not clean:
        raise DeckError("Deck id cannot be empty.")
    return clean


def _load_deck(project_dir: Path, deck_id: str, errors: list[str]) -> dict | None:
    path = deck_source_path(project_dir, deck_id)
    if not path.exists():
        errors.append(f"deck source not found: {path}")
        return None
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        errors.append(f"YAML parse error in deck source: {exc}")
        return None
    if not isinstance(data, dict):
        errors.append("deck source must be a YAML mapping")
        return None
    return data


def _normalize_deck(data: dict) -> dict:
    """Return a canonical deck with generated flat slides from MECE sections."""
    deck = deepcopy(data)
    deck.setdefault("meta", {})
    deck.setdefault("requirements", [])
    deck.setdefault("charts", {})
    deck.setdefault("diagrams", {})
    deck.setdefault("themes", ["cyberpunk", "paper"])

    sections = deck.get("sections")
    raw_slides = deck.get("slides")
    if not isinstance(sections, list):
        sections = []
    if isinstance(raw_slides, list) and raw_slides:
        if not sections:
            sections = [{"id": "main", "label": "Main", "meceRole": "Default section for flat slide YAML.", "slides": []}]
        slides = [dict(slide) for slide in raw_slides if isinstance(slide, dict)]
        for slide in slides:
            slide.setdefault("section", sections[0].get("id") if sections and isinstance(sections[0], dict) else "main")
    else:
        slides = []
        for section in sections:
            if not isinstance(section, dict):
                continue
            section_id = str(section.get("id") or "section")
            for slide in section.get("slides") or []:
                if isinstance(slide, dict):
                    normalized = dict(slide)
                    normalized["section"] = section_id
                    slides.append(normalized)
                else:
                    slides.append(slide)
    if isinstance(raw_slides, list) and raw_slides and sections:
        section_slides: dict[str, list[dict]] = {str(section.get("id")): [] for section in sections if isinstance(section, dict)}
        for slide in slides:
            section_slides.setdefault(str(slide.get("section")), []).append(slide)
        for section in sections:
            if isinstance(section, dict):
                section["slides"] = section_slides.get(str(section.get("id")), section.get("slides") or [])
    deck["sections"] = sections
    deck["slides"] = slides
    return deck


def _validate_sections(deck: dict, errors: list[str], warnings: list[str]) -> None:
    sections = deck.get("sections")
    if not isinstance(sections, list) or not sections:
        errors.append("Deck must define MECE sections.")
        return
    seen: set[str] = set()
    for index, section in enumerate(sections):
        if not isinstance(section, dict):
            errors.append(f"sections[{index}] must be a mapping")
            continue
        section_id = section.get("id")
        if not section_id:
            errors.append(f"sections[{index}].id is required")
            continue
        if section_id in seen:
            errors.append(f"duplicate section id: {section_id}")
        seen.add(str(section_id))
        if not section.get("label"):
            errors.append(f"Section {section_id} must have a label.")
        if not section.get("meceRole"):
            warnings.append(f"Section {section_id} should explain its MECE role.")
        if not isinstance(section.get("slides", []), list):
            errors.append(f"Section {section_id}.slides must be a list.")


def _validate_slides(deck: dict, errors: list[str], warnings: list[str]) -> None:
    slides = deck.get("slides")
    if not isinstance(slides, list):
        errors.append("slides must be a list")
        return
    if not slides:
        errors.append("slides list is empty")
        return
    seen: set[str] = set()
    section_ids = {str(section.get("id")) for section in deck["sections"] if isinstance(section, dict) and section.get("id")}
    for index, slide in enumerate(slides):
        if not isinstance(slide, dict):
            errors.append(f"slides[{index}] must be a mapping")
            continue
        slide_id = slide.get("id")
        if not slide_id:
            errors.append(f"slides[{index}].id is required")
            continue
        if slide_id in seen:
            errors.append(f"duplicate slide id: {slide_id}")
        seen.add(str(slide_id))
        if not slide.get("title"):
            warnings.append(f"slides[{index}] has no title")
        if slide.get("section") not in section_ids:
            errors.append(f"Slide {slide_id} references unknown section: {slide.get('section')}")
        variant = slide.get("variant") or slide.get("type") or "default"
        if variant not in SUPPORTED_VARIANTS:
            errors.append(
                f"Slide {slide_id} uses unknown variant '{variant}'. "
                f"Use one of: {', '.join(sorted(SUPPORTED_VARIANTS))}."
            )
        if any(key in slide for key in ("speakerPrompt", "presenterPrompt", "internalPrompt")):
            errors.append(f"Slide {slide_id} contains speaker/internal prompt fields; keep end-user content clean.")
        if variant in {"diagram"} and not slide.get("diagram"):
            warnings.append(f"Slide {slide_id} is diagram variant but has no diagram reference.")
    if len(slides) < 5:
        warnings.append("Deck has fewer than 5 slides; pacing may be too compressed.")


def _validate_requirements(deck: dict, errors: list[str], warnings: list[str]) -> None:
    requirements = deck.get("requirements")
    if requirements is None:
        return
    if not isinstance(requirements, list):
        errors.append("requirements must be a list")
        return
    tags = {
        str(tag)
        for slide in deck.get("slides", [])
        if isinstance(slide, dict)
        for tag in slide.get("requirementTags", []) or []
    }
    missing = [str(requirement) for requirement in requirements if str(requirement) not in tags]
    for requirement in missing:
        errors.append(f"Requirement is not covered by any slide: {requirement}")
    if not requirements:
        warnings.append("requirements is empty; add coverage tags for quality gates.")


def _validate_assets(deck: dict, errors: list[str]) -> None:
    charts = deck.get("charts") if isinstance(deck.get("charts"), dict) else {}
    diagrams = deck.get("diagrams") if isinstance(deck.get("diagrams"), dict) else {}
    for slide in deck.get("slides", []):
        if not isinstance(slide, dict):
            continue
        if slide.get("chart") and slide["chart"] not in charts:
            errors.append(f"Slide {slide.get('id')} references missing chart {slide['chart']}.")
        if slide.get("diagram") and slide["diagram"] not in diagrams and "flowchart" not in str(slide["diagram"]):
            errors.append(f"Slide {slide.get('id')} references missing diagram {slide['diagram']}.")


def _render_static_html(deck: dict, theme_catalog: list[dict] | None = None) -> str:
    """Render the neutral FPPT shell.

    Kept for compatibility with older tests/imports; deck_build now writes the
    shell and theme-specific presentation pages as separate artifacts.
    """
    deck = _normalize_deck(deck)
    meta = deck["meta"] if isinstance(deck.get("meta"), dict) else {}
    if theme_catalog is None:
        theme_catalog = load_theme_catalog()
    return _render_shell_html(_build_manifest(deck, theme_catalog))


def _build_manifest(deck: dict, theme_catalog: list[dict]) -> dict:
    meta = deck["meta"] if isinstance(deck.get("meta"), dict) else {}
    themes = [
        {
            "id": str(theme["id"]),
            "label": str(theme.get("label") or theme["id"]),
            "path": f"presentations/{_clean_deck_id(str(theme['id']))}.html",
        }
        for theme in theme_catalog
        if isinstance(theme, dict) and theme.get("id")
    ]
    return {
        "version": 1,
        "title": str(meta.get("title") or "Untitled Deck"),
        "subtitle": str(meta.get("subtitle") or ""),
        "author": str(meta.get("author") or ""),
        "language": str(meta.get("language") or "en"),
        "generatedAt": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "defaultTheme": themes[0]["id"] if themes else "",
        "themes": themes,
        "sections": [
            {
                "id": str(section.get("id")),
                "label": str(section.get("label") or section.get("id")),
                "slides": [
                    {
                        "id": str(slide.get("id")),
                        "title": str(slide.get("title") or slide.get("id")),
                        "variant": str(slide.get("variant") or slide.get("type") or "default"),
                    }
                    for slide in deck.get("slides", [])
                    if isinstance(slide, dict) and slide.get("section") == section.get("id")
                ],
            }
            for section in deck.get("sections", [])
            if isinstance(section, dict) and section.get("id")
        ],
    }


def _render_shell_html(manifest: dict) -> str:
    title = str(manifest.get("title") or "Untitled Deck")
    language = str(manifest.get("language") or "en")
    manifest_json = json.dumps(manifest, ensure_ascii=False).replace("</", "<\\/")
    return f"""<!doctype html>
<html lang="{_esc(language)}">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{_esc(title)} · FPPT</title>
  <style>{_SHELL_CSS}</style>
</head>
<body data-fppt-artifact="shell">
  <div class="presentation-app" id="presentationApp">
    <header class="app-toolbar">
      <div class="app-brand"><strong>FPPT</strong><span data-i18n="slogan">You bring the point. FPPT brings the presentation.</span></div>
      <div class="app-actions">
        <span class="app-status" id="appStatus">Preview</span>
        <label><span data-i18n="language">Language</span> <select id="languageSelect"><option value="en">EN</option><option value="zh">中文</option></select></label>
        <label><span data-i18n="theme">Theme</span> <select id="themeSelect"></select></label>
        <button id="exportPdfButton" type="button" data-i18n="exportPdf">Export PDF</button>
        <button id="presentButton" type="button" data-i18n="present">Present</button>
      </div>
    </header>
    <div class="app-workspace">
      <aside class="slide-navigator" id="slideNavigator" aria-label="Presentation outline"></aside>
      <main class="preview-shell">
        <iframe id="presentationFrame" class="presentation-frame" title="Presentation preview"></iframe>
      </main>
    </div>
  </div>
  <button class="exit-present" id="exitPresentButton" type="button" data-i18n="exit">Exit</button>
  <script>window.__FPPT_MANIFEST__ = {manifest_json};</script>
  <script>{_SHELL_JS}</script>
</body>
</html>
"""


def _render_presentation_html(deck: dict, theme: dict) -> str:
    deck = _normalize_deck(deck)
    meta = deck["meta"] if isinstance(deck.get("meta"), dict) else {}
    title = str(meta.get("title") or "Untitled Deck")
    language = str(meta.get("language") or "en")
    deck_json = json.dumps(deck, ensure_ascii=False).replace("</", "<\\/")
    theme_json = json.dumps(theme, ensure_ascii=False).replace("</", "<\\/")
    slides_html = _render_static_slides_html(deck, theme)
    return f"""<!doctype html>
<html lang="{_esc(language)}">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{_esc(title)}</title>
  <style>{_PRESENTATION_CSS}</style>
</head>
<body data-fppt-artifact="presentation">
  <div class="deck-viewport" id="deckViewport">
    <main class="deck-stage" id="deckStage">{slides_html}</main>
  </div>
  <div class="controls"><button id="prev" type="button">‹</button><span id="counter"></span><button id="next" type="button">›</button></div>
  <div class="progress"><div id="progress"></div></div>
  <script>window.__FPPT_DECK__ = {deck_json}; window.__FPPT_THEME__ = {theme_json};</script>
  <script src="https://cdn.jsdelivr.net/npm/mermaid@10/dist/mermaid.min.js"></script>
  <script src="https://cdn.jsdelivr.net/npm/apexcharts"></script>
  <script>{_PRESENTATION_JS}</script>
</body>
</html>
"""


def _render_static_slides_html(deck: dict, theme: dict) -> str:
    slides = deck.get("slides") if isinstance(deck.get("slides"), list) else []
    total = len(slides)
    rendered: list[str] = []
    for index, slide in enumerate(slides):
        if not isinstance(slide, dict):
            continue
        variant = str(slide.get("variant") or slide.get("type") or "default")
        heading_tag = "h1" if variant == "cover" else "h2"
        rendered.append(
            f"""<section class="slide" data-slide="{_esc(slide.get('id') or '')}" data-variant="{_esc(variant)}" aria-hidden="true">
  <div class="slide-chrome"><span>{_esc(_section_label(deck, slide.get("section")))}</span><span>FPPT</span></div>
  <header class="slide-header"><div class="eyebrow">{_esc(slide.get("eyebrow") or deck.get("meta", {}).get("subtitle") or "Presentation")}</div><{heading_tag}>{_esc(slide.get("title") or slide.get("id") or "")}</{heading_tag}></header>
  <div class="slide-body">{_render_static_slide_body(deck, slide)}</div>
  <footer class="slide-footer"><span>{_esc(deck.get("meta", {}).get("author") or "")}</span><span>{str(index + 1).zfill(2)} / {str(total).zfill(2)}</span></footer>
</section>"""
        )
    return "\n".join(rendered)


def _section_label(deck: dict, section_id: Any) -> str:
    for section in deck.get("sections", []):
        if isinstance(section, dict) and section.get("id") == section_id:
            return str(section.get("label") or section.get("id") or "")
    return str(section_id or "")


def _slide_items(slide: dict) -> list:
    for key in ("bullets", "points", "content"):
        value = slide.get(key)
        if isinstance(value, list):
            return value
    return []


def _render_static_list(items: list, css_class: str = "bullets") -> str:
    if not items:
        return ""
    values = []
    for item in items:
        if isinstance(item, dict):
            values.append(item.get("body") or item.get("title") or item.get("label") or "")
        else:
            values.append(item)
    return f'<ul class="{_esc(css_class)}">' + "".join(f"<li>{_esc(value)}</li>" for value in values) + "</ul>"


def _render_static_slide_body(deck: dict, slide: dict) -> str:
    variant = str(slide.get("variant") or slide.get("type") or "default")
    items = _slide_items(slide)
    if variant in {"steps", "checklist"}:
        steps = slide.get("steps") if isinstance(slide.get("steps"), list) else [{"title": item} for item in items]
        return '<div class="steps">' + "".join(
            f"""<article class="step-card"><strong>{_esc(step.get("n") or str(index + 1).zfill(2))}</strong><h3>{_esc(step.get("title") or step.get("label") or "")}</h3>{f'<p>{_esc(step.get("body"))}</p>' if step.get("body") else ''}</article>"""
            for index, step in enumerate(step for step in steps if isinstance(step, dict))
        ) + "</div>"
    if variant == "matrix":
        matrix_items = slide.get("items") if isinstance(slide.get("items"), list) else [{"label": item} for item in items]
        return '<div class="matrix">' + "".join(
            f"""<article class="info-card"><h3>{_esc(item.get("label") or item.get("title") or "")}</h3>{f'<p>{_esc(item.get("body"))}</p>' if item.get("body") else ''}</article>"""
            for item in matrix_items
            if isinstance(item, dict)
        ) + "</div>"
    if variant == "diagram":
        diagram = (deck.get("diagrams") or {}).get(slide.get("diagram")) or slide.get("diagram") or ""
        return f'<div class="diagram-box"><pre class="mermaid-source">{_esc(diagram)}</pre></div>{_render_static_list(items)}'
    if variant == "chart":
        chart = (deck.get("charts") or {}).get(slide.get("chart")) or slide.get("chartConfig") or slide.get("chart") or {}
        chart_json = json.dumps(chart, ensure_ascii=False).replace("</", "<\\/")
        return f"<div class=\"chart-box\" data-chart=\"{_esc(chart_json)}\"></div>{_render_static_list(items)}"
    if variant == "demo":
        code = "\n".join(str(line) for line in slide.get("code", []) or [])
        demo_steps = "".join(f"<span>{_esc(step)}</span>" for step in slide.get("demoSteps", []) or [])
        return f'<pre class="code-window">{_esc(code)}</pre><div class="demo-flow">{demo_steps}</div>{_render_static_list(items)}'
    if variant == "qa":
        questions = slide.get("questions") if isinstance(slide.get("questions"), list) else items
        return _render_static_list(questions, "questions")
    if variant == "quote":
        quote = slide.get("quote") or slide.get("body") or (items[0] if items else "")
        rest = items[1:] if items and quote == items[0] else items
        return f"<blockquote>{_esc(quote)}</blockquote>{_render_static_list(rest)}"
    lead = f"<p>{_esc(slide.get('subtitle') or slide.get('body'))}</p>" if slide.get("subtitle") or slide.get("body") else ""
    return lead + _render_static_list(items)


def _render_authored_presentation_html(source_html: str, deck: dict, theme: dict, manifest: dict) -> str:
    deck_json = json.dumps(deck, ensure_ascii=False).replace("</", "<\\/")
    theme_json = json.dumps(theme, ensure_ascii=False).replace("</", "<\\/")
    manifest_json = json.dumps(manifest, ensure_ascii=False).replace("</", "<\\/")
    rendered = (
        source_html.replace("{{FPPT_DECK_JSON}}", deck_json)
        .replace("{{FPPT_THEME_JSON}}", theme_json)
        .replace("{{FPPT_MANIFEST_JSON}}", manifest_json)
    )
    if 'data-fppt-artifact="presentation"' not in rendered:
        if re.search(r"<body\b", rendered, flags=re.IGNORECASE):
            rendered = re.sub(
                r"<body\b",
                '<body data-fppt-artifact="presentation"',
                rendered,
                count=1,
                flags=re.IGNORECASE,
            )
        else:
            rendered = f'<!doctype html><html><body data-fppt-artifact="presentation">{rendered}</body></html>'
    if 'data-fppt-renderer="authored"' not in rendered:
        rendered = re.sub(
            r"<body\b",
            '<body data-fppt-renderer="authored"',
            rendered,
            count=1,
            flags=re.IGNORECASE,
        )
    if not _has_window_assignment(rendered, "__FPPT_DECK__"):
        data_script = (
            f"<script>window.__FPPT_DECK__ = {deck_json}; "
            f"window.__FPPT_THEME__ = {theme_json}; "
            f"window.__FPPT_MANIFEST__ = {manifest_json};</script>"
        )
        if re.search(r"<body\b[^>]*>", rendered, flags=re.IGNORECASE):
            rendered = re.sub(
                r"(<body\b[^>]*>)",
                lambda match: match.group(1) + data_script,
                rendered,
                count=1,
                flags=re.IGNORECASE,
            )
        else:
            rendered += data_script
    return rendered


def _has_window_assignment(html_text: str, name: str) -> bool:
    return re.search(rf"window\.{re.escape(name)}\s*=", html_text) is not None


def _esc(value: Any) -> str:
    return html.escape(str(value), quote=True)


_SHELL_CSS = r"""
:root{--shell:#f6f7f9;--panel:#fff;--line:#e5e7eb;--ink:#1f2937;--muted:#6b7280;--accent:#2563eb}
*{box-sizing:border-box}body{margin:0;background:var(--shell);color:var(--ink);font-family:Inter,ui-sans-serif,system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
.presentation-app{min-height:100vh;display:grid;grid-template-rows:auto 1fr}.app-toolbar{height:58px;display:flex;align-items:center;justify-content:space-between;padding:0 18px;background:#fff;border-bottom:1px solid var(--line)}
.app-brand{display:flex;align-items:baseline;gap:10px}.app-brand strong{font-size:16px}.app-brand span,.app-status,label{font-size:12px;color:var(--muted)}.app-actions{display:flex;align-items:center;gap:12px}
select,button{height:32px;border:1px solid var(--line);border-radius:6px;background:#fff;color:var(--ink);padding:0 10px}button{cursor:pointer;font-weight:650}
.app-workspace{min-height:0;display:grid;grid-template-columns:300px minmax(0,1fr)}.slide-navigator{background:#fff;border-right:1px solid var(--line);overflow:auto;padding:14px 12px}
.outline-section{margin:0 0 18px}.outline-title{font-size:11px;text-transform:uppercase;color:var(--muted);font-weight:800;margin:12px 8px 7px;line-height:1.25}.thumb{width:100%;min-height:48px;text-align:left;display:grid;grid-template-columns:34px minmax(0,1fr);gap:8px;align-items:start;padding:9px 10px;border:1px solid transparent;border-radius:7px;background:transparent}.thumb.active{background:#eff6ff;border-color:#bfdbfe}.thumb-index{font-size:11px;color:var(--muted);font-weight:800;line-height:1.45}.thumb-title{display:block;font-size:13px;color:var(--ink);font-weight:720;line-height:1.25;overflow-wrap:anywhere}.thumb-meta{display:block;font-size:11px;color:var(--muted);line-height:1.25;margin-top:2px}
.preview-shell{min-width:0;padding:24px;overflow:hidden}.presentation-frame{display:block;width:100%;height:100%;min-height:calc(100vh - 106px);border:1px solid var(--line);border-radius:8px;background:#111;box-shadow:0 18px 48px rgba(15,23,42,.14)}
.exit-present{position:fixed;right:18px;top:18px;z-index:20;display:none;background:rgba(255,255,255,.94)}body.presenting .app-toolbar,body.presenting .slide-navigator{display:none}body.presenting .app-workspace{display:block}body.presenting .preview-shell{padding:0;height:100vh}.presentation-frame:fullscreen{border:0;border-radius:0}.presentation-frame:-webkit-full-screen{border:0;border-radius:0}body.presenting .exit-present{display:block}
@media(max-width:860px){.app-workspace{grid-template-columns:1fr}.slide-navigator{display:none}.preview-shell{padding:10px}.app-brand span{display:none}.app-actions{gap:8px}}
"""


_SHELL_JS = r"""
(function(){
  const manifest=window.__FPPT_MANIFEST__||{};const themes=Array.isArray(manifest.themes)?manifest.themes:[];const sections=Array.isArray(manifest.sections)?manifest.sections:[];
  const shellI18n={en:{slogan:"You bring the point. FPPT brings the presentation.",language:"Language",theme:"Theme",present:"Present",exit:"Exit",preview:"Preview",outline:"Presentation outline",exportPdf:"Export PDF"},zh:{slogan:"你负责观点，FPPT 负责呈现。",language:"语言",theme:"主题",present:"放映",exit:"退出",preview:"预览",outline:"演示大纲",exportPdf:"导出 PDF"}};
  const params=new URLSearchParams(location.search);let lang=(params.get("lang")||manifest.language||document.documentElement.lang||"en").toLowerCase().startsWith("zh")?"zh":"en";let current=0;
  const frame=document.getElementById("presentationFrame");const nav=document.getElementById("slideNavigator");const themeSelect=document.getElementById("themeSelect");const languageSelect=document.getElementById("languageSelect");const status=document.getElementById("appStatus");const presentButton=document.getElementById("presentButton");const exitPresentButton=document.getElementById("exitPresentButton");const exportPdfButton=document.getElementById("exportPdfButton");
  function tx(k){return (shellI18n[lang]&&shellI18n[lang][k])||shellI18n.en[k]||k}function esc(v){return String(v??"").replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;")}
  function activeTheme(){return themes.find(t=>t.id===themeSelect.value)||themes[0]||{id:"",path:""}}function slideCount(){return sections.reduce((n,s)=>n+(Array.isArray(s.slides)?s.slides.length:0),0)}
  function applyI18n(){document.documentElement.lang=lang;document.querySelectorAll("[data-i18n]").forEach(n=>{n.textContent=tx(n.dataset.i18n)});nav.setAttribute("aria-label",tx("outline"));languageSelect.value=lang;setStatus()}
  function setStatus(){status.textContent=`${tx("preview")} · ${current+1}/${Math.max(slideCount(),1)}`}
  function frameUrl(){const t=activeTheme();const q=new URLSearchParams({lang});return `${t.path}?${q.toString()}#/${current+1}`}
  function loadFrame(){frame.src=frameUrl();setStatus()}function syncHash(){location.hash=`/${current+1}`}
  function renderThemes(){themeSelect.innerHTML=themes.map(t=>`<option value="${esc(t.id)}">${esc(t.label||t.id)}</option>`).join("");themeSelect.value=params.get("theme")||manifest.defaultTheme||themes[0]?.id||""}
  function renderOutline(){let index=0;nav.innerHTML=sections.map(section=>`<div class="outline-section"><div class="outline-title">${esc(section.label||section.id)}</div>${(section.slides||[]).map(slide=>{index+=1;return `<button class="thumb" data-go="${index-1}"><span class="thumb-index">${String(index).padStart(2,"0")}</span><span><span class="thumb-title">${esc(slide.title||slide.id)}</span><span class="thumb-meta">${esc(slide.variant||"slide")}</span></span></button>`}).join("")}</div>`).join("");nav.querySelectorAll("[data-go]").forEach(btn=>btn.addEventListener("click",()=>go(Number(btn.dataset.go))))}
  function go(i){current=Math.max(0,Math.min(i,Math.max(slideCount()-1,0)));nav.querySelectorAll(".thumb").forEach((n,idx)=>n.classList.toggle("active",idx===current));syncHash();loadFrame()}
  async function enterPresent(){document.body.classList.add("presenting");presentButton.textContent=tx("exit");try{if(frame.requestFullscreen)await frame.requestFullscreen();else if(document.documentElement.requestFullscreen)await document.documentElement.requestFullscreen()}catch(e){}}
  async function exitPresentMode(){document.body.classList.remove("presenting");presentButton.textContent=tx("present");try{if(document.fullscreenElement&&document.exitFullscreen)await document.exitFullscreen()}catch(e){}}
  function togglePresent(){if(document.body.classList.contains("presenting"))exitPresentMode();else enterPresent()}
  function exportPdf(){const win=frame.contentWindow;if(!win)return;try{if(typeof win.fpptExportPdf==="function"){win.fpptExportPdf();return}console.warn("fppt: presentation frame does not expose window.fpptExportPdf(); printing frame as-is without per-page layout");win.focus();win.print()}catch(e){window.print()}}
  themeSelect.addEventListener("change",loadFrame);languageSelect.addEventListener("change",()=>{lang=languageSelect.value;applyI18n();loadFrame()});presentButton.addEventListener("click",togglePresent);exitPresentButton.addEventListener("click",exitPresentMode);exportPdfButton.addEventListener("click",exportPdf);
  document.addEventListener("fullscreenchange",()=>{if(!document.fullscreenElement&&document.body.classList.contains("presenting"))exitPresentMode()});document.addEventListener("keydown",e=>{if(e.key==="ArrowRight")go(current+1);if(e.key==="ArrowLeft")go(current-1);if(e.key==="Escape"&&document.body.classList.contains("presenting"))exitPresentMode()});
  const fromHash=Number((location.hash.match(/#\/(\d+)/)||[])[1]);if(fromHash>0)current=fromHash-1;renderThemes();renderOutline();applyI18n();go(current);
})();
"""


_PRESENTATION_CSS = r"""
:root{--accent:#00e5ff;--hot:#ff2bd6}*{box-sizing:border-box}html,body{width:100%;height:100%;margin:0;overflow:hidden;background:#08080d;font-family:Inter,ui-sans-serif,system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}.deck-viewport{width:100vw;height:100vh;position:relative;overflow:hidden}.deck-stage{--slide-bg:radial-gradient(circle at 80% 10%,rgba(0,229,255,.22),transparent 28%),linear-gradient(135deg,#0c0c14,#17111d 60%,#071b21);--slide-fg:#f7f7fb;--slide-muted:rgba(255,255,255,.66);--slide-body:rgba(255,255,255,.80);--slide-panel:rgba(255,255,255,.06);--slide-panel-border:rgba(255,255,255,.16);--slide-chip-bg:rgba(0,229,255,.08);--slide-chip-text:#dffaff;position:absolute;width:1920px;height:1080px;transform-origin:0 0;background:#101014;color:var(--slide-fg);overflow:hidden}.slide{position:absolute;inset:0;display:none;padding:86px 104px;background:var(--slide-bg);color:var(--slide-fg)}.slide.active{display:grid;grid-template-rows:auto 1fr auto;gap:28px}.slide-chrome,.slide-footer{display:flex;justify-content:space-between;color:var(--slide-muted);font-size:18px}.slide-header{max-width:1380px}.eyebrow{color:var(--accent);font-size:24px;text-transform:uppercase;font-weight:800;letter-spacing:.08em}h1,h2{margin:12px 0 0;line-height:.95;letter-spacing:0}h1{font-size:112px}h2{font-size:76px}p,.bullets,.questions{font-size:30px;line-height:1.35;color:var(--slide-body)}.slide-body{min-height:0;overflow:hidden}.bullets,.questions{display:grid;gap:16px}.chips,.demo-flow{display:flex;flex-wrap:wrap;gap:12px;margin-top:28px}.chips span,.demo-flow span{border:1px solid color-mix(in srgb,var(--accent),transparent 55%);border-radius:999px;padding:10px 16px;color:var(--slide-chip-text);background:var(--slide-chip-bg)}.matrix,.steps{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:22px}.info-card,.step-card,.diagram-box,.chart-box,.code-window,blockquote{border:1px solid var(--slide-panel-border);border-radius:8px;background:var(--slide-panel);padding:26px}.chart-box{min-height:460px}.mermaid svg{max-width:100%;height:auto}.info-card h3,.step-card h3{font-size:34px;margin:0 0 10px}.step-card strong{color:var(--hot);font-size:22px}.code-window,.diagram-box pre{font:24px/1.5 ui-monospace,SFMono-Regular,Menlo,monospace;white-space:pre-wrap;color:var(--slide-chip-text)}blockquote{font-size:54px;line-height:1.15}.controls{position:fixed;right:18px;bottom:18px;display:flex;gap:8px;align-items:center;background:rgba(255,255,255,.92);border-radius:8px;padding:8px}button{height:32px;border:0;border-radius:6px;background:#fff;color:#111;padding:0 10px;font-weight:700;cursor:pointer}#counter{font-size:12px;color:#555;min-width:54px;text-align:center}.progress{position:fixed;left:0;right:0;bottom:0;height:3px;background:rgba(255,255,255,.18)}#progress{height:100%;width:0;background:linear-gradient(90deg,var(--accent),var(--hot))}.slide[data-fit-level=tight]{padding:72px 88px}.slide[data-fit-level=tight] h1{font-size:96px}.slide[data-fit-level=tight] h2{font-size:66px}.slide[data-fit-level=tight] p,.slide[data-fit-level=tight] .bullets{font-size:26px}.slide[data-fit-level=dense]{padding:60px 72px}.slide[data-fit-level=dense] h1{font-size:82px}.slide[data-fit-level=dense] h2{font-size:56px}.slide[data-fit-level=dense] p,.slide[data-fit-level=dense] .bullets{font-size:23px}
@media print{html,body{width:auto;height:auto;overflow:visible;background:#fff}.deck-viewport{width:auto;height:auto;overflow:visible}.controls,.progress{display:none!important}body.fppt-print .deck-stage{position:static;transform:none!important;width:auto;height:auto}body.fppt-print .slide{position:relative;inset:auto;display:grid!important;width:100%;height:100vh;page-break-after:always;break-after:page}body.fppt-print .slide:last-child{page-break-after:auto;break-after:auto}}
"""


_PRESENTATION_JS = r"""
(function(){
  const deck=window.__FPPT_DECK__||{};const theme=window.__FPPT_THEME__||{};const slides=Array.isArray(deck.slides)?deck.slides:[];const sections=Array.isArray(deck.sections)?deck.sections:[];
  const stage=document.getElementById("deckStage");const viewport=document.getElementById("deckViewport");const counter=document.getElementById("counter");const progress=document.getElementById("progress");let current=0;
  function esc(v){return String(v??"").replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;")}function sectionLabel(id){const s=sections.find(x=>x&&x.id===id);return s?(s.label||s.id):id}
  function applyTheme(){stage.dataset.theme=theme.id||"";const t=theme.tokens||{};const map={background:"--slide-bg",foreground:"--slide-fg",muted:"--slide-muted",body:"--slide-body",accent:"--accent",hot:"--hot",panel:"--slide-panel",panelBorder:"--slide-panel-border",chipBg:"--slide-chip-bg",chipText:"--slide-chip-text"};Object.keys(map).forEach(k=>{if(t[k])stage.style.setProperty(map[k],t[k])})}
  function list(items,cls="bullets"){return Array.isArray(items)&&items.length?`<ul class="${cls}">${items.map(x=>`<li>${esc(typeof x==="string"?x:(x.body||x.title||x.label||""))}</li>`).join("")}</ul>`:""}function slideItems(s){return s.bullets||s.points||s.content||[]}function chartConfig(s){return (deck.charts||{})[s.chart]||s.chartConfig||s.chart||null}function renderBody(s){const v=s.variant||s.type||"default";const bullets=slideItems(s);if(v==="steps"||v==="checklist"){const steps=s.steps||bullets.map(x=>typeof x==="string"?{title:x}:x);return `<div class="steps">${steps.map((x,i)=>`<article class="step-card"><strong>${esc(x.n||String(i+1).padStart(2,"0"))}</strong><h3>${esc(x.title||x.label||x)}</h3>${x.body?`<p>${esc(x.body)}</p>`:""}</article>`).join("")}</div>`}if(v==="matrix"){const items=s.items||bullets.map(x=>typeof x==="string"?{label:x}:x);return `<div class="matrix">${items.map(x=>`<article class="info-card"><h3>${esc(x.label||x.title||x)}</h3>${x.body?`<p>${esc(x.body)}</p>`:""}</article>`).join("")}</div>`}if(v==="diagram"){const d=(deck.diagrams||{})[s.diagram]||s.diagram||"";return `<div class="diagram-box"><pre class="mermaid-source">${esc(d)}</pre></div>${list(bullets)}`}if(v==="chart"){return `<div class="chart-box" data-chart='${esc(JSON.stringify(chartConfig(s)||{}))}'></div>${list(bullets)}`}if(v==="demo"){return `<pre class="code-window">${esc((s.code||[]).join("\n"))}</pre><div class="demo-flow">${(s.demoSteps||[]).map(x=>`<span>${esc(x)}</span>`).join("")}</div>${list(bullets)}`}if(v==="qa"){return list(s.questions||bullets,"questions")}if(v==="quote"){return `<blockquote>${esc(s.quote||s.body||(Array.isArray(s.content)?s.content[0]:""))}</blockquote>${Array.isArray(s.content)&&s.content.length>1?list(s.content.slice(1)):""}`}return `${s.subtitle||s.body?`<p>${esc(s.subtitle||s.body)}</p>`:""}${list(bullets)}`}
  function render(){if(!stage.querySelector(".slide")){stage.innerHTML=slides.map((s,i)=>`<section class="slide" data-slide="${esc(s.id)}" data-variant="${esc(s.variant||s.type||"default")}" aria-hidden="true"><div class="slide-chrome"><span>${esc(sectionLabel(s.section))}</span><span>FPPT</span></div><header class="slide-header"><div class="eyebrow">${esc(s.eyebrow||deck.meta?.subtitle||"Presentation")}</div><h${(s.variant==="cover")?1:2}>${esc(s.title||s.id)}</h${(s.variant==="cover")?1:2}></header><div class="slide-body">${renderBody(s)}</div><footer class="slide-footer"><span>${esc(deck.meta?.author||"")}</span><span>${String(i+1).padStart(2,"0")} / ${String(slides.length).padStart(2,"0")}</span></footer></section>`).join("")}renderRichMedia();go(current);scale()}
  function renderRichMedia(){if(window.mermaid){window.mermaid.initialize({startOnLoad:false,theme:"base"});stage.querySelectorAll(".mermaid-source").forEach((node,i)=>{const source=node.textContent||"";const target=document.createElement("div");target.className="mermaid";target.textContent=source;node.replaceWith(target)});window.mermaid.run({nodes:stage.querySelectorAll(".mermaid")}).catch(()=>{})}if(window.ApexCharts){stage.querySelectorAll(".chart-box").forEach(node=>{try{const config=JSON.parse(node.dataset.chart||"{}");const options=Object.assign({chart:{type:"bar",height:420,toolbar:{show:false}},theme:{mode:"light"},colors:[getComputedStyle(stage).getPropertyValue("--accent").trim()||"#00e5ff"]},config);new window.ApexCharts(node,options).render()}catch(e){node.textContent=""}})}}
  function scale(){const b=viewport.getBoundingClientRect();const f=Math.min(b.width/1920,b.height/1080);stage.style.transform=`translate(${(b.width-1920*f)/2}px, ${(b.height-1080*f)/2}px) scale(${f})`}
  function exportPdf(){const nodes=[...stage.querySelectorAll(".slide")];document.body.classList.add("fppt-print");nodes.forEach(n=>{n.classList.add("active");n.setAttribute("aria-hidden","false")});function restore(){document.body.classList.remove("fppt-print");go(current)}window.addEventListener("afterprint",restore,{once:true});try{window.focus();window.print()}catch(e){window.removeEventListener("afterprint",restore);restore()}}
  window.fpptExportPdf=exportPdf;
  function overflows(el){return el&&((el.scrollHeight>el.clientHeight+2)||(el.scrollWidth>el.clientWidth+2))}function fitSlide(el){for(const level of ["normal","tight","dense"]){if(level==="normal")el.removeAttribute("data-fit-level");else el.dataset.fitLevel=level;if(!overflows(el))return}}
  function go(i){const nodes=[...stage.querySelectorAll(".slide")];current=Math.max(0,Math.min(i,nodes.length-1));nodes.forEach((n,idx)=>{const active=idx===current;n.classList.toggle("active",active);n.setAttribute("aria-hidden",String(!active));if(active)requestAnimationFrame(()=>fitSlide(n))});counter.textContent=`${String(current+1).padStart(2,"0")} / ${String(nodes.length).padStart(2,"0")}`;progress.style.width=`${((current+1)/Math.max(nodes.length,1))*100}%`;location.hash=`/${current+1}`}
  document.getElementById("prev").addEventListener("click",()=>go(current-1));document.getElementById("next").addEventListener("click",()=>go(current+1));document.addEventListener("keydown",e=>{if(e.key==="ArrowRight")go(current+1);if(e.key==="ArrowLeft")go(current-1)});window.addEventListener("resize",scale);window.addEventListener("hashchange",()=>{const n=Number((location.hash.match(/#\/(\d+)/)||[])[1]);if(n>0&&n-1!==current)go(n-1)});
  const fromHash=Number((location.hash.match(/#\/(\d+)/)||[])[1]);if(fromHash>0)current=fromHash-1;applyTheme();render();
})();
"""


_BASE_CSS = r"""
:root{--shell:#f7f7f8;--panel:#fff;--line:#e8e8ec;--ink:#171717;--muted:#6c6c75;--accent:#00e5ff;--hot:#ff2bd6}
*{box-sizing:border-box}body{margin:0;background:var(--shell);color:var(--ink);font-family:Inter,ui-sans-serif,system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
.presentation-app{min-height:100vh;display:grid;grid-template-rows:auto 1fr}.app-toolbar{height:58px;display:flex;align-items:center;justify-content:space-between;padding:0 18px;background:#fff;border-bottom:1px solid var(--line)}
.app-brand{display:flex;align-items:baseline;gap:10px}.app-brand strong{font-size:16px}.app-brand span,.app-status,label{font-size:12px;color:var(--muted)}.app-actions{display:flex;align-items:center;gap:12px}select,button{height:32px;border:1px solid var(--line);border-radius:6px;background:#fff;color:var(--ink);padding:0 10px}button{cursor:pointer;font-weight:650}
.app-workspace{min-height:0;display:grid;grid-template-columns:300px minmax(0,1fr)}.slide-navigator{background:#fff;border-right:1px solid var(--line);overflow:auto;padding:14px 12px}.outline-section{margin:0 0 18px}.outline-title{font-size:11px;text-transform:uppercase;color:var(--muted);font-weight:800;margin:12px 8px 7px;line-height:1.25}.thumb{width:100%;min-height:48px;text-align:left;display:grid;grid-template-columns:34px minmax(0,1fr);gap:8px;align-items:start;padding:9px 10px;border:1px solid transparent;border-radius:7px;background:transparent}.thumb.active{background:#eef8fa;border-color:#b8edf3}.thumb-index{font-size:11px;color:var(--muted);font-weight:800;line-height:1.45}.thumb-title{font-size:13px;color:var(--ink);font-weight:720;line-height:1.25;overflow-wrap:anywhere}.thumb-meta{font-size:11px;color:var(--muted);line-height:1.25;margin-top:2px}
.preview-shell{min-width:0;display:grid;place-items:center;padding:24px;overflow:hidden}.deck-viewport{width:100%;height:100%;min-height:580px;position:relative;overflow:hidden}.deck-stage{--slide-bg:radial-gradient(circle at 80% 10%,rgba(0,229,255,.22),transparent 28%),linear-gradient(135deg,#0c0c14,#17111d 60%,#071b21);--slide-fg:#f7f7fb;--slide-muted:rgba(255,255,255,.66);--slide-body:rgba(255,255,255,.80);--slide-panel:rgba(255,255,255,.06);--slide-panel-border:rgba(255,255,255,.16);--slide-chip-bg:rgba(0,229,255,.08);--slide-chip-text:#dffaff;position:absolute;width:1920px;height:1080px;transform-origin:0 0;background:#101014;color:var(--slide-fg);overflow:hidden}.slide{position:absolute;inset:0;display:none;padding:86px 104px;background:var(--slide-bg);color:var(--slide-fg)}.slide.active{display:grid;grid-template-rows:auto 1fr auto;gap:28px}.slide-chrome,.slide-footer{display:flex;justify-content:space-between;color:var(--slide-muted);font-size:18px}
.slide-header{max-width:1380px}.eyebrow{color:var(--accent);font-size:24px;text-transform:uppercase;font-weight:800;letter-spacing:.08em}h1,h2{margin:12px 0 0;line-height:.95;letter-spacing:0}h1{font-size:112px}h2{font-size:76px}p,.bullets,.questions{font-size:30px;line-height:1.35;color:var(--slide-body)}.slide-body{min-height:0;overflow:hidden}.bullets,.questions{display:grid;gap:16px}.chips,.demo-flow{display:flex;flex-wrap:wrap;gap:12px;margin-top:28px}.chips span,.demo-flow span{border:1px solid color-mix(in srgb,var(--accent),transparent 55%);border-radius:999px;padding:10px 16px;color:var(--slide-chip-text);background:var(--slide-chip-bg)}
.matrix,.steps{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:22px}.info-card,.step-card,.diagram-box,.code-window,blockquote{border:1px solid var(--slide-panel-border);border-radius:8px;background:var(--slide-panel);padding:26px}.info-card h3,.step-card h3{font-size:34px;margin:0 0 10px}.step-card strong{color:var(--hot);font-size:22px}.code-window,.diagram-box pre{font:24px/1.5 ui-monospace,SFMono-Regular,Menlo,monospace;white-space:pre-wrap;color:var(--slide-chip-text)}blockquote{font-size:54px;line-height:1.15}.controls{position:fixed;right:18px;bottom:18px;display:flex;gap:8px;align-items:center;background:#fff;border:1px solid var(--line);border-radius:8px;padding:8px}#counter{font-size:12px;color:var(--muted);min-width:54px;text-align:center}.progress{position:fixed;left:0;right:0;bottom:0;height:3px;background:rgba(0,0,0,.08)}#progress{height:100%;width:0;background:linear-gradient(90deg,var(--accent),var(--hot))}.exit-present{position:fixed;right:18px;top:18px;z-index:20;display:none;background:rgba(255,255,255,.92)}
body.presenting .app-toolbar,body.presenting .slide-navigator,body.presenting .controls{display:none}body.presenting .exit-present{display:block}body.presenting .app-workspace{display:block}body.presenting .preview-shell{padding:0;height:100vh}.slide[data-fit-level=tight]{padding:72px 88px}.slide[data-fit-level=tight] h1{font-size:96px}.slide[data-fit-level=tight] h2{font-size:66px}.slide[data-fit-level=tight] p,.slide[data-fit-level=tight] .bullets{font-size:26px}.slide[data-fit-level=dense]{padding:60px 72px}.slide[data-fit-level=dense] h1{font-size:82px}.slide[data-fit-level=dense] h2{font-size:56px}.slide[data-fit-level=dense] p,.slide[data-fit-level=dense] .bullets{font-size:23px}@media(max-width:860px){.app-workspace{grid-template-columns:1fr}.slide-navigator{display:none}.preview-shell{padding:10px}.deck-viewport{min-height:520px}.app-brand span{display:none}}
"""


_BASE_JS = r"""
(function(){
  const deck=window.__FPPT_DECK__||{};const slides=deck.slides||[];const sections=deck.sections||[];const themeCatalog=window.__FPPT_THEME_CATALOG__||[];
  const messages={en:{slogan:"You bring the point. FPPT brings the presentation.",theme:"Theme",present:"Present",exit:"Exit",preview:"Preview",outline:"Presentation outline"},zh:{slogan:"你负责观点，FPPT 负责呈现。",theme:"主题",present:"放映",exit:"退出",preview:"预览",outline:"演示大纲"}};
  const params=new URLSearchParams(location.search);const lang=(params.get("lang")||deck.meta?.language||document.documentElement.lang||"en").toLowerCase().startsWith("zh")?"zh":"en";document.documentElement.lang=lang;const tx=k=>(messages[lang]&&messages[lang][k])||messages.en[k]||k;
  const stage=document.getElementById("deckStage");const viewport=document.getElementById("deckViewport");
  const nav=document.getElementById("slideNavigator");const counter=document.getElementById("counter");const progress=document.getElementById("progress");
  const prev=document.getElementById("prev");const next=document.getElementById("next");const present=document.getElementById("presentButton");const exitPresent=document.getElementById("exitPresentButton");const theme=document.getElementById("themeSelect");const status=document.getElementById("appStatus");
  let current=0;function esc(v){return String(v??"").replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;")}
  function sectionLabel(id){const s=sections.find(x=>x&&x.id===id);return s?(s.label||s.id):id}
  function body(s){return s.__body||""}
  function applyI18n(){document.querySelectorAll("[data-i18n]").forEach(n=>{n.textContent=tx(n.dataset.i18n)});nav.setAttribute("aria-label",tx("outline"));status.textContent=tx("preview")}
  function setupThemes(){const catalog=themeCatalog.length?themeCatalog:[{id:"cyberpunk",label:"Cyberpunk Neon",tokens:{}}];theme.innerHTML=catalog.map(item=>`<option value="${esc(item.id)}">${esc(item.label||item.id)}</option>`).join("");const requested=params.get("theme");const deckFirst=Array.isArray(deck.themes)&&deck.themes.length?deck.themes[0]:null;const selected=[requested,deckFirst,catalog[0].id].find(id=>id&&catalog.some(item=>item.id===id));theme.value=selected;applyTheme(selected)}
  function applyTheme(id){const item=(themeCatalog.length?themeCatalog:[]).find(x=>x.id===id)||themeCatalog[0]||{id:"cyberpunk",tokens:{}};stage.dataset.theme=item.id;const tokens=item.tokens||{};const map={background:"--slide-bg",foreground:"--slide-fg",muted:"--slide-muted",body:"--slide-body",accent:"--accent",hot:"--hot",panel:"--slide-panel",panelBorder:"--slide-panel-border",chipBg:"--slide-chip-bg",chipText:"--slide-chip-text"};Object.keys(map).forEach(k=>{if(tokens[k])stage.style.setProperty(map[k],tokens[k])})}
  function render(){stage.innerHTML=slides.map((s,i)=>`<section class="slide" data-slide="${esc(s.id)}" data-variant="${esc(s.variant||s.type||"default")}" aria-hidden="true"><div class="slide-chrome"><span>${esc(sectionLabel(s.section))}</span><span>FPPT</span></div><header class="slide-header"><div class="eyebrow">${esc(s.eyebrow||deck.meta?.subtitle||"Presentation")}</div><h${(s.variant==="cover")?1:2}>${esc(s.title||s.id)}</h${(s.variant==="cover")?1:2}></header><div class="slide-body">${body(s)}</div><footer class="slide-footer"><span>${esc(deck.meta?.author||"")}</span><span>${String(i+1).padStart(2,"0")} / ${String(slides.length).padStart(2,"0")}</span></footer></section>`).join("");
    nav.innerHTML=sections.map(sec=>`<div class="outline-section"><div class="outline-title">${esc(sec.label||sec.id)}</div>${slides.map((s,i)=>s.section===sec.id?`<button class="thumb" data-go="${i}"><span class="thumb-index">${String(i+1).padStart(2,"0")}</span><span><span class="thumb-title">${esc(s.title||s.id)}</span><span class="thumb-meta">${esc(s.variant||s.type||"slide")}</span></span></button>`:"").join("")}</div>`).join("");
    nav.querySelectorAll("[data-go]").forEach(btn=>btn.addEventListener("click",()=>go(Number(btn.dataset.go))));go(0);scale();}
  function hydrateBodies(){slides.forEach(s=>{s.__body=renderBody(s)})}
  function list(items,cls="bullets"){return Array.isArray(items)&&items.length?`<ul class="${cls}">${items.map(x=>`<li>${esc(x)}</li>`).join("")}</ul>`:""}
  function renderBody(s){const v=s.variant||s.type||"default";const bullets=s.bullets||s.points||[];if(v==="steps"||v==="checklist"){const steps=s.steps||bullets.map(x=>({title:x}));return `<div class="steps">${steps.map((x,i)=>`<article class="step-card"><strong>${esc(x.n||String(i+1).padStart(2,"0"))}</strong><h3>${esc(x.title||x.label||x)}</h3>${x.body?`<p>${esc(x.body)}</p>`:""}</article>`).join("")}</div>`}if(v==="matrix"){const items=s.items||bullets.map(x=>({label:x}));return `<div class="matrix">${items.map(x=>`<article class="info-card"><h3>${esc(x.label||x.title||x)}</h3>${x.body?`<p>${esc(x.body)}</p>`:""}</article>`).join("")}</div>`}if(v==="diagram"){const d=(deck.diagrams||{})[s.diagram]||s.diagram||"";return `<div class="diagram-box"><pre>${esc(d)}</pre></div>${list(bullets)}`}if(v==="demo"){return `<pre class="code-window">${esc((s.code||[]).join("\n"))}</pre><div class="demo-flow">${(s.demoSteps||[]).map(x=>`<span>${esc(x)}</span>`).join("")}</div>${list(bullets)}`}if(v==="qa"){return list(s.questions||bullets,"questions")}if(v==="quote"){return `<blockquote>${esc(s.quote||s.body||"")}</blockquote>`}return `${s.subtitle||s.body?`<p>${esc(s.subtitle||s.body)}</p>`:""}${list(bullets)}`}
  function scale(){const b=viewport.getBoundingClientRect();const f=Math.min(b.width/1920,b.height/1080);stage.style.transform=`translate(${(b.width-1920*f)/2}px, ${(b.height-1080*f)/2}px) scale(${f})`}
  function overflows(el){return el&&((el.scrollHeight>el.clientHeight+2)||(el.scrollWidth>el.clientWidth+2))}
  function fitSlide(el){for(const level of ["normal","tight","dense"]){if(level==="normal")el.removeAttribute("data-fit-level");else el.dataset.fitLevel=level;if(!overflows(el))return}}
  function go(i){const nodes=[...stage.querySelectorAll(".slide")];current=Math.max(0,Math.min(i,nodes.length-1));nodes.forEach((n,idx)=>{const active=idx===current;n.classList.toggle("active",active);n.setAttribute("aria-hidden",String(!active));if(active)requestAnimationFrame(()=>fitSlide(n))});nav.querySelectorAll(".thumb").forEach((n,idx)=>n.classList.toggle("active",idx===current));counter.textContent=`${String(current+1).padStart(2,"0")} / ${String(nodes.length).padStart(2,"0")}`;progress.style.width=`${((current+1)/Math.max(nodes.length,1))*100}%`;status.textContent=`${tx("preview")} · ${current+1}/${nodes.length}`}
  async function enterPresent(){document.body.classList.add("presenting");present.textContent=tx("exit");try{if(!document.fullscreenElement&&document.documentElement.requestFullscreen){await document.documentElement.requestFullscreen()}}catch(e){}scale()}
  async function exitPresentMode(){document.body.classList.remove("presenting");present.textContent=tx("present");try{if(document.fullscreenElement&&document.exitFullscreen){await document.exitFullscreen()}}catch(e){}scale()}
  function togglePresent(){if(document.body.classList.contains("presenting"))exitPresentMode();else enterPresent()}
  prev.addEventListener("click",()=>go(current-1));next.addEventListener("click",()=>go(current+1));theme.addEventListener("change",()=>applyTheme(theme.value));present.addEventListener("click",togglePresent);exitPresent.addEventListener("click",exitPresentMode);window.addEventListener("resize",scale);document.addEventListener("fullscreenchange",()=>{if(!document.fullscreenElement&&document.body.classList.contains("presenting"))exitPresentMode()});document.addEventListener("keydown",e=>{if(e.key==="ArrowRight")go(current+1);if(e.key==="ArrowLeft")go(current-1);if(e.key==="f")togglePresent();if(e.key==="Escape"&&document.body.classList.contains("presenting"))exitPresentMode()});
  applyI18n();setupThemes();hydrateBodies();render();
})();
"""
