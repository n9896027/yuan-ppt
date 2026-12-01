# Yuan-PPT

[简体中文](README.md) · [Skill Entry](skills/yuan-ppt/SKILL.md) · [Security Policy](SECURITY.md) · [Changelog](CHANGELOG.md)

**Unified Semantic-IR Dual-Track Presentation Skill** for Claude Code, Codex, Cursor, and open Agent Skill hosts.

From one coordinate-free `deck-ir.json`, `yuan-ppt` (`v1.3.0`) deterministically compiles:
- **Track A · Native Editable `.pptx`**: Custom `theme1.xml` (`clrScheme`/`fontScheme`), real Office `<c:chart>` charts, native conceptual diagrams, shadow-free tables/shapes/speaker notes, `protectedRegion` lossless image cropping, corporate `.pptx/.potx` master-preserving fill (`template_bridge.py`), and read-only reverse `.pptx` ingestion (`ingest_pptx.py`).
- **Track B · Zero-Dependency Offline Single-File `.html` + Selectable Vector `.pdf`**: Fixed `1920×1080` scaled stage, **5 structural layout families × 10 WCAG-verified design personas** (`boardroom-editorial`, `swiss-grid`, `editorial-print`, `dark-instrument`, `atelier-luxury`), multi-image curation moodboards & composite case Bento, 14-type vector SVG charts + 6 strategic diagram archetypes, safe-zone generative substrate engine, dual-screen Presenter Mode (`P`), inline micro-editor (`E`), `@slide-comment` pins (`C`) with one-click `deck-patch.json` round-trip sync (`apply_patch.py`), and zero-npm Pipe-CDP vector PDF export.
- **Four-Stage Fail-Closed QA & `PPT-Skill-Bench v1.2`**: Credential fail-closed guard, anti-AI-slop & zero-drift verifier, OOXML editability probe, Chromium DOM overflow/overlap/dead-box aesthetic telemetry + LibreOffice PPTX contact-sheet verification, and dual-ruler benchmark scoring (`visual_taste_score` + `total_score`).

## Verify Locally

```bash
python3 -W error -m unittest discover -s tests -v
python3 -W error scripts/check_repository.py
python3 -W error skills/yuan-ppt/evals/run_self_test.py
```

Licensed under the [MIT License](LICENSE).
