# Changelog

All notable changes to `yuan-ppt` are documented in this file.

## [1.4.0] - 2026-12-02

### Added & Changed
- **Expanded Visual Catalog to 8 Structural Layout Families × 16 WCAG-Verified Personas (`personas.json`, `deck-ir.schema.json`, `compile_html.py`, `compile_pptx.py`)**:
  - **`architectural-blueprint`** (`cobalt-blueprint` dark / `drafting-vellum` light): Dual-scale `40px`/`200px` drafting grid, corner registration crop-marks (`┌ ┐ └ ┘`), technical border blocks, and dual-track vernier scale + `30°` isometric wireframe projection horizon substrate.
  - **`zen-washi`** (`celadon-ink` / `cinnabar-scroll`): Warm rice-paper surface, traditional right-side book margin hairline (`书口线`), vermilion/jade square seal accent (`editorial-clean`), and dual-track Song-Dynasty layered ink-wash mountain ridge substrate (`水墨叠嶂`).
  - **`startup-neo`** (`stripe-studio` light / `amber-pitch` dark): Modern `12px` card/panel geometry, rounded pill eyebrow tags, tight heavy sans headings, and dual-track radial halftone dot-wave mesh substrate (`渐变微点波阵`).
- **Dual-Track Safe-Zone Substrate Parity (`compile_html.py`, `compile_pptx.py`)**: Implemented clean-room MIT HTML5 Canvas and Pillow `144 DPI` transparent `z-0` RGBA substrate engines for all 3 new families with automatic text-box cosine attenuation (`editableFidelity = 1.0`).
- **Persona Discovery CLI & Headless Canvas Stability (`init_deck.py`, `build_pdf_and_qa.mjs`)**: Added `init_deck.py list-personas [--json]` to inspect all 8 families × 16 personas; updated `build_pdf_and_qa.mjs` browser discovery to prefer full local Chrome/Chromium before `chrome-headless-shell` so HTML5 Canvas substrates render reliably across all layout families on macOS.

## [1.3.0] - 2026-12-01

### Changed & Added
- **5th Structural Family `atelier-luxury` & `editorial-clean` Chrome (`personas.json`, `curation_layouts.py`, `compile_html.py`, `compile_pptx.py`)**: Added `champagne-plum` (`#FAF8F6` + `#6B4256` Didone serif) and `silk-noir` (`#121013` + `#E2BA87`) personas (total 10 WCAG-verified personas across 5 structural families), bilingual serif+CJK mastheads (`lux-head`), and clean brand signatures—eliminating hardcoded due-diligence copy (`量化熔断红线`, `VALUE TRAP`, `原提案风险敞口`) from non-IC brand & portfolio decks.
- **Multi-Image Curation, Portfolio Wall, Team Roster & Composite Case Bento (`curation_layouts.py`)**: Full dual-track HTML/PDF + 100% native editable OOXML `.pptx` support for `portfolio_wall` (brand logo matrix + silk hero), right-bleed `quote_thesis`, `case_moodboard` (`pillars_3`, `staggered_gallery`, `channel_proof`, `split_chronology`), `team_roster`, 4-zone `composite_bento`, `2×3` 6-KPI walls, and circular-portrait `closing` slides—plus CJK widow guards (`esc_nw`) and strict unit-whitelist `split_metric_html`.
- **Dual-Track Conceptual Diagram Engine & Reverse `.pptx` Extractor (`diagram_engine.py`, `ingest_pptx.py`, `validate_ir.py`, `chart_engine.py`)**: Added 6 conceptual diagram archetypes (`venn_lenses`, `ascending_staircase`, `decision_branch`, `bottleneck_staves`, `storyboard_qa`, `diagnosis_cards`) rendered as zero-collision SVG in HTML and 100% native editable shapes/connectors in PowerPoint; unified `stacked_100_bar` + `combo_bar_line` waterline highlights; enforced Stage-1 chart schema validation; and added `ingest_pptx.py` to reverse-extract existing `.pptx` decks with SHA-256 `.provenance.json` sidecars.

## [1.2.0] - 2026-12-01

### Changed & Added
- **Swiss Color-Block & Full-Bleed Asymmetric Architecture (`compile_html.py`, `compile_pptx.py`, `chart_engine.py`, `personas.json`)**: Calibrated directly against human subjective visual benchmarks—introducing full-bleed International Klein Blue (`#002FA7`) covers, monumental top-strip Executive Summaries, deep Obsidian (`#0B0F19`) KPI hero contrast beats, focal inverted spotlight blocks on decisive chart callouts (`P04`) and milestone gate columns (`P08`), auto-synthesized 3-column table insight strips (`P06`), and true edge-to-edge 48/52 & 43/57 full-bleed split canvases on `versus` (`P07`) and `closing` (`P09`) across BOTH Track B HTML/PDF and Track A native editable `.pptx`.
- **4-Family Safe-Zone Substrate & Bottom-Wave Engine (`compile_html.py`, `compile_pptx.py`)**: Clean-room MIT generative materiality engine delivering Swiss geometric halftone bottom waves (`· — + □ ▪`), sinusoidal topographic contours, Guilloché/inkflow/isometric horizon patterns, and `135°` architectural bottom rulers across all 4 layout families—paired with automatic cosine-feathered text-bounding-box attenuation in HTML5 Canvas and `144 DPI` transparent `z-order 0` RGBA substrate layers in native `.pptx` (`editableFidelity = 1.0`).
- **Human-Anchored Dual-Ruler Scoring (`bench_score.py` — `PPT-Skill-Bench v1.2`, `build_pdf_and_qa.mjs`)**: Separated `visual_taste_score` (`0.0–10.0` pure visual rank) from `total_score` (`0.0–10.0` full-stack score) so native OOXML/license points never mask aesthetic rank; elevated `D2` to the largest single benchmark weight (`24%`) and added `split_or_spotlight_slides`, `substrate_craft_slides`, and `safe_masked_substrate_slides` telemetry.

## [1.1.0] - 2026-12-01

### Changed & Added
- **4 Structural Layout Families (`layout_family` in `personas.json`)**: Upgraded all 8 personas from cosmetic palette swaps into 4 structurally distinct layout grammars (`boardroom-editorial`, `swiss-grid`, `editorial-print`, `dark-instrument`) with archival warm paper / obsidian anti-halation surfaces, dot-matrix & coordinate grid fingerprints, double-rule mastheads, and boardroom section progress breadcrumbs.
- **Publication-Grade Visual Architecture (`compile_html.py`, `compile_pptx.py`, `chart_engine.py`)**: Eliminated SaaS admin "boxy half-empty card" patterns across both HTML and native PPTX tracks—introducing split architectural covers with live hero telemetry panels, asymmetric executive summaries, monumental split-unit KPI walls, frameless canvas-integrated SVG charts, three-line publication tables with inline proportional micro-bars, bilateral contrast ledgers (replacing traffic-light red/green boxes), and connected horizontal milestone spines.
- **Rendered Aesthetic Telemetry & `PPT-Skill-Bench v1.1` (`build_pdf_and_qa.mjs`, `bench_score.py`)**: Added DOM dead-box ratio, canvas coverage, and typographic scale contrast telemetry; removed self-grading inflation by strictly capping `D2 <= 7.2 / 10` (`<= 6.2 / 10` if dead boxes exist) unless verified by blinded multi-judge head-to-head competitive evaluation.

## [1.0.0] - 2026-11-30

### Added
- **Unified Semantic Deck IR (`deck-ir.schema.json`)**: Coordinate-free single source of truth capturing deck metadata, visual persona, evidence ledger bindings, energy rhythm (`hero` / `shift` / `steady`), structured slide roles, 14 chart specifications, native diagrams, speaker notes bound by `slide_id`, and `protectedRegion` image contracts.
- **8 Design-System-Anchored Personas (`assets/themes/personas.json`)**: `swiss-editorial`, `executive-navy`, `botanical-paper`, `technical-sublime`, `academic-journal`, `monocle-print`, `constructivist-bold`, and `keynote-zen` — all WCAG contrast verified with zero AI-slop tokens.
- **Track A Native OOXML Compiler (`compile_pptx.py` + `template_bridge.py`)**: Real 16:9 `.pptx` with custom `theme1.xml` (`clrScheme`/`fontScheme`) injection, native `<c:chart>` Office charts, native tables/shapes/notes, `protectedRegion` lossless cropping with `.provenance.json` SHA-256 verification, and corporate `.pptx/.potx` template inspection + slot-preserving fill.
- **Track B Zero-Dependency Single-File HTML + Vector PDF Compiler (`compile_html.py` + `build_pdf_and_qa.mjs`)**: Fixed 1920×1080 scaled stage, 14-type zero-collision vector SVG charts (`chart_engine.py`), unified 1.5px SVG icons, dual-screen Presenter Mode (`P`), inline micro-editor (`E`), `@slide-comment` annotation pins (`C`), `patch.json` round-trip writer (`apply_patch.py`), and zero-npm Pipe-CDP selectable vector PDF export.
- **Four-Stage Fail-Closed QA & `PPT-Skill-Bench v1.0` (`validate_ir.py`, `prose_gate.py`, `audit_outputs.py`, `verify_pptx_visual.py`, `bench_score.py`)**: Credential fail-closed guard, anti-AI-slop & zero-drift numerical verifier, OOXML editability probe, LibreOffice + Chromium contact-sheet visual QA with `repair_packet.json`, and deterministic 4-Veto-Gate / 8-Dimension benchmark scoring.
