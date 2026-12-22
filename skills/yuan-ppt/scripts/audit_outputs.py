#!/usr/bin/env python3
"""
audit_outputs.py — Stage 2 Deterministic Output Probe for Yuan-PPT.

Audits both compiled artifacts without trusting generator claims:
  1. PPTX OOXML Probe: ZIP/XML/rels well-formedness, native text/shape/chart/table/note counts,
     custom theme1.xml verification, deterministic editableFidelity ratio, placeholder leak scan,
     and optional --original corporate template baseline diff.
  2. HTML Contract & WCAG Probe: real WCAG 2.1 sRGB contrast math across active persona tokens,
     offline zero-CDN check, XSS/script injection check, unique data-slide-id check, white-label check,
     presenter + micro-editor + @slide-comment round-trip capability check.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import zipfile
from itertools import combinations
from pathlib import Path
from typing import Any

from lxml import etree
from pptx import Presentation

from deck_security import checked_package, checked_template, parse_package_xml

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPT_DIR.parent
PERSONAS = json.loads((SKILL_ROOT / "assets" / "themes" / "personas.json").read_text(encoding="utf-8"))

PLACEHOLDER_RE = re.compile(r"(?i)\b(?:lorem\s+ipsum|xxx+|todo|tbd|ai\s+capital|soundwave|text\s*1|click\s+to\s+add)\b|请输入文本|单击此处添加")
EXTERNAL_ASSET_RE = re.compile(r'(?i)<(?:script|link)\b[^>]+(?:src|href)\s*=\s*["\']https?://')
SLIDE_ID_ATTR_RE = re.compile(r'data-slide-id="([^"]+)"')


def _srgb_channel(c: int) -> float:
    v = c / 255.0
    return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4


def wcag_contrast(hex1: str, hex2: str) -> float:
    h1, h2 = hex1.lstrip("#"), hex2.lstrip("#")
    l1 = 0.2126 * _srgb_channel(int(h1[0:2], 16)) + 0.7152 * _srgb_channel(int(h1[2:4], 16)) + 0.0722 * _srgb_channel(int(h1[4:6], 16))
    l2 = 0.2126 * _srgb_channel(int(h2[0:2], 16)) + 0.7152 * _srgb_channel(int(h2[2:4], 16)) + 0.0722 * _srgb_channel(int(h2[4:6], 16))
    hi, lo = max(l1, l2), min(l1, l2)
    # Apply the threshold to the measured ratio. A rounded 4.50 may fail AA.
    return (hi + 0.05) / (lo + 0.05)


def text_box_geometry(slide, width: int, height: int) -> tuple[int, int, int]:
    """Check unrotated top-level text frames in EMUs, without inferring glyph sizes."""
    boxes = []
    outside = 0
    for shape in slide.shapes:
        if not shape.has_text_frame or not shape.text.strip() or shape.rotation:
            continue
        x, y, w, h = shape.left, shape.top, shape.width, shape.height
        if None in (x, y, w, h):
            continue
        if x < 0 or y < 0 or x + w > width or y + h > height:
            outside += 1
        boxes.append((x, y, x + w, y + h))
    # Ignore sub-point rounding and incidental edge contact. Text boxes can
    # include padding, so require at least one point of overlap in both axes.
    overlaps = 0
    for a, b in combinations(boxes, 2):
        dx = min(a[2], b[2]) - max(a[0], b[0])
        dy = min(a[3], b[3]) - max(a[1], b[1])
        if min(dx, dy) >= 12700:
            overlaps += 1
    return len(boxes), overlaps, outside


def audit_pptx(pptx_path: Path, original_path: Path | None = None) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []

    xml_files = 0
    broken_xml: list[str] = []
    missing_rels: list[str] = []
    theme_name = ""

    with checked_package(pptx_path) as source, zipfile.ZipFile(source) as zf:
        prs = Presentation(source)
        names = set(zf.namelist())
        if "[Content_Types].xml" not in names or "ppt/presentation.xml" not in names:
            errors.append("Missing core OOXML parts ([Content_Types].xml or ppt/presentation.xml).")
        for fn in sorted(names):
            if fn.endswith((".xml", ".rels")):
                xml_files += 1
                try:
                    root = parse_package_xml(zf.read(fn))
                except Exception as exc:
                    broken_xml.append(f"{fn}: {exc}")
                    continue
                if fn == "ppt/theme/theme1.xml":
                    a_ns = "http://schemas.openxmlformats.org/drawingml/2006/main"
                    cs = root.find(f".//{{{a_ns}}}clrScheme")
                    if cs is not None:
                        theme_name = cs.get("name", "")
                if fn.endswith(".rels"):
                    base = Path(fn).parent.parent if Path(fn).parent.name == "_rels" else Path(fn).parent
                    for rel in root:
                        if rel.get("TargetMode") == "External":
                            continue
                        tgt = rel.get("Target", "")
                        if not tgt or tgt.startswith("#"):
                            continue
                        resolved = (base / tgt).as_posix()
                        # Normalize ../ segments
                        parts: list[str] = []
                        for p in resolved.split("/"):
                            if p == "..":
                                if parts:
                                    parts.pop()
                            elif p and p != ".":
                                parts.append(p)
                        norm = "/".join(parts)
                        if norm not in names:
                            missing_rels.append(f"{fn} -> {norm}")

    if broken_xml:
        errors.append(f"Malformed XML parts: {broken_xml[:5]}")
    if missing_rels:
        errors.append(f"Dangling OOXML relationship targets: {missing_rels[:5]}")

    slide_area = float(prs.slide_width) * float(prs.slide_height)
    slide_count = len(prs.slides)
    text_shapes = 0
    native_charts = 0
    native_tables = 0
    pictures = 0
    speaker_notes = 0
    flattened_slides = 0
    placeholder_hits: list[dict[str, Any]] = []
    total_chars = 0

    geometry = {"text_boxes_checked": 0, "total_overlaps": 0, "out_of_bounds": 0}
    for si, slide in enumerate(prs.slides, 1):
        count, overlaps, outside = text_box_geometry(slide, prs.slide_width, prs.slide_height)
        geometry["text_boxes_checked"] += count
        geometry["total_overlaps"] += overlaps
        geometry["out_of_bounds"] += outside
        if overlaps or outside:
            errors.append(f"Slide {si}: {overlaps} overlapping text-box pairs, {outside} out of bounds.")
        s_texts = 0
        s_full_pics = 0
        for sh in slide.shapes:
            if sh.has_chart:
                native_charts += 1
            if sh.has_table:
                native_tables += 1
                for row in sh.table.rows:
                    for cell in row.cells:
                        txt = cell.text.strip()
                        total_chars += len(txt)
                        if PLACEHOLDER_RE.search(txt):
                            placeholder_hits.append({"slide": si, "match": PLACEHOLDER_RE.search(txt).group(0)})
            if sh.has_text_frame:
                txt = sh.text_frame.text.strip()
                if txt:
                    text_shapes += 1
                    s_texts += 1
                    total_chars += len(txt)
                    m = PLACEHOLDER_RE.search(txt)
                    if m:
                        placeholder_hits.append({"slide": si, "match": m.group(0)})
            if sh.shape_type == 13:  # PICTURE
                pictures += 1
                area = float(sh.width) * float(sh.height)
                if slide_area > 0 and (area / slide_area) >= 0.75:
                    s_full_pics += 1
        if s_full_pics > 0 and s_texts == 0:
            flattened_slides += 1
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame.text.strip():
            speaker_notes += 1

    if placeholder_hits:
        errors.append(f"Placeholder text leaked into PPTX: {placeholder_hits[:5]}")
    if slide_count == 0:
        errors.append("PPTX contains zero slides.")

    editable_slides = max(slide_count - flattened_slides, 0)
    editable_fidelity = round(editable_slides / max(slide_count, 1), 3)
    if editable_fidelity < 0.85:
        errors.append(f"Low editableFidelity ({editable_fidelity}): {flattened_slides}/{slide_count} slides are raster-flattened.")

    template_preserved = None
    if original_path and original_path.is_file():
        with checked_template(original_path) as source:
            orig = Presentation(source)
        orig_layouts = {l.name for l in orig.slide_layouts}
        new_layouts = {l.name for l in prs.slide_layouts}
        template_preserved = orig_layouts.issubset(new_layouts)
        if not template_preserved:
            warnings.append("Some original template slide layouts are missing in output.")

    return {
        "ok": len(errors) == 0,
        "static_geometry": geometry,
        "xml_files_checked": xml_files,
        "slide_count": slide_count,
        "theme_name": theme_name,
        "text_shapes": text_shapes,
        "native_charts": native_charts,
        "native_tables": native_tables,
        "pictures": pictures,
        "speaker_notes_slides": speaker_notes,
        "total_chars": total_chars,
        "flattened_slides": flattened_slides,
        "editable_fidelity": editable_fidelity,
        "template_preserved": template_preserved,
        "errors": errors,
        "warnings": warnings,
    }


def audit_html(html_path: Path, ir: dict[str, Any] | None = None) -> dict[str, Any]:
    raw = html_path.read_text(encoding="utf-8")
    errors: list[str] = []
    warnings: list[str] = []

    if EXTERNAL_ASSET_RE.search(raw):
        errors.append("External HTTP(S) script/stylesheet detected; HTML must be 100% offline self-contained.")

    ids = SLIDE_ID_ATTR_RE.findall(raw)
    if not ids:
        errors.append("No slide sections with data-slide-id found.")
    elif len(ids) != len(set(ids)):
        errors.append("Duplicate data-slide-id values found in HTML.")

    m_persona = re.search(r'data-persona="([^"]+)"', raw)
    persona_id = m_persona.group(1) if m_persona else (ir.get("meta", {}).get("persona") if ir else "executive-navy")
    p = dict(PERSONAS.get(persona_id, PERSONAS["executive-navy"]))
    # Read the emitted palette. The named persona alone cannot detect edited CSS.
    root = re.search(r":root\s*\{([^}]*)\}", raw.split("</style>", 1)[0])
    colors = dict(re.findall(r"--([\w-]+)\s*:\s*(#[0-9a-fA-F]{6})\s*;", root[1] if root else ""))
    for key in ("ink", "muted", "accent", "bg", "cover_ink", "cover_bg", "cover_accent"):
        token = key.replace("_", "-")
        if token not in colors:
            errors.append(f"Missing or invalid root color --{token}")
        else:
            p[key] = colors[token]

    wcag = {
        "ink_on_bg": wcag_contrast(p["ink"], p["bg"]),
        "muted_on_bg": wcag_contrast(p["muted"], p["bg"]),
        "accent_on_bg": wcag_contrast(p["accent"], p["bg"]),
        "cover_ink_on_cover_bg": wcag_contrast(p["cover_ink"], p["cover_bg"]),
        "cover_accent_on_cover_bg": wcag_contrast(p.get("cover_accent", p["accent"]), p["cover_bg"]),
    }
    if any(wcag[k] < 4.5 for k in ("ink_on_bg", "muted_on_bg", "cover_ink_on_cover_bg", "cover_accent_on_cover_bg")):
        errors.append(f"WCAG AA contrast failed: {wcag}")
    if wcag["accent_on_bg"] < 3.0:
        errors.append(f"WCAG accent contrast (<3.0) failed: {wcag}")

    # Check XSS sanitization inside slide markup (exclude trusted script block)
    deck_part = raw.split("<script>", 1)[0]
    if re.search(r"(?i)<script\b|javascript:|<foreignObject\b", deck_part):
        errors.append("Unsafe script/foreignObject/javascript: markup found in slide DOM.")

    has_presenter = "openPresenter()" in raw and "BroadcastChannel" in raw
    has_micro_editor = "toggleEdit()" in raw and "exportPatch()" in raw
    has_comments = "toggleComment()" in raw and "@slide-comment" in raw
    svg_count = len(re.findall(r"<svg\b", deck_part))

    if not (has_presenter and has_micro_editor and has_comments):
        warnings.append("Interactive HUD missing one of presenter/editor/comment capabilities.")

    white_label_ok = True
    if ir and ir.get("meta", {}).get("white_label", True):
        # Visible deck text must not expose internal skill brand
        deck_visible = re.sub(r"<style>.*?</style>", "", deck_part, flags=re.S)
        deck_visible = re.sub(r"<[^>]+>", " ", deck_visible)
        if re.search(r"(?i)\b(?:yuan-ppt|dashi-ppt|blcaptain)\b", deck_visible):
            white_label_ok = False
            errors.append("White-label violation: internal skill name visible in rendered HTML.")

    return {
        "ok": len(errors) == 0,
        "persona": persona_id,
        "slide_count": len(ids),
        "bytes": len(raw.encode("utf-8")),
        "offline_zero_cdn": not bool(EXTERNAL_ASSET_RE.search(raw)),
        "svg_count": svg_count,
        "wcag": wcag,
        "has_presenter_mode": has_presenter,
        "has_micro_editor": has_micro_editor,
        "has_comment_patch": has_comments,
        "white_label_ok": white_label_ok,
        "errors": errors,
        "warnings": warnings,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Stage 2 Output Structural, Editability & WCAG Audit")
    parser.add_argument("--ir", type=Path)
    parser.add_argument("--pptx", type=Path)
    parser.add_argument("--original", type=Path, help="Optional original corporate template .pptx for baseline comparison")
    parser.add_argument("--html", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()

    ir = json.loads(args.ir.read_text(encoding="utf-8")) if args.ir and args.ir.is_file() else None
    result: dict[str, Any] = {"ok": True}
    if args.pptx:
        result["pptx"] = audit_pptx(args.pptx, args.original)
        result["ok"] = result["ok"] and result["pptx"]["ok"]
    if args.html:
        result["html"] = audit_html(args.html, ir)
        result["ok"] = result["ok"] and result["html"]["ok"]

    out_s = json.dumps(result, ensure_ascii=False, indent=2)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(out_s + "\n", encoding="utf-8")
    print(out_s)
    sys.exit(0 if result["ok"] else 1)


if __name__ == "__main__":
    main()
