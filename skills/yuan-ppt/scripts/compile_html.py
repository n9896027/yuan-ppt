#!/usr/bin/env python3
"""
compile_html.py — Track B v1.1.0 Zero-Dependency Single-File Interactive HTML Compiler for Yuan-PPT.

Architectural & Visual Highlights (v1.1.0):
  - Fixed 1920x1080 stage scaled uniformly to any viewport (slides are print, not responsive web)
  - 8 WCAG-verified design personas grouped into 4 distinct structural layout families:
      * boardroom-editorial (Economist / McKinsey Partner: section tracker, serif+sans, 3-line micro-bar tables)
      * swiss-grid          (Müller-Brockmann / Vignelli: dot-matrix grid, stark top rules, inverse accent blocks)
      * editorial-print     (Monocle / Kinfolk: warm archival paper, broadsheet column hairlines, monograph typography)
      * dark-instrument     (Linear / Geist: precision coordinate grid, telemetry numerals, glowing focal series)
  - Zero SaaS "card-grid slop": flat + hairline + tonal surface rhythm, giant split numerals, bilateral contrast
    ledgers, connected horizontal milestone timelines, and frameless canvas-integrated vector charts
  - Dual-Screen Presenter Mode (P), Inline Micro-Editor (E), @slide-comment pins (C) + atomic patch.json round-trip
"""
from __future__ import annotations

import argparse
import base64
import html
import json
import re
import sys
from pathlib import Path
from typing import Any

from deck_security import asset_path, read_image

from PIL import Image

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))

from prose_gate import input_path, require_clean_ir
from chart_engine import render_chart_svg  # noqa: E402
from curation_layouts import (  # noqa: E402
    curation_css,
    esc_nw,
    render_body_curation_html,
    render_full_slide_curation_html,
)
from diagram_engine import render_diagram_svg  # noqa: E402

PERSONAS = json.loads((SKILL_ROOT / "assets" / "themes" / "personas.json").read_text(encoding="utf-8"))
ICONS = json.loads((SKILL_ROOT / "assets" / "icons" / "icons.json").read_text(encoding="utf-8"))

DANGEROUS_SVG_RE = re.compile(
    r"(?is)<\s*(?:script|foreignObject|iframe|object|embed)\b[^>]*>.*?<\s*/\s*(?:script|foreignObject|iframe|object|embed)\s*>|"
    r"<\s*(?:script|foreignObject|iframe|object|embed)\b[^>]*/?>|"
    r"\bon[a-z]+\s*=\s*(?:\"[^\"]*\"|'[^']*'|[^\s>]+)|"
    r"javascript\s*:",
)
NUM_UNIT_RE = re.compile(r"^\s*([+\-−]?[\d,]+(?:\.\d+)?)\s*(.*?)\s*$")
PCT_RE = re.compile(r"^([+\-−]?\d+(?:\.\d+)?)\s*%$")
THRESHOLD_RE = re.compile(
    r"(?:(<=?|>=?|低于|突破|高于|超过|超|跌破)\s*([\d,]+(?:\.\d+)?)\s*(元/[A-Za-z]+|pct|%|天|个月|小时|万|亿))"
)


def extract_threshold_badge(detail: str) -> str | None:
    m = THRESHOLD_RE.search(str(detail or ""))
    if not m:
        return None
    op_raw, num, unit = m.group(1), m.group(2), m.group(3)
    op_map = {"低于": "<", "跌破": "<", "突破": ">", "高于": ">", "超过": ">", "超": ">"}
    op = op_map.get(op_raw, op_raw)
    return f"{op} {num} {unit}".replace(" %", "%")


def esc(v: Any) -> str:
    return html.escape(str(v or ""), quote=True)


def sanitize_svg(svg_str: str) -> str:
    return DANGEROUS_SVG_RE.sub("", svg_str)


def svg_icon(name: str, size: int = 20) -> str:
    body = ICONS.get(name) or ICONS["target"]
    return f'<svg class="ic" width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{body}</svg>'


UNIT_WHITELIST_RE = re.compile(
    r"^(?:亿元|万元以上|万元|万\+|万瓶|万件|万支|万盒|万|亿|%|pct|bp|倍|天|个月|月|年|小时|家|位\+|位|篇\+|篇|个|人|次|元/[A-Za-z]+|元|mL|g|kg|kWh|MWh|GWh|\+)$"
)


def split_metric_html(raw: Any) -> str:
    s = str(raw or "").strip()
    m = NUM_UNIT_RE.match(s)
    if not m:
        return esc(s)
    num_part, unit_part = m.group(1), m.group(2).strip()
    if not unit_part:
        return f'<span class="num-fig">{esc(num_part)}</span>'
    if not UNIT_WHITELIST_RE.match(unit_part):
        return esc(s)
    return f'<span class="num-fig">{esc(num_part)}</span><span class="num-unit">{esc(unit_part)}</span>'


DISPLAY_EM_RE = re.compile(r"([+\-−]?[\d,]+(?:\.\d+)?\s*(?:万|亿|%|pct|倍|天|个月)?|(?:三条|双阶段|四阶段)[^，。；\s]{0,6})")


def format_display_title_html(raw: Any, is_swiss: bool) -> str:
    txt = str(raw or "").strip()
    if not is_swiss or not txt:
        return esc(txt)
    parts: list[str] = []
    last = 0
    hits = list(DISPLAY_EM_RE.finditer(txt))
    if hits:
        for m in hits:
            if m.start() > last:
                parts.append(esc(txt[last:m.start()]))
            parts.append(f'<strong class="disp-em">{esc(m.group(0))}</strong>')
            last = m.end()
        if last < len(txt):
            parts.append(esc(txt[last:]))
        return "".join(parts)
    for sep in ("与", "：", "，"):
        if sep in txt:
            head, tail = txt.split(sep, 1)
            if head and tail:
                return f'{esc(head + sep)}<strong class="disp-em">{esc(tail)}</strong>'
    return f'<strong class="disp-em">{esc(txt)}</strong>'


def embed_image_uri(path: Path) -> str:
    mime, data = read_image(path)
    return f"data:{mime};base64," + base64.b64encode(data).decode("ascii")



def resolve_html_image_attrs(path: Path, frame_ratio: float, comp: dict[str, Any] | None) -> str:
    with Image.open(path) as im:
        src_ratio = im.width / max(im.height, 1)
    fit = "contain"
    pos = "50% 50%"
    reg = (comp or {}).get("protectedRegion") or {"x": 0, "y": 0, "width": 1, "height": 1}
    if comp and comp.get("fit") == "cover" and comp.get("protectedRegion"):
        rx, ry, rw, rh = float(reg["x"]), float(reg["y"]), float(reg["width"]), float(reg["height"])
        cx, cy = rx + rw / 2.0, ry + rh / 2.0
        if src_ratio > frame_ratio:
            vis = frame_ratio / src_ratio
            start = min(max(cx - vis / 2.0, 0.0), 1.0 - vis)
            if rw <= vis and rx >= start - 1e-6 and rx + rw <= start + vis + 1e-6:
                fit = "cover"
                pct = (start / (1.0 - vis) * 100.0) if vis < 1.0 else 50.0
                pos = f"{pct:.2f}% 50%"
        else:
            vis = src_ratio / frame_ratio
            start = min(max(cy - vis / 2.0, 0.0), 1.0 - vis)
            if rh <= vis and ry >= start - 1e-6 and ry + rh <= start + vis + 1e-6:
                fit = "cover"
                pct = (start / (1.0 - vis) * 100.0) if vis < 1.0 else 50.0
                pos = f"50% {pct:.2f}%"
    reg_json = esc(json.dumps(reg, separators=(",", ":")))
    return f'data-image-fit="{fit}" data-protected-region="{reg_json}" style="object-fit:{fit};object-position:{pos}"'


def evidence_chip(ev: str | None) -> str:
    if not ev:
        return ""
    labels = {"fact": "FACT · 实证", "observation": "OBS · 观察", "inference": "INF · 推演", "illustrative": "ILLUSTRATIVE · 示意"}
    cls = "chip chip-illus" if ev == "illustrative" else f"chip chip-{esc(ev)}"
    return f'<span class="{cls}" data-evidence-type="{esc(ev)}">{labels.get(ev, esc(ev))}</span>'


def extract_cover_teasers(slides: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Extract up to 3 real headline KPIs from downstream slides for the architectural cover telemetry panel."""
    seen: list[dict[str, str]] = []
    for sl in slides[1:]:
        for k in sl.get("kpis") or []:
            lbl = str(k.get("label") or "").strip()
            val = str(k.get("value") or "").strip()
            if lbl and val and not any(x["label"] == lbl for x in seen):
                seen.append({"label": lbl, "value": val, "delta": str(k.get("delta") or "")})
                if len(seen) >= 3:
                    return seen
    return seen


def _clean_sec_label(raw: str) -> str:
    s = re.sub(r"\s*[&/·|]\s*", " ", raw.strip())
    stop = {"KEY", "VERIFIED", "THE", "AND", "OF", "UNIT", "ECONOMICS", "RESTRUCTURING", "EXECUTION"}
    words = [w for w in s.split() if w.upper() not in stop] or s.split()
    if not words:
        return ""
    if any(ord(c) > 127 for c in s):
        return words[0][:8]
    if len(words[0]) >= 6:
        return words[0][:11].upper()
    return " ".join(words[:2])[:12].upper()


def extract_deck_sections(slides: list[dict[str, Any]]) -> list[tuple[str, int]]:
    """Build complete narrative milestones across all content slides so the active pill never freezes mid-deck."""
    content_slides = [(i + 1, s) for i, s in enumerate(slides) if s.get("role") not in ("cover", "closing")]
    n = len(content_slides)
    if n < 3:
        return []
    if n <= 8:
        indices = list(range(n))
    else:
        indices = sorted({round(k * (n - 1) / 5) for k in range(6)})
    picks: list[tuple[str, int]] = []
    for pos in indices:
        s_idx, s = content_slides[pos]
        raw = str(s.get("section") or s.get("kicker") or s.get("role") or "").strip()
        short = _clean_sec_label(raw) or f"SEC {len(picks) + 1}"
        picks.append((short, s_idx))
    return picks


def build_cover_right_panel(teasers: list[dict[str, str]], slides: list[dict[str, Any]], meta: dict[str, Any]) -> str:
    # Check if there is a trend series in slides to draw a genuine mini trajectory sparkline
    bars: list[float] = []
    cats: list[str] = []
    for sl in slides[1:]:
        ch = sl.get("chart") or {}
        if ch.get("bars") or ch.get("bar_values"):
            raw_b = ch.get("bars") or ch.get("bar_values") or []
            bars = [float(x) for x in raw_b[:6]]
            cats = [str(x) for x in (ch.get("categories") or [])[:6]]
            break

    spark_svg = ""
    if len(bars) >= 3:
        bmin, bmax = 0.0, max(bars) * 1.12 or 1.0
        w_s, h_s = 460.0, 148.0
        pts = []
        rects = []
        slot = w_s / len(bars)
        bw = min(38.0, slot * 0.48)
        for i, v in enumerate(bars):
            cx = slot * (i + 0.5)
            bh = (v / bmax) * (h_s - 34)
            by = h_s - 22 - bh
            pts.append((cx, by))
            op = "0.92" if i == len(bars) - 1 else "0.28"
            rects.append(f'<rect x="{cx - bw/2:.1f}" y="{by:.1f}" width="{bw:.1f}" height="{bh:.1f}" fill="var(--cover-accent)" fill-opacity="{op}"/>')
            if i < len(cats):
                rects.append(f'<text x="{cx:.1f}" y="{h_s - 4}" text-anchor="middle" fill="var(--cover-muted)" font-size="11" font-family="var(--font-mono)">{esc(cats[i])}</text>')
        poly = " ".join(f"{x:.1f},{y - 8:.1f}" for x, y in pts)
        lx, ly = pts[-1]
        spark_svg = f'''<div class="cover-spark-wrap">
          <div class="cover-spark-lbl">VERIFIED TRAJECTORY · 核心规模轨迹</div>
          <svg viewBox="0 0 {int(w_s)} {int(h_s)}" class="cover-spark" aria-hidden="true">
            <line x1="0" y1="{h_s - 22}" x2="{w_s}" y2="{h_s - 22}" stroke="var(--cover-muted)" stroke-opacity="0.35" stroke-width="1"/>
            {"".join(rects)}
            <polyline points="{poly}" fill="none" stroke="var(--cover-ink)" stroke-width="2" stroke-opacity="0.85"/>
            <circle cx="{lx:.1f}" cy="{ly - 8:.1f}" r="4.5" fill="var(--cover-accent)"/>
          </svg>
        </div>'''
    else:
        # Bespoke architectural meridian / coordinate SVG motif when no numeric chart exists
        spark_svg = '''<div class="cover-spark-wrap">
          <svg viewBox="0 0 460 220" class="cover-spark" aria-hidden="true">
            <circle cx="310" cy="110" r="92" fill="none" stroke="var(--cover-accent)" stroke-opacity="0.45" stroke-width="1.4"/>
            <circle cx="310" cy="110" r="58" fill="none" stroke="var(--cover-muted)" stroke-opacity="0.28" stroke-width="1" stroke-dasharray="4 4"/>
            <line x1="20" y1="110" x2="440" y2="110" stroke="var(--cover-muted)" stroke-opacity="0.3" stroke-width="1"/>
            <line x1="310" y1="10" x2="310" y2="210" stroke="var(--cover-muted)" stroke-opacity="0.3" stroke-width="1"/>
            <rect x="298" y="98" width="24" height="24" fill="var(--cover-accent)" fill-opacity="0.2" stroke="var(--cover-accent)" stroke-width="1.5"/>
          </svg>
        </div>'''

    if teasers:
        rows = "".join(
            f'''<div class="cover-kpi-item">
              <div class="cover-kpi-lbl">{esc(t["label"])}</div>
              <div class="cover-kpi-val">{split_metric_html(t["value"])}</div>
              {f'<div class="cover-kpi-delta">{esc(t["delta"])}</div>' if t.get("delta") else ''}
            </div>'''
            for t in teasers[:3]
        )
        return f'<aside class="cover-aside"><div class="cover-aside-head">KEY ANCHORS · 核心量化锚点</div><div class="cover-kpi-list">{rows}</div>{spark_svg}</aside>'

    scope_txt = esc(meta.get("decision_goal") or meta.get("audience") or "STRATEGIC BRIEFING")
    return f'<aside class="cover-aside"><div class="cover-aside-head">EXECUTIVE MANDATE</div><p class="cover-mandate">{scope_txt}</p>{spark_svg}</aside>'


def render_slide_html(
    s: dict[str, Any],
    meta: dict[str, Any],
    persona_id: str,
    idx: int,
    total: int,
    source_map: dict[str, dict[str, Any]],
    base_dir: Path,
    all_slides: list[dict[str, Any]],
    sections: list[tuple[str, int]],
) -> str:
    sid = esc(s.get("id", f"s{idx:02d}"))
    role = str(s.get("role", "executive_summary"))
    energy = str(s.get("energy", "steady"))
    ev = s.get("evidence_type")
    kicker = esc(str(s.get("kicker") or s.get("section") or role.upper()))
    title_raw = str(s.get("action_title") or meta.get("title", ""))
    title = esc(title_raw)
    subtitle = esc(s.get("subtitle") or "")
    persona_obj = PERSONAS.get(persona_id, PERSONAS["executive-navy"])
    family = persona_obj.get("layout_family") or "boardroom-editorial"
    chrome_mode = str(meta.get("chrome_mode") or persona_obj.get("chrome_mode") or "consulting")
    is_swiss = family == "swiss-grid"
    is_clean_chrome = chrome_mode == "editorial-clean"

    full_cur = render_full_slide_curation_html(s, meta, idx, total, base_dir)
    if full_cur is not None:
        return full_cur

    if role == "cover":
        sub_txt = esc(s.get("subtitle") or meta.get("subtitle") or "")
        teasers = s.get("kpis") or extract_cover_teasers(all_slides)
        right_panel = build_cover_right_panel(teasers, all_slides, meta)
        src_count = len(source_map)
        col1 = esc(meta.get("audience") or "核心受众")
        col2 = esc(meta.get("decision_goal") or "核心目标")
        basis_lbl = "BASIS · 依据基准" if is_clean_chrome else "BASIS · 审计基准"
        basis_word = "项实证依据" if is_clean_chrome else "项经核实证据源"
        col3 = f"{src_count} {basis_word} · {esc(meta.get('date') or '')}".strip(" ·") if src_count else esc(meta.get("date") or "")
        disp_title = format_display_title_html(title_raw, is_swiss)
        hatch_el = '<div class="swiss-bottom-hatch is-light-on-dark" aria-hidden="true"></div>' if is_swiss else ""
        return f"""<section class="slide slide-cover" data-slide-id="{sid}" data-role="{esc(role)}" data-energy="{esc(energy)}" data-index="{idx}">
  <canvas class="substrate-layer" data-mode="full" data-surface="cover" data-safe-mask="true" data-seed="{idx}" aria-hidden="true"></canvas>
  {hatch_el}
  <div class="cover-shell">
    <header class="cover-topbar">
      <span class="eyebrow"><span class="sq"></span>{kicker}</span>
      <span class="folio">{esc(meta.get('narrative_framework') or 'BRIEFING')} · {idx:02d} / {total:02d}</span>
    </header>
    <div class="cover-grid">
      <div class="cover-main">
        <div class="cover-index-tag">{esc(meta.get('author') or 'PRESENTATION')}</div>
        <h1 class="cover-title editable" data-field="action_title">{disp_title}</h1>
        <div class="cover-accent-rule"></div>
        {f'<p class="cover-sub editable" data-field="subtitle">{sub_txt}</p>' if sub_txt else ''}
      </div>
      {right_panel}
    </div>
    <footer class="cover-colophon">
      <div class="col-item"><span class="col-lbl">AUDIENCE · 汇报对象</span><strong>{col1}</strong></div>
      <div class="col-item"><span class="col-lbl">DECISION · 核心目标</span><strong>{col2}</strong></div>
      <div class="col-item"><span class="col-lbl">{basis_lbl}</span><strong>{col3}</strong></div>
    </footer>
  </div>
</section>"""

    if role in ("section_divider", "closing"):
        bullets_raw = (s.get("bullets") or [])[:4]
        src_closing = [f"[{rid}] {source_map[rid].get('title', '')}" for rid in (s.get("source_ids") or []) if rid in source_map]
        has_kill_switches = any(extract_threshold_badge(str(b.get("detail") or "")) for b in bullets_raw)
        if is_swiss and role == "closing" and 2 <= len(bullets_raw) <= 4:
            ks_rows = []
            for bi, b in enumerate(bullets_raw):
                trig = extract_threshold_badge(str(b.get("detail") or "")) or str(b.get("metric") or f"0{bi + 1}")
                badge_cls = "ks-badge" if has_kill_switches else "ks-badge is-neutral"
                ks_rows.append(
                    f'''<article class="ks-row">
                      <div class="ks-idx">0{bi + 1}</div>
                      <div class="ks-body">
                        <div class="ks-head-row">
                          <h2 class="ks-head editable" data-field="bullets[{bi}].heading">{esc(b.get("heading"))}</h2>
                          <span class="{badge_cls}">{esc(trig)}</span>
                        </div>
                        <p class="ks-detail editable" data-field="bullets[{bi}].detail">{esc(b.get("detail"))}</p>
                      </div>
                    </article>'''
                )
            src_foot_html = " · ".join(esc(x) for x in src_closing[:4]) if src_closing else esc(meta.get("title", ""))
            close_disp_title = format_display_title_html(title_raw, True)
            left_tag = esc(s.get("left_tag") or ("FINAL IC RESOLUTION · 投决终审决议" if has_kill_switches else "PARTNERSHIP & NEXT STEPS · 合作与推进"))
            right_tag = esc(s.get("right_tag") or ("QUANTIFIED KILL-SWITCHES · 量化熔断红线" if has_kill_switches else "KEY COMMITMENTS · 核心共建机制"))
            right_cnt = f"0{len(bullets_raw)} {'TRIGGERS' if has_kill_switches else 'PILLARS'}"
            return f"""<section class="slide slide-split-bleed slide-swiss-closing" data-slide-id="{sid}" data-role="{esc(role)}" data-energy="{esc(energy)}" data-index="{idx}">
  <div class="swiss-close-left">
    <canvas class="substrate-layer" data-mode="panel" data-surface="cover" data-safe-mask="true" data-seed="{idx}" aria-hidden="true"></canvas>
    <div class="swiss-bottom-hatch is-light-on-dark" aria-hidden="true"></div>
    <div class="sc-top"><span class="eyebrow"><span class="sq"></span>{idx:02d} / {total:02d} · {kicker}</span></div>
    <div class="sc-mid">
      <div class="sc-tag">{left_tag}</div>
      <h1 class="sc-title editable" data-field="action_title">{close_disp_title}</h1>
      <div class="sc-rule"></div>
      {f'<p class="sc-sub editable" data-field="subtitle">{subtitle}</p>' if subtitle else ''}
    </div>
    <div class="sc-foot">
      <span>{esc(meta.get('audience') or '')} · {esc(meta.get('author') or '')}</span>
      <span>{esc(meta.get('date') or '')}</span>
    </div>
  </div>
  <div class="swiss-close-right">
    <canvas class="substrate-layer is-horizon" data-mode="horizon" data-surface="light" data-safe-mask="true" data-seed="{idx + 10}" aria-hidden="true"></canvas>
    <div class="swiss-bottom-hatch" aria-hidden="true"></div>
    <div class="sr-top">
      <span>{right_tag}</span>
      <span>{right_cnt}</span>
    </div>
    <div class="ks-list">{"".join(ks_rows)}</div>
    <div class="sr-foot">{src_foot_html}</div>
  </div>
</section>"""

        b_html = ""
        if bullets_raw:
            if role == "closing" and 2 <= len(bullets_raw) <= 4:
                cols_html = []
                idx_prefix = "TRIGGER" if has_kill_switches else "PILLAR"
                idx_cls = "rl-idx" if has_kill_switches else "rl-idx is-neutral"
                for bi, b in enumerate(bullets_raw):
                    trig = extract_threshold_badge(str(b.get("detail") or "")) or str(b.get("metric") or f"0{bi + 1}")
                    cols_html.append(
                        f'''<article class="rl-col">
                          <div class="rl-top"><span class="{idx_cls}">{idx_prefix} 0{bi + 1}</span><span class="rl-head editable" data-field="bullets[{bi}].heading">{esc(b.get("heading"))}</span></div>
                          <div class="rl-val">{split_metric_html(trig)}</div>
                          <p class="rl-detail editable" data-field="bullets[{bi}].detail">{esc(b.get("detail"))}</p>
                        </article>'''
                    )
                b_html = f'<div class="rl-grid cols-{len(bullets_raw)}">{"".join(cols_html)}</div>'
            else:
                rows = "".join(
                    f'''<div class="div-ledger-row">
                      <span class="div-row-idx">0{bi + 1}</span>
                      <strong class="div-row-head editable" data-field="bullets[{bi}].heading">{esc(b.get("heading"))}</strong>
                      <span class="div-row-detail editable" data-field="bullets[{bi}].detail">{esc(b.get("detail"))}</span>
                    </div>'''
                    for bi, b in enumerate(bullets_raw)
                )
                b_html = f'<div class="div-ledger">{rows}</div>'
        wm_html = f'<div class="div-watermark" aria-hidden="true">{idx:02d}</div>' if role == "section_divider" else ""
        foot_col1_lbl = "SOURCES · 依据来源" if src_closing else "DOCUMENT · 报告主旨"
        foot_col1_val = "；".join(src_closing[:3]) if src_closing else str(meta.get("title", ""))
        return f"""<section class="slide slide-cover slide-divider" data-slide-id="{sid}" data-role="{esc(role)}" data-energy="{esc(energy)}" data-index="{idx}">
  <canvas class="substrate-layer" data-mode="full" data-surface="cover" data-safe-mask="true" data-seed="{idx}" aria-hidden="true"></canvas>
  <div class="cover-shell">
    <header class="cover-topbar">
      <span class="eyebrow"><span class="sq"></span>{kicker}</span>
      <span class="folio">{idx:02d} / {total:02d}</span>
    </header>
    <div class="div-stage">
      {wm_html}
      <h1 class="div-title editable" data-field="action_title">{esc_nw(title_raw)}</h1>
      <div class="cover-accent-rule"></div>
      {f'<p class="cover-sub editable" data-field="subtitle">{subtitle}</p>' if subtitle else ''}
      {b_html}
    </div>
    <footer class="cover-colophon two-col-foot">
      <div class="col-item"><span class="col-lbl">{foot_col1_lbl}</span><strong>{esc(foot_col1_val)}</strong></div>
      <div class="col-item align-r"><span class="col-lbl">ISSUER · 编制信息</span><strong>{esc(meta.get('author') or '')} · {esc(meta.get('date') or '')}</strong></div>
    </footer>
  </div>
</section>"""

    # Full-Bleed 48/52 Obsidian + Klein Blue Split Slide for Swiss Versus (P07)
    if is_swiss and role in ("versus", "comparison") and s.get("comparison"):
        comp = s["comparison"]
        left = comp.get("left") or {}
        right = comp.get("right") or {}
        l_pts = (left.get("points") or [])[:5]
        r_pts = (right.get("points") or [])[:5]
        l_rows = "".join(f'<li class="sv-item"><span class="sv-mark">—</span><span>{esc(pt)}</span></li>' for pt in l_pts)
        r_rows = "".join(f'<li class="sv-item"><span class="sv-mark">→</span><span>{esc(pt)}</span></li>' for pt in r_pts)
        src_v = [f"[{rid}] {source_map[rid].get('title', '')}" for rid in (s.get("source_ids") or []) if rid in source_map]
        tk_txt = esc(s.get("takeaway") or "")
        m_num = re.search(r"([+\-−]?\d+(?:\.\d+)?\s*(?:%|pct|倍|万|亿|个月|天))", str(s.get("action_title") or ""))
        hero_stat = m_num.group(1) if m_num else "02 → 01"
        l_badge = esc(left.get("badge") or "BEFORE · 现状参照基线")
        r_badge = esc(right.get("badge") or "AFTER · 推荐升级方案")
        l_foot = esc(left.get("footer") or left.get("subtitle") or "")
        r_top = esc(comp.get("right_kicker") or "RECOMMENDED STRUCTURE · 优选策略架构")
        return f"""<section class="slide slide-split-bleed slide-swiss-versus" data-slide-id="{sid}" data-role="{esc(role)}" data-energy="{esc(energy)}" data-index="{idx}">
  <div class="sv-left">
    <canvas class="substrate-layer" data-mode="panel" data-surface="obsidian" data-safe-mask="true" data-seed="{idx}" aria-hidden="true"></canvas>
    <div class="swiss-bottom-hatch is-light-on-dark" aria-hidden="true"></div>
    <div class="sv-head">
      <span class="sv-eyebrow"><span class="sq"></span>0{idx} · {kicker}</span>
      <h1 class="sv-main-title editable" data-field="action_title">{esc_nw(title_raw)}</h1>
    </div>
    <div class="sv-card-zone">
      <div class="sv-pill sv-pill-before">{l_badge}</div>
      <h2 class="sv-col-title">{esc(left.get("title", "对照方案"))}</h2>
      <ul class="sv-list">{l_rows}</ul>
    </div>
    <div class="sv-foot"><span>{l_foot}</span></div>
  </div>
  <div class="sv-right">
    <canvas class="substrate-layer" data-mode="panel" data-surface="cover" data-safe-mask="true" data-seed="{idx + 5}" aria-hidden="true"></canvas>
    <div class="swiss-bottom-hatch is-light-on-dark" aria-hidden="true"></div>
    <div class="sv-right-head">
      <div class="sv-right-top"><span>{r_top}</span><span>{idx:02d} / {total:02d}</span></div>
      <div class="sv-stat-row"><span class="sv-stat-fig">{split_metric_html(hero_stat)}</span><span class="sv-stat-lbl">STRUCTURAL SHIFT<br/>关键机制跃迁</span></div>
    </div>
    <div class="sv-card-zone">
      <div class="sv-pill sv-pill-after">{r_badge}</div>
      <h2 class="sv-col-title">{esc(right.get("title", "推荐方案"))}</h2>
      <ul class="sv-list">{r_rows}</ul>
    </div>
    <div class="sv-foot sv-foot-right">
      <strong class="editable" data-field="takeaway">{tk_txt}</strong>
      <span>{"；".join(esc(x) for x in src_v[:2])}</span>
    </div>
  </div>
</section>"""

    # Build section breadcrumb for content slides (matched by slide start index so active pill never freezes)
    nav_pills = ""
    if sections:
        active_pos = 0
        for si_p, (_, s_start) in enumerate(sections):
            if idx >= s_start:
                active_pos = si_p
        pills = "".join(
            f'<span class="sec-pill{" is-cur" if si == active_pos else ""}">{si + 1:02d} {esc(s_lbl)}</span>'
            for si, (s_lbl, _) in enumerate(sections)
        )
        nav_pills = f'<nav class="sec-track" aria-hidden="true">{pills}</nav>'

    is_obsidian_hero = is_swiss and role == "kpi_hero" and energy == "hero"
    is_dark_beat = (not persona_obj.get("dark")) and (not is_swiss) and (family not in ("atelier-luxury", "zen-washi")) and (
        (role == "kpi_hero" and energy == "hero")
        or (energy == "shift" and family == "boardroom-editorial" and role in ("chart_insight", "versus", "comparison"))
    )
    chart_persona_id = f"{persona_id}:dark" if is_dark_beat else persona_id

    # Content slide body
    body_cur = render_body_curation_html(s, base_dir, split_metric_html)
    body_html = ""
    if body_cur is not None:
        body_html = body_cur
    elif role == "concept_diagram" and s.get("diagram"):
        body_html = f'<div class="chart-stage chart-full">{sanitize_svg(render_diagram_svg(s["diagram"], persona_id=chart_persona_id, base_dir=base_dir))}</div>'
    elif role in ("big_statement", "quote_thesis"):
        b_items = "".join(
            f'<div class="stmt-fact"><span class="stmt-dot">■</span><strong>{esc(b.get("heading"))}：</strong><span>{esc(b.get("detail"))}</span></div>'
            for b in (s.get("bullets") or [])[:3]
        )
        body_html = f'''<div class="stmt-stage">
          {f'<div class="stmt-facts">{b_items}</div>' if b_items else ''}
          <div class="stmt-rule"></div>
          <blockquote class="stmt-quote">{subtitle or title}</blockquote>
        </div>'''
    elif role == "executive_summary" and s.get("kpis") and s.get("bullets"):
        kpis = (s.get("kpis") or [])[:4]
        k_cols = "".join(
            f'''<div class="exec-strip-cell tone-{esc(k.get("tone", "accent"))}{" is-lead" if ki == 0 else ""}">
              <div class="exec-kpi-lbl editable" data-field="kpis[{ki}].label">0{ki + 1} · {esc(k.get("label"))}</div>
              <div class="exec-kpi-val editable" data-field="kpis[{ki}].value">{split_metric_html(k.get("value"))}</div>
              {f'<div class="exec-kpi-delta editable" data-field="kpis[{ki}].delta">{esc(k.get("delta"))}</div>' if k.get("delta") else ''}
            </div>'''
            for ki, k in enumerate(kpis)
        )
        body_html = f'''<div class="exec-v12">
          <div class="exec-top-strip cols-{len(kpis)}">{k_cols}</div>
          <div class="exec-ledger-col">{_ledger_rows_html(s.get("bullets") or [])}</div>
        </div>'''
    elif role == "kpi_hero" or (s.get("kpis") and not s.get("chart") and not s.get("table")):
        raw_kpis = s.get("kpis") or []
        if len(raw_kpis) >= 5:
            cells6 = []
            for ki, k in enumerate(raw_kpis[:6]):
                lg_el = ""
                if k.get("logo_path") and asset_path(base_dir, str(k["logo_path"])).is_file():
                    lg_el = f'<img class="kpi6-logo" src="{embed_image_uri(asset_path(base_dir, str(k["logo_path"])))}" alt="" />'
                cells6.append(
                    f'''<div class="kpi6-cell">
                      <div class="kpi6-top"><span class="kpi6-lbl editable" data-field="kpis[{ki}].label">{esc(k.get("label"))}</span>{lg_el}</div>
                      <div class="kpi6-val editable" data-field="kpis[{ki}].value">{split_metric_html(k.get("value"))}</div>
                      {f'<p class="kpi6-desc editable" data-field="kpis[{ki}].delta">{esc(k.get("delta"))}</p>' if k.get("delta") else ''}
                    </div>'''
                )
            body_html = f'<div class="kpi-wall-6">{"".join(cells6)}</div>'
        else:
            kpis = raw_kpis[:4]
            k_cols = "".join(
                f'''<div class="hero-kpi-cell tone-{esc(k.get("tone", "accent"))}{" is-lead" if ki == 0 else ""}">
                  <div class="hero-kpi-top"><span class="hero-kpi-idx">0{ki + 1}</span><span class="hero-kpi-lbl editable" data-field="kpis[{ki}].label">{esc(k.get("label"))}</span></div>
                  <div class="hero-kpi-val editable" data-field="kpis[{ki}].value">{split_metric_html(k.get("value"))}</div>
                  {f'<div class="hero-kpi-delta editable" data-field="kpis[{ki}].delta">{esc(k.get("delta"))}</div>' if k.get("delta") else ''}
                </div>'''
                for ki, k in enumerate(kpis)
            )
            b_part = _hairline_columns_html(s.get("bullets") or [], min(len(s.get("bullets") or []), 3)) if s.get("bullets") else ""
            body_html = f'<div class="hero-kpi-wall cols-{len(kpis)}">{k_cols}</div>{b_part}'
    elif role == "chart_insight" and s.get("chart"):
        c_spec = dict(s["chart"])
        c_spec["frameless"] = True
        c_spec.setdefault("compact", False)
        raw_svg = sanitize_svg(render_chart_svg(c_spec, persona_id=chart_persona_id))
        if s.get("bullets"):
            body_html = f'''<div class="split-chart">
              <div class="chart-stage">{raw_svg}</div>
              <div class="chart-anno-col">{_annotation_ledger_html(s.get("bullets") or [])}</div>
            </div>'''
        else:
            body_html = f'<div class="chart-stage chart-full">{raw_svg}</div>'
    elif role == "table_matrix" and s.get("table"):
        body_html = _render_publication_table(s["table"], s.get("bullets") or [])
    elif role in ("comparison", "versus") and s.get("comparison"):
        body_html = _render_bilateral_comparison(s["comparison"], is_versus=(role == "versus"))
    elif role == "process_flow" and s.get("steps"):
        steps = (s.get("steps") or [])[:5]
        spot_idx = next(
            (si for si, st in enumerate(steps) if any(k in f"{st.get('title','')} {st.get('detail','')}" for k in ("Gate", "gate", "审计", "验收", "决策"))),
            max(0, len(steps) - 2),
        )
        nodes = "".join(
            f'''<div class="tl-node">
              <div class="tl-dot-row"><span class="tl-dot"></span><span class="tl-badge">{esc(st.get("step") or f"0{si+1}")}</span></div>
            </div>'''
            for si, st in enumerate(steps)
        )
        scols = "".join(
            f'''<article class="phase-col{" is-spotlight" if (is_swiss and si == spot_idx) else ""}">
              <div class="phase-top"><span class="phase-num">0{si + 1}</span><span class="phase-idx">{"GATE STAGE" if (is_swiss and si == spot_idx) else f"PHASE 0{si + 1}"}</span></div>
              <h2 class="phase-title editable" data-field="steps[{si}].title">{esc(st.get("title"))}</h2>
              <div class="phase-rule"></div>
              <p class="phase-detail editable" data-field="steps[{si}].detail">{esc(st.get("detail"))}</p>
              {f'<div class="phase-owner"><span>OWNER · 责任方</span><strong>{esc(st.get("owner"))}</strong></div>' if st.get("owner") else ''}
            </article>'''
            for si, st in enumerate(steps)
        )
        body_html = f'''<div class="roadmap-wrap">
          <div class="tl-spine cols-{len(steps)}">{nodes}</div>
          <div class="phase-grid cols-{len(steps)}">{scols}</div>
        </div>'''
    elif role == "figure_explainer" and s.get("media") and s["media"].get("path"):
        mpath = asset_path(base_dir, s["media"]["path"])
        if mpath.is_file():
            img_tag = f'<img src="{embed_image_uri(mpath)}" alt="{esc(s["media"].get("alt", title))}" {resolve_html_image_attrs(mpath, 16 / 10, s["media"].get("composition"))} />'
        else:
            img_tag = '<div class="img-missing">素材未找到</div>'
        cap = esc(s["media"].get("caption") or "")
        body_html = f'''<div class="split-fig">
          <figure class="fig-frame" data-slot="explainer"><div class="fig-well">{img_tag}</div>{f'<figcaption><span class="fig-idx">FIG.{idx:02d}</span>{cap}</figcaption>' if cap else ''}</figure>
          <div class="chart-anno-col">{_annotation_ledger_html(s.get("bullets") or [])}</div>
        </div>'''
    else:
        bullets = s.get("bullets") or []
        if len(bullets) <= 4:
            body_html = _ledger_rows_html(bullets)
        else:
            cols = 2 if len(bullets) == 4 else 3
            body_html = _hairline_columns_html(bullets, cols)

    takeaway_html = ""
    if s.get("takeaway"):
        takeaway_html = f'<div class="takeaway-bar"><span class="tk-tag">TAKEAWAY · 核心判断</span><span class="tk-text editable" data-field="takeaway">{esc(s["takeaway"])}</span></div>'

    src_labels = [f"[{rid}] {source_map[rid].get('title', '')}" for rid in (s.get("source_ids") or []) if rid in source_map]
    foot_left = "来源：" + "；".join(src_labels[:3]) if src_labels else ("示意数据 · 仅供结构推演" if ev == "illustrative" else "")
    foot_right = esc(meta.get("author") or meta.get("date") or "")
    hero_dark_cls = " slide-obsidian-dark" if is_obsidian_hero else (" slide-hero-dark" if is_dark_beat else "")
    is_dark_slide = bool(is_obsidian_hero or is_dark_beat or persona_obj.get("dark"))
    if is_dark_slide:
        sub_layer = f'<canvas class="substrate-layer" data-mode="full" data-surface="obsidian" data-safe-mask="true" data-seed="{idx}" aria-hidden="true"></canvas>'
        hatch_bar = '<div class="swiss-bottom-hatch is-light-on-dark" aria-hidden="true"></div>' if is_swiss else ""
    else:
        sub_layer = f'<canvas class="substrate-layer is-horizon" data-mode="horizon" data-surface="light" data-safe-mask="true" data-seed="{idx}" aria-hidden="true"></canvas>'
        hatch_bar = '<div class="swiss-bottom-hatch" aria-hidden="true"></div>' if is_swiss else ""

    if is_clean_chrome and (s.get("display_en") or s.get("brand_logo")):
        logo_el = ""
        if s.get("brand_logo") and asset_path(base_dir, str(s["brand_logo"])).is_file():
            logo_el = f'<img class="lux-brand-logo" src="{embed_image_uri(asset_path(base_dir, str(s["brand_logo"])))}" alt="" />'
        else:
            logo_el = f'<div class="lux-disp-en">{esc(s.get("display_en") or "")}</div>'
        inline_lg = ""
        if s.get("inline_logo") and asset_path(base_dir, str(s["inline_logo"])).is_file():
            inline_lg = f'<img class="lux-inline-logo" src="{embed_image_uri(asset_path(base_dir, str(s["inline_logo"])))}" alt="" />'
        brand_sig = esc(meta.get("brand_mark") or "")
        left_foot = f'<span class="brand-sig">{brand_sig}</span>' if brand_sig else f"<span>{esc(foot_left)}</span>"
        return f"""<section class="slide{hero_dark_cls}" data-slide-id="{sid}" data-role="{esc(role)}" data-energy="{esc(energy)}" data-index="{idx}">
  {sub_layer}
  <header class="s-head lux-head">
    <div class="lux-head-left">
      {logo_el}
      <div class="lux-zh-row">{inline_lg}<h1 class="lux-zh-title editable" data-field="action_title">{esc_nw(title_raw)}</h1></div>
    </div>
    <div class="lux-head-right">
      <span class="lux-kicker">{esc(s.get("kicker") or s.get("section") or "")}</span>
      {f'<span class="lux-date">{esc(s.get("date_badge"))}</span>' if s.get("date_badge") else ''}
      {f'<p class="lux-sub editable" data-field="subtitle">{esc_nw(s.get("subtitle"))}</p>' if s.get("subtitle") else ''}
    </div>
  </header>
  <main class="s-body">{body_html}</main>
  <footer class="s-foot">
    {takeaway_html}
    <div class="s-colophon">{left_foot}<span class="intel-stamp">{idx:02d} / {total:02d}</span></div>
  </footer>
</section>"""

    return f"""<section class="slide{hero_dark_cls}" data-slide-id="{sid}" data-role="{esc(role)}" data-energy="{esc(energy)}" data-index="{idx}">
  {sub_layer}
  {hatch_bar}
  <header class="s-head">
    <div class="s-topbar">
      <div class="s-topbar-left"><span class="eyebrow"><span class="sq"></span>{kicker}</span>{nav_pills}</div>
      <span class="s-meta">{evidence_chip(None if is_clean_chrome else ev)}<span class="intel-stamp">{idx:02d} / {total:02d}</span></span>
    </div>
    <h1 class="s-title editable" data-field="action_title">{esc_nw(title_raw)}</h1>
    {f'<p class="s-sub editable" data-field="subtitle">{subtitle}</p>' if subtitle else ''}
  </header>
  <main class="s-body">{body_html}</main>
  <footer class="s-foot">
    {takeaway_html}
    <div class="s-colophon"><span>{esc(foot_left)}</span><span>{foot_right}</span></div>
  </footer>
</section>"""


def _ledger_rows_html(bullets: list[dict[str, Any]]) -> str:
    if not bullets:
        return ""
    rows = []
    for bi, b in enumerate(bullets[:6]):
        ic = svg_icon(str(b.get("icon") or "target"), 20)
        met = f'<div class="ldg-metric editable" data-field="bullets[{bi}].metric">{split_metric_html(b.get("metric"))}</div>' if b.get("metric") else ""
        ev = evidence_chip(b.get("evidence_type"))
        rows.append(f'''<article class="ldg-row">
          <div class="ldg-idx">0{bi + 1}</div>
          <div class="ldg-main">
            <div class="ldg-head"><span class="b-ic">{ic}</span><h2 class="editable" data-field="bullets[{bi}].heading">{esc(b.get("heading"))}</h2></div>
            <p class="ldg-detail editable" data-field="bullets[{bi}].detail">{esc(b.get("detail"))}</p>
          </div>
          <div class="ldg-side">{met}{ev}</div>
        </article>''')
    return f'<div class="ldg-list">{"".join(rows)}</div>'


def _hairline_columns_html(bullets: list[dict[str, Any]], cols: int) -> str:
    if not bullets:
        return ""
    items = []
    for bi, b in enumerate(bullets[:6]):
        ic = svg_icon(str(b.get("icon") or "target"), 19)
        met = f'<div class="hcol-metric editable" data-field="bullets[{bi}].metric">{split_metric_html(b.get("metric"))}</div>' if b.get("metric") else ""
        ev = evidence_chip(b.get("evidence_type"))
        items.append(f'''<article class="hcol-item">
          <div class="hcol-top"><span class="hcol-idx">0{bi + 1}</span>{ev}</div>
          {met}
          <div class="hcol-head"><span class="b-ic">{ic}</span><h2 class="editable" data-field="bullets[{bi}].heading">{esc(b.get("heading"))}</h2></div>
          <p class="hcol-detail editable" data-field="bullets[{bi}].detail">{esc(b.get("detail"))}</p>
        </article>''')
    return f'<div class="hcol-grid cols-{cols}">{"".join(items)}</div>'


def _annotation_ledger_html(bullets: list[dict[str, Any]]) -> str:
    items = bullets[:4]
    rows = []
    for bi, b in enumerate(items):
        head_raw = str(b.get("heading") or "")
        has_own_num = bool(re.match(r"^\s*(?:[①-⑨]|\d+[.、])", head_raw))
        idx_span = "" if has_own_num else f'<span class="anno-idx">0{bi + 1}</span>'
        met = f'<div class="anno-metric editable" data-field="bullets[{bi}].metric">{split_metric_html(b.get("metric"))}</div>' if b.get("metric") else ""
        ev = evidence_chip(b.get("evidence_type"))
        spot_cls = " is-spotlight" if (len(items) >= 3 and bi == len(items) - 1) else ""
        rows.append(f'''<article class="anno-item{spot_cls}">
          <div class="anno-top">{idx_span}{ev}</div>
          {met}
          <h2 class="anno-head editable" data-field="bullets[{bi}].heading">{esc(head_raw)}</h2>
          <p class="anno-detail editable" data-field="bullets[{bi}].detail">{esc(b.get("detail"))}</p>
        </article>''')
    return f'<div class="anno-list">{"".join(rows)}</div>'


def _synthesize_table_strip(headers: list[str], rows: list[list[Any]], hl: int | None, force_enable: bool = False) -> str:
    if len(rows) < 3 or len(headers) < 3:
        return ""
    has_neg_signal = any(
        str(c).strip().startswith(("-", "−")) or any(k in str(c) for k in ("退出", "止损", "冻结", "亏损"))
        for r in rows for c in r
    )
    if not force_enable and not has_neg_signal:
        return ""
    lead_i = hl if (hl is not None and 0 <= hl < len(rows)) else 0
    neg_i = next((i for i, r in enumerate(rows) if any(str(c).strip().startswith(("-", "−")) or "退出" in str(c) or "止损" in str(c) for c in r)), len(rows) - 1)
    mid_i = next((i for i in range(len(rows)) if i not in (lead_i, neg_i)), 1)
    picks = [
        ("01 · CORE ENGINE", rows[lead_i], "is-pos"),
        ("02 · SCALE MATRIX", rows[mid_i], "is-mid"),
        ("03 · RISK EXPOSURE" if has_neg_signal else "03 · BENCHMARK", rows[neg_i], "is-neg" if has_neg_signal else "is-mid"),
    ]
    cards = []
    for tag, r, cls in picks:
        name = str(r[0]) if r else ""
        kv = " · ".join(f"{headers[ci]} {r[ci]}" for ci in range(1, min(len(headers), len(r), 5)))
        verdict = str(r[-1]) if len(r) >= len(headers) else ""
        cards.append(
            f'''<div class="tbl-syn-col {cls}">
              <div class="tbl-syn-top"><span>{tag}</span><strong>{esc(verdict)}</strong></div>
              <div class="tbl-syn-name">{esc(name)}</div>
              <div class="tbl-syn-kv">{esc(kv)}</div>
            </div>'''
        )
    return f'<div class="tbl-syn-grid cols-3">{"".join(cards)}</div>'


def _render_publication_table(tbl: dict[str, Any], bullets: list[dict[str, Any]]) -> str:
    headers = tbl.get("headers") or []
    rows = tbl.get("rows") or []
    hl = tbl.get("highlight_row")

    # Detect percentage columns to render subtle inline proportional bars
    col_max_pct: dict[int, float] = {}
    for c_idx in range(1, len(headers)):
        vals = []
        for r in rows:
            if c_idx < len(r):
                m = PCT_RE.match(str(r[c_idx]).strip())
                if m:
                    vals.append(float(m.group(1).replace("−", "-")))
        if vals and len(vals) == len(rows) and min(vals) >= 0:
            col_max_pct[c_idx] = max(max(vals), 1.0)

    ths = "".join(
        f'<th class="{"th-left" if ci == 0 else "th-num"}">{esc(h)}</th>'
        for ci, h in enumerate(headers)
    )
    trs = []
    for ri, row in enumerate(rows):
        is_hl = hl is not None and ri == hl
        row_txt = " ".join(str(x) for x in row)
        is_neg_row = any(k in row_txt for k in ("止损", "退出", "暂停", "冻结"))
        r_cls = "hl-row" if is_hl else ("neg-row" if is_neg_row else "")
        tds = []
        for ci, cell in enumerate(row):
            s_val = str(cell).strip()
            if ci == 0:
                tds.append(f'<td class="td-name"><span class="row-idx">0{ri + 1}</span><strong>{esc(s_val)}</strong></td>')
            elif ci in col_max_pct:
                m = PCT_RE.match(s_val)
                pct_v = float(m.group(1)) if m else 0.0
                bar_w = min(100.0, max(4.0, (pct_v / col_max_pct[ci]) * 100.0))
                tds.append(f'''<td class="td-num">
                  <div class="td-bar-cell">
                    <span>{esc(s_val)}</span>
                    <span class="micro-track"><i style="width:{bar_w:.1f}%"></i></span>
                  </div>
                </td>''')
            elif s_val.startswith("-") or s_val.startswith("−"):
                tds.append(f'<td class="td-num is-neg">{esc(s_val)}</td>')
            elif ci == len(headers) - 1 and not any(ch.isdigit() for ch in s_val):
                p_cls = "pill-neg" if any(k in s_val for k in ("退出", "止损", "不建议")) else ("pill-lead" if is_hl or "核心" in s_val or "加注" in s_val else "pill-muted")
                tds.append(f'<td class="td-action"><span class="tbl-pill {p_cls}">{esc(s_val)}</span></td>')
            else:
                tds.append(f'<td class="td-num">{esc(s_val)}</td>')
        trs.append(f'<tr class="{r_cls}">{"".join(tds)}</tr>')

    extra = _hairline_columns_html(bullets, min(len(bullets), 3)) if bullets else _synthesize_table_strip(headers, rows, hl, bool(tbl.get("synthesize_summary")))
    return f'<div class="table-wrap"><table class="data-table"><thead><tr>{ths}</tr></thead><tbody>{"".join(trs)}</tbody></table></div>{extra}'


def _render_bilateral_comparison(comp: dict[str, Any], is_versus: bool = True) -> str:
    left = comp.get("left") or {}
    right = comp.get("right") or {}
    l_pts = (left.get("points") or [])[:6]
    r_pts = (right.get("points") or [])[:6]
    n_rows = max(len(l_pts), len(r_pts), 1)

    l_items = "".join(
        f'<li class="bi-item is-left"><span class="bi-idx">0{i + 1}</span><span class="bi-mark">—</span><p>{esc(pt)}</p></li>'
        for i, pt in enumerate(l_pts)
    )
    r_items = "".join(
        f'<li class="bi-item is-right"><span class="bi-idx">0{i + 1}</span><span class="bi-mark">→</span><p>{esc(pt)}</p></li>'
        for i, pt in enumerate(r_pts)
    )
    mid_nodes = "".join('<span class="bi-vs-dot"></span>' for _ in range(n_rows))
    l_tag = esc(left.get("badge") or ("BASELINE · 现状参照基线" if is_versus else "OPTION A · 参照方案"))
    r_tag = esc(right.get("badge") or ("RECOMMENDED · 推荐优选方案" if is_versus else "OPTION B · 目标方案"))
    return f'''<div class="bilateral-grid">
      <section class="bi-col bi-before">
        <div class="bi-tag">{l_tag}</div>
        <h2 class="bi-title">{esc(left.get("title", "LEFT"))}</h2>
        <ul class="bi-list">{l_items}</ul>
      </section>
      <div class="bi-divider" aria-hidden="true"><span class="bi-vs-pill">VS</span>{mid_nodes}</div>
      <section class="bi-col bi-after">
        <div class="bi-tag">{r_tag}</div>
        <h2 class="bi-title">{esc(right.get("title", "RIGHT"))}</h2>
        <ul class="bi-list">{r_items}</ul>
      </section>
    </div>'''


def build_css(t: dict[str, Any]) -> str:
    return f"""/* === LOCKED DESIGN TOKENS (v1.1.0) === */
:root {{
  --bg: {t['bg']};
  --surface: {t['surface']};
  --surface2: {t['surface2']};
  --ink: {t['ink']};
  --muted: {t['muted']};
  --accent: {t['accent']};
  --accent2: {t['accent2']};
  --accent-on: {t['accent_on']};
  --positive: {t['positive']};
  --negative: {t['negative']};
  --warning: {t['warning']};
  --illus: {t['illustrative']};
  --border: {t['border']};
  --cover-bg: {t['cover_bg']};
  --cover-ink: {t['cover_ink']};
  --cover-muted: {t['cover_muted']};
  --cover-accent: {t.get('cover_accent', t['accent'])};
  --radius: {t['radius']}px;
  --font-head: {t['font_head_html']};
  --font-body: {t['font_body_html']};
  --font-mono: {t['font_mono_html']};
}}
* {{ box-sizing: border-box; }}
html, body {{
  margin: 0; padding: 0; width: 100%; height: 100%; overflow: hidden;
  background: #090B0E; color: var(--ink);
  font-family: var(--font-body);
  -webkit-font-smoothing: antialiased;
  text-rendering: optimizeLegibility;
}}
p, li, td {{ line-break: strict; word-break: normal; text-wrap: pretty; }}
h1, h2 {{ line-break: strict; word-break: keep-all; overflow-wrap: anywhere; text-wrap: balance; }}
#viewport {{
  position: fixed; inset: 0; display: flex; align-items: center; justify-content: center; overflow: hidden;
}}
#deck {{
  width: 1920px; height: 1080px; position: relative; transform-origin: center center;
  box-shadow: 0 28px 90px rgba(0,0,0,.52);
}}
.slide {{
  position: absolute; inset: 0; width: 1920px; height: 1080px;
  background: var(--bg); color: var(--ink);
  padding: 52px 88px 44px; display: flex; flex-direction: column;
  visibility: hidden; opacity: 0; pointer-events: none;
  transition: opacity .18s ease; overflow: hidden;
}}
.slide > * {{ position: relative; z-index: 1; }}
.slide > .substrate-layer,
.slide > .swiss-bottom-hatch {{ position: absolute; z-index: 0; pointer-events: none; }}
.substrate-layer {{
  position: absolute; inset: 0; width: 100%; height: 100%;
  pointer-events: none; z-index: 0; display: block;
}}
.substrate-layer.is-horizon {{
  inset: auto 0 0 0; height: 228px; width: 100%;
}}
.swiss-bottom-hatch {{
  position: absolute; left: 0; right: 0; bottom: 0; height: 8px; z-index: 0; pointer-events: none;
  background-image: repeating-linear-gradient(135deg, color-mix(in srgb, var(--accent) 42%, transparent) 0 2px, transparent 2px 8px);
  border-top: 1px solid color-mix(in srgb, var(--accent) 22%, transparent);
}}
.swiss-bottom-hatch.is-light-on-dark {{
  background-image: repeating-linear-gradient(135deg, rgba(255,255,255,.32) 0 2px, transparent 2px 8px);
  border-top: 1px solid rgba(255,255,255,.20);
}}
html[data-family="swiss-grid"] .cover-title,
html[data-family="swiss-grid"] .sc-title {{
  font-weight: 300; letter-spacing: -.025em;
}}
html[data-family="swiss-grid"] .cover-title .disp-em,
html[data-family="swiss-grid"] .sc-title .disp-em {{
  font-weight: 800; color: #FFFFFF;
}}
.slide.active {{ visibility: visible; opacity: 1; pointer-events: auto; z-index: 2; }}
@media (prefers-reduced-motion: reduce) {{ .slide {{ transition: none; }} }}

/* === 4 STRUCTURAL PERSONA FAMILIES (Canvas Fingerprints + Generative Bottom/Substrate Craft) === */
html[data-family="swiss-grid"] .slide:not(.slide-cover):not(.slide-split-bleed):not(.slide-obsidian-dark)::before {{
  content: ""; position: absolute; inset: 0; pointer-events: none; z-index: 0;
  background-image: radial-gradient(color-mix(in srgb, var(--ink) 11%, transparent) 1px, transparent 1px);
  background-size: 24px 24px; opacity: .48;
}}
html[data-family="swiss-grid"] .takeaway-bar {{
  background: #0B0F19; color: #F8FAFC; border: none; border-left: 5px solid var(--accent); padding: 15px 24px;
  background-image: repeating-linear-gradient(135deg, rgba(255,255,255,.045) 0 2px, transparent 2px 9px);
}}
html[data-family="swiss-grid"] .takeaway-bar .tk-tag {{ color: #93C5FD; border-right-color: rgba(255,255,255,.22); }}
html[data-family="swiss-grid"] .tk-text {{ color: #F8FAFC; }}
html[data-family="swiss-grid"] .slide.slide-obsidian-dark {{
  --bg: #0B0F19;
  --surface: #121928;
  --surface2: #1A2438;
  --ink: #F8FAFC;
  --muted: #94A3B8;
  --accent: #60A5FA;
  --positive: #34D399;
  --negative: #F87171;
  --border: #26334D;
  background: #0B0F19; color: #F8FAFC;
}}
html[data-family="swiss-grid"] .slide.slide-obsidian-dark::before {{
  content: ""; position: absolute; inset: 0; pointer-events: none; z-index: 0;
  background-image:
    linear-gradient(to right, rgba(255,255,255,.03) 1px, transparent 1px),
    linear-gradient(to bottom, rgba(255,255,255,.03) 1px, transparent 1px);
  background-size: 64px 64px;
}}
html[data-family="swiss-grid"] .anno-item.is-spotlight {{
  background: var(--accent); color: var(--accent-on); padding: 22px 26px; border-bottom: none;
  background-image: repeating-linear-gradient(135deg, rgba(255,255,255,.065) 0 2px, transparent 2px 9px);
}}
html[data-family="swiss-grid"] .anno-item.is-spotlight .anno-idx,
html[data-family="swiss-grid"] .anno-item.is-spotlight .anno-metric,
html[data-family="swiss-grid"] .anno-item.is-spotlight .anno-head {{ color: #FFFFFF; }}
html[data-family="swiss-grid"] .anno-item.is-spotlight .anno-detail {{ color: rgba(255,255,255,.88); }}
html[data-family="swiss-grid"] .anno-item.is-spotlight .chip {{ background: rgba(255,255,255,.16); color: #FFFFFF; border-color: rgba(255,255,255,.35); }}
html[data-family="swiss-grid"] .phase-col.is-spotlight {{
  background: var(--accent); color: #FFFFFF; border-left-color: var(--accent);
  background-image: repeating-linear-gradient(135deg, rgba(255,255,255,.065) 0 2px, transparent 2px 9px);
}}
html[data-family="swiss-grid"] .phase-col.is-spotlight .phase-num,
html[data-family="swiss-grid"] .phase-col.is-spotlight .phase-title,
html[data-family="swiss-grid"] .phase-col.is-spotlight .phase-owner strong {{ color: #FFFFFF; }}
html[data-family="swiss-grid"] .phase-col.is-spotlight .phase-idx,
html[data-family="swiss-grid"] .phase-col.is-spotlight .phase-detail,
html[data-family="swiss-grid"] .phase-col.is-spotlight .phase-owner span {{ color: rgba(255,255,255,.86); }}
html[data-family="swiss-grid"] .phase-col.is-spotlight .phase-rule {{ background: #FFFFFF; }}
html[data-family="swiss-grid"] .phase-col.is-spotlight .phase-owner {{ border-top-color: rgba(255,255,255,.28); }}

/* Full-Bleed Asymmetric Split Slides (Swiss Versus P07 & Closing P09) */
.slide-split-bleed {{ padding: 0 !important; display: grid !important; }}
.slide-swiss-versus {{ grid-template-columns: 0.48fr 0.52fr; }}
.sv-left {{
  position: relative; overflow: hidden;
  background: #0B0F19; color: #F1F5F9; padding: 56px 68px 48px;
  display: flex; flex-direction: column; justify-content: space-between;
}}
.sv-right {{
  position: relative; overflow: hidden;
  background: var(--accent); color: #FFFFFF; padding: 56px 72px 48px;
  display: flex; flex-direction: column; justify-content: space-between;
}}
.sv-left > *:not(.substrate-layer):not(.swiss-bottom-hatch),
.sv-right > *:not(.substrate-layer):not(.swiss-bottom-hatch),
.swiss-close-left > *:not(.substrate-layer):not(.swiss-bottom-hatch),
.swiss-close-right > *:not(.substrate-layer):not(.swiss-bottom-hatch) {{
  position: relative; z-index: 1;
}}
.sv-eyebrow {{ font-family: var(--font-mono); font-size: 14px; font-weight: 700; letter-spacing: .16em; color: #93C5FD; display: inline-flex; align-items: center; gap: 10px; }}
.sv-eyebrow .sq {{ width: 9px; height: 9px; background: #93C5FD; }}
.sv-main-title {{ font-family: var(--font-head); font-size: 38px; line-height: 1.22; font-weight: 700; margin: 18px 0 0; color: #FFFFFF; }}
.sv-right-top {{
  font-family: var(--font-mono); font-size: 14px; font-weight: 700; letter-spacing: .14em;
  color: rgba(255,255,255,.82); display: flex; justify-content: space-between; padding-bottom: 16px;
  border-bottom: 1px solid rgba(255,255,255,.24);
}}
.sv-stat-row {{ display: flex; align-items: center; gap: 22px; margin-top: 22px; }}
.sv-stat-fig {{ font-family: var(--font-mono); font-size: 64px; font-weight: 800; line-height: 1; color: #FFFFFF; }}
.sv-stat-lbl {{ font-family: var(--font-mono); font-size: 13px; line-height: 1.45; letter-spacing: .08em; color: rgba(255,255,255,.82); }}
.sv-card-zone {{ margin: auto 0; padding: 28px 0; border-top: 1px solid rgba(255,255,255,.18); border-bottom: 1px solid rgba(255,255,255,.18); }}
.sv-pill {{ display: inline-block; font-family: var(--font-mono); font-size: 12.5px; font-weight: 700; letter-spacing: .14em; padding: 5px 12px; margin-bottom: 16px; }}
.sv-pill-before {{ background: rgba(248,113,113,.16); color: #FCA5A5; border: 1px solid rgba(248,113,113,.4); }}
.sv-pill-after {{ background: #FFFFFF; color: var(--accent); }}
.sv-col-title {{ font-family: var(--font-head); font-size: 30px; font-weight: 700; margin: 0 0 24px; }}
.sv-left .sv-col-title {{ color: #CBD5E1; }}
.sv-right .sv-col-title {{ color: #FFFFFF; }}
.sv-list {{ list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 20px; }}
.sv-item {{ display: grid; grid-template-columns: 28px 1fr; font-size: 21px; line-height: 1.48; align-items: baseline; }}
.sv-left .sv-item {{ color: #94A3B8; }}
.sv-left .sv-mark {{ color: #F87171; font-weight: 700; font-family: var(--font-mono); }}
.sv-right .sv-item {{ color: #FFFFFF; font-weight: 500; }}
.sv-right .sv-mark {{ color: #BAE6FD; font-weight: 700; font-family: var(--font-mono); }}
.sv-foot {{ font-family: var(--font-mono); font-size: 13px; color: #64748B; letter-spacing: .06em; }}
.sv-foot-right {{ color: rgba(255,255,255,.88); display: flex; flex-direction: column; gap: 8px; font-family: var(--font-body); font-size: 17px; }}
.sv-foot-right span {{ font-family: var(--font-mono); font-size: 12.5px; color: rgba(255,255,255,.72); }}

.slide-swiss-closing {{ grid-template-columns: 0.43fr 0.57fr; }}
.swiss-close-left {{
  position: relative; overflow: hidden; background: var(--cover-bg); color: var(--cover-ink); padding: 60px 68px 52px;
  display: flex; flex-direction: column; justify-content: space-between;
  background-image:
    linear-gradient(to right, rgba(255,255,255,.045) 1px, transparent 1px),
    linear-gradient(to bottom, rgba(255,255,255,.045) 1px, transparent 1px);
  background-size: 56px 56px;
}}
.swiss-close-left .eyebrow {{ color: var(--cover-accent); }}
.swiss-close-left .eyebrow .sq {{ background: var(--cover-accent); }}
.sc-tag {{ font-family: var(--font-mono); font-size: 13px; letter-spacing: .18em; color: var(--cover-muted); margin-bottom: 18px; font-weight: 700; }}
.sc-title {{ font-family: var(--font-head); font-size: 54px; line-height: 1.16; font-weight: 700; margin: 0; color: var(--cover-ink); }}
.sc-rule {{ width: 72px; height: 4px; background: var(--cover-accent); margin: 28px 0 22px; }}
.sc-sub {{ font-size: 21px; line-height: 1.55; color: var(--cover-muted); margin: 0; }}
.sc-foot {{ display: flex; justify-content: space-between; font-family: var(--font-mono); font-size: 13px; color: var(--cover-muted); border-top: 1px solid rgba(255,255,255,.24); padding-top: 18px; }}
.swiss-close-right {{
  position: relative; overflow: hidden;
  background: var(--surface); color: var(--ink); padding: 60px 76px 52px;
  display: flex; flex-direction: column; justify-content: space-between;
}}
.sr-top {{
  display: flex; justify-content: space-between; align-items: center;
  font-family: var(--font-mono); font-size: 14px; font-weight: 700; letter-spacing: .14em; color: var(--muted);
  padding-bottom: 18px; border-bottom: 2.5px solid var(--ink);
}}
.ks-list {{ display: flex; flex-direction: column; justify-content: space-evenly; flex: 1 1 auto; margin: 16px 0; }}
.ks-row {{
  display: grid; grid-template-columns: 68px minmax(0, 1fr); gap: 22px; align-items: start;
  padding: 26px 0; border-bottom: 1px solid var(--border);
}}
.ks-idx {{ font-family: var(--font-mono); font-size: 38px; font-weight: 800; line-height: 1; color: var(--accent); white-space: nowrap; }}
.ks-head-row {{ display: flex; justify-content: space-between; align-items: center; gap: 16px; margin-bottom: 10px; }}
.ks-head {{ font-family: var(--font-head); font-size: 25px; font-weight: 700; margin: 0; color: var(--ink); }}
.ks-badge {{
  font-family: var(--font-mono); font-size: 22px; font-weight: 800; padding: 4px 14px;
  background: color-mix(in srgb, var(--negative) 10%, transparent); color: var(--negative);
  border: 1.5px solid var(--negative); white-space: nowrap;
}}
.ks-badge.is-neutral {{
  background: color-mix(in srgb, var(--accent) 10%, transparent); color: var(--accent);
  border-color: var(--accent);
}}
.rl-idx.is-neutral {{ color: var(--cover-accent); }}
.ks-detail {{ font-size: 20px; line-height: 1.5; color: var(--muted); margin: 0; }}
.sr-foot {{ font-family: var(--font-mono); font-size: 13px; color: var(--muted); border-top: 1px solid var(--border); padding-top: 16px; }}
html[data-family="dark-instrument"] .slide::before {{
  content: ""; position: absolute; inset: 0; pointer-events: none; z-index: 0;
  background-image:
    linear-gradient(to right, rgba(255,255,255,.028) 1px, transparent 1px),
    linear-gradient(to bottom, rgba(255,255,255,.028) 1px, transparent 1px);
  background-size: 64px 64px;
}}
html[data-family="editorial-print"] .s-topbar {{ border-bottom: 3px double var(--ink); }}

/* Family 6: architectural-blueprint — Dual-scale drafting grid + corner registration crop marks */
html[data-family="architectural-blueprint"] .slide::before {{
  content: ""; position: absolute; inset: 0; pointer-events: none; z-index: 0;
  background-image:
    linear-gradient(to right, color-mix(in srgb, var(--accent) 11%, transparent) 1px, transparent 1px),
    linear-gradient(to bottom, color-mix(in srgb, var(--accent) 11%, transparent) 1px, transparent 1px),
    linear-gradient(to right, color-mix(in srgb, var(--accent) 5%, transparent) 1px, transparent 1px),
    linear-gradient(to bottom, color-mix(in srgb, var(--accent) 5%, transparent) 1px, transparent 1px);
  background-size: 200px 200px, 200px 200px, 40px 40px, 40px 40px;
}}
html[data-family="architectural-blueprint"] .slide::after {{
  content: ""; position: absolute; inset: 22px; pointer-events: none; z-index: 2;
  background:
    linear-gradient(var(--accent), var(--accent)) top left / 22px 2px no-repeat,
    linear-gradient(var(--accent), var(--accent)) top left / 2px 22px no-repeat,
    linear-gradient(var(--accent), var(--accent)) top right / 22px 2px no-repeat,
    linear-gradient(var(--accent), var(--accent)) top right / 2px 22px no-repeat,
    linear-gradient(var(--accent), var(--accent)) bottom left / 22px 2px no-repeat,
    linear-gradient(var(--accent), var(--accent)) bottom left / 2px 22px no-repeat,
    linear-gradient(var(--accent), var(--accent)) bottom right / 22px 2px no-repeat,
    linear-gradient(var(--accent), var(--accent)) bottom right / 2px 22px no-repeat;
  opacity: .55;
}}
html[data-family="architectural-blueprint"] .s-topbar {{
  border-bottom: 1.5px solid color-mix(in srgb, var(--accent) 52%, var(--border));
  padding-bottom: 12px;
}}
html[data-family="architectural-blueprint"] .takeaway-bar {{
  border-left: 4px solid var(--accent);
  border-top: 1px solid color-mix(in srgb, var(--accent) 34%, var(--border));
  border-bottom: 1px solid color-mix(in srgb, var(--accent) 34%, var(--border));
  border-right: 1px solid color-mix(in srgb, var(--accent) 34%, var(--border));
}}

/* Family 7: zen-washi — Eastern rice-paper ma (留白), book-edge hairline & seal square */
html[data-family="zen-washi"] .slide::before {{
  content: ""; position: absolute; top: 44px; bottom: 44px; right: 44px; width: 1px; pointer-events: none; z-index: 0;
  background: linear-gradient(to bottom, transparent, color-mix(in srgb, var(--accent) 28%, var(--border)) 12%, color-mix(in srgb, var(--accent) 28%, var(--border)) 88%, transparent);
}}
html[data-family="zen-washi"] .eyebrow .sq {{
  width: 11px; height: 11px; border-radius: 2px; background: var(--accent2);
  box-shadow: inset 0 0 0 1.5px rgba(255,255,255,.35);
}}
html[data-family="zen-washi"] .s-title {{ font-weight: 600; letter-spacing: .025em; }}
html[data-family="zen-washi"] .s-topbar {{ border-bottom: 1px solid color-mix(in srgb, var(--ink) 22%, transparent); }}
html[data-family="zen-washi"] .takeaway-bar {{
  background: color-mix(in srgb, var(--surface2) 72%, var(--bg));
  border-left: 3px solid var(--accent2);
}}

/* Family 8: startup-neo — Clean 12px geometry, pill eyebrows & modern tight display sans */
html[data-family="startup-neo"] .eyebrow {{
  background: color-mix(in srgb, var(--accent) 11%, transparent);
  border: 1px solid color-mix(in srgb, var(--accent) 26%, transparent);
  padding: 5px 14px; border-radius: 999px; font-size: 13.5px; letter-spacing: .10em;
}}
html[data-family="startup-neo"] .eyebrow .sq {{ width: 7px; height: 7px; border-radius: 50%; }}
html[data-family="startup-neo"] .s-title {{ font-weight: 800; letter-spacing: -.028em; }}
html[data-family="startup-neo"] .exec-kpi-rail {{
  background: var(--surface); border: 1px solid var(--border); border-radius: 12px;
  padding: 24px 28px; box-shadow: 0 2px 12px rgba(15,23,42,.04);
}}
html[data-family="startup-neo"] .exec-kpi-rail::before,
html[data-family="startup-neo"] .exec-kpi-rail::after {{ display: none; }}
html[data-family="startup-neo"] .takeaway-bar {{
  background: color-mix(in srgb, var(--surface2) 78%, var(--surface)) !important;
  border: 1px solid var(--border) !important;
  border-left: 1px solid var(--border) !important;
  border-radius: 10px;
  padding: 14px 22px !important;
}}
html[data-family="startup-neo"] .hero-kpi-delta {{ border-radius: 999px; border-left: none; padding: 4px 12px; }}

/* Dual-Surface Hero Beat (kpi_hero with energy=hero switches to deep cover surface for rhythmic pacing) */
html:not([data-family="swiss-grid"]) .slide.slide-hero-dark {{
  --bg: var(--cover-bg);
  --surface: color-mix(in srgb, var(--cover-ink) 6%, var(--cover-bg));
  --surface2: color-mix(in srgb, var(--cover-ink) 11%, var(--cover-bg));
  --ink: var(--cover-ink);
  --muted: var(--cover-muted);
  --accent: var(--cover-accent);
  --positive: #34D399;
  --negative: #F87171;
  --border: color-mix(in srgb, var(--cover-muted) 28%, transparent);
  background: var(--cover-bg);
  color: var(--cover-ink);
}}

/* === SHARED EDITORIAL CHROME === */
.eyebrow {{
  display: inline-flex; align-items: center; gap: 10px;
  font-family: var(--font-mono); font-size: 15px; font-weight: 700;
  letter-spacing: .16em; text-transform: uppercase; color: var(--accent);
}}
.eyebrow .sq {{ width: 9px; height: 9px; background: var(--accent); display: inline-block; flex: none; }}
.folio, .intel-stamp {{
  font-family: var(--font-mono); font-size: 15px; letter-spacing: .08em;
  color: var(--muted); font-variant-numeric: tabular-nums;
}}
.num-fig {{ font-variant-numeric: tabular-nums lining-nums; letter-spacing: -.03em; }}
.num-unit {{ font-size: .44em; font-weight: 600; margin-left: .12em; letter-spacing: 0; opacity: .82; }}

/* === COVER & CLOSING / SECTION DIVIDER (Dual-Surface Architectural Layout) === */
.slide-cover {{ background: var(--cover-bg); color: var(--cover-ink); padding: 0; }}
.slide-cover::before {{
  content: ""; position: absolute; inset: 0; pointer-events: none; z-index: 0;
  background-image:
    linear-gradient(to right, rgba(255,255,255,.032) 1px, transparent 1px),
    linear-gradient(to bottom, rgba(255,255,255,.032) 1px, transparent 1px);
  background-size: 80px 80px;
}}
.cover-shell {{
  height: 100%; padding: 64px 96px 58px; border-top: 8px solid var(--cover-accent);
  display: flex; flex-direction: column; justify-content: space-between;
}}
.cover-topbar {{
  display: flex; justify-content: space-between; align-items: center;
  padding-bottom: 20px; border-bottom: 1px solid color-mix(in srgb, var(--cover-muted) 28%, transparent);
}}
.slide-cover .eyebrow {{ color: var(--cover-accent); }}
.slide-cover .eyebrow .sq {{ background: var(--cover-accent); }}
.slide-cover .folio {{ color: var(--cover-muted); }}

.cover-grid {{
  display: grid; grid-template-columns: 1.42fr 1fr; gap: 72px; align-items: center;
  flex: 1 1 auto; min-height: 0; padding: 28px 0;
}}
.cover-index-tag {{
  font-family: var(--font-mono); font-size: 15px; letter-spacing: .2em;
  text-transform: uppercase; color: var(--cover-muted); margin-bottom: 22px;
}}
.cover-title {{
  font-family: var(--font-head); font-size: 72px; line-height: 1.12; font-weight: 700;
  margin: 0; letter-spacing: -.02em; color: var(--cover-ink);
}}
.cover-accent-rule {{ width: 84px; height: 3px; background: var(--cover-accent); margin: 28px 0 24px; }}
.cover-sub {{ font-size: 26px; line-height: 1.5; color: var(--cover-muted); margin: 0; max-width: 960px; }}

.cover-aside {{
  border-left: 1px solid color-mix(in srgb, var(--cover-muted) 30%, transparent);
  padding: 12px 0 12px 52px; display: flex; flex-direction: column; justify-content: space-between; gap: 24px;
}}
.cover-aside-head, .cover-spark-lbl {{
  font-family: var(--font-mono); font-size: 13px; letter-spacing: .16em;
  text-transform: uppercase; color: var(--cover-accent); font-weight: 700;
}}
.cover-kpi-list {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 22px; }}
.cover-kpi-item {{ border-top: 2px solid color-mix(in srgb, var(--cover-accent) 65%, transparent); padding-top: 12px; }}
.cover-kpi-lbl {{ font-size: 15px; color: var(--cover-muted); margin-bottom: 6px; }}
.cover-kpi-val {{ font-family: var(--font-mono); font-size: 38px; font-weight: 700; color: var(--cover-ink); line-height: 1.05; }}
.cover-kpi-delta {{ font-family: var(--font-mono); font-size: 13px; color: var(--cover-accent); margin-top: 6px; }}
.cover-spark-wrap {{ display: flex; flex-direction: column; gap: 10px; }}
.cover-spark {{ width: 100%; height: auto; max-height: 168px; display: block; }}
.cover-mandate {{ font-size: 24px; line-height: 1.5; color: var(--cover-ink); margin: 0; }}

.cover-colophon {{
  display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 36px;
  border-top: 1px solid color-mix(in srgb, var(--cover-muted) 28%, transparent); padding-top: 22px;
}}
.cover-colophon.two-col-foot {{ grid-template-columns: 1.4fr 1fr; }}
.col-item {{ display: flex; flex-direction: column; gap: 5px; }}
.col-item.align-r {{ text-align: right; }}
.col-lbl {{ font-family: var(--font-mono); font-size: 12px; letter-spacing: .16em; color: var(--cover-muted); }}
.col-item strong {{ font-size: 18px; font-weight: 600; color: var(--cover-ink); }}

/* Closing & Section Divider Ledger */
.div-stage {{ position: relative; flex: 1 1 auto; display: flex; flex-direction: column; justify-content: center; }}
.div-watermark {{
  position: absolute; right: 0; top: 18px; font-family: var(--font-mono); font-size: 164px;
  font-weight: 800; letter-spacing: -.04em; line-height: 1;
  color: color-mix(in srgb, var(--cover-ink) 7%, transparent); pointer-events: none; user-select: none;
}}
.div-title {{ font-family: var(--font-head); font-size: 62px; line-height: 1.15; font-weight: 700; margin: 0; max-width: 1460px; }}
.div-ledger {{ margin-top: 34px; border-top: 1.5px solid color-mix(in srgb, var(--cover-muted) 38%, transparent); max-width: 1520px; }}
.div-ledger-row {{
  display: grid; grid-template-columns: 64px 260px 1fr; gap: 24px; align-items: baseline;
  padding: 18px 0; border-bottom: 1px solid color-mix(in srgb, var(--cover-muted) 24%, transparent);
  font-size: 22px; line-height: 1.45;
}}
.div-row-idx {{ font-family: var(--font-mono); font-size: 18px; font-weight: 700; color: var(--cover-accent); }}
.div-row-head {{ color: var(--cover-ink); font-weight: 700; }}
.div-row-detail {{ color: var(--cover-muted); }}

/* Architectural 3-Column Red-Line Circuit Breakers on Closing */
.rl-grid {{
  display: grid; gap: 0; margin-top: 38px;
  border-top: 2px solid color-mix(in srgb, var(--cover-accent) 75%, transparent);
  border-bottom: 1px solid color-mix(in srgb, var(--cover-muted) 28%, transparent);
}}
.rl-col {{
  padding: 28px 34px 26px; border-left: 1px solid color-mix(in srgb, var(--cover-muted) 26%, transparent);
  display: flex; flex-direction: column; gap: 12px;
}}
.rl-col:first-child {{ padding-left: 0; border-left: none; }}
.rl-col:last-child {{ padding-right: 0; }}
.rl-top {{ display: flex; justify-content: space-between; align-items: baseline; gap: 12px; }}
.rl-idx {{ font-family: var(--font-mono); font-size: 13px; font-weight: 700; letter-spacing: .16em; color: #F87171; }}
.rl-head {{ font-family: var(--font-head); font-size: 22px; font-weight: 700; color: var(--cover-ink); }}
.rl-val {{ font-family: var(--font-mono); font-size: 46px; font-weight: 700; line-height: 1.04; color: var(--cover-accent); margin: 4px 0 2px; }}
.rl-detail {{ font-size: 19px; line-height: 1.52; color: var(--cover-muted); margin: 0; }}

/* === CONTENT SLIDE HEADER & FOOTER === */
.s-head {{ flex: 0 0 auto; }}
.s-topbar {{
  display: flex; justify-content: space-between; align-items: center;
  padding-bottom: 14px; border-bottom: 1.5px solid var(--ink);
}}
.s-topbar-left {{ display: flex; align-items: center; gap: 20px; min-width: 0; overflow: hidden; }}
.sec-track {{ display: inline-flex; align-items: center; gap: 4px; padding-left: 16px; border-left: 1px solid var(--border); flex-wrap: nowrap; white-space: nowrap; }}
.sec-pill {{
  font-family: var(--font-mono); font-size: 11.5px; letter-spacing: .04em;
  color: var(--muted); padding: 3px 7px; opacity: .68; white-space: nowrap;
}}
.sec-pill.is-cur {{ background: var(--surface2); color: var(--ink); font-weight: 700; opacity: 1; border-bottom: 2px solid var(--accent); }}
.s-meta {{ display: inline-flex; align-items: center; gap: 14px; flex: none; }}
.chip {{
  font-family: var(--font-mono); font-size: 12px; font-weight: 700; letter-spacing: .06em;
  padding: 3px 10px; border: 1px solid var(--border); background: var(--surface); color: var(--accent);
}}
.chip-illus {{ color: var(--illus); border-color: var(--illus); }}

.s-title {{
  font-family: var(--font-head); font-size: 42px; line-height: 1.18; font-weight: 700;
  margin: 20px 0 0; letter-spacing: -.015em; color: var(--ink); max-width: 1680px;
}}
.s-sub {{ font-size: 20px; line-height: 1.42; color: var(--muted); margin: 8px 0 0; }}
.s-body {{
  flex: 1 1 auto; min-height: 0; margin: 26px 0 18px;
  display: flex; flex-direction: column; justify-content: center; gap: 24px; overflow: hidden;
}}
.s-foot {{ flex: 0 0 auto; display: flex; flex-direction: column; gap: 10px; }}
.takeaway-bar {{
  background: var(--surface2); border-left: 4px solid var(--accent);
  padding: 13px 22px; display: flex; gap: 18px; align-items: baseline; font-size: 20px; line-height: 1.38;
}}
.tk-tag {{
  font-family: var(--font-mono); font-size: 13px; font-weight: 700; letter-spacing: .12em;
  color: var(--accent); padding-right: 16px; border-right: 1px solid var(--border); flex: 0 0 auto;
}}
.tk-text {{ font-weight: 600; color: var(--ink); }}
html[data-family="swiss-grid"] .tk-text {{ color: var(--accent-on); }}
.s-colophon {{
  display: flex; justify-content: space-between; font-size: 14px; color: var(--muted);
  font-family: var(--font-mono); border-top: 1px solid var(--border); padding-top: 10px;
}}

/* === 1. MONUMENTAL TOP-STRIP EXECUTIVE SUMMARY (v1.2) === */
.exec-v12 {{
  display: flex; flex-direction: column; justify-content: space-between; gap: 28px;
  flex: 1 1 auto; min-height: 0;
}}
.exec-top-strip {{
  display: grid; gap: 0; border-top: 2.5px solid var(--ink); border-bottom: 1.5px solid var(--ink);
  background: var(--surface); padding: 22px 0;
}}
.exec-strip-cell {{
  padding: 2px 34px; border-left: 1px solid var(--border); display: flex; flex-direction: column; gap: 6px;
}}
.exec-strip-cell:first-child {{ padding-left: 18px; border-left: 5px solid var(--accent); }}
.exec-kpi-lbl {{ font-family: var(--font-mono); font-size: 14px; font-weight: 700; letter-spacing: .08em; color: var(--muted); text-transform: uppercase; }}
.exec-kpi-val {{ font-family: var(--font-mono); font-size: 64px; font-weight: 700; line-height: 1.0; margin-top: 4px; color: var(--ink); }}
.exec-strip-cell.is-lead .exec-kpi-val {{ color: var(--accent); }}
.tone-positive .exec-kpi-val, .tone-positive .hero-kpi-val {{ color: var(--positive); }}
.tone-negative .exec-kpi-val, .tone-negative .hero-kpi-val {{ color: var(--negative); }}
.exec-kpi-delta {{ font-family: var(--font-mono); font-size: 14px; color: var(--muted); margin-top: 4px; }}
.exec-ledger-col {{ display: flex; flex-direction: column; justify-content: center; flex: 1 1 auto; }}

/* Table Bottom 3-Column Synthesis Strip */
.tbl-syn-grid {{
  display: grid; gap: 24px; padding-top: 20px; border-top: 1.5px solid var(--border);
}}
.tbl-syn-col {{
  background: var(--surface); border-top: 3px solid var(--ink); padding: 16px 22px;
  display: flex; flex-direction: column; gap: 6px;
}}
.tbl-syn-col.is-pos {{ border-top-color: var(--accent); }}
.tbl-syn-col.is-neg {{ border-top-color: var(--negative); }}
.tbl-syn-top {{ display: flex; justify-content: space-between; font-family: var(--font-mono); font-size: 12px; letter-spacing: .1em; color: var(--muted); }}
.tbl-syn-col.is-pos .tbl-syn-top strong {{ color: var(--accent); }}
.tbl-syn-col.is-neg .tbl-syn-top strong {{ color: var(--negative); }}
.tbl-syn-name {{ font-family: var(--font-head); font-size: 20px; font-weight: 700; color: var(--ink); }}
.tbl-syn-kv {{ font-family: var(--font-mono); font-size: 14px; color: var(--muted); }}

/* === 2. NUMBERED HAIRLINE LEDGER (Replaces Stretched Empty Cards) === */
.ldg-list {{ border-top: 2px solid var(--ink); display: flex; flex-direction: column; justify-content: space-evenly; flex: 1 1 auto; }}
.ldg-row {{
  display: grid; grid-template-columns: 68px minmax(0, 1fr) auto; gap: 24px;
  align-items: center; padding: 24px 8px; border-bottom: 1px solid var(--border);
}}
.ldg-idx {{ font-family: var(--font-mono); font-size: 32px; font-weight: 700; color: var(--accent); line-height: 1; font-variant-numeric: tabular-nums; }}
.ldg-head {{ display: flex; align-items: center; gap: 10px; margin-bottom: 8px; }}
.ldg-head h2 {{ font-family: var(--font-head); font-size: 26px; font-weight: 700; margin: 0; color: var(--ink); line-height: 1.24; }}
.b-ic {{ color: var(--accent); display: inline-flex; flex: none; }}
.ldg-detail {{ font-size: 20px; line-height: 1.5; color: var(--muted); margin: 0; max-width: 1080px; }}
.ldg-side {{ display: flex; flex-direction: column; align-items: flex-end; gap: 8px; }}
.ldg-metric {{ font-family: var(--font-mono); font-size: 36px; font-weight: 700; color: var(--accent); }}

/* === 3. MONUMENTAL KPI HERO WALL + HAIRLINE COLUMNS === */
.cols-1 {{ grid-template-columns: 1fr; }}
.cols-2 {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
.cols-3 {{ grid-template-columns: repeat(3, minmax(0, 1fr)); }}
.cols-4 {{ grid-template-columns: repeat(4, minmax(0, 1fr)); }}
.cols-5 {{ grid-template-columns: repeat(5, minmax(0, 1fr)); }}

.hero-kpi-wall {{ display: grid; gap: 36px; align-items: start; padding: 8px 0 18px; }}
.hero-kpi-cell {{ border-top: 2.5px solid var(--ink); padding-top: 18px; display: flex; flex-direction: column; }}
.hero-kpi-cell.is-lead {{ border-top-color: var(--accent); border-top-width: 3.5px; }}
.hero-kpi-top {{ display: flex; align-items: baseline; gap: 10px; margin-bottom: 14px; }}
.hero-kpi-idx {{ font-family: var(--font-mono); font-size: 14px; font-weight: 700; color: var(--accent); }}
.hero-kpi-lbl {{ font-size: 19px; font-weight: 600; color: var(--ink); }}
.hero-kpi-val {{ font-family: var(--font-mono); font-size: 80px; font-weight: 700; line-height: .96; color: var(--accent); margin: 4px 0 14px; }}
.hero-kpi-delta {{
  align-self: flex-start; font-family: var(--font-mono); font-size: 15px; font-weight: 600;
  padding: 4px 10px; background: var(--surface2); color: var(--ink); border-left: 3px solid var(--accent);
}}
.tone-positive .hero-kpi-delta {{ border-left-color: var(--positive); color: var(--positive); }}
.tone-negative .hero-kpi-delta {{ border-left-color: var(--negative); color: var(--negative); }}

.hcol-grid {{
  display: grid; gap: 0; border-top: 1.5px solid var(--border); padding-top: 24px;
  flex: 1 1 auto; align-items: start;
}}
.hcol-item {{ padding: 4px 30px; border-left: 1px solid var(--border); display: flex; flex-direction: column; gap: 10px; }}
.hcol-item:first-child {{ padding-left: 0; border-left: none; }}
.hcol-item:last-child {{ padding-right: 0; }}
.hcol-top {{ display: flex; justify-content: space-between; align-items: center; }}
.hcol-idx {{ font-family: var(--font-mono); font-size: 15px; font-weight: 700; color: var(--accent); letter-spacing: .1em; }}
.hcol-metric {{ font-family: var(--font-mono); font-size: 40px; font-weight: 700; color: var(--accent); line-height: 1.05; }}
.hcol-head {{ display: flex; align-items: center; gap: 9px; }}
.hcol-head h2 {{ font-family: var(--font-head); font-size: 24px; font-weight: 700; margin: 0; line-height: 1.25; color: var(--ink); }}
.hcol-detail {{ font-size: 19px; line-height: 1.52; color: var(--muted); margin: 0; }}

/* === 4. FRAMELESS SPLIT CHART & FIGURE EXPLAINER === */
.split-chart {{ display: grid; grid-template-columns: 1.56fr 1fr; gap: 44px; flex: 1 1 auto; min-height: 0; align-items: center; }}
.split-fig {{ display: grid; grid-template-columns: 1.05fr 0.95fr; gap: 48px; flex: 1 1 auto; min-height: 0; align-items: stretch; }}
.chart-stage {{
  background: transparent; padding: 4px 8px 4px 0;
  height: 100%; display: flex; align-items: center; justify-content: center; overflow: hidden;
}}
.chart-stage svg {{ width: 100%; height: auto; max-height: 100%; display: block; }}
.chart-full {{ width: 100%; }}
.chart-anno-col {{
  border-left: 1px solid var(--border); padding-left: 36px; height: 100%;
  display: flex; flex-direction: column; justify-content: center;
}}
.anno-list {{ display: flex; flex-direction: column; gap: 22px; }}
.anno-item {{ padding-bottom: 20px; border-bottom: 1px solid var(--border); }}
.anno-item:last-child {{ border-bottom: none; padding-bottom: 0; }}
.anno-top {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px; }}
.anno-idx {{ font-family: var(--font-mono); font-size: 14px; font-weight: 700; color: var(--muted); letter-spacing: .12em; }}
.anno-metric {{ font-family: var(--font-mono); font-size: 38px; font-weight: 700; color: var(--accent); line-height: 1.05; margin-bottom: 6px; }}
.anno-head {{ font-family: var(--font-head); font-size: 23px; font-weight: 700; margin: 0 0 6px; color: var(--ink); }}
.anno-detail {{ font-size: 18px; line-height: 1.48; color: var(--muted); margin: 0; }}

.fig-frame {{
  margin: 0; background: var(--surface); border-top: 3px solid var(--accent);
  box-shadow: inset 0 0 0 1px var(--border); display: flex; flex-direction: column; min-height: 0; overflow: hidden;
}}
.fig-well {{ flex: 1 1 auto; min-height: 0; padding: 18px; display: flex; align-items: center; justify-content: center; background: var(--surface2); overflow: hidden; }}
.fig-well img {{ width: 100%; height: 100%; display: block; }}
.fig-frame figcaption {{
  padding: 12px 20px; font-size: 16px; color: var(--muted); border-top: 1px solid var(--border);
  background: var(--surface); display: flex; gap: 12px; align-items: center;
}}
.fig-idx {{ font-family: var(--font-mono); font-weight: 700; font-size: 13px; color: var(--accent); letter-spacing: .1em; }}

/* === 5. PUBLICATION THREE-LINE TABLE + INLINE MICRO-BARS === */
.table-wrap {{ flex: 1 1 auto; display: flex; flex-direction: column; justify-content: center; overflow: hidden; }}
.data-table {{
  width: 100%; border-collapse: collapse; font-size: 21px; font-variant-numeric: tabular-nums lining-nums;
  border-top: 2.5px solid var(--ink); border-bottom: 2px solid var(--ink); background: var(--surface);
}}
.data-table thead th {{
  padding: 20px 22px; font-family: var(--font-mono); font-size: 15px; font-weight: 700;
  letter-spacing: .08em; text-transform: uppercase; color: var(--muted);
  border-bottom: 1.5px solid var(--ink); background: var(--surface2);
}}
.th-left, .td-name {{ text-align: left; }}
.th-num, .td-num {{ text-align: right; }}
.td-action {{ text-align: right; }}
.data-table tbody td {{ padding: 26px 22px; border-bottom: 1px solid var(--border); color: var(--ink); vertical-align: middle; }}
.data-table tbody tr:last-child td {{ border-bottom: none; }}
.row-idx {{ font-family: var(--font-mono); font-size: 14px; color: var(--muted); margin-right: 14px; }}
.data-table tbody tr.hl-row {{
  background: color-mix(in srgb, var(--accent) 8%, var(--surface));
  box-shadow: inset 5px 0 0 0 var(--accent);
}}
.data-table tbody tr.hl-row .td-name strong {{ color: var(--accent); }}
.data-table tbody tr.neg-row {{ background: color-mix(in srgb, var(--negative) 5%, var(--surface)); }}
.td-num {{ font-family: var(--font-mono); font-weight: 600; }}
.td-num.is-neg {{ color: var(--negative); font-weight: 700; }}
.td-bar-cell {{ display: inline-flex; flex-direction: column; align-items: flex-end; gap: 6px; min-width: 120px; }}
.micro-track {{ width: 112px; height: 5px; background: var(--surface2); display: block; overflow: hidden; }}
.micro-track i {{ display: block; height: 100%; background: var(--accent); }}
.hl-row .micro-track i {{ background: var(--accent); }}
.neg-row .micro-track i {{ background: var(--negative); }}
.tbl-pill {{
  display: inline-block; font-family: var(--font-mono); font-size: 15px; font-weight: 700;
  padding: 5px 14px; border: 1px solid var(--border);
}}
.pill-lead {{ background: var(--accent); color: var(--accent-on); border-color: var(--accent); }}
.pill-neg {{ color: var(--negative); border-color: var(--negative); background: color-mix(in srgb, var(--negative) 8%, transparent); }}
.pill-muted {{ color: var(--ink); background: var(--surface2); }}

/* === 6. BILATERAL CONTRAST LEDGER (Replaces Garish Red/Green Boxes) === */
.bilateral-grid {{
  display: grid; grid-template-columns: 1fr 68px 1fr; gap: 0;
  flex: 1 1 auto; min-height: 0; align-items: stretch;
}}
.bi-col {{ padding: 28px 36px; display: flex; flex-direction: column; }}
.bi-before {{
  background: var(--surface2); border-top: 2.5px solid var(--muted);
  color: var(--muted);
}}
.bi-after {{
  background: var(--surface); border-top: 4px solid var(--accent);
  box-shadow: inset 0 0 0 1px var(--border);
}}
.bi-tag {{ font-family: var(--font-mono); font-size: 13px; font-weight: 700; letter-spacing: .16em; margin-bottom: 10px; }}
.bi-before .bi-tag {{ color: var(--negative); }}
.bi-after .bi-tag {{ color: var(--accent); }}
.bi-title {{ font-family: var(--font-head); font-size: 28px; font-weight: 700; margin: 0 0 20px; color: var(--ink); }}
.bi-before .bi-title {{ color: var(--muted); }}
.bi-list {{ list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; justify-content: space-around; flex: 1; }}
.bi-item {{
  display: grid; grid-template-columns: 38px 24px 1fr; align-items: baseline;
  padding: 16px 0; border-bottom: 1px solid var(--border); font-size: 21px; line-height: 1.45;
}}
.bi-item:last-child {{ border-bottom: none; }}
.bi-item p {{ margin: 0; }}
.bi-before .bi-item p {{ color: var(--muted); }}
.bi-after .bi-item p {{ color: var(--ink); font-weight: 500; }}
.bi-idx {{ font-family: var(--font-mono); font-size: 14px; color: var(--muted); }}
.bi-after .bi-idx, .bi-after .bi-mark {{ color: var(--accent); font-weight: 700; }}
.bi-before .bi-mark {{ color: var(--negative); font-weight: 700; }}
.bi-divider {{
  position: relative; display: flex; flex-direction: column; align-items: center; justify-content: space-around;
  padding: 84px 0 24px;
}}
.bi-divider::before {{
  content: ""; position: absolute; top: 18px; bottom: 18px; left: 50%; width: 1px; background: var(--border);
}}
.bi-vs-pill {{
  position: absolute; top: 24px; z-index: 1; background: var(--ink); color: var(--bg);
  font-family: var(--font-mono); font-size: 13px; font-weight: 700; padding: 5px 10px; letter-spacing: .1em;
}}
.bi-vs-dot {{ position: relative; z-index: 1; width: 9px; height: 9px; background: var(--accent); border: 2px solid var(--bg); }}

/* === 7. CONNECTED HORIZONTAL MILESTONE ROADMAP === */
.roadmap-wrap {{ display: flex; flex-direction: column; justify-content: center; gap: 30px; flex: 1 1 auto; }}
.tl-spine {{ position: relative; display: grid; gap: 0; padding: 14px 0; }}
.tl-spine::before {{
  content: ""; position: absolute; left: 0; right: 0; top: 50%; height: 2px;
  background: var(--ink); transform: translateY(-50%); z-index: 0;
}}
.tl-node {{ position: relative; z-index: 1; padding-right: 24px; }}
.tl-dot-row {{ display: inline-flex; align-items: center; gap: 12px; background: var(--bg); padding-right: 14px; }}
.tl-dot {{ width: 14px; height: 14px; background: var(--accent); border: 3px solid var(--bg); box-shadow: 0 0 0 2px var(--accent); }}
.tl-badge {{
  font-family: var(--font-mono); font-size: 16px; font-weight: 700; letter-spacing: .06em;
  background: var(--accent); color: var(--accent-on); padding: 5px 14px; white-space: nowrap;
}}
.phase-grid {{
  display: grid; gap: 0; background: var(--surface); border-top: 2.5px solid var(--ink);
  border-bottom: 2px solid var(--ink); box-shadow: inset 0 0 0 1px var(--border); flex: 0 0 auto;
}}
.phase-col {{
  padding: 28px 32px 26px; border-left: 1px solid var(--border);
  display: flex; flex-direction: column;
}}
.phase-col:first-child {{ border-left: none; }}
.phase-top {{ display: flex; justify-content: space-between; align-items: baseline; margin-bottom: 12px; }}
.phase-num {{ font-family: var(--font-mono); font-size: 38px; font-weight: 700; line-height: 1; color: var(--accent); }}
.phase-idx {{ font-family: var(--font-mono); font-size: 12.5px; letter-spacing: .16em; color: var(--muted); }}
.phase-title {{ font-family: var(--font-head); font-size: 27px; font-weight: 700; margin: 0 0 12px; color: var(--ink); line-height: 1.24; }}
.phase-rule {{ width: 34px; height: 2px; background: var(--accent); margin-bottom: 14px; }}
.phase-detail {{ font-size: 19.5px; line-height: 1.56; color: var(--muted); margin: 0; flex: 1; }}
.phase-owner {{
  margin-top: 26px; padding-top: 14px; border-top: 1px dashed var(--border);
  display: flex; justify-content: space-between; align-items: baseline; font-size: 15px;
}}
.phase-owner span {{ font-family: var(--font-mono); font-size: 12px; letter-spacing: .12em; color: var(--muted); }}
.phase-owner strong {{ color: var(--accent); font-weight: 700; }}

/* === 8. STATEMENT / QUOTE SLIDE === */
.stmt-stage {{ display: flex; flex-direction: column; justify-content: center; gap: 28px; flex: 1; }}
.stmt-facts {{ display: flex; flex-direction: column; gap: 14px; font-size: 21px; color: var(--muted); }}
.stmt-dot {{ color: var(--accent); margin-right: 10px; }}
.stmt-rule {{ width: 72px; height: 3px; background: var(--accent); }}
.stmt-quote {{ font-family: var(--font-head); font-size: 56px; line-height: 1.22; font-weight: 700; margin: 0; color: var(--ink); max-width: 1560px; }}

/* Interactive HUD & Editor (hidden in print) */
#hud {{
  position: fixed; right: 18px; bottom: 16px; z-index: 50; display: flex; gap: 6px;
  background: rgba(15,23,42,.88); backdrop-filter: blur(8px); padding: 6px 10px;
  border-radius: 6px; border: 1px solid rgba(255,255,255,.15); font-family: var(--font-mono); font-size: 12px; color: #F8FAFC;
}}
#hud button {{
  background: transparent; color: #E2E8F0; border: 1px solid rgba(255,255,255,.18);
  border-radius: 4px; padding: 4px 9px; cursor: pointer; font: inherit;
}}
#hud button.on {{ background: var(--accent); color: var(--accent-on); border-color: transparent; font-weight: 700; }}
body.edit-mode .editable {{ outline: 1.5px dashed var(--accent); outline-offset: 4px; cursor: text; }}
body.comment-mode .slide.active {{ cursor: crosshair; }}
.comment-pin {{
  position: absolute; z-index: 40; background: var(--warning); color: #111; font-size: 14px; font-weight: 700;
  padding: 4px 10px; border-radius: 4px; box-shadow: 0 4px 12px rgba(0,0,0,.35); max-width: 280px;
}}
#overview {{
  position: fixed; inset: 0; z-index: 60; background: rgba(9,12,16,.95); padding: 28px;
  display: none; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 16px; overflow-y: auto;
}}
#overview.open {{ display: grid; }}
.ov-card {{ background: #181C23; color: #F8FAFC; border: 1px solid #334155; border-radius: 4px; padding: 14px; cursor: pointer; }}
.ov-card.cur {{ border-color: var(--accent); }}
#blackout {{ position: fixed; inset: 0; z-index: 70; background: #000; display: none; }}
#blackout.on {{ display: block; }}

/* Print / Selectable Vector PDF */
@page {{ size: 1920px 1080px; margin: 0; }}
@media print {{
  html, body {{ width: 1920px; height: auto; overflow: visible; background: transparent; }}
  #viewport {{ position: static; display: block; }}
  #deck {{ width: 1920px; height: auto; transform: none !important; box-shadow: none; }}
  .slide {{
    position: relative !important; visibility: visible !important; opacity: 1 !important;
    pointer-events: auto !important; page-break-after: always; break-after: page;
  }}
  #hud, #overview, #blackout, .comment-pin {{ display: none !important; }}
}}
{curation_css()}
"""


def build_runtime_js(notes_payload: list[dict[str, Any]], deck_title: str) -> str:
    notes_json = json.dumps(notes_payload, ensure_ascii=True, allow_nan=False).replace("<", "\\u003c")
    title_json = json.dumps(deck_title, ensure_ascii=True, allow_nan=False).replace("<", "\\u003c")
    return f"""
const NOTES = {notes_json};
const DECK_TITLE = {title_json};
const slides = Array.from(document.querySelectorAll('#deck > .slide'));
const deckEl = document.getElementById('deck');
let cur = 0, editMode = false, commentMode = false;
const edits = new Map();
const comments = [];
const chan = ('BroadcastChannel' in window) ? new BroadcastChannel('yuan-ppt-sync') : null;

function fitStage() {{
  if (window.matchMedia('print').matches) return;
  const s = Math.min(window.innerWidth / 1920, window.innerHeight / 1080);
  deckEl.style.transform = `scale(${{s}})`;
}}
window.addEventListener('resize', fitStage);
fitStage();

function show(i, broadcast = true) {{
  cur = Math.max(0, Math.min(slides.length - 1, i));
  slides.forEach((el, idx) => el.classList.toggle('active', idx === cur));
  document.getElementById('hud-pos').textContent = `${{cur + 1}} / ${{slides.length}}`;
  if (broadcast && chan) chan.postMessage({{ type: 'slide', index: cur, slideId: slides[cur].dataset.slideId }});
}}
show(0, false);

/* === CLEAN-ROOM 4-FAMILY SUBSTRATE & BOTTOM-WAVE ENGINE (With Safe-Zone Text Attenuation) === */
function parseHexRgb(raw, fallback) {{
  const h = String(raw || '').trim().replace('#', '');
  if (h.length === 6) {{
    return [parseInt(h.slice(0, 2), 16), parseInt(h.slice(2, 4), 16), parseInt(h.slice(4, 6), 16)];
  }}
  return fallback;
}}

function collectSafeBoxes(canvas) {{
  const host = canvas.parentElement;
  if (!host) return [];
  const cRect = canvas.getBoundingClientRect();
  const cw = canvas.offsetWidth || 1920;
  const ch = canvas.offsetHeight || 1080;
  const sx = cw / Math.max(cRect.width, 1);
  const sy = ch / Math.max(cRect.height, 1);
  const sel = 'h1, h2, p, .cover-kpi-item, .cover-spark-wrap, .col-item, .sv-card-zone, .sv-stat-row, .sv-foot, .sc-foot, .hero-kpi-cell, .hcol-item, .takeaway-bar, .ks-row, .s-colophon span, .sr-foot';
  const boxes = [];
  host.querySelectorAll(sel).forEach(el => {{
    const r = el.getBoundingClientRect();
    if (r.width < 4 || r.height < 4) return;
    const x0 = (r.left - cRect.left) * sx;
    const y0 = (r.top - cRect.top) * sy;
    const x1 = x0 + r.width * sx;
    const y1 = y0 + r.height * sy;
    if (x1 > 0 && y1 > 0 && x0 < cw && y0 < ch) {{
      boxes.push([x0 - 20, y0 - 14, x1 + 20, y1 + 14]);
    }}
  }});
  return boxes;
}}

function safeAttenuation(px, py, boxes) {{
  let minFactor = 1.0;
  const feather = 42.0;
  for (let i = 0; i < boxes.length; i++) {{
    const b = boxes[i];
    const dx = px < b[0] ? (b[0] - px) : (px > b[2] ? (px - b[2]) : 0);
    const dy = py < b[1] ? (b[1] - py) : (py > b[3] ? (py - b[3]) : 0);
    if (dx === 0 && dy === 0) return 0.12;
    const d = Math.hypot(dx, dy);
    if (d < feather) {{
      const u = d / feather;
      const f = 0.12 + 0.88 * (0.5 - 0.5 * Math.cos(Math.PI * u));
      if (f < minFactor) minFactor = f;
    }}
  }}
  return minFactor;
}}

function drawSubstrateCanvas(canvas, family, accentRgb, inkRgb) {{
  const w = canvas.offsetWidth || 1920;
  const h = canvas.offsetHeight || 1080;
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext('2d');
  if (!ctx) return;
  ctx.clearRect(0, 0, w, h);

  const mode = canvas.dataset.mode || 'full';
  const surface = canvas.dataset.surface || 'cover';
  const seed = (parseFloat(canvas.dataset.seed) || 1) * 0.73;
  const boxes = canvas.dataset.safeMask === 'true' ? collectSafeBoxes(canvas) : [];
  const rgb = surface === 'light' ? accentRgb : (surface === 'obsidian' ? [147, 197, 253] : [255, 255, 255]);
  const t = 7.6 + seed;

  if (family === 'swiss-grid') {{
    const cell = mode === 'horizon' ? 15 : 16;
    const cols = Math.ceil(w / cell);
    const rows = Math.ceil(h / cell);
    for (let r = 0; r < rows; r++) {{
      const py = r * cell + cell * 0.5;
      const ny = py / h;
      const horizonEnv = mode === 'horizon'
        ? Math.pow(ny, 1.55)
        : (0.28 + 0.72 * Math.pow(Math.max(0, (ny - 0.12) / 0.88), 1.35));
      for (let c = 0; c < cols; c++) {{
        const px = c * cell + cell * 0.5;
        const nx = px / w;
        const w1 = Math.sin(nx * 6.8 + ny * 3.4 - t * 0.65);
        const w2 = Math.cos(nx * 3.9 - ny * 6.1 + t * 0.42);
        const w3 = Math.sin((nx + ny) * 9.2 - t * 0.35);
        const crest = Math.sin(nx * 5.4 - seed * 1.3) * 0.28 + 0.72;
        let val = ((w1 * 0.42 + w2 * 0.36 + w3 * 0.22) * 0.5 + 0.5) * (0.45 + 0.55 * horizonEnv * crest);
        if (ny > 0.68 && mode !== 'horizon') val += (ny - 0.68) * 0.62 * crest;
        if (mode === 'horizon') val *= Math.pow(ny, 0.95);
        const safe = safeAttenuation(px, py, boxes);
        const eff = val * (0.32 + 0.68 * safe);
        if (eff < 0.22) continue;

        const baseA = mode === 'horizon' ? 0.26 : (surface === 'obsidian' ? 0.30 : 0.36);
        const alpha = Math.min(0.40, Math.max(0.025, eff * baseA * safe));
        ctx.fillStyle = `rgba(${{rgb[0]}},${{rgb[1]}},${{rgb[2]}},${{alpha.toFixed(3)}})`;
        ctx.strokeStyle = ctx.fillStyle;
        ctx.lineWidth = 1.15;

        if (eff < 0.36 || safe < 0.28) {{
          ctx.fillRect(px - 1, py - 1, 2, 2);
        }} else if (eff < 0.50) {{
          ctx.fillRect(px - 3, py - 0.7, 6, 1.4);
        }} else if (eff < 0.64) {{
          ctx.fillRect(px - 3.5, py - 0.65, 7, 1.3);
          ctx.fillRect(px - 0.65, py - 3.5, 1.3, 7);
        }} else if (eff < 0.78) {{
          ctx.strokeRect(px - 3, py - 3, 6, 6);
        }} else {{
          ctx.fillRect(px - 3.2, py - 3.2, 6.4, 6.4);
        }}
      }}
    }}
    // Sweeping topographic bottom contour lines for tactile Swiss poster horizon
    const lineCount = mode === 'horizon' ? 5 : 7;
    for (let li = 0; li < lineCount; li++) {{
      const baseY = mode === 'horizon' ? h * (0.28 + li * 0.14) : h * (0.64 + li * 0.052);
      ctx.beginPath();
      for (let x = 0; x <= w; x += 12) {{
        const nx = x / w;
        const y = baseY + Math.sin(nx * 5.6 + li * 0.55 + seed) * 22 + Math.cos(nx * 11.2 - seed) * 8;
        if (x === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      }}
      const lAlpha = mode === 'horizon' ? (0.06 + li * 0.022) : (0.07 + li * 0.024);
      ctx.strokeStyle = `rgba(${{rgb[0]}},${{rgb[1]}},${{rgb[2]}},${{lAlpha.toFixed(3)}})`;
      ctx.lineWidth = 1.1;
      ctx.stroke();
    }}
    return;
  }}

  if (family === 'architectural-blueprint') {{
    // Precision Vernier Bottom Ruler + 30-deg Isometric Wireframe Projection Horizon
    const baseY = h - 14;
    const step = 12;
    for (let x = 36; x <= w - 36; x += step) {{
      const idxT = Math.round((x - 36) / step);
      const isMajor = idxT % 10 === 0;
      const isMid = idxT % 5 === 0;
      const th = isMajor ? 14 : (isMid ? 9 : 5);
      const safe = safeAttenuation(x, baseY - th * 0.5, boxes);
      const al = (isMajor ? 0.34 : (isMid ? 0.22 : 0.14)) * safe;
      ctx.strokeStyle = `rgba(${{rgb[0]}},${{rgb[1]}},${{rgb[2]}},${{al.toFixed(3)}})`;
      ctx.lineWidth = isMajor ? 1.3 : 0.9;
      ctx.beginPath();
      ctx.moveTo(x, baseY);
      ctx.lineTo(x, baseY - th);
      ctx.stroke();
    }}
    ctx.strokeStyle = `rgba(${{rgb[0]}},${{rgb[1]}},${{rgb[2]}},0.22)`;
    ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(36, baseY); ctx.lineTo(w - 36, baseY); ctx.stroke();

    // Subtle isometric wireframe facets along bottom horizon
    const cellW = 72, cellH = 38;
    const yStart = mode === 'horizon' ? h * 0.18 : h * 0.62;
    for (let gy = yStart; gy < h - 20; gy += cellH) {{
      const vFrac = Math.max(0, (gy - yStart) / Math.max(1, h - yStart));
      for (let gx = 40; gx < w - 40; gx += cellW) {{
        const nx = gx / w;
        const crest = Math.sin(nx * 5.2 + seed) * 0.35 + 0.65;
        const safe = safeAttenuation(gx + cellW * 0.5, gy, boxes);
        const a = Math.min(0.24, vFrac * crest * (mode === 'horizon' ? 0.24 : 0.28) * safe);
        if (a < 0.025) continue;
        ctx.strokeStyle = `rgba(${{rgb[0]}},${{rgb[1]}},${{rgb[2]}},${{a.toFixed(3)}})`;
        ctx.lineWidth = 0.85;
        ctx.beginPath();
        ctx.moveTo(gx, gy);
        ctx.lineTo(gx + cellW * 0.5, gy - cellH * 0.42);
        ctx.lineTo(gx + cellW, gy);
        ctx.lineTo(gx + cellW * 0.5, gy + cellH * 0.42);
        ctx.closePath();
        ctx.stroke();
      }}
    }}
    return;
  }}

  if (family === 'zen-washi') {{
    // Layered Song-Dynasty Ink-Wash Mountain Ridges (水墨叠嶂)
    const layers = mode === 'horizon' ? 4 : 6;
    for (let li = 0; li < layers; li++) {{
      const frac = li / Math.max(layers - 1, 1);
      const baseLine = mode === 'horizon' ? h * (0.34 + frac * 0.48) : h * (0.58 + frac * 0.32);
      const amp = (mode === 'horizon' ? 30 : 46) * (1.15 - frac * 0.45);
      ctx.beginPath();
      ctx.moveTo(0, h);
      for (let x = 0; x <= w; x += 14) {{
        const nx = x / w;
        const ridge =
          Math.sin(nx * (3.1 + li * 0.6) + seed + li * 1.4) * amp +
          Math.cos(nx * (6.8 + li * 0.9) - li * 0.8) * (amp * 0.34) +
          Math.sin(nx * 13.5 + seed * 2.0) * (amp * 0.11);
        const y = baseLine + ridge;
        ctx.lineTo(x, y);
      }}
      ctx.lineTo(w, h);
      ctx.closePath();
      const fillA = (mode === 'horizon' ? 0.032 : 0.048) * (0.55 + 0.65 * frac);
      ctx.fillStyle = `rgba(${{rgb[0]}},${{rgb[1]}},${{rgb[2]}},${{fillA.toFixed(3)}})`;
      ctx.fill();

      ctx.beginPath();
      for (let x = 0; x <= w; x += 14) {{
        const nx = x / w;
        const ridge =
          Math.sin(nx * (3.1 + li * 0.6) + seed + li * 1.4) * amp +
          Math.cos(nx * (6.8 + li * 0.9) - li * 0.8) * (amp * 0.34) +
          Math.sin(nx * 13.5 + seed * 2.0) * (amp * 0.11);
        const y = baseLine + ridge;
        if (x === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      }}
      const strokeA = (mode === 'horizon' ? 0.11 : 0.15) * (0.4 + 0.6 * frac);
      ctx.strokeStyle = `rgba(${{rgb[0]}},${{rgb[1]}},${{rgb[2]}},${{strokeA.toFixed(3)}})`;
      ctx.lineWidth = 0.95;
      ctx.stroke();
    }}
    return;
  }}

  if (family === 'startup-neo') {{
    // Modern Radial Halftone Dot-Wave Mesh (渐变微点波阵)
    const step = 18;
    const cols = Math.ceil(w / step);
    const rows = Math.ceil(h / step);
    for (let r = 0; r < rows; r++) {{
      const py = r * step + step * 0.5;
      const ny = py / h;
      const vEnv = mode === 'horizon' ? Math.pow(ny, 1.4) : Math.pow(Math.max(0, (ny - 0.18) / 0.82), 1.35);
      if (vEnv < 0.04) continue;
      for (let c = 0; c < cols; c++) {{
        const px = c * step + step * 0.5;
        const nx = px / w;
        const wave = 0.5 + 0.5 * Math.sin(nx * 5.8 - ny * 4.2 + seed * 1.4) * Math.cos(nx * 3.1 + ny * 5.4 - t * 0.25);
        const bias = 0.35 + 0.65 * Math.pow(nx, 0.7);
        const safe = safeAttenuation(px, py, boxes);
        const intensity = vEnv * wave * bias * safe;
        if (intensity < 0.08) continue;
        const rad = 0.8 + Math.min(2.6, intensity * 3.4);
        const alpha = Math.min(0.32, intensity * (mode === 'horizon' ? 0.36 : 0.42));
        ctx.fillStyle = `rgba(${{rgb[0]}},${{rgb[1]}},${{rgb[2]}},${{alpha.toFixed(3)}})`;
        ctx.beginPath();
        ctx.arc(px, py, rad, 0, Math.PI * 2);
        ctx.fill();
      }}
    }}
    return;
  }}

  // Gossamer Silk Ribbon Contours for Atelier-Luxury & Guilloche Horizon for Boardroom / Editorial / Dark-Instrument
  const isAtelier = family === 'atelier-luxury';
  const lines = isAtelier ? (mode === 'horizon' ? 5 : 9) : (mode === 'horizon' ? 8 : 14);
  for (let li = 0; li < lines; li++) {{
    const frac = li / Math.max(lines - 1, 1);
    const y0 = mode === 'horizon' ? h * (0.24 + frac * 0.70) : h * (0.52 + frac * 0.45);
    ctx.beginPath();
    for (let x = 0; x <= w; x += 10) {{
      const nx = x / w;
      const wave = Math.sin(nx * 4.2 + frac * 2.1 + seed) * (isAtelier ? 34 : 28) + Math.cos(nx * 8.6 - frac * 1.5) * (isAtelier ? 12 : 11);
      const y = y0 + wave;
      if (x === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }}
    const baseA = isAtelier ? 0.065 : (mode === 'horizon' ? 0.14 : 0.18);
    const a = baseA * (0.4 + 0.6 * frac);
    ctx.strokeStyle = `rgba(${{rgb[0]}},${{rgb[1]}},${{rgb[2]}},${{a.toFixed(3)}})`;
    ctx.lineWidth = (family === 'editorial-print' || isAtelier) ? 0.85 : 1.15;
    ctx.stroke();
  }}
}}

function renderAllSubstrates() {{
  const rootStyle = getComputedStyle(document.documentElement);
  const family = document.documentElement.dataset.family || 'boardroom-editorial';
  const accentRgb = parseHexRgb(rootStyle.getPropertyValue('--accent'), [0, 47, 167]);
  const inkRgb = parseHexRgb(rootStyle.getPropertyValue('--ink'), [15, 23, 42]);
  document.querySelectorAll('canvas.substrate-layer').forEach(cv => {{
    drawSubstrateCanvas(cv, family, accentRgb, inkRgb);
  }});
}}
renderAllSubstrates();
if (document.fonts && document.fonts.ready) {{
  document.fonts.ready.then(renderAllSubstrates);
}}

if (chan) {{
  chan.onmessage = (e) => {{
    if (e.data && e.data.type === 'slide') show(e.data.index, false);
    if (e.data && e.data.type === 'blackout') document.getElementById('blackout').classList.toggle('on', !!e.data.on);
  }};
}}

function toggleEdit() {{
  editMode = !editMode;
  if (editMode) commentMode = false;
  document.body.classList.toggle('edit-mode', editMode);
  document.body.classList.toggle('comment-mode', commentMode);
  document.getElementById('btn-edit').classList.toggle('on', editMode);
  document.getElementById('btn-cmt').classList.toggle('on', commentMode);
  document.querySelectorAll('.editable').forEach(el => {{
    el.contentEditable = editMode ? 'true' : 'false';
  }});
}}

document.addEventListener('input', (e) => {{
  const ed = e.target && e.target.closest ? e.target.closest('.editable') : null;
  if (!editMode || !ed) return;
  const slide = ed.closest('.slide');
  if (!slide) return;
  const sid = slide.dataset.slideId;
  const field = ed.dataset.field;
  edits.set(`${{sid}}::${{field}}`, {{ slide_id: sid, field, value: ed.innerText.trim() }});
  document.getElementById('btn-patch').textContent = `导出 Patch (${{edits.size + comments.length}})`;
}});

function toggleComment() {{
  commentMode = !commentMode;
  if (commentMode) editMode = false;
  document.body.classList.toggle('comment-mode', commentMode);
  document.body.classList.toggle('edit-mode', editMode);
  document.getElementById('btn-cmt').classList.toggle('on', commentMode);
  document.getElementById('btn-edit').classList.toggle('on', editMode);
}}

deckEl.addEventListener('click', (e) => {{
  if (!commentMode) return;
  const slide = slides[cur];
  const txt = prompt('添加 @slide-comment 批注（将写入 patch.json 回写 deck-ir.json）：');
  if (!txt || !txt.trim()) return;
  const rect = slide.getBoundingClientRect();
  const rx = Math.round(((e.clientX - rect.left) / rect.width) * 1920);
  const ry = Math.round(((e.clientY - rect.top) / rect.height) * 1080);
  const target = (e.target.dataset && e.target.dataset.field) ? e.target.dataset.field : `pos(${{rx}},${{ry}})`;
  const cid = `c-${{comments.length + 1}}`;
  comments.push({{ id: cid, slide_id: slide.dataset.slideId, target, text: txt.trim(), resolved: false }});
  const pin = document.createElement('div');
  pin.className = 'comment-pin';
  pin.style.left = Math.min(rx, 1600) + 'px';
  pin.style.top = Math.min(ry, 980) + 'px';
  pin.textContent = `@comment: ${{txt.trim()}}`;
  slide.appendChild(pin);
  document.getElementById('btn-patch').textContent = `导出 Patch (${{edits.size + comments.length}})`;
}});

function exportPatch() {{
  const payload = {{
    schema_version: '1.0',
    edits: Array.from(edits.values()),
    comments,
  }};
  const blob = new Blob([JSON.stringify(payload, null, 2) + '\\n'], {{ type: 'application/json' }});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'deck-patch.json';
  a.click();
}}

function toggleOverview() {{
  const ov = document.getElementById('overview');
  ov.classList.toggle('open');
  if (ov.classList.contains('open')) {{
    ov.replaceChildren(...NOTES.map((n, i) => {{
      const card = document.createElement('div');
      card.className = i === cur ? 'ov-card cur' : 'ov-card';
      card.addEventListener('click', () => {{ show(i); toggleOverview(); }});
      const label = document.createElement('div');
      label.style.cssText = 'font-family:monospace;font-size:12px;color:#94a3b8';
      label.textContent = String(i + 1).padStart(2, '0') + ' · ' + n.id;
      const title = document.createElement('div');
      title.style.cssText = 'margin-top:6px;font-weight:700;font-size:14px';
      title.textContent = n.title;
      card.append(label, title);
      return card;
    }}));
  }}
}}

function openPresenter() {{
  const w = window.open('', 'yuan-presenter', 'width=1120,height=720');
  if (!w) return;
  const pdoc = `<!doctype html><html><head><meta charset="utf-8"><title>Presenter</title>
  <style>body{{margin:0;padding:20px;background:#0f172a;color:#f8fafc;font-family:-apple-system,sans-serif;display:grid;grid-template-columns:1.2fr 1fr;gap:20px}}
  .box{{background:#1e293b;border:1px solid #334155;border-radius:8px;padding:18px}}h2{{margin:0 0 10px;font-size:18px}}
  ul{{line-height:1.7;font-size:16px}}button{{padding:8px 14px;border-radius:6px;border:none;background:#3b82f6;color:#fff;cursor:pointer;margin-right:8px}}
  .timer{{font-family:monospace;font-size:28px;font-weight:700;color:#38bdf8}}</style></head>
  <body><div class="box"><div style="display:flex;justify-content:space-between;align-items:center"><h2 id="pt"></h2><span class="timer" id="tm">00:00</span></div>
  <p id="pp" style="color:#94a3b8"></p><ul id="pl"></ul><p id="ptr" style="color:#fbbf24"></p>
  <div style="margin-top:16px"><button onclick="go(-1)">← 上一页</button><button onclick="go(1)">下一页 →</button><button onclick="blk()">黑屏 B</button></div></div>
  <div class="box"><h2>下一页预告</h2><p id="pn" style="font-size:20px;font-weight:700"></p></div>
  <script>
  const N = window.opener.yuanPresenterNotes; let idx = ${{cur}}, b = false, sec = 0;
  const c = new BroadcastChannel('yuan-ppt-sync');
  function render(){{
    const x = N[idx] || {{}}; const nx = N[idx+1];
    document.getElementById('pt').textContent = (idx+1)+'/'+N.length+' · '+x.title;
    document.getElementById('pp').textContent = x.purpose ? '目的：'+x.purpose : '';
    document.getElementById('pl').replaceChildren(...(x.talk_points || []).map(t => {{
      const li = document.createElement('li');
      li.textContent = t;
      return li;
    }}));
    document.getElementById('ptr').textContent = x.transition ? '转场：'+x.transition : '';
    document.getElementById('pn').textContent = nx ? ((idx+2)+'. '+nx.title) : '（已是最后一页）';
  }}
  function go(d){{ idx = Math.max(0, Math.min(N.length-1, idx+d)); render(); c.postMessage({{type:'slide', index:idx}}); }}
  function blk(){{ b = !b; c.postMessage({{type:'blackout', on:b}}); }}
  c.onmessage = e => {{ if(e.data && e.data.type==='slide'){{ idx=e.data.index; render(); }} }};
  setInterval(()=>{{ sec++; document.getElementById('tm').textContent=String(Math.floor(sec/60)).padStart(2,'0')+':'+String(sec%60).padStart(2,'0'); }}, 1000);
  render();
  <\\/script></body></html>`;
  window.yuanPresenterNotes = NOTES;
  w.document.open(); w.document.write(pdoc); w.document.close();
  w.document.title = 'Presenter · ' + DECK_TITLE;
}}

document.addEventListener('keydown', (e) => {{
  if (editMode && document.activeElement && document.activeElement.classList.contains('editable')) {{
    if (e.key === 'Escape') toggleEdit();
    return;
  }}
  if (e.key === 'ArrowRight' || e.key === 'PageDown' || e.key === ' ') {{ e.preventDefault(); show(cur + 1); }}
  else if (e.key === 'ArrowLeft' || e.key === 'PageUp') {{ e.preventDefault(); show(cur - 1); }}
  else if (e.key === 'o' || e.key === 'O' || e.key === 'Escape') toggleOverview();
  else if (e.key === 'p' || e.key === 'P') openPresenter();
  else if (e.key === 'e' || e.key === 'E') toggleEdit();
  else if (e.key === 'c' || e.key === 'C') toggleComment();
  else if (e.key === 'b' || e.key === 'B') document.getElementById('blackout').classList.toggle('on');
}});
"""


def compile_html(ir: dict[str, Any], out_path: Path, base_dir: Path) -> dict[str, Any]:
    require_clean_ir(ir)
    meta = ir.get("meta") or {}
    persona_id = meta.get("persona") or "executive-navy"
    persona = PERSONAS.get(persona_id, PERSONAS["executive-navy"])
    family = persona.get("layout_family") or "boardroom-editorial"
    sources = (ir.get("ledger") or {}).get("sources") or []
    source_map = {s["id"]: s for s in sources if "id" in s}

    slides = ir.get("slides") or []
    total = len(slides)
    sections = extract_deck_sections(slides) if family == "boardroom-editorial" else []
    slide_blocks = [
        render_slide_html(s, meta, persona_id, idx, total, source_map, base_dir, slides, sections)
        for idx, s in enumerate(slides, 1)
    ]

    notes_payload = []
    for s in slides:
        sn = s.get("speaker_notes") or {}
        notes_payload.append({
            "id": s.get("id", ""),
            "title": s.get("action_title", ""),
            "purpose": sn.get("purpose", ""),
            "talk_points": sn.get("talk_points") or [],
            "transition": sn.get("transition", ""),
            "minutes": sn.get("minutes", 1.5),
        })

    deck_title = str(meta.get("title") or "Presentation")
    chrome_mode = str(meta.get("chrome_mode") or persona.get("chrome_mode") or "consulting")
    doc = f"""<!doctype html>
<html lang="{esc(meta.get('language') or 'zh-CN')}" data-persona="{esc(persona_id)}" data-family="{esc(family)}" data-chrome="{esc(chrome_mode)}" data-density="{esc(meta.get('density') or 'reading-first')}">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>{esc(deck_title)}</title>
<style>
{build_css(persona)}
</style>
</head>
<body>
<div id="viewport">
  <div id="deck">
    {"".join(slide_blocks)}
  </div>
</div>
<div id="hud" aria-label="演示控制台">
  <span id="hud-pos">1 / {total}</span>
  <button onclick="show(cur-1)" title="上一页">←</button>
  <button onclick="show(cur+1)" title="下一页">→</button>
  <button onclick="toggleOverview()" title="总览 (O)">总览</button>
  <button onclick="openPresenter()" title="演讲者双屏 (P)">演讲屏</button>
  <button id="btn-edit" onclick="toggleEdit()" title="行内微调 (E)">微调 E</button>
  <button id="btn-cmt" onclick="toggleComment()" title="添加 @slide-comment 批注 (C)">批注 C</button>
  <button id="btn-patch" onclick="exportPatch()" title="导出 patch.json 回写源 IR">导出 Patch</button>
</div>
<div id="overview" aria-label="页面总览"></div>
<div id="blackout" onclick="this.classList.remove('on')"></div>
<script>
{build_runtime_js(notes_payload, deck_title)}
</script>
</body>
</html>
"""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(doc, encoding="utf-8")
    return {"ok": True, "output": str(out_path), "slides": total, "persona": persona_id, "family": family, "bytes": len(doc.encode("utf-8"))}


def main() -> None:
    parser = argparse.ArgumentParser(description="Track B Zero-Dependency Single-File HTML Compiler")
    parser.add_argument("--ir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    ir = json.loads(input_path(args.ir).read_text(encoding="utf-8"))
    rep = compile_html(ir, args.out, args.ir.resolve().parent)
    print(json.dumps(rep, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
