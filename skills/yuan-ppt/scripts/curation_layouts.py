#!/usr/bin/env python3
"""
curation_layouts.py — Dual-Track Multi-Image Visual Curation, Brand Portfolio Wall, Team Roster,
Composite Case Bento & Circular Hero Portrait Renderers for Yuan-PPT v1.3.0.

Provides 1:1 semantic & visual parity across:
  - Track B (HTML5 / Vector PDF): `render_full_slide_curation_html`, `render_body_curation_html`, `curation_css`
  - Track A (PowerPoint OOXML):   `render_full_slide_curation_pptx`, `render_body_curation_pptx`
"""
from __future__ import annotations

import base64
import html
import re
from io import BytesIO
from pathlib import Path
from typing import Any

from deck_security import asset_path, read_image

from PIL import Image, ImageDraw
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

SLIDE_W = 13.333
SLIDE_H = 7.5
MARGIN_X = 0.64
CONTENT_W = SLIDE_W - MARGIN_X * 2

CJK_TAIL_RE = re.compile(r"([\u4e00-\u9fff]{2}[，。！？；：）》」』]?)$")


def esc(v: Any) -> str:
    return html.escape(str(v or ""), quote=True)


def esc_nw(v: Any) -> str:
    """Escape HTML and wrap the final 2 CJK chars in a nowrap span to prevent single-character widows."""
    s = str(v or "").strip()
    m = CJK_TAIL_RE.search(s)
    if m and len(s) >= 5:
        head = s[:m.start()]
        tail = m.group(1)
        return f'{esc(head)}<span class="nw">{esc(tail)}</span>'
    return esc(s)


def _rgb(hex_color: str) -> RGBColor:
    return RGBColor.from_string(str(hex_color).lstrip("#").upper()[:6])


def _hex_mix(c1: str, c2: str, t: float) -> str:
    h1, h2 = c1.lstrip("#"), c2.lstrip("#")
    r1, g1, b1 = int(h1[0:2], 16), int(h1[2:4], 16), int(h1[4:6], 16)
    r2, g2, b2 = int(h2[0:2], 16), int(h2[2:4], 16), int(h2[4:6], 16)
    return f"#{round(r1 + (r2 - r1) * t):02x}{round(g1 + (g2 - g1) * t):02x}{round(b1 + (b2 - b1) * t):02x}"


def _img_uri(base_dir: Path, rel_path: str | None) -> str:
    if not rel_path:
        return ""
    p = asset_path(base_dir, str(rel_path))
    if not p.is_file():
        return ""
    mime, data = read_image(p)
    return f"data:{mime};base64," + base64.b64encode(data).decode("ascii")



def _circle_crop_png(img_path: Path, size_px: int = 960) -> BytesIO:
    with Image.open(img_path) as src:
        im = src.convert("RGBA")
        w, h = im.size
        side = min(w, h)
        left = (w - side) // 2
        top = (h - side) // 2
        sq = im.crop((left, top, left + side, top + side)).resize((size_px, size_px), Image.Resampling.LANCZOS)
    mask = Image.new("L", (size_px, size_px), 0)
    dr = ImageDraw.Draw(mask)
    dr.ellipse([2, 2, size_px - 3, size_px - 3], fill=255)
    out_im = Image.new("RGBA", (size_px, size_px), (0, 0, 0, 0))
    out_im.paste(sq, (0, 0), mask)
    buf = BytesIO()
    out_im.save(buf, format="PNG", optimize=True)
    buf.seek(0)
    return buf


def _place_pic_contain(slide, path: Path, x: float, y: float, w: float, h: float) -> None:
    if not path.is_file():
        return
    with Image.open(path) as im:
        sw, sh = im.size
    scale = min(w / max(sw, 1), h / max(sh, 1))
    dw, dh = sw * scale, sh * scale
    slide.shapes.add_picture(str(path), Inches(x + (w - dw) / 2), Inches(y + (h - dh) / 2), width=Inches(dw), height=Inches(dh))


def _place_pic_bottom_contain(slide, path: Path, x: float, y: float, w: float, h: float) -> None:
    if not path.is_file():
        return
    with Image.open(path) as im:
        sw, sh = im.size
    scale = min(w / max(sw, 1), h / max(sh, 1))
    dw, dh = sw * scale, sh * scale
    slide.shapes.add_picture(str(path), Inches(x + (w - dw) / 2), Inches(y + h - dh), width=Inches(dw), height=Inches(dh))


def _place_pic_cover(slide, path: Path, x: float, y: float, w: float, h: float) -> None:
    if not path.is_file():
        return
    with Image.open(path) as im:
        sw, sh = im.size
    src_r = sw / max(sh, 1)
    dst_r = w / max(h, 0.01)
    pic = slide.shapes.add_picture(str(path), Inches(x), Inches(y), width=Inches(w), height=Inches(h))
    if src_r > dst_r:
        vis = dst_r / src_r
        crop = max(0.0, (1.0 - vis) / 2.0)
        pic.crop_left = crop
        pic.crop_right = crop
    else:
        vis = src_r / dst_r
        crop = max(0.0, (1.0 - vis) / 2.0)
        pic.crop_top = crop
        pic.crop_bottom = crop


def curation_css() -> str:
    return """
.nw { white-space: nowrap; }
/* === 5th Structural Family: Atelier Luxury (Bilingual Display Mastheads & Editorial Clean Chrome) === */
html[data-chrome="editorial-clean"] .chip { display: none !important; }
html[data-chrome="editorial-clean"] .takeaway-bar {
  background: transparent; border-left: 2.5px solid var(--accent); padding: 6px 16px; font-size: 18px;
}
html[data-chrome="editorial-clean"] .takeaway-bar .tk-tag { display: none; }
html[data-chrome="editorial-clean"] .takeaway-bar .tk-text { font-weight: 500; color: var(--muted); }
html[data-chrome="editorial-clean"] .s-topbar { border-bottom: none; padding-bottom: 4px; }
html[data-chrome="editorial-clean"] .s-colophon { border-top: none; padding-top: 4px; }
.brand-sig { font-family: var(--font-head); font-size: 19px; letter-spacing: .08em; color: var(--ink); font-weight: 600; }

/* Bilingual Atelier Header (Display EN Serif Left + Kicker/Subtitle Right) */
.lux-head {
  display: grid; grid-template-columns: 1.15fr 0.85fr; gap: 36px; align-items: start;
  padding-bottom: 10px; border-bottom: 1px solid color-mix(in srgb, var(--border) 65%, transparent);
}
.lux-head-left { display: flex; flex-direction: column; gap: 6px; }
.lux-disp-en {
  font-family: var(--font-head); font-size: 68px; line-height: .98; font-weight: 400;
  letter-spacing: -.015em; color: var(--ink); margin: 0;
}
.lux-brand-logo { height: 54px; width: auto; object-fit: contain; align-self: flex-start; margin-bottom: 4px; }
.lux-zh-row { display: flex; align-items: center; gap: 14px; margin-top: 4px; }
.lux-inline-logo { height: 26px; width: auto; object-fit: contain; flex: none; }
.lux-zh-title {
  font-family: var(--font-body); font-size: 27px; line-height: 1.24; font-weight: 500;
  color: var(--muted); margin: 0;
}
.lux-head-right { display: flex; flex-direction: column; align-items: flex-end; text-align: right; gap: 6px; padding-top: 6px; }
.lux-kicker { font-size: 15px; color: var(--muted); letter-spacing: .04em; }
.lux-date { font-family: var(--font-mono); font-size: 15px; color: var(--muted); }
.lux-sub { font-size: 19px; line-height: 1.48; color: var(--ink); margin: 4px 0 0; max-width: 640px; }

/* 1. Portfolio Wall (P01) */
.slide-portfolio-wall { padding: 0 !important; display: grid !important; grid-template-columns: 0.355fr 0.645fr; background: var(--bg); }
.pw-left {
  position: relative; overflow: hidden; padding: 54px 60px 46px;
  display: flex; flex-direction: column; justify-content: space-between;
  background: var(--bg); color: var(--ink);
}
.pw-hero-bg { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; z-index: 0; opacity: 1; }
.pw-left > *:not(.pw-hero-bg) { position: relative; z-index: 1; }
.pw-kicker { font-size: 18px; color: var(--muted); letter-spacing: .04em; }
.pw-monogram { font-family: var(--font-head); font-size: 136px; line-height: .92; font-weight: 400; letter-spacing: -.02em; margin: 18px 0 12px; color: var(--ink); }
.pw-title { font-size: 46px; font-weight: 500; margin: 0 0 14px; color: var(--ink); }
.pw-provider { font-size: 20px; color: var(--muted); margin: 0; }
.pw-foot-en { font-size: 20px; font-weight: 500; color: var(--ink); margin-bottom: 8px; }
.pw-foot-pillars { font-size: 16.5px; color: var(--muted); }
.pw-right { padding: 42px 72px 32px 56px; display: flex; flex-direction: column; justify-content: space-between; background: var(--bg); }
.pw-r-head h2 { font-family: var(--font-head); font-size: 52px; font-weight: 400; margin: 0; color: var(--ink); line-height: 1; }
.pw-r-head p { font-size: 20px; color: var(--muted); margin: 8px 0 0; }
.pw-groups { display: flex; flex-direction: column; flex: 1 1 auto; justify-content: space-evenly; border-top: 1.2px solid var(--border); margin: 14px 0 8px; }
.pw-grp-row {
  display: grid; grid-template-columns: 118px 1fr; gap: 20px; align-items: center;
  padding: 10px 0; border-bottom: 1px solid var(--border);
}
.pw-grp-lbl { font-size: 17px; color: var(--accent); font-weight: 600; letter-spacing: .03em; }
.pw-logo-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px 18px; align-items: center; }
.pw-logo-cell { display: flex; flex-direction: column; align-items: center; gap: 4px; text-align: center; }
.pw-logo-cell img { height: 34px; max-width: 132px; width: auto; object-fit: contain; }
.pw-logo-cell span { font-size: 12.5px; color: var(--muted); line-height: 1.15; }
.pw-folio { text-align: right; font-family: var(--font-mono); font-size: 13.5px; color: var(--muted); }

/* 2. Manifesto Right-Bleed Visual Slide (P02) */
.slide-manifesto-bleed { padding: 0 !important; position: relative; display: block !important; background: var(--bg); }
.mf-left { position: relative; z-index: 2; height: 100%; max-width: 1460px; padding: 72px 80px 44px 92px; display: flex; flex-direction: column; justify-content: space-between; }
.mf-body { margin: auto 0; display: flex; flex-direction: column; gap: 36px; }
.mf-line { font-size: 46px; line-height: 1.32; font-weight: 400; color: var(--ink); margin: 0; }
.mf-line strong { font-weight: 700; }
.mf-right { position: absolute; top: 0; right: 0; bottom: 0; width: 35%; overflow: hidden; z-index: 1; }
.mf-right img { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; }
.mf-folio { position: absolute; right: 72px; bottom: 44px; z-index: 3; font-family: var(--font-mono); font-size: 14px; color: var(--muted); }

/* 3. 6-KPI 2x3 Monumental Grid (P03) */
.kpi-wall-6 { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 42px 56px; flex: 1 1 auto; align-content: space-around; padding: 12px 0; }
.kpi6-cell { border-top: 1.5px solid var(--border); padding-top: 18px; display: flex; flex-direction: column; gap: 8px; }
.kpi6-top { display: flex; justify-content: space-between; align-items: center; }
.kpi6-lbl { font-size: 16px; color: var(--muted); font-weight: 500; }
.kpi6-logo { height: 22px; width: auto; object-fit: contain; opacity: .85; }
.kpi6-val { font-family: var(--font-head); font-size: 74px; line-height: 1.02; color: var(--ink); margin: 4px 0 6px; }
.kpi6-val .num-unit { font-family: var(--font-body); font-size: .36em; font-weight: 500; margin-left: .16em; color: var(--muted); }
.kpi6-desc { font-size: 17px; line-height: 1.48; color: var(--muted); margin: 0; white-space: pre-line; }

/* 4. Case Moodboard Variants (P04, P09, P10, P11, P12, P13) */
.pillars3-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 48px; flex: 1 1 auto; align-items: stretch; }
.p3-col { display: flex; flex-direction: column; justify-content: space-between; }
.p3-photo-slot { position: relative; height: 295px; display: flex; gap: 12px; align-items: stretch; }
.p3-photo-slot > img { width: 100%; height: 100%; object-fit: cover; border-radius: 3px; }
.p3-photo-slot.is-duo > img:first-child { width: 51%; height: 90%; align-self: flex-start; }
.p3-photo-slot.is-duo > img:last-child { width: 49%; height: 88%; align-self: flex-end; }
.p3-cap { font-size: 14.5px; color: var(--muted); margin: 10px 0 18px; }
.p3-head { display: flex; align-items: baseline; gap: 18px; margin-bottom: 14px; }
.p3-letter { font-family: var(--font-head); font-style: italic; font-size: 44px; color: var(--accent); line-height: 1; }
.p3-title { font-size: 30px; font-weight: 700; color: var(--ink); margin: 0; }
.p3-desc { font-size: 19.5px; line-height: 1.55; color: var(--ink); margin: 0 0 auto; white-space: pre-line; }
.p3-deliv { padding-top: 14px; border-top: 1px solid var(--border); font-size: 16.5px; color: var(--muted); margin-top: 20px; }

.gallery-stage { display: flex; flex-direction: column; justify-content: space-between; gap: 22px; flex: 1 1 auto; min-height: 0; }
.gal-strip-4 { display: grid; grid-template-columns: 1.45fr 1.05fr 0.72fr 0.78fr; gap: 24px; align-items: end; flex: 1 1 auto; min-height: 0; }
.gal-strip-3 { display: grid; grid-template-columns: 1.38fr 0.72fr 1.25fr; gap: 28px; align-items: end; flex: 1 1 auto; min-height: 0; }
.gal-item { display: flex; flex-direction: column; gap: 8px; height: 100%; justify-content: flex-end; }
.gal-item img { width: 100%; max-height: 380px; object-fit: cover; border-radius: 4px; }
.gal-item.is-tall img { max-height: 445px; object-fit: contain; }
.gal-item.is-short img { max-height: 265px; }
.gal-item span { font-size: 15px; color: var(--muted); }
.gal-foot-cols { display: grid; gap: 44px; padding-top: 18px; border-top: 1px solid var(--border); }
.gal-foot-col h3 { font-size: 24px; font-weight: 700; margin: 0 0 8px; color: var(--ink); }
.gal-foot-col p { font-size: 18px; line-height: 1.5; color: var(--muted); margin: 0; }
.gal-kpi-pair { display: grid; grid-template-columns: 1fr 1fr; gap: 28px; }
.gal-kpi-pair .gk-val { font-family: var(--font-head); font-size: 56px; color: var(--ink); line-height: 1.02; margin: 4px 0; }

/* Channel Proof 3-Col + Split Bar (P12) */
.ch-proof-wrap { display: flex; flex-direction: column; justify-content: space-between; gap: 18px; flex: 1 1 auto; }
.ch-cols { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 42px; flex: 1 1 auto; align-items: start; }
.ch-col { display: flex; flex-direction: column; gap: 10px; }
.ch-cat { font-size: 19px; color: var(--muted); font-weight: 500; }
.ch-big { font-family: var(--font-head); font-size: 58px; line-height: 1.02; color: var(--ink); }
.ch-shots { display: flex; gap: 12px; align-items: flex-start; height: 235px; margin: 6px 0; }
.ch-shots img { height: 100%; width: auto; max-width: 48%; object-fit: cover; border: 1px solid var(--border); border-radius: 4px; }
.ch-shots.has-note img { max-width: 36%; }
.ch-shot-note { display: flex; flex-direction: column; justify-content: center; gap: 6px; font-size: 16.5px; color: var(--ink); padding-top: 12px; }
.ch-shot-note strong { font-size: 22px; color: var(--accent); }
.ch-desc { font-size: 18px; line-height: 1.48; color: var(--ink); white-space: pre-line; margin: 0; }
.ch-bottom-bar { display: grid; grid-template-columns: 1.55fr 0.75fr; gap: 48px; align-items: end; padding-top: 14px; border-top: 1px solid var(--border); }
.ch-prop-lbls { display: grid; grid-template-columns: repeat(3, 1fr); font-size: 15px; color: var(--muted); margin-bottom: 8px; }
.ch-prop-track { display: grid; grid-template-columns: repeat(3, 1fr); gap: 6px; height: 14px; }
.ch-prop-track i { display: block; height: 100%; border-radius: 2px; background: var(--accent); }
.ch-prop-track i:nth-child(1) { opacity: .28; }
.ch-prop-track i:nth-child(2) { opacity: .56; }

/* Split Chronology + Logos (P13) */
.chrono-split { display: grid; grid-template-columns: 0.40fr 0.60fr; gap: 56px; flex: 1 1 auto; align-items: center; }
.chrono-photo { display: flex; flex-direction: column; gap: 12px; }
.chrono-photo img { width: 100%; max-height: 390px; object-fit: cover; border-radius: 4px; }
.chrono-photo h3 { font-size: 22px; margin: 4px 0 0; color: var(--ink); }
.chrono-photo p { font-size: 16.5px; color: var(--muted); margin: 0; }
.chrono-rows { display: flex; flex-direction: column; flex: 1; justify-content: space-around; }
.chrono-row { display: grid; grid-template-columns: 1fr auto; gap: 24px; align-items: center; padding: 18px 0; border-bottom: 1px solid var(--border); }
.chrono-yr { font-family: var(--font-mono); font-size: 15px; color: var(--muted); margin-bottom: 4px; }
.chrono-tit { font-size: 25px; font-weight: 700; color: var(--ink); margin: 0; }
.chrono-logos { display: inline-flex; gap: 22px; align-items: center; }
.chrono-logos img { height: 42px; width: auto; max-width: 110px; object-fit: contain; }
.chrono-stat { font-family: var(--font-head); font-size: 58px; color: var(--ink); line-height: 1; }

/* 5. Team Roster 5-Col + Work Samples (P05) */
.team-wrap { display: flex; flex-direction: column; justify-content: space-between; gap: 28px; flex: 1 1 auto; }
.team-samples { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 32px; }
.team-sample img { width: 100%; height: 268px; object-fit: cover; border-radius: 4px; }
.team-sample span { display: block; font-size: 15px; color: var(--muted); margin-top: 8px; }
.team-members { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 28px; padding-top: 26px; border-top: 1px solid var(--border); flex: 1 1 auto; align-content: center; }
.tm-col { display: flex; flex-direction: column; gap: 6px; }
.tm-en { font-family: var(--font-head); font-size: 34px; color: var(--ink); line-height: 1.08; }
.tm-zh { font-size: 17px; color: var(--muted); margin-bottom: 8px; }
.tm-role { font-size: 21px; font-weight: 700; color: var(--ink); }
.tm-bio { font-size: 16.5px; line-height: 1.48; color: var(--muted); margin: 4px 0 14px; white-space: pre-line; flex: 1; }
.tm-logo { height: 42px; width: auto; max-width: 128px; object-fit: contain; align-self: flex-start; }

/* 6. Composite Bento 4-Zone Case Study (P08) */
.bento-case { display: flex; flex-direction: column; justify-content: space-between; gap: 22px; flex: 1 1 auto; }
.bento-top { display: grid; grid-template-columns: 0.30fr 0.70fr; gap: 48px; align-items: center; flex: 1 1 auto; }
.bento-hero-stat .bh-num { font-family: var(--font-head); font-size: 112px; line-height: .95; color: var(--ink); }
.bento-hero-stat .bh-lbl { font-size: 22px; color: var(--muted); margin-top: 12px; }
.bento-right-stack { display: flex; flex-direction: column; gap: 22px; }
.bento-photos { display: grid; grid-template-columns: 1.45fr 0.85fr 1fr; gap: 18px; }
.bento-photos figure { margin: 0; display: flex; flex-direction: column; gap: 6px; }
.bento-photos img { width: 100%; height: 196px; object-fit: cover; border-radius: 3px; }
.bento-photos figcaption { font-size: 14px; color: var(--muted); }
.bento-tl { display: grid; grid-template-columns: repeat(4, 1fr); gap: 16px; position: relative; padding-top: 16px; border-top: 1.5px solid var(--border); }
.btl-node { display: flex; flex-direction: column; gap: 6px; }
.btl-dt { font-family: var(--font-mono); font-size: 17px; color: var(--ink); font-weight: 600; }
.btl-dot { width: 10px; height: 10px; border-radius: 50%; background: var(--accent); }
.btl-txt { font-size: 17px; font-weight: 600; color: var(--ink); }
.bento-rev-strip { display: grid; grid-template-columns: 0.30fr 0.70fr; gap: 48px; align-items: end; padding-top: 14px; border-top: 1px solid var(--border); }
.brev-bars { display: grid; grid-template-columns: repeat(5, 1fr); gap: 28px; align-items: end; height: 138px; padding-bottom: 4px; }
.brev-col { display: flex; flex-direction: column; align-items: center; justify-content: flex-end; height: 100%; gap: 6px; }
.brev-col strong { font-family: var(--font-mono); font-size: 17px; color: var(--ink); }
.brev-col i { display: block; width: 58px; background: color-mix(in srgb, var(--accent) 42%, var(--bg)); border-radius: 2px 2px 0 0; }
.brev-col.is-peak i { background: var(--accent); }
.brev-col span { font-family: var(--font-mono); font-size: 14px; line-height: 1.25; color: var(--muted); }

/* 7. Diagnosis 4-Column Cards (P15) */
.diag4-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 26px; flex: 1 1 auto; align-items: stretch; padding: 18px 0; }
.diag-card {
  background: color-mix(in srgb, var(--surface2) 55%, var(--surface)); border: 1px solid var(--border);
  border-radius: 10px; padding: 28px 28px 26px; display: flex; flex-direction: column; gap: 14px;
}
.diag-dots { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; margin-bottom: 6px; }
.diag-dots i { display: block; height: 4px; border-radius: 2px; background: var(--border); }
.diag-dots i.on { background: var(--accent); }
.diag-stage { font-size: 27px; font-weight: 700; color: var(--ink); margin: 0; }
.diag-stage em { font-family: var(--font-head); font-style: italic; color: var(--accent); margin-right: 8px; font-weight: 400; }
.diag-sec-lbl { font-size: 14px; color: var(--muted); margin-top: 6px; }
.diag-sig { font-size: 21px; line-height: 1.52; font-weight: 600; color: var(--ink); margin: 0; white-space: pre-line; flex: 1; }
.diag-act { font-size: 18px; line-height: 1.5; color: var(--muted); margin: 0; padding-top: 14px; border-top: 1px solid var(--border); white-space: pre-line; }

/* 8. Partnership Closing with Circular Hero Portrait (P19) */
.slide-partnership-close { padding: 56px 88px 44px !important; display: flex !important; flex-direction: column; justify-content: space-between; background: var(--bg); color: var(--ink); }
.part-grid { display: grid; grid-template-columns: 1.12fr 0.88fr; gap: 56px; align-items: center; flex: 1 1 auto; }
.part-kicker { font-size: 16px; color: var(--muted); margin-bottom: 12px; }
.part-en { font-family: var(--font-head); font-size: 76px; font-weight: 400; line-height: 1; margin: 0 0 18px; color: var(--ink); }
.part-zh { font-size: 42px; line-height: 1.24; font-weight: 400; color: var(--accent); margin: 0 0 32px; }
.part-roles { display: grid; grid-template-columns: 1fr 1fr; gap: 36px; margin-bottom: 22px; }
.part-role-col h3 { font-size: 16px; color: var(--muted); padding-bottom: 10px; border-bottom: 1px solid var(--border); margin: 0 0 12px; font-weight: 500; }
.part-role-col p { font-size: 19px; line-height: 1.65; color: var(--ink); margin: 0; white-space: pre-line; }
.part-fit { font-size: 16px; color: var(--muted); margin-bottom: 18px; }
.part-step-pill { display: inline-flex; gap: 18px; align-items: center; background: var(--surface2); padding: 14px 28px; border-radius: 999px; font-size: 20px; color: var(--ink); margin-bottom: 24px; }
.part-step-pill span { color: var(--muted); font-size: 16px; }
.part-contact { font-size: 24px; color: var(--ink); }
.part-contact strong { font-family: var(--font-body); font-weight: 600; color: var(--accent); margin-left: 14px; }
.part-circle-wrap { display: flex; align-items: center; justify-content: center; }
.part-circle-wrap img { width: 636px; height: 636px; border-radius: 50%; object-fit: cover; box-shadow: 0 18px 48px rgba(30,20,28,.10); }
"""


def render_full_slide_curation_html(
    s: dict[str, Any],
    meta: dict[str, Any],
    idx: int,
    total: int,
    base_dir: Path,
) -> str | None:
    sid = esc(s.get("id", f"s{idx:02d}"))
    role = str(s.get("role", ""))
    energy = esc(s.get("energy", "steady"))

    if role == "portfolio_wall":
        hero_uri = _img_uri(base_dir, (s.get("hero_media") or {}).get("path"))
        hero_img = f'<img class="pw-hero-bg" src="{hero_uri}" alt="" />' if hero_uri else ""
        groups_html = []
        for grp in (s.get("logo_groups") or [])[:5]:
            cells = []
            for lg in (grp.get("logos") or [])[:8]:
                l_uri = _img_uri(base_dir, lg.get("path"))
                img_el = f'<img src="{l_uri}" alt="{esc(lg.get("name", ""))}" />' if l_uri else ""
                cells.append(f'<div class="pw-logo-cell">{img_el}<span>{esc(lg.get("name", ""))}</span></div>')
            groups_html.append(f'<div class="pw-grp-row"><div class="pw-grp-lbl">{esc(grp.get("category", ""))}</div><div class="pw-logo-grid">{"".join(cells)}</div></div>')
        return f"""<section class="slide slide-portfolio-wall" data-slide-id="{sid}" data-role="portfolio_wall" data-energy="{energy}" data-index="{idx}">
  <div class="pw-left">
    {hero_img}
    <div class="pw-top">
      <div class="pw-kicker">{esc(s.get("kicker") or "品牌增长方法与项目案例")}</div>
      <div class="pw-monogram">{esc(s.get("brand_monogram") or meta.get("brand_mark") or "")}</div>
      <h1 class="pw-title editable" data-field="action_title">{esc_nw(s.get("action_title"))}</h1>
      <p class="pw-provider editable" data-field="subtitle">{esc(s.get("subtitle") or "")}</p>
    </div>
    <div class="pw-bottom">
      <div class="pw-foot-en">{esc(s.get("footer_en") or "Full-service Brand Marketing")}</div>
      <div class="pw-foot-pillars">{esc(s.get("footer_pillars") or "")}</div>
    </div>
  </div>
  <div class="pw-right">
    <div class="pw-r-head">
      <h2>{esc(s.get("display_en") or "Portfolio")}</h2>
      <p>{esc(s.get("right_subtitle") or "团队成员参与的品牌项目")}</p>
    </div>
    <div class="pw-groups">{"".join(groups_html)}</div>
    <div class="pw-folio">{idx:02d} / {total:02d}</div>
  </div>
</section>"""

    if role in ("quote_thesis", "big_statement") and s.get("hero_media") and (s["hero_media"].get("path")):
        h_uri = _img_uri(base_dir, s["hero_media"]["path"])
        lines_raw = s.get("statement_lines") or [s.get("action_title", ""), s.get("subtitle", "")]
        l_html = []
        for li, ln in enumerate(lines_raw):
            if not ln:
                continue
            l_html.append(f'<p class="mf-line">{f"<strong>{esc_nw(ln)}</strong>" if li == 1 else esc_nw(ln)}</p>')
        brand_sig = esc(meta.get("brand_mark") or "")
        return f"""<section class="slide slide-manifesto-bleed" data-slide-id="{sid}" data-role="{esc(role)}" data-energy="{energy}" data-index="{idx}">
  <div class="mf-left">
    <div></div>
    <div class="mf-body">{"".join(l_html)}</div>
    <div class="brand-sig">{brand_sig}</div>
  </div>
  <div class="mf-right">{f'<img src="{h_uri}" alt="" />' if h_uri else ''}</div>
  <div class="mf-folio">{idx:02d} / {total:02d}</div>
</section>"""

    if role == "closing" and s.get("hero_media") and (s["hero_media"].get("path")):
        h_uri = _img_uri(base_dir, s["hero_media"]["path"])
        bullets = (s.get("bullets") or [])[:2]
        cols_h = "".join(
            f'<div class="part-role-col"><h3>{esc(b.get("heading", ""))}</h3><p>{esc(b.get("detail", ""))}</p></div>'
            for b in bullets
        )
        step_b = (s.get("bullets") or [])[2] if len(s.get("bullets") or []) >= 3 else {}
        brand_sig = esc(meta.get("brand_mark") or "")
        return f"""<section class="slide slide-partnership-close" data-slide-id="{sid}" data-role="closing" data-energy="{energy}" data-index="{idx}">
  <div class="part-grid">
    <div class="part-left">
      <div class="part-kicker">{esc(s.get("kicker") or "")}</div>
      <div class="part-en">{esc(s.get("display_en") or "Partnership")}</div>
      <h1 class="part-zh editable" data-field="action_title">{esc_nw(s.get("action_title"))}</h1>
      <div class="part-roles">{cols_h}</div>
      {f'<div class="part-fit">{esc(s.get("fit_note"))}</div>' if s.get("fit_note") else ''}
      {f'<div class="part-step-pill"><span>{esc(step_b.get("heading", "第一步"))}</span><strong>{esc(step_b.get("detail", ""))}</strong></div>' if step_b else ''}
      {f'<div class="part-contact"><span>联系我们</span><strong>{esc(s.get("contact"))}</strong></div>' if s.get("contact") else ''}
    </div>
    <div class="part-circle-wrap">{f'<img src="{h_uri}" alt="{esc(s.get("action_title", ""))}" />' if h_uri else ''}</div>
  </div>
  <div class="s-colophon"><span class="brand-sig">{brand_sig}</span><span class="intel-stamp">{idx:02d} / {total:02d}</span></div>
</section>"""

    return None


def render_body_curation_html(s: dict[str, Any], base_dir: Path, split_metric_fn) -> str | None:
    role = str(s.get("role", ""))
    variant = str(s.get("layout_variant") or "")

    if role == "case_moodboard":
        items = s.get("media_items") or []
        bullets = s.get("bullets") or []
        if variant == "pillars_3":
            cols = []
            for bi, b in enumerate(bullets[:3]):
                col_imgs = [it for it in items if int(it.get("col", bi)) == bi][:2]
                duo_cls = " is-duo" if len(col_imgs) == 2 else ""
                imgs_h = "".join(f'<img src="{_img_uri(base_dir, im.get("path"))}" alt="{esc(im.get("caption", ""))}" />' for im in col_imgs if _img_uri(base_dir, im.get("path")))
                cap_txt = col_imgs[0].get("caption", "") if col_imgs else ""
                letter = chr(65 + bi)
                cols.append(f'''<article class="p3-col">
                  <div>
                    <div class="p3-photo-slot{duo_cls}">{imgs_h}</div>
                    <div class="p3-cap">{esc(cap_txt)}</div>
                    <div class="p3-head"><span class="p3-letter">{letter}</span><h2 class="p3-title editable" data-field="bullets[{bi}].heading">{esc(b.get("heading"))}</h2></div>
                    <p class="p3-desc editable" data-field="bullets[{bi}].detail">{esc(b.get("detail"))}</p>
                  </div>
                  {f'<div class="p3-deliv">{esc(b.get("deliverable"))}</div>' if b.get("deliverable") else ''}
                </article>''')
            return f'<div class="pillars3-grid">{"".join(cols)}</div>'

        if variant == "channel_proof":
            cols = []
            for bi, b in enumerate(bullets[:3]):
                col_imgs = [it for it in items if int(it.get("col", bi)) == bi][:2]
                imgs_h = "".join(f'<img src="{_img_uri(base_dir, im.get("path"))}" alt="" />' for im in col_imgs if _img_uri(base_dir, im.get("path")))
                side_note = f'<div class="ch-shot-note">{esc(b.get("badge_note", ""))}<strong>{esc(b.get("sub_metric", ""))}</strong></div>' if (b.get("badge_note") or b.get("sub_metric")) else ""
                note_cls = " has-note" if side_note else ""
                cols.append(f'''<article class="ch-col">
                  <div class="ch-cat">{esc(b.get("heading"))}</div>
                  <div class="ch-big">{split_metric_fn(b.get("metric"))}</div>
                  <div class="ch-shots{note_cls}">{imgs_h}{side_note}</div>
                  <p class="ch-desc">{esc(b.get("detail"))}</p>
                </article>''')
            sp = s.get("split_footer") or {}
            segs = sp.get("segments") or ["店铺自营 约 1/3", "直播 约 1/3", "短视频 约 1/3"]
            lbls = "".join(f"<span>{esc(sg)}</span>" for sg in segs[:3])
            return f'''<div class="ch-proof-wrap">
              <div class="ch-cols">{"".join(cols)}</div>
              <div class="ch-bottom-bar">
                <div>
                  <div class="ch-prop-lbls">{lbls}</div>
                  <div class="ch-prop-track"><i></i><i></i><i></i></div>
                  <div style="font-size:13.5px;color:var(--muted);margin-top:6px">{esc(sp.get("caption", "当前销售结构"))}</div>
                </div>
                <div style="text-align:right">
                  <div style="font-family:var(--font-head);font-size:44px;color:var(--ink)">{esc(sp.get("right_stat", ""))}</div>
                  <div style="font-size:14px;color:var(--muted)">{esc(sp.get("right_sub", ""))}</div>
                </div>
              </div>
            </div>'''

        if variant == "split_chronology":
            lead_im = items[0] if items else {}
            l_uri = _img_uri(base_dir, lead_im.get("path"))
            rows_h = []
            for b in bullets[:4]:
                logos = b.get("logos") or []
                r_part = ""
                if logos:
                    lg_imgs = "".join(f'<img src="{_img_uri(base_dir, lp)}" alt="" />' for lp in logos if _img_uri(base_dir, lp))
                    r_part = f'<div class="chrono-logos">{lg_imgs}</div>'
                elif b.get("metric"):
                    r_part = f'<div class="chrono-stat">{split_metric_fn(b["metric"])}</div>'
                elif b.get("right_note"):
                    r_part = f'<div style="font-size:18px;color:var(--muted)">{esc(b["right_note"])}</div>'
                rows_h.append(f'''<div class="chrono-row">
                  <div>
                    <div class="chrono-yr">{esc(b.get("period", ""))}</div>
                    <h3 class="chrono-tit">{esc(b.get("heading", ""))}</h3>
                    {f'<div style="font-size:15.5px;color:var(--muted);margin-top:4px">{esc(b["detail"])}</div>' if b.get("detail") else ''}
                  </div>
                  {r_part}
                </div>''')
            return f'''<div class="chrono-split">
              <div class="chrono-photo">
                {f'<img src="{l_uri}" alt="" />' if l_uri else ''}
                <h3>{esc(lead_im.get("title", ""))}</h3>
                <p>{esc(lead_im.get("caption", ""))}</p>
              </div>
              <div class="chrono-rows">{"".join(rows_h)}</div>
            </div>'''

        # Default: staggered_gallery (P09, P10, P11)
        n_im = min(len(items), 4)
        strip_cls = "gal-strip-4" if n_im == 4 else "gal-strip-3"
        im_cells = []
        for im in items[:n_im]:
            uri = _img_uri(base_dir, im.get("path"))
            cls_extra = " is-tall" if im.get("tall") else (" is-short" if im.get("short") else "")
            img_el = f'<img src="{uri}" alt="" />' if uri else ""
            im_cells.append(f'<div class="gal-item{cls_extra}">{img_el}<span>{esc(im.get("caption", ""))}</span></div>')
        kpis = s.get("kpis") or []
        if kpis and bullets:
            b0 = bullets[0]
            k_h = "".join(f'<div><div style="font-size:15px;color:var(--muted)">{esc(k.get("delta",""))}</div><div class="gk-val">{split_metric_fn(k.get("value"))}</div><div style="font-size:15px;color:var(--muted)">{esc(k.get("label",""))}</div></div>' for k in kpis[:2])
            foot_h = f'''<div class="gal-foot-cols cols-2">
              <div class="gal-foot-col"><h3>{esc(b0.get("heading"))}</h3><p>{esc(b0.get("detail"))}</p></div>
              <div class="gal-kpi-pair">{k_h}</div>
            </div>'''
        else:
            b_cols = "".join(f'<div class="gal-foot-col"><h3>{esc(b.get("heading"))}</h3><p>{esc(b.get("detail"))}</p></div>' for b in bullets[:3])
            foot_h = f'<div class="gal-foot-cols cols-{max(len(bullets[:3]), 1)}">{b_cols}</div>'
        return f'<div class="gallery-stage"><div class="{strip_cls}">{"".join(im_cells)}</div>{foot_h}</div>'

    if role == "team_roster":
        samples = (s.get("media_items") or [])[:3]
        members = (s.get("members") or [])[:5]
        s_list = []
        for sm in samples:
            sm_u = _img_uri(base_dir, sm.get("path"))
            sm_img = f'<img src="{sm_u}" alt="" />' if sm_u else ""
            s_list.append(f'<div class="team-sample">{sm_img}<span>{esc(sm.get("caption", ""))}</span></div>')
        s_h = "".join(s_list)
        m_h = []
        for m in members:
            l_uri = _img_uri(base_dir, m.get("logo_path"))
            m_h.append(f'''<article class="tm-col">
              <div class="tm-en">{esc(m.get("en_name", ""))}</div>
              <div class="tm-zh">{esc(m.get("zh_name", ""))}</div>
              <div class="tm-role">{esc(m.get("role", ""))}</div>
              <p class="tm-bio">{esc(m.get("bio", ""))}</p>
              {f'<img class="tm-logo" src="{l_uri}" alt="" />' if l_uri else ''}
            </article>''')
        return f'<div class="team-wrap"><div class="team-samples">{s_h}</div><div class="team-members">{"".join(m_h)}</div></div>'

    if role == "composite_bento":
        k0 = (s.get("kpis") or [{}])[0]
        photos = (s.get("media_items") or [])[:3]
        steps = (s.get("steps") or [])[:4]
        ch = s.get("chart") or {}
        cats = ch.get("categories") or []
        vals = [float(v) for v in (ch.get("bars") or [])]
        vmax = max(vals, default=0.0)
        scale = vmax if vmax > 0 else 1.0
        p_list = []
        for ph in photos:
            ph_u = _img_uri(base_dir, ph.get("path"))
            ph_img = f'<img src="{ph_u}" alt="" />' if ph_u else ""
            p_list.append(f'<figure>{ph_img}<figcaption>{esc(ph.get("caption", ""))}</figcaption></figure>')
        p_h = "".join(p_list)
        tl_h = "".join(
            f'<div class="btl-node"><span class="btl-dt">{esc(st.get("step", ""))}</span><span class="btl-dot"></span><span class="btl-txt">{esc(st.get("title", ""))}</span></div>'
            for st in steps
        )
        bars_h = "".join(
            f'<div class="brev-col{" is-peak" if v == vmax else ""}"><strong>{v:.2f}</strong><i style="height:{max(14, round(v / scale * 76))}px"></i><span>{esc(c)}</span></div>'
            for c, v in zip(cats, vals)
        )
        return f'''<div class="bento-case">
          <div class="bento-top">
            <div class="bento-hero-stat">
              <div class="bh-num">{split_metric_fn(k0.get("value", ""))}</div>
              <div class="bh-lbl">{esc(k0.get("label", ""))}</div>
            </div>
            <div class="bento-right-stack">
              <div class="bento-photos">{p_h}</div>
              <div class="bento-tl">{tl_h}</div>
            </div>
          </div>
          <div class="bento-rev-strip">
            <div>
              <div style="font-size:20px;font-weight:700;color:var(--ink)">{esc(ch.get("action_title", "后续年度营业收入（亿元）"))}</div>
              <div style="font-size:14px;color:var(--muted);margin-top:4px">{esc(ch.get("subtitle", ""))}</div>
            </div>
            <div class="brev-bars">{bars_h}</div>
          </div>
        </div>'''

    if role == "concept_diagram" and (s.get("diagram") or {}).get("type") == "diagnosis_cards":
        cards = ((s.get("diagram") or {}).get("cards") or [])[:4]
        c_h = []
        for ci, cd in enumerate(cards):
            dots = "".join(f'<i class="{"on" if di == ci else ""}"></i>' for di in range(len(cards)))
            c_h.append(f'''<article class="diag-card">
              <div class="diag-dots">{dots}</div>
              <h2 class="diag-stage"><em>{esc(cd.get("code", f"G{ci+1}"))}</em>{esc(cd.get("title", ""))}</h2>
              <div class="diag-sec-lbl">常见信号</div>
              <p class="diag-sig">{esc(cd.get("signals", ""))}</p>
              <div class="diag-sec-lbl">常见做法</div>
              <p class="diag-act">{esc(cd.get("actions", ""))}</p>
            </article>''')
        return f'<div class="diag4-grid">{"".join(c_h)}</div>'

    return None


# ==============================================================================
# Track A: Native Editable PowerPoint OOXML Curation Renderers
# ==============================================================================
def render_full_slide_curation_pptx(slide, s: dict[str, Any], meta: dict[str, Any], persona: dict[str, Any], idx: int, total: int, base_dir: Path, add_tb, add_rect, add_rule, set_bg) -> bool:
    role = str(s.get("role", ""))
    f_head = persona["font_head_pptx"]
    f_body = persona["font_body_pptx"]

    if role == "portfolio_wall":
        set_bg(slide, persona["bg"])
        lw = 4.70
        rw = SLIDE_W - lw
        hm = s.get("hero_media") or {}
        if hm.get("path") and asset_path(base_dir, hm["path"]).is_file():
            _place_pic_cover(slide, asset_path(base_dir, hm["path"]), 0, 0, lw, SLIDE_H)
        else:
            add_rect(slide, 0, 0, lw, SLIDE_H, persona["surface2"])
        add_tb(slide, 0.66, 0.48, 3.6, 0.36, str(s.get("kicker") or "品牌增长方法与项目案例"), 13.0, persona["muted"], font=f_body)
        add_tb(slide, 0.56, 1.18, 3.8, 1.65, str(s.get("brand_monogram") or meta.get("brand_mark") or ""), 88.0, persona["ink"], font=f_head)
        add_tb(slide, 0.66, 2.95, 3.6, 0.68, str(s.get("action_title") or ""), 30.0, persona["ink"], font=f_body, bold=True)
        if s.get("subtitle"):
            add_tb(slide, 0.66, 3.82, 3.6, 0.42, str(s["subtitle"]), 14.5, persona["muted"], font=f_body)
        add_tb(slide, 0.66, 5.65, 3.6, 0.42, str(s.get("footer_en") or "Full-service Brand Marketing"), 14.5, persona["ink"], font=f_body, bold=True)
        add_tb(slide, 0.66, 6.28, 3.7, 0.38, str(s.get("footer_pillars") or ""), 12.0, persona["muted"], font=f_body)

        rx = 5.06
        riw = SLIDE_W - rx - 0.64
        add_tb(slide, rx, 0.40, riw, 0.72, str(s.get("display_en") or "Portfolio"), 38.0, persona["ink"], font=f_head)
        add_tb(slide, rx, 1.12, riw, 0.38, str(s.get("right_subtitle") or "团队成员参与的品牌项目"), 15.5, persona["muted"], font=f_body)
        grps = (s.get("logo_groups") or [])[:4]
        gy = 1.72
        for grp in grps:
            logos = (grp.get("logos") or [])[:8]
            nrows_g = 2 if len(logos) > 4 else 1
            gh = 1.65 if nrows_g == 2 else 1.08
            add_rule(slide, rx, gy, riw, 0.75, persona["border"])
            add_tb(slide, rx, gy + gh * 0.32, 1.15, 0.34, str(grp.get("category", "")), 12.5, persona["muted"], font=f_body, bold=True)
            cw = (riw - 1.25) / 4.0
            for li, lg in enumerate(logos):
                r_i, c_i = divmod(li, 4)
                cx = rx + 1.25 + c_i * cw
                cy = gy + 0.10 + r_i * 0.78
                if lg.get("path") and asset_path(base_dir, lg["path"]).is_file():
                    _place_pic_contain(slide, asset_path(base_dir, lg["path"]), cx + 0.18, cy, cw - 0.36, 0.42)
                add_tb(slide, cx, cy + 0.44, cw, 0.24, str(lg.get("name", "")), 9.5, persona["muted"], font=f_body, align=PP_ALIGN.CENTER)
            gy += gh
        add_rule(slide, rx, gy, riw, 0.75, persona["border"])
        add_tb(slide, SLIDE_W - 1.8, 7.04, 1.16, 0.24, f"{idx:02d} / {total:02d}", 9.5, persona["muted"], font=f_body, align=PP_ALIGN.RIGHT)
        return True

    if role in ("quote_thesis", "big_statement") and s.get("hero_media") and s["hero_media"].get("path"):
        set_bg(slide, persona["bg"])
        hm_p = asset_path(base_dir, s["hero_media"]["path"])
        if hm_p.is_file():
            _place_pic_cover(slide, hm_p, 8.95, 0, SLIDE_W - 8.95, SLIDE_H)
        lines = s.get("statement_lines") or [s.get("action_title", ""), s.get("subtitle", "")]
        add_tb(slide, 0.76, 1.88, 11.4, 3.4, "\n\n".join(str(x) for x in lines if x), 31.0, persona["ink"], font=f_body, bold=True)
        add_tb(slide, 0.68, 7.02, 1.5, 0.30, str(meta.get("brand_mark") or ""), 13.0, persona["ink"], font=f_head, bold=True)
        add_tb(slide, SLIDE_W - 1.8, 7.04, 1.16, 0.24, f"{idx:02d} / {total:02d}", 9.5, persona["muted"], font=f_body, align=PP_ALIGN.RIGHT)
        return True

    if role == "closing" and s.get("hero_media") and s["hero_media"].get("path"):
        set_bg(slide, persona["bg"])
        hm_p = asset_path(base_dir, s["hero_media"]["path"])
        if hm_p.is_file():
            circ_io = _circle_crop_png(hm_p, size_px=960)
            slide.shapes.add_picture(circ_io, Inches(7.55), Inches(0.56), width=Inches(5.12), height=Inches(5.12))
        add_tb(slide, 0.68, 0.44, 6.5, 0.28, str(s.get("kicker") or ""), 11.5, persona["muted"], font=f_body)
        add_tb(slide, 0.64, 0.82, 6.6, 0.95, str(s.get("display_en") or "Partnership"), 50.0, persona["ink"], font=f_head)
        add_tb(slide, 0.68, 1.92, 6.6, 1.15, str(s.get("action_title") or ""), 27.0, persona["accent"], font=f_body)
        bullets = (s.get("bullets") or [])[:2]
        for bi, b in enumerate(bullets):
            bx = 0.68 + bi * 3.35
            add_tb(slide, bx, 3.35, 3.1, 0.26, str(b.get("heading", "")), 11.5, persona["muted"], font=f_body, bold=True)
            add_rule(slide, bx, 3.65, 3.1, 0.75, persona["border"])
            add_tb(slide, bx, 3.78, 3.1, 1.05, str(b.get("detail", "")), 12.0, persona["ink"], font=f_body)
        if s.get("fit_note"):
            add_tb(slide, 0.68, 4.98, 6.6, 0.26, str(s["fit_note"]), 10.5, persona["muted"], font=f_body)
        if len(s.get("bullets") or []) >= 3:
            b3 = s["bullets"][2]
            pill = add_rect(slide, 0.68, 5.38, 6.2, 0.48, persona["surface2"], radius=1)
            add_tb(slide, 0.88, 5.46, 5.8, 0.34, f"{b3.get('heading', '第一步')}   {b3.get('detail', '')}", 13.0, persona["ink"], font=f_body, bold=True)
        if s.get("contact"):
            add_tb(slide, 0.68, 6.18, 6.4, 0.38, f"联系我们   {s['contact']}", 16.0, persona["accent"], font=f_body, bold=True)
        add_tb(slide, 0.68, 7.02, 1.5, 0.30, str(meta.get("brand_mark") or ""), 13.0, persona["ink"], font=f_head, bold=True)
        add_tb(slide, SLIDE_W - 1.8, 7.04, 1.16, 0.24, f"{idx:02d} / {total:02d}", 9.5, persona["muted"], font=f_body, align=PP_ALIGN.RIGHT)
        return True

    return False


def render_body_curation_pptx(slide, s: dict[str, Any], top_y: float, avail_h: float, persona: dict[str, Any], base_dir: Path, add_tb, add_rect, add_rule) -> bool:
    role = str(s.get("role", ""))
    variant = str(s.get("layout_variant") or "")
    f_head = persona["font_head_pptx"]
    f_body = persona["font_body_pptx"]

    if role == "case_moodboard":
        items = s.get("media_items") or []
        bullets = s.get("bullets") or []
        if variant == "pillars_3":
            cw = (CONTENT_W - 0.76) / 3.0
            for bi, b in enumerate(bullets[:3]):
                cx = MARGIN_X + bi * (cw + 0.38)
                col_imgs = [it for it in items if int(it.get("col", bi)) == bi][:2]
                if len(col_imgs) == 2:
                    p1, p2 = asset_path(base_dir, col_imgs[0]["path"]), asset_path(base_dir, col_imgs[1]["path"])
                    _place_pic_cover(slide, p1, cx, top_y, cw * 0.48, 1.88)
                    _place_pic_cover(slide, p2, cx + cw * 0.51, top_y + 0.16, cw * 0.49, 1.78)
                elif len(col_imgs) == 1:
                    _place_pic_cover(slide, asset_path(base_dir, col_imgs[0]["path"]), cx, top_y, cw, 1.94)
                if col_imgs and col_imgs[0].get("caption"):
                    add_tb(slide, cx, top_y + 2.02, cw, 0.24, str(col_imgs[0]["caption"]), 9.5, persona["muted"], font=f_body)
                add_tb(slide, cx, top_y + 2.34, 0.48, 0.50, chr(65 + bi), 26.0, persona["accent"], font=f_head)
                add_tb(slide, cx + 0.52, top_y + 2.40, cw - 0.52, 0.44, str(b.get("heading", "")), 18.0, persona["ink"], font=f_body, bold=True)
                add_tb(slide, cx, top_y + 2.98, cw, 0.96, str(b.get("detail", "")), 12.5, persona["ink"], font=f_body)
                if b.get("deliverable"):
                    add_rule(slide, cx, top_y + avail_h - 0.48, cw, 0.75, persona["border"])
                    add_tb(slide, cx, top_y + avail_h - 0.38, cw, 0.32, str(b["deliverable"]), 10.5, persona["muted"], font=f_body)
            return True

        if variant == "channel_proof":
            cw = (CONTENT_W - 0.76) / 3.0
            for bi, b in enumerate(bullets[:3]):
                cx = MARGIN_X + bi * (cw + 0.38)
                add_tb(slide, cx, top_y, cw, 0.28, str(b.get("heading", "")), 12.5, persona["muted"], font=f_body, bold=True)
                add_tb(slide, cx, top_y + 0.28, cw, 0.62, str(b.get("metric", "")), 30.0, persona["ink"], font=f_head, bold=True)
                col_imgs = [it for it in items if int(it.get("col", bi)) == bi][:2]
                has_sub = bool(b.get("sub_metric"))
                if has_sub and len(col_imgs) == 2:
                    for ii, im in enumerate(col_imgs):
                        _place_pic_cover(slide, asset_path(base_dir, im["path"]), cx + ii * (cw * 0.32), top_y + 1.02, cw * 0.30, 1.54)
                    add_tb(slide, cx + cw * 0.66, top_y + 1.14, cw * 0.34, 1.25, f"{b.get('badge_note','')}\n{b.get('sub_metric','')}", 10.2, persona["accent"], font=f_body, bold=True)
                else:
                    for ii, im in enumerate(col_imgs):
                        _place_pic_cover(slide, asset_path(base_dir, im["path"]), cx + ii * (cw * 0.48), top_y + 1.02, cw * 0.45, 1.56)
                    if has_sub:
                        add_tb(slide, cx + cw * 0.48, top_y + 1.18, cw * 0.52, 1.15, f"{b.get('badge_note','')}\n{b.get('sub_metric','')}", 11.0, persona["accent"], font=f_body, bold=True)
                add_tb(slide, cx, top_y + 2.72, cw, 0.72, str(b.get("detail", "")), 11.5, persona["ink"], font=f_body)
            sp = s.get("split_footer") or {}
            by = top_y + avail_h - 0.72
            add_rule(slide, MARGIN_X, by - 0.08, CONTENT_W, 0.75, persona["border"])
            segs = sp.get("segments") or ["店铺自营 约 1/3", "直播 约 1/3", "短视频 约 1/3"]
            bw = 7.2 / 3.0
            for si, sg in enumerate(segs[:3]):
                add_tb(slide, MARGIN_X + si * bw, by, bw, 0.22, str(sg), 9.5, persona["muted"], font=f_body)
                add_rect(slide, MARGIN_X + si * bw, by + 0.26, bw - 0.08, 0.10, _hex_mix(persona["bg"], persona["accent"], 0.30 + si * 0.30))
            if sp.get("right_stat"):
                add_tb(slide, SLIDE_W - MARGIN_X - 4.2, by, 4.2, 0.45, str(sp["right_stat"]), 22.0, persona["ink"], font=f_head, bold=True, align=PP_ALIGN.RIGHT)
            return True

        if variant == "split_chronology":
            lead_im = items[0] if items else {}
            if lead_im.get("path"):
                _place_pic_cover(slide, asset_path(base_dir, lead_im["path"]), MARGIN_X, top_y + 0.12, 4.2, 2.72)
            add_tb(slide, MARGIN_X, top_y + 2.98, 4.2, 0.34, str(lead_im.get("title", "")), 14.0, persona["ink"], font=f_body, bold=True)
            add_tb(slide, MARGIN_X, top_y + 3.34, 4.2, 0.48, str(lead_im.get("caption", "")), 10.5, persona["muted"], font=f_body)
            rx = MARGIN_X + 4.72
            rw = CONTENT_W - 4.72
            rh = avail_h / max(len(bullets[:4]), 1)
            for bi, b in enumerate(bullets[:4]):
                ry = top_y + bi * rh
                add_tb(slide, rx, ry + 0.06, 3.6, 0.22, str(b.get("period", "")), 10.0, persona["muted"], font=f_body)
                add_tb(slide, rx, ry + 0.30, 3.8, 0.38, str(b.get("heading", "")), 16.0, persona["ink"], font=f_body, bold=True)
                logos = b.get("logos") or []
                if logos:
                    for li, lp in enumerate(logos[:3]):
                        _place_pic_contain(slide, asset_path(base_dir, lp), rx + rw - 3.3 + li * 1.1, ry + 0.18, 0.92, 0.42)
                elif b.get("metric"):
                    add_tb(slide, rx + rw - 2.8, ry + 0.08, 2.8, 0.62, str(b["metric"]), 28.0, persona["ink"], font=f_head, bold=True, align=PP_ALIGN.RIGHT)
                elif b.get("right_note"):
                    add_tb(slide, rx + rw - 3.4, ry + 0.28, 3.4, 0.38, str(b["right_note"]), 11.5, persona["muted"], font=f_body, align=PP_ALIGN.RIGHT)
                add_rule(slide, rx, ry + rh - 0.04, rw, 0.6, persona["border"])
            return True

        # Default staggered_gallery (proportion-aware uncropped industrial design alignment)
        n_im = min(len(items), 4)
        weights = [1.42, 1.05, 0.74, 0.79] if n_im == 4 else ([1.38, 0.74, 1.25] if n_im == 3 else [1.0] * max(n_im, 1))
        w_sum = sum(weights[:n_im]) or 1.0
        usable_w = CONTENT_W - 0.28 * max(n_im - 1, 0)
        gh = avail_h * 0.63
        cur_x = MARGIN_X
        for ii, im in enumerate(items[:n_im]):
            iw = usable_w * (weights[ii] / w_sum)
            _place_pic_bottom_contain(slide, asset_path(base_dir, im["path"]), cur_x, top_y - 0.04, iw, gh)
            if im.get("caption"):
                add_tb(slide, cur_x, top_y + gh + 0.05, iw, 0.24, str(im["caption"]), 9.5, persona["muted"], font=f_body)
            cur_x += iw + 0.28
        fy = top_y + gh + 0.38
        add_rule(slide, MARGIN_X, fy - 0.06, CONTENT_W, 0.75, persona["border"])
        kpis = s.get("kpis") or []
        if kpis and bullets:
            add_tb(slide, MARGIN_X, fy + 0.06, 5.6, 0.34, str(bullets[0].get("heading", "")), 15.5, persona["ink"], font=f_body, bold=True)
            add_tb(slide, MARGIN_X, fy + 0.44, 5.6, 0.56, str(bullets[0].get("detail", "")), 12.0, persona["muted"], font=f_body)
            for ki, k in enumerate(kpis[:2]):
                kx = MARGIN_X + 6.3 + ki * 2.9
                add_tb(slide, kx, fy + 0.06, 2.7, 0.56, str(k.get("value", "")), 30.0, persona["ink"], font=f_head, bold=True)
                add_tb(slide, kx, fy + 0.68, 2.7, 0.26, str(k.get("label", "")), 10.0, persona["muted"], font=f_body)
        else:
            nb = max(len(bullets[:3]), 1)
            bw_b = (CONTENT_W - 0.4 * (nb - 1)) / nb
            for bi, b in enumerate(bullets[:3]):
                bx = MARGIN_X + bi * (bw_b + 0.4)
                add_tb(slide, bx, fy + 0.06, bw_b, 0.34, str(b.get("heading", "")), 15.5, persona["ink"], font=f_body, bold=True)
                add_tb(slide, bx, fy + 0.44, bw_b, 0.58, str(b.get("detail", "")), 12.0, persona["muted"], font=f_body)
        return True

    if role == "team_roster":
        samples = (s.get("media_items") or [])[:3]
        members = (s.get("members") or [])[:5]
        sw = (CONTENT_W - 0.56) / 3.0
        for si, sm in enumerate(samples):
            sx = MARGIN_X + si * (sw + 0.28)
            _place_pic_cover(slide, asset_path(base_dir, sm["path"]), sx, top_y, sw, 1.42)
            add_tb(slide, sx, top_y + 1.48, sw, 0.24, str(sm.get("caption", "")), 9.5, persona["muted"], font=f_body)
        my = top_y + 1.92
        add_rule(slide, MARGIN_X, my - 0.08, CONTENT_W, 0.75, persona["border"])
        mw = (CONTENT_W - 0.64) / 5.0
        for mi, m in enumerate(members):
            mx = MARGIN_X + mi * (mw + 0.16)
            add_tb(slide, mx, my + 0.04, mw, 0.44, str(m.get("en_name", "")), 20.0, persona["ink"], font=f_head)
            add_tb(slide, mx, my + 0.48, mw, 0.24, str(m.get("zh_name", "")), 11.5, persona["muted"], font=f_body)
            add_tb(slide, mx, my + 0.82, mw, 0.32, str(m.get("role", "")), 14.0, persona["ink"], font=f_body, bold=True)
            add_tb(slide, mx, my + 1.20, mw, 0.72, str(m.get("bio", "")), 11.0, persona["muted"], font=f_body)
            if m.get("logo_path") and asset_path(base_dir, m["logo_path"]).is_file():
                _place_pic_contain(slide, asset_path(base_dir, m["logo_path"]), mx, my + 2.02, 0.95, 0.36)
        return True

    if role == "composite_bento":
        k0 = (s.get("kpis") or [{}])[0]
        add_tb(slide, MARGIN_X, top_y + 0.95, 3.6, 1.15, str(k0.get("value", "")), 56.0, persona["ink"], font=f_head, bold=True)
        add_tb(slide, MARGIN_X, top_y + 2.15, 3.6, 0.34, str(k0.get("label", "")), 14.0, persona["muted"], font=f_body)
        rx = MARGIN_X + 4.10
        rw = CONTENT_W - 4.10
        photos = (s.get("media_items") or [])[:3]
        pw_i = (rw - 0.36) / 3.0
        for pi, ph in enumerate(photos):
            px = rx + pi * (pw_i + 0.18)
            _place_pic_cover(slide, asset_path(base_dir, ph["path"]), px, top_y + 0.08, pw_i, 1.44)
            add_tb(slide, px, top_y + 1.56, pw_i, 0.24, str(ph.get("caption", "")), 9.2, persona["muted"], font=f_body)
        steps = (s.get("steps") or [])[:4]
        ty = top_y + 2.12
        add_rule(slide, rx, ty + 0.32, rw, 1.0, persona["border"])
        tw_s = rw / max(len(steps), 1)
        for si, st in enumerate(steps):
            sx = rx + si * tw_s
            add_tb(slide, sx, ty, tw_s, 0.24, str(st.get("step", "")), 11.0, persona["ink"], font=f_body, bold=True)
            dot = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(sx + 0.04), Inches(ty + 0.28), Inches(0.10), Inches(0.10))
            dot.fill.solid()
            dot.fill.fore_color.rgb = _rgb(persona["accent"])
            dot.line.fill.background()
            dot.shadow.inherit = False
            eff = dot._element.find(".//{http://schemas.openxmlformats.org/drawingml/2006/main}effectRef")
            if eff is not None:
                eff.set("idx", "0")
            add_tb(slide, sx, ty + 0.44, tw_s, 0.32, str(st.get("title", "")), 10.2, persona["ink"], font=f_body)
        ch = s.get("chart") or {}
        by = top_y + avail_h - 1.08
        add_rule(slide, MARGIN_X, by - 0.10, CONTENT_W, 0.75, persona["border"])
        add_tb(slide, MARGIN_X, by + 0.04, 3.6, 0.32, str(ch.get("action_title", "")), 12.5, persona["ink"], font=f_body, bold=True)
        add_tb(slide, MARGIN_X, by + 0.38, 3.6, 0.42, str(ch.get("subtitle", "")), 9.0, persona["muted"], font=f_body)
        cats = ch.get("categories") or []
        vals = [float(v) for v in (ch.get("bars") or [])]
        vmax = max(vals, default=0.0)
        scale = vmax if vmax > 0 else 1.0
        bw_slot = rw / max(len(vals), 1)
        for vi, (cat, val) in enumerate(zip(cats, vals)):
            bx = rx + vi * bw_slot + bw_slot * 0.28
            bh = max(0.10, (val / scale) * 0.56)
            bcol = persona["accent"] if val == vmax else _hex_mix(persona["bg"], persona["accent"], 0.42)
            add_rect(slide, bx, by + 0.76 - bh, bw_slot * 0.44, bh, bcol)
            add_tb(slide, rx + vi * bw_slot, by + 0.76 - bh - 0.22, bw_slot, 0.20, f"{val:.2f}", 10.0, persona["ink"], font=f_body, bold=True, align=PP_ALIGN.CENTER)
            add_tb(slide, rx + vi * bw_slot, by + 0.78, bw_slot, 0.20, str(cat), 9.0, persona["muted"], font=f_body, align=PP_ALIGN.CENTER)
        return True

    if role == "concept_diagram" and (s.get("diagram") or {}).get("type") == "diagnosis_cards":
        cards = ((s.get("diagram") or {}).get("cards") or [])[:4]
        cw = (CONTENT_W - 0.60) / 4.0
        for ci, cd in enumerate(cards):
            cx = MARGIN_X + ci * (cw + 0.20)
            add_rect(slide, cx, top_y + 0.16, cw, avail_h - 0.24, _hex_mix(persona["bg"], persona["surface2"], 0.65), persona["border"], radius=1)
            dw = (cw - 0.56) / 4.0
            for di in range(4):
                add_rect(slide, cx + 0.20 + di * (dw + 0.05), top_y + 0.34, dw, 0.035, persona["accent"] if di == ci else persona["border"])
            add_tb(slide, cx + 0.20, top_y + 0.52, cw - 0.40, 0.40, f"{cd.get('code', f'G{ci+1}')}  {cd.get('title', '')}", 17.5, persona["ink"], font=f_body, bold=True)
            add_tb(slide, cx + 0.20, top_y + 1.02, cw - 0.40, 0.22, "常见信号", 9.5, persona["muted"], font=f_body)
            add_tb(slide, cx + 0.20, top_y + 1.26, cw - 0.40, 1.25, str(cd.get("signals", "")), 13.0, persona["ink"], font=f_body, bold=True)
            add_rule(slide, cx + 0.20, top_y + 2.68, cw - 0.40, 0.6, persona["border"])
            add_tb(slide, cx + 0.20, top_y + 2.78, cw - 0.40, 0.22, "常见做法", 9.5, persona["muted"], font=f_body)
            add_tb(slide, cx + 0.20, top_y + 3.02, cw - 0.40, 0.95, str(cd.get("actions", "")), 11.5, persona["muted"], font=f_body)
        return True

    return False
