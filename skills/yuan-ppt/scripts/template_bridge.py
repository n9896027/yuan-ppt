#!/usr/bin/env python3
"""
template_bridge.py — Corporate .pptx / .potx Template Inspection & Lossless Fill Engine.

Preserves existing slide masters, slide layouts, logos, theme colors, and fonts:
  - `inspect`: enumerates master layouts, placeholder indices/types/boxes, theme palette, and sample slides
  - `fill`: loads corporate template, creates slides directly on its matching native layouts,
    fills placeholders cleanly, removes unused empty placeholders via lxml (preventing orphan
    "Click to add text" frames), and writes native tables/charts/speaker notes without mutating source.
"""
from __future__ import annotations

import argparse
import json
import sys
import zipfile
from pathlib import Path
from typing import Any

from lxml import etree

from deck_security import asset_path, checked_template, parse_package_xml
from pptx import Presentation
from pptx.util import Inches, Pt

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
from prose_gate import input_path, require_clean_ir
from compile_pptx import PERSONAS, save_presentation, add_native_chart, add_native_table, place_protected_image  # noqa: E402


def inspect_template(template_path: Path) -> dict[str, Any]:
    with checked_template(template_path) as source:
        prs = Presentation(source)
        with zipfile.ZipFile(source) as archive:
            theme = archive.read("ppt/theme/theme1.xml") if "ppt/theme/theme1.xml" in archive.namelist() else None
    layouts: list[dict[str, Any]] = []
    for li, layout in enumerate(prs.slide_layouts):
        phs = []
        for ph in layout.placeholders:
            phs.append({
                "idx": ph.placeholder_format.idx,
                "type": str(ph.placeholder_format.type),
                "name": ph.name,
                "x_in": round(ph.left / 914400, 2),
                "y_in": round(ph.top / 914400, 2),
                "w_in": round(ph.width / 914400, 2),
                "h_in": round(ph.height / 914400, 2),
            })
        layouts.append({"index": li, "name": layout.name, "placeholder_count": len(phs), "placeholders": phs})

    theme_colors: dict[str, str] = {}
    if theme is not None:
        a_ns = "http://schemas.openxmlformats.org/drawingml/2006/main"
        root = parse_package_xml(theme)
        clr = root.find(f".//{{{a_ns}}}clrScheme")
        if clr is not None:
            for child in clr:
                tag = etree.QName(child).localname
                srgb = child.find(f"{{{a_ns}}}srgbClr")
                sysc = child.find(f"{{{a_ns}}}sysClr")
                if srgb is not None and srgb.get("val"):
                    theme_colors[tag] = "#" + srgb.get("val")
                elif sysc is not None and sysc.get("lastClr"):
                    theme_colors[tag] = "#" + sysc.get("lastClr")

    existing_slides = []
    for si, slide in enumerate(prs.slides, 1):
        texts = [sh.text_frame.text.strip()[:60] for sh in slide.shapes if sh.has_text_frame and sh.text_frame.text.strip()]
        existing_slides.append({"slide": si, "layout": slide.slide_layout.name, "sample_texts": texts[:4]})

    return {
        "template": template_path.name,
        "width_in": round(prs.slide_width / 914400, 3),
        "height_in": round(prs.slide_height / 914400, 3),
        "layout_count": len(layouts),
        "existing_slides_count": len(existing_slides),
        "theme_colors": theme_colors,
        "layouts": layouts,
        "existing_slides": existing_slides,
    }


def _pick_layout(prs: Presentation, role: str):
    layouts = list(prs.slide_layouts)
    names = [l.name.lower() for l in layouts]

    def by_keywords(kws: list[str], min_ph: int = 0):
        for l, nm in zip(layouts, names):
            if any(k in nm for k in kws) and len(list(l.placeholders)) >= min_ph:
                return l
        return None

    if role == "cover":
        return by_keywords(["title slide", "cover", "标题幻灯片"], 1) or layouts[0]
    if role in ("section_divider", "closing"):
        return by_keywords(["section", "divider", "节标题"], 1) or layouts[0]
    if role in ("comparison", "versus"):
        return by_keywords(["two content", "comparison", "两栏", "比较"], 2) or (layouts[1] if len(layouts) > 1 else layouts[0])
    if role in ("chart_insight", "table_matrix", "figure_explainer"):
        return by_keywords(["title only", "仅标题", "content", "标题和内容"], 1) or (layouts[1] if len(layouts) > 1 else layouts[0])
    return by_keywords(["title and content", "标题和内容", "content"], 2) or (layouts[1] if len(layouts) > 1 else layouts[0])


def _remove_shape(shape) -> None:
    el = shape._element
    parent = el.getparent()
    if parent is not None:
        parent.remove(el)


def _delete_existing_slides(prs: Presentation) -> int:
    sldIdLst = prs.slides._sldIdLst
    removed = 0
    for sldId in list(sldIdLst):
        rId = sldId.rId
        prs.part.drop_rel(rId)
        sldIdLst.remove(sldId)
        removed += 1
    return removed


def fill_template(template_path: Path, ir: dict[str, Any], out_path: Path, base_dir: Path, keep_existing: bool = False) -> dict[str, Any]:
    require_clean_ir(ir)
    if out_path.resolve() == template_path.resolve() or (out_path.exists() and out_path.samefile(template_path)):
        raise ValueError("template output must differ from the source")
    with checked_template(template_path) as source:
        prs = Presentation(source)
    removed_sample_slides = 0 if keep_existing else _delete_existing_slides(prs)

    meta = ir.get("meta") or {}
    persona = PERSONAS.get(meta.get("persona") or "executive-navy", PERSONAS["executive-navy"])
    slides_added = 0
    unused_placeholders_cleaned = 0

    w_in = prs.slide_width / 914400.0
    h_in = prs.slide_height / 914400.0

    for s in ir.get("slides") or []:
        role = s.get("role", "executive_summary")
        layout = _pick_layout(prs, role)
        slide = prs.slides.add_slide(layout)
        slides_added += 1

        used_ph_ids: set[int] = set()
        title_ph = slide.shapes.title
        if title_ph is not None:
            title_ph.text = str(s.get("action_title") or meta.get("title", ""))
            used_ph_ids.add(title_ph.placeholder_format.idx)

        body_phs = [ph for ph in slide.placeholders if ph.placeholder_format.idx not in used_ph_ids and ph.has_text_frame]

        if role in ("cover", "section_divider", "closing"):
            if body_phs and (s.get("subtitle") or meta.get("subtitle")):
                body_phs[0].text = str(s.get("subtitle") or meta.get("subtitle") or "")
                used_ph_ids.add(body_phs[0].placeholder_format.idx)
        elif role in ("comparison", "versus") and s.get("comparison") and len(body_phs) >= 2:
            for i, key in enumerate(("left", "right")):
                side = s["comparison"].get(key) or {}
                tf = body_phs[i].text_frame
                tf.clear()
                p0 = tf.paragraphs[0]
                p0.text = str(side.get("title", key.upper()))
                for pt_txt in (side.get("points") or [])[:5]:
                    p = tf.add_paragraph()
                    p.text = f"• {pt_txt}"
                    p.level = 0
                used_ph_ids.add(body_phs[i].placeholder_format.idx)
        elif role == "table_matrix" and s.get("table"):
            tbl = s["table"]
            add_native_table(slide, 0.7, 1.85, w_in - 1.4, min(h_in - 2.6, 4.4), tbl.get("headers") or [], tbl.get("rows") or [], persona, highlight_row=tbl.get("highlight_row"))
        elif role == "chart_insight" and s.get("chart"):
            add_native_chart(slide, 0.7, 1.80, w_in - 1.4, h_in - 2.55, s["chart"], persona)
        elif role == "figure_explainer" and s.get("media") and s["media"].get("path"):
            mpath = asset_path(base_dir, s["media"]["path"])
            if mpath.is_file():
                place_protected_image(slide, mpath, 0.7, 1.85, (w_in - 1.6) * 0.48, h_in - 2.7, s["media"].get("composition"))
            if body_phs and s.get("bullets"):
                tf = body_phs[0].text_frame
                tf.clear()
                for bi, b in enumerate(s["bullets"][:5]):
                    p = tf.paragraphs[0] if bi == 0 else tf.add_paragraph()
                    p.text = f"{b.get('heading', '')}：{b.get('detail', '')}"
                used_ph_ids.add(body_phs[0].placeholder_format.idx)
        elif body_phs:
            tf = body_phs[0].text_frame
            tf.clear()
            lines = []
            for k in s.get("kpis") or []:
                lines.append(f"{k.get('label', '')}：{k.get('value', '')} {k.get('delta', '')}".strip())
            for b in s.get("bullets") or []:
                lines.append(f"{b.get('heading', '')}：{b.get('detail', '')}")
            for st in s.get("steps") or []:
                lines.append(f"{st.get('step', '')} {st.get('title', '')} — {st.get('detail', '')}".strip())
            if s.get("takeaway"):
                lines.append(f"结论：{s['takeaway']}")
            if lines:
                for li, line in enumerate(lines[:7]):
                    p = tf.paragraphs[0] if li == 0 else tf.add_paragraph()
                    p.text = line
                    p.font.size = Pt(14)
                used_ph_ids.add(body_phs[0].placeholder_format.idx)

        # Clean unused placeholder slots so no empty "Click to add text" artifacts leak into delivery
        for ph in list(slide.placeholders):
            if ph.placeholder_format.idx not in used_ph_ids:
                _remove_shape(ph)
                unused_placeholders_cleaned += 1

        sn = s.get("speaker_notes") or {}
        if sn.get("talk_points") or sn.get("purpose"):
            note_lines = ([f"[目的] {sn['purpose']}"] if sn.get("purpose") else []) + [f"- {tp}" for tp in sn.get("talk_points") or []]
            slide.notes_slide.notes_text_frame.text = "\n".join(note_lines)

    save_presentation(prs, out_path)
    return {
        "ok": True,
        "template": str(template_path),
        "output": str(out_path),
        "removed_sample_slides": removed_sample_slides,
        "slides_added": slides_added,
        "unused_placeholders_cleaned": unused_placeholders_cleaned,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Corporate .pptx/.potx template inspector & lossless filler")
    sub = parser.add_subparsers(dest="cmd", required=True)

    pi = sub.add_parser("inspect")
    pi.add_argument("--template", type=Path, required=True)
    pi.add_argument("--out", type=Path)

    pf = sub.add_parser("fill")
    pf.add_argument("--template", type=Path, required=True)
    pf.add_argument("--ir", type=Path, required=True)
    pf.add_argument("--out", type=Path, required=True)
    pf.add_argument("--keep-existing", action="store_true", help="Append new slides after existing deck slides")

    args = parser.parse_args()
    if args.cmd == "inspect":
        rep = inspect_template(args.template)
        s = json.dumps(rep, ensure_ascii=False, indent=2)
        if args.out:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(s + "\n", encoding="utf-8")
        print(s)
    elif args.cmd == "fill":
        ir = json.loads(input_path(args.ir).read_text(encoding="utf-8"))
        rep = fill_template(args.template, ir, args.out, args.ir.resolve().parent, keep_existing=args.keep_existing)
        print(json.dumps(rep, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
