#!/usr/bin/env python3
"""
ingest_pptx.py — Reverse PPTX-to-Semantic-IR Extractor & Media Provenance Indexer for Yuan-PPT v1.3.0.

Reads any existing `.pptx` strictly read-only (zero mutation to the source file) and outputs:
  1. Deduplicated extracted media assets (`<out-dir>/assets/media_NNN.<ext>`) + SHA-256 `.provenance.json`
     sidecars with automatic visual slot classification (`hero_bleed`, `logo`, `portrait_mobile`, `packshot`).
  2. `<out-dir>/raw-manifest.json` — lossless slide-by-slide inventory of text blocks, font sizes,
     coordinates, tables, charts, speaker notes, and mapped image assets.
  3. `<out-dir>/deck-ir.json` — valid starter Unified Semantic Deck IR ready for `validate_ir.py`,
     `compile_html.py`, and `compile_pptx.py` remake workflows.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any

from pptx import Presentation

from deck_security import asset_path, checked_package
from prose_gate import require_clean_ir

ASCII_HEAD_RE = re.compile(r"^[A-Za-z][A-Za-z0-9\s.&/-]{1,28}$")
FOLIO_RE = re.compile(r"^\d{1,2}\s*/\s*\d{1,2}$")


def classify_picture(x: float, y: float, w: float, h: float, slide_w: float, slide_h: float) -> str:
    area_ratio = (w * h) / max(slide_w * slide_h, 1.0)
    aspect = w / max(h, 0.05)
    if area_ratio >= 0.28 or h >= slide_h * 0.78:
        return "hero_bleed"
    if w <= 1.45 and h <= 0.65:
        return "logo"
    if aspect <= 0.62 and h >= 2.0:
        return "portrait_mobile"
    return "packshot"


def ingest_pptx(pptx_path: Path, out_dir: Path, persona: str = "champagne-plum") -> dict[str, Any]:
    require_clean_ir([pptx_path.name, persona])
    with checked_package(pptx_path) as source:
        prs = Presentation(source)

    if out_dir.is_symlink() or (out_dir.exists() and any(out_dir.iterdir())):
        raise FileExistsError("use an empty ingest output directory")
    out_dir.mkdir(parents=True, exist_ok=True)
    assets_dir = asset_path(out_dir, "assets")
    assets_dir.mkdir(parents=True, exist_ok=True)
    sw = round(prs.slide_width / 914400.0, 3)
    sh = round(prs.slide_height / 914400.0, 3)

    sha_to_rel: dict[str, str] = {}
    slides_raw: list[dict[str, Any]] = []
    ir_slides: list[dict[str, Any]] = []
    img_counter = 0

    for idx, slide in enumerate(prs.slides, 1):
        t_blocks: list[dict[str, Any]] = []
        tables: list[dict[str, Any]] = []
        pics: list[dict[str, Any]] = []

        for shape in slide.shapes:
            x = round((shape.left or 0) / 914400.0, 2)
            y = round((shape.top or 0) / 914400.0, 2)
            w = round((shape.width or 0) / 914400.0, 2)
            h = round((shape.height or 0) / 914400.0, 2)

            if shape.has_text_frame:
                txt = shape.text_frame.text.strip()
                if txt and not FOLIO_RE.match(txt):
                    pts = [round(r.font.size.pt, 1) for p in shape.text_frame.paragraphs for r in p.runs if r.font.size]
                    t_blocks.append({"x": x, "y": y, "w": w, "h": h, "max_pt": max(pts) if pts else 14.0, "text": txt})

            if shape.has_table:
                rows = [[c.text.strip() for c in row.cells] for row in shape.table.rows]
                if rows:
                    tables.append({"headers": rows[0], "rows": rows[1:]})

            if shape.shape_type == 13:  # PICTURE
                blob = shape.image.blob
                sha = hashlib.sha256(blob).hexdigest()
                if sha not in sha_to_rel:
                    img_counter += 1
                    ext = shape.image.ext.lower()
                    fname = f"media_{img_counter:03d}.{ext}"
                    fpath = asset_path(out_dir, f"assets/{fname}")
                    if fpath.exists():
                        raise FileExistsError("use an empty ingest output directory")
                    fpath.write_bytes(blob)
                    prov = {
                        "subject": f"Extracted from {pptx_path.name} slide {idx}",
                        "asset": {"sha256": sha, "size_px": list(shape.image.size)},
                        "source": {"reference": pptx_path.name, "slide": idx},
                    }
                    asset_path(out_dir, f"assets/{fname}.provenance.json").write_text(json.dumps(prov, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                    sha_to_rel[sha] = f"assets/{fname}"
                kind = classify_picture(x, y, w, h, sw, sh)
                pics.append({"path": sha_to_rel[sha], "x": x, "y": y, "w": w, "h": h, "kind": kind, "size_px": list(shape.image.size)})

        t_blocks.sort(key=lambda b: (b["y"], b["x"]))
        notes = slide.notes_slide.notes_text_frame.text.strip() if (slide.has_notes_slide and slide.notes_slide.notes_text_frame) else ""
        slides_raw.append({"slide": idx, "texts": t_blocks, "tables": tables, "pictures": pics, "notes": notes})

        # Synthesize semantic starter slide
        disp_en = ""
        title_cand = f"Slide {idx}"
        body_texts: list[str] = []
        for tb in t_blocks:
            t_str = tb["text"].strip()
            if not disp_en and tb["max_pt"] >= 36 and ASCII_HEAD_RE.match(t_str):
                disp_en = t_str
            elif title_cand == f"Slide {idx}" and tb["max_pt"] >= 18:
                title_cand = t_str.replace("\n", " ")
            else:
                body_texts.append(t_str)

        sid = f"s{idx:02d}-slide"
        if idx == 1:
            ir_slides.append({
                "id": sid,
                "role": "cover",
                "energy": "hero",
                "display_en": disp_en or None,
                "action_title": title_cand[:24],
                "subtitle": " · ".join(body_texts[:3])[:120],
                "speaker_notes": {"purpose": notes[:240]} if notes else {},
            })
        elif idx == len(prs.slides):
            ir_slides.append({
                "id": sid,
                "role": "closing",
                "energy": "hero",
                "display_en": disp_en or None,
                "action_title": title_cand[:24],
                "subtitle": " · ".join(body_texts[:2])[:120],
                "bullets": [{"heading": f"要点 0{bi+1}", "detail": bt[:52]} for bi, bt in enumerate(body_texts[2:5])],
                "speaker_notes": {"purpose": notes[:240]} if notes else {},
            })
        elif tables:
            ir_slides.append({
                "id": sid,
                "role": "table_matrix",
                "energy": "steady",
                "display_en": disp_en or None,
                "action_title": title_cand[:34],
                "evidence_type": "fact",
                "table": tables[0],
                "speaker_notes": {"purpose": notes[:240]} if notes else {},
            })
        elif any(p["kind"] in ("packshot", "hero_bleed") for p in pics):
            lead_p = next(p for p in pics if p["kind"] in ("packshot", "hero_bleed"))
            ir_slides.append({
                "id": sid,
                "role": "figure_explainer",
                "energy": "shift" if idx % 2 == 0 else "steady",
                "display_en": disp_en or None,
                "action_title": title_cand[:34],
                "media": {"path": lead_p["path"], "caption": body_texts[0][:40] if body_texts else ""},
                "bullets": [{"heading": bt.split("\n")[0][:18], "detail": bt.replace("\n", " ")[:52]} for bt in body_texts[1:4]] or [{"heading": "视觉要点", "detail": title_cand[:48]}],
                "speaker_notes": {"purpose": notes[:240]} if notes else {},
            })
        else:
            ir_slides.append({
                "id": sid,
                "role": "evidence_wall",
                "energy": "shift" if idx % 3 == 0 else "steady",
                "display_en": disp_en or None,
                "action_title": title_cand[:34],
                "evidence_type": "observation",
                "bullets": [{"heading": bt.split("\n")[0][:18], "detail": bt.replace("\n", " ")[:52]} for bt in body_texts[:4]] or [{"heading": "核心内容", "detail": title_cand[:48]}],
                "speaker_notes": {"purpose": notes[:240]} if notes else {},
            })

    manifest = {
        "source_pptx": pptx_path.name,
        "slide_width_in": sw,
        "slide_height_in": sh,
        "slide_count": len(slides_raw),
        "unique_images_extracted": len(sha_to_rel),
        "total_picture_placements": sum(len(s["pictures"]) for s in slides_raw),
        "slides": slides_raw,
    }
    asset_path(out_dir, "raw-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    deck_ir = {
        "schema_version": "1.0",
        "meta": {
            "title": pptx_path.stem,
            "persona": persona,
            "chrome_mode": "editorial-clean",
            "density": "reading-first",
            "white_label": True,
        },
        "ledger": {"sources": [{"id": "S1", "title": f"{pptx_path.name} 原始演示文稿备注台账", "evidence_type": "fact"}]},
        "slides": [{k: v for k, v in sl.items() if v is not None} for sl in ir_slides],
    }
    asset_path(out_dir, "deck-ir.json").write_text(json.dumps(deck_ir, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    return {
        "ok": True,
        "slide_count": len(slides_raw),
        "unique_images_extracted": len(sha_to_rel),
        "total_picture_placements": manifest["total_picture_placements"],
        "manifest": str(out_dir / "raw-manifest.json"),
        "deck_ir": str(out_dir / "deck-ir.json"),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Reverse PPTX-to-Semantic-IR Extractor")
    parser.add_argument("--pptx", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--persona", default="champagne-plum")
    args = parser.parse_args()

    res = ingest_pptx(args.pptx, args.out_dir, persona=args.persona)
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
