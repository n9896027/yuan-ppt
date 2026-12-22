#!/usr/bin/env python3
"""
render_charts.py — Consulting & Financial Publication-Grade Pure-Vector SVG Chart Engine.
Zero external dependencies (Python 3 standard library only).

Enforces FT Visual Vocabulary / Economist / McKinsey 4-Layer Chart Grammar:
  1. Action Title (bold causal/quantified conclusion)
  2. Subtitle (metric scope, currency/unit, period, sample size)
  3. De-cluttered vector canvas with direct data labels (no redundant box legends)
  4. Source & confidence methodology footnote

Supports 14 chart types (including diverging_bar as a tornado alias):
  - stacked_100_bar   (stacked share and cost breakdown)
  - combo_bar_line    (bars + secondary growth line + automatic CAGR arch badge)
  - waterfall         (opening/closing pillars + +/- variance bridge + dashed connectors)
  - marimekko         (2D variable-width market/profit-pool structure chart)
  - tornado           (sorted bidirectional sensitivity bars around Base Case)
  - football_field    (valuation range bars + midpoint diamond + target/spot line)
  - quadrant_biplot   (2x2 strategic matrix / Correspondence Analysis perceptual biplot)
  - sankey            (multi-stage proportional flow diagram with cubic Bezier ribbons)
  - slopegraph        (two-period rank/share shift chart)
  - small_multiples   (grid of mini trend panels highlighting each focal series vs ghosted peers)
  - heatmap_matrix    (2D sensitivity / scorecard table with auto-contrast & Base Case frame)
  - odi_opportunity   (JTBD Importance vs Satisfaction dumbbell gap chart + ODI score pill)
  - kpi_strip         (executive metric cards with YoY badge & vector sparkline)
"""
from __future__ import annotations

import argparse
import html
import json
import math
from pathlib import Path
from typing import Any

from prose_gate import input_path, require_clean_ir

SKILL_ROOT = Path(__file__).resolve().parent.parent
RAW_PERSONAS = json.loads((SKILL_ROOT / "assets" / "themes" / "personas.json").read_text(encoding="utf-8"))


def _hex_mix(c1: str, c2: str, t: float) -> str:
    h1, h2 = c1.lstrip("#"), c2.lstrip("#")
    r1, g1, b1 = int(h1[0:2], 16), int(h1[2:4], 16), int(h1[4:6], 16)
    r2, g2, b2 = int(h2[0:2], 16), int(h2[2:4], 16), int(h2[4:6], 16)
    return f"#{round(r1+(r2-r1)*t):02x}{round(g1+(g2-g1)*t):02x}{round(b1+(b2-b1)*t):02x}"


def _build_chart_themes() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for pid, p in RAW_PERSONAS.items():
        dark = bool(p.get("dark", False))
        is_swiss = p.get("layout_family") == "swiss-grid"
        out[pid] = {
            "name": p["name"],
            "is_swiss": is_swiss,
            "obsidian": p.get("obsidian", "#0B0F19"),
            "hero_bg": p["cover_bg"],
            "paper": p["surface"],
            "surface": p["surface2"] if dark else p["surface"],
            "surface_alt": p["surface2"],
            "ink": p["ink"],
            "ink_secondary": p["ink"] if dark else p["muted"],
            "ink_muted": p["muted"],
            "primary": p["accent"],
            "primary_soft": _hex_mix(p["surface"], p["accent"], 0.20 if dark else 0.10),
            "secondary": "#CBD5E1" if (is_swiss and not dark) else p["accent2"],
            "tertiary": p["accent"] if (is_swiss and not dark) else p["warning"],
            "positive": p["positive"],
            "negative": p["negative"],
            "negative_soft": _hex_mix(p["surface"], p["negative"], 0.20 if dark else 0.10),
            "warning": p["warning"],
            "border": p["border"],
            "rule_heavy": p["accent"] if dark else p["ink"],
            "grid_line": _hex_mix(p["surface"], p["border"], 0.65),
            "series": p["series"],
            "font_display": p["font_head_html"],
            "font_sans": p["font_body_html"],
            "font_mono": p["font_mono_html"],
        }
        # Also register dark-surface variant "<pid>:dark" for dual-surface shift/hero slides!
        c_bg = p["cover_bg"]
        c_ink = p["cover_ink"]
        c_mut = p["cover_muted"]
        c_acc = p.get("cover_accent") or p["accent"]
        out[f"{pid}:dark"] = {
            "name": p["name"] + " (Dark Beat)",
            "hero_bg": c_bg,
            "paper": c_bg,
            "surface": _hex_mix(c_bg, c_ink, 0.06),
            "surface_alt": _hex_mix(c_bg, c_ink, 0.11),
            "ink": c_ink,
            "ink_secondary": c_mut,
            "ink_muted": c_mut,
            "primary": c_acc,
            "primary_soft": _hex_mix(c_bg, c_acc, 0.22),
            "secondary": _hex_mix(c_mut, c_acc, 0.45),
            "tertiary": "#FBBF24",
            "positive": "#34D399",
            "negative": "#F87171",
            "negative_soft": _hex_mix(c_bg, "#F87171", 0.20),
            "warning": "#FBBF24",
            "border": _hex_mix(c_bg, c_mut, 0.28),
            "rule_heavy": c_acc,
            "grid_line": _hex_mix(c_bg, c_mut, 0.20),
            "series": [c_acc, "#60A5FA", "#34D399", "#F87171", "#C084FC", c_mut],
            "font_display": p["font_head_html"],
            "font_sans": p["font_body_html"],
            "font_mono": p["font_mono_html"],
        }
    return out


THEMES = _build_chart_themes()


def esc(text: Any) -> str:
    return html.escape(str(text), quote=True)


def text_units(s: str) -> float:
    """Approximate visual width in em units (CJK = 1.0, ASCII = 0.56)."""
    total = 0.0
    for ch in str(s):
        total += 1.0 if ord(ch) > 127 else 0.56
    return total


def wrap_lines(s: str, max_units: float) -> list[str]:
    s = str(s).strip()
    if not s or text_units(s) <= max_units:
        return [s]
    lines: list[str] = []
    buf = ""
    u = 0.0
    # Tokenize keeping English words together and CJK characters splittable
    tokens: list[str] = []
    word = ""
    for ch in s:
        if ord(ch) > 127 or ch in " ，。；：、/|（）()":
            if word:
                tokens.append(word)
                word = ""
            tokens.append(ch)
        else:
            word += ch
    if word:
        tokens.append(word)

    for tk in tokens:
        tu = text_units(tk)
        if buf and u + tu > max_units:
            lines.append(buf.strip())
            buf = tk.lstrip()
            u = text_units(buf)
        else:
            buf += tk
            u += tu
    if buf.strip():
        lines.append(buf.strip())
    return lines[:3]


def hex_to_rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def mix_hex(c1: str, c2: str, t: float) -> str:
    r1, g1, b1 = hex_to_rgb(c1)
    r2, g2, b2 = hex_to_rgb(c2)
    r = round(r1 + (r2 - r1) * t)
    g = round(g1 + (g2 - g1) * t)
    b = round(b1 + (b2 - b1) * t)
    return f"#{r:02x}{g:02x}{b:02x}"


def rel_luminance(h: str) -> float:
    channels = [x / 255 for x in hex_to_rgb(h)]
    r, g, b = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in channels]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def label_color(bg: str, preferred: str) -> str:
    light, dark = sorted([rel_luminance(bg), rel_luminance(preferred)], reverse=True)
    if (light + 0.05) / (dark + 0.05) >= 4.5:
        return preferred
    return "#000000" if rel_luminance(bg) >= 0.179 else "#FFFFFF"


def short_label(value: Any, units: float) -> str:
    """Keep the original label in an accessible SVG tooltip when space is tight."""
    text = str(value)
    if text_units(text) <= units:
        return esc(text)
    used = 1.0
    for i, char in enumerate(text):
        used += text_units(char)
        if used > units:
            return f"<title>{esc(text)}</title>{esc(text[:i])}…"
    return esc(text)


def padded_range(values: list[float]) -> tuple[float, float]:
    lo, hi = min(values), max(values)
    pad = (hi - lo or abs(lo) or 1.0) * 0.18
    return lo - pad, hi + pad


def chart_shell(spec: dict[str, Any], theme: dict[str, Any], inner_svg: str, width: int = 760, canvas_h: int = 320) -> str:
    compact = bool(spec.get("compact", False))
    frameless = bool(spec.get("frameless", False))
    t_fs = 15.0 if frameless else (14.2 if compact else 16.0)
    line_step = 20 if compact else 22
    title_lines = wrap_lines(spec.get("action_title", ""), max_units=(width - 32) / (t_fs + 0.5))
    subtitle = spec.get("subtitle", "")
    source = spec.get("source", "")
    confidence = spec.get("confidence", "")
    foot = (f"数据来源：{source}" if source else "") + (f" · 置信度：{confidence}" if confidence else "")

    pad_x = 6 if frameless else 16
    top_rule_y = 2
    title_start_y = 22 if frameless else (22 if compact else 26)
    title_h = len(title_lines) * line_step
    sub_y = title_start_y + title_h + 2
    canvas_top = sub_y + (16 if subtitle else 4)
    has_foot = bool(foot.strip())
    foot_y = canvas_top + canvas_h + (18 if has_foot else 4)
    total_h = foot_y + (8 if has_foot else 4)

    bg_rect = "" if frameless else f'<rect x="0" y="0" width="{width}" height="{total_h}" fill="{theme["surface"]}" rx="2"/>'
    top_line = (
        f'<rect x="{pad_x}" y="{top_rule_y}" width="36" height="3" fill="{theme["primary"]}"/>'
        f'<line x1="{pad_x + 36}" y1="{top_rule_y + 1.5}" x2="{width - pad_x}" y2="{top_rule_y + 1.5}" stroke="{theme["grid_line"]}" stroke-width="1"/>'
        if frameless
        else f'<line x1="{pad_x}" y1="{top_rule_y}" x2="{width - pad_x}" y2="{top_rule_y}" stroke="{theme["rule_heavy"]}" stroke-width="2"/>'
             f'<rect x="{pad_x}" y="{top_rule_y}" width="48" height="3.5" fill="{theme["primary"]}"/>'
    )

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {total_h}" width="100%" role="img" aria-label="{esc(spec.get("action_title", "chart"))}">',
        f'<style>'
        f'.ct-font {{ font-family: {theme["font_sans"]}; font-variant-numeric: tabular-nums; }}'
        f'.ct-mono {{ font-family: {theme["font_mono"]}; font-variant-numeric: tabular-nums; }}'
        f'</style>',
        bg_rect,
        top_line,
    ]
    for idx, line in enumerate(title_lines):
        parts.append(
            f'<text x="{pad_x}" y="{title_start_y + idx * line_step}" class="ct-font" font-size="{t_fs}" font-weight="700" fill="{theme["ink"]}">{esc(line)}</text>'
        )
    if subtitle:
        parts.append(
            f'<text x="{pad_x}" y="{sub_y}" class="ct-font" font-size="{11.0 if frameless else (10.5 if compact else 11.5)}" fill="{theme["ink_muted"]}">{esc(subtitle)}</text>'
        )
    parts.append(f'<g transform="translate({pad_x}, {canvas_top})">{inner_svg}</g>')
    if has_foot:
        parts.append(f'<line x1="{pad_x}" y1="{foot_y - 13}" x2="{width - pad_x}" y2="{foot_y - 13}" stroke="{theme["grid_line"]}" stroke-width="1"/>')
        parts.append(
            f'<text x="{pad_x}" y="{foot_y}" class="ct-mono" font-size="9.5" fill="{theme["ink_muted"]}">{esc(foot)}</text>'
        )
    parts.append("</svg>")
    return "".join(parts)


def number(value: Any) -> float:
    try:
        result = float(value)
    except (OverflowError, TypeError, ValueError):
        raise ValueError("invalid chart number") from None
    if not math.isfinite(result) or abs(result) > 1e300:
        raise ValueError("chart number outside finite rendering range")
    return result


def fmt_num(v: float, decimals: int = 1, suffix: str = "") -> str:
    suffix = esc(suffix)
    if not 0 <= decimals <= 12:
        raise ValueError("chart decimals must be between 0 and 12")
    if abs(v) >= 1e8 or 0 < abs(v) < 1e-5:
        return f"{v:.3g}{suffix}"
    if abs(v - round(v)) < 1e-6 and decimals == 0:
        return f"{int(round(v)):,}{suffix}"
    s = f"{v:,.{decimals}f}".rstrip("0").rstrip(".") if decimals > 0 else f"{int(round(v)):,}"
    return f"{s}{suffix}"


def nice_step(raw_step: float) -> float:
    """Heckbert nice-number step rounding onto {1, 1.25, 1.5, 2, 2.5, 3, 4, 5, 7.5, 10} * 10^k to prevent 2x headroom jumps."""
    if raw_step <= 0:
        return 1.0
    exp = math.floor(math.log10(raw_step))
    base = 10.0 ** max(exp, -307)
    frac = raw_step / base
    for cand in (1.0, 1.25, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0, 7.5, 10.0):
        if frac <= cand + 1e-9:
            return cand * base
    return 10.0 * base


def nice_axis_ticks(v_min: float, v_max: float, target_intervals: int = 4) -> tuple[float, float, list[float]]:
    """Compute human-friendly round axis bounds and tick marks covering [v_min, v_max]."""
    v_min, v_max = min(v_min, 0.0), max(v_max, 0.0)
    if v_max - v_min < 1e-300:
        v_max = v_min + 1.0
    step = nice_step((v_max - v_min) / max(1, target_intervals))
    n_min = math.floor(v_min / step + 1e-9) * step if v_min < 0 else 0.0
    n_max = math.ceil(v_max / step - 1e-9) * step
    # Keep tick count reasonable (4..6 intervals)
    if (n_max - n_min) / step > 6.1:
        step = nice_step((v_max - v_min) / 4.0 * 1.25)
        n_min = math.floor(v_min / step + 1e-9) * step if v_min < 0 else 0.0
        n_max = math.ceil(v_max / step - 1e-9) * step
    count = int(round((n_max - n_min) / step))
    ticks = [n_min + i * step for i in range(count + 1)]
    return n_min, n_max, ticks


def render_combo_bar_line(spec: dict[str, Any], theme: dict[str, Any]) -> str:
    frameless = bool(spec.get("frameless", False))
    w, h = 720, (362 if frameless else 316)
    cats = spec["categories"]
    bars = [number(x) for x in spec["bar_values"]]
    line_vals = [number(x) if x is not None else None for x in spec.get("line_values", [])]
    if not cats or len(cats) != len(bars) or (line_vals and len(line_vals) != len(cats)):
        raise ValueError("combo chart requires aligned, nonempty categories and values")
    highlight_from = int(spec.get("highlight_from_index", len(cats) - 2))
    highlight_only = spec.get("highlight_bar_index")
    highlight_tag = str(spec.get("highlight_label") or "")
    decimals = int(spec.get("decimals", 1))
    line_suffix = spec.get("line_suffix", "%")

    has_line = any(v is not None for v in line_vals)
    has_cagr = bool(spec.get("cagr_badge"))
    line_lbl_txt = str(spec.get("line_label", ""))
    extra_r = int(text_units(line_lbl_txt) * 10.2 + 22) if line_lbl_txt else 28
    pad_l = 68 if any(abs(v) >= 1e8 for v in bars) else 52
    pad_r = min(200, max(56, extra_r)) if has_line else 24
    pad_t = 54 if (has_line and has_cagr) else (44 if (has_line or has_cagr) else 28)
    pad_b = 36
    pw, ph = w - pad_l - pad_r, h - pad_t - pad_b

    # Reserve a distinct upper band for the directly labelled line.
    if has_line:
        pad_t += 64
        ph -= 64
    bounds = [0.0, *bars]
    threshold = spec.get("threshold_line")
    if isinstance(threshold, dict) and threshold.get("value") is not None:
        bounds.append(number(threshold["value"]))
    lo, hi = min(bounds), max(bounds)
    min_b, max_b, y_ticks = nice_axis_ticks(lo * 1.15, hi * 1.15)

    def bar_y(v: float) -> float:
        return pad_t + ph * (max_b - v) / (max_b - min_b)

    tick_dec = 2 if len(y_ticks) > 1 and not (y_ticks[1] - y_ticks[0]).is_integer() else 0

    elems: list[str] = []
    for ti, gv in enumerate(y_ticks):
        gy = bar_y(gv)
        elems.append(f'<line x1="{pad_l}" y1="{gy:.1f}" x2="{pad_l + pw}" y2="{gy:.1f}" stroke="{theme["grid_line"]}" stroke-width="1" stroke-dasharray="{"0" if ti == 0 else "3 3"}"/>')
        elems.append(f'<text x="{pad_l - 8}" y="{gy + 4:.1f}" text-anchor="end" class="ct-mono" font-size="10.5" fill="{theme["ink_muted"]}">{fmt_num(gv, tick_dec)}</text>')
    step = pw / len(cats)
    bw = min(44.0, step * 0.52)
    centers: list[float] = []
    bar_tops: list[float] = []

    for idx, (cat, val) in enumerate(zip(cats, bars)):
        cx = pad_l + step * (idx + 0.5)
        centers.append(cx)
        bh = abs(bar_y(val) - bar_y(0))
        by = min(bar_y(val), bar_y(0))
        bar_tops.append(by)
        if highlight_only is not None:
            is_hi = idx == int(highlight_only)
            fill = theme["primary"] if is_hi else _hex_mix(theme["surface_alt"], theme["secondary"], 0.35)
            opacity = "1" if is_hi else "0.72"
        elif theme.get("is_swiss"):
            if idx == len(cats) - 1:
                fill = theme["primary"]
            elif idx >= highlight_from:
                fill = theme.get("obsidian", "#0B0F19")
            else:
                fill = theme["secondary"]
            opacity = "1"
        else:
            fill = theme["primary"] if idx >= highlight_from else theme["secondary"]
            opacity = "0.88" if str(cat).endswith("E") else "1"
        rx_bar = "0" if theme.get("is_swiss") else "2"
        elems.append(f'<rect x="{cx - bw / 2:.1f}" y="{by:.1f}" width="{bw:.1f}" height="{bh:.1f}" fill="{fill}" fill-opacity="{opacity}" rx="{rx_bar}"/>')
        if highlight_only is not None and idx == int(highlight_only) and highlight_tag:
            elems.append(f'<text x="{cx:.1f}" y="{by - 18:.1f}" text-anchor="middle" class="ct-font" font-size="10.2" font-weight="700" fill="{theme["primary"]}">{esc(highlight_tag)}</text>')
        if not spec.get("hide_bar_values"):
            elems.append(f'<text x="{cx:.1f}" y="{bar_y(val) + (12 if val < 0 else -6):.1f}" text-anchor="middle" class="ct-mono" font-size="10.5" font-weight="600" fill="{theme["ink"]}">{fmt_num(val, decimals)}</text>')
        elems.append(f'<text x="{cx:.1f}" y="{pad_t + ph + 26:.1f}" text-anchor="middle" class="ct-mono" font-size="10.5" fill="{theme["ink_secondary"]}">{short_label(cat, step / 12)}</text>')

    thresh = spec.get("threshold_line")
    if isinstance(thresh, dict) and thresh.get("value") is not None:
        tv = number(thresh["value"])
        ty = bar_y(tv)
        tlbl = str(thresh.get("label") or "")
        elems.append(f'<line x1="{pad_l - 6}" y1="{ty:.1f}" x2="{pad_l + pw + 6}" y2="{ty:.1f}" stroke="{theme["primary"]}" stroke-width="1.6" stroke-dasharray="5 3"/>')
        if tlbl:
            elems.append(f'<text x="{pad_l + pw + 8}" y="{ty + 3.8:.1f}" text-anchor="start" class="ct-font" font-size="10.2" font-weight="700" fill="{theme["primary"]}">{esc(tlbl)}</text>')

    highest_bar_label_y = min(bar_tops) - 18.0 if bar_tops else (pad_t + ph * 0.4)
    line_top_y = pad_t + 10.0

    valid_line = [(i, v) for i, v in enumerate(line_vals) if v is not None]
    if valid_line:
        l_min = min(v for _, v in valid_line)
        l_max = max(v for _, v in valid_line)
        span = l_max - l_min or 1.0
        # Keep growth line band strictly above all bar value labels AND strictly below CAGR badge arch
        safe_ceiling = 40.0 if has_cagr else 22.0
        safe_floor = min(pad_t + ph * 0.30, highest_bar_label_y - 12.0)
        safe_floor = min(pad_t - 28, max(safe_floor, safe_ceiling + 26))
        band_height = max(22.0, min(ph * 0.22, safe_floor - safe_ceiling))
        band_bottom = safe_ceiling + band_height
        pts = []
        for i, v in valid_line:
            lx = centers[i]
            norm = (v - l_min) / span if l_max > l_min else 0.5
            ly = band_bottom - norm * band_height
            # Per-column local repulsion if a specific tall bar approaches ly
            local_limit = bar_tops[i] - 24.0
            if ly > local_limit:
                ly = local_limit
            pts.append((lx, ly, v))
        line_top_y = min(ly - 16.0 for _, ly, _ in pts)
        poly = " ".join(f"{lx:.1f},{ly:.1f}" for lx, ly, _ in pts)
        elems.append(f'<polyline points="{poly}" fill="none" stroke="{theme["tertiary"]}" stroke-width="2.4"/>')
        for lx, ly, v in pts:
            elems.append(f'<circle cx="{lx:.1f}" cy="{ly:.1f}" r="3.6" fill="{theme["surface"]}" stroke="{theme["tertiary"]}" stroke-width="2.2"/>')
            elems.append(f'<text x="{lx:.1f}" y="{ly - 8:.1f}" text-anchor="middle" class="ct-mono" font-size="9.6" font-weight="600" fill="{theme["tertiary"]}">{fmt_num(v, 1, line_suffix)}</text>')
        if line_lbl_txt:
            lx_last, ly_last, _ = pts[-1]
            elems.append(f'<text x="{lx_last + 9:.1f}" y="{ly_last + 3.5:.1f}" class="ct-font" font-size="9.8" font-weight="600" fill="{theme["tertiary"]}">{short_label(line_lbl_txt, 16)}</text>')

    cagr_text = spec.get("cagr_badge")
    if cagr_text and len(centers) >= 2:
        x1, x2 = centers[0], centers[-1]
        arch_y = 13
        y_start = min(bar_tops[0] - 22, line_top_y - 2 if has_line else pad_t + 14)
        y_end = min(bar_tops[-1] - 22, line_top_y - 2 if has_line else pad_t - 4)
        y_start = max(arch_y + 6, y_start)
        y_end = max(arch_y + 6, y_end)
        elems.append(f'<path d="M {x1:.1f},{y_start:.1f} L {x1:.1f},{arch_y} L {x2:.1f},{arch_y} L {x2:.1f},{y_end:.1f}" fill="none" stroke="{theme["ink_secondary"]}" stroke-width="1.2" stroke-dasharray="3 3"/>')
        mid_x = (x1 + x2) / 2
        bw_pill = max(116, text_units(cagr_text) * 11 + 22)
        elems.append(f'<rect x="{mid_x - bw_pill / 2:.1f}" y="{arch_y - 11}" width="{bw_pill:.1f}" height="21" rx="10.5" fill="{theme["primary_soft"]}" stroke="{theme["primary"]}" stroke-width="1.2"/>')
        elems.append(f'<text x="{mid_x:.1f}" y="{arch_y + 3.5:.1f}" text-anchor="middle" class="ct-mono" font-size="10.5" font-weight="700" fill="{theme["primary"]}">{esc(cagr_text)}</text>')

    elems.append(f'<line x1="{pad_l}" y1="{pad_t + ph}" x2="{pad_l + pw}" y2="{pad_t + ph}" stroke="{theme["rule_heavy"]}" stroke-width="1.2"/>')
    return chart_shell(spec, theme, "".join(elems), width=760, canvas_h=h)


def render_waterfall(spec: dict[str, Any], theme: dict[str, Any]) -> str:
    frameless = bool(spec.get("frameless", False))
    w, h = 720, (352 if frameless else 290)
    steps = spec["steps"]  # [{"label": "...", "value": 100, "kind": "total"|"delta"}]
    decimals = int(spec.get("decimals", 1))
    pad_l, pad_r, pad_t, pad_b = 50, 20, 28, 44
    pw, ph = w - pad_l - pad_r, h - pad_t - pad_b

    running = 0.0
    computed = []
    peaks = [0.0]
    for st in steps:
        kind = st.get("kind", "delta")
        v = number(st["value"])
        if kind == "total":
            low, high = 0.0, v
            running = v
        else:
            low, high = running, running + v
            running = high
        peaks.extend([low, high])
        computed.append((st["label"], v, kind, low, high))

    raw_min = min(0.0, min(peaks) * 1.10)
    raw_max = max(peaks) * 1.12
    y_min, y_max, y_ticks = nice_axis_ticks(raw_min, raw_max, target_intervals=4)
    tick_dec = 2 if len(y_ticks) > 1 and not (y_ticks[1] - y_ticks[0]).is_integer() else 0

    def y_pos(val: float) -> float:
        return pad_t + ph - ((val - y_min) / (y_max - y_min)) * ph

    elems: list[str] = []
    for ti, gv in enumerate(y_ticks):
        gy = y_pos(gv)
        elems.append(f'<line x1="{pad_l}" y1="{gy:.1f}" x2="{pad_l + pw}" y2="{gy:.1f}" stroke="{theme["grid_line"]}" stroke-width="1" stroke-dasharray="{"0" if ti == 0 else "3 3"}"/>')
        elems.append(f'<text x="{pad_l - 8}" y="{gy + 4:.1f}" text-anchor="end" class="ct-mono" font-size="10.5" fill="{theme["ink_muted"]}">{fmt_num(gv, tick_dec)}</text>')

    col_w = pw / len(computed)
    bw = min(54.0, col_w * 0.56)
    prev_end_y = None
    prev_right_x = None
    unit_sfx = str(spec.get("unit", ""))

    # Optional cumulative negative erosion bracket across middle negative steps
    neg_indices = [i for i, (_, v, k, _, _) in enumerate(computed) if k != "total" and v < 0]
    if len(neg_indices) >= 2:
        n_first, n_last = neg_indices[0], min(neg_indices[1], neg_indices[-1])
        pair_sum = sum(computed[i][1] for i in range(n_first, n_last + 1))
        x_a = pad_l + col_w * (n_first + 0.5) - bw * 0.35
        x_b = pad_l + col_w * (n_last + 0.5) + bw * 0.35
        br_y = max(8.0, y_pos(max(computed[n_first][3], computed[n_first][4])) - 22.0)
        elems.append(f'<path d="M {x_a:.1f},{br_y + 5:.1f} L {x_a:.1f},{br_y:.1f} L {x_b:.1f},{br_y:.1f} L {x_b:.1f},{br_y + 5:.1f}" fill="none" stroke="{theme["negative"]}" stroke-width="1.2"/>')
        elems.append(f'<text x="{(x_a + x_b)/2:.1f}" y="{br_y - 4:.1f}" text-anchor="middle" class="ct-mono" font-size="10" font-weight="700" fill="{theme["negative"]}">合计 {fmt_num(pair_sum, decimals, unit_sfx)}</text>')

    for idx, (lbl, val, kind, low, high) in enumerate(computed):
        cx = pad_l + col_w * (idx + 0.5)
        y1, y2 = y_pos(max(low, high)), y_pos(min(low, high))
        bh = max(3.0, y2 - y1)
        if kind == "total":
            if theme.get("is_swiss"):
                fill = theme.get("obsidian", "#0B0F19") if idx == 0 else theme["primary"]
            else:
                fill = theme["secondary"] if idx == 0 else theme["primary"]
            txt = fmt_num(val, decimals, unit_sfx)
        else:
            fill = theme["positive"] if val >= 0 else ("#475569" if theme.get("is_swiss") else theme["negative"])
            sign = "+" if val >= 0 else ""
            txt = f"{sign}{fmt_num(val, decimals, unit_sfx)}"
        if prev_end_y is not None and prev_right_x is not None:
            elems.append(f'<line x1="{prev_right_x:.1f}" y1="{prev_end_y:.1f}" x2="{cx - bw / 2:.1f}" y2="{prev_end_y:.1f}" stroke="{theme["ink_muted"]}" stroke-dasharray="3 2" stroke-width="1.1"/>')
        rx_wf = "0" if theme.get("is_swiss") else "2"
        elems.append(f'<rect x="{cx - bw / 2:.1f}" y="{y1:.1f}" width="{bw:.1f}" height="{bh:.1f}" fill="{fill}" rx="{rx_wf}"/>')
        lbl_y = y1 - 6 if val >= 0 or kind == "total" else y2 + 14
        label_ink = label_color(theme["surface"], fill) if kind != "total" else theme["ink"]
        elems.append(f'<text x="{cx:.1f}" y="{lbl_y:.1f}" text-anchor="middle" class="ct-mono" font-size="11" font-weight="700" fill="{label_ink}">{txt}</text>')
        if kind != "total" and val < 0 and high > 0:
            elems.append(f'<text x="{cx:.1f}" y="{y2 + 27:.1f}" text-anchor="middle" class="ct-mono" font-size="9.2" fill="{theme["ink_muted"]}">余 {fmt_num(high, decimals, unit_sfx)}</text>')
        for l_i, line in enumerate(wrap_lines(lbl, max_units=col_w / 10.5)):
            elems.append(f'<text x="{cx:.1f}" y="{pad_t + ph + 16 + l_i * 13:.1f}" text-anchor="middle" class="ct-font" font-size="10.5" font-weight="600" fill="{theme["ink_secondary"]}">{esc(line)}</text>')
        prev_end_y = y_pos(high)
        prev_right_x = cx + bw / 2

    elems.append(f'<line x1="{pad_l}" y1="{y_pos(0.0):.1f}" x2="{pad_l + pw}" y2="{y_pos(0.0):.1f}" stroke="{theme["rule_heavy"]}" stroke-width="1.2"/>')
    return chart_shell(spec, theme, "".join(elems), width=760, canvas_h=h)


def render_marimekko(spec: dict[str, Any], theme: dict[str, Any]) -> str:
    w, h = 720, 305
    columns = spec["columns"]  # [{"label": "...", "size": 45, "segments": [{"name": "...", "share": 50}]}]
    pad_l, pad_r, pad_t, pad_b = 42, 16, 26, 44
    pw, ph = w - pad_l - pad_r, h - pad_t - pad_b
    total_size = sum(number(c["size"]) for c in columns)
    if any(number(c["size"]) < 0 or any(number(seg["share"]) < 0 for seg in c["segments"])
           for c in columns):
        raise ValueError("Marimekko widths and shares cannot be negative")
    if not math.isfinite(total_size) or total_size <= 0:
        raise ValueError("Marimekko requires a positive finite total width")
    palette = theme["series"]

    seg_names: list[str] = []
    for c in columns:
        for s in c["segments"]:
            if s["name"] not in seg_names:
                seg_names.append(s["name"])
    color_map = {name: palette[i % len(palette)] for i, name in enumerate(seg_names)}

    elems: list[str] = []
    for pct in (0, 25, 50, 75, 100):
        gy = pad_t + ph - (ph * pct / 100.0)
        elems.append(f'<text x="{pad_l - 6}" y="{gy + 3.5:.1f}" text-anchor="end" class="ct-mono" font-size="9.5" fill="{theme["ink_muted"]}">{pct}%</text>')

    cur_x = float(pad_l)
    gap = 3.0
    usable_w = pw - gap * (len(columns) - 1)
    for col in columns:
        cw = (number(col["size"]) / total_size) * usable_w
        cur_y = number(pad_t)
        seg_sum = sum(number(s["share"]) for s in col["segments"]) or 100.0
        for seg in col["segments"]:
            sh = (number(seg["share"]) / seg_sum) * ph
            col_hex = color_map[seg["name"]]
            elems.append(f'<rect x="{cur_x:.1f}" y="{cur_y:.1f}" width="{cw:.1f}" height="{sh:.1f}" fill="{col_hex}" stroke="{theme["surface"]}" stroke-width="1.2"/>')
            txt_col = label_color(col_hex, theme["ink"])
            if cw >= 58 and sh >= 24:
                elems.append(f'<text x="{cur_x + cw / 2:.1f}" y="{cur_y + sh / 2 - 1:.1f}" text-anchor="middle" class="ct-font" font-size="9.8" font-weight="600" fill="{txt_col}">{short_label(seg["name"], cw / 11)}</text>')
                elems.append(f'<text x="{cur_x + cw / 2:.1f}" y="{cur_y + sh / 2 + 11:.1f}" text-anchor="middle" class="ct-mono" font-size="9.5" fill="{txt_col}">{fmt_num(number(seg["share"]), 0, "%")}</text>')
            elif cw >= 36 and sh >= 16:
                elems.append(f'<text x="{cur_x + cw / 2:.1f}" y="{cur_y + sh / 2 + 3.5:.1f}" text-anchor="middle" class="ct-mono" font-size="9" fill="{txt_col}">{fmt_num(number(seg["share"]), 0, "%")}</text>')
            cur_y += sh
        elems.append(f'<text x="{cur_x + cw / 2:.1f}" y="{pad_t - 7}" text-anchor="middle" class="ct-mono" font-size="9.5" font-weight="600" fill="{theme["ink_secondary"]}">{fmt_num(number(col["size"]), 1)}{esc(spec.get("size_unit", ""))}</text>')
        for li, ln in enumerate(wrap_lines(col["label"], max_units=max(4.0, cw / 11.0))):
            elems.append(f'<text x="{cur_x + cw / 2:.1f}" y="{pad_t + ph + 15 + li * 12:.1f}" text-anchor="middle" class="ct-font" font-size="9.8" fill="{theme["ink"]}">{esc(ln)}</text>')
        cur_x += cw + gap

    return chart_shell(spec, theme, "".join(elems), width=760, canvas_h=h)


def render_tornado(spec: dict[str, Any], theme: dict[str, Any]) -> str:
    base = number(spec["base_value"])
    unit = spec.get("unit", "")
    drivers = sorted(
        spec["drivers"],
        key=lambda d: abs(number(d["high_outcome"]) - number(d["low_outcome"])),
        reverse=True,
    )
    row_h = 34
    pad_l, pad_r, pad_t, pad_b = 188, 56, 30, 26
    w = 720
    h = pad_t + pad_b + len(drivers) * row_h
    pw = w - pad_l - pad_r

    vals = [base] + [number(d["low_outcome"]) for d in drivers] + [number(d["high_outcome"]) for d in drivers]
    v_min, v_max = padded_range(vals)

    def x_pos(v: float) -> float:
        return pad_l + ((v - v_min) / (v_max - v_min)) * pw

    bx = x_pos(base)
    elems: list[str] = [
        f'<text x="{bx:.1f}" y="16" text-anchor="middle" class="ct-mono" font-size="10.5" font-weight="700" fill="{theme["ink"]}">Base: {fmt_num(base, 1, unit)}</text>'
    ]
    for idx, d in enumerate(drivers):
        cy = pad_t + idx * row_h + row_h / 2
        lo, hi = number(d["low_outcome"]), number(d["high_outcome"])
        x_lo, x_hi = x_pos(lo), x_pos(hi)
        elems.append(f'<line x1="{pad_l}" y1="{cy:.1f}" x2="{pad_l + pw}" y2="{cy:.1f}" stroke="{theme["grid_line"]}" stroke-width="1"/>')
        elems.append(f'<text x="{pad_l - 10}" y="{cy + 4:.1f}" text-anchor="end" class="ct-font" font-size="10.5" fill="{theme["ink"]}">{short_label(d["label"], 15)}</text>')

        left_v, right_v = min(lo, hi), max(lo, hi)
        if left_v < base - 1e-6:
            lx0, lx1 = x_pos(left_v), bx
            elems.append(f'<rect x="{lx0:.1f}" y="{cy - 9:.1f}" width="{max(2.0, lx1 - lx0):.1f}" height="18" fill="{theme["negative"]}" fill-opacity="0.84" rx="2"/>')
            elems.append(f'<text x="{lx0 - 6:.1f}" y="{cy + 3.5:.1f}" text-anchor="end" class="ct-mono" font-size="9.5" font-weight="600" fill="{theme["negative"]}">{fmt_num(left_v, 1, unit)}</text>')
        if right_v > base + 1e-6:
            rx0, rx1 = bx, x_pos(right_v)
            elems.append(f'<rect x="{rx0:.1f}" y="{cy - 9:.1f}" width="{max(2.0, rx1 - rx0):.1f}" height="18" fill="{theme["positive"]}" fill-opacity="0.86" rx="2"/>')
            elems.append(f'<text x="{rx1 + 6:.1f}" y="{cy + 3.5:.1f}" text-anchor="start" class="ct-mono" font-size="9.5" font-weight="600" fill="{theme["positive"]}">{fmt_num(right_v, 1, unit)}</text>')

    elems.append(f'<line x1="{bx:.1f}" y1="{pad_t - 6}" x2="{bx:.1f}" y2="{h - pad_b + 4}" stroke="{theme["rule_heavy"]}" stroke-width="1.5"/>')
    return chart_shell(spec, theme, "".join(elems), width=760, canvas_h=h)


def render_football_field(spec: dict[str, Any], theme: dict[str, Any]) -> str:
    methods = spec["methods"]  # [{"label": "DCF (WACC 9%-11%)", "low": 18, "mid": 24, "high": 31}]
    unit = spec.get("unit", "")
    row_h = 38
    pad_l, pad_r, pad_t, pad_b = 195, 52, 28, 28
    w = 720
    h = pad_t + pad_b + len(methods) * row_h
    pw = w - pad_l - pad_r

    all_v = [number(m["low"]) for m in methods] + [number(m["high"]) for m in methods]
    ref_v = spec.get("reference_value")
    if ref_v is not None:
        all_v.append(number(ref_v))
    v_min, v_max = padded_range(all_v)

    def x_pos(v: float) -> float:
        return pad_l + ((v - v_min) / (v_max - v_min)) * pw

    elems: list[str] = []
    for idx, m in enumerate(methods):
        cy = pad_t + idx * row_h + row_h / 2
        xl, xh = x_pos(number(m["low"])), x_pos(number(m["high"]))
        xm = x_pos(number(m.get("mid", (number(m["low"]) + number(m["high"])) / 2)))
        col = theme["primary"] if idx == 0 else theme["secondary"]
        elems.append(f'<line x1="{pad_l}" y1="{cy:.1f}" x2="{pad_l + pw}" y2="{cy:.1f}" stroke="{theme["grid_line"]}" stroke-width="1"/>')
        elems.append(f'<text x="{pad_l - 12}" y="{cy + 4:.1f}" text-anchor="end" class="ct-font" font-size="10.5" fill="{theme["ink"]}">{short_label(m["label"], 15)}</text>')
        elems.append(f'<rect x="{xl:.1f}" y="{cy - 9:.1f}" width="{max(4.0, xh - xl):.1f}" height="18" fill="{col}" fill-opacity="0.22" stroke="{col}" stroke-width="1.5" rx="3"/>')
        elems.append(f'<polygon points="{xm:.1f},{cy - 6:.1f} {xm + 5:.1f},{cy:.1f} {xm:.1f},{cy + 6:.1f} {xm - 5:.1f},{cy:.1f}" fill="{col}"/>')
        elems.append(f'<text x="{xl - 6:.1f}" y="{cy + 3.5:.1f}" text-anchor="end" class="ct-mono" font-size="9.5" fill="{theme["ink_secondary"]}">{fmt_num(number(m["low"]), 1, unit)}</text>')
        elems.append(f'<text x="{xh + 6:.1f}" y="{cy + 3.5:.1f}" text-anchor="start" class="ct-mono" font-size="9.5" font-weight="600" fill="{theme["ink"]}">{fmt_num(number(m["high"]), 1, unit)}</text>')

    if ref_v is not None:
        rx = x_pos(number(ref_v))
        elems.append(f'<line x1="{rx:.1f}" y1="{pad_t - 8}" x2="{rx:.1f}" y2="{h - pad_b + 6}" stroke="{theme["primary"]}" stroke-width="1.6" stroke-dasharray="4 3"/>')
        elems.append(f'<text x="{rx:.1f}" y="15" text-anchor="middle" class="ct-mono" font-size="10" font-weight="700" fill="{theme["primary"]}">{esc(spec.get("reference_label", "锚点"))}: {fmt_num(number(ref_v), 1, unit)}</text>')

    return chart_shell(spec, theme, "".join(elems), width=760, canvas_h=h)


def render_quadrant_biplot(spec: dict[str, Any], theme: dict[str, Any]) -> str:
    w, h = 720, 320
    pad_l, pad_r, pad_t, pad_b = 52, 28, 22, 36
    pw, ph = w - pad_l - pad_r, h - pad_t - pad_b
    pts = spec["points"]
    xs = [number(p["x"]) for p in pts]
    ys = [number(p["y"]) for p in pts]
    span_x = max(max(abs(min(xs)), abs(max(xs))) * 1.25, 1.0)
    span_y = max(max(abs(min(ys)), abs(max(ys))) * 1.25, 1.0)
    x_min, x_max = padded_range(xs) if not spec.get("centered_origin", True) else (-span_x, span_x)
    y_min, y_max = padded_range(ys) if not spec.get("centered_origin", True) else (-span_y, span_y)
    mid_x_val = number(spec.get("split_x", (x_min + x_max) / 2 if not spec.get("centered_origin", True) else 0.0))
    mid_y_val = number(spec.get("split_y", (y_min + y_max) / 2 if not spec.get("centered_origin", True) else 0.0))

    def xp(v: float) -> float:
        return pad_l + ((v - x_min) / (x_max - x_min)) * pw

    def yp(v: float) -> float:
        return pad_t + ph - ((v - y_min) / (y_max - y_min)) * ph

    mx, my = xp(mid_x_val), yp(mid_y_val)
    quads = spec.get("quadrant_labels", ["左上象限", "右上战略攻坚区", "左下收缩区", "右下现金牛区"])
    elems = [
        f'<rect x="{mx:.1f}" y="{pad_t}" width="{pad_l + pw - mx:.1f}" height="{my - pad_t:.1f}" fill="{theme["primary_soft"]}" fill-opacity="0.45"/>',
        f'<rect x="{pad_l}" y="{pad_t}" width="{pw}" height="{ph}" fill="none" stroke="{theme["border"]}" stroke-width="1"/>',
        f'<line x1="{mx:.1f}" y1="{pad_t}" x2="{mx:.1f}" y2="{pad_t + ph}" stroke="{theme["ink_muted"]}" stroke-dasharray="4 3" stroke-width="1.1"/>',
        f'<line x1="{pad_l}" y1="{my:.1f}" x2="{pad_l + pw}" y2="{my:.1f}" stroke="{theme["ink_muted"]}" stroke-dasharray="4 3" stroke-width="1.1"/>',
        f'<text x="{pad_l + 10}" y="{pad_t + 16}" class="ct-font" font-size="10" font-weight="600" fill="{theme["ink_muted"]}">{esc(quads[0])}</text>',
        f'<text x="{pad_l + pw - 10}" y="{pad_t + 16}" text-anchor="end" class="ct-font" font-size="10" font-weight="700" fill="{theme["primary"]}">{esc(quads[1])}</text>',
        f'<text x="{pad_l + 10}" y="{pad_t + ph - 8}" class="ct-font" font-size="10" font-weight="600" fill="{theme["ink_muted"]}">{esc(quads[2])}</text>',
        f'<text x="{pad_l + pw - 10}" y="{pad_t + ph - 8}" text-anchor="end" class="ct-font" font-size="10" font-weight="600" fill="{theme["ink_muted"]}">{esc(quads[3])}</text>',
        f'<text x="{pad_l + pw / 2:.1f}" y="{h - 6}" text-anchor="middle" class="ct-font" font-size="10.5" font-weight="600" fill="{theme["ink_secondary"]}">{esc(spec.get("x_label", "维度 1 →"))}</text>',
        f'<text x="14" y="{pad_t + ph / 2:.1f}" text-anchor="middle" transform="rotate(-90 14 {pad_t + ph / 2:.1f})" class="ct-font" font-size="10.5" font-weight="600" fill="{theme["ink_secondary"]}">{esc(spec.get("y_label", "维度 2 →"))}</text>',
    ]

    placed_boxes: list[tuple[float, float, float, float]] = [
        # Protect quadrant corner labels from scatter point text
        (pad_l + 6, pad_t + 4, pad_l + 6 + text_units(quads[0]) * 10.5, pad_t + 20),
        (pad_l + pw - 6 - text_units(quads[1]) * 10.5, pad_t + 4, pad_l + pw - 6, pad_t + 20),
        (pad_l + 6, pad_t + ph - 20, pad_l + 6 + text_units(quads[2]) * 10.5, pad_t + ph - 4),
        (pad_l + pw - 6 - text_units(quads[3]) * 10.5, pad_t + ph - 20, pad_l + pw - 6, pad_t + ph - 4),
    ]
    for p in pts:
        px, py = xp(number(p["x"])), yp(number(p["y"]))
        kind = p.get("kind", "brand")
        r = number(p.get("size", 7.0 if kind != "attribute" else 5.0))
        if not 0 < r <= min(pw, ph) / 2:
            raise ValueError("point size outside plotting area")
        pad_m = 4.5
        placed_boxes.append((px - r - pad_m, py - r - pad_m, px + r + pad_m, py + r + pad_m))

    for p in pts:
        px, py = xp(number(p["x"])), yp(number(p["y"]))
        kind = p.get("kind", "brand")
        r = number(p.get("size", 7.0 if kind != "attribute" else 5.0))
        highlight = bool(p.get("highlight", False))
        if kind == "attribute":
            elems.append(f'<polygon points="{px:.1f},{py - 5.0:.1f} {px + 5.0:.1f},{py + 4.0:.1f} {px - 5.0:.1f},{py + 4.0:.1f}" fill="{theme["tertiary"]}"/>')
            t_col, fw = theme["tertiary"], "500"
        else:
            col = theme["primary"] if highlight else theme["secondary"]
            elems.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="{r:.1f}" fill="{col}" fill-opacity="{0.88 if highlight else 0.68}" stroke="{theme["surface"]}" stroke-width="1.5"/>')
            t_col, fw = (theme["primary"] if highlight else theme["ink"]), ("700" if highlight else "600")

        lbl_w = min(16.0, text_units(p["label"])) * 10.4 + 6
        lbl_h = 13.5
        candidates = [
            (0.0, -r - 7.0, "middle"),
            (0.0, r + 14.5, "middle"),
            (r + 8.0, 3.5, "start"),
            (-r - 8.0, 3.5, "end"),
            (r + 7.0, -r - 5.0, "start"),
            (-r - 7.0, -r - 5.0, "end"),
            (r + 7.0, r + 13.0, "start"),
            (-r - 7.0, r + 13.0, "end"),
            # Outer repulsion ring for dense clusters
            (0.0, -r - 20.0, "middle"),
            (0.0, r + 27.0, "middle"),
            (r + 18.0, -4.0, "start"),
            (-r - 18.0, -4.0, "end"),
            (r + 18.0, 10.0, "start"),
            (-r - 18.0, 10.0, "end"),
        ]
        best_cand = candidates[0]
        best_penalty = math.inf
        for idx_c, (dx, dy, anc) in enumerate(candidates):
            tx = px + dx
            ty = py + dy
            bx0 = tx - lbl_w / 2 if anc == "middle" else (tx if anc == "start" else tx - lbl_w)
            bx1 = bx0 + lbl_w
            by0, by1 = ty - lbl_h + 2, ty + 2
            out_penalty = 0.0
            if bx0 < pad_l + 4:
                out_penalty += (pad_l + 4 - bx0) * 50.0
            if bx1 > pad_l + pw - 4:
                out_penalty += (bx1 - (pad_l + pw - 4)) * 50.0
            if by0 < pad_t + 4:
                out_penalty += (pad_t + 4 - by0) * 50.0
            if by1 > pad_t + ph - 4:
                out_penalty += (by1 - (pad_t + ph - 4)) * 50.0

            ov_area = 0.0
            for ox0, oy0, ox1, oy1 in placed_boxes:
                iw = min(bx1, ox1) - max(bx0, ox0)
                ih = min(by1, oy1) - max(by0, oy0)
                if iw > 0 and ih > 0:
                    ov_area += iw * ih
            penalty = out_penalty + ov_area * 10.0 + idx_c * 0.35
            if penalty < best_penalty:
                best_penalty = penalty
                best_cand = (dx, dy, anc)
            if out_penalty == 0.0 and ov_area == 0.0:
                break

        dx, dy, anchor = best_cand
        tx, ty = px + dx, py + dy
        if math.hypot(dx, dy) > r + 16.0:
            elems.append(f'<line x1="{px:.1f}" y1="{py:.1f}" x2="{tx:.1f}" y2="{ty - 3.5:.1f}" stroke="{theme["border"]}" stroke-width="0.9"/>')
        bx0 = tx - lbl_w / 2 if anchor == "middle" else (tx if anchor == "start" else tx - lbl_w)
        placed_boxes.append((bx0 - 1.5, ty - lbl_h + 1, bx0 + lbl_w + 1.5, ty + 3))
        elems.append(f'<text x="{tx:.1f}" y="{ty:.1f}" text-anchor="{anchor}" class="ct-font" font-size="10" font-weight="{fw}" fill="{t_col}">{short_label(p["label"], 16)}</text>')

    return chart_shell(spec, theme, "".join(elems), width=760, canvas_h=h)


def chart_color(value: Any, default: str) -> str:
    if value is None or value == "":
        return default
    if not isinstance(value, str) or len(value) != 7 or value[0] != "#" or any(c not in "0123456789abcdefABCDEF" for c in value[1:]):
        raise ValueError("chart color must be #RRGGBB")
    return value


def render_sankey(spec: dict[str, Any], theme: dict[str, Any]) -> str:
    w, h = 720, 290
    stages: list[list[dict[str, Any]]] = spec["stages"]
    links: list[dict[str, Any]] = spec["links"]
    pad_l, pad_r, pad_t, pad_b = 16, 16, 20, 16
    pw, ph = w - pad_l - pad_r, h - pad_t - pad_b
    node_w = 16.0
    stage_x = [pad_l + i * (pw - node_w) / max(1, len(stages) - 1) for i in range(len(stages))]

    node_box: dict[str, dict[str, float]] = {}
    palette = theme["series"]
    for s_idx, col in enumerate(stages):
        tot = sum(number(n["value"]) for n in col)
        if tot <= 0 or any(number(n["value"]) < 0 for n in col):
            raise ValueError("Sankey requires nonnegative nodes and positive totals")
        gap = 14.0
        usable_h = ph - gap * max(0, len(col) - 1)
        if usable_h <= 0:
            raise ValueError("too many nodes in Sankey stage")
        cy = number(pad_t)
        for n_idx, n in enumerate(col):
            nh = (number(n["value"]) / tot) * usable_h
            col_hex = chart_color(n.get("color"), palette[(s_idx * 2 + n_idx) % len(palette)])
            node_box[n["id"]] = {"x": stage_x[s_idx], "y": cy, "h": nh, "val": number(n["value"]), "out_off": 0.0, "in_off": 0.0, "color": col_hex, "label": n["label"], "stage": s_idx}
            cy += nh + gap

    elems: list[str] = []
    for lk in links:
        src, dst = node_box[lk["source"]], node_box[lk["target"]]
        v = number(lk["value"])
        if v == 0:
            continue
        if v < 0 or v > min(src["val"], dst["val"]):
            raise ValueError("Sankey flow outside node bounds")
        sh = (v / src["val"]) * src["h"]
        dh = (v / dst["val"]) * dst["h"]
        if src["out_off"] + sh > src["h"] + 1e-6 or dst["in_off"] + dh > dst["h"] + 1e-6:
            raise ValueError("Sankey flows exceed node totals")
        y0 = src["y"] + src["out_off"]
        y1 = dst["y"] + dst["in_off"]
        src["out_off"] += sh
        dst["in_off"] += dh
        x0, x1 = src["x"] + node_w, dst["x"]
        mx = (x0 + x1) / 2
        ribbon_col = chart_color(lk.get("color"), src["color"])
        path = (
            f"M {x0:.1f},{y0:.1f} C {mx:.1f},{y0:.1f} {mx:.1f},{y1:.1f} {x1:.1f},{y1:.1f} "
            f"L {x1:.1f},{y1 + dh:.1f} C {mx:.1f},{y1 + dh:.1f} {mx:.1f},{y0 + sh:.1f} {x0:.1f},{y0 + sh:.1f} Z"
        )
        elems.append(f'<path d="{path}" fill="{ribbon_col}" fill-opacity="0.24"/>')

    unit = spec.get("unit", "")
    for nb in node_box.values():
        elems.append(f'<rect x="{nb["x"]:.1f}" y="{nb["y"]:.1f}" width="{node_w}" height="{nb["h"]:.1f}" fill="{nb["color"]}" rx="2"/>')
        is_last = nb["stage"] == len(stages) - 1
        tx = nb["x"] - 6 if is_last else nb["x"] + node_w + 6
        anchor = "end" if is_last else "start"
        elems.append(f'<text x="{tx:.1f}" y="{nb["y"] + nb["h"] / 2 + 3.5:.1f}" text-anchor="{anchor}" class="ct-font" font-size="10" font-weight="600" fill="{theme["ink"]}">{short_label(nb["label"], 18)} ({fmt_num(nb["val"], 1, unit)})</text>')

    return chart_shell(spec, theme, "".join(elems), width=760, canvas_h=h)


def render_slopegraph(spec: dict[str, Any], theme: dict[str, Any]) -> str:
    w, h = 720, 280
    x1, x2 = 190.0, 530.0
    pad_t, pad_b = 34.0, 20.0
    ph = h - pad_t - pad_b
    series = spec["series"]
    unit = spec.get("unit", "%")
    all_v = [number(s["start"]) for s in series] + [number(s["end"]) for s in series]
    v_min, v_max = padded_range(all_v)

    def yp(v: float) -> float:
        return pad_t + ph - ((v - v_min) / (v_max - v_min or 1.0)) * ph

    elems = [
        f'<line x1="{x1}" y1="{pad_t - 6}" x2="{x1}" y2="{h - pad_b}" stroke="{theme["border"]}" stroke-width="1.2"/>',
        f'<line x1="{x2}" y1="{pad_t - 6}" x2="{x2}" y2="{h - pad_b}" stroke="{theme["border"]}" stroke-width="1.2"/>',
        f'<text x="{x1}" y="18" text-anchor="middle" class="ct-mono" font-size="11" font-weight="700" fill="{theme["ink"]}">{esc(spec["left_period"])}</text>',
        f'<text x="{x2}" y="18" text-anchor="middle" class="ct-mono" font-size="11" font-weight="700" fill="{theme["ink"]}">{esc(spec["right_period"])}</text>',
    ]
    for s in series:
        y1, y2 = yp(number(s["start"])), yp(number(s["end"]))
        hi = bool(s.get("highlight", False))
        col = theme["primary"] if hi else theme["ink_muted"]
        sw = "2.6" if hi else "1.4"
        elems.append(f'<line x1="{x1}" y1="{y1:.1f}" x2="{x2}" y2="{y2:.1f}" stroke="{col}" stroke-width="{sw}"/>')
        elems.append(f'<circle cx="{x1}" cy="{y1:.1f}" r="3.5" fill="{col}"/>')
        elems.append(f'<circle cx="{x2}" cy="{y2:.1f}" r="3.5" fill="{col}"/>')
        elems.append(f'<text x="{x1 - 10}" y="{y1 + 3.5:.1f}" text-anchor="end" class="ct-font" font-size="10.2" font-weight="{"700" if hi else "500"}" fill="{col if hi else theme["ink_secondary"]}">{short_label(s["name"], 9)} · {fmt_num(number(s["start"]), 1, unit)}</text>')
        elems.append(f'<text x="{x2 + 10}" y="{y2 + 3.5:.1f}" text-anchor="start" class="ct-font" font-size="10.2" font-weight="{"700" if hi else "500"}" fill="{col if hi else theme["ink_secondary"]}">{fmt_num(number(s["end"]), 1, unit)} · {short_label(s["name"], 9)}</text>')

    return chart_shell(spec, theme, "".join(elems), width=760, canvas_h=h)


def render_small_multiples(spec: dict[str, Any], theme: dict[str, Any]) -> str:
    cats = spec["categories"]
    panels = spec["panels"]  # [{"name": "...", "values": [...]}]
    cols = min(3, len(panels))
    rows = math.ceil(len(panels) / cols)
    cell_w = 700 / cols
    cell_h = 128
    h = rows * cell_h + 10
    all_v = [number(v) for p in panels for v in p["values"]]
    v_min, v_max = padded_range([0.0, *all_v])
    unit = spec.get("unit", "")

    elems: list[str] = []
    for idx, focal in enumerate(panels):
        r, c = divmod(idx, cols)
        ox = c * (cell_w + 10)
        oy = r * cell_h + 6
        pw, ph = cell_w - 28, cell_h - 46

        def pt(i: int, val: float) -> tuple[float, float]:
            px = ox + 10 + (i / max(1, len(cats) - 1)) * pw
            py = oy + 24 + ph - ((val - v_min) / (v_max - v_min)) * ph
            return px, py

        elems.append(f'<rect x="{ox:.1f}" y="{oy:.1f}" width="{cell_w - 6:.1f}" height="{cell_h - 10:.1f}" fill="{theme["surface_alt"]}" fill-opacity="0.45" rx="4"/>')
        elems.append(f'<text x="{ox + 10:.1f}" y="{oy + 16:.1f}" class="ct-font" font-size="10.5" font-weight="700" fill="{theme["ink"]}">{short_label(focal["name"], (cell_w - 100) / 11)}</text>')
        for peer in panels:
            if peer["name"] == focal["name"]:
                continue
            pts_str = " ".join(f"{pt(i, number(v))[0]:.1f},{pt(i, number(v))[1]:.1f}" for i, v in enumerate(peer["values"]))
            elems.append(f'<polyline points="{pts_str}" fill="none" stroke="{theme["border"]}" stroke-width="1.2"/>')

        f_pts = [pt(i, number(v)) for i, v in enumerate(focal["values"])]
        f_str = " ".join(f"{px:.1f},{py:.1f}" for px, py in f_pts)
        elems.append(f'<polyline points="{f_str}" fill="none" stroke="{theme["primary"]}" stroke-width="2.3"/>')
        elems.append(f'<circle cx="{f_pts[-1][0]:.1f}" cy="{f_pts[-1][1]:.1f}" r="3.2" fill="{theme["primary"]}"/>')
        elems.append(f'<text x="{ox + cell_w - 14:.1f}" y="{oy + 16:.1f}" text-anchor="end" class="ct-mono" font-size="10.5" font-weight="700" fill="{theme["primary"]}">{fmt_num(number(focal["values"][-1]), 1, unit)}</text>')
        elems.append(f'<text x="{ox + 10:.1f}" y="{oy + cell_h - 15:.1f}" class="ct-mono" font-size="8.8" fill="{theme["ink_muted"]}">{short_label(cats[0], pw / 20)}</text>')
        elems.append(f'<text x="{ox + 10 + pw:.1f}" y="{oy + cell_h - 15:.1f}" text-anchor="end" class="ct-mono" font-size="8.8" fill="{theme["ink_muted"]}">{short_label(cats[-1], pw / 20)}</text>')

    return chart_shell(spec, theme, "".join(elems), width=760, canvas_h=h)


def render_heatmap_matrix(spec: dict[str, Any], theme: dict[str, Any]) -> str:
    rows = spec["row_labels"]
    cols = spec["col_labels"]
    mat = spec["matrix"]
    unit = spec.get("unit", "")
    decimals = int(spec.get("decimals", 1))
    highlight_rc = tuple(spec.get("highlight_cell", [-1, -1]))

    pad_l, pad_t = 150.0, 34.0
    w = 720
    cw = (w - pad_l - 12) / len(cols)
    rh = 32.0
    h = int(pad_t + len(rows) * rh + 16)

    flat = [number(v) for r in mat for v in r if v is not None]
    vmin, vmax = min(flat), max(flat)
    elems: list[str] = []

    if spec.get("axis_corner_label"):
        elems.append(f'<text x="{pad_l - 10}" y="22" text-anchor="end" class="ct-mono" font-size="9.8" font-weight="600" fill="{theme["ink_muted"]}">{esc(spec["axis_corner_label"])}</text>')
    for j, cl in enumerate(cols):
        cx = pad_l + j * cw + cw / 2
        elems.append(f'<text x="{cx:.1f}" y="22" text-anchor="middle" class="ct-mono" font-size="10" font-weight="700" fill="{theme["ink"]}">{short_label(cl, cw / 11)}</text>')

    for i, rl in enumerate(rows):
        ry = pad_t + i * rh
        elems.append(f'<text x="{pad_l - 10}" y="{ry + rh / 2 + 4:.1f}" text-anchor="end" class="ct-mono" font-size="10" font-weight="600" fill="{theme["ink"]}">{short_label(rl, 12)}</text>')
        for j, val in enumerate(mat[i]):
            cx = pad_l + j * cw
            if val is None:
                elems.append(f'<rect x="{cx + 1.5:.1f}" y="{ry + 1.5:.1f}" width="{cw - 3:.1f}" height="{rh - 3:.1f}" fill="{theme["surface_alt"]}" rx="3"/>')
                elems.append(f'<text x="{cx + cw / 2:.1f}" y="{ry + rh / 2 + 4:.1f}" text-anchor="middle" class="ct-mono" font-size="10" fill="{theme["ink_muted"]}">N/A</text>')
                continue
            t = (number(val) - vmin) / (vmax - vmin) if vmax > vmin else 0.5
            bg = mix_hex(theme["surface_alt"], theme["secondary"], 0.12 + 0.80 * t)
            fg = label_color(bg, theme["ink"])
            is_hi = (i, j) == highlight_rc
            stroke = f'stroke="{theme["primary"]}" stroke-width="2.4"' if is_hi else ""
            elems.append(f'<rect x="{cx + 1.5:.1f}" y="{ry + 1.5:.1f}" width="{cw - 3:.1f}" height="{rh - 3:.1f}" fill="{bg}" {stroke} rx="3"/>')
            elems.append(f'<text x="{cx + cw / 2:.1f}" y="{ry + rh / 2 + 4:.1f}" text-anchor="middle" class="ct-mono" font-size="10.2" font-weight="{"700" if is_hi else "500"}" fill="{fg}">{fmt_num(number(val), decimals, unit)}</text>')

    return chart_shell(spec, theme, "".join(elems), width=760, canvas_h=h)


def render_odi_opportunity(spec: dict[str, Any], theme: dict[str, Any]) -> str:
    outcomes = spec["outcomes"]
    row_h = 34
    pad_l, pad_r, pad_t, pad_b = 225, 86, 28, 22
    w = 720
    h = pad_t + pad_b + len(outcomes) * row_h
    pw = w - pad_l - pad_r

    def xp(v: float) -> float:
        return pad_l + (v / 10.0) * pw

    elems = [
        f'<text x="{pad_l + pw + 44}" y="16" text-anchor="middle" class="ct-mono" font-size="9.8" font-weight="700" fill="{theme["ink_secondary"]}">ODI 机会分</text>'
    ]
    for tick in (0, 2, 4, 6, 8, 10):
        tx = xp(tick)
        elems.append(f'<line x1="{tx:.1f}" y1="{pad_t - 4}" x2="{tx:.1f}" y2="{h - pad_b}" stroke="{theme["grid_line"]}" stroke-width="1"/>')
        elems.append(f'<text x="{tx:.1f}" y="16" text-anchor="middle" class="ct-mono" font-size="9.5" fill="{theme["ink_muted"]}">{tick}</text>')

    for idx, item in enumerate(outcomes):
        cy = pad_t + idx * row_h + row_h / 2
        imp, sat = number(item["importance"]), number(item["satisfaction"])
        if not (0 <= imp <= 10 and 0 <= sat <= 10):
            raise ValueError("ODI inputs must be between 0 and 10")
        opp = number(item.get("opportunity_score", imp + max(imp - sat, 0.0)))
        x_sat, x_imp = xp(sat), xp(imp)
        hi = opp > 12.0
        col = theme["primary"] if hi else theme["ink_muted"]
        elems.append(f'<text x="{pad_l - 10}" y="{cy + 4:.1f}" text-anchor="end" class="ct-font" font-size="10.2" font-weight="{"600" if hi else "400"}" fill="{theme["ink"]}">{short_label(item["outcome"], 19)}</text>')
        elems.append(f'<line x1="{min(x_sat, x_imp):.1f}" y1="{cy:.1f}" x2="{max(x_sat, x_imp):.1f}" y2="{cy:.1f}" stroke="{col}" stroke-width="3" stroke-opacity="0.45"/>')
        elems.append(f'<circle cx="{x_sat:.1f}" cy="{cy:.1f}" r="5" fill="{theme["surface"]}" stroke="{theme["secondary"]}" stroke-width="2"/>')
        elems.append(f'<circle cx="{x_imp:.1f}" cy="{cy:.1f}" r="5.5" fill="{col}"/>')
        pill_bg = theme["primary_soft"] if hi else theme["surface_alt"]
        elems.append(f'<rect x="{pad_l + pw + 16}" y="{cy - 10:.1f}" width="56" height="20" rx="10" fill="{pill_bg}"/>')
        elems.append(f'<text x="{pad_l + pw + 44}" y="{cy + 3.8:.1f}" text-anchor="middle" class="ct-mono" font-size="10" font-weight="700" fill="{col}">{fmt_num(opp, 1)}</text>')

    elems.append(f'<circle cx="{pad_l + 8}" cy="{h - 6}" r="4.5" fill="{theme["surface"]}" stroke="{theme["secondary"]}" stroke-width="2"/>')
    elems.append(f'<text x="{pad_l + 18}" y="{h - 2.5}" class="ct-font" font-size="9.5" fill="{theme["ink_muted"]}">当前满意度 (Satisfaction)</text>')
    elems.append(f'<circle cx="{pad_l + 165}" cy="{h - 6}" r="5" fill="{theme["primary"]}"/>')
    elems.append(f'<text x="{pad_l + 175}" y="{h - 2.5}" class="ct-font" font-size="9.5" fill="{theme["ink_muted"]}">重要度 (Importance, ODI &gt;12 为黄金机会点)</text>')
    return chart_shell(spec, theme, "".join(elems), width=760, canvas_h=h)


def render_kpi_strip(spec: dict[str, Any], theme: dict[str, Any]) -> str:
    kpis = spec["kpis"]
    w, h = 760, 128
    gap = 12
    cw = (w - gap * (len(kpis) - 1)) / len(kpis)
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="100%" role="img">']
    parts.append(f'<style>.ct-font {{ font-family: {theme["font_sans"]}; }} .ct-mono {{ font-family: {theme["font_mono"]}; }}</style>')
    for i, k in enumerate(kpis):
        ox = i * (cw + gap)
        parts.append(f'<rect x="{ox:.1f}" y="2" width="{cw:.1f}" height="{h - 4}" fill="{theme["surface"]}" stroke="{theme["border"]}" stroke-width="1" rx="4"/>')
        parts.append(f'<line x1="{ox:.1f}" y1="2" x2="{ox + cw:.1f}" y2="2" stroke="{theme["primary"] if i == 0 else theme["rule_heavy"]}" stroke-width="2.5"/>')
        parts.append(f'<text x="{ox + 14:.1f}" y="24" class="ct-font" font-size="10.5" font-weight="600" fill="{theme["ink_muted"]}">{short_label(k["label"], (cw - 28) / 11)}</text>')
        parts.append(f'<text x="{ox + 14:.1f}" y="56" class="ct-mono" font-size="23" font-weight="700" fill="{theme["ink"]}">{esc(k["value"])}</text>')
        delta = str(k.get("delta", ""))
        if delta:
            d_col = theme["negative"] if delta.startswith("-") else theme["positive"]
            parts.append(f'<text x="{ox + 14:.1f}" y="76" class="ct-mono" font-size="10" font-weight="600" fill="{d_col}">{esc(delta)}</text>')
        spark = [number(v) for v in k.get("sparkline", [])]
        if len(spark) >= 2:
            smin, smax = min(spark), max(spark)
            sx0, sy0, sw_s, sh_s = ox + 14, 88, cw - 28, 26
            pts = [
                (sx0 + idx / (len(spark) - 1) * sw_s, sy0 + sh_s - ((v - smin) / (smax - smin or 1.0)) * sh_s)
                for idx, v in enumerate(spark)
            ]
            poly = " ".join(f"{px:.1f},{py:.1f}" for px, py in pts)
            area = f"{sx0:.1f},{sy0 + sh_s:.1f} {poly} {sx0 + sw_s:.1f},{sy0 + sh_s:.1f}"
            scol = theme["primary"] if i == 0 else theme["secondary"]
            parts.append(f'<polygon points="{area}" fill="{scol}" fill-opacity="0.10"/>')
            parts.append(f'<polyline points="{poly}" fill="none" stroke="{scol}" stroke-width="1.8"/>')
    parts.append("</svg>")
    return "".join(parts)


def render_stacked_100_bar(spec: dict[str, Any], theme: dict[str, Any]) -> str:
    """Horizontal stacked cost/UE breakdown bars (supports >100% loss bars with 100% breakeven line)."""
    bars = spec["bars"]  # [{"label": "...", "segments": [{"name": "...", "value": 45, "tone": "cost|fee|profit|loss"}], "end_note": "..."}]
    compact = bool(spec.get("compact", False))
    w = 728
    row_h = 32 if compact else 36
    pad_l = int(spec.get("label_width", 185))
    pad_r = int(spec.get("right_note_width", 135))
    pad_t = 30
    # Pre-scan unique legend items so bottom padding adapts to 1 or 2 rows without right-edge overflow
    tone_colors = {
        "cogs": theme["secondary"],
        "drain": theme["negative"],
        "fee": theme["warning"],
        "traffic": "#7C3AED",
        "profit": theme["positive"],
        "loss": theme["negative"],
        "neutral": "#64748B",
    }
    palette = theme["series"]
    legend_seen: list[tuple[str, str]] = []
    for b in bars:
        for s_i, seg in enumerate(b["segments"]):
            if abs(number(seg["value"])) <= 0.05:
                continue
            col = chart_color(seg.get("color"), tone_colors.get(seg.get("tone", ""), palette[s_i % len(palette)]))
            if (seg["name"], col) not in legend_seen and len(legend_seen) < 8:
                legend_seen.append((seg["name"], col))

    leg_positions: list[tuple[float, int, str, str]] = []
    cur_lx = 12.0
    leg_row = 0
    for name, col in legend_seen:
        item_w = min(60, text_units(name)) * 9.0 + 22.0
        if cur_lx > 12.0 and cur_lx + item_w > w - 12.0:
            leg_row += 1
            cur_lx = 12.0
        leg_positions.append((cur_lx, leg_row, name, col))
        cur_lx += item_w

    pad_b = 26 + leg_row * 15
    h = pad_t + pad_b + len(bars) * row_h
    pw = w - pad_l - pad_r
    if min(pad_l, pad_r) < 0 or pw <= 0:
        raise ValueError("stacked bars require a positive plot width")

    totals = [sum(abs(number(s["value"])) for s in b["segments"]) for b in bars]
    max_x = max(100.0, max(totals) * 1.04)

    def x_len(v: float) -> float:
        return (abs(v) / max_x) * pw

    elems: list[str] = []
    # 100% breakeven vertical reference line when any bar exceeds 100%
    if max_x > 101.0:
        bx100 = pad_l + x_len(100.0)
        elems.append(f'<line x1="{bx100:.1f}" y1="{pad_t - 8}" x2="{bx100:.1f}" y2="{h - pad_b + 4}" stroke="{theme["rule_heavy"]}" stroke-width="1.3" stroke-dasharray="3 2"/>')
        elems.append(f'<text x="{bx100:.1f}" y="14" text-anchor="middle" class="ct-mono" font-size="9.2" font-weight="700" fill="{theme["ink"]}">100% 实收盈亏线</text>')

    for idx, b in enumerate(bars):
        cy = pad_t + idx * row_h + row_h / 2
        elems.append(f'<text x="{pad_l - 8}" y="{cy + 3.8:.1f}" text-anchor="end" class="ct-font" font-size="9.8" font-weight="600" fill="{theme["ink"]}">{short_label(b["label"], (pad_l - 10) / 10)}</text>')
        cur_x = float(pad_l)
        for s_i, seg in enumerate(b["segments"]):
            sv = abs(number(seg["value"]))
            if sv <= 0.05:
                continue
            sw = max(2.0, x_len(sv))
            col = chart_color(seg.get("color"), tone_colors.get(seg.get("tone", ""), palette[s_i % len(palette)]))
            elems.append(f'<rect x="{cur_x:.1f}" y="{cy - 9.5:.1f}" width="{sw:.1f}" height="19" fill="{col}" stroke="{theme["surface"]}" stroke-width="1" rx="2"/>')
            if sw >= 34:
                fg = label_color(col, theme["ink"])
                elems.append(f'<text x="{cur_x + sw / 2:.1f}" y="{cy + 3.5:.1f}" text-anchor="middle" class="ct-mono" font-size="8.8" font-weight="600" fill="{fg}">{fmt_num(number(seg["value"]), 1, "%")}</text>')
            cur_x += sw

        note = str(b.get("end_note", ""))
        if note:
            n_col = theme["negative"] if ("亏" in note or note.startswith("-")) else (theme["positive"] if ("+" in note or "赚" in note) else theme["ink_secondary"])
            elems.append(f'<text x="{cur_x + 6:.1f}" y="{cy + 3.8:.1f}" class="ct-mono" font-size="9.4" font-weight="700" fill="{n_col}">{short_label(note, pad_r / 10)}</text>')

    # Inline compact legend along bottom (auto-wrapped across rows when needed)
    base_leg_y = h - pad_b + 12
    for lx_pos, r_idx, name, col in leg_positions:
        ly_top = base_leg_y + r_idx * 15
        elems.append(f'<rect x="{lx_pos:.1f}" y="{ly_top:.1f}" width="8" height="8" rx="1.5" fill="{col}"/>')
        elems.append(f'<text x="{lx_pos + 11:.1f}" y="{ly_top + 7.5:.1f}" class="ct-font" font-size="8.8" fill="{theme["ink_muted"]}">{short_label(name, 60)}</text>')

    return chart_shell(spec, theme, "".join(elems), width=760, canvas_h=h)


RENDERERS = {
    "combo_bar_line": render_combo_bar_line,
    "waterfall": render_waterfall,
    "marimekko": render_marimekko,
    "tornado": render_tornado,
    "diverging_bar": render_tornado,
    "football_field": render_football_field,
    "quadrant_biplot": render_quadrant_biplot,
    "sankey": render_sankey,
    "slopegraph": render_slopegraph,
    "small_multiples": render_small_multiples,
    "heatmap_matrix": render_heatmap_matrix,
    "odi_opportunity": render_odi_opportunity,
    "kpi_strip": render_kpi_strip,
    "stacked_100_bar": render_stacked_100_bar,
}


def render_single(spec: dict[str, Any], theme_name: str = "executive-navy") -> str:
    theme = THEMES.get(theme_name, THEMES["executive-navy"])
    ctype = spec["chart_type"]
    if ctype not in RENDERERS:
        raise ValueError(f"Unsupported chart_type '{ctype}'. Choose from: {', '.join(RENDERERS)}")
    require_clean_ir(spec)
    try:
        return RENDERERS[ctype](spec, theme)
    except (IndexError, KeyError, ZeroDivisionError, OverflowError, TypeError) as exc:
        raise ValueError(f"invalid or incomplete {ctype} chart data") from exc


def main() -> None:
    parser = argparse.ArgumentParser(description="Render publication-grade consulting SVG charts.")
    parser.add_argument("--spec", required=True, help="JSON file with {'charts': [...]}")
    parser.add_argument("--theme", default="executive-navy", choices=list(THEMES.keys()))
    parser.add_argument("--out-dir", required=True, help="Output directory for .svg files")
    args = parser.parse_args()

    payload = json.loads(input_path(Path(args.spec)).read_text(encoding="utf-8"))
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    charts = payload.get("charts", [])
    for ch in charts:
        cid = ch["id"]
        if not isinstance(cid, str) or not cid or not all(c.isalnum() or c in "_-" for c in cid):
            raise ValueError("chart id must be a filename stem")
        svg = render_single(ch, args.theme)
        (out_dir / f"{cid}.svg").write_text(svg, encoding="utf-8")
    print(f"Rendered {len(charts)} SVG chart(s) with theme '{args.theme}' -> {out_dir}")


if __name__ == "__main__":
    main()


def render_chart_svg(spec: dict[str, Any], persona_id: str = "executive-navy") -> str:
    """Normalize friendly deck-ir chart aliases and render any of the 14 SVG charts."""
    norm = dict(spec)
    if "chart_type" not in norm:
        norm["chart_type"] = norm.get("type", "combo_bar_line")
    if norm["chart_type"] in ("bar", "column"):
        norm["chart_type"] = "combo_bar_line"
    if "categories" not in norm and "labels" in norm:
        norm["categories"] = norm["labels"]
    if norm["chart_type"] in ("tornado", "diverging_bar") and "drivers" not in norm and norm.get("items"):
        base = number(norm.setdefault("base_value", 0))
        norm["drivers"] = [
            {"label": item.get("label", ""), "low_outcome": base + number(item.get("low", 0)),
             "high_outcome": base + number(item.get("high", item.get("value", 0)))}
            for item in norm["items"]
        ]
    if "bar_values" not in norm and "bars" in norm:
        norm["bar_values"] = norm["bars"]
    if "bar_values" not in norm and "values" in norm:
        norm["bar_values"] = norm["values"]
    if "line_values" not in norm and "line" in norm:
        norm["line_values"] = norm["line"]
    if "cagr_badge" not in norm and norm.get("cagr"):
        c = str(norm["cagr"])
        norm["cagr_badge"] = c if "CAGR" in c.upper() else f"CAGR {c}"
    if norm["chart_type"] == "stacked_100_bar" and "bars" not in norm:
        items = norm.get("items") or norm.get("channels") or []
        segs_meta = norm.get("segments") or []
        conv_bars = []
        for it in items:
            lbl = str(it.get("label") or it.get("name") or "")
            if segs_meta:
                s_list = [{"name": str(sm.get("label", sm["key"])), "value": number(it.get(sm["key"], 0)), "tone": sm.get("tone", "")} for sm in segs_meta]
            else:
                keys = [k for k in it.keys() if k not in ("label", "name", "end_note") and isinstance(it[k], (int, float))]
                s_list = [{"name": k, "value": number(it[k])} for k in keys]
            conv_bars.append({"label": lbl, "segments": s_list, "end_note": str(it.get("end_note", ""))})
        norm["bars"] = conv_bars
    if norm["chart_type"] == "waterfall" and "steps" in norm:
        norm["steps"] = [
            {**st, "kind": "total" if st.get("kind") in ("start", "end", "total") else "delta"}
            for st in norm["steps"]
        ]
    return render_single(norm, theme_name=persona_id)
