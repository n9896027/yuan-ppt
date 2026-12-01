#!/usr/bin/env python3
"""
diagram_engine.py — Dual-Track Strategic & Brand Conceptual Diagram Engine for Yuan-PPT v1.3.0.

Renders bespoke conceptual, methodological, and metaphor diagrams with 1:1 semantic parity across:
  - Track B (HTML5 / Vector PDF): Pure zero-collision inline SVG (`render_diagram_svg`)
  - Track A (PowerPoint OOXML): 100% native editable shapes, ovals, connectors & textboxes (`render_diagram_pptx`)

Supported diagram archetypes:
  1. venn_lenses         — Connected 3-circle strategic lenses + diagnostic questions + sub-metric pills (e.g. Ehrenberg-Bass)
  2. ascending_staircase — Progressive Stage-Gate staircase (G1->G4) + diamond review markers + span brackets
  3. decision_branch     — 3-step review spine branching into 3 action outcomes + optional bottom ratio bars (e.g. IPA 30/70 -> 60/40)
  4. bottleneck_staves   — Liebig's Barrel / weakest-stave waterline metaphor chart + right-hand strategic principles
  5. storyboard_qa       — Staggered multi-frame visual storyboard + simulated AI Product Q&A UI card
"""
from __future__ import annotations

import base64
import html
import json
from pathlib import Path
from typing import Any

from PIL import Image
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

SKILL_ROOT = Path(__file__).resolve().parent.parent
PERSONAS = json.loads((SKILL_ROOT / "assets" / "themes" / "personas.json").read_text(encoding="utf-8"))


def esc(v: Any) -> str:
    return html.escape(str(v or ""), quote=True)


def _hex_mix(c1: str, c2: str, t: float) -> str:
    h1, h2 = c1.lstrip("#"), c2.lstrip("#")
    r1, g1, b1 = int(h1[0:2], 16), int(h1[2:4], 16), int(h1[4:6], 16)
    r2, g2, b2 = int(h2[0:2], 16), int(h2[2:4], 16), int(h2[4:6], 16)
    return f"#{round(r1 + (r2 - r1) * t):02x}{round(g1 + (g2 - g1) * t):02x}{round(b1 + (b2 - b1) * t):02x}"


def _rgb(hex_color: str) -> RGBColor:
    return RGBColor.from_string(str(hex_color).lstrip("#").upper()[:6])


def _embed_img_uri(path: Path) -> str:
    ext = path.suffix.lower()
    mime = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}.get(ext, "image/jpeg")
    return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode("ascii")


def render_diagram_svg(diagram: dict[str, Any], persona_id: str = "champagne-plum", base_dir: Path | None = None) -> str:
    p = PERSONAS.get(persona_id.split(":")[0], PERSONAS["champagne-plum"])
    dtype = str(diagram.get("type") or "venn_lenses")
    if dtype == "venn_lenses":
        return _svg_venn_lenses(diagram, p)
    if dtype == "ascending_staircase":
        return _svg_ascending_staircase(diagram, p)
    if dtype == "decision_branch":
        return _svg_decision_branch(diagram, p)
    if dtype == "bottleneck_staves":
        return _svg_bottleneck_staves(diagram, p)
    if dtype == "storyboard_qa":
        return _svg_storyboard_qa(diagram, p, base_dir)
    return ""


def _svg_venn_lenses(diag: dict[str, Any], p: dict[str, Any]) -> str:
    items = (diag.get("lenses") or [])[:3]
    w, h = 1680, 620
    c_fill = _hex_mix(p["bg"], p["accent"], 0.10)
    c_stroke = _hex_mix(p["bg"], p["accent"], 0.34)
    pill_bg = _hex_mix(p["bg"], p["accent"], 0.08)
    elems = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="100%" role="img" aria-label="Three Brand Lenses">',
        f'<defs><marker id="arr-lens" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
        f'<path d="M 0 1.5 L 8 5 L 0 8.5 z" fill="{p["muted"]}"/></marker></defs>',
    ]
    xs = [290, 840, 1390]
    cy, r = 215, 148
    for i in range(len(items) - 1):
        x1 = xs[i] + r + 18
        x2 = xs[i + 1] - r - 22
        elems.append(f'<line x1="{x1}" y1="{cy}" x2="{x2}" y2="{cy}" stroke="{p["muted"]}" stroke-width="1.8" marker-end="url(#arr-lens)"/>')

    for i, it in enumerate(items):
        cx = xs[i]
        idx_s = esc(it.get("index") or f"0{i + 1}")
        title = esc(it.get("title") or "")
        sub_en = esc(it.get("en") or "")
        question = esc(it.get("question") or "")
        tags = (it.get("tags") or [])[:4]
        elems.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{c_fill}" stroke="{c_stroke}" stroke-width="1.6"/>')
        elems.append(f'<text x="{cx}" y="{cy - 48}" text-anchor="middle" font-family="{esc(p["font_mono_html"])}" font-size="18" fill="{p["muted"]}">{idx_s}</text>')
        elems.append(f'<text x="{cx}" y="{cy + 8}" text-anchor="middle" font-family="{esc(p["font_body_html"])}" font-size="38" font-weight="700" fill="{p["ink"]}">{title}</text>')
        if sub_en:
            elems.append(f'<text x="{cx}" y="{cy + 44}" text-anchor="middle" font-family="{esc(p["font_head_html"])}" font-style="italic" font-size="16" fill="{p["muted"]}">{sub_en}</text>')
        if question:
            elems.append(f'<text x="{cx}" y="428" text-anchor="middle" font-family="{esc(p["font_body_html"])}" font-size="21" font-weight="600" fill="{p["ink"]}">{question}</text>')
        if tags:
            tw = 132
            gap = 14
            total_tw = len(tags) * tw + (len(tags) - 1) * gap
            tx0 = cx - total_tw / 2
            for ti, tg in enumerate(tags):
                tx = tx0 + ti * (tw + gap)
                elems.append(f'<rect x="{tx:.1f}" y="458" width="{tw}" height="36" rx="18" fill="{pill_bg}" stroke="{c_stroke}" stroke-width="1"/>')
                elems.append(f'<text x="{tx + tw / 2:.1f}" y="482" text-anchor="middle" font-family="{esc(p["font_body_html"])}" font-size="15.5" fill="{p["ink"]}">{esc(tg)}</text>')

    note = str(diag.get("bottom_note") or "")
    if note:
        elems.append(f'<text x="{w / 2}" y="576" text-anchor="middle" font-family="{esc(p["font_body_html"])}" font-size="19" fill="{p["muted"]}">{esc(note)}</text>')
    elems.append("</svg>")
    return "".join(elems)


def _svg_ascending_staircase(diag: dict[str, Any], p: dict[str, Any]) -> str:
    stages = (diag.get("stages") or [])[:5]
    n = max(len(stages), 1)
    w, h = 1680, 620
    has_brackets = bool(diag.get("brackets"))
    base_y = 456 if has_brackets else 535
    col_gap = 22
    col_w = (w - 40 - col_gap * (n - 1)) / n
    elems = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="100%" role="img" aria-label="Stage-Gate Ascending Staircase">']

    for i, st in enumerate(stages):
        x = 20 + i * (col_w + col_gap)
        frac = (i + 1) / n
        box_h = (92 + i * 68) if has_brackets else (155 + i * 66)
        box_y = base_y - box_h
        tint = _hex_mix(p["bg"], p["accent"], 0.08 + 0.24 * frac)
        border_c = _hex_mix(p["bg"], p["accent"], 0.28 + 0.35 * frac)

        code = esc(st.get("code") or f"G{i + 1}")
        scale_lbl = esc(st.get("scale") or "")
        title = esc(st.get("title") or "")
        gate_q = esc(st.get("gate_question") or st.get("subtitle") or "")
        pts = (st.get("points") or [])[:4]

        head_y = box_y - (92 if gate_q else 68)
        elems.append(
            f'<text x="{x + 4:.1f}" y="{head_y:.1f}" font-family="{esc(p["font_head_html"])}" font-style="italic" font-size="28" font-weight="700" fill="{p["accent"]}">{code}</text>'
            f'<text x="{x + 62:.1f}" y="{head_y - 2:.1f}" font-family="{esc(p["font_body_html"])}" font-size="16" fill="{p["muted"]}">{scale_lbl}</text>'
        )
        elems.append(f'<text x="{x + 4:.1f}" y="{head_y + 38:.1f}" font-family="{esc(p["font_body_html"])}" font-size="28" font-weight="700" fill="{p["ink"]}">{title}</text>')
        if gate_q:
            elems.append(f'<text x="{x + 4:.1f}" y="{head_y + 68:.1f}" font-family="{esc(p["font_body_html"])}" font-size="16" fill="{p["muted"]}">{gate_q}</text>')

        elems.append(f'<rect x="{x:.1f}" y="{box_y:.1f}" width="{col_w:.1f}" height="{box_h:.1f}" rx="4" fill="{tint}" stroke="{border_c}" stroke-width="1.2"/>')
        for pi, pt in enumerate(pts):
            py = box_y + 34 + pi * 28
            if py < base_y - 10:
                fw = "700" if pi == 0 else "400"
                fc = p["ink"] if pi == 0 else p["muted"]
                elems.append(f'<text x="{x + 20:.1f}" y="{py:.1f}" font-family="{esc(p["font_body_html"])}" font-size="16.5" font-weight="{fw}" fill="{fc}">{esc(pt)}</text>')

        if st.get("period"):
            elems.append(f'<text x="{x + col_w / 2:.1f}" y="{base_y + 34:.1f}" text-anchor="middle" font-family="{esc(p["font_mono_html"])}" font-size="16" fill="{p["muted"]}">{esc(st["period"])}</text>')

        if has_brackets and i < n - 1:
            gx = x + col_w + col_gap / 2
            elems.append(f'<polygon points="{gx:.1f},{base_y - 9} {gx + 9:.1f},{base_y} {gx:.1f},{base_y + 9} {gx - 9:.1f},{base_y}" fill="{p["bg"]}" stroke="{p["accent"]}" stroke-width="2"/>')

    elems.append(f'<line x1="20" y1="{base_y}" x2="{w - 20}" y2="{base_y}" stroke="{p["accent"]}" stroke-width="1.6"/>')

    for br in (diag.get("brackets") or [])[:2]:
        s_i = int(br.get("start_stage", 0))
        e_i = int(br.get("end_stage", 1))
        bx1 = 20 + s_i * (col_w + col_gap) + 6
        bx2 = 20 + e_i * (col_w + col_gap) + col_w - 6
        by = base_y + 68
        elems.append(f'<path d="M {bx1:.1f},{by - 10} L {bx1:.1f},{by} L {bx2:.1f},{by} L {bx2:.1f},{by - 10}" fill="none" stroke="{p["muted"]}" stroke-width="1.4"/>')
        elems.append(f'<text x="{(bx1 + bx2) / 2:.1f}" y="{by + 28:.1f}" text-anchor="middle" font-family="{esc(p["font_body_html"])}" font-size="18.5" font-weight="600" fill="{p["ink"]}">{esc(br.get("label", ""))}</text>')

    note = str(diag.get("bottom_note") or "")
    if note:
        elems.append(f'<text x="20" y="{h - 14}" font-family="{esc(p["font_body_html"])}" font-size="15.5" fill="{p["muted"]}">{esc(note)}</text>')
    if has_brackets:
        elems.append(f'<text x="{w - 24}" y="{h - 14}" text-anchor="end" font-family="{esc(p["font_body_html"])}" font-size="15.5" fill="{p["accent"]}">◇ 阶段评审闸门</text>')
    elems.append("</svg>")
    return "".join(elems)


def _svg_decision_branch(diag: dict[str, Any], p: dict[str, Any]) -> str:
    steps = (diag.get("steps") or [])[:3]
    outcomes = (diag.get("outcomes") or [])[:3]
    ratios = (diag.get("ratios") or [])[:3]
    w, h = 1680, 610
    elems = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="100%" role="img" aria-label="Stage Review Decision Flow">']

    xs = [190, 580, 970]
    cy, r = 155, 56
    for i in range(len(steps) - 1):
        elems.append(f'<line x1="{xs[i] + r + 8}" y1="{cy}" x2="{xs[i + 1] - r - 8}" y2="{cy}" stroke="{p["border"]}" stroke-width="2"/>')

    for i, st in enumerate(steps):
        cx = xs[i]
        is_last = i == len(steps) - 1
        stroke_c = p["accent"] if is_last else p["muted"]
        fill_c = _hex_mix(p["bg"], p["accent"], 0.09 if is_last else 0.02)
        elems.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{fill_c}" stroke="{stroke_c}" stroke-width="2"/>')
        elems.append(f'<text x="{cx}" y="{cy + 8}" text-anchor="middle" font-family="{esc(p["font_head_html"])}" font-size="26" font-weight="700" fill="{p["accent"]}">{esc(st.get("index") or f"0{i+1}")}</text>')
        elems.append(f'<text x="{cx}" y="{cy + r + 38}" text-anchor="middle" font-family="{esc(p["font_body_html"])}" font-size="23" font-weight="700" fill="{p["ink"]}">{esc(st.get("title", ""))}</text>')
        elems.append(f'<text x="{cx}" y="{cy + r + 66}" text-anchor="middle" font-family="{esc(p["font_body_html"])}" font-size="16" fill="{p["muted"]}">{esc(st.get("detail", ""))}</text>')

    ox = 1230
    ow, oh = 410, 58
    oys = [64, 155, 246]
    for oi, out in enumerate(outcomes):
        oy = oys[oi]
        elems.append(f'<line x1="{xs[-1] + r + 8}" y1="{cy}" x2="{ox - 10}" y2="{oy}" stroke="{p["border"]}" stroke-width="1.8"/>')
        bg_o = _hex_mix(p["bg"], p["accent"], 0.14 if oi == 0 else 0.06)
        elems.append(f'<rect x="{ox}" y="{oy - oh / 2:.1f}" width="{ow}" height="{oh}" rx="8" fill="{bg_o}" stroke="{p["border"]}" stroke-width="1.2"/>')
        elems.append(f'<text x="{ox + 24}" y="{oy + 7:.1f}" font-family="{esc(p["font_body_html"])}" font-size="20" font-weight="700" fill="{p["accent"] if oi == 0 else p["ink"]}">{esc(out.get("action", ""))}</text>')
        elems.append(f'<text x="{ox + 138}" y="{oy + 6:.1f}" font-family="{esc(p["font_body_html"])}" font-size="17" fill="{p["muted"]}">{esc(out.get("desc", ""))}</text>')

    if ratios:
        elems.append(f'<line x1="20" y1="368" x2="{w - 20}" y2="368" stroke="{p["border"]}" stroke-width="1.4"/>')
        r_head = esc(diag.get("ratio_heading") or "预算配比参考　品牌投入 / 效果投放")
        elems.append(f'<text x="20" y="412" font-family="{esc(p["font_body_html"])}" font-size="18.5" font-weight="600" fill="{p["muted"]}">{r_head}</text>')
        bar_x, bar_w = 210, 720
        for ri, rt in enumerate(ratios):
            ry = 462 + ri * 62
            b_pct = float(rt.get("brand_pct", 50))
            bw1 = bar_w * (b_pct / 100.0)
            elems.append(f'<text x="20" y="{ry + 8}" font-family="{esc(p["font_body_html"])}" font-size="20" font-weight="600" fill="{p["ink"]}">{esc(rt.get("stage", ""))}</text>')
            elems.append(f'<rect x="{bar_x}" y="{ry - 8}" width="{bar_w}" height="14" rx="7" fill="{_hex_mix(p["bg"], p["ink"], 0.10)}"/>')
            elems.append(f'<rect x="{bar_x}" y="{ry - 8}" width="{bw1:.1f}" height="14" rx="7" fill="{p["accent"]}"/>')
            elems.append(f'<text x="{bar_x + bar_w + 28}" y="{ry + 8}" font-family="{esc(p["font_mono_html"])}" font-size="22" font-weight="700" fill="{p["ink"]}">{esc(rt.get("label", ""))}</text>')
        r_note = str(diag.get("ratio_note") or "")
        if r_note:
            for ni, line in enumerate(r_note.split("\n")[:3]):
                elems.append(f'<text x="1140" y="{468 + ni * 26}" font-family="{esc(p["font_body_html"])}" font-size="16" fill="{p["muted"]}">{esc(line)}</text>')

    elems.append("</svg>")
    return "".join(elems)


def _svg_bottleneck_staves(diag: dict[str, Any], p: dict[str, Any]) -> str:
    staves = (diag.get("staves") or [])[:8]
    notes = (diag.get("principles") or [])[:3]
    w, h = 1680, 610
    elems = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="100%" role="img" aria-label="Bottleneck Staves Waterline">']

    left_w = 980
    base_y = 510
    max_h = 420
    n = max(len(staves), 1)
    slot = (left_w - 60) / n
    bw = min(92.0, slot * 0.66)
    min_idx = min(range(n), key=lambda k: float(staves[k].get("value", 50)))
    min_val = float(staves[min_idx].get("value", 35))
    water_y = base_y - (min_val / 100.0) * max_h

    for i, st in enumerate(staves):
        val = float(st.get("value", 50))
        sh = (val / 100.0) * max_h
        sx = 30 + slot * (i + 0.5) - bw / 2
        sy = base_y - sh
        is_min = i == min_idx
        fill_c = p["accent"] if is_min else _hex_mix(p["bg"], p["accent"], 0.16)
        elems.append(f'<rect x="{sx:.1f}" y="{sy:.1f}" width="{bw:.1f}" height="{sh:.1f}" rx="5" fill="{fill_c}"/>')
        if is_min:
            elems.append(f'<text x="{sx + bw / 2:.1f}" y="{sy - 14:.1f}" text-anchor="middle" font-family="{esc(p["font_body_html"])}" font-size="17" font-weight="700" fill="{p["accent"]}">{esc(diag.get("bottleneck_tag") or "短板")}</text>')
        elems.append(f'<text x="{sx + bw / 2:.1f}" y="{base_y + 30}" text-anchor="middle" font-family="{esc(p["font_body_html"])}" font-size="17" font-weight="{"700" if is_min else "500"}" fill="{p["accent"] if is_min else p["ink"]}">{esc(st.get("label", ""))}</text>')

    elems.append(f'<rect x="16" y="{water_y:.1f}" width="{left_w - 26}" height="{base_y - water_y:.1f}" fill="{p["accent"]}" fill-opacity="0.075"/>')
    elems.append(f'<line x1="16" y1="{water_y:.1f}" x2="{left_w - 10}" y2="{water_y:.1f}" stroke="{p["accent"]}" stroke-width="2" stroke-dasharray="6 4"/>')
    elems.append(f'<text x="{left_w + 2}" y="{water_y + 6:.1f}" font-family="{esc(p["font_body_html"])}" font-size="16" font-weight="700" fill="{p["accent"]}">{esc(diag.get("waterline_label") or "实际水位")}</text>')
    elems.append(f'<line x1="16" y1="{base_y}" x2="{left_w}" y2="{base_y}" stroke="{p["ink"]}" stroke-width="1.6"/>')

    cap = str(diag.get("caption") or "")
    if cap:
        elems.append(f'<text x="20" y="{h - 22}" font-family="{esc(p["font_body_html"])}" font-size="15.5" fill="{p["muted"]}">{esc(cap)}</text>')

    rx = 1110
    rw = w - rx - 20
    for ni, pr in enumerate(notes):
        ny = 95 + ni * 168
        if ni > 0:
            elems.append(f'<line x1="{rx}" y1="{ny - 28}" x2="{rx + rw}" y2="{ny - 28}" stroke="{p["border"]}" stroke-width="1.2"/>')
        elems.append(f'<text x="{rx}" y="{ny}" font-family="{esc(p["font_body_html"])}" font-size="16" font-weight="700" fill="{p["accent"]}">{esc(pr.get("tag", ""))}</text>')
        for li, ln in enumerate(str(pr.get("text", "")).split("\n")[:3]):
            elems.append(f'<text x="{rx}" y="{ny + 38 + li * 30}" font-family="{esc(p["font_body_html"])}" font-size="22" font-weight="600" fill="{p["ink"]}">{esc(ln)}</text>')

    elems.append("</svg>")
    return "".join(elems)


def _svg_storyboard_qa(diag: dict[str, Any], p: dict[str, Any], base_dir: Path | None) -> str:
    frames = (diag.get("frames") or [])[:3]
    qa = diag.get("qa_card") or {}
    w, h = 1680, 610
    elems = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="100%" role="img" aria-label="Applied AI Storyboard and Product QA">']

    coords = [(20, 30, 310, 290), (295, 115, 315, 290), (650, 16, 335, 300)]
    for fi, fr in enumerate(frames):
        fx, fy, fw, fh = coords[fi]
        elems.append(f'<rect x="{fx}" y="{fy}" width="{fw}" height="{fh}" rx="6" fill="{p["surface2"]}" stroke="{p["border"]}" stroke-width="1.5"/>')
        if base_dir and fr.get("path"):
            mp = (base_dir / str(fr["path"])).resolve()
            if mp.is_file():
                uri = _embed_img_uri(mp)
                elems.append(f'<image href="{uri}" x="{fx}" y="{fy}" width="{fw}" height="{fh}" preserveAspectRatio="xMidYMid slice"/>')
        if fr.get("title"):
            ty = 458 if fi == 0 else (366 if fi == 2 else 458)
            tx = 20 if fi == 0 else 650
            if fi != 1:
                elems.append(f'<text x="{tx}" y="{ty}" font-family="{esc(p["font_body_html"])}" font-size="25" font-weight="700" fill="{p["ink"]}">{esc(fr["title"])}</text>')
                elems.append(f'<text x="{tx}" y="{ty + 34}" font-family="{esc(p["font_body_html"])}" font-size="18" fill="{p["muted"]}">{esc(fr.get("subtitle", ""))}</text>')

    # Right AI Product Q&A Card
    qx, qy, qw, qh = 1045, 20, 610, 368
    elems.append(f'<rect x="{qx}" y="{qy}" width="{qw}" height="{qh}" rx="12" fill="{p["surface2"]}" stroke="{p["border"]}" stroke-width="1.5"/>')
    if base_dir and qa.get("product_image"):
        qp = (base_dir / str(qa["product_image"])).resolve()
        if qp.is_file():
            elems.append(f'<image href="{_embed_img_uri(qp)}" x="{qx + 30}" y="{qy + 28}" width="76" height="106" preserveAspectRatio="xMidYMid slice"/>')
    elems.append(f'<text x="{qx + 126}" y="{qy + 64}" font-family="{esc(p["font_body_html"])}" font-size="22" font-weight="700" fill="{p["ink"]}">{esc(qa.get("product_name", ""))}</text>')
    elems.append(f'<text x="{qx + 126}" y="{qy + 98}" font-family="{esc(p["font_body_html"])}" font-size="16" fill="{p["muted"]}">{esc(qa.get("source_badge", ""))}</text>')
    elems.append(f'<line x1="{qx + 30}" y1="{qy + 154}" x2="{qx + qw - 30}" y2="{qy + 154}" stroke="{p["border"]}" stroke-width="1.2"/>')
    elems.append(f'<text x="{qx + 30}" y="{qy + 198}" font-family="{esc(p["font_body_html"])}" font-size="19.5" font-weight="700" fill="{p["ink"]}">问　{esc(qa.get("question", ""))}</text>')
    for ai, aln in enumerate(str(qa.get("answer", "")).split("\n")[:3]):
        prefix = "答　" if ai == 0 else "　　"
        elems.append(f'<text x="{qx + 30}" y="{qy + 248 + ai * 30}" font-family="{esc(p["font_body_html"])}" font-size="18.5" fill="{p["muted"]}">{prefix}{esc(aln)}</text>')

    if qa.get("card_title"):
        elems.append(f'<text x="{qx}" y="458" font-family="{esc(p["font_body_html"])}" font-size="25" font-weight="700" fill="{p["ink"]}">{esc(qa["card_title"])}</text>')
        elems.append(f'<text x="{qx}" y="492" font-family="{esc(p["font_body_html"])}" font-size="18" fill="{p["muted"]}">{esc(qa.get("card_subtitle", ""))}</text>')

    foot = str(diag.get("bottom_note") or "")
    if foot:
        elems.append(f'<text x="20" y="{h - 18}" font-family="{esc(p["font_body_html"])}" font-size="16.5" fill="{p["muted"]}">{esc(foot)}</text>')
    elems.append("</svg>")
    return "".join(elems)


# ==============================================================================
# Track A: 100% Native Editable OOXML PowerPoint Renderers
# ==============================================================================
def _add_tb(slide, x: float, y: float, w: float, h: float, text: str, size: float, col: str, *, font: str = "Calibri", bold: bool = False, italic: bool = False, align=PP_ALIGN.LEFT) -> None:
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Inches(0.02)
    for i, ln in enumerate(str(text or "").split("\n")):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        r = p.add_run()
        r.text = ln
        r.font.name = font
        r.font.size = Pt(size)
        r.font.bold = bold
        r.font.italic = italic
        r.font.color.rgb = _rgb(col)


def _add_shp(slide, stype, x: float, y: float, w: float, h: float, fill_hex: str, line_hex: str | None = None):
    sh = slide.shapes.add_shape(stype, Inches(x), Inches(y), Inches(w), Inches(h))
    sh.fill.solid()
    sh.fill.fore_color.rgb = _rgb(fill_hex)
    if line_hex:
        sh.line.color.rgb = _rgb(line_hex)
        sh.line.width = Pt(1.0)
    else:
        sh.line.fill.background()
    sh.shadow.inherit = False
    a_ns = "http://schemas.openxmlformats.org/drawingml/2006/main"
    eff = sh._element.find(f".//{{{a_ns}}}effectRef")
    if eff is not None:
        eff.set("idx", "0")
    return sh


def render_diagram_pptx(slide, x: float, y: float, w: float, h: float, diagram: dict[str, Any], persona: dict[str, Any], base_dir: Path | None = None) -> None:
    dtype = str(diagram.get("type") or "venn_lenses")
    f_head = persona["font_head_pptx"]
    f_body = persona["font_body_pptx"]

    if dtype == "venn_lenses":
        items = (diagram.get("lenses") or [])[:3]
        n = max(len(items), 1)
        slot = w / n
        d_in = min(2.25, slot * 0.62)
        c_fill = _hex_mix(persona["bg"], persona["accent"], 0.12)
        c_line = _hex_mix(persona["bg"], persona["accent"], 0.36)
        cy = y + 0.18
        for i, it in enumerate(items):
            cx = x + slot * (i + 0.5)
            _add_shp(slide, MSO_SHAPE.OVAL, cx - d_in / 2, cy, d_in, d_in, c_fill, c_line)
            if i < n - 1:
                nx = x + slot * (i + 1.5)
                conn = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(cx + d_in / 2 + 0.08), Inches(cy + d_in / 2), Inches(nx - d_in / 2 - 0.08), Inches(cy + d_in / 2))
                conn.line.color.rgb = _rgb(persona["muted"])
                conn.line.width = Pt(1.2)
            _add_tb(slide, cx - d_in / 2, cy + 0.38, d_in, 0.28, str(it.get("index") or f"0{i+1}"), 11.0, persona["muted"], font=f_body, align=PP_ALIGN.CENTER)
            _add_tb(slide, cx - d_in / 2, cy + 0.76, d_in, 0.52, str(it.get("title", "")), 22.0, persona["ink"], font=f_body, bold=True, align=PP_ALIGN.CENTER)
            if it.get("en"):
                _add_tb(slide, cx - d_in / 2, cy + 1.34, d_in, 0.28, str(it["en"]), 9.5, persona["muted"], font=f_head, italic=True, align=PP_ALIGN.CENTER)
            if it.get("question"):
                _add_tb(slide, x + i * slot + 0.1, cy + d_in + 0.24, slot - 0.2, 0.34, str(it["question"]), 12.5, persona["ink"], font=f_body, bold=True, align=PP_ALIGN.CENTER)
            tags = (it.get("tags") or [])[:3]
            if tags:
                tw = (slot - 0.44) / len(tags)
                for ti, tg in enumerate(tags):
                    tx = x + i * slot + 0.16 + ti * (tw + 0.06)
                    pill = _add_shp(slide, MSO_SHAPE.ROUNDED_RECTANGLE, tx, cy + d_in + 0.68, tw, 0.30, c_fill, c_line)
                    pill.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
                    p0 = pill.text_frame.paragraphs[0]
                    p0.alignment = PP_ALIGN.CENTER
                    r0 = p0.add_run()
                    r0.text = str(tg)
                    r0.font.name = f_body
                    r0.font.size = Pt(9.5)
                    r0.font.color.rgb = _rgb(persona["ink"])
        if diagram.get("bottom_note"):
            _add_tb(slide, x, y + h - 0.36, w, 0.30, str(diagram["bottom_note"]), 11.0, persona["muted"], font=f_body, align=PP_ALIGN.CENTER)
        return

    if dtype == "ascending_staircase":
        stages = (diagram.get("stages") or [])[:5]
        n = max(len(stages), 1)
        has_br = bool(diagram.get("brackets"))
        gap = 0.18
        cw = (w - gap * (n - 1)) / n
        base_y = y + (h - 1.15 if has_br else h - 0.45)
        for i, st in enumerate(stages):
            sx = x + i * (cw + gap)
            frac = (i + 1) / n
            bh = (0.72 + i * 0.52) if has_br else (1.25 + i * 0.52)
            by = base_y - bh
            tint = _hex_mix(persona["bg"], persona["accent"], 0.10 + 0.24 * frac)
            bcol = _hex_mix(persona["bg"], persona["accent"], 0.30 + 0.35 * frac)
            hy = by - (0.82 if st.get("gate_question") else 0.62)
            _add_tb(slide, sx, hy, cw, 0.30, f"{st.get('code', f'G{i+1}')}   {st.get('scale', '')}".strip(), 13.5, persona["accent"], font=f_head, bold=True, italic=True)
            _add_tb(slide, sx, hy + 0.28, cw, 0.34, str(st.get("title", "")), 16.5, persona["ink"], font=f_body, bold=True)
            if st.get("gate_question"):
                _add_tb(slide, sx, hy + 0.58, cw, 0.24, str(st["gate_question"]), 10.0, persona["muted"], font=f_body)
            _add_shp(slide, MSO_SHAPE.RECTANGLE, sx, by, cw, bh, tint, bcol)
            pts = (st.get("points") or [])[:4]
            if pts:
                _add_tb(slide, sx + 0.12, by + 0.10, cw - 0.24, bh - 0.16, "\n".join(str(p_i) for p_i in pts), 10.5, persona["ink"], font=f_body)
            if st.get("period"):
                _add_tb(slide, sx, base_y + 0.08, cw, 0.24, str(st["period"]), 10.0, persona["muted"], font=f_body, align=PP_ALIGN.CENTER)
            if has_br and i < n - 1:
                gx = sx + cw + gap / 2 - 0.07
                _add_shp(slide, MSO_SHAPE.DIAMOND, gx, base_y - 0.07, 0.14, 0.14, persona["bg"], persona["accent"])
        _add_shp(slide, MSO_SHAPE.RECTANGLE, x, base_y, w, 0.018, persona["accent"])
        for br in (diagram.get("brackets") or [])[:2]:
            s_i, e_i = int(br.get("start_stage", 0)), int(br.get("end_stage", 1))
            bx1 = x + s_i * (cw + gap)
            bx2 = x + e_i * (cw + gap) + cw
            _add_shp(slide, MSO_SHAPE.RECTANGLE, bx1, base_y + 0.38, bx2 - bx1, 0.014, persona["border"])
            _add_tb(slide, bx1, base_y + 0.44, bx2 - bx1, 0.28, str(br.get("label", "")), 11.5, persona["ink"], font=f_body, bold=True, align=PP_ALIGN.CENTER)
        if diagram.get("bottom_note"):
            _add_tb(slide, x, y + h - 0.26, w * 0.8, 0.24, str(diagram["bottom_note"]), 9.5, persona["muted"], font=f_body)
        return

    if dtype == "decision_branch":
        steps = (diagram.get("steps") or [])[:3]
        outcomes = (diagram.get("outcomes") or [])[:3]
        ratios = (diagram.get("ratios") or [])[:2]
        cy = y + 0.38
        d_in = 0.82
        xs = [x + 0.8, x + 3.2, x + 5.6]
        for i, st in enumerate(steps):
            cx = xs[i]
            if i < len(steps) - 1:
                c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(cx + d_in / 2 + 0.06), Inches(cy + d_in / 2), Inches(xs[i + 1] - d_in / 2 - 0.06), Inches(cy + d_in / 2))
                c.line.color.rgb = _rgb(persona["border"])
            _add_shp(slide, MSO_SHAPE.OVAL, cx - d_in / 2, cy, d_in, d_in, persona["surface"], persona["accent"] if i == 2 else persona["muted"])
            _add_tb(slide, cx - d_in / 2, cy + 0.22, d_in, 0.36, str(st.get("index") or f"0{i+1}"), 15.0, persona["accent"], font=f_head, bold=True, align=PP_ALIGN.CENTER)
            _add_tb(slide, cx - 1.0, cy + d_in + 0.10, 2.0, 0.32, str(st.get("title", "")), 13.5, persona["ink"], font=f_body, bold=True, align=PP_ALIGN.CENTER)
            _add_tb(slide, cx - 1.1, cy + d_in + 0.40, 2.2, 0.26, str(st.get("detail", "")), 10.0, persona["muted"], font=f_body, align=PP_ALIGN.CENTER)
        ox = x + 7.45
        ow = w - 7.55
        for oi, out in enumerate(outcomes):
            oy = y + 0.14 + oi * 0.72
            c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(xs[-1] + d_in / 2 + 0.06), Inches(cy + d_in / 2), Inches(ox - 0.06), Inches(oy + 0.24))
            c.line.color.rgb = _rgb(persona["border"])
            _add_shp(slide, MSO_SHAPE.ROUNDED_RECTANGLE, ox, oy, ow, 0.48, _hex_mix(persona["bg"], persona["accent"], 0.14 if oi == 0 else 0.06), persona["border"])
            _add_tb(slide, ox + 0.16, oy + 0.10, ow - 0.32, 0.30, f"{out.get('action', '')}   {out.get('desc', '')}", 11.5, persona["accent"] if oi == 0 else persona["ink"], font=f_body, bold=(oi == 0))
        if ratios:
            ry0 = y + 2.68
            _add_shp(slide, MSO_SHAPE.RECTANGLE, x, ry0, w, 0.014, persona["border"])
            _add_tb(slide, x, ry0 + 0.14, 4.5, 0.26, str(diagram.get("ratio_heading") or "预算配比参考　品牌投入 / 效果投放"), 11.0, persona["muted"], font=f_body, bold=True)
            for ri, rt in enumerate(ratios):
                ry = ry0 + 0.56 + ri * 0.52
                bp = float(rt.get("brand_pct", 50)) / 100.0
                _add_tb(slide, x, ry - 0.04, 1.4, 0.28, str(rt.get("stage", "")), 11.5, persona["ink"], font=f_body, bold=True)
                _add_shp(slide, MSO_SHAPE.ROUNDED_RECTANGLE, x + 1.5, ry + 0.04, 5.2, 0.12, persona["surface2"])
                _add_shp(slide, MSO_SHAPE.ROUNDED_RECTANGLE, x + 1.5, ry + 0.04, 5.2 * bp, 0.12, persona["accent"])
                _add_tb(slide, x + 6.9, ry - 0.04, 1.3, 0.28, str(rt.get("label", "")), 13.0, persona["ink"], font=f_head, bold=True)
            if diagram.get("ratio_note"):
                _add_tb(slide, x + 8.4, ry0 + 0.52, w - 8.4, 0.90, str(diagram["ratio_note"]), 10.0, persona["muted"], font=f_body)
        return

    if dtype == "bottleneck_staves":
        staves = (diagram.get("staves") or [])[:8]
        notes = (diagram.get("principles") or [])[:3]
        lw = w * 0.58
        base_y = y + h - 0.68
        max_h = h - 1.15
        n = max(len(staves), 1)
        slot = lw / n
        bw = min(0.72, slot * 0.66)
        min_idx = min(range(n), key=lambda k: float(staves[k].get("value", 50)))
        min_v = float(staves[min_idx].get("value", 35))
        wy = base_y - (min_v / 100.0) * max_h
        for i, st in enumerate(staves):
            v = float(st.get("value", 50))
            sh = (v / 100.0) * max_h
            sx = x + slot * (i + 0.5) - bw / 2
            is_min = i == min_idx
            _add_shp(slide, MSO_SHAPE.ROUNDED_RECTANGLE, sx, base_y - sh, bw, sh, persona["accent"] if is_min else _hex_mix(persona["bg"], persona["accent"], 0.18))
            if is_min:
                _add_tb(slide, sx - 0.2, base_y - sh - 0.28, bw + 0.4, 0.24, str(diagram.get("bottleneck_tag") or "短板"), 10.0, persona["accent"], font=f_body, bold=True, align=PP_ALIGN.CENTER)
            _add_tb(slide, x + i * slot, base_y + 0.08, slot, 0.26, str(st.get("label", "")), 10.0, persona["accent"] if is_min else persona["ink"], font=f_body, bold=is_min, align=PP_ALIGN.CENTER)
        _add_shp(slide, MSO_SHAPE.RECTANGLE, x, wy, lw + 0.08, 0.02, persona["accent"])
        _add_tb(slide, x + lw + 0.12, wy - 0.12, 0.95, 0.24, str(diagram.get("waterline_label") or "实际水位"), 9.5, persona["accent"], font=f_body, bold=True)
        if diagram.get("caption"):
            _add_tb(slide, x, y + h - 0.30, lw + 0.8, 0.24, str(diagram["caption"]), 9.5, persona["muted"], font=f_body)
        rx = x + w * 0.66
        rw = w * 0.34
        for ni, pr in enumerate(notes):
            ny = y + 0.28 + ni * 1.38
            if ni > 0:
                _add_shp(slide, MSO_SHAPE.RECTANGLE, rx, ny - 0.16, rw, 0.012, persona["border"])
            _add_tb(slide, rx, ny, rw, 0.24, str(pr.get("tag", "")), 10.5, persona["accent"], font=f_body, bold=True)
            _add_tb(slide, rx, ny + 0.28, rw, 0.85, str(pr.get("text", "")), 13.0, persona["ink"], font=f_body, bold=True)
        return

    if dtype == "storyboard_qa":
        frames = (diagram.get("frames") or [])[:3]
        qa = diagram.get("qa_card") or {}
        boxes = [(x, y + 0.18, 2.25, 2.08), (x + 2.02, y + 0.72, 2.28, 2.08), (x + 4.58, y + 0.06, 2.42, 2.16)]
        for fi, fr in enumerate(frames):
            fx, fy, fw, fh = boxes[fi]
            _add_shp(slide, MSO_SHAPE.RECTANGLE, fx, fy, fw, fh, persona["surface2"], persona["border"])
            if base_dir and fr.get("path"):
                mp = (base_dir / str(fr["path"])).resolve()
                if mp.is_file():
                    slide.shapes.add_picture(str(mp), Inches(fx), Inches(fy), width=Inches(fw), height=Inches(fh))
            if fr.get("title") and fi != 1:
                ty = y + 3.02 if fi == 0 else y + 2.40
                tx = x if fi == 0 else x + 4.58
                _add_tb(slide, tx, ty, 3.6, 0.34, str(fr["title"]), 15.0, persona["ink"], font=f_body, bold=True)
                _add_tb(slide, tx, ty + 0.36, 3.6, 0.32, str(fr.get("subtitle", "")), 11.5, persona["muted"], font=f_body)
        qx = x + 7.35
        qw = w - 7.35
        _add_shp(slide, MSO_SHAPE.ROUNDED_RECTANGLE, qx, y + 0.08, qw, 2.68, persona["surface2"], persona["border"])
        if base_dir and qa.get("product_image"):
            qp = (base_dir / str(qa["product_image"])).resolve()
            if qp.is_file():
                slide.shapes.add_picture(str(qp), Inches(qx + 0.22), Inches(y + 0.26), width=Inches(0.54), height=Inches(0.78))
        _add_tb(slide, qx + 0.90, y + 0.28, qw - 1.1, 0.32, str(qa.get("product_name", "")), 13.5, persona["ink"], font=f_body, bold=True)
        _add_tb(slide, qx + 0.90, y + 0.62, qw - 1.1, 0.26, str(qa.get("source_badge", "")), 10.5, persona["muted"], font=f_body)
        _add_shp(slide, MSO_SHAPE.RECTANGLE, qx + 0.22, y + 1.16, qw - 0.44, 0.012, persona["border"])
        _add_tb(slide, qx + 0.22, y + 1.30, qw - 0.44, 0.34, f"问　{qa.get('question', '')}", 12.0, persona["ink"], font=f_body, bold=True)
        _add_tb(slide, qx + 0.22, y + 1.72, qw - 0.44, 0.85, f"答　{qa.get('answer', '')}", 11.5, persona["muted"], font=f_body)
        if qa.get("card_title"):
            _add_tb(slide, qx, y + 3.02, qw, 0.34, str(qa["card_title"]), 15.0, persona["ink"], font=f_body, bold=True)
            _add_tb(slide, qx, y + 3.38, qw, 0.32, str(qa.get("card_subtitle", "")), 11.5, persona["muted"], font=f_body)
        if diagram.get("bottom_note"):
            _add_tb(slide, x, y + h - 0.28, w, 0.24, str(diagram["bottom_note"]), 10.5, persona["muted"], font=f_body)
