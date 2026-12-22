#!/usr/bin/env python3
"""
compile_pptx.py — Track A v1.1.0 Native OOXML PowerPoint Compiler for Yuan-PPT.

Architectural & Visual Highlights (v1.1.0):
  - Injects selected persona palette & typography into `ppt/theme/theme1.xml` (`a:clrScheme` & `a:fontScheme`)
  - Eliminates boxy SaaS rectangle grids in favor of publication/boardroom architecture:
      * Split architectural Cover with right-hand native editable Hero Telemetry Panel & 3-column Colophon
      * Asymmetric Executive Summary (Left Hero Verdict KPI Rail + Right Numbered Hairline Ledger)
      * Monumental Top-Ruled KPI Hero Wall + 3-Column Hairline Operating Foundation
      * Publication Three-Line Native Tables (clean light masthead, highlighted lead row, negative-value emphasis)
      * Bilateral Contrast Ledger for Versus / Comparison (zero garish red/green banners)
      * Connected Horizontal Milestone Spine + Phase Matrix for Process Flow
  - 100% native editable shapes, textboxes, tables, speaker notes, and native `<c:chart>` Office charts
"""
from __future__ import annotations

import argparse
import json
import math
import re
import zipfile
from datetime import datetime
from io import BytesIO
from pathlib import Path
from typing import Any

from deck_security import asset_path, parse_package_xml
from prose_gate import input_path, require_clean_ir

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

from lxml import etree
from PIL import Image, ImageDraw
from pptx import Presentation
from pptx.chart.data import CategoryChartData, XyChartData
from xlsxwriter import Workbook
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

import sys

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))

from curation_layouts import render_body_curation_pptx, render_full_slide_curation_pptx  # noqa: E402
from diagram_engine import render_diagram_pptx  # noqa: E402

PERSONAS = json.loads((SKILL_ROOT / "assets" / "themes" / "personas.json").read_text(encoding="utf-8"))

SLIDE_W = 13.333
SLIDE_H = 7.5
MARGIN_X = 0.64
CONTENT_W = SLIDE_W - MARGIN_X * 2


def rgb(hex_color: str) -> RGBColor:
    return RGBColor.from_string(str(hex_color).lstrip("#").upper()[:6])


def hex6(hex_color: str) -> str:
    return str(hex_color).lstrip("#").upper()[:6]


def set_slide_bg(slide, hex_color: str) -> None:
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = rgb(hex_color)


_SUBSTRATE_CACHE: dict[tuple[Any, ...], bytes] = {}


def _hex_to_rgb_tuple(hex_color: str) -> tuple[int, int, int]:
    h = hex6(hex_color)
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _safe_attenuation_py(nx: float, ny: float, safe_boxes: tuple[tuple[float, float, float, float], ...]) -> float:
    min_f = 1.0
    feather = 0.045
    for x0, y0, x1, y1 in safe_boxes:
        dx = (x0 - nx) if nx < x0 else ((nx - x1) if nx > x1 else 0.0)
        dy = (y0 - ny) if ny < y0 else ((ny - y1) if ny > y1 else 0.0)
        if dx == 0.0 and dy == 0.0:
            return 0.12
        d = math.hypot(dx, dy)
        if d < feather:
            u = d / feather
            f = 0.12 + 0.88 * (0.5 - 0.5 * math.cos(math.pi * u))
            if f < min_f:
                min_f = f
    return min_f


def render_pptx_substrate_png(
    w_px: int,
    h_px: int,
    family: str,
    fg_hex: str,
    *,
    mode: str = "full",
    safe_boxes: tuple[tuple[float, float, float, float], ...] = (),
    seed: int = 1,
    bottom_hatch: bool = True,
) -> BytesIO:
    key = (w_px, h_px, family, hex6(fg_hex), mode, safe_boxes, seed, bottom_hatch)
    if key in _SUBSTRATE_CACHE:
        return BytesIO(_SUBSTRATE_CACHE[key])

    im = Image.new("RGBA", (w_px, h_px), (0, 0, 0, 0))
    dr = ImageDraw.Draw(im, "RGBA")
    r_c, g_c, b_c = _hex_to_rgb_tuple(fg_hex)
    sd = seed * 0.73
    t = 7.6 + sd

    if family == "swiss-grid":
        cell = 15 if mode == "horizon" else 16
        cols = math.ceil(w_px / cell)
        rows = math.ceil(h_px / cell)
        for r in range(rows):
            py = r * cell + cell * 0.5
            ny = py / max(h_px, 1)
            if mode == "horizon":
                h_env = ny ** 1.50
            else:
                h_env = 0.28 + 0.72 * (max(0.0, (ny - 0.12) / 0.88) ** 1.35)
            for c in range(cols):
                px = c * cell + cell * 0.5
                nx = px / max(w_px, 1)
                w1 = math.sin(nx * 6.8 + ny * 3.4 - t * 0.65)
                w2 = math.cos(nx * 3.9 - ny * 6.1 + t * 0.42)
                w3 = math.sin((nx + ny) * 9.2 - t * 0.35)
                crest = math.sin(nx * 5.4 - sd * 1.3) * 0.28 + 0.72
                val = ((w1 * 0.42 + w2 * 0.36 + w3 * 0.22) * 0.5 + 0.5) * (0.45 + 0.55 * h_env * crest)
                if ny > 0.68 and mode != "horizon":
                    val += (ny - 0.68) * 0.62 * crest
                if mode == "horizon":
                    val *= ny ** 0.92
                safe = _safe_attenuation_py(nx, ny, safe_boxes)
                eff = val * (0.32 + 0.68 * safe)
                if eff < 0.22:
                    continue
                base_a = 0.26 if mode == "horizon" else 0.35
                a_int = max(6, min(105, int(round(eff * base_a * safe * 255))))
                col_rgba = (r_c, g_c, b_c, a_int)
                ipx, ipy = int(round(px)), int(round(py))
                if eff < 0.36 or safe < 0.28:
                    dr.rectangle([ipx - 1, ipy - 1, ipx + 1, ipy + 1], fill=col_rgba)
                elif eff < 0.50:
                    dr.rectangle([ipx - 3, ipy, ipx + 3, ipy + 1], fill=col_rgba)
                elif eff < 0.64:
                    dr.rectangle([ipx - 3, ipy, ipx + 3, ipy + 1], fill=col_rgba)
                    dr.rectangle([ipx, ipy - 3, ipx + 1, ipy + 3], fill=col_rgba)
                elif eff < 0.78:
                    dr.rectangle([ipx - 3, ipy - 3, ipx + 3, ipy + 3], outline=col_rgba, width=1)
                else:
                    dr.rectangle([ipx - 3, ipy - 3, ipx + 3, ipy + 3], fill=col_rgba)

        line_cnt = 5 if mode == "horizon" else 7
        for li in range(line_cnt):
            base_y = h_px * (0.28 + li * 0.14) if mode == "horizon" else h_px * (0.64 + li * 0.052)
            pts = []
            for x in range(0, w_px + 12, 12):
                nx = x / max(w_px, 1)
                yv = base_y + math.sin(nx * 5.6 + li * 0.55 + sd) * 20.0 + math.cos(nx * 11.2 - sd) * 7.5
                pts.append((x, yv))
            la = int(round((0.06 + li * 0.022) * 255))
            dr.line(pts, fill=(r_c, g_c, b_c, la), width=1)

        if bottom_hatch:
            hy0 = h_px - 9
            dr.line([(0, hy0), (w_px, hy0)], fill=(r_c, g_c, b_c, 58), width=1)
            for hx in range(-12, w_px + 12, 8):
                dr.line([(hx, h_px), (hx + 9, hy0)], fill=(r_c, g_c, b_c, 82), width=2)
    elif family == "architectural-blueprint":
        # Precision vernier scale bottom ticks + isometric wireframe facets + subtle corner crop marks
        base_y = h_px - 12
        step = 12
        for idx_t, x in enumerate(range(30, w_px - 30, step)):
            is_major = idx_t % 10 == 0
            is_mid = idx_t % 5 == 0
            th = 13 if is_major else (8 if is_mid else 4)
            safe = _safe_attenuation_py(x / max(w_px, 1), (base_y - th * 0.5) / max(h_px, 1), safe_boxes)
            al = int(round((0.34 if is_major else (0.22 if is_mid else 0.14)) * safe * 255))
            dr.line([(x, base_y), (x, base_y - th)], fill=(r_c, g_c, b_c, max(8, al)), width=1)
        dr.line([(30, base_y), (w_px - 30, base_y)], fill=(r_c, g_c, b_c, 52), width=1)

        cell_w, cell_h = 68, 36
        y_start = int(h_px * (0.18 if mode == "horizon" else 0.62))
        for gy in range(y_start, h_px - 18, cell_h):
            v_frac = max(0.0, (gy - y_start) / max(1, h_px - y_start))
            for gx in range(36, w_px - 36, cell_w):
                nx = gx / max(w_px, 1)
                crest = math.sin(nx * 5.2 + sd) * 0.35 + 0.65
                safe = _safe_attenuation_py((gx + cell_w * 0.5) / max(w_px, 1), gy / max(h_px, 1), safe_boxes)
                a_f = min(0.24, v_frac * crest * (0.24 if mode == "horizon" else 0.28) * safe)
                if a_f < 0.025:
                    continue
                poly = [
                    (gx, gy),
                    (gx + cell_w // 2, gy - int(cell_h * 0.42)),
                    (gx + cell_w, gy),
                    (gx + cell_w // 2, gy + int(cell_h * 0.42)),
                    (gx, gy),
                ]
                dr.line(poly, fill=(r_c, g_c, b_c, int(round(a_f * 255))), width=1)
        if mode != "horizon":
            m, cl = 18, 20
            ccol = (r_c, g_c, b_c, 128)
            for cx, cy, dx, dy in [
                (m, m, cl, cl),
                (w_px - m, m, -cl, cl),
                (m, h_px - m, cl, -cl),
                (w_px - m, h_px - m, -cl, -cl),
            ]:
                dr.line([(cx, cy), (cx + dx, cy)], fill=ccol, width=2)
                dr.line([(cx, cy), (cx, cy + dy)], fill=ccol, width=2)
    elif family == "zen-washi":
        # Layered Song-Dynasty ink-wash mountain ridges + subtle right-side book margin hairline
        layers = 4 if mode == "horizon" else 6
        for li in range(layers):
            frac = li / max(layers - 1, 1)
            base_line = h_px * (0.34 + frac * 0.48) if mode == "horizon" else h_px * (0.58 + frac * 0.32)
            amp = (28.0 if mode == "horizon" else 42.0) * (1.15 - frac * 0.45)
            crest_pts = []
            for x in range(0, w_px + 14, 14):
                nx = x / max(w_px, 1)
                ridge = (
                    math.sin(nx * (3.1 + li * 0.6) + sd + li * 1.4) * amp
                    + math.cos(nx * (6.8 + li * 0.9) - li * 0.8) * (amp * 0.34)
                    + math.sin(nx * 13.5 + sd * 2.0) * (amp * 0.11)
                )
                crest_pts.append((x, base_line + ridge))
            fill_a = int(round((0.032 if mode == "horizon" else 0.048) * (0.55 + 0.65 * frac) * 255))
            dr.polygon([(0, h_px)] + crest_pts + [(w_px, h_px)], fill=(r_c, g_c, b_c, max(5, fill_a)))
            stroke_a = int(round((0.11 if mode == "horizon" else 0.15) * (0.4 + 0.6 * frac) * 255))
            dr.line(crest_pts, fill=(r_c, g_c, b_c, max(10, stroke_a)), width=1)
        if mode != "horizon":
            rx_line = w_px - 36
            dr.line([(rx_line, 36), (rx_line, h_px - 36)], fill=(r_c, g_c, b_c, 48), width=1)
    elif family == "startup-neo":
        # Modern radial halftone dot-wave mesh
        step = 18
        for r in range(math.ceil(h_px / step)):
            py = r * step + step * 0.5
            ny = py / max(h_px, 1)
            v_env = (ny ** 1.4) if mode == "horizon" else (max(0.0, (ny - 0.18) / 0.82) ** 1.35)
            if v_env < 0.04:
                continue
            for c in range(math.ceil(w_px / step)):
                px = c * step + step * 0.5
                nx = px / max(w_px, 1)
                wave = 0.5 + 0.5 * math.sin(nx * 5.8 - ny * 4.2 + sd * 1.4) * math.cos(nx * 3.1 + ny * 5.4 - t * 0.25)
                bias = 0.35 + 0.65 * (nx ** 0.7)
                safe = _safe_attenuation_py(nx, ny, safe_boxes)
                intensity = v_env * wave * bias * safe
                if intensity < 0.08:
                    continue
                rad = 0.8 + min(2.6, intensity * 3.4)
                al = int(round(min(0.32, intensity * (0.36 if mode == "horizon" else 0.42)) * 255))
                dr.ellipse([px - rad, py - rad, px + rad, py + rad], fill=(r_c, g_c, b_c, max(8, al)))
    else:
        lines = 8 if mode == "horizon" else 13
        for li in range(lines):
            frac = li / max(lines - 1, 1)
            y0 = h_px * (0.18 + frac * 0.76) if mode == "horizon" else h_px * (0.54 + frac * 0.43)
            pts = []
            for x in range(0, w_px + 10, 10):
                nx = x / max(w_px, 1)
                yv = y0 + math.sin(nx * 4.8 + frac * 2.4 + sd) * 24.0 + math.cos(nx * 9.4 - frac * 1.7) * 9.5
                pts.append((x, yv))
            la = int(round((0.13 if mode == "horizon" else 0.17) * (0.4 + 0.6 * frac) * 255))
            dr.line(pts, fill=(r_c, g_c, b_c, la), width=1)

    out = BytesIO()
    im.save(out, format="PNG", optimize=True)
    raw = out.getvalue()
    _SUBSTRATE_CACHE[key] = raw
    return BytesIO(raw)


def add_substrate_layer(
    slide,
    x: float,
    y: float,
    w: float,
    h: float,
    family: str,
    fg_hex: str,
    *,
    mode: str = "full",
    safe_boxes: tuple[tuple[float, float, float, float], ...] = (),
    seed: int = 1,
    bottom_hatch: bool = True,
) -> None:
    dpi = 144
    w_px = max(120, int(round(w * dpi)))
    h_px = max(60, int(round(h * dpi)))
    png_io = render_pptx_substrate_png(
        w_px, h_px, family, fg_hex, mode=mode, safe_boxes=safe_boxes, seed=seed, bottom_hatch=bottom_hatch
    )
    slide.shapes.add_picture(png_io, Inches(x), Inches(y), width=Inches(w), height=Inches(h))


def _strip_shape_shadow(shp) -> None:
    shp.shadow.inherit = False
    a_ns = "http://schemas.openxmlformats.org/drawingml/2006/main"
    eff = shp._element.find(f".//{{{a_ns}}}effectRef")
    if eff is not None:
        eff.set("idx", "0")


def add_rect(slide, x: float, y: float, w: float, h: float, fill_hex: str, border_hex: str | None = None, radius: int = 0):
    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if radius > 0 else MSO_SHAPE.RECTANGLE
    shp = slide.shapes.add_shape(shape_type, Inches(x), Inches(y), Inches(w), Inches(h))
    if radius > 0 and hasattr(shp, "adjustments") and len(shp.adjustments) > 0:
        shp.adjustments[0] = 0.03
    shp.fill.solid()
    shp.fill.fore_color.rgb = rgb(fill_hex)
    if border_hex:
        shp.line.color.rgb = rgb(border_hex)
        shp.line.width = Pt(0.75)
    else:
        shp.line.fill.background()
    _strip_shape_shadow(shp)
    return shp


def add_rule(slide, x: float, y: float, w: float, h_pt: float, color_hex: str):
    """Draw a crisp horizontal or vertical structural rule via thin rectangle (zero-shadow)."""
    h_in = max(h_pt / 72.0, 0.012)
    return add_rect(slide, x, y, w, h_in, color_hex)


def add_vrule(slide, x: float, y: float, h: float, color_hex: str):
    return add_rect(slide, x, y, 0.012, h, color_hex)


CJK_WIDOW_PPTX_RE = re.compile(r"([\u4e00-\u9fff])([\u4e00-\u9fff][，。！？；：）》」』]?)$")


def _no_widow_cjk(line: str) -> str:
    if len(line) >= 6:
        return CJK_WIDOW_PPTX_RE.sub(lambda m: m.group(1) + "\u2060" + m.group(2), line)
    return line


def add_textbox(
    slide,
    x: float,
    y: float,
    w: float,
    h: float,
    text: str,
    size: float,
    color_hex: str,
    *,
    font: str = "Calibri",
    bold: bool = False,
    align: PP_ALIGN = PP_ALIGN.LEFT,
    valign: MSO_ANCHOR = MSO_ANCHOR.TOP,
    line_spacing: float = 1.18,
    margin: float = 0.02,
):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = valign
    tf.margin_left = Inches(margin)
    tf.margin_right = Inches(margin)
    tf.margin_top = Inches(margin * 0.5)
    tf.margin_bottom = Inches(margin * 0.5)
    lines = str(text or "").split("\n")
    for idx, line in enumerate(lines):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.alignment = align
        p.line_spacing = line_spacing
        run = p.add_run()
        run.text = _no_widow_cjk(line)
        run.font.name = font
        run.font.size = Pt(size)
        run.font.bold = bold
        run.font.color.rgb = rgb(color_hex)
    return tb


def resolve_image_placement(image_path: Path, frame_ratio: float, comp: dict[str, Any] | None) -> dict[str, Any]:
    with Image.open(image_path) as im:
        src_w, src_h = im.size
    src_ratio = src_w / max(src_h, 1)
    if not comp or comp.get("fit") != "cover" or not comp.get("protectedRegion"):
        return {"fit": "contain", "src_w": src_w, "src_h": src_h}
    reg = comp["protectedRegion"]
    rx, ry, rw, rh = float(reg["x"]), float(reg["y"]), float(reg["width"]), float(reg["height"])
    cx, cy = rx + rw / 2.0, ry + rh / 2.0
    if src_ratio > frame_ratio:
        visible = frame_ratio / src_ratio
        start = min(max(cx - visible / 2.0, 0.0), 1.0 - visible)
        safe = rw <= visible and rx >= start - 1e-6 and rx + rw <= start + visible + 1e-6
        if safe:
            return {"fit": "cover", "axis": "x", "start": start, "extent": visible, "src_w": src_w, "src_h": src_h}
    else:
        visible = src_ratio / frame_ratio
        start = min(max(cy - visible / 2.0, 0.0), 1.0 - visible)
        safe = rh <= visible and ry >= start - 1e-6 and ry + rh <= start + visible + 1e-6
        if safe:
            return {"fit": "cover", "axis": "y", "start": start, "extent": visible, "src_w": src_w, "src_h": src_h}
    return {"fit": "contain", "src_w": src_w, "src_h": src_h}


def place_protected_image(slide, image_path: Path, x: float, y: float, w: float, h: float, comp: dict[str, Any] | None) -> None:
    pl = resolve_image_placement(image_path, w / max(h, 0.01), comp)
    if pl["fit"] == "cover":
        pic = slide.shapes.add_picture(str(image_path), Inches(x), Inches(y), width=Inches(w), height=Inches(h))
        if pl["axis"] == "x":
            pic.crop_left = pl["start"]
            pic.crop_right = max(0.0, 1.0 - pl["start"] - pl["extent"])
        else:
            pic.crop_top = pl["start"]
            pic.crop_bottom = max(0.0, 1.0 - pl["start"] - pl["extent"])
    else:
        scale = min(w / pl["src_w"], h / pl["src_h"])
        dw, dh = pl["src_w"] * scale, pl["src_h"] * scale
        slide.shapes.add_picture(
            str(image_path),
            Inches(x + (w - dw) / 2.0),
            Inches(y + (h - dh) / 2.0),
            width=Inches(dw),
            height=Inches(dh),
        )


def extract_cover_teasers(slides: list[dict[str, Any]]) -> list[dict[str, str]]:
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


def add_header_and_footer(slide, s: dict[str, Any], meta: dict[str, Any], persona: dict[str, Any], idx: int, total: int, source_map: dict[str, dict[str, Any]], base_dir: Path | None = None) -> float:
    chrome_mode = str(meta.get("chrome_mode") or persona.get("chrome_mode") or "consulting")
    is_clean = chrome_mode == "editorial-clean"

    if is_clean and (s.get("display_en") or s.get("brand_logo")):
        if s.get("brand_logo") and base_dir and asset_path(base_dir, str(s["brand_logo"])).is_file():
            place_protected_image(slide, asset_path(base_dir, str(s["brand_logo"])), MARGIN_X, 0.36, 2.35, 0.56, None)
        else:
            add_textbox(slide, MARGIN_X - 0.03, 0.28, 6.4, 0.78, str(s.get("display_en") or ""), 44.0, persona["ink"], font=persona["font_head_pptx"], margin=0)
        zh_x = MARGIN_X
        if s.get("inline_logo") and base_dir and asset_path(base_dir, str(s["inline_logo"])).is_file():
            place_protected_image(slide, asset_path(base_dir, str(s["inline_logo"])), MARGIN_X, 1.13, 1.05, 0.24, None)
            zh_x = MARGIN_X + 1.14
        add_textbox(slide, zh_x, 1.08, 8.45 - (zh_x - MARGIN_X), 0.44, str(s.get("action_title", "")), 16.5 if s.get("inline_logo") else 18.0, persona["muted"], font=persona["font_body_pptx"], bold=True, margin=0)

        rk = str(s.get("kicker") or s.get("section") or "")
        if rk:
            add_textbox(slide, SLIDE_W - MARGIN_X - 5.2, 0.36, 5.2, 0.24, rk, 10.5, persona["muted"], font=persona["font_body_pptx"], align=PP_ALIGN.RIGHT, margin=0)
        if s.get("date_badge"):
            add_textbox(slide, SLIDE_W - MARGIN_X - 5.2, 0.60, 5.2, 0.22, str(s["date_badge"]), 10.0, persona["muted"], font=persona["font_body_pptx"], align=PP_ALIGN.RIGHT, margin=0)
        if s.get("subtitle"):
            sub_y = 0.84 if s.get("date_badge") else 0.64
            add_textbox(slide, SLIDE_W - MARGIN_X - 5.4, sub_y, 5.4, 0.68, str(s["subtitle"]), 12.0, persona["ink"], font=persona["font_body_pptx"], align=PP_ALIGN.RIGHT, line_spacing=1.28, margin=0)

        add_rule(slide, MARGIN_X, 1.66, CONTENT_W, 0.75, persona["border"])
        brand_mark = str(meta.get("brand_mark") or "")
        if brand_mark:
            add_textbox(slide, MARGIN_X, 7.02, 2.0, 0.28, brand_mark, 12.5, persona["ink"], font=persona["font_head_pptx"], bold=True, margin=0)
        add_textbox(slide, SLIDE_W - MARGIN_X - 1.8, 7.04, 1.8, 0.24, f"{idx:02d} / {total:02d}", 9.5, persona["muted"], font=persona["font_body_pptx"], align=PP_ALIGN.RIGHT, margin=0)
        return 1.84

    kicker = str(s.get("kicker") or s.get("section") or s.get("role", "").upper()).upper()
    ev = None if is_clean else s.get("evidence_type")
    ev_badge = {"fact": "FACT · 实证", "observation": "OBS · 观察", "inference": "INF · 推演", "illustrative": "ILLUSTRATIVE · 示意"}.get(ev, "")
    top_right = f"{ev_badge}   |   {idx:02d} / {total:02d}" if ev_badge else f"{idx:02d} / {total:02d}"

    # Eyebrow accent square + kicker
    add_rect(slide, MARGIN_X, 0.34, 0.09, 0.09, persona["accent"])
    add_textbox(slide, MARGIN_X + 0.16, 0.28, 7.8, 0.26, kicker, 9.5, persona["accent"], font=persona["font_body_pptx"], bold=True, margin=0)
    add_textbox(slide, SLIDE_W - MARGIN_X - 4.0, 0.28, 4.0, 0.26, top_right, 9.5, persona["muted"], font=persona["font_body_pptx"], align=PP_ALIGN.RIGHT, margin=0)

    # Strong publication header rule
    add_rule(slide, MARGIN_X, 0.58, CONTENT_W, 1.4, persona["ink"])

    title = str(s.get("action_title", ""))
    t_size = 22.5 if len(title) <= 28 else 20.0
    add_textbox(slide, MARGIN_X, 0.68, CONTENT_W, 0.72, title, t_size, persona["ink"], font=persona["font_head_pptx"], bold=True, line_spacing=1.14, margin=0)

    body_top = 1.48
    if s.get("subtitle"):
        add_textbox(slide, MARGIN_X, 1.40, CONTENT_W, 0.32, str(s["subtitle"]), 12.0, persona["muted"], font=persona["font_body_pptx"], margin=0)
        body_top = 1.78

    # Left-ruled editorial takeaway strip (Swiss family uses solid accent block!)
    takeaway = str(s.get("takeaway") or "").strip()
    is_swiss = persona.get("layout_family") == "swiss-grid"
    if takeaway:
        if is_swiss:
            add_rect(slide, MARGIN_X, 6.42, CONTENT_W, 0.48, "#0B0F19")
            add_rect(slide, MARGIN_X, 6.42, 0.07, 0.48, persona["accent"])
            add_textbox(slide, MARGIN_X + 0.18, 6.46, 1.50, 0.40, "CORE VERDICT", 9.0, "#93C5FD", font=persona["font_body_pptx"], bold=True, valign=MSO_ANCHOR.MIDDLE, margin=0)
            add_textbox(slide, MARGIN_X + 1.72, 6.46, CONTENT_W - 1.88, 0.40, takeaway, 11.5, "#F8FAFC", font=persona["font_body_pptx"], bold=True, valign=MSO_ANCHOR.MIDDLE, margin=0)
        else:
            add_rect(slide, MARGIN_X, 6.42, CONTENT_W, 0.48, persona["surface2"])
            add_rect(slide, MARGIN_X, 6.42, 0.06, 0.48, persona["accent"])
            add_textbox(slide, MARGIN_X + 0.18, 6.46, 1.45, 0.40, "CORE VERDICT", 9.0, persona["accent"], font=persona["font_body_pptx"], bold=True, valign=MSO_ANCHOR.MIDDLE, margin=0)
            add_textbox(slide, MARGIN_X + 1.66, 6.46, CONTENT_W - 1.82, 0.40, takeaway, 11.5, persona["ink"], font=persona["font_body_pptx"], bold=True, valign=MSO_ANCHOR.MIDDLE, margin=0)

    add_rule(slide, MARGIN_X, 6.98, CONTENT_W, 0.75, persona["border"])
    src_labels = [f"[{ref_id}] {source_map[ref_id].get('title', '')}" for ref_id in (s.get("source_ids") or []) if ref_id in source_map]
    foot_left = "来源：" + "；".join(src_labels[:3]) if src_labels else ("示意数据 · 仅供结构推演" if ev == "illustrative" else "")
    foot_right = str(meta.get("author") or meta.get("date") or "")
    add_textbox(slide, MARGIN_X, 7.04, CONTENT_W - 2.9, 0.28, foot_left, 8.8, persona["muted"], font=persona["font_body_pptx"], margin=0)
    if foot_right:
        add_textbox(slide, SLIDE_W - MARGIN_X - 2.8, 7.04, 2.8, 0.28, foot_right, 8.8, persona["muted"], font=persona["font_body_pptx"], align=PP_ALIGN.RIGHT, margin=0)

    return body_top


def add_native_table(slide, x: float, y: float, w: float, h: float, headers: list[str], rows: list[list[Any]], persona: dict[str, Any], highlight_row: int | None = None) -> None:
    ncols = max(len(headers), 1)
    nrows = len(rows) + 1
    # Publication 3-line framing rules above and below native table
    add_rule(slide, x, y - 0.02, w, 2.0, persona["ink"])
    tbl_shape = slide.shapes.add_table(nrows, ncols, Inches(x), Inches(y), Inches(w), Inches(h))
    tbl = tbl_shape.table
    first_w = min(w * 0.26, 3.3)
    rem_w = (w - first_w) / max(ncols - 1, 1)
    tbl.columns[0].width = Inches(first_w if ncols > 1 else w)
    for c in range(1, ncols):
        tbl.columns[c].width = Inches(rem_w)

    for c, htext in enumerate(headers):
        cell = tbl.cell(0, c)
        cell.fill.solid()
        cell.fill.fore_color.rgb = rgb(persona["surface2"])
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        p = cell.text_frame.paragraphs[0]
        p.alignment = PP_ALIGN.LEFT if c == 0 else PP_ALIGN.RIGHT
        r = p.add_run()
        r.text = str(htext)
        r.font.name = persona["font_body_pptx"]
        r.font.size = Pt(11.0)
        r.font.bold = True
        r.font.color.rgb = rgb(persona["muted"])

    for r_idx, row in enumerate(rows, 1):
        is_hl = highlight_row is not None and (r_idx - 1) == highlight_row
        row_str = " ".join(str(v) for v in row)
        is_neg_row = any(k in row_str for k in ("止损", "退出", "暂停"))
        bg_hex = persona["surface2"] if is_hl else (persona["surface"] if r_idx % 2 == 1 else persona["bg"])
        for c in range(ncols):
            val = str(row[c] if c < len(row) else "").strip()
            cell = tbl.cell(r_idx, c)
            cell.fill.solid()
            cell.fill.fore_color.rgb = rgb(bg_hex)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            p = cell.text_frame.paragraphs[0]
            p.alignment = PP_ALIGN.LEFT if c == 0 else PP_ALIGN.RIGHT
            run = p.add_run()
            run.text = f"0{r_idx}  {val}" if c == 0 else val
            run.font.name = persona["font_body_pptx"]
            run.font.size = Pt(12.0)
            run.font.bold = is_hl or c == 0 or val.startswith("-") or is_neg_row
            if val.startswith("-") or (is_neg_row and c == ncols - 1):
                run.font.color.rgb = rgb(persona["negative"])
            elif is_hl and c in (0, ncols - 1):
                run.font.color.rgb = rgb(persona["accent"])
            else:
                run.font.color.rgb = rgb(persona["ink"])

    add_rule(slide, x, y + h, w, 1.6, persona["ink"])
    if highlight_row is not None and 0 <= highlight_row < len(rows):
        row_h = h / nrows
        add_rect(slide, x, y + row_h * (highlight_row + 1), 0.06, row_h, persona["accent"])


class LiteralChartWorkbook:
    """Keep labels as text and exclude the build clock from the chart workbook."""

    @property
    def xlsx_blob(self):
        stream = BytesIO()
        with Workbook(stream, {"in_memory": True, "strings_to_formulas": False, "strings_to_urls": False}) as workbook:
            workbook.set_properties({"created": datetime(2000, 1, 1)})
            sheet = workbook.add_worksheet()
            # Bypass all string inference, including array formula syntax.
            sheet.add_write_handler(str, type(sheet).write_string)
            self._workbook_writer._populate_worksheet(workbook, sheet)
        return stable_archive(stream)


class LiteralCategoryChartData(LiteralChartWorkbook, CategoryChartData):
    pass


class LiteralXyChartData(LiteralChartWorkbook, XyChartData):
    pass


def add_native_chart(slide, x: float, y: float, w: float, h: float, chart_spec: dict[str, Any], persona: dict[str, Any]) -> None:
    ctype = str(chart_spec.get("type") or chart_spec.get("chart_type") or "combo_bar_line").lower()
    series_colors = persona["series"]

    cy = y
    add_rect(slide, x, cy, 0.42, 0.04, persona["accent"])
    add_rule(slide, x + 0.42, cy + 0.015, w - 0.42, 0.75, persona["border"])
    cy += 0.10
    if chart_spec.get("action_title"):
        add_textbox(slide, x, cy, w, 0.34, str(chart_spec["action_title"]), 13.5, persona["ink"], font=persona["font_head_pptx"], bold=True, margin=0)
        cy += 0.34
    if chart_spec.get("subtitle"):
        add_textbox(slide, x, cy, w, 0.24, str(chart_spec["subtitle"]), 9.5, persona["muted"], font=persona["font_body_pptx"], margin=0)
        cy += 0.26
    ch = max(h - (cy - y), 1.8)

    if ctype in ("combo_bar_line", "bar", "column", "grouped_bar", "line"):
        cats = [str(c) for c in (chart_spec.get("categories") or chart_spec.get("labels") or [])]
        cd = LiteralCategoryChartData()
        cd.categories = cats
        bars = chart_spec.get("bars") or chart_spec.get("bar_values")
        if bars:
            cd.add_series(str(chart_spec.get("bar_label") or "主指标"), [float(v) for v in bars])
        elif chart_spec.get("series"):
            for s_item in chart_spec["series"][:4]:
                cd.add_series(str(s_item.get("name", "Series")), [float(v) for v in s_item.get("values", [])])
        elif chart_spec.get("values"):
            cd.add_series(str(chart_spec.get("label") or "数值"), [float(v) for v in chart_spec["values"]])

        xl_type = XL_CHART_TYPE.LINE_MARKERS if ctype == "line" else XL_CHART_TYPE.COLUMN_CLUSTERED
        line_raw = [float(v) if v is not None else None for v in (chart_spec.get("line") or chart_spec.get("line_values") or [])]
        has_combo_line = (ctype == "combo_bar_line") and any(v is not None for v in line_raw) and len(line_raw) == len(cats) and len(cats) >= 2
        cagr_txt = str(chart_spec.get("cagr") or chart_spec.get("cagr_badge") or "").strip()
        if cagr_txt and "CAGR" not in cagr_txt.upper():
            cagr_txt = f"CAGR {cagr_txt}"

        band_h = 0.98 if has_combo_line else 0.0
        chart_y = cy + band_h
        chart_h = max(ch - band_h, 1.70)

        if has_combo_line:
            valid_pts = [(i, v) for i, v in enumerate(line_raw) if v is not None]
            vmin_l = min(v for _, v in valid_pts)
            vmax_l = max(v for _, v in valid_pts)
            span_l = max(vmax_l - vmin_l, 1.0)
            px_l = x + 0.46
            px_w = max(w - 0.72, 1.6)
            step_x = px_w / len(cats)
            if cagr_txt:
                pill_w = 1.48
                pill_x = px_l + (px_w - pill_w) / 2.0
                add_rule(slide, pill_x - 0.42, cy + 0.13, 0.38, 0.75, persona["border"])
                add_rule(slide, pill_x + pill_w + 0.04, cy + 0.13, 0.38, 0.75, persona["border"])
                add_rect(slide, pill_x, cy + 0.01, pill_w, 0.24, persona["surface2"], persona["accent"])
                add_textbox(slide, pill_x, cy + 0.01, pill_w, 0.24, cagr_txt, 8.8, persona["accent"], font=persona["font_body_pptx"], bold=True, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE, margin=0)
            line_col = "#FBBF24" if persona.get("bg", "").upper() in ("#0F1A2C", "#0B0F17", "#111827") else persona["warning"]
            coords: list[tuple[float, float, float]] = []
            y_top_band = cy + (0.50 if cagr_txt else 0.24)
            y_span_band = 0.30
            for idx_pt, val_pt in valid_pts:
                cx_pt = px_l + step_x * (idx_pt + 0.5)
                norm = (val_pt - vmin_l) / span_l if vmax_l > vmin_l else 0.5
                cy_pt = y_top_band + (1.0 - norm) * y_span_band
                coords.append((cx_pt, cy_pt, val_pt))
            for idx_seg in range(len(coords) - 1):
                x1_c, y1_c, _ = coords[idx_seg]
                x2_c, y2_c, _ = coords[idx_seg + 1]
                from pptx.enum.shapes import MSO_CONNECTOR
                conn = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1_c), Inches(y1_c), Inches(x2_c), Inches(y2_c))
                conn.line.color.rgb = rgb(line_col)
                conn.line.width = Pt(2.0)
            for cx_pt, cy_pt, val_pt in coords:
                dot = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(cx_pt - 0.055), Inches(cy_pt - 0.055), Inches(0.11), Inches(0.11))
                dot.fill.solid()
                dot.fill.fore_color.rgb = rgb(persona["surface"])
                dot.line.color.rgb = rgb(line_col)
                dot.line.width = Pt(1.75)
                dot.shadow.inherit = False
                add_textbox(slide, cx_pt - 0.34, cy_pt - 0.24, 0.68, 0.18, f"{val_pt:.1f}%", 8.5, line_col, font=persona["font_body_pptx"], bold=True, align=PP_ALIGN.CENTER, margin=0)
            line_lbl = str(chart_spec.get("line_label") or "YoY %")
            legend_y = cy + 0.02 if cagr_txt else chart_y - 0.22
            add_textbox(slide, x + w - 1.35, legend_y, 1.35, 0.20, line_lbl, 8.2, line_col, font=persona["font_body_pptx"], bold=True, align=PP_ALIGN.RIGHT, margin=0)

        chart_frame = slide.shapes.add_chart(xl_type, Inches(x), Inches(chart_y), Inches(w), Inches(chart_h), cd)
        chart = chart_frame.chart
        chart.has_title = False
        chart.has_legend = len(chart.series) > 1
        if chart.has_legend:
            chart.legend.position = XL_LEGEND_POSITION.BOTTOM
            chart.legend.font.size = Pt(9.5)
            chart.legend.font.color.rgb = rgb(persona["muted"])
        plot = chart.plots[0]
        plot.has_data_labels = True
        dl = plot.data_labels
        dl.font.size = Pt(10.0)
        dl.font.bold = True
        dl.font.color.rgb = rgb(persona["ink"])
        if ctype != "line":
            dl.position = XL_LABEL_POSITION.OUTSIDE_END
        for si, ser in enumerate(chart.series):
            c_hex = series_colors[si % len(series_colors)]
            if ctype == "line":
                ser.format.line.color.rgb = rgb(c_hex)
                ser.format.line.width = Pt(2.2)
            else:
                ser.format.fill.solid()
                ser.format.fill.fore_color.rgb = rgb(c_hex)
        _style_axes(chart, persona)
        return

    if ctype == "stacked_100_bar":
        items = chart_spec.get("items") or chart_spec.get("channels") or []
        segs = chart_spec.get("segments") or []
        cd = LiteralCategoryChartData()
        cd.categories = [str(it.get("label") or it.get("name") or "") for it in items]
        if chart_spec.get("bars") and not items:
            bars = chart_spec["bars"]
            cd.categories = [str(bar["label"]) for bar in bars]
            names = dict.fromkeys(str(seg["name"]) for bar in bars for seg in bar["segments"])
            for name in names:
                cd.add_series(name, [sum(float(seg["value"]) for seg in bar["segments"]
                                         if str(seg["name"]) == name) for bar in bars])
        elif segs:
            for seg in segs:
                k = seg["key"]
                cd.add_series(str(seg.get("label", k)), [float(it.get(k, 0)) for it in items])
        else:
            keys = sorted({k for it in items for k in it.keys() if k not in ("label", "name") and isinstance(it[k], (int, float))})
            for k in keys:
                cd.add_series(k, [float(it.get(k, 0)) for it in items])
        chart_frame = slide.shapes.add_chart(XL_CHART_TYPE.BAR_STACKED, Inches(x), Inches(cy), Inches(w), Inches(ch), cd)
        chart = chart_frame.chart
        chart.has_title = False
        chart.has_legend = True
        chart.legend.position = XL_LEGEND_POSITION.BOTTOM
        chart.legend.font.size = Pt(9.0)
        chart.legend.font.color.rgb = rgb(persona["muted"])
        plot = chart.plots[0]
        plot.has_data_labels = True
        plot.data_labels.position = XL_LABEL_POSITION.CENTER
        plot.data_labels.font.size = Pt(9.0)
        plot.data_labels.font.color.rgb = rgb("#FFFFFF")
        for si, ser in enumerate(chart.series):
            ser.format.fill.solid()
            ser.format.fill.fore_color.rgb = rgb(series_colors[si % len(series_colors)])
        _style_axes(chart, persona)
        return

    if ctype in ("tornado", "diverging_bar"):
        items = chart_spec.get("items") or []
        if not items and chart_spec.get("drivers"):
            base = float(chart_spec.get("base_value", 0))
            items = [{"label": d["label"], "low": float(d["low_outcome"]) - base,
                      "high": float(d["high_outcome"]) - base} for d in chart_spec["drivers"]]
        cd = LiteralCategoryChartData()
        cd.categories = [str(it.get("label", "")) for it in items]
        if any("low" in it and "high" in it for it in items):
            cd.add_series("下行冲击", [float(it.get("low", 0)) for it in items])
            cd.add_series("上行增益", [float(it.get("high", 0)) for it in items])
        else:
            cd.add_series("变动幅度", [float(it.get("value", 0)) for it in items])
        chart_frame = slide.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(x), Inches(cy), Inches(w), Inches(ch), cd)
        chart = chart_frame.chart
        chart.has_title = False
        chart.has_legend = len(chart.series) > 1
        plot = chart.plots[0]
        plot.has_data_labels = True
        plot.data_labels.font.size = Pt(9.5)
        plot.data_labels.font.color.rgb = rgb(persona["ink"])
        colors = [persona["negative"], persona["positive"]] if len(chart.series) == 2 else [persona["accent"]]
        for si, ser in enumerate(chart.series):
            ser.format.fill.solid()
            ser.format.fill.fore_color.rgb = rgb(colors[si % len(colors)])
        _style_axes(chart, persona)
        return

    if ctype == "quadrant_biplot":
        pts = chart_spec.get("points") or []
        xd = LiteralXyChartData()
        s0 = xd.add_series(str(chart_spec.get("series_label") or "定位分布"))
        for pt in pts:
            s0.add_data_point(float(pt.get("x", 0)), float(pt.get("y", 0)))
        chart_frame = slide.shapes.add_chart(XL_CHART_TYPE.XY_SCATTER, Inches(x), Inches(cy), Inches(w), Inches(ch), xd)
        chart = chart_frame.chart
        chart.has_title = False
        chart.has_legend = False
        _style_axes(chart, persona)
        return

    if ctype == "waterfall":
        steps = chart_spec.get("steps") or []
        if not steps:
            return
        n = len(steps)
        running = 0.0
        bars_geom: list[tuple[str, float, float, float, str]] = []
        for st in steps:
            val = float(st.get("value", 0))
            kind = st.get("kind", "delta")
            if kind in ("start", "total", "end"):
                lo, hi = (0.0, val) if val >= 0 else (val, 0.0)
                running = val
                col = persona["accent"]
            else:
                lo = min(running, running + val)
                hi = max(running, running + val)
                running += val
                col = persona["positive"] if val >= 0 else persona["negative"]
            bars_geom.append((str(st.get("label", "")), lo, hi, val, col))
        vmax = max(max(b[2] for b in bars_geom), 1.0)
        vmin = min(min(b[1] for b in bars_geom), 0.0)
        span = max(vmax - vmin, 1.0)
        top_pad = 0.36
        plot_top = cy + top_pad
        plot_h = max(ch - top_pad - 0.56, 1.2)
        slot_w = w / max(n, 1)
        bar_w = min(slot_w * 0.54, 0.92)
        add_rule(slide, x, plot_top + plot_h, w, 1.2, persona["ink"])
        for i, (lbl, lo, hi, val, col) in enumerate(bars_geom):
            bx = x + i * slot_w + (slot_w - bar_w) / 2.0
            top_y = plot_top + (vmax - hi) / span * plot_h
            bh = max((hi - lo) / span * plot_h, 0.08)
            add_rect(slide, bx, top_y, bar_w, bh, col)
            val_str = f"{val:+.1f}" if (0 < i < n - 1 and steps[i].get("kind", "delta") == "delta") else f"{val:.1f}"
            lbl_col = col if (0 < i < n - 1) else persona["ink"]
            add_textbox(slide, bx - 0.16, top_y - 0.28, bar_w + 0.32, 0.24, val_str, 10.0, lbl_col, font=persona["font_body_pptx"], bold=True, align=PP_ALIGN.CENTER, margin=0)
            add_textbox(slide, x + i * slot_w, plot_top + plot_h + 0.08, slot_w, 0.42, lbl, 9.5, persona["muted"], font=persona["font_body_pptx"], align=PP_ALIGN.CENTER, margin=0)
            if i < n - 1:
                conn_y = plot_top + (vmax - (hi if val >= 0 or steps[i].get("kind") in ("start", "total") else lo)) / span * plot_h
                add_rule(slide, bx + bar_w, conn_y, slot_w - bar_w, 0.6, persona["border"])
        return

    if ctype == "heatmap_matrix":
        cols = chart_spec.get("col_labels") or []
        rows_lbl = chart_spec.get("row_labels") or []
        vals = chart_spec.get("values") or chart_spec.get("matrix") or []
        headers = [str(chart_spec.get("corner_label", "维度"))] + [str(c) for c in cols]
        rows = [[rows_lbl[i] if i < len(rows_lbl) else f"R{i+1}"] + [str(v) for v in row] for i, row in enumerate(vals)]
        add_native_table(slide, x, cy, w, ch, headers, rows, persona)
        return

    # Preserve source values in an editable table for SVG-only plot types.
    rows = []
    if ctype == "marimekko" and chart_spec.get("columns"):
        headers = ["类别", "规模", "分组", "占比"]
        rows = [[c["label"], c["size"], seg["name"], seg["share"]]
                for c in chart_spec["columns"] for seg in c["segments"]]
    elif ctype == "sankey" and chart_spec.get("stages"):
        names = {node["id"]: node["label"] for stage in chart_spec["stages"] for node in stage}
        headers = ["源节点", "去向节点", "流量"]
        rows = [[names[link["source"]], names[link["target"]], link["value"]]
                for link in chart_spec["links"]]
    elif ctype == "football_field" and chart_spec.get("methods"):
        headers = ["方法", "下限", "中值", "上限"]
        rows = [[m["label"], m["low"], m.get("mid", ""), m["high"]] for m in chart_spec["methods"]]
    elif ctype == "slopegraph" and chart_spec.get("series"):
        headers = ["项目", chart_spec["left_period"], chart_spec["right_period"]]
        rows = [[s["name"], s["start"], s["end"]] for s in chart_spec["series"]]
    elif ctype == "small_multiples" and chart_spec.get("panels"):
        headers = ["项目", *chart_spec["categories"]]
        rows = [[panel["name"], *panel["values"]] for panel in chart_spec["panels"]]
    elif ctype == "odi_opportunity" and chart_spec.get("outcomes"):
        headers = ["目标", "重要度", "满意度", "机会分"]
        rows = [[o["outcome"], o["importance"], o["satisfaction"], o.get("opportunity_score", "")]
                for o in chart_spec["outcomes"]]
    elif ctype == "kpi_strip" and chart_spec.get("kpis"):
        headers = ["指标", "数值", "变化", "趋势"]
        rows = [[k["label"], k["value"], k.get("delta", ""), " → ".join(map(str, k.get("sparkline", [])))]
                for k in chart_spec["kpis"]]
    elif chart_spec.get("items"):
        headers = ["项目", "主数值", "辅助说明"]
        for it in chart_spec["items"][:6]:
            rows.append([it.get("label") or it.get("name") or "", it.get("value") or it.get("high") or it.get("importance") or "", it.get("note") or it.get("satisfaction") or ""])
    elif chart_spec.get("flows"):
        headers = ["源节点", "去向节点", "流量规模"]
        for fl in chart_spec["flows"][:6]:
            rows.append([fl.get("source", ""), fl.get("target", ""), fl.get("value", "")])
    else:
        headers = ["指标", "数值"]
        rows = [["数据项", str(chart_spec.get("summary") or "见同源 HTML 矢量图")]]
    add_native_table(slide, x, cy, w, ch, headers, rows, persona)


def _style_axes(chart, persona: dict[str, Any]) -> None:
    try:
        ca = chart.category_axis
        ca.tick_labels.font.size = Pt(9.5)
        ca.tick_labels.font.color.rgb = rgb(persona["muted"])
        ca.has_major_gridlines = False
    except Exception:
        pass
    try:
        va = chart.value_axis
        va.tick_labels.font.size = Pt(9.0)
        va.tick_labels.font.color.rgb = rgb(persona["muted"])
        va.has_major_gridlines = True
        va.major_gridlines.format.line.color.rgb = rgb(persona["border"])
    except Exception:
        pass


def render_slide_body(slide, s: dict[str, Any], meta: dict[str, Any], persona: dict[str, Any], idx: int, total: int, source_map: dict[str, dict[str, Any]], base_dir: Path, all_slides: list[dict[str, Any]]) -> None:
    if render_full_slide_curation_pptx(slide, s, meta, persona, idx, total, base_dir, add_textbox, add_rect, add_rule, set_slide_bg):
        return
    role = s.get("role", "executive_summary")
    family = persona.get("layout_family") or "boardroom-editorial"
    is_swiss = family == "swiss-grid"
    is_clean = str(meta.get("chrome_mode") or persona.get("chrome_mode") or "consulting") == "editorial-clean"

    if role == "cover":
        set_slide_bg(slide, persona["cover_bg"])
        add_substrate_layer(
            slide, 0, 0, SLIDE_W, SLIDE_H, family, "#FFFFFF",
            mode="full",
            safe_boxes=((0.05, 0.17, 0.58, 0.76), (0.62, 0.17, 0.95, 0.75), (0.05, 0.81, 0.95, 0.92)),
            seed=idx,
            bottom_hatch=is_swiss,
        )
        c_acc = persona.get("cover_accent") or persona["accent"]
        add_rect(slide, 0, 0, SLIDE_W, 0.08, c_acc)
        kicker = str(s.get("kicker") or "EXECUTIVE PRESENTATION").upper()
        add_rect(slide, 0.76, 0.56, 0.10, 0.10, c_acc)
        add_textbox(slide, 0.94, 0.50, 8.2, 0.30, kicker, 10.5, c_acc, font=persona["font_body_pptx"], bold=True, margin=0)
        add_textbox(slide, SLIDE_W - 3.6, 0.50, 2.84, 0.30, f"BRIEFING · {idx:02d} / {total:02d}", 10.0, persona["cover_muted"], font=persona["font_body_pptx"], align=PP_ALIGN.RIGHT, margin=0)
        add_rule(slide, 0.76, 0.88, SLIDE_W - 1.52, 0.75, persona["border"])

        # Left architectural headline zone (7.3 in wide)
        add_textbox(slide, 0.76, 1.38, 7.2, 0.28, str(meta.get("author") or "RESEARCH BRIEFING").upper(), 9.5, persona["cover_muted"], font=persona["font_body_pptx"], bold=True, margin=0)
        add_textbox(slide, 0.76, 1.78, 7.25, 2.25, str(s.get("action_title") or meta.get("title", "")), 36.0, persona["cover_ink"], font=persona["font_head_pptx"], bold=True, line_spacing=1.14, margin=0)
        add_rect(slide, 0.76, 4.18, 0.85, 0.045, c_acc)
        sub = str(s.get("subtitle") or meta.get("subtitle") or "")
        if sub:
            add_textbox(slide, 0.76, 4.42, 7.1, 1.15, sub, 15.5, persona["cover_muted"], font=persona["font_body_pptx"], line_spacing=1.35, margin=0)

        # Right Hero Telemetry Panel (native editable KPIs + architectural bar motif)
        rx = 8.42
        rw = SLIDE_W - 0.76 - rx
        add_vrule(slide, rx - 0.26, 1.32, 4.45, persona["border"])
        add_textbox(slide, rx, 1.36, rw, 0.28, "KEY ANCHORS · 核心量化锚点", 9.5, c_acc, font=persona["font_body_pptx"], bold=True, margin=0)
        teasers = s.get("kpis") or extract_cover_teasers(all_slides)
        if teasers:
            ky = 1.82
            for tk in teasers[:3]:
                add_rule(slide, rx, ky, rw, 1.5, c_acc)
                add_textbox(slide, rx, ky + 0.10, rw, 0.26, str(tk.get("label", "")), 10.0, persona["cover_muted"], font=persona["font_body_pptx"], margin=0)
                add_textbox(slide, rx, ky + 0.36, rw, 0.56, str(tk.get("value", "")), 25.0, persona["cover_ink"], font=persona["font_head_pptx"], bold=True, margin=0)
                ky += 1.22
        else:
            add_rule(slide, rx, 1.86, rw, 1.5, c_acc)
            add_textbox(slide, rx, 2.06, rw, 1.60, str(meta.get("decision_goal") or ""), 16.0, persona["cover_ink"], font=persona["font_body_pptx"], margin=0)

        # Bottom 3-column metadata colophon
        add_rule(slide, 0.76, 6.12, SLIDE_W - 1.52, 0.75, persona["border"])
        basis_lbl = "BASIS · 依据基准" if is_clean else "BASIS · 审计基准"
        cols_meta = [
            ("AUDIENCE · 汇报对象", str(meta.get("audience") or "核心受众")),
            ("DECISION · 核心目标", str(meta.get("decision_goal") or "关键方案审议")),
            (basis_lbl, f"{len(source_map)} 项来源 · {meta.get('date') or ''}".strip(" ·") if source_map else str(meta.get("date") or "")),
        ]
        cw = (SLIDE_W - 1.52) / 3.0
        for ci, (clbl, cval) in enumerate(cols_meta):
            cx = 0.76 + ci * cw
            add_textbox(slide, cx, 6.24, cw - 0.20, 0.22, clbl, 8.5, persona["cover_muted"], font=persona["font_body_pptx"], margin=0)
            add_textbox(slide, cx, 6.48, cw - 0.20, 0.34, cval, 11.5, persona["cover_ink"], font=persona["font_body_pptx"], bold=True, margin=0)
        return

    if role in ("section_divider", "closing"):
        bullets_cl = (s.get("bullets") or [])[:4]
        src_cl = [f"[{rid}] {source_map[rid].get('title', '')}" for rid in (s.get("source_ids") or []) if rid in source_map]
        has_kill_switches = any(extract_threshold_badge(str(b.get("detail") or "")) for b in bullets_cl)
        if is_swiss and role == "closing" and 2 <= len(bullets_cl) <= 4:
            # 43% / 57% Full-Bleed Asymmetric Split Closing
            lw = SLIDE_W * 0.43
            rw = SLIDE_W - lw
            add_rect(slide, 0, 0, lw, SLIDE_H, persona["cover_bg"])
            add_rect(slide, lw, 0, rw, SLIDE_H, persona["surface"])
            add_substrate_layer(
                slide, 0, 0, lw, SLIDE_H, family, "#FFFFFF",
                mode="panel",
                safe_boxes=((0.09, 0.22, 0.90, 0.78), (0.09, 0.87, 0.90, 0.95)),
                seed=idx,
                bottom_hatch=True,
            )
            add_substrate_layer(
                slide, lw, SLIDE_H - 1.55, rw, 1.55, family, persona["accent"],
                mode="horizon",
                safe_boxes=((0.07, 0.70, 0.92, 0.94),),
                seed=idx + 10,
                bottom_hatch=True,
            )
            kicker = str(s.get("kicker") or "DECISION").upper()
            left_tag = str(s.get("left_tag") or ("FINAL IC RESOLUTION · 投决终审决议" if has_kill_switches else "PARTNERSHIP & NEXT STEPS · 合作与推进"))
            right_tag = str(s.get("right_tag") or ("QUANTIFIED KILL-SWITCHES · 量化熔断红线" if has_kill_switches else "KEY COMMITMENTS · 核心共建机制"))
            add_textbox(slide, 0.62, 0.56, lw - 1.10, 0.28, f"{idx:02d} / {total:02d}  ·  {kicker}", 9.5, persona["cover_accent"], font=persona["font_body_pptx"], bold=True, margin=0)
            add_textbox(slide, 0.62, 1.85, lw - 1.10, 0.24, left_tag, 9.0, persona["cover_muted"], font=persona["font_body_pptx"], bold=True, margin=0)
            add_textbox(slide, 0.62, 2.22, lw - 1.15, 2.15, str(s.get("action_title", "")), 27.0, persona["cover_ink"], font=persona["font_head_pptx"], bold=True, line_spacing=1.16, margin=0)
            add_rect(slide, 0.62, 4.48, 0.72, 0.045, persona["cover_accent"])
            if s.get("subtitle"):
                add_textbox(slide, 0.62, 4.72, lw - 1.15, 1.15, str(s["subtitle"]), 12.5, persona["cover_muted"], font=persona["font_body_pptx"], line_spacing=1.35, margin=0)
            add_rule(slide, 0.62, 6.62, lw - 1.15, 0.75, persona["cover_muted"])
            add_textbox(slide, 0.62, 6.74, lw - 1.15, 0.30, f"{meta.get('audience') or ''} · {meta.get('author') or ''} · {meta.get('date') or ''}".strip(" ·"), 9.2, persona["cover_muted"], font=persona["font_body_pptx"], margin=0)

            rx0 = lw + 0.64
            riw = rw - 1.28
            add_textbox(slide, rx0, 0.56, riw, 0.28, right_tag, 9.5, persona["muted"], font=persona["font_body_pptx"], bold=True, margin=0)
            add_rule(slide, rx0, 0.90, riw, 1.8, persona["ink"])
            ks_h = 5.35 / len(bullets_cl)
            b_bg = "#FEF2F2" if has_kill_switches else persona["surface2"]
            b_fg = persona["negative"] if has_kill_switches else persona["accent"]
            for bi, b in enumerate(bullets_cl):
                ky = 1.12 + bi * ks_h
                trig = extract_threshold_badge(str(b.get("detail") or "")) or str(b.get("metric") or f"0{bi + 1}")
                add_textbox(slide, rx0, ky + 0.08, 0.68, 0.52, f"0{bi+1}", 22.0, persona["accent"], font=persona["font_head_pptx"], bold=True, margin=0)
                add_textbox(slide, rx0 + 0.74, ky + 0.10, riw - 2.45, 0.36, str(b.get("heading", "")), 14.5, persona["ink"], font=persona["font_head_pptx"], bold=True, margin=0)
                add_rect(slide, rx0 + riw - 1.65, ky + 0.06, 1.65, 0.38, b_bg, b_fg)
                add_textbox(slide, rx0 + riw - 1.65, ky + 0.06, 1.65, 0.38, trig, 12.5, b_fg, font=persona["font_head_pptx"], bold=True, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE, margin=0)
                add_textbox(slide, rx0 + 0.74, ky + 0.54, riw - 0.74, ks_h - 0.68, str(b.get("detail", "")), 11.8, persona["muted"], font=persona["font_body_pptx"], line_spacing=1.30, margin=0)
                add_rule(slide, rx0, ky + ks_h - 0.06, riw, 0.6, persona["border"])
            foot_cl = ("来源：" + "；".join(src_cl[:3])) if src_cl else str(meta.get("title", ""))
            add_textbox(slide, rx0, 6.74, riw, 0.30, foot_cl, 8.8, persona["muted"], font=persona["font_body_pptx"], margin=0)
            return

        set_slide_bg(slide, persona["cover_bg"])
        add_substrate_layer(
            slide, 0, 0, SLIDE_W, SLIDE_H, family, "#FFFFFF",
            mode="full",
            safe_boxes=((0.06, 0.16, 0.92, 0.82),),
            seed=idx,
            bottom_hatch=is_swiss,
        )
        c_acc = persona.get("cover_accent") or persona["accent"]
        add_rect(slide, 0, 0, SLIDE_W, 0.08, c_acc)
        kicker = str(s.get("kicker") or ("DECISION" if role == "closing" else "SECTION")).upper()
        add_rect(slide, 0.82, 0.56, 0.10, 0.10, c_acc)
        add_textbox(slide, 1.00, 0.50, 8.0, 0.30, kicker, 10.5, c_acc, font=persona["font_body_pptx"], bold=True, margin=0)
        add_textbox(slide, SLIDE_W - 2.6, 0.50, 1.78, 0.30, f"{idx:02d} / {total:02d}", 10.0, persona["cover_muted"], font=persona["font_body_pptx"], align=PP_ALIGN.RIGHT, margin=0)
        add_rule(slide, 0.82, 0.88, SLIDE_W - 1.64, 0.75, persona["border"])

        add_textbox(slide, 0.82, 1.32, 11.4, 1.18, str(s.get("action_title", "")), 31.0, persona["cover_ink"], font=persona["font_head_pptx"], bold=True, line_spacing=1.15, margin=0)
        add_rect(slide, 0.82, 2.58, 0.85, 0.045, c_acc)
        y_cur = 2.78
        if s.get("subtitle"):
            add_textbox(slide, 0.82, y_cur, 11.2, 0.52, str(s["subtitle"]), 14.0, persona["cover_muted"], font=persona["font_body_pptx"], margin=0)
            y_cur += 0.68
        if bullets_cl:
            if role == "closing" and 2 <= len(bullets_cl) <= 4:
                n_rl = len(bullets_cl)
                rl_w = (SLIDE_W - 1.64) / n_rl
                add_rule(slide, 0.82, y_cur, SLIDE_W - 1.64, 1.8, c_acc)
                for bi, b in enumerate(bullets_cl):
                    cx_rl = 0.82 + bi * rl_w
                    if bi > 0:
                        add_vrule(slide, cx_rl, y_cur + 0.14, 2.35, "#2E3F59")
                    pad_l = 0.0 if bi == 0 else 0.24
                    iw = rl_w - pad_l - 0.18
                    trig = extract_threshold_badge(str(b.get("detail") or "")) or str(b.get("metric") or f"0{bi + 1}")
                    idx_p = "TRIGGER" if has_kill_switches else "PILLAR"
                    idx_c = "#F87171" if has_kill_switches else c_acc
                    add_textbox(slide, cx_rl + pad_l, y_cur + 0.18, iw, 0.24, f"{idx_p} 0{bi+1}  ·  {b.get('heading', '')}", 10.5, idx_c, font=persona["font_body_pptx"], bold=True, margin=0)
                    add_textbox(slide, cx_rl + pad_l, y_cur + 0.48, iw, 0.64, trig, 26.0, c_acc, font=persona["font_head_pptx"], bold=True, margin=0)
                    add_textbox(slide, cx_rl + pad_l, y_cur + 1.18, iw, 1.22, str(b.get("detail", "")), 12.2, persona["cover_muted"], font=persona["font_body_pptx"], line_spacing=1.32, margin=0)
                foot_cl = ("来源：" + "；".join(src_cl[:3])) if src_cl else f"DOCUMENT · {meta.get('title', '')}"
                add_rule(slide, 0.82, 6.26, SLIDE_W - 1.64, 0.75, "#2E3F59")
                add_textbox(slide, 0.82, 6.40, 8.2, 0.32, foot_cl, 9.2, persona["cover_muted"], font=persona["font_body_pptx"], margin=0)
                add_textbox(slide, SLIDE_W - 4.42, 6.40, 3.6, 0.32, f"{meta.get('author') or ''} · {meta.get('date') or ''}".strip(" ·"), 9.5, persona["cover_muted"], font=persona["font_body_pptx"], align=PP_ALIGN.RIGHT, margin=0)
            else:
                add_rule(slide, 0.82, y_cur, SLIDE_W - 1.64, 1.2, persona["border"])
                y_cur += 0.12
                for bi, b in enumerate(bullets_cl):
                    add_textbox(slide, 0.82, y_cur, 0.55, 0.48, f"0{bi+1}", 13.0, c_acc, font=persona["font_body_pptx"], bold=True, margin=0)
                    add_textbox(slide, 1.42, y_cur, 2.40, 0.48, str(b.get("heading", "")), 14.0, persona["cover_ink"], font=persona["font_head_pptx"], bold=True, margin=0)
                    add_textbox(slide, 3.92, y_cur, 8.55, 0.48, str(b.get("detail", "")), 13.5, persona["cover_muted"], font=persona["font_body_pptx"], margin=0)
                    y_cur += 0.62
                    add_rule(slide, 0.82, y_cur - 0.08, SLIDE_W - 1.64, 0.6, persona["border"])
        return

    # 48% / 52% Full-Bleed Split Versus Slide for Swiss Persona (P07)
    if is_swiss and role in ("comparison", "versus") and s.get("comparison"):
        comp = s["comparison"]
        left = comp.get("left") or {}
        right = comp.get("right") or {}
        lw = SLIDE_W * 0.48
        rw = SLIDE_W - lw
        add_rect(slide, 0, 0, lw, SLIDE_H, "#0B0F19")
        add_rect(slide, lw, 0, rw, SLIDE_H, persona["accent"])
        add_substrate_layer(
            slide, 0, 0, lw, SLIDE_H, family, "#93C5FD",
            mode="panel",
            safe_boxes=((0.08, 0.06, 0.90, 0.28), (0.08, 0.30, 0.90, 0.74), (0.07, 0.88, 0.92, 0.96)),
            seed=idx,
            bottom_hatch=True,
        )
        add_substrate_layer(
            slide, lw, 0, rw, SLIDE_H, family, "#FFFFFF",
            mode="panel",
            safe_boxes=((0.08, 0.06, 0.90, 0.28), (0.08, 0.30, 0.90, 0.74), (0.07, 0.85, 0.92, 0.96)),
            seed=idx + 5,
            bottom_hatch=True,
        )
        kicker = str(s.get("kicker") or "PROPOSAL").upper()
        add_textbox(slide, 0.60, 0.48, lw - 1.0, 0.24, f"0{idx}  ·  {kicker}", 9.2, "#93C5FD", font=persona["font_body_pptx"], bold=True, margin=0)
        add_textbox(slide, 0.60, 0.82, lw - 1.0, 1.15, str(s.get("action_title", "")), 20.5, "#FFFFFF", font=persona["font_head_pptx"], bold=True, line_spacing=1.18, margin=0)
        add_rule(slide, 0.60, 2.16, lw - 1.05, 0.75, "#26334D")
        add_rect(slide, 0.60, 2.34, 2.10, 0.28, "#2A161D", "#F87171")
        add_textbox(slide, 0.60, 2.34, 2.10, 0.28, str(left.get("badge") or "BEFORE · 现状参照基线"), 8.5, "#FCA5A5", font=persona["font_body_pptx"], bold=True, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE, margin=0)
        add_textbox(slide, 0.60, 2.74, lw - 1.05, 0.42, str(left.get("title", "LEFT")), 16.5, "#CBD5E1", font=persona["font_head_pptx"], bold=True, margin=0)
        for i, pt in enumerate((left.get("points") or [])[:5]):
            add_textbox(slide, 0.60, 3.32 + i * 0.72, lw - 1.05, 0.64, f"—   {pt}", 11.8, "#94A3B8", font=persona["font_body_pptx"], line_spacing=1.25, margin=0)
        if left.get("footer"):
            add_textbox(slide, 0.60, 6.86, lw - 1.05, 0.26, str(left["footer"]), 8.8, "#64748B", font=persona["font_body_pptx"], margin=0)

        rx0 = lw + 0.62
        riw = rw - 1.22
        m_num = re.search(r"([+\-−]?\d+(?:\.\d+)?\s*(?:%|pct|倍|万|亿|个月|天))", str(s.get("action_title") or ""))
        hero_stat = m_num.group(1) if m_num else "GATE"
        add_textbox(slide, rx0, 0.48, riw, 0.24, f"RECOMMENDED STRUCTURE   |   {idx:02d} / {total:02d}", 9.2, "#DBEAFE", font=persona["font_body_pptx"], bold=True, align=PP_ALIGN.RIGHT, margin=0)
        add_textbox(slide, rx0, 0.92, 2.40, 0.92, hero_stat, 36.0, "#FFFFFF", font=persona["font_head_pptx"], bold=True, margin=0)
        add_textbox(slide, rx0 + 2.45, 1.08, riw - 2.45, 0.68, "STRUCTURAL SHIFT\n关键机制跃迁", 9.5, "#DBEAFE", font=persona["font_body_pptx"], bold=True, margin=0)
        add_rule(slide, rx0, 2.16, riw, 0.75, "#3B82F6")
        add_rect(slide, rx0, 2.34, 2.10, 0.28, "#FFFFFF")
        add_textbox(slide, rx0, 2.34, 2.10, 0.28, str(right.get("badge") or "AFTER · 推荐升级方案"), 8.5, persona["accent"], font=persona["font_body_pptx"], bold=True, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE, margin=0)
        add_textbox(slide, rx0, 2.74, riw, 0.42, str(right.get("title", "RIGHT")), 16.5, "#FFFFFF", font=persona["font_head_pptx"], bold=True, margin=0)
        for i, pt in enumerate((right.get("points") or [])[:5]):
            add_textbox(slide, rx0, 3.32 + i * 0.72, riw, 0.64, f"→   {pt}", 12.0, "#FFFFFF", font=persona["font_body_pptx"], bold=True, line_spacing=1.25, margin=0)
        if s.get("takeaway"):
            add_rule(slide, rx0, 6.46, riw, 0.75, "#60A5FA")
            add_textbox(slide, rx0, 6.58, riw, 0.48, str(s["takeaway"]), 10.8, "#EFF6FF", font=persona["font_body_pptx"], bold=True, margin=0)
        return

    # Dual-surface Hero/Shift Cadence
    active_p = persona
    is_obsidian_hero = is_swiss and role == "kpi_hero" and s.get("energy") == "hero"
    is_dark_beat = (not persona.get("dark")) and (not is_swiss) and (family not in ("atelier-luxury", "zen-washi")) and (
        (role == "kpi_hero" and s.get("energy") == "hero")
        or (s.get("energy") == "shift" and family == "boardroom-editorial" and role in ("chart_insight", "versus", "comparison"))
    )
    if is_obsidian_hero:
        active_p = {
            **persona,
            "bg": "#0B0F19",
            "surface": "#121928",
            "surface2": "#1A2438",
            "ink": "#F8FAFC",
            "muted": "#94A3B8",
            "accent": "#60A5FA",
            "positive": "#34D399",
            "negative": "#F87171",
            "border": "#26334D",
        }
    elif is_dark_beat:
        c_acc = persona.get("cover_accent") or persona["accent"]
        active_p = {
            **persona,
            "bg": persona["cover_bg"],
            "surface": "#152338",
            "surface2": "#1C2E4A",
            "ink": persona["cover_ink"],
            "muted": persona["cover_muted"],
            "accent": c_acc,
            "positive": "#34D399",
            "negative": "#F87171",
            "border": "#2E3F59",
            "series": [c_acc, "#60A5FA", "#34D399", "#F87171", "#C084FC", persona["cover_muted"]],
        }

    set_slide_bg(slide, active_p["bg"])
    if is_obsidian_hero or is_dark_beat or persona.get("dark"):
        add_substrate_layer(
            slide, 0, 0, SLIDE_W, SLIDE_H, family, active_p["accent"],
            mode="full",
            safe_boxes=((0.04, 0.04, 0.96, 0.84),),
            seed=idx,
            bottom_hatch=is_swiss,
        )
    else:
        add_substrate_layer(
            slide, 0, SLIDE_H - 1.58, SLIDE_W, 1.58, family, active_p["accent"],
            mode="horizon",
            safe_boxes=((0.04, 0.34, 0.96, 0.92),),
            seed=idx,
            bottom_hatch=is_swiss,
        )
    top_y = add_header_and_footer(slide, s, meta, active_p, idx, total, source_map, base_dir=base_dir)
    avail_h = (6.26 if (s.get("takeaway") and not is_clean) else 6.82) - top_y

    if render_body_curation_pptx(slide, s, top_y, avail_h, active_p, base_dir, add_textbox, add_rect, add_rule):
        return

    if role == "concept_diagram" and s.get("diagram"):
        render_diagram_pptx(slide, MARGIN_X, top_y + 0.06, CONTENT_W, avail_h - 0.12, s["diagram"], active_p, base_dir=base_dir)
        return

    if role == "executive_summary" and s.get("kpis") and s.get("bullets"):
        # Monumental Top-Strip KPIs + Full-Width Numbered Evidence Ledger
        kpis = s["kpis"][:4]
        n_k = max(len(kpis), 1)
        strip_h = 1.38
        add_rect(slide, MARGIN_X, top_y, CONTENT_W, strip_h, active_p["surface"])
        add_rule(slide, MARGIN_X, top_y, CONTENT_W, 2.0, active_p["ink"])
        add_rule(slide, MARGIN_X, top_y + strip_h, CONTENT_W, 1.4, active_p["ink"])
        add_rect(slide, MARGIN_X, top_y, 0.07, strip_h, active_p["accent"])
        kw = CONTENT_W / n_k
        for ki, k in enumerate(kpis):
            kx = MARGIN_X + ki * kw
            if ki > 0:
                add_vrule(slide, kx, top_y + 0.16, strip_h - 0.32, active_p["border"])
            pad_l = 0.22 if ki == 0 else 0.24
            tone = k.get("tone", "accent")
            vcol = active_p["accent"] if ki == 0 else {"positive": active_p["positive"], "negative": active_p["negative"], "accent": active_p["ink"]}.get(tone, active_p["ink"])
            add_textbox(slide, kx + pad_l, top_y + 0.14, kw - 0.36, 0.24, f"0{ki+1} · {k.get('label', '')}", 10.0, active_p["muted"], font=active_p["font_body_pptx"], bold=True, margin=0)
            add_textbox(slide, kx + pad_l, top_y + 0.42, kw - 0.36, 0.78, str(k.get("value", "")), 32.0, vcol, font=active_p["font_head_pptx"], bold=True, margin=0)
        ly = top_y + strip_h + 0.22
        _render_ledger_rows(slide, s["bullets"], MARGIN_X, ly, CONTENT_W, avail_h - strip_h - 0.22, active_p)
        return

    if role == "kpi_hero" or (s.get("kpis") and not s.get("chart") and not s.get("table")):
        raw_kpis = s.get("kpis") or []
        if len(raw_kpis) >= 5:
            cols_k = 3
            gap_x = 0.42
            cw = (CONTENT_W - gap_x * (cols_k - 1)) / cols_k
            rh_k = (avail_h - 0.30) / 2.0
            for i, k in enumerate(raw_kpis[:6]):
                r_i, c_i = divmod(i, cols_k)
                cx = MARGIN_X + c_i * (cw + gap_x)
                cy = top_y + r_i * (rh_k + 0.24)
                add_rule(slide, cx, cy, cw, 1.2, active_p["border"])
                add_textbox(slide, cx, cy + 0.12, cw - 1.2, 0.24, str(k.get("label", "")), 10.5, active_p["muted"], font=active_p["font_body_pptx"], bold=True, margin=0)
                if k.get("logo_path") and asset_path(base_dir, str(k["logo_path"])).is_file():
                    place_protected_image(slide, asset_path(base_dir, str(k["logo_path"])), cx + cw - 1.15, cy + 0.10, 1.10, 0.26, None)
                add_textbox(slide, cx, cy + 0.42, cw, 0.72, str(k.get("value", "")), 36.0, active_p["ink"], font=active_p["font_head_pptx"], bold=True, margin=0)
                if k.get("delta"):
                    add_textbox(slide, cx, cy + 1.22, cw, rh_k - 1.32, str(k["delta"]), 11.0, active_p["muted"], font=active_p["font_body_pptx"], line_spacing=1.28, margin=0)
            return
        kpis = raw_kpis[:4]
        n = max(len(kpis), 1)
        gap = 0.32
        cw = (CONTENT_W - gap * (n - 1)) / n
        kpi_h = min(2.25, avail_h * 0.50) if s.get("bullets") else min(3.1, avail_h)
        for i, k in enumerate(kpis):
            cx = MARGIN_X + i * (cw + gap)
            add_rule(slide, cx, top_y, cw, 2.6 if i == 0 else 1.6, active_p["accent"] if i == 0 else active_p["ink"])
            tone = k.get("tone", "accent")
            val_col = {"positive": active_p["positive"], "negative": active_p["negative"], "accent": active_p["accent"]}.get(tone, active_p["ink"])
            add_textbox(slide, cx, top_y + 0.14, cw, 0.28, f"0{i+1}  {k.get('label', '')}", 11.0, active_p["ink"], font=active_p["font_body_pptx"], bold=True, margin=0)
            add_textbox(slide, cx, top_y + 0.48, cw, 0.96, str(k.get("value", "")), 38.0 if n <= 3 else 32.0, val_col, font=active_p["font_head_pptx"], bold=True, margin=0)
            if k.get("delta"):
                add_rect(slide, cx, top_y + 1.54, cw * 0.92, 0.34, active_p["surface2"])
                add_rect(slide, cx, top_y + 1.54, 0.05, 0.34, val_col)
                add_textbox(slide, cx + 0.12, top_y + 1.56, cw * 0.92 - 0.16, 0.30, str(k["delta"]), 10.0, val_col, font=active_p["font_body_pptx"], bold=True, valign=MSO_ANCHOR.MIDDLE, margin=0)
        if s.get("bullets"):
            by = top_y + kpi_h + 0.22
            bh = avail_h - kpi_h - 0.22
            _render_hairline_columns(slide, s["bullets"], MARGIN_X, by, CONTENT_W, bh, active_p, cols=min(len(s["bullets"]), 3))
        return

    if role == "chart_insight" and s.get("chart"):
        has_bullets = bool(s.get("bullets"))
        if has_bullets:
            chart_w = CONTENT_W * 0.61
            add_native_chart(slide, MARGIN_X, top_y + 0.04, chart_w - 0.16, avail_h - 0.08, s["chart"], active_p)
            rx = MARGIN_X + chart_w + 0.28
            rw = CONTENT_W - chart_w - 0.28
            add_vrule(slide, rx - 0.16, top_y + 0.04, avail_h - 0.08, active_p["border"])
            _render_annotation_stack(slide, s["bullets"], rx, top_y, rw, avail_h, active_p)
        else:
            add_native_chart(slide, MARGIN_X, top_y + 0.04, CONTENT_W, avail_h - 0.08, s["chart"], active_p)
        return

    if role == "table_matrix" and s.get("table"):
        tbl = s["table"]
        nrows = len(tbl.get("rows") or []) + 1
        tbl_h = min(avail_h - 0.10, max(3.4, nrows * 0.78))
        ty = top_y + (avail_h - tbl_h) * 0.35
        add_native_table(slide, MARGIN_X, ty, CONTENT_W, tbl_h, tbl.get("headers") or [], tbl.get("rows") or [], active_p, highlight_row=tbl.get("highlight_row"))
        return

    if role in ("comparison", "versus") and s.get("comparison"):
        comp = s["comparison"]
        mid_w = 0.54
        col_w = (CONTENT_W - mid_w) / 2.0
        left = comp.get("left") or {}
        right = comp.get("right") or {}

        # Left Baseline Panel (muted surface, understated authority)
        add_rect(slide, MARGIN_X, top_y, col_w, avail_h, active_p["surface2"])
        add_rule(slide, MARGIN_X, top_y, col_w, 2.0, active_p["muted"])
        add_textbox(slide, MARGIN_X + 0.26, top_y + 0.18, col_w - 0.52, 0.24, str(left.get("badge") or "BASELINE · 现状参照基线"), 9.0, active_p["negative"], font=active_p["font_body_pptx"], bold=True, margin=0)
        add_textbox(slide, MARGIN_X + 0.26, top_y + 0.44, col_w - 0.52, 0.42, str(left.get("title", "LEFT")), 15.5, active_p["muted"], font=active_p["font_head_pptx"], bold=True, margin=0)

        # Center VS Spine
        mx = MARGIN_X + col_w + mid_w / 2.0
        add_vrule(slide, mx, top_y + 0.15, avail_h - 0.30, active_p["border"])
        add_rect(slide, mx - 0.20, top_y + 0.28, 0.40, 0.30, active_p["accent"] if is_dark_beat else active_p["ink"])
        add_textbox(slide, mx - 0.20, top_y + 0.28, 0.40, 0.30, "VS", 9.5, active_p["bg"], font=active_p["font_body_pptx"], bold=True, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE, margin=0)

        # Right Recommended Panel (elevated surface + crisp accent top rule)
        rx = MARGIN_X + col_w + mid_w
        add_rect(slide, rx, top_y, col_w, avail_h, active_p["surface"], active_p["border"])
        add_rect(slide, rx, top_y, col_w, 0.055, active_p["accent"])
        add_textbox(slide, rx + 0.26, top_y + 0.18, col_w - 0.52, 0.24, str(right.get("badge") or "RECOMMENDED · 推荐优选方案"), 9.0, active_p["accent"], font=active_p["font_body_pptx"], bold=True, margin=0)
        add_textbox(slide, rx + 0.26, top_y + 0.44, col_w - 0.52, 0.42, str(right.get("title", "RIGHT")), 15.5, active_p["ink"], font=active_p["font_head_pptx"], bold=True, margin=0)

        l_pts = (left.get("points") or [])[:5]
        r_pts = (right.get("points") or [])[:5]
        nrows = max(len(l_pts), len(r_pts), 1)
        row_h = (avail_h - 1.04) / nrows
        for i in range(nrows):
            ry = top_y + 0.98 + i * row_h
            if i < len(l_pts):
                add_textbox(slide, MARGIN_X + 0.26, ry + 0.06, col_w - 0.52, row_h - 0.12, f"0{i+1}   —   {l_pts[i]}", 12.0, active_p["muted"], font=active_p["font_body_pptx"], line_spacing=1.24, margin=0)
                if i < nrows - 1:
                    add_rule(slide, MARGIN_X + 0.26, ry + row_h - 0.02, col_w - 0.52, 0.6, active_p["border"])
            if i < len(r_pts):
                add_textbox(slide, rx + 0.26, ry + 0.06, col_w - 0.52, row_h - 0.12, f"0{i+1}   →   {r_pts[i]}", 12.2, active_p["ink"], font=active_p["font_body_pptx"], bold=True, line_spacing=1.24, margin=0)
                if i < nrows - 1:
                    add_rule(slide, rx + 0.26, ry + row_h - 0.02, col_w - 0.52, 0.6, active_p["border"])
        return

    if role == "process_flow" and s.get("steps"):
        steps = s["steps"][:5]
        n = len(steps)
        sw = CONTENT_W / n
        spot_idx = next(
            (si for si, st in enumerate(steps) if any(k in f"{st.get('title','')} {st.get('detail','')}" for k in ("Gate", "gate", "审计", "验收", "决策"))),
            max(0, n - 2),
        )
        grid_h = min(avail_h - 0.82, 3.22)
        block_top = top_y + max(0.0, (avail_h - (grid_h + 0.66)) * 0.42)
        spine_y = block_top + 0.22
        add_rule(slide, MARGIN_X, spine_y, CONTENT_W, 1.6, active_p["ink"])
        for i, st in enumerate(steps):
            sx = MARGIN_X + i * sw
            badge = str(st.get("step") or f"0{i+1}")
            bw = min(max(0.78, len(badge) * 0.13 + 0.28), sw - 0.24)
            add_rect(slide, sx, spine_y - 0.18, bw, 0.36, active_p["accent"])
            add_textbox(slide, sx, spine_y - 0.18, bw, 0.36, badge, 10.5, active_p["accent_on"], font=active_p["font_body_pptx"], bold=True, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE, margin=0)

        # Connected Phase Matrix below spine (with Swiss Spotlight Gate Column!)
        grid_y = block_top + 0.66
        add_rect(slide, MARGIN_X, grid_y, CONTENT_W, grid_h, active_p["surface"], active_p["border"])
        add_rule(slide, MARGIN_X, grid_y, CONTENT_W, 1.8, active_p["ink"])
        add_rule(slide, MARGIN_X, grid_y + grid_h, CONTENT_W, 1.4, active_p["ink"])
        for i, st in enumerate(steps):
            sx = MARGIN_X + i * sw
            is_spot = is_swiss and i == spot_idx
            if is_spot:
                add_rect(slide, sx, grid_y, sw, grid_h, active_p["accent"])
            elif i > 0:
                add_vrule(slide, sx, grid_y, grid_h, active_p["border"])
            c_num = "#FFFFFF" if is_spot else active_p["accent"]
            c_idx = "#DBEAFE" if is_spot else active_p["muted"]
            c_tit = "#FFFFFF" if is_spot else active_p["ink"]
            c_det = "#EFF6FF" if is_spot else active_p["muted"]
            add_textbox(slide, sx + 0.22, grid_y + 0.18, 0.60, 0.36, f"0{i+1}", 19.0, c_num, font=active_p["font_head_pptx"], bold=True, margin=0)
            add_textbox(slide, sx + 0.84, grid_y + 0.24, sw - 1.06, 0.22, "GATE STAGE" if is_spot else f"PHASE 0{i+1}", 8.8, c_idx, font=active_p["font_body_pptx"], bold=True, align=PP_ALIGN.RIGHT, margin=0)
            add_textbox(slide, sx + 0.22, grid_y + 0.62, sw - 0.44, 0.46, str(st.get("title", "")), 14.8, c_tit, font=active_p["font_head_pptx"], bold=True, margin=0)
            add_rect(slide, sx + 0.22, grid_y + 1.10, 0.32, 0.03, "#FFFFFF" if is_spot else active_p["accent"])
            add_textbox(slide, sx + 0.22, grid_y + 1.22, sw - 0.44, max(grid_h - 1.78, 0.85), str(st.get("detail", "")), 11.8, c_det, font=active_p["font_body_pptx"], line_spacing=1.30, margin=0)
            if st.get("owner"):
                add_rule(slide, sx + 0.22, grid_y + grid_h - 0.50, sw - 0.44, 0.6, "#60A5FA" if is_spot else active_p["border"])
                add_textbox(slide, sx + 0.22, grid_y + grid_h - 0.40, sw - 0.44, 0.28, f"OWNER  ·  {st['owner']}", 9.8, c_num, font=active_p["font_body_pptx"], bold=True, margin=0)
        return

    if role == "figure_explainer" and s.get("media") and s["media"].get("path"):
        mpath = asset_path(base_dir, s["media"]["path"])
        img_w = CONTENT_W * 0.50
        add_rect(slide, MARGIN_X, top_y, img_w, avail_h - 0.36, active_p["surface2"], active_p["border"])
        add_rect(slide, MARGIN_X, top_y, img_w, 0.05, active_p["accent"])
        if mpath.is_file():
            place_protected_image(slide, mpath, MARGIN_X + 0.12, top_y + 0.14, img_w - 0.24, avail_h - 0.60, s["media"].get("composition"))
        if s["media"].get("caption"):
            add_textbox(slide, MARGIN_X, top_y + avail_h - 0.30, img_w, 0.28, f"FIG.{idx:02d}  {s['media']['caption']}", 9.5, active_p["muted"], font=active_p["font_body_pptx"], margin=0)
        rx = MARGIN_X + img_w + 0.38
        rw = CONTENT_W - img_w - 0.38
        add_vrule(slide, rx - 0.18, top_y, avail_h, active_p["border"])
        _render_annotation_stack(slide, s.get("bullets") or [], rx, top_y, rw, avail_h, active_p)
        return

    bullets = s.get("bullets") or []
    if len(bullets) <= 4:
        _render_ledger_rows(slide, bullets, MARGIN_X, top_y, CONTENT_W, avail_h, active_p)
    else:
        _render_hairline_columns(slide, bullets, MARGIN_X, top_y, CONTENT_W, avail_h, active_p, cols=3)


def _render_ledger_rows(slide, bullets: list[dict[str, Any]], x: float, y: float, w: float, h: float, persona: dict[str, Any]) -> None:
    if not bullets:
        return
    items = bullets[:5]
    add_rule(slide, x, y, w, 1.8, persona["ink"])
    rh = h / len(items)
    for i, b in enumerate(items):
        ry = y + i * rh
        ev = b.get("evidence_type")
        badge = {"fact": "FACT", "observation": "OBS", "inference": "INF", "illustrative": "示意"}.get(ev, "")
        add_textbox(slide, x, ry + 0.18, 0.56, 0.45, f"0{i+1}", 18.0, persona["accent"], font=persona["font_head_pptx"], bold=True, margin=0)
        main_w = w - (1.85 if (b.get("metric") or badge) else 0.68)
        add_textbox(slide, x + 0.64, ry + 0.14, main_w, 0.34, str(b.get("heading", "")), 14.5, persona["ink"], font=persona["font_head_pptx"], bold=True, margin=0)
        add_textbox(slide, x + 0.64, ry + 0.50, main_w, max(rh - 0.60, 0.32), str(b.get("detail", "")), 12.0, persona["muted"], font=persona["font_body_pptx"], line_spacing=1.26, margin=0)
        if b.get("metric"):
            add_textbox(slide, x + w - 1.75, ry + 0.16, 1.75, 0.42, str(b["metric"]), 18.0, persona["accent"], font=persona["font_head_pptx"], bold=True, align=PP_ALIGN.RIGHT, margin=0)
        elif badge:
            add_textbox(slide, x + w - 1.10, ry + 0.20, 1.10, 0.28, badge, 9.0, persona["illustrative"] if ev == "illustrative" else persona["accent"], font=persona["font_body_pptx"], bold=True, align=PP_ALIGN.RIGHT, margin=0)
        add_rule(slide, x, ry + rh - 0.02, w, 0.75, persona["border"])


def _render_hairline_columns(slide, bullets: list[dict[str, Any]], x: float, y: float, w: float, h: float, persona: dict[str, Any], cols: int = 3) -> None:
    if not bullets:
        return
    items = bullets[:6]
    rows = math.ceil(len(items) / cols)
    add_rule(slide, x, y, w, 1.4, persona["border"])
    cw = w / cols
    rh = h / rows
    for idx, b in enumerate(items):
        r, c = divmod(idx, cols)
        cx = x + c * cw
        cy = y + r * rh
        if c > 0:
            add_vrule(slide, cx, cy + 0.14, rh - 0.24, persona["border"])
        pad_l = 0.0 if c == 0 else 0.24
        inner_w = cw - pad_l - 0.18
        add_textbox(slide, cx + pad_l, cy + 0.16, inner_w, 0.24, f"0{idx+1}", 10.0, persona["accent"], font=persona["font_body_pptx"], bold=True, margin=0)
        dy = cy + 0.44
        if b.get("metric"):
            add_textbox(slide, cx + pad_l, dy, inner_w, 0.44, str(b["metric"]), 20.0, persona["accent"], font=persona["font_head_pptx"], bold=True, margin=0)
            dy += 0.48
        add_textbox(slide, cx + pad_l, dy, inner_w, 0.36, str(b.get("heading", "")), 14.0, persona["ink"], font=persona["font_head_pptx"], bold=True, margin=0)
        add_textbox(slide, cx + pad_l, dy + 0.40, inner_w, max(rh - (dy - cy) - 0.48, 0.36), str(b.get("detail", "")), 11.8, persona["muted"], font=persona["font_body_pptx"], line_spacing=1.28, margin=0)


def _render_annotation_stack(slide, bullets: list[dict[str, Any]], x: float, y: float, w: float, h: float, persona: dict[str, Any]) -> None:
    if not bullets:
        return
    n = min(len(bullets), 4)
    ch = h / n
    is_swiss = persona.get("layout_family") == "swiss-grid"
    for i, b in enumerate(bullets[:n]):
        cy = y + i * ch
        is_spot = is_swiss and n >= 3 and i == n - 1
        pad_x = 0.16 if is_spot else 0.0
        iw = w - pad_x * 2
        if is_spot:
            add_rect(slide, x, cy + 0.04, w, ch - 0.06, persona["accent"])
        cur_y = cy + (0.12 if is_spot else 0.08)
        add_textbox(slide, x + pad_x, cur_y, iw, 0.22, f"0{i+1}", 9.5, "#DBEAFE" if is_spot else persona["muted"], font=persona["font_body_pptx"], bold=True, margin=0)
        cur_y += 0.22
        if b.get("metric"):
            add_textbox(slide, x + pad_x, cur_y, iw, 0.44, str(b["metric"]), 21.0, "#FFFFFF" if is_spot else persona["accent"], font=persona["font_head_pptx"], bold=True, margin=0)
            cur_y += 0.44
        add_textbox(slide, x + pad_x, cur_y, iw, 0.32, str(b.get("heading", "")), 13.5, "#FFFFFF" if is_spot else persona["ink"], font=persona["font_head_pptx"], bold=True, margin=0)
        cur_y += 0.34
        add_textbox(slide, x + pad_x, cur_y, iw, max(ch - (cur_y - cy) - 0.10, 0.28), str(b.get("detail", "")), 11.0, "#EFF6FF" if is_spot else persona["muted"], font=persona["font_body_pptx"], line_spacing=1.24, margin=0)
        if i < n - 1 and not is_spot:
            add_rule(slide, x, cy + ch - 0.04, w, 0.6, persona["border"])


def _theme_xml(data: bytes, persona: dict[str, Any]) -> bytes:
    a_ns = "http://schemas.openxmlformats.org/drawingml/2006/main"
    color_map = {
        "dk1": hex6(persona["ink"]),
        "lt1": hex6(persona["bg"]),
        "dk2": hex6(persona["cover_bg"]),
        "lt2": hex6(persona["surface2"]),
        "accent1": hex6(persona["accent"]),
        "accent2": hex6(persona["accent2"]),
        "accent3": hex6(persona["positive"]),
        "accent4": hex6(persona["warning"]),
        "accent5": hex6(persona["negative"]),
        "accent6": hex6(persona["muted"]),
        "hlink": hex6(persona["accent"]),
        "folHlink": hex6(persona["accent2"]),
    }

    root = parse_package_xml(data)
    clr_scheme = root.find(f".//{{{a_ns}}}clrScheme")
    if clr_scheme is not None:
        clr_scheme.set("name", persona["name"][:40])
        for tag, val in color_map.items():
            node = clr_scheme.find(f"{{{a_ns}}}{tag}")
            if node is not None:
                for ch in list(node):
                    node.remove(ch)
                srgb = etree.SubElement(node, f"{{{a_ns}}}srgbClr")
                srgb.set("val", val)
    font_scheme = root.find(f".//{{{a_ns}}}fontScheme")
    if font_scheme is not None:
        font_scheme.set("name", persona["name"][:40])
        maj = font_scheme.find(f"{{{a_ns}}}majorFont/{{{a_ns}}}latin")
        mn = font_scheme.find(f"{{{a_ns}}}minorFont/{{{a_ns}}}latin")
        if maj is not None:
            maj.set("typeface", persona["font_head_pptx"])
        if mn is not None:
            mn.set("typeface", persona["font_body_pptx"])
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)


def stable_archive(source, persona=None) -> bytes:
    """Canonical order and metadata, preserving all unrelated parts byte-for-byte."""
    buf = BytesIO()
    with zipfile.ZipFile(source) as zin, zipfile.ZipFile(buf, "w") as zout:
        for name in sorted(zin.namelist()):
            data = zin.read(name)
            if persona and name == "ppt/theme/theme1.xml":
                data = _theme_xml(data, persona)
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            zout.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED)
    return buf.getvalue()


def inject_theme_xml(pptx_path: Path, persona: dict[str, Any]) -> None:
    pptx_path.write_bytes(stable_archive(pptx_path, persona))


def save_presentation(prs, out_path: Path, persona=None) -> None:
    stream = BytesIO()
    prs.save(stream)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(stable_archive(stream, persona))


def compile_pptx(ir: dict[str, Any], out_path: Path, base_dir: Path) -> dict[str, Any]:
    require_clean_ir(ir)
    meta = ir.get("meta") or {}
    persona_id = meta.get("persona") or "executive-navy"
    persona = PERSONAS.get(persona_id, PERSONAS["executive-navy"])
    sources = (ir.get("ledger") or {}).get("sources") or []
    source_map = {s["id"]: s for s in sources if "id" in s}

    prs = Presentation()
    prs.slide_width = Inches(SLIDE_W)
    prs.slide_height = Inches(SLIDE_H)
    prs.core_properties.title = str(meta.get("title", ""))
    prs.core_properties.author = str(meta.get("author", ""))
    blank_layout = prs.slide_layouts[6]

    slides = ir.get("slides") or []
    total = len(slides)
    native_charts = 0
    native_tables = 0
    notes_count = 0

    for idx, s in enumerate(slides, 1):
        slide = prs.slides.add_slide(blank_layout)
        render_slide_body(slide, s, meta, persona, idx, total, source_map, base_dir, slides)
        for shp in slide.shapes:
            if shp.has_chart:
                native_charts += 1
            if shp.has_table:
                native_tables += 1
        sn = s.get("speaker_notes") or {}
        note_lines: list[str] = []
        if sn.get("purpose"):
            note_lines.append(f"[页面目的] {sn['purpose']}")
        for tp in sn.get("talk_points") or []:
            note_lines.append(f"- {tp}")
        if sn.get("transition"):
            note_lines.append(f"[转场] {sn['transition']}")
        if sn.get("minutes"):
            note_lines.append(f"[建议时长] {sn['minutes']} 分钟")
        if note_lines:
            slide.notes_slide.notes_text_frame.text = "\n".join(note_lines)
            notes_count += 1

    save_presentation(prs, out_path, persona)
    return {
        "ok": True,
        "output": str(out_path),
        "slides": total,
        "persona": persona_id,
        "native_charts": native_charts,
        "native_tables": native_tables,
        "speaker_notes_slides": notes_count,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Track A Native OOXML PPTX Compiler")
    parser.add_argument("--ir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    ir = json.loads(input_path(args.ir).read_text(encoding="utf-8"))
    report = compile_pptx(ir, args.out, args.ir.resolve().parent)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
