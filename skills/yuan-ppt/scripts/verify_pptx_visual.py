#!/usr/bin/env python3
"""
verify_pptx_visual.py — Stage 3b Real LibreOffice PPTX Visual QA, Contact-Sheet
Stitcher (HTML & PPTX), PDF Text-Selectability Probe, and `repair_packet.json` Emitter.
"""
from __future__ import annotations

import argparse
import json
import math
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

from deck_security import checked_package


def stitch_contact_sheet(png_files: list[Path], out_path: Path, title_prefix: str = "Slide", cols: int = 3, thumb_w: int = 640) -> dict[str, Any]:
    if not png_files:
        return {"created": False, "count": 0}
    thumbs: list[tuple[str, Image.Image, float]] = []
    near_blank: list[int] = []

    for idx, p in enumerate(png_files, 1):
        with Image.open(p) as im:
            im_rgb = im.convert("RGB")
            w, h = im_rgb.size
            # Sample ink variance relative to top-left corner pixel
            px = im_rgb.load()
            r0, g0, b0 = px[min(20, w - 1), min(20, h - 1)]
            non_bg = 0
            samples = 0
            step = max(8, w // 90)
            for sy in range(20, max(21, h - 20), step):
                for sx in range(20, max(21, w - 20), step):
                    samples += 1
                    r, g, b = px[sx, sy]
                    if abs(r - r0) + abs(g - g0) + abs(b - b0) > 26:
                        non_bg += 1
            ink_ratio = round(non_bg / max(samples, 1), 4)
            if ink_ratio < 0.01:
                near_blank.append(idx)
            th = int(thumb_w * (h / max(w, 1)))
            thumbs.append((f"{title_prefix} {idx:02d} (ink {ink_ratio*100:.1f}%)", im_rgb.resize((thumb_w, th), Image.Resampling.LANCZOS), ink_ratio))

    pad = 24
    hdr = 30
    cell_h = thumbs[0][1].height + hdr
    rows = math.ceil(len(thumbs) / cols)
    sheet_w = pad + cols * (thumb_w + pad)
    sheet_h = pad + rows * (cell_h + pad)
    sheet = Image.new("RGB", (sheet_w, sheet_h), (24, 28, 35))
    draw = ImageDraw.Draw(sheet)

    for i, (label, img, _) in enumerate(thumbs):
        r, c = divmod(i, cols)
        x = pad + c * (thumb_w + pad)
        y = pad + r * (cell_h + pad)
        draw.rectangle([x - 1, y + hdr - 1, x + thumb_w + 1, y + hdr + img.height + 1], outline=(71, 85, 105), width=1)
        draw.text((x + 2, y + 6), label, fill=(226, 232, 240))
        sheet.paste(img, (x, y + hdr))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, format="PNG")
    return {"created": True, "path": str(out_path), "count": len(thumbs), "near_blank_slides": near_blank}


def verify_pptx_visual(pptx_path: Path, out_dir: Path) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    pdftoppm = shutil.which("pdftoppm")
    if not soffice or not pdftoppm:
        return {
            "ok": True,
            "skipped": True,
            "evidence_level": "static-only",
            "reason": f"Missing renderer binary (soffice={bool(soffice)}, pdftoppm={bool(pdftoppm)})",
        }

    pages_dir = out_dir / "pptx-pages"
    pages_dir.mkdir(parents=True, exist_ok=True)
    for old in pages_dir.glob("*.png"):
        old.unlink()

    with tempfile.TemporaryDirectory(prefix="yuan-ppt-lo-") as lo_tmp:
        lo_profile = Path(lo_tmp) / "profile"
        lo_out = Path(lo_tmp) / "out"
        lo_out.mkdir(parents=True, exist_ok=True)
        # Render the exact validated bytes in the isolated office profile.
        snapshot = Path(lo_tmp) / "input.pptx"
        with checked_package(pptx_path) as source, snapshot.open("wb") as target:
            shutil.copyfileobj(source, target)
        cmd = [
            soffice,
            f"-env:UserInstallation=file://{lo_profile.as_posix()}",
            "--headless",
            "--convert-to",
            "pdf",
            "--outdir",
            str(lo_out),
            str(snapshot),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
        if res.returncode != 0:
            return {"ok": False, "evidence_level": "local-runtime", "error": f"soffice failed: {res.stderr[:300]}"}
        pdf_files = list(lo_out.glob("*.pdf"))
        if not pdf_files:
            return {"ok": False, "evidence_level": "local-runtime", "error": "soffice produced no PDF"}
        lo_pdf = pdf_files[0]
        r2 = subprocess.run([pdftoppm, "-png", "-r", "120", str(lo_pdf), str(pages_dir / "slide")], capture_output=True, text=True, timeout=90)
        if r2.returncode != 0:
            return {"ok": False, "evidence_level": "local-runtime", "error": f"pdftoppm failed: {r2.stderr[:300]}"}

    pngs = sorted(pages_dir.glob("slide-*.png"))
    sheet_info = stitch_contact_sheet(pngs, out_dir / "pptx-contact-sheet.png", title_prefix="PPTX Slide")
    ok = len(pngs) > 0 and len(sheet_info.get("near_blank_slides", [])) == 0
    return {
        "ok": ok,
        "evidence_level": "local-runtime",
        "rendered_slides": len(pngs),
        "near_blank_slides": sheet_info.get("near_blank_slides", []),
        "contact_sheet": sheet_info.get("path"),
        "pages_dir": str(pages_dir),
    }


def check_pdf_vector_selectable(pdf_path: Path | None) -> dict[str, Any]:
    if not pdf_path or not pdf_path.is_file():
        return {"checked": False}
    raw = pdf_path.read_bytes()
    # Chromium vector PDF embeds Type0/TrueType fonts and text streams (/Font + /ToUnicode)
    has_font = b"/Font" in raw
    has_tounicode = b"/ToUnicode" in raw
    return {
        "checked": True,
        "bytes": len(raw),
        "has_embedded_fonts": has_font,
        "selectable_vector_pdf": has_font and has_tounicode,
    }


def build_repair_packet(stage1: dict[str, Any] | None, stage2: dict[str, Any] | None, stage3_html: dict[str, Any] | None, stage3_pptx: dict[str, Any] | None) -> dict[str, Any]:
    items: list[dict[str, Any]] = []
    if stage1:
        for sev in ("p0", "p1"):
            for it in stage1.get(sev) or []:
                items.append({"layer": "stage1-ir", "severity": sev.upper(), **it})
    if stage2:
        for lane in ("pptx", "html"):
            sub = stage2.get(lane) or {}
            for err in sub.get("errors") or []:
                items.append({"layer": f"stage2-{lane}", "severity": "P0", "slide_id": "<deck>", "rule": f"{lane}_audit", "message": err, "fix": "Repair deck-ir.json or compiler rule and recompile."})
    if stage3_html and not stage3_html.get("skipped"):
        for s in stage3_html.get("slides") or []:
            if s.get("overflow_y") or s.get("overflow_x") or s.get("out_of_bounds", 0) > 0:
                items.append({"layer": "stage3-html", "severity": "P0", "slide_id": s["slide_id"], "rule": "dom_overflow", "message": f"DOM overflow/out-of-bounds detected on {s['slide_id']}", "fix": "Tighten bullet copy or split into two slides in deck-ir.json."})
            if s.get("overlap_count", 0) > 0:
                items.append({"layer": "stage3-html", "severity": "P0", "slide_id": s["slide_id"], "rule": "dom_overlap", "message": f"{s['overlap_count']} overlapping cards on {s['slide_id']}", "fix": "Reduce block count or change slide role in deck-ir.json."})
    if stage3_pptx and not stage3_pptx.get("skipped"):
        for nb in stage3_pptx.get("near_blank_slides") or []:
            items.append({"layer": "stage3-pptx", "severity": "P0", "slide_id": f"slide-{nb}", "rule": "pptx_blank_slide", "message": f"LibreOffice rendered slide {nb} appears near-blank.", "fix": "Inspect slide content and rebuild."})
    p0_cnt = sum(1 for i in items if i["severity"] == "P0")
    return {"ok": p0_cnt == 0, "p0_count": p0_cnt, "total_items": len(items), "repairs": items}


def main() -> None:
    parser = argparse.ArgumentParser(description="Stage 3b LibreOffice PPTX Visual QA & Contact Sheet Stitcher")
    parser.add_argument("--pptx", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--html-pages-dir", type=Path, help="Optional HTML PNG dir to stitch html-contact-sheet.png")
    parser.add_argument("--pdf", type=Path, help="Optional vector PDF to verify selectable text fonts")
    parser.add_argument("--stage1", type=Path)
    parser.add_argument("--stage2", type=Path)
    parser.add_argument("--stage3-html", type=Path)
    parser.add_argument("--repair-out", type=Path)
    args = parser.parse_args()

    pptx_rep = verify_pptx_visual(args.pptx, args.out_dir)
    if args.html_pages_dir and args.html_pages_dir.is_dir():
        h_pngs = sorted(args.html_pages_dir.glob("slide-*.png"))
        pptx_rep["html_contact_sheet"] = stitch_contact_sheet(h_pngs, args.out_dir / "html-contact-sheet.png", title_prefix="HTML Slide")
    if args.pdf:
        pptx_rep["vector_pdf_check"] = check_pdf_vector_selectable(args.pdf)

    (args.out_dir / "stage3-pptx-qa.json").write_text(json.dumps(pptx_rep, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    s1 = json.loads(args.stage1.read_text(encoding="utf-8")) if args.stage1 and args.stage1.is_file() else None
    s2 = json.loads(args.stage2.read_text(encoding="utf-8")) if args.stage2 and args.stage2.is_file() else None
    s3h = json.loads(args.stage3_html.read_text(encoding="utf-8")) if args.stage3_html and args.stage3_html.is_file() else None
    repair = build_repair_packet(s1, s2, s3h, pptx_rep)
    if args.repair_out:
        args.repair_out.parent.mkdir(parents=True, exist_ok=True)
        args.repair_out.write_text(json.dumps(repair, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(json.dumps({"pptx_visual": pptx_rep, "repair_packet": repair}, ensure_ascii=False, indent=2))
    sys.exit(0 if pptx_rep.get("ok") and repair["ok"] else 1)


if __name__ == "__main__":
    main()
