# Yuan-PPT

[简体中文](README.md) · [Install](#install--dependencies) · [Architecture](#dual-track-architecture--patch-round-trip) · [8 Layout Families](#8-structural-layout-families--16-personas) · [CLI Pipeline](#deterministic-cli-pipeline) · [QA & Benchmark](#four-stage-fail-closed-qa--benchmark) · [Security](SECURITY.md) · [Skill Entry](skills/yuan-ppt/SKILL.md)

**Unified Semantic-IR Dual-Track Presentation Skill (`v1.4.0`)** for Claude Code, Codex, Cursor, Antigravity, and open Agent Skill hosts.

AI slide generators usually force a trade-off. HTML slide tools give fine typographic control and browser interaction, yet clients cannot edit the output inside PowerPoint. Direct `.pptx` scripts keep slides editable, yet often produce rigid layouts and skip rendered overflow checks.

`yuan-ppt` compiles one coordinate-free semantic source (`deck-ir.json`) into three synchronized deliverables: a **native editable `.pptx`**, a **zero-CDN offline single-file `.html`**, and a **selectable vector `.pdf`**. Reviewers can edit copy or drop comments in the browser, export a patch file, write it back to `deck-ir.json`, and rebuild all formats without losing manual edits.

![Yuan-PPT v1.4.0 dual-track side-by-side render: offline interactive HTML on the left, LibreOffice-rendered native editable PPTX on the right](docs/images/hero-dual-track.png)

> Rendered live from the public synthetic benchmark deck [`b1_commercial_dd.json`](skills/yuan-ppt/evals/cases/b1_commercial_dd.json) (`swiss-editorial`, 9 slides): single-file `deck.html` is `124 KB` with zero external CDN calls, and `deck.pptx` contains `201` native text shapes, native `<c:chart>` and table objects, `9/9` speaker notes, and `0` flattened bitmap slides (`editableFidelity = 1.0`).

## Why Single-IR Dual-Track

The recipient’s editing, offline playback and template requirements determine which workflow fits.

| Workflow | Editing model | Delivery check |
| --- | --- | --- |
| HTML only | Browser or source edits | Test fonts, charts and controls offline |
| Web to PPTX | Map web elements to Office objects | Check for layout drift and flattened objects |
| Native OOXML | Edit in Office | Check masters, chart source data and fonts |
| Full-slide images | Replace an image | Check whether text or data edits require a redraw |
| Yuan-PPT dual track | Semantic IR, Office objects and browser comments | Compare titles, data and revisions across outputs |

[PPT-Skill-Bench v1.2](skills/yuan-ppt/scripts/bench_score.py) weights narrative at 14%, visual design at 24%, native editing at 18%, charts at 12%, and comments, templates, QA and compliance at 8% each. Four separate gates cover compliance, editability, content integrity and layout.

- All totals, visual scores, targets, dimensions and leaderboard scores use one decimal place, e.g. **8.5 / 10**. See the [scoring protocol](skills/yuan-ppt/references/qa-and-benchmark.md).
- Static CI normalizes six measured dimensions by their combined weight of 68% and requires **8.5 / 10**. D2, D7 and the independent visual score are marked `not_run`. Static results stay off the full leaderboard.
- **Separate visual and full-stack scores**: `bench_score.py` reports `visual_taste_score` (visual presentation quality) independently from `total_score` (full-stack engineering score) so OOXML or licensing points never hide layout weaknesses.
- **Anti-inflation ceiling**: Without external blinded calibration, `D2` (visual architecture and anti-template craft, `24%` weight) caps at `7.2 / 10`, and drops to `6.2 / 10` if headless Chromium detects half-empty dead boxes (`dead_boxes > 0`).

## Dual-Track Architecture & Patch Round-Trip

The pipeline runs in four deterministic stages: multi-source intake, Fail-Closed IR validation, dual-track compilation, and runtime visual QA. Browser edits flow back to `deck-ir.json` as locked fields so later AI iterations do not overwrite human changes.

![Yuan-PPT single-IR dual-track architecture, browser patch round-trip loop, and four-stage Fail-Closed QA](docs/images/architecture-pipeline.png)

### Track A · Native Editable `.pptx`

Built by [`compile_pptx.py`](skills/yuan-ppt/scripts/compile_pptx.py) and [`template_bridge.py`](skills/yuan-ppt/scripts/template_bridge.py):

- **Custom OOXML theme injection**: Writes the selected persona palette and font pair directly into `theme1.xml` (`a:clrScheme` / `a:fontScheme`) and strips default PowerPoint shape shadows (`effectRef idx="0"`).
- **Native charts, tables, and diagrams**: Emits real PowerPoint `<c:chart>` charts plus native editable shapes, connectors, and text boxes for waterfall bridges and all five conceptual diagram archetypes.
- **Lossless crop and media provenance**: Crops photos around declared `protectedRegion` coordinates and verifies `.provenance.json` SHA-256 digests.
- **Corporate templates and reverse ingestion**: [`template_bridge.py`](skills/yuan-ppt/scripts/template_bridge.py) inspects existing `.pptx/.potx` layouts, fills placeholders without altering masters, and clears unused placeholder ghosts. [`ingest_pptx.py`](skills/yuan-ppt/scripts/ingest_pptx.py) reads an existing `.pptx` without modifying it, extracts deduplicated images with SHA-256 sidecars, and scaffolds a starting `deck-ir.json`.

### Track B · Offline Single-File `.html` + Selectable Vector `.pdf`

Built by [`compile_html.py`](skills/yuan-ppt/scripts/compile_html.py) and [`build_pdf_and_qa.mjs`](skills/yuan-ppt/scripts/build_pdf_and_qa.mjs):

- **Zero-CDN offline playback**: Renders on a scaled `1920×1080` stage with no external font or script requests.
- **Built-in browser controls**:
  - Press `P` for dual-screen Presenter Mode (current slide, next slide, speaker notes, timer, synced over `BroadcastChannel`).
  - Press `E` to edit headlines and copy directly on the slide.
  - Press `C` to pin `@slide-comment` annotations anywhere on a slide and export `deck-patch.json`.
- **Atomic round-trip sync**: [`apply_patch.py`](skills/yuan-ppt/scripts/apply_patch.py) writes `deck-patch.json` back into `deck-ir.json` and locks edited fields before recompiling `.html`, `.pdf`, and `.pptx`.
- **Zero-npm vector PDF**: [`build_pdf_and_qa.mjs`](skills/yuan-ppt/scripts/build_pdf_and_qa.mjs) drives local Chrome/Chromium over `--remote-debugging-pipe` (no TCP ports, isolated temporary profile cleaned on exit) to export 16:9 vector PDFs with selectable text.

## 8 Structural Layout Families & 16 Personas

[`personas.json`](skills/yuan-ppt/assets/themes/personas.json) defines eight distinct structural grammars and sixteen WCAG AA verified personas. Run `init_deck.py list-personas` to inspect the full catalog, or `init_deck.py audition` to preview three real-content cover styles before committing to one.

![Gallery of all 8 structural layout families and 16 WCAG-verified personas rendered live](docs/images/personas-8-families.png)

| Structural Family (`layout_family`) | Personas (`persona`) | Layout & Material Grammar | Best Fit |
| :--- | :--- | :--- | :--- |
| **`swiss-grid`** | `swiss-editorial`, `constructivist-bold` | Full-bleed Klein Blue or constructivist blocks, 48/52 split canvases, 5-tier geometric halftone bottom waves, `135°` rulers | Investment memos, due diligence, technical launches |
| **`boardroom-editorial`** | `executive-navy`, `academic-journal` | Warm parchment surface, serif display titles, three-line publication tables, Guilloché wave horizons | Board packs, financial reviews, academic defenses |
| **`editorial-print`** | `monocle-print`, `botanical-paper` | Double-rule mastheads, archival warm paper, multi-harmonic organic contour lines | Supply-chain studies, market research, consumer strategy |
| **`dark-instrument`** | `technical-sublime`, `keynote-zen` | Anti-halation obsidian surface, monospace telemetry grids, low-glare horizon contours | AI infrastructure reviews, engineering postmortems, stage keynotes |
| **`atelier-luxury`** | `champagne-plum`, `silk-noir` | Didone bilingual mastheads, `editorial-clean` chrome (no IC chips), multi-image moodboards, 4-zone composite Bento | Brand proposals, consumer portfolios, lookbooks, product launches |
| **`architectural-blueprint`** | `cobalt-blueprint`, `drafting-vellum` | Dual-scale `40px`/`200px` drafting grid, corner registration crop marks, vernier ticks, `30°` isometric wireframe horizon | Hardware & robotics, semiconductors, EV/energy engineering |
| **`zen-washi`** | `celadon-ink`, `cinnabar-scroll` | Warm rice-paper surface, right-edge book margin rule, square seal mark (`editorial-clean`), layered ink-wash mountain ridges | Cultural/tea/wellness brands, museum exhibitions, ESG, annual reviews |
| **`startup-neo`** | `stripe-studio`, `amber-pitch` | `12px` modern cards, pill eyebrow tags, tight geometric sans headlines, radial halftone dot-wave mesh | Fundraising pitch decks, SaaS/AI launches, Demo Day |

## Safe-Zone Substrates, Charts & Conceptual Diagrams

Code-generated slides often look flat when every surface is a solid hex fill or when strategy models collapse into three plain bullet boxes. `yuan-ppt` compiles tactile bottom substrates, 14 vector chart renderers, and 5 conceptual diagram archetypes across both HTML and native `.pptx`.

![Close-up of safe-zone bottom substrates, 14 vector charts, and 5 dual-track native conceptual diagrams](docs/images/diagrams-and-substrate.png)

- **Safe-zone bottom substrates**: On HTML, the Canvas engine reads bounding boxes of titles, KPIs, body blocks, and footers, attenuating background waves with a cosine falloff behind text while keeping open margins textured. On `.pptx`, Pillow renders a `144 DPI` transparent RGBA layer at `z-order 0` so every text box above it remains 100% editable.
- **14 vector chart renderers & 5 dual-track conceptual diagrams**: Generated offline with zero third-party chart libraries:

| Category | Engine | Supported Types |
| :--- | :--- | :--- |
| Trend & Composition Charts | [`chart_engine.py`](skills/yuan-ppt/scripts/chart_engine.py) | `combo_bar_line`, `stacked_100_bar`, `marimekko`, `slopegraph`, `small_multiples`, `kpi_strip` |
| Bridge, Sensitivity & Valuation | [`chart_engine.py`](skills/yuan-ppt/scripts/chart_engine.py) | `waterfall`, `tornado`, `diverging_bar`, `football_field`, `quadrant_biplot`, `sankey`, `heatmap_matrix`, `odi_opportunity` |
| 5 Dual-Track Conceptual Diagrams | [`diagram_engine.py`](skills/yuan-ppt/scripts/diagram_engine.py) | `venn_lenses`, `bottleneck_staves`, `ascending_staircase`, `decision_branch`, `storyboard_qa` (inline SVG + native PowerPoint shapes) |
- **21 semantic slide roles ([`curation_layouts.py`](skills/yuan-ppt/scripts/curation_layouts.py))**: Supports covers, summaries, KPI walls, charts, comparisons, tables, roadmaps, plus `portfolio_wall`, `case_moodboard` (four gallery variants), `team_roster`, `composite_bento`, `quote_thesis`, and `concept_diagram`.

## Four-Stage Fail-Closed QA & Benchmark

Every check writes machine-readable JSON reports and marks unrun browser or LibreOffice stages as `skipped` instead of claiming visual sign-off from static checks:

1. **Stage 1 · IR Contract, Secret Guard & De-AI Gate ([`validate_ir.py`](skills/yuan-ppt/scripts/validate_ir.py), [`prose_gate.py`](skills/yuan-ppt/scripts/prose_gate.py))**: Exits with code `2` without echoing matched values if suspected secrets appear; reports schema, visual-width budget, chart contract, evidence ledger (`fact` / `observation` / `inference` / `illustrative`), and image-prompt leaks in one pass; verifies zero numeric, code, or citation drift with `--draft-ir`; supports SSRF-guarded URL checks via `--check-urls`.
2. **Stage 2 · OOXML Editability & WCAG Probe ([`audit_outputs.py`](skills/yuan-ppt/scripts/audit_outputs.py))**: Validates XML parts inside `.pptx`, theme injection, native charts/tables/notes, and `editableFidelity`, plus offline zero-CDN compliance and WCAG contrast ratios on `.html`.
3. **Stage 3 · Dual-Render Visual QA & Repair Packet ([`build_pdf_and_qa.mjs`](skills/yuan-ppt/scripts/build_pdf_and_qa.mjs), [`verify_pptx_visual.py`](skills/yuan-ppt/scripts/verify_pptx_visual.py))**: Inspects rendered slides in headless Chrome for DOM overflow, pairwise overlaps, broken images, and dead boxes; renders `.pptx` via LibreOffice into `pptx-contact-sheet.png`, checks selectable PDF fonts, and writes `repair_packet.json`.
4. **Stage 4 · `PPT-Skill-Bench v1.2` Scoring ([`bench_score.py`](skills/yuan-ppt/scripts/bench_score.py))**: Computes the four veto gates and eight dimension scores from real QA outputs and skill footprint (enforced under `<= 80` files and `<= 3 MB` by [`check_repository.py`](scripts/check_repository.py)).

## Explicit Non-Goals

- **Not a timeline video editor or 3D animation suite**: Focused on high-density investment memos, board decks, brand proposals, product launches, and research defenses.
- **No inflated visual claims**: Missing Chrome/Chromium or LibreOffice binaries mark Stage 3 as `skipped` rather than passing visually.
- **No closed binaries or cloud telemetry**: Source-only MIT distribution; scripts make zero network calls unless `--check-urls` is explicitly passed.

## Install & Dependencies

### Install the Skill

```bash
# Skills CLI (Claude Code / Codex / Cursor / Antigravity)
npx skills add n9896027/yuan-ppt -g
```

```text
# Claude Code plugin marketplace
/plugin marketplace add n9896027/yuan-ppt
/plugin install yuan-ppt@yuan-ppt
```

```bash
# Manual clone (Codex / local skills directory)
git clone https://github.com/n9896027/yuan-ppt.git
cp -R yuan-ppt/skills/yuan-ppt "${CODEX_HOME:-$HOME/.codex}/skills/"
```

### Runtime Dependencies

| Stage | Platforms | Required Tools |
| :--- | :--- | :--- |
| Deck init, Markdown/CSV and reverse `.pptx` ingest, Stage 1 validation, Track A `.pptx` build, Track B `.html` build, 14 SVG charts, Stage 2 audit | macOS / Linux / Windows | **Python 3.9+** (`python-pptx`, `Pillow`, `lxml`) |
| Stage 3a selectable vector `.pdf` and DOM overflow/overlap/dead-box checks | macOS / Linux / Windows | **Node.js 18+** (zero `npm` deps) + local Chrome / Chromium |
| Stage 3b `.pptx` slide rendering and contact-sheet QA | macOS / Linux / Windows | Local **LibreOffice** (`soffice`) + `pdftoppm` (poppler) |

## Deterministic CLI Pipeline

```bash
SKILL_DIR="skills/yuan-ppt"

# 1. List all 8 families / 16 personas, initialize workspace, and render 3-style live auditions
python3 "$SKILL_DIR/scripts/init_deck.py" list-personas
python3 "$SKILL_DIR/scripts/init_deck.py" init --dir ./my-deck --title "Quarterly Review" --persona swiss-editorial
python3 "$SKILL_DIR/scripts/init_deck.py" audition --ir ./my-deck/deck-ir.json --out-dir ./my-deck/audition

# Optional: read-only reverse extraction of an existing .pptx
python3 "$SKILL_DIR/scripts/ingest_pptx.py" --pptx ./existing.pptx --out-dir ./my-deck --persona champagne-plum

# 2. Stage 1: secret guard, schema, visual width budget, evidence ledger, and de-AI validation
python3 "$SKILL_DIR/scripts/validate_ir.py" --ir ./my-deck/deck-ir.json --out ./my-deck/qa/stage1-ir.json

# 3. Compile native editable .pptx and offline single-file .html from the same IR
python3 "$SKILL_DIR/scripts/compile_pptx.py" --ir ./my-deck/deck-ir.json --out ./my-deck/dist/deck.pptx
python3 "$SKILL_DIR/scripts/compile_html.py" --ir ./my-deck/deck-ir.json --out ./my-deck/dist/deck.html

# Optional: fill an existing corporate .pptx/.potx template instead of compile_pptx.py
python3 "$SKILL_DIR/scripts/template_bridge.py" inspect --template ./corp.pptx --out ./my-deck/template-manifest.json
python3 "$SKILL_DIR/scripts/template_bridge.py" fill --template ./corp.pptx --ir ./my-deck/deck-ir.json --out ./my-deck/dist/deck-branded.pptx

# 4. Stage 2 & 3: OOXML/WCAG audit + vector PDF/DOM telemetry + LibreOffice PPTX visual QA
python3 "$SKILL_DIR/scripts/audit_outputs.py" \
  --ir ./my-deck/deck-ir.json --pptx ./my-deck/dist/deck.pptx --html ./my-deck/dist/deck.html \
  --out ./my-deck/qa/stage2-audit.json
node "$SKILL_DIR/scripts/build_pdf_and_qa.mjs" \
  --html ./my-deck/dist/deck.html --out-dir ./my-deck/qa --pdf-out ./my-deck/dist/deck.pdf
python3 "$SKILL_DIR/scripts/verify_pptx_visual.py" \
  --pptx ./my-deck/dist/deck.pptx --out-dir ./my-deck/qa/pptx-visual \
  --html-pages-dir ./my-deck/qa/html-pages --pdf ./my-deck/dist/deck.pdf \
  --stage1 ./my-deck/qa/stage1-ir.json --stage2 ./my-deck/qa/stage2-audit.json \
  --stage3-html ./my-deck/qa/stage3-html-qa.json --repair-out ./my-deck/qa/repair_packet.json

# 5. Apply browser inline edits / @slide-comment annotations back to deck-ir.json
python3 "$SKILL_DIR/scripts/apply_patch.py" --ir ./my-deck/deck-ir.json --patch ./my-deck/deck-patch.json --out ./my-deck/deck-ir.json
```

## Verify Locally & Repository Layout

Install pytest, then run unit tests, repository integrity checks, and the full end-to-end synthetic self-test suite from the repository root:

```bash
python3 -W error -m pytest -q
python3 -W error -m unittest discover -s tests -v
python3 -W error scripts/check_repository.py
# Static checks without browser or LibreOffice rendering
python3 -W error skills/yuan-ppt/evals/run_self_test.py --ci
# Full local evaluation with both renderers installed
python3 -W error skills/yuan-ppt/evals/run_self_test.py
```

```text
yuan-ppt/
├── docs/images/                  # Live-rendered showcase images (public MIT synthetic demos only)
├── scripts/check_repository.py   # Repo integrity, version sync, footprint cap, privacy & XSS gate
├── tests/                        # Unit test suite (context decoupling, diagrams, ingest, patch sync)
└── skills/yuan-ppt/              # Portable skill package
    ├── SKILL.md                  # Skill entry and seven hard gates
    ├── assets/                   # deck-ir.schema.json, personas.json (16 personas), icons.json
    ├── references/               # Progressive-disclosure guides for narrative, personas, OOXML, QA
    ├── scripts/                  # Deterministic Python/Node compiler, audit, and scoring scripts
    └── evals/                    # B1/B2/B6 synthetic cases and run_self_test.py
```

## License & Security

- Released under the [MIT License](LICENSE). See [SECURITY.md](SECURITY.md) for secret-handling rules and private vulnerability reporting.
- Full release history is recorded in [CHANGELOG.md](CHANGELOG.md).
