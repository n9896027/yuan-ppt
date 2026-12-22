#!/usr/bin/env python3
"""
run_self_test.py — End-to-End Deterministic Self-Test & PPT-Skill-Bench v1.2 Runner.

Executes the full real pipeline on isolated temporary (or --out-dir) workspaces:
  1. B1 Commercial Due-Diligence 9-slide deck (+ protectedRegion figure explainer slide):
     Stage 1 validate_ir -> Track A compile_pptx -> Track B compile_html -> Stage 2 audit_outputs
     -> Stage 3a Pipe-CDP vector PDF + DOM overflow/overlap check -> Stage 3b LibreOffice PPTX
     visual render + contact sheets + repair_packet.json
  2. 3-Style Real Audition previews (`init_deck.py audition`)
  3. Markdown + CSV Multi-Source Intake (`init_deck.py from-markdown --csv`)
  4. Browser Micro-Editor & @slide-comment Round-Trip Sync (`apply_patch.py` -> recompile HTML & PPTX)
  5. B2 Corporate Template Preservation (`template_bridge.py inspect` + `fill` + `--original` audit)
  6. B6 Adversarial Dirty & Credential Fail-Closed Suite (secret exit code 2, prompt leak, slop, drift)
  7. Runs `bench_score.py` on observed real artifacts and prints verified PPT-Skill-Bench v1.2 score!
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from lxml import html
from PIL import Image, ImageDraw
from pptx import Presentation

EVALS_DIR = Path(__file__).resolve().parent
SKILL_ROOT = EVALS_DIR.parent
REPO_ROOT = SKILL_ROOT.parent.parent
SCRIPTS = SKILL_ROOT / "scripts"
CASES = EVALS_DIR / "cases"


def run_cmd(cmd: list[str], expect_codes: tuple[int, ...] = (0,)) -> subprocess.CompletedProcess[str]:
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode not in expect_codes:
        raise RuntimeError(f"Command failed (rc={r.returncode}, expected {expect_codes}): {' '.join(cmd)}\nSTDOUT:\n{r.stdout[:600]}\nSTDERR:\n{r.stderr[:600]}")
    return r


def create_test_image_with_provenance(dest_dir: Path) -> tuple[Path, Path]:
    img_path = dest_dir / "site-cabinet.png"
    im = Image.new("RGB", (1120, 760), (14, 24, 38))
    draw = ImageDraw.Draw(im)
    # Subtle engineering blueprint grid
    for gx in range(40, 1080, 40):
        draw.line([(gx, 40), (gx, 720)], fill=(26, 40, 62), width=1)
    for gy in range(40, 720, 40):
        draw.line([(40, gy), (1080, gy)], fill=(26, 40, 62), width=1)
    # Outer enclosure frame & corner registration ticks
    draw.rectangle([76, 76, 1044, 684], outline=(148, 176, 208), width=3)
    draw.rectangle([92, 92, 1028, 668], outline=(58, 86, 120), width=1)
    # Module Bay 01: Left 314Ah LFP Battery Rack (8 stacked cell trays)
    draw.rectangle([124, 132, 512, 628], fill=(22, 42, 68), outline=(96, 165, 250), width=2)
    for row_i in range(7):
        ry = 178 + row_i * 60
        draw.rectangle([150, ry, 486, ry + 42], fill=(30, 62, 102), outline=(120, 176, 236), width=1)
        draw.line([(176, ry + 21), (460, ry + 21)], fill=(224, 179, 106), width=2)
    # Module Bay 02: Top-Right Liquid Cooling Manifold
    draw.rectangle([556, 132, 996, 364], fill=(18, 52, 54), outline=(52, 211, 153), width=2)
    for px_i in range(4):
        cx = 606 + px_i * 92
        draw.ellipse([cx, 198, cx + 56, 254], fill=(24, 88, 86), outline=(110, 231, 183), width=2)
    draw.line([(512, 248), (556, 248)], fill=(52, 211, 153), width=4)
    # Module Bay 03: Bottom-Right PCS + EMS Telemetry Gateway
    draw.rectangle([556, 396, 996, 628], fill=(46, 36, 24), outline=(224, 179, 106), width=2)
    draw.rectangle([590, 444, 760, 584], fill=(66, 50, 30), outline=(251, 191, 36), width=2)
    for b_i in range(5):
        by = 456 + b_i * 24
        draw.line([(794, by), (956, by)], fill=(224, 179, 106), width=3)
    draw.line([(512, 512), (556, 512)], fill=(224, 179, 106), width=4)

    im.save(img_path, format="PNG")
    sha = hashlib.sha256(img_path.read_bytes()).hexdigest()
    prov_path = img_path.with_name(img_path.name + ".provenance.json")
    prov_path.write_text(json.dumps({
        "subject": "215kWh 标准工商业储能柜内部模块结构示意",
        "asset": {"sha256": sha},
        "source": {"author": "Yuan-PPT Self-Test", "license": "MIT", "reference": "local synthetic blueprint fixture"},
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return img_path, prov_path


def create_corporate_template(dest: Path) -> Path:
    prs = Presentation()
    s1 = prs.slides.add_slide(prs.slide_layouts[0])
    if s1.shapes.title:
        s1.shapes.title.text = "CORPORATE TEMPLATE COVER PLACEHOLDER"
    s2 = prs.slides.add_slide(prs.slide_layouts[1])
    if s2.shapes.title:
        s2.shapes.title.text = "SAMPLE SLIDE TO BE REPLACED"
    prs.save(str(dest))
    return dest


def run_suite(work_dir: Path, ci_mode: bool = False) -> dict[str, Any]:
    work_dir.mkdir(parents=True, exist_ok=True)
    b1_dir = work_dir / "b1"
    qa_dir = b1_dir / "qa"
    dist_dir = b1_dir / "dist"
    assets_dir = b1_dir / "assets"
    for d in (qa_dir, dist_dir, assets_dir):
        d.mkdir(parents=True, exist_ok=True)

    # Load B1 and append a 10th protectedRegion figure_explainer slide to test media provenance + crop math
    b1_ir = json.loads((CASES / "b1_commercial_dd.json").read_text(encoding="utf-8"))
    create_test_image_with_provenance(assets_dir)
    fig_slide = {
        "id": "s08b-cabinet-anatomy",
        "role": "figure_explainer",
        "energy": "shift",
        "narrative_stage": "ground",
        "kicker": "HARDWARE ARCHITECTURE",
        "action_title": "215kWh 标准柜模块化舱体使现场安装由 5 天压缩至 1.2 天",
        "takeaway": "独立电池簇、液冷温控与 EMS 舱物理隔离，既降维保成本又符合消防间距规范。",
        "evidence_type": "fact",
        "source_ids": ["S1", "S3"],
        "media": {
            "path": "assets/site-cabinet.png",
            "alt": "215kWh 储能标准柜三舱模块化结构剖面",
            "caption": "图：标准柜三舱物理隔离结构（合成架构示意）",
            "composition": {
                "fit": "cover",
                "protectedRegion": {"x": 0.06, "y": 0.08, "width": 0.88, "height": 0.84},
                "intent": "完整保留三个功能舱体轮廓，不得裁切左右边界",
            },
        },
        "bullets": [
            {"heading": "① 左侧主电池簇舱", "detail": "预装一线 314Ah 电芯模块，出厂完成均衡标定，免现场接线", "icon": "layers", "evidence_type": "fact"},
            {"heading": "② 右上液冷温控舱", "detail": "单簇温差控制在 2.5℃ 以内，延长循环寿命 18%", "icon": "cpu", "evidence_type": "fact"},
            {"heading": "③ 右下变流与 EMS 舱", "detail": "支持远程 OTA 与毫秒级并离网切换，减少 28% 现场派单", "icon": "zap", "evidence_type": "observation"},
        ],
        "speaker_notes": {
            "purpose": "直观说明标准化硬件为何能同时降低交付与维保成本。",
            "talk_points": ["保护区契约保证三舱在 HTML 与 PPTX 中均完整可见"],
            "minutes": 1.5,
        },
    }
    b1_ir["slides"].insert(7, fig_slide)
    b1_ir_path = b1_dir / "deck-ir.json"
    b1_ir_path.write_text(json.dumps(b1_ir, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # 1. Stage 1 Validate IR (+ zero-drift self-check)
    s1_out = qa_dir / "stage1-ir.json"
    run_cmd([sys.executable, str(SCRIPTS / "validate_ir.py"), "--ir", str(b1_ir_path), "--draft-ir", str(b1_ir_path), "--out", str(s1_out)])
    stage1 = json.loads(s1_out.read_text(encoding="utf-8"))

    # 2. Track A PPTX + Track B HTML
    pptx_path = dist_dir / "deck.pptx"
    html_path = dist_dir / "deck.html"
    run_cmd([sys.executable, str(SCRIPTS / "compile_pptx.py"), "--ir", str(b1_ir_path), "--out", str(pptx_path)])
    run_cmd([sys.executable, str(SCRIPTS / "compile_html.py"), "--ir", str(b1_ir_path), "--out", str(html_path)])

    # 3. Stage 2 Output Audit
    s2_out = qa_dir / "stage2-audit.json"
    # Preserve the failed audit as evidence for a failing CI score. Use this
    # process's stdout so a previous report cannot mask a crashed command.
    audit = run_cmd([sys.executable, str(SCRIPTS / "audit_outputs.py"), "--ir", str(b1_ir_path),
                     "--pptx", str(pptx_path), "--html", str(html_path), "--out", str(s2_out)],
                    expect_codes=(0, 1) if ci_mode else (0,))
    stage2 = json.loads(audit.stdout)
    if audit.returncode != int(not stage2["ok"]):
        raise RuntimeError("Audit status did not match its exit code")

    # Verify protectedRegion attribute exists in HTML
    html_raw = html_path.read_text(encoding="utf-8")
    protected_ok = 'data-protected-region=' in html_raw and 'data-image-fit=' in html_raw

    # 4. Stage 3a Chromium Pipe-CDP & Stage 3b LibreOffice Visual QA (skipped in CI)
    stage3_html: dict[str, Any] = {"skipped": True, "status": "not_run"}
    stage3_pptx: dict[str, Any] = {"skipped": True, "status": "not_run"}
    repair_path = qa_dir / "repair_packet.json"
    if not ci_mode and not shutil.which("node"):
        raise RuntimeError("Full verification requires Node.js. Use --ci for static checks.")
    if not ci_mode:
        pdf_path = dist_dir / "deck.pdf"
        run_cmd(["node", str(SCRIPTS / "build_pdf_and_qa.mjs"), "--html", str(html_path), "--out-dir", str(qa_dir), "--pdf-out", str(pdf_path)])
        stage3_html = json.loads((qa_dir / "stage3-html-qa.json").read_text(encoding="utf-8"))
        pptx_vis_dir = qa_dir / "pptx-visual"
        run_cmd([
            sys.executable, str(SCRIPTS / "verify_pptx_visual.py"),
            "--pptx", str(pptx_path),
            "--out-dir", str(pptx_vis_dir),
            "--html-pages-dir", str(stage3_html.get("html_pages_dir") or (qa_dir / "html-pages")),
            "--pdf", str(pdf_path),
            "--stage1", str(s1_out),
            "--stage2", str(s2_out),
            "--stage3-html", str(qa_dir / "stage3-html-qa.json"),
            "--repair-out", str(repair_path),
        ])
        stage3_pptx = json.loads((pptx_vis_dir / "stage3-pptx-qa.json").read_text(encoding="utf-8"))
    else:
        repair_path.write_text(json.dumps({"ok": False, "skipped": True, "repairs": []}, indent=2) + "\n", encoding="utf-8")

    repair_pkt = json.loads(repair_path.read_text(encoding="utf-8"))

    # 5. Test 3-style audition
    aud_dir = work_dir / "audition"
    aud_res = json.loads(run_cmd([sys.executable, str(SCRIPTS / "init_deck.py"), "audition", "--ir", str(b1_ir_path), "--out-dir", str(aud_dir)]).stdout)
    audition_ok = aud_res.get("ok") and len(aud_res.get("previews", [])) == 3 and Path(aud_res["index"]).is_file()

    # 6. Test Markdown + CSV multi-source intake
    md_dir = work_dir / "md_intake"
    md_dir.mkdir(exist_ok=True)
    md_f = md_dir / "brief.md"
    csv_f = md_dir / "metrics.csv"
    md_f.write_text("# 产品季度复盘\n\n## 获客成本下降 22% 带来毛利修复\n- 自然流量：占比提升至 58%\n- 复购率：老客 90 天复购达 41%\n", encoding="utf-8")
    csv_f.write_text("渠道,GMV,毛利率\n直销,1200万,38%\n经销,960万,33%\n", encoding="utf-8")
    md_ir = md_dir / "deck-ir.json"
    md_res = json.loads(run_cmd([sys.executable, str(SCRIPTS / "init_deck.py"), "from-markdown", "--md", str(md_f), "--csv", str(csv_f), "--out", str(md_ir)]).stdout)
    md_ok = md_res.get("ok") and md_res.get("slides", 0) >= 4

    # 7. Test Browser Patch Round-Trip (apply_patch -> recompile BOTH HTML & PPTX)
    patch_file = work_dir / "deck-patch.json"
    patched_title = "有条件批准首期 1,800 万元分期实缴，聚焦高价差直销双轨"
    patch_file.write_text(json.dumps({
        "schema_version": "1.0",
        "edits": [{"slide_id": "s02-summary", "field": "action_title", "value": patched_title}],
        "comments": [{"id": "c-1", "slide_id": "s04-revenue-chart", "target": "action_title", "text": "补充说明 71% 在手订单合同口径"}],
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    patched_ir = b1_dir / "deck-ir-patched.json"
    p_res = json.loads(run_cmd([sys.executable, str(SCRIPTS / "apply_patch.py"), "--ir", str(b1_ir_path), "--patch", str(patch_file), "--out", str(patched_ir)]).stdout)
    p_html = work_dir / "patched.html"
    p_pptx = work_dir / "patched.pptx"
    run_cmd([sys.executable, str(SCRIPTS / "compile_html.py"), "--ir", str(patched_ir), "--out", str(p_html)])
    run_cmd([sys.executable, str(SCRIPTS / "compile_pptx.py"), "--ir", str(patched_ir), "--out", str(p_pptx)])
    prs_p = Presentation(str(p_pptx))
    # Compare visible text, ignoring only the layout engine's word joiner.
    pptx_has_patch = any(patched_title == sh.text.replace("\u2060", "")
                         for sh in prs_p.slides[1].shapes if sh.has_text_frame)
    document = html.fromstring(p_html.read_text(encoding="utf-8"))
    headings = document.xpath('//section[@data-slide-id="s02-summary"]//*[@data-field="action_title"]')
    html_has_patch = any(el.text_content() == patched_title for el in headings)
    patch_roundtrip_ok = bool(p_res.get("applied_edits") == 1 and p_res.get("applied_comments") == 1 and pptx_has_patch and html_has_patch)

    if not patch_roundtrip_ok:
        raise RuntimeError("patch did not reach both rendered titles")

    # 8. Test B2 Corporate Template Preservation
    b2_dir = work_dir / "b2_template"
    b2_dir.mkdir(exist_ok=True)
    corp_tpl = create_corporate_template(b2_dir / "corp.pptx")
    tpl_manifest = b2_dir / "template-manifest.json"
    run_cmd([sys.executable, str(SCRIPTS / "template_bridge.py"), "inspect", "--template", str(corp_tpl), "--out", str(tpl_manifest)])
    b2_out_pptx = b2_dir / "branded.pptx"
    fill_res = json.loads(run_cmd([sys.executable, str(SCRIPTS / "template_bridge.py"), "fill", "--template", str(corp_tpl), "--ir", str(CASES / "b2_template_content.json"), "--out", str(b2_out_pptx)]).stdout)
    b2_audit_path = b2_dir / "b2-audit.json"
    run_cmd([sys.executable, str(SCRIPTS / "audit_outputs.py"), "--pptx", str(b2_out_pptx), "--original", str(corp_tpl), "--out", str(b2_audit_path)])
    b2_audit = json.loads(b2_audit_path.read_text(encoding="utf-8"))
    template_ok = bool(b2_audit["pptx"]["ok"] and b2_audit["pptx"]["template_preserved"] and fill_res["slides_added"] == 4)

    # 9. Test B6 Adversarial Dirty & Credential Fail-Closed
    b6_r = run_cmd([sys.executable, str(SCRIPTS / "validate_ir.py"), "--ir", str(CASES / "b6_adversarial_dirty.json")], expect_codes=(1,))
    b6_rep = json.loads(b6_r.stdout)
    b6_rules = {it["rule"] for it in b6_rep["p0"] + b6_rep["p1"]}
    # Credential fail-closed check (synthetic fake key)
    sec_ir = work_dir / "secret-test.json"
    fake_secret = "sk-" + "testFAKEkey1234567890abcdef"
    sec_ir.write_text(json.dumps({"schema_version": "1.0", "meta": {"title": fake_secret, "persona": "executive-navy", "density": "reading-first"}, "slides": []}), encoding="utf-8")
    sec_r = run_cmd([sys.executable, str(SCRIPTS / "validate_ir.py"), "--ir", str(sec_ir)], expect_codes=(2,))
    secret_not_echoed = fake_secret not in (sec_r.stdout + sec_r.stderr)
    # Drift detection check
    drifted_ir = work_dir / "drifted.json"
    drifted_data = json.loads(b1_ir_path.read_text(encoding="utf-8"))
    drifted_data["slides"][1]["kpis"][0]["value"] = "9.99 亿"
    drifted_ir.write_text(json.dumps(drifted_data, ensure_ascii=False), encoding="utf-8")
    drift_r = run_cmd([sys.executable, str(SCRIPTS / "validate_ir.py"), "--ir", str(drifted_ir), "--draft-ir", str(b1_ir_path)], expect_codes=(1,))
    drift_caught = "numerical_or_citation_drift" in drift_r.stdout

    adversarial_ok = (
        {"placeholder_leak", "prompt_leak", "white_label_violation", "unknown_source_id"}.issubset(b6_rules)
        and secret_not_echoed
        and drift_caught
    )

    # 10. Verify the 16 palettes and eight layout families.
    sys.path.insert(0, str(SCRIPTS))
    from audit_outputs import PERSONAS, wcag_contrast  # noqa: E402
    all_wcag_ok = all(
        wcag_contrast(p["ink"], p["bg"]) >= 4.5
        and wcag_contrast(p["muted"], p["bg"]) >= 4.5
        and wcag_contrast(p["cover_ink"], p["cover_bg"]) >= 4.5
        and wcag_contrast(p["accent"], p["bg"]) >= 3.0
        and wcag_contrast(p["cover_accent"], p["cover_bg"]) >= 4.5
        for p in PERSONAS.values()
    )
    families = {p.get("layout_family") for p in PERSONAS.values() if p.get("layout_family")}
    structural_families_ok = len(families) >= 8
    import chart_engine  # noqa: E402
    from validate_ir import ALLOWED_DIAGRAM_TYPES
    slides = Presentation(pptx_path).slides
    waterfall_ok = any(
        slide.get("chart", {}).get("type") == "waterfall"
        and all(any(step["label"] in sh.text for sh in native.shapes if sh.has_text_frame)
                for step in slide["chart"]["steps"])
        for slide, native in zip(b1_ir["slides"], slides)
    )

    # 11. Test reverse .pptx ingestion (`ingest_pptx.py`)
    ing_dir = work_dir / "ingested"
    run_cmd([sys.executable, str(SCRIPTS / "ingest_pptx.py"), "--pptx", str(dist_dir / "deck.pptx"), "--out-dir", str(ing_dir)])
    ing_ok = (ing_dir / "deck-ir.json").is_file() and (ing_dir / "raw-manifest.json").is_file()

    # Run repository audit
    repo_r = run_cmd([sys.executable, str(REPO_ROOT / "scripts" / "check_repository.py")])

    evidence_bundle: dict[str, Any] = {
        "subject": "yuan-ppt v1.4.0",
        "evaluation_mode": "static-ci" if ci_mode else "full",
        "stage1": stage1,
        "stage2": stage2,
        "stage3_html": stage3_html,
        "stage3_pptx": stage3_pptx,
        "suite": {
            "drift_check_passed": bool(stage1.get("drift_check", {}).get("ok")) and drift_caught,
            "adversarial_b6_blocked": adversarial_ok,
            "personas_count": len(PERSONAS),
            "all_personas_wcag_pass": all_wcag_ok,
            "structural_families_verified": structural_families_ok,
            "audition_3_styles_ok": audition_ok,
            "protected_region_verified": protected_ok,
            "chart_types_supported": len(chart_engine.RENDERERS),
            "diagram_archetypes_supported": len(ALLOWED_DIAGRAM_TYPES),
            "waterfall_native_shapes_ok": waterfall_ok,
            "patch_roundtrip_synced": patch_roundtrip_ok,
            "template_b2_preserved": template_ok,
            "template_unused_placeholders_cleaned": fill_res.get("unused_placeholders_cleaned", 0) > 0,
            "markdown_csv_intake_ok": md_ok,
            "pptx_reverse_ingest_ok": ing_ok,
            "repair_packet_ok": bool(repair_pkt.get("ok")),
            "zero_telemetry_and_repo_audit_ok": repo_r.returncode == 0,
        },
    }
    ev_path = work_dir / "evidence-bundle.json"
    ev_path.write_text(json.dumps(evidence_bundle, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    bench_out = work_dir / "bench-score.json"
    result = run_cmd([sys.executable, str(SCRIPTS / "bench_score.py"), "--evidence", str(ev_path),
                      "--repo-root", str(REPO_ROOT), "--out", str(bench_out)], expect_codes=(0, 1))
    bench = json.loads(result.stdout)
    if result.returncode != int(not bench["target_met"]):
        raise RuntimeError("Benchmark status did not match its exit code")
    return bench


def main() -> None:
    parser = argparse.ArgumentParser(description="Yuan-PPT End-to-End Self-Test & PPT-Skill-Bench v1.2 Runner")
    parser.add_argument("--ci", action="store_true", help="Skip Chromium/LibreOffice visual steps in headless CI")
    parser.add_argument("--out-dir", type=Path, help="Persist generated artifacts and contact sheets to this directory")
    args = parser.parse_args()

    if args.out_dir:
        bench = run_suite(args.out_dir.resolve(), ci_mode=args.ci)
    else:
        with tempfile.TemporaryDirectory(prefix="yuan-ppt-selftest-") as d:
            bench = run_suite(Path(d), ci_mode=args.ci)

    print(json.dumps(bench, ensure_ascii=False, indent=2))
    if not bench["target_met"] or (not args.ci and bench["not_run"]):
        sys.exit(1)


if __name__ == "__main__":
    main()
