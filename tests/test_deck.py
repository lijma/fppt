"""Tests for fppt.deck."""

import json

import pytest

from fppt.deck import (
    DeckError,
    _build_manifest,
    _clean_deck_id,
    _normalize_deck,
    _render_authored_presentation_html,
    _render_presentation_html,
    _render_shell_html,
    _render_static_html,
    _render_static_slides_html,
    _validate_assets,
    _validate_requirements,
    _validate_slides,
    deck_build,
    deck_check,
    deck_init,
    deck_source_path,
    deck_validate,
)


def write_deck(project, deck_id, text):
    path = deck_source_path(project, deck_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


VALID_DECK = """\
version: 1
meta:
  title: Demo <Deck>
  author: Team
  language: en
requirements:
  - intro
sections: []
slides:
  - id: intro
    title: Intro
    requirementTags: ["intro"]
  - id: agenda
    title: Agenda
  - id: context
    title: Context
  - id: demo
    title: Demo
  - id: close
    title: Close
"""


MECE_DECK = """\
version: 1
meta:
  title: Skill Talk
  author: Team
  language: en
requirements:
  - cover
  - diagram
charts:
  adoption:
    chart:
      type: line
    series:
      - name: Usage
        data: [1, 3, 8]
diagrams:
  skillLoop: |
    flowchart LR
      A[Prompt] --> B[Skill]
sections:
  - id: opening
    label: Opening
    meceRole: Set the promise.
    slides:
      - id: cover
        variant: cover
        title: Build Agent Skills
        requirementTags: ["cover"]
        chips: ["SOP", "Validation"]
  - id: system
    label: System
    meceRole: Explain implementation layers.
    slides:
      - id: diagram
        variant: diagram
        title: Skill Loop
        diagram: skillLoop
        requirementTags: ["diagram"]
      - id: steps
        variant: steps
        title: Development Loop
        steps:
          - n: "01"
            title: Write YAML
            body: AI edits the source of truth.
      - id: content
        variant: content
        title: Content Slide
        content:
          - Content field should render as slide bullets.
      - id: chart
        variant: chart
        title: Adoption Chart
        chart: adoption
        content:
          - Charts should become visual evidence, not just titles.
      - id: matrix
        variant: matrix
        title: Responsibility Split
        items:
          - label: AI
            body: Content and point of view.
          - label: CLI
            body: Validation and rendering.
      - id: qa
        variant: qa
        title: Q&A
        questions:
          - What should become a reusable skill?
"""


def test_deck_init(tmp_path):
    path = deck_init(tmp_path, "Demo Deck")
    assert path.name == "Demo-Deck.yaml"
    assert "Untitled Deck" in path.read_text(encoding="utf-8")
    errors, warnings = deck_validate(tmp_path, "Demo Deck")
    assert errors == []
    assert "Deck has fewer than 5 slides; pacing may be too compressed." in warnings
    with pytest.raises(FileExistsError, match="Demo-Deck"):
        deck_init(tmp_path, "Demo Deck")


def test_clean_deck_id_rejects_empty():
    with pytest.raises(DeckError, match="empty"):
        _clean_deck_id(" ")


def test_validate_missing_parse_and_mapping_errors(tmp_path):
    errors, warnings = deck_validate(tmp_path, "missing")
    assert "deck source not found" in errors[0]
    assert warnings == []

    write_deck(tmp_path, "bad-yaml", "slides: [")
    errors, _ = deck_validate(tmp_path, "bad-yaml")
    assert "YAML parse error" in errors[0]

    write_deck(tmp_path, "bad-map", "- nope")
    errors, _ = deck_validate(tmp_path, "bad-map")
    assert errors == ["deck source must be a YAML mapping"]


def test_validate_required_fields(tmp_path):
    write_deck(
        tmp_path,
        "bad",
        """\
meta:
  title: ""
sections: {}
slides:
  - title: Missing id
  - id: dup
    title: One
  - id: dup
  - raw
""",
    )
    errors, warnings = deck_validate(tmp_path, "bad")
    assert "meta.title is required" in errors
    assert "sections must be a list" in errors
    assert "slides[0].id is required" in errors
    assert "duplicate slide id: dup" in errors
    assert "slides[3] must be a mapping" in errors
    assert "slides[2] has no title" in warnings


def test_validate_missing_meta_bad_slides_and_empty_slides(tmp_path):
    write_deck(tmp_path, "bad", "sections: []\nslides: {}\n")
    errors, _ = deck_validate(tmp_path, "bad")
    assert "missing required mapping: meta" in errors
    assert "slides must be a list" in errors

    write_deck(tmp_path, "empty", "meta:\n  title: Demo\n  language: en\nsections: []\nslides: []\n")
    errors, warnings = deck_validate(tmp_path, "empty")
    assert "slides list is empty" in errors
    assert "meta.author is empty" in warnings[0]


def test_build_and_check(tmp_path):
    write_deck(tmp_path, "demo", VALID_DECK)
    errors, warnings = deck_check(tmp_path, "demo")
    assert errors == ["static deck not built — run 'fppt deck build' first"]
    assert warnings == []

    out = deck_build(tmp_path, "demo")
    assert out.name == "index.html"
    shell = out.read_text(encoding="utf-8")
    manifest = json.loads((out.parent / "manifest.json").read_text(encoding="utf-8"))
    presentation = (out.parent / manifest["themes"][0]["path"]).read_text(encoding="utf-8")
    assert "Demo &lt;Deck&gt;" in shell
    assert 'data-fppt-artifact="shell"' in shell
    assert 'class="presentation-app"' in shell
    assert 'class="slide-navigator"' in shell
    assert 'id="presentationFrame"' in shell
    assert 'id="exitPresentButton"' in shell
    assert "shellI18n" in shell
    assert "requestFullscreen" in shell
    assert "fullscreenchange" in shell
    assert "data-i18n=\"present\"" in shell
    assert 'id="exportPdfButton"' in shell
    assert 'data-i18n="exportPdf"' in shell
    assert "fpptExportPdf" in shell
    assert "thumb-index" in shell
    assert 'class="deck-stage"' not in shell
    assert 'data-fppt-artifact="presentation"' in presentation
    assert 'class="deck-stage"' in presentation
    assert 'class="presentation-app"' not in presentation
    assert "window.__FPPT_THEME__" in presentation
    assert "fitSlide" in presentation
    assert "window.fpptExportPdf" in presentation
    assert "@media print" in presentation
    assert "fppt-print" in presentation
    assert '"id": "intro"' in presentation
    assert '<section class="slide" data-slide="intro"' in presentation
    errors, warnings = deck_check(tmp_path, "demo")
    assert errors == []
    assert "used generic fallback renderer" in "\n".join(warnings)


def test_build_uses_ai_authored_presentation_page(tmp_path):
    write_deck(
        tmp_path,
        "demo",
        VALID_DECK
        + """\
themes:
  - cyberpunk
""",
    )
    authored_dir = tmp_path / "presentations" / "demo"
    authored_dir.mkdir(parents=True)
    (authored_dir / "cyberpunk.html").write_text(
        """<!doctype html>
<html>
<body>
  <main class="cinematic-storyboard">
    <section class="hero-frame">Custom Soulful UI</section>
  </main>
  <script>const initialSlide = Number((location.hash.match(/#\\/(\\d+)/) || [])[1] || 1); window.addEventListener("hashchange", () => {});</script>
</body>
</html>
""",
        encoding="utf-8",
    )

    out = deck_build(tmp_path, "demo")
    manifest = json.loads((out.parent / "manifest.json").read_text(encoding="utf-8"))
    presentation = (out.parent / manifest["themes"][0]["path"]).read_text(encoding="utf-8")
    assert "Custom Soulful UI" in presentation
    assert 'data-fppt-renderer="authored"' in presentation
    assert 'data-fppt-artifact="presentation"' in presentation
    assert "window.__FPPT_DECK__" in presentation
    assert "window.__FPPT_THEME__" in presentation
    assert "window.__FPPT_MANIFEST__" in presentation
    assert presentation.index("window.__FPPT_DECK__ =") < presentation.index("const initialSlide")
    assert 'class="deck-stage"' not in presentation
    assert "fitSlide" not in presentation
    assert deck_check(tmp_path, "demo") == ([], [])


def test_authored_presentation_injection_edges():
    deck = _normalize_deck({"meta": {"title": "Demo"}, "slides": [{"id": "intro", "title": "Intro"}]})
    theme = {"id": "paper", "label": "Paper", "tokens": {}}
    manifest = _build_manifest(deck, [theme])

    wrapped = _render_authored_presentation_html("<main>Bodyless</main>", deck, theme, manifest)
    assert "<body" in wrapped
    assert "Bodyless" in wrapped
    assert "window.__FPPT_DECK__" in wrapped

    open_body = _render_authored_presentation_html("<html><body><main>Open</main>", deck, theme, manifest)
    assert "Open" in open_body
    assert "<body" in open_body
    assert open_body.index("window.__FPPT_DECK__ =") < open_body.index("<main>Open</main>")

    no_body_with_artifact = _render_authored_presentation_html(
        '<main data-fppt-artifact="presentation">Loose</main>',
        deck,
        theme,
        manifest,
    )
    assert no_body_with_artifact.endswith("</script>")

    multiline_deck = _normalize_deck(
        {
            "meta": {"title": "Demo"},
            "diagrams": {"flow": {"type": "mermaid", "content": "flowchart LR\n  A-->B\n"}},
            "slides": [{"id": "intro", "title": "Intro"}],
        }
    )
    multiline = _render_authored_presentation_html("<html><body><script>window.__FPPT_DECK__;</script>", multiline_deck, theme, manifest)
    assert "flowchart LR\\n  A-->B\\n" in multiline
    assert 'content": "flowchart LR\n  A-->B' not in multiline

    existing_window = _render_authored_presentation_html(
        '<html><body data-fppt-artifact="presentation"><script>window.__FPPT_DECK__ = {};</script></body></html>',
        deck,
        theme,
        manifest,
    )
    assert 'data-fppt-renderer="authored"' in existing_window
    assert existing_window.count("window.__FPPT_DECK__") == 1


def test_authored_presentation_check_requires_real_injection_and_hash_support(tmp_path):
    write_deck(
        tmp_path,
        "demo",
        VALID_DECK
        + """\
themes:
  - cyberpunk
""",
    )
    authored_dir = tmp_path / "presentations" / "demo"
    authored_dir.mkdir(parents=True)
    (authored_dir / "cyberpunk.html").write_text(
        """<!doctype html>
<html>
<body data-fppt-artifact="presentation" data-fppt-renderer="authored">
  <script>const deck = window.__FPPT_DECK__; const theme = window.__FPPT_THEME__; window.addEventListener("hashchange", () => {});</script>
</body>
</html>
""",
        encoding="utf-8",
    )

    out = deck_build(tmp_path, "demo")
    presentation_path = out.parent / "presentations" / "cyberpunk.html"
    presentation = presentation_path.read_text(encoding="utf-8")
    assert presentation.index("window.__FPPT_DECK__ =") < presentation.index("const deck = window.__FPPT_DECK__")

    presentation_path.write_text(
        """<!doctype html>
<html>
<body data-fppt-artifact="presentation" data-fppt-renderer="authored">
  <script>const deck = window.__FPPT_DECK__; const theme = window.__FPPT_THEME__;</script>
</body>
</html>
""",
        encoding="utf-8",
    )
    errors, _ = deck_check(tmp_path, "demo")
    assert "presentation cyberpunk missing injected deck data" in errors
    assert "presentation cyberpunk missing injected theme data" in errors
    assert "presentation cyberpunk missing injected manifest data" in errors
    assert "presentation cyberpunk missing hash navigation support" in errors
    assert "presentation cyberpunk missing hashchange navigation support" not in errors

    presentation_path.write_text(
        """<!doctype html>
<html>
<body data-fppt-artifact="presentation" data-fppt-renderer="authored">
  <script>const page = Number(location.hash.slice(2) || 1); window.__FPPT_DECK__ = {}; window.__FPPT_THEME__ = {}; window.__FPPT_MANIFEST__ = {};</script>
</body>
</html>
""",
        encoding="utf-8",
    )
    errors, _ = deck_check(tmp_path, "demo")
    assert "presentation cyberpunk missing hashchange navigation support" in errors


def test_static_slide_html_materializes_all_variants():
    deck = _normalize_deck(
        {
            "meta": {"title": "Demo", "author": "Team"},
            "charts": {"growth": {"series": [{"data": [1, 2]}]}},
            "diagrams": {"flow": "flowchart LR\nA-->B"},
            "slides": [
                {"id": "steps", "title": "Steps", "variant": "steps", "content": ["One", "Two"]},
                {"id": "matrix", "title": "Matrix", "variant": "matrix", "items": [{"label": "A", "body": "Body"}]},
                {"id": "demo", "title": "Demo", "variant": "demo", "code": ["fppt deck build"], "demoSteps": ["Run"], "content": ["Explain"]},
                {"id": "qa", "title": "QA", "variant": "qa", "questions": ["Question?"]},
                {"id": "quote", "title": "Quote", "variant": "quote", "content": ["Main quote", "Follow up"]},
                {"id": "diagram", "title": "Diagram", "variant": "diagram", "diagram": "flow", "content": [{"body": "Diagram note"}]},
                {"id": "chart", "title": "Chart", "variant": "chart", "chart": "growth"},
                {"id": "ghost", "title": "Ghost", "section": "missing"},
            ],
        }
    )
    defensive_html = _render_static_slides_html({"slides": ["raw"]}, {"id": "paper"})
    assert defensive_html == ""
    html = _render_static_slides_html(deck, {"id": "paper", "label": "Paper"})
    assert "step-card" in html
    assert "Paper" not in html
    assert "<span>FPPT</span>" in html
    assert "<h3>A</h3><p>Body</p>" in html
    assert "fppt deck build" in html
    assert "<span>Run</span>" in html
    assert 'class="questions"' in html
    assert "<blockquote>Main quote</blockquote>" in html
    assert "<li>Follow up</li>" in html
    assert "flowchart LR" in html
    assert "<li>Diagram note</li>" in html
    assert "chart-box" in html
    assert "missing" in html


def test_builds_mece_runtime_deck(tmp_path):
    write_deck(tmp_path, "skill", MECE_DECK)
    assert deck_validate(tmp_path, "skill") == ([], [])
    out = deck_build(tmp_path, "skill")
    manifest = json.loads((out.parent / "manifest.json").read_text(encoding="utf-8"))
    html = (out.parent / manifest["themes"][0]["path"]).read_text(encoding="utf-8")
    assert "Build Agent Skills" in html
    assert "skillLoop" in html
    assert "<li>Content field should render as slide bullets.</li>" in html
    assert "Content field should render as slide bullets." in html
    assert "s.content" in html
    assert "Charts should become visual evidence" in html
    assert "ApexCharts" in html
    assert "mermaid.min.js" in html
    assert "mermaid-source" in html
    assert "chart-box" in html
    assert 'data-chart="' in html
    assert 'if(!stage.querySelector(".slide"))' in html
    assert "<span>FPPT</span>" in html
    assert "window.fpptExportPdf" in html
    assert "themeSelect" not in html
    assert manifest["themes"][1]["label"] == "Paper Studio"
    errors, warnings = deck_check(tmp_path, "skill")
    assert errors == []
    assert "used generic fallback renderer" in "\n".join(warnings)


def test_build_rejects_invalid_source(tmp_path):
    write_deck(tmp_path, "bad", "meta: {}")
    with pytest.raises(DeckError, match="meta.title"):
        deck_build(tmp_path, "bad")


def test_check_returns_validation_errors(tmp_path):
    errors, warnings = deck_check(tmp_path, "missing")
    assert "deck source not found" in errors[0]
    assert warnings == []


def test_render_static_html_defaults():
    html = _render_static_html({"slides": [{"id": "intro"}, "bad"]})
    assert '<html lang="en">' in html
    assert "Untitled Deck" in html
    assert 'data-fppt-artifact="shell"' in html
    assert 'class="deck-stage"' not in html
    assert "Cyberpunk Neon" in html
    assert "Paper Studio" in html


def test_render_shell_and_presentation_defaults():
    deck = _normalize_deck({"meta": {"title": "Demo", "language": "en"}, "slides": [{"id": "intro"}]})
    theme = {"id": "custom", "label": "Custom", "tokens": {"background": "#fff", "foreground": "#111"}}
    manifest = _build_manifest(deck, [theme])
    shell = _render_shell_html(manifest)
    presentation = _render_presentation_html(deck, theme)
    assert "shellI18n" in shell
    assert "presentations/custom.html" in shell
    assert '"id": "intro"' in presentation
    assert "#fff" in presentation
    assert "presentation-app" not in presentation


def test_build_uses_configured_theme_catalog(tmp_path, monkeypatch):
    theme_library = tmp_path / "theme-library"
    theme_library.mkdir()
    monkeypatch.setenv("FPPT_THEME_DIR", str(theme_library))
    (theme_library / "studio.yaml").write_text(
        """\
version: 1
id: studio
label: Studio Theme
prompt: Use editorial layouts.
tokens:
  background: "#ffffff"
  foreground: "#111111"
""",
        encoding="utf-8",
    )
    write_deck(
        tmp_path,
        "theme",
        VALID_DECK
        + """\
themes:
  - studio
""",
    )
    out = deck_build(tmp_path, "theme")
    manifest = json.loads((out.parent / "manifest.json").read_text(encoding="utf-8"))
    presentation = (out.parent / "presentations" / "studio.html").read_text(encoding="utf-8")
    assert manifest["themes"] == [{"id": "studio", "label": "Studio Theme", "path": "presentations/studio.html"}]
    assert "Studio Theme" in out.read_text(encoding="utf-8")
    assert "Use editorial layouts." not in out.read_text(encoding="utf-8")
    assert "#ffffff" in presentation


def test_build_uses_workspace_theme_catalog(tmp_path, monkeypatch):
    monkeypatch.setenv("FPPT_THEME_DIR", str(tmp_path / "empty-package-themes"))
    project = tmp_path / ".fppt" / "projects" / "talk"
    workspace_themes = tmp_path / ".fppt" / "themes"
    workspace_themes.mkdir(parents=True)
    (workspace_themes / "brand.yaml").write_text(
        """\
version: 1
id: brand
label: Brand Theme
prompt: Use #B30043 for accents and #FFE6ED for background.
tokens:
  background: "#FFE6ED"
  foreground: "#1d2939"
  accent: "#B30043"
""",
        encoding="utf-8",
    )
    write_deck(
        project,
        "brand-talk",
        VALID_DECK
        + """\
themes:
  - brand
""",
    )
    out = deck_build(project, "brand-talk")
    manifest = json.loads((out.parent / "manifest.json").read_text(encoding="utf-8"))
    presentation = (out.parent / "presentations" / "brand.html").read_text(encoding="utf-8")
    assert manifest["themes"] == [{"id": "brand", "label": "Brand Theme", "path": "presentations/brand.html"}]
    assert "#B30043" in presentation
    assert "#FFE6ED" in presentation


def test_build_filters_unknown_theme_ids_from_static_html(tmp_path, monkeypatch):
    theme_library = tmp_path / "theme-library"
    theme_library.mkdir()
    monkeypatch.setenv("FPPT_THEME_DIR", str(theme_library))
    (theme_library / "public.yaml").write_text(
        "id: public\nlabel: Public\nprompt: Public theme.\ntokens: {}\n",
        encoding="utf-8",
    )
    write_deck(
        tmp_path,
        "theme-filter",
        VALID_DECK
        + """\
themes:
  - public
  - private-company-theme
""",
    )
    out = deck_build(tmp_path, "theme-filter")
    manifest = json.loads((out.parent / "manifest.json").read_text(encoding="utf-8"))
    assert [theme["id"] for theme in manifest["themes"]] == ["public"]
    assert "private-company-theme" not in out.read_text(encoding="utf-8")


def test_normalize_flat_and_nested_sources():
    flat = _normalize_deck({"slides": [{"id": "intro", "title": "Intro"}]})
    assert flat["sections"][0]["id"] == "main"
    assert flat["slides"][0]["section"] == "main"
    nested = _normalize_deck(
        {
            "sections": [
                {"id": "s1", "label": "S1", "slides": [{"id": "a", "title": "A"}]},
                "bad",
            ]
        }
    )
    assert nested["slides"][0]["section"] == "s1"


def test_validate_quality_gates(tmp_path):
    write_deck(
        tmp_path,
        "quality",
        """\
meta:
  title: Quality
  author: Team
  language: en
requirements:
  - missing
sections:
  - id: main
    label: Main
    slides:
      - id: bad
        title: Bad
        variant: galaxy
        speakerPrompt: Do not show this.
        chart: missingChart
        diagram: missingDiagram
""",
    )
    errors, warnings = deck_validate(tmp_path, "quality")
    assert "Requirement is not covered by any slide: missing" in errors
    assert "Slide bad contains speaker/internal prompt fields; keep end-user content clean." in errors
    assert "Slide bad references missing chart missingChart." in errors
    assert "Slide bad references missing diagram missingDiagram." in errors
    assert "Slide bad uses unknown variant 'galaxy'." in "\n".join(errors)
    assert "Section main should explain its MECE role." in warnings


def test_validate_section_shape_errors(tmp_path):
    write_deck(
        tmp_path,
        "sections",
        """\
meta:
  title: Sections
  author: Team
  language: en
sections:
  - raw
  - id: dup
    meceRole: Role
    slides: {}
  - id: dup
    label: Duplicate
    meceRole: Role
    slides:
      - id: one
        title: One
""",
    )
    errors, _ = deck_validate(tmp_path, "sections")
    assert "sections[0] must be a mapping" in errors
    assert "Section dup must have a label." in errors
    assert "Section dup.slides must be a list." in errors
    assert "duplicate section id: dup" in errors


def test_validate_additional_gate_edges(tmp_path):
    write_deck(
        tmp_path,
        "edges",
        """\
meta:
  title: Edges
  author: Team
  language: en
requirements: nope
sections:
  - label: Missing ID
    meceRole: Role
    slides: []
  - id: main
    label: Main
    meceRole: Role
    slides:
      - id: ghost
        title: Ghost Section
        section: missing
      - id: diagram
        title: Diagram
        variant: diagram
      - raw
""",
    )
    errors, warnings = deck_validate(tmp_path, "edges")
    assert "sections[0].id is required" in errors
    assert "slides[2] must be a mapping" in errors
    assert "requirements must be a list" in errors
    assert "Slide diagram is diagram variant but has no diagram reference." in warnings


def test_private_validators_keep_defensive_edges_covered():
    errors: list[str] = []
    warnings: list[str] = []
    _validate_slides({"slides": "bad", "sections": []}, errors, warnings)
    assert errors == ["slides must be a list"]

    errors = []
    _validate_slides(
        {"slides": [{"id": "ghost", "title": "Ghost", "section": "missing"}], "sections": [{"id": "main"}]},
        errors,
        warnings,
    )
    assert errors == ["Slide ghost references unknown section: missing"]

    errors = []
    _validate_requirements({"requirements": None}, errors, warnings)
    assert errors == []

    errors = []
    _validate_assets({"slides": ["bad"]}, errors)
    assert errors == []


def test_check_detects_corrupt_static_html(tmp_path):
    write_deck(tmp_path, "demo", VALID_DECK)
    out = deck_build(tmp_path, "demo")
    out.write_text("<html></html>", encoding="utf-8")
    (out.parent / "presentations" / "cyberpunk.html").write_text("<html></html>", encoding="utf-8")
    errors, _ = deck_check(tmp_path, "demo")
    assert "static shell missing runtime fragment: class=\"presentation-app\"" in errors
    assert "presentation cyberpunk missing runtime fragment: class=\"deck-stage\"" in errors
    assert "presentation cyberpunk missing packaged slide data: intro" in errors


def test_check_detects_split_artifact_manifest_edges(tmp_path):
    write_deck(tmp_path, "demo", VALID_DECK)
    out = deck_build(tmp_path, "demo")
    manifest = out.parent / "manifest.json"

    manifest.unlink()
    errors, _ = deck_check(tmp_path, "demo")
    assert errors == ["static deck missing manifest.json"]

    manifest.write_text("{bad", encoding="utf-8")
    errors, _ = deck_check(tmp_path, "demo")
    assert "static deck manifest is invalid JSON" in errors[0]

    manifest.write_text(json.dumps({"themes": []}), encoding="utf-8")
    errors, _ = deck_check(tmp_path, "demo")
    assert errors == ["static deck manifest must include themes"]

    manifest.write_text(json.dumps({"themes": ["bad", {"id": "ghost", "path": "presentations/missing.html"}]}), encoding="utf-8")
    errors, _ = deck_check(tmp_path, "demo")
    assert "static deck manifest theme entries must be mappings" in errors
    assert "static deck missing presentation page: presentations/missing.html" in errors


def test_check_detects_shell_and_presentation_boundary_violations(tmp_path):
    write_deck(tmp_path, "demo", VALID_DECK)
    out = deck_build(tmp_path, "demo")
    with out.open("a", encoding="utf-8") as file:
        file.write('<main class="deck-stage"></main>')
    presentation = out.parent / "presentations" / "cyberpunk.html"
    with presentation.open("a", encoding="utf-8") as file:
        file.write('<div class="presentation-app"></div>')

    errors, _ = deck_check(tmp_path, "demo")
    assert "static shell must not contain presentation deck-stage markup" in errors
    assert "presentation cyberpunk must not contain shell presentation-app markup" in errors
