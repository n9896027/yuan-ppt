#!/usr/bin/env python3
"""
validate_ir.py — Stage 1 Fail-Closed Contract Validator for Yuan-PPT.

Reports ALL P0/P1/P2 findings in a single pass (zero "toothpaste-squeeze" retries):
  - Credential fail-closed check (exit code 2, never echoes secrets)
  - Schema & role/persona/energy whitelist check
  - Visual-width copy budget check (CJK=1.0, ASCII=0.56)
  - Evidence ledger binding, illustrative honesty, optional SSRF-safe live URL check
  - Prompt-leakage & Emoji ban check
  - Built-in prose_gate anti-AI-slop & optional --draft-ir zero-drift check
  - Media path & .provenance.json SHA-256 verification
"""
from __future__ import annotations

import argparse
import hashlib
import ipaddress
import json
import math
import re
import socket
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from deck_security import asset_path

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))

from prose_gate import (  # noqa: E402
    EMOJI_RE,
    PROMPT_LEAK_RE,
    diff_invariants,
    extract_deck_text,
    scan_prose,
    scan_input_secrets,
    scan_secrets_ir,
    check_ir_fields,
    input_path,
    valid_web_url,
)

PERSONAS = json.loads((SKILL_ROOT / "assets" / "themes" / "personas.json").read_text(encoding="utf-8"))
ALLOWED_ROLES = {
    "cover", "agenda", "section_divider", "executive_summary", "kpi_hero",
    "chart_insight", "comparison", "versus", "process_flow", "evidence_wall",
    "table_matrix", "figure_explainer", "portfolio_wall", "case_moodboard",
    "team_roster", "composite_bento", "concept_diagram",
    "risk_decision", "big_statement", "quote_thesis", "closing",
}
ALLOWED_DIAGRAM_TYPES = {
    "venn_lenses", "ascending_staircase", "decision_branch", "bottleneck_staves", "storyboard_qa", "diagnosis_cards",
}
ALLOWED_CHART_TYPES = {
    "bar", "column", "grouped_bar", "line", "combo_bar_line", "waterfall",
    "marimekko", "tornado", "diverging_bar", "football_field", "quadrant_biplot",
    "sankey", "slopegraph", "small_multiples", "heatmap_matrix", "odi_opportunity",
    "kpi_strip", "stacked_100_bar",
}
ALLOWED_ENERGY = {"hero", "shift", "steady"}
ALLOWED_EVIDENCE = {"fact", "observation", "inference", "illustrative"}
SLIDE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
GENERIC_TITLE_RE = re.compile(r"^(?:市场分析|财务数据|项目介绍|总结|总结与展望|概述|目录|背景介绍|Market Analysis|Overview|Summary|Agenda|Introduction|Conclusion)$", re.IGNORECASE)
FORBIDDEN_PLACEHOLDERS_RE = re.compile(r"(?i)\b(?:lorem\s+ipsum|xxx+|todo|tbd|placeholder|ai\s+capital|soundwave|text\s*1)\b|请输入文本|待替换")


def visual_width(text: str) -> float:
    return sum(1.0 if ord(ch) > 127 else 0.56 for ch in str(text or ""))


def is_public_http_url(url: str) -> tuple[bool, str]:
    if not valid_web_url(url):
        return False, "non-http(s) scheme or missing hostname"
    parsed = urllib.parse.urlparse(url)
    host = parsed.hostname.lower()
    if host in ("localhost", "localhost.localdomain") or host.endswith(".local"):
        return False, "loopback/local hostname blocked"
    try:
        infos = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80), type=socket.SOCK_STREAM)
    except OSError as exc:
        return False, f"dns resolution failed: {exc}"
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved or ip.is_unspecified:
            return False, f"non-public IP blocked ({ip})"
    return True, "ok"


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        ok, reason = is_public_http_url(newurl)
        if not ok:
            raise urllib.error.URLError(f"Unsafe redirect blocked: {reason}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def check_url_live(url: str, timeout: float = 5.0) -> tuple[bool, str]:
    ok, reason = is_public_http_url(url)
    if not ok:
        return False, reason
    ctx = ssl.create_default_context()
    opener = urllib.request.build_opener(_SafeRedirectHandler(), urllib.request.HTTPSHandler(context=ctx))
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "yuan-ppt-verifier/1.0"})
    try:
        with opener.open(req, timeout=timeout) as resp:
            code = getattr(resp, "status", 200)
            return (200 <= code < 400), f"HTTP {code}"
    except urllib.error.HTTPError as e:
        if e.code in (403, 405):
            return True, f"HTTP {e.code} (reachable)"
        return False, f"HTTP {e.code}"
    except Exception as exc:
        return False, str(exc)[:120]


def validate_ir(ir: dict[str, Any], base_dir: Path, check_urls: bool = False, draft_ir: dict[str, Any] | None = None) -> dict[str, Any]:
    p0: list[dict[str, Any]] = []
    p1: list[dict[str, Any]] = []
    p2: list[dict[str, Any]] = []

    def add(bucket: list[dict[str, Any]], slide_id: str, rule: str, msg: str, fix: str) -> None:
        bucket.append({"slide_id": slide_id, "rule": rule, "message": msg, "fix": fix})

    if scan_secrets_ir([ir, draft_ir]):
        return {"ok": False, "reason": "credential_detected", "p0": [{"rule": "credential_detected"}]}

    try:
        check_ir_fields([ir, draft_ir])
    except ValueError as exc:
        return {"ok": False, "reason": str(exc), "p0": [{"rule": str(exc)}]}

    if ir.get("schema_version") != "1.0":
        add(p0, "<deck>", "schema_version", f"Unsupported schema_version: {ir.get('schema_version')}", "Set schema_version to '1.0'.")

    meta = ir.get("meta")
    if not isinstance(meta, dict):
        add(p0, "<deck>", "meta_missing", "Top-level 'meta' object is required.", "Add meta with title, persona, density.")
        meta = {}
    persona = meta.get("persona")
    if persona not in PERSONAS:
        add(p0, "<deck>", "invalid_persona", f"Unknown persona '{persona}'.", f"Choose one of: {', '.join(sorted(PERSONAS))}.")
    density = meta.get("density")
    if density not in ("speaker-led", "reading-first"):
        add(p0, "<deck>", "invalid_density", f"Invalid density '{density}'.", "Use 'speaker-led' or 'reading-first'.")
    if not str(meta.get("title", "")).strip():
        add(p0, "<deck>", "empty_title", "meta.title must be non-empty.", "Provide a clear deck title.")

    ledger = ir.get("ledger") or {}
    sources = ledger.get("sources") or []
    source_map: dict[str, dict[str, Any]] = {}
    url_results: list[dict[str, Any]] = []
    for src in sources:
        sid = str(src.get("id", "")).strip()
        if not sid:
            add(p0, "<ledger>", "source_id_missing", "Ledger source entry missing 'id'.", "Assign stable source id such as 'S1'.")
            continue
        if sid in source_map:
            add(p0, "<ledger>", "duplicate_source_id", f"Duplicate source id '{sid}'.", "Make each ledger source id unique.")
        source_map[sid] = src
        etype = src.get("evidence_type")
        if etype not in ALLOWED_EVIDENCE:
            add(p0, "<ledger>", "invalid_evidence_type", f"Source '{sid}' has invalid evidence_type '{etype}'.", "Use fact|observation|inference|illustrative.")
        if check_urls and src.get("url"):
            ok, detail = check_url_live(str(src["url"]))
            url_results.append({"id": sid, "url": src["url"], "ok": ok, "detail": detail})
            if not ok:
                add(p0, "<ledger>", "dead_or_unsafe_url", f"Source '{sid}' URL failed liveness/SSRF check: {detail}", "Replace with verified live public URL or remove broken direct link.")

    slides = ir.get("slides")
    if not isinstance(slides, list) or not slides:
        add(p0, "<deck>", "slides_empty", "slides must be a non-empty list.", "Add at least one slide.")
        slides = []

    seen_ids: set[str] = set()
    energies: list[str] = []
    roles: list[str] = []
    narrative_stages: set[str] = set()
    white_label = bool(meta.get("white_label", True))

    for idx, slide in enumerate(slides, 1):
        sid = str(slide.get("id") or f"slide-{idx}")
        if not SLIDE_ID_RE.match(sid):
            add(p0, sid, "invalid_slide_id", f"Slide id '{sid}' must match ^[a-z0-9][a-z0-9_-]*$.", "Use stable lowercase slug like 's01-cover'.")
        if sid in seen_ids:
            add(p0, sid, "duplicate_slide_id", f"Duplicate slide id '{sid}'.", "Ensure every slide has a unique id.")
        seen_ids.add(sid)

        role = slide.get("role")
        if role not in ALLOWED_ROLES:
            add(p0, sid, "invalid_role", f"Unknown slide role '{role}'.", f"Use one of: {', '.join(sorted(ALLOWED_ROLES))}.")
        roles.append(str(role))

        energy = slide.get("energy")
        if energy not in ALLOWED_ENERGY:
            add(p0, sid, "invalid_energy", f"Invalid energy '{energy}'.", "Use hero|shift|steady.")
        energies.append(str(energy))

        if slide.get("narrative_stage"):
            narrative_stages.add(str(slide["narrative_stage"]))

        title = str(slide.get("action_title", "")).strip()
        if not title:
            add(p0, sid, "empty_action_title", "action_title is required.", "Write a concrete action title.")
        else:
            max_title_w = 24.0 if role in ("cover", "section_divider", "closing") else 36.0
            tw = visual_width(title)
            if tw > max_title_w:
                add(p1, sid, "title_over_budget", f"action_title width {tw:.1f} exceeds budget {max_title_w:.0f}.", "Shorten headline or move qualifiers into subtitle.")
            if role not in ("cover", "agenda", "section_divider", "closing"):
                if GENERIC_TITLE_RE.match(title):
                    add(p1, sid, "non_action_title", f"Title '{title}' is a topic label, not an Action Title.", "Rewrite as a full claim sentence with cause or quantified impact.")
                if title.endswith("?") or title.endswith("？"):
                    add(p2, sid, "question_title", "Content slide title ends with question mark.", "State the answer directly in the title.")

        # Check evidence type & source_ids
        s_ev = slide.get("evidence_type")
        if s_ev is not None and s_ev not in ALLOWED_EVIDENCE:
            add(p0, sid, "invalid_evidence_type", f"Invalid slide evidence_type '{s_ev}'.", "Use fact|observation|inference|illustrative.")
        for ref_id in slide.get("source_ids", []) or []:
            if ref_id not in source_map:
                add(p0, sid, "unknown_source_id", f"Slide references unknown source_id '{ref_id}'.", "Register the source in ledger.sources.")
        if role in ("chart_insight", "kpi_hero", "evidence_wall", "table_matrix") and not (slide.get("source_ids") or s_ev == "illustrative"):
            add(p1, sid, "missing_evidence_binding", "Data/evidence slide has neither source_ids nor evidence_type='illustrative'.", "Bind ledger source_ids or explicitly mark evidence_type='illustrative'.")

        # Copy budgets & density limits
        bullets = slide.get("bullets") or []
        max_bullets = 4 if density == "speaker-led" else 6
        if len(bullets) > max_bullets:
            add(p1, sid, "too_many_bullets", f"{len(bullets)} bullets exceeds {density} limit ({max_bullets}).", "Split across two slides or consolidate into a table/diagram.")
        for bi, b in enumerate(bullets, 1):
            dw = visual_width(b.get("detail", ""))
            max_dw = 38.0 if density == "speaker-led" else 56.0
            if dw > max_dw:
                add(p1, sid, "bullet_over_budget", f"Bullet #{bi} detail width {dw:.1f} > {max_dw:.0f}.", "Tighten wording and move elaboration into speaker_notes.")

        tbl = slide.get("table")
        if isinstance(tbl, dict):
            rows = tbl.get("rows") or []
            if len(rows) > 7:
                add(p1, sid, "table_too_tall", f"Table has {len(rows)} rows (>7).", "Split table or highlight top items.")

        # Scan slide strings for placeholders, prompt leakage, emoji, white-label leaks
        slide_dump = json.dumps(slide, ensure_ascii=False)
        if FORBIDDEN_PLACEHOLDERS_RE.search(slide_dump):
            add(p0, sid, "placeholder_leak", "Detected leftover template placeholder text.", "Replace all placeholder strings with real content.")
        if PROMPT_LEAK_RE.search(slide_dump):
            add(p0, sid, "prompt_leak", "Detected image-generation prompt jargon in slide fields.", "Remove prompt constraints from reader-visible text/captions.")
        if EMOJI_RE.search(slide_dump):
            add(p1, sid, "emoji_in_slide", "Colorful emoji detected in slide content.", "Replace with built-in 1.5px SVG icons via 'icon' field.")
        if white_label and re.search(r"(?i)\b(?:yuan-ppt|dashi-ppt|blcaptain)\b", f"{title} {slide.get('takeaway', '')} {slide.get('kicker', '')}"):
            add(p0, sid, "white_label_violation", "Internal skill identifier leaked into visible slide chrome.", "Remove internal skill names when meta.white_label is true.")

        # Validate media, hero_media, media_items & nested logo/member images + .provenance.json SHA-256
        def _check_media_obj(m_obj: Any, field_lbl: str) -> None:
            if not isinstance(m_obj, dict) or not m_obj.get("path"):
                return
            try:
                mpath = asset_path(base_dir, str(m_obj["path"]))
                sidecar = mpath.with_name(mpath.name + ".provenance.json").relative_to(base_dir.resolve())
                prov_path = asset_path(base_dir, str(sidecar))
            except (OSError, ValueError):
                add(p0, sid, "unsafe_media_path", f"{field_lbl} is outside the deck asset boundary.", "Use a relative in-deck asset path.")
                return
            if not mpath.is_file():
                add(p0, sid, "missing_media_file", f"{field_lbl} file not found: {m_obj['path']}", "Place image inside deck workspace and update path.")
            else:
                if prov_path.is_file():
                    prov = json.loads(prov_path.read_text(encoding="utf-8"))
                    expected = (prov.get("asset") or {}).get("sha256")
                    actual = hashlib.sha256(mpath.read_bytes()).hexdigest()
                    if expected and expected != actual:
                        add(p0, sid, "media_hash_mismatch", f"SHA-256 mismatch for {m_obj['path']} vs provenance sidecar.", "Re-verify asset provenance before shipping.")
            comp = m_obj.get("composition")
            if isinstance(comp, dict) and comp.get("protectedRegion"):
                reg = comp["protectedRegion"]
                try:
                    x, y, w, h = float(reg["x"]), float(reg["y"]), float(reg["width"]), float(reg["height"])
                    if not (all(math.isfinite(v) for v in (x, y, w, h)) and 0 <= x and 0 <= y and w > 0 and h > 0 and x + w <= 1.0001 and y + h <= 1.0001):
                        raise ValueError
                except Exception:
                    add(p0, sid, "invalid_protected_region", f"{field_lbl}.composition.protectedRegion must lie inside [0, 1].", "Fix normalized x,y,width,height coordinates.")

        _check_media_obj(slide.get("media"), "media")
        _check_media_obj(slide.get("hero_media"), "hero_media")
        if slide.get("brand_logo"):
            _check_media_obj({"path": slide["brand_logo"]}, "brand_logo")
        if slide.get("inline_logo"):
            _check_media_obj({"path": slide["inline_logo"]}, "inline_logo")
        for mi_idx, m_it in enumerate(slide.get("media_items") or []):
            _check_media_obj(m_it, f"media_items[{mi_idx}]")
        for grp in slide.get("logo_groups") or []:
            for l_it in grp.get("logos") or []:
                if isinstance(l_it, dict) and l_it.get("path"):
                    _check_media_obj(l_it, "logo_groups.logo")
        for mem in slide.get("members") or []:
            if isinstance(mem, dict) and mem.get("logo_path"):
                _check_media_obj({"path": mem["logo_path"]}, "members.logo_path")
            if isinstance(mem, dict) and mem.get("avatar_path"):
                _check_media_obj({"path": mem["avatar_path"]}, "members.avatar_path")

        # Validate chart sub-schema (Fail-Closed P0 before compile)
        ch_spec = slide.get("chart")
        if isinstance(ch_spec, dict):
            ctype = str(ch_spec.get("type") or ch_spec.get("chart_type") or "combo_bar_line").lower()
            if ctype not in ALLOWED_CHART_TYPES:
                add(p0, sid, "invalid_chart_type", f"Unsupported chart type '{ctype}'.", f"Choose from: {', '.join(sorted(ALLOWED_CHART_TYPES))}.")
            elif ctype in ("bar", "column", "combo_bar_line", "line", "grouped_bar"):
                if not (ch_spec.get("categories") or ch_spec.get("labels")):
                    add(p0, sid, "chart_missing_categories", f"Chart '{ctype}' requires 'categories'.", "Provide non-empty categories list.")
                if not (ch_spec.get("bars") or ch_spec.get("bar_values") or ch_spec.get("values") or ch_spec.get("series") or ch_spec.get("line") or ch_spec.get("line_values")):
                    add(p0, sid, "chart_missing_series", f"Chart '{ctype}' requires bar/line values.", "Provide 'bars', 'values', or 'series'.")
            elif ctype == "waterfall" and not ch_spec.get("steps"):
                add(p0, sid, "chart_missing_steps", "Waterfall chart requires 'steps'.", "Provide steps array.")
            elif ctype == "stacked_100_bar" and not (ch_spec.get("bars") or ch_spec.get("items") or ch_spec.get("channels")):
                add(p0, sid, "chart_missing_stacked_data", "stacked_100_bar requires 'bars' or 'items'.", "Provide bars or items+segments.")

        # Validate conceptual diagram spec if present
        diag = slide.get("diagram")
        if isinstance(diag, dict):
            dtype = str(diag.get("type") or "").strip()
            if dtype not in ALLOWED_DIAGRAM_TYPES:
                add(p0, sid, "invalid_diagram_type", f"Unknown diagram.type '{dtype}'.", f"Use one of: {', '.join(sorted(ALLOWED_DIAGRAM_TYPES))}.")
            if dtype == "storyboard_qa":
                for f_it in diag.get("frames") or []:
                    _check_media_obj(f_it, "diagram.frames")
                qa_card = diag.get("qa_card") or {}
                if qa_card.get("product_image"):
                    _check_media_obj({"path": qa_card["product_image"]}, "diagram.qa_card.product_image")

    # Energy rhythm & layout repetition checks
    if len(slides) >= 6:
        steady_run = 0
        for i, e in enumerate(energies):
            if e == "steady":
                steady_run += 1
                if steady_run >= 4:
                    add(p1, slides[i]["id"], "flat_energy_run", "4+ consecutive 'steady' slides cause audience fatigue.", "Insert a 'shift' or 'hero' beat to restore rhythm.")
            else:
                steady_run = 0
        for i in range(1, len(energies) - 1):
            if energies[i] == "hero" and energies[i - 1] == "hero":
                add(p2, slides[i]["id"], "adjacent_hero", "Adjacent 'hero' slides dilute visual impact.", "Separate hero slides with a steady/shift slide.")
    for i in range(2, len(roles)):
        if roles[i] == roles[i - 1] == roles[i - 2] and roles[i] not in ("section_divider",):
            if roles[i] in ("case_moodboard", "concept_diagram"):
                v_triplet = {
                    slides[i - k].get("layout_variant") or (slides[i - k].get("diagram") or {}).get("type") or "default"
                    for k in range(3)
                }
                if len(v_triplet) >= 2:
                    continue
            add(p1, slides[i]["id"], "repeated_role_3x", f"Slide role '{roles[i]}' repeated 3 times consecutively.", "Vary composition role to preserve visual cadence.")

    # Prose anti-slop scan across entire deck
    deck_text = extract_deck_text(ir)
    prose_report = scan_prose(deck_text)
    if prose_report["tier_a_count"] > 0:
        for h in prose_report["tier_a"]:
            add(p1, "<prose>", f"ai_slop_{h['rule']}", f"Tier-A AI cliché detected: '{h['match']}'", "Rewrite in direct, factual prose without slogans.")
    if prose_report["slop_density_per_1k"] > 2.5:
        add(p1, "<prose>", "high_slop_density", f"AI cliché density {prose_report['slop_density_per_1k']}/1k chars (>2.5).", "Tighten copy and strip filler connectors.")

    drift_report = None
    if draft_ir is not None:
        drift_report = diff_invariants(extract_deck_text(draft_ir), deck_text)
        if not drift_report["ok"]:
            add(p0, "<prose>", "numerical_or_citation_drift", f"Polish introduced invariant drift: {drift_report['drifts']}", "Restore exact numbers, units, code identifiers, and citations.")

    return {
        "ok": len(p0) == 0,
        "slide_count": len(slides),
        "persona": persona,
        "density": density,
        "summary": {"p0": len(p0), "p1": len(p1), "p2": len(p2)},
        "p0": p0,
        "p1": p1,
        "p2": p2,
        "prose_scan": prose_report,
        "drift_check": drift_report,
        "url_checks": url_results,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Stage 1 Fail-Closed Deck IR Validator")
    parser.add_argument("--ir", type=Path, required=True)
    parser.add_argument("--draft-ir", type=Path, help="Optional pre-polish IR for strict zero-drift numerical/citation check")
    parser.add_argument("--check-urls", action="store_true", help="Run SSRF-safe live HTTP liveness checks on ledger URLs")
    parser.add_argument("--out", type=Path, help="Write JSON report to file")
    args = parser.parse_args()

    try:
        input_path(args.ir)
        if args.draft_ir:
            input_path(args.draft_ir)
    except ValueError:
        parser.error("sensitive input filename")
    raw = args.ir.read_text(encoding="utf-8")
    sec = scan_input_secrets(raw, "IR", is_json=True)
    if sec:
        err = {"ok": False, "reason": "credential_detected", "hits": sec}
        if args.out:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(json.dumps(err, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(err, ensure_ascii=False, indent=2), file=sys.stderr)
        sys.exit(2)

    ir = json.loads(raw)
    draft_ir = None
    if args.draft_ir:
        draw = args.draft_ir.read_text(encoding="utf-8")
        dsec = scan_input_secrets(draw, "draft IR", is_json=True)
        if dsec:
            print(json.dumps({"ok": False, "reason": "credential_detected", "hits": dsec}, ensure_ascii=False, indent=2), file=sys.stderr)
            sys.exit(2)
        draft_ir = json.loads(draw)

    report = validate_ir(ir, args.ir.resolve().parent, check_urls=args.check_urls, draft_ir=draft_ir)
    out_str = json.dumps(report, ensure_ascii=False, indent=2)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(out_str + "\n", encoding="utf-8")
    print(out_str)
    sys.exit(0 if report["ok"] else 1)


if __name__ == "__main__":
    main()
