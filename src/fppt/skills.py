"""Built-in fppt deck skill template."""

INSTRUCTION = """\
This project uses **fppt** for AI-assisted presentation work.

`.fppt/` is the workspace root. Deck work lives under
`.fppt/projects/<project>/`.
fppt only uses the current working directory's `.fppt/`; never inspect or create
`~/.fppt`, and do not debug fppt by grepping global site-packages.

Before doing fppt work:

1. Run or infer `fppt project list`.
2. Resolve the target project. If none exists, create one from the user's deck
   topic, talk title, or presentation goal with `fppt project create <name>`.
3. Run or infer `fppt preference list` and apply relevant user preferences.
4. Stop for key user decisions instead of generating the whole deck in one pass:
   confirm audience/goals, confirm the MECE outline, and let the user choose
   one or more themes from `fppt theme list`.
5. Ask whether the user has reference examples before looking for inspiration.
   If they provide local paths or explicitly ask to reuse local examples, inspect
   those paths. If they do not have examples, offer to web search for relevant
   presentation references. Do not default to globbing the workspace or `.fppt`
   for example decks.
6. After the MECE outline is confirmed, fill every slide with end-user content:
   point of view, supporting bullets, examples, diagrams, chart configs, demos,
   or quotes. Do not stop at title-only slides.
7. Keep content structure in YAML as the source of truth; adjust YAML values, not built HTML.
8. After each content step, run `fppt deck validate` and fix YAML before continuing.
9. Pause after the first representative slide group for user feedback.
10. Create authored presentation UI before packaging. For every selected theme,
   write `.fppt/projects/<project>/presentations/<deck-id>/<theme-id>.html`.
   This is the AI's design/build work: layout, typography, visual system,
   charts, Mermaid, motion, and slide composition. Do not skip this and do not
   treat `fppt deck build` as the presentation design step.
   The page must follow the FPPT shell contract: read `location.hash` on load,
   listen for `hashchange`, show the matching slide for `#/N`, support
   previous/next keyboard navigation, and keep its slide order/count aligned
   with the manifest outline. For PDF export support, expose a
   `window.fpptExportPdf()` function (or a print stylesheet that lays out every
   slide one-per-page) so the shell's "Export PDF" button can export each page.
   Do not print the theme/style name on end-user slide content.
11. Run a mandatory authored UI smoke loop before packaging: inspect the source
   for injected-data placeholders/usage, `location.hash`, `hashchange`, keyboard
   navigation, and slide count/order; if browser tooling is available, open a
   non-first slide and click another outline item to verify iframe active-slide
   sync. Fix the authored UI before continuing.
12. Run `fppt deck build` only to package the AI-authored presentation into the
    FPPT shell. Use the CLI fallback renderer only when the user explicitly asks
    for a rough draft or when authored UI creation failed and you clearly report
    that fallback.
13. Run `fppt deck check` after packaging, then evaluate the whole presentation
    before user handoff.

Core commands:

- `fppt --help`
- `fppt init`
- `fppt enable opencode`
- `fppt enable codex`
- `fppt project list --json-output`
- `fppt project create <name>`
- `fppt preference list`
- `fppt preference add "<preference>"`
- `fppt preference delete <preference-id>`
- `fppt theme list`
- `fppt theme create <theme-id> --prompt "<theme prompt>"`
- `fppt deck init <deck-id> --project <project>`
- `fppt deck validate <deck-id> --project <project>`
- `fppt deck build <deck-id> --project <project>`
- `fppt deck check <deck-id> --project <project>`

Critical rule: `fppt deck build` is packaging, not design. The AI must author
`presentations/<deck-id>/<theme-id>.html` before running it for a real deck.
If that authored page is missing, stop and create it before build/check.

If command syntax is unclear, run `fppt --help` or
`fppt deck validate --help`. Do not infer paths under `~/.fppt`.
"""


SKILLS = {
    "deck": {
        "name": "fppt-deck",
        "description": "Create MECE/YAML-driven HTML presentation decks with fppt.",
        "content": """\
# fppt Deck SOP

Use this skill for PPT, slides, decks, talks, keynotes, and FPPT HTML presentations.
Run commands from the user's current workspace directory. FPPT does not support
`~/.fppt` as a workspace and should not search the user's home directory.

## Workspace

```text
.fppt/projects/<project>/
├─ decks/
└─ build/
```

Build output is split by responsibility:

```text
build/<deck-id>/
├─ index.html              # neutral FPPT shell: i18n, outline, theme switching
├─ manifest.json           # deck sections and presentation page paths
└─ presentations/<theme>.html
```

Do not merge shell chrome and themed slide rendering into a single UI.

AI-authored presentation UI lives beside the deck source:

```text
.fppt/projects/<project>/
├─ decks/<deck-id>.yaml
└─ presentations/<deck-id>/<theme-id>.html
```

`fppt deck build` packages authored presentation pages first. If
`presentations/<deck-id>/<theme-id>.html` exists, FPPT uses that page and injects
`window.__FPPT_DECK__`, `window.__FPPT_THEME__`, and `window.__FPPT_MANIFEST__`.
The generic runtime renderer is only a fallback for drafts and smoke tests. It
materializes slide content into HTML so agents can inspect and edit page content
after build, but it is not acceptable as the final output for a real presentation
unless the user explicitly asks for a rough draft.

## Non-Negotiable Build Rule

Do not run `fppt deck build` as the next step after `fppt deck validate` for a
real presentation. First create or update authored presentation UI at:

```text
.fppt/projects/<project>/presentations/<deck-id>/<theme-id>.html
```

Then run `fppt deck build` to package that authored page into the neutral shell.
If the authored page does not exist, the CLI will fall back to a generic static
HTML renderer. That fallback writes slide content into HTML for debugging and
agent edits, but it is still a failure of the SOP for production-quality decks,
not a successful final build.

Built-in theme prompt templates live in the fppt code package under
`src/fppt/themes/*.yaml`. User-created custom themes live in the current
workspace under `.fppt/themes/*.yaml`. Both describe visual intent, tone, layout
preferences, and render tokens. Developers can extend fppt by adding built-in
theme YAML files to the package theme library, or by pointing `FPPT_THEME_DIR`
to another built-in theme library during development. Do not write default or
custom themes into `.fppt/projects/<project>/themes`. Do not hard-code private
company themes into public fppt source.

## Required Human Decision Points

Do not complete the whole deck in one uninterrupted pass. Stop and ask the user
to decide at these points unless they already gave explicit answers:

1. Audience, goal, language, and success criteria.
2. MECE outline: propose the section structure and wait for confirmation or edits.
3. Theme direction: run `fppt theme list`, show the available theme choices, and
   ask the user to pick one or more themes or describe a custom theme direction.
4. Reference examples: ask whether the user has local examples, links, brand
   pages, or prior decks to follow. Only inspect local examples when the user
   gives paths or explicitly asks for local reuse. If they have no examples,
   offer to web search for inspiration and use web results only after they agree
   or explicitly request research.
5. Content checkpoint after the first section or representative slide group:
   validate with `fppt deck validate`, summarize what changed, and invite course
   correction before continuing.
6. Content completeness checkpoint before build: confirm every non-cover slide
   has actual end-user content and a suitable expression mode, not only a title.
7. Presentation UI checkpoint before build: generate or update AI-authored
   `presentations/<deck-id>/<theme-id>.html` pages so the output is a designed
   presentation, not just the generic renderer. Check the FPPT shell contract:
   opening `index.html#/N` must show slide N inside the presentation iframe, and
   the authored page must read `location.hash` and listen for `hashchange`.
8. Authored UI smoke loop before build: verify source-level shell contract, then
   use a browser/DOM check when available to open a non-first slide and click a
   different outline item. The iframe active slide must match the shell outline
   after each transition. Fix and repeat until it passes.
9. Final review after `fppt deck build` and `fppt deck check`: evaluate pacing,
   clarity, theme fit, navigation, present mode, and responsive fit before handoff.

## SOP

1. Resolve the target project with `fppt project list`. If the workspace has no
   project yet, create a project name from the user's deck topic, talk title, or
   goal. Do not stop for project-name confirmation unless the user asks.
2. Run `fppt preference list` and apply relevant user preferences. If the user
   states a reusable presentation habit, store it with `fppt preference add`.
   If a stored preference is wrong or obsolete, remove it with
   `fppt preference delete`.
3. Capture goal, audience, point of view, constraints, and language. Stop for
   user confirmation if any of these are ambiguous.
4. Propose a MECE outline before creating full slide content. Stop and ask the
   user to confirm, edit, or reject the outline.
5. Run `fppt theme list`, show the user available theme choices, and stop for
   them to pick one or more preferred themes. If they want a custom reusable
   style, run `fppt theme create` from the workspace root so the custom theme is
   saved under `.fppt/themes/`, then put that theme id in the deck YAML
   `themes:` list before building. Developers can add public built-in themes
   separately under `src/fppt/themes/`.
6. Ask whether the user has reference examples to follow: local files, prior
   decks, screenshots, product pages, or public links. If they provide local
   paths, inspect only those paths. If they have no examples, ask whether to web
   search for comparable presentation references or visual inspiration. Do not
   search the workspace, `.fppt`, or home directories for "examples" without the
   user's explicit direction.
7. Use the confirmed MECE outline and selected theme prompt template(s) to fill
   the deck YAML under `decks/`. For every slide, add meaningful end-user
   content: concise claims, supporting bullets, examples, tradeoffs, questions,
   demo steps, diagrams, or chart configs. Never leave a slide as title-only
   unless it is an intentional cover, section divider, or closing slide.
8. Choose the best expression mode per slide:
   - `content` for claims and supporting bullets.
   - `steps` or `checklist` for procedures and hands-on flows.
   - `matrix` for comparisons and responsibility splits.
   - `diagram` with Mermaid syntax for systems, loops, and relationships.
   - `chart` with ApexCharts-compatible config for quantitative evidence.
   - `demo` for code-to-demo moments and command sequences.
   - `quote` or `qa` only when they sharpen the story.
9. Validate immediately with `fppt deck validate`.
10. Treat validation errors as blockers. Fix YAML until validation passes before
   adding the next section or slide group. Warnings should be reviewed and fixed
   when they affect quality or user intent.
11. Repeat: edit YAML -> validate -> fix YAML. Pause for user feedback after the
   first representative slide group and after any major structure change.
12. Before building, run a content completeness pass: every slide should have a
   clear audience-facing point, supporting material, and an expression mode that
   matches the content. Enrich weak slides with Mermaid diagrams, ApexCharts
   configs, structured matrices, or examples when they communicate better than
   plain text.
13. Generate authored presentation UI for each selected theme. Use the confirmed
   MECE structure, deck YAML, theme prompt, render tokens, charts, Mermaid
   diagrams, fonts, and visual references to create
   `presentations/<deck-id>/<theme-id>.html`. The page should have a distinctive
   layout system, slide composition, typography, motion/entry effects when useful,
   and purposeful use of diagrams/charts. It may read the injected
   `window.__FPPT_DECK__`, `window.__FPPT_THEME__`, and `window.__FPPT_MANIFEST__`,
   but it must not be a thin generic YAML renderer.
14. Implement the FPPT shell navigation contract in the authored page: derive the
   initial slide from `location.hash`, render that slide for `#/N`, support
   `hashchange` updates from the shell, support ArrowLeft/ArrowRight, and keep
   slide ids/order in sync with the deck YAML.
15. Run the authored UI smoke loop before build. At minimum, inspect the authored
   HTML for `location.hash`, `hashchange`, keyboard navigation, and complete
   slide ids/order. When browser tooling is available, serve/open the build or
   authored page, verify a non-first deep link such as `index.html#/4`, click at
   least one different outline item, and confirm the iframe `.slide.active`
   matches the shell status/outline after each transition. If it fails, edit the
   authored UI and repeat before packaging.
16. Before running `fppt deck build`, verify the authored UI file exists for each
   selected theme. If missing, create it. If you cannot create it, stop and tell
   the user you are falling back to the generic renderer instead of presenting it
   as a successful production build.
17. Package the shell and authored presentation pages with `fppt deck build`
   only after validation passes and authored UI exists.
18. Check output with `fppt deck check`. Treat missing injected data, missing
   hash navigation support, or missing hashchange support as blockers, not
   warnings.
19. Evaluate the final presentation as an end-user artifact: outline, pacing,
   theme, readable slide content, navigation, present mode, responsive fit, and
   whether `index.html#/N` opens the same slide selected in the outline and
   outline clicks keep the iframe active slide in sync.
20. Be ready for user feedback after generation. Apply requested changes to the
    YAML source of truth, then rerun validate -> build -> check before handoff.

## Responsibility Split

- AI owns: audience thinking, MECE structure, point of view, slide content,
  requirements coverage, theme choice, YAML edits, and authored presentation UI.
- CLI owns: YAML structure validation, requirement coverage checks, deterministic
  packaging, neutral shell i18n, theme routing, fallback runtime pages, build
  output, and quality gates.

Keep speaker prompts out of end-user slide content.
""",
    }
}
