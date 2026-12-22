#!/usr/bin/env python3
"""Comprehensive unit tests for yuan-ppt v1.3.0."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = REPO_ROOT / "skills" / "yuan-ppt" / "scripts"
CASES = REPO_ROOT / "skills" / "yuan-ppt" / "evals" / "cases"
sys.path.insert(0, str(SCRIPTS))

import apply_patch  # noqa: E402
import audit_outputs  # noqa: E402
import chart_engine  # noqa: E402
import compile_html  # noqa: E402
import compile_pptx  # noqa: E402
import diagram_engine  # noqa: E402
import ingest_pptx  # noqa: E402
import prose_gate  # noqa: E402
import template_bridge  # noqa: E402
import validate_ir  # noqa: E402


class TestYuanPpt(unittest.TestCase):
    def test_all_16_personas_and_8_families_pass_wcag(self) -> None:
        self.assertEqual(len(audit_outputs.PERSONAS), 16)
        families = {p.get("layout_family") for p in audit_outputs.PERSONAS.values()}
        self.assertEqual(
            families,
            {
                "boardroom-editorial",
                "swiss-grid",
                "editorial-print",
                "dark-instrument",
                "atelier-luxury",
                "architectural-blueprint",
                "zen-washi",
                "startup-neo",
            },
        )
        for pid, p in audit_outputs.PERSONAS.items():
            c_body = audit_outputs.wcag_contrast(p["ink"], p["bg"])
            c_cover = audit_outputs.wcag_contrast(p["cover_ink"], p["cover_bg"])
            c_cacc = audit_outputs.wcag_contrast(p["cover_accent"], p["cover_bg"])
            c_acc = audit_outputs.wcag_contrast(p["accent"], p["bg"])
            self.assertGreaterEqual(c_body, 4.5, f"{pid} ink/bg={c_body}")
            self.assertGreaterEqual(c_cover, 4.5, f"{pid} cover_ink/cover_bg={c_cover}")
            self.assertGreaterEqual(c_cacc, 4.5, f"{pid} cover_accent/cover_bg={c_cacc}")
            self.assertGreaterEqual(c_acc, 3.0, f"{pid} accent/bg={c_acc}")

    def test_new_families_dual_track_html_and_pptx(self) -> None:
        base_ir = json.loads((CASES / "b1_commercial_dd.json").read_text(encoding="utf-8"))
        for pid in ("cobalt-blueprint", "drafting-vellum", "celadon-ink", "cinnabar-scroll", "stripe-studio", "amber-pitch"):
            ir = json.loads(json.dumps(base_ir))
            ir["meta"]["persona"] = pid
            ir["slides"] = ir["slides"][:3]
            vrep = validate_ir.validate_ir(ir, CASES)
            self.assertTrue(vrep["ok"], f"{pid} Stage 1 errors: {vrep['p0']}")
            with tempfile.TemporaryDirectory() as d:
                tmp = Path(d)
                hp = tmp / f"{pid}.html"
                pp = tmp / f"{pid}.pptx"
                rh = compile_html.compile_html(ir, hp, CASES)
                rp = compile_pptx.compile_pptx(ir, pp, CASES)
                self.assertTrue(rh["ok"])
                self.assertTrue(rp["ok"])
                self.assertEqual(audit_outputs.audit_pptx(pp)["editable_fidelity"], 1.0)
                ah = audit_outputs.audit_html(hp, ir)
                self.assertTrue(ah["ok"], f"{pid} HTML audit errors: {ah['errors']}")
                self.assertTrue(ah["offline_zero_cdn"])

    def test_prose_gate_anti_slop_and_zero_drift(self) -> None:
        slop = "在当今AI飞速发展的时代背景下，这不仅仅是一次更新更是一场质的跃迁，赋能生态闭环。"
        rep = prose_gate.scan_prose(slop)
        self.assertGreaterEqual(rep["tier_a_count"], 3)

        before = "营收增长 43.8% 至 2.68 亿，API `saveDraft()` 延迟 160ms [S1]。"
        after_ok = "营收同比增 43.8% 达 2.68 亿，`saveDraft()` 耗时 160ms [S1]。"
        after_bad = "营收同比增 48.0% 达 2.68 亿，`saveDraft()` 耗时 160ms [S1]。"
        self.assertTrue(prose_gate.diff_invariants(before, after_ok)["ok"])
        self.assertFalse(prose_gate.diff_invariants(before, after_bad)["ok"])

    def test_credential_scanner_fail_closed(self) -> None:
        fake = "api_key = '" + "sk-" + "1234567890abcdefghijklmno" + "'"
        hits = prose_gate.scan_secrets_text(fake, "sample.json")
        self.assertGreaterEqual(len(hits), 1)
        self.assertNotIn("abcdefghijklmno", json.dumps(hits))

    def test_ssrf_url_guard_blocks_private_and_loopback(self) -> None:
        for bad in ("http://127.0.0.1:8080/a", "http://localhost/admin", "http://169.254.169.254/latest", "file:///etc/passwd"):
            ok, _ = validate_ir.is_public_http_url(bad)
            self.assertFalse(ok, f"Should block {bad}")

    def test_b1_full_dual_track_compile_and_audit(self) -> None:
        ir = json.loads((CASES / "b1_commercial_dd.json").read_text(encoding="utf-8"))
        rep1 = validate_ir.validate_ir(ir, CASES)
        self.assertTrue(rep1["ok"], f"B1 Stage 1 errors: {rep1['p0']}")

        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            pptx_p = tmp / "b1.pptx"
            html_p = tmp / "b1.html"
            r_pptx = compile_pptx.compile_pptx(ir, pptx_p, CASES)
            r_html = compile_html.compile_html(ir, html_p, CASES)
            self.assertTrue(r_pptx["ok"])
            self.assertGreaterEqual(r_pptx["native_charts"], 1)
            self.assertGreaterEqual(r_pptx["native_tables"], 1)
            self.assertTrue(r_html["ok"])

            a_pptx = audit_outputs.audit_pptx(pptx_p)
            a_html = audit_outputs.audit_html(html_p, ir)
            self.assertTrue(a_pptx["ok"], f"PPTX audit failed: {a_pptx['errors']}")
            self.assertEqual(a_pptx["editable_fidelity"], 1.0)
            self.assertTrue(a_html["ok"], f"HTML audit failed: {a_html['errors']}")
            self.assertTrue(a_html["offline_zero_cdn"])

    def test_patch_roundtrip_preserves_locks(self) -> None:
        ir = json.loads((CASES / "b1_commercial_dd.json").read_text(encoding="utf-8"))
        patch = {
            "meta": {"persona": "botanical-paper"},
            "edits": [{"slide_id": "s02-summary", "field": "takeaway", "value": "修订后的投委会结论"}],
            "comments": [{"id": "c-9", "slide_id": "s05-waterfall", "target": "action_title", "text": "核对返点口径"}],
        }
        updated, summary = apply_patch.apply_patch(ir, patch)
        self.assertEqual(summary["applied_edits"], 1)
        self.assertEqual(summary["applied_comments"], 1)
        self.assertEqual(updated["meta"]["persona"], "botanical-paper")
        self.assertIn("s02-summary.takeaway", updated["manual_locks"])

    def test_chart_engine_and_stacked_100_bar_unification(self) -> None:
        spec = {
            "type": "waterfall",
            "action_title": "净利归因桥",
            "steps": [{"label": "毛利", "value": 34.0, "kind": "start"}, {"label": "费用", "value": -20.0, "kind": "delta"}, {"label": "净利", "value": 14.0, "kind": "total"}],
        }
        for pid in ("executive-navy", "technical-sublime", "champagne-plum"):
            svg = chart_engine.render_chart_svg(spec, pid)
            self.assertIn("<svg", svg)
        # Also verify items + segments normalization in stacked_100_bar
        s100 = {
            "type": "stacked_100_bar",
            "items": [{"label": "验证期", "b": 30, "p": 70}, {"label": "成熟期", "b": 60, "p": 40}],
            "segments": [{"key": "b", "label": "品牌投入"}, {"key": "p", "label": "效果投放"}],
        }
        svg100 = chart_engine.render_chart_svg(s100, "champagne-plum")
        self.assertIn("品牌投入", svg100)

    def test_split_metric_unit_whitelist_and_no_ic_leak(self) -> None:
        self.assertNotIn("num-unit", compile_html.split_metric_html("4 类底妆"))
        self.assertIn("num-unit", compile_html.split_metric_html("2.2 亿元"))
        self.assertIn("num-unit", compile_html.split_metric_html("195 万瓶"))

        brand_ir = {
            "schema_version": "1.0",
            "meta": {"title": "品牌营销全案", "persona": "swiss-editorial", "chrome_mode": "editorial-clean", "density": "reading-first"},
            "slides": [
                {"id": "s1", "role": "cover", "energy": "hero", "action_title": "品牌营销全案"},
                {
                    "id": "s2",
                    "role": "table_matrix",
                    "energy": "steady",
                    "action_title": "五位合伙人分工矩阵",
                    "table": {
                        "headers": ["成员", "职责", "代表项目"],
                        "rows": [["Mia", "定位", "Sample A"], ["Ryan", "电商", "Sample B"], ["Tina", "种草", "Sample C"]],
                    },
                },
                {
                    "id": "s3",
                    "role": "versus",
                    "energy": "shift",
                    "action_title": "全案共建替代割裂外包",
                    "comparison": {"left": {"title": "传统外包", "points": ["各自为战"]}, "right": {"title": "全案共建", "points": ["阶段评审"]}},
                },
                {
                    "id": "s4",
                    "role": "closing",
                    "energy": "hero",
                    "action_title": "按阶段推进全案合作",
                    "bullets": [
                        {"heading": "职责分工", "detail": "品牌方负责产品与供应链"},
                        {"heading": "阶段评审", "detail": "从现状诊断会议起步"},
                    ],
                },
            ],
        }
        with tempfile.TemporaryDirectory() as d:
            hp = Path(d) / "brand.html"
            compile_html.compile_html(brand_ir, hp, Path(d))
            html_txt = hp.read_text(encoding="utf-8")
            for forbidden in ("量化熔断红线", "VALUE TRAP", "高垫资与长回款", "投决终审决议"):
                self.assertNotIn(forbidden, html_txt)

    def test_diagram_curation_and_pptx_ingest_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            assets = tmp / "assets"
            assets.mkdir()
            im_p = assets / "sample.png"
            Image.new("RGB", (640, 480), (107, 66, 86)).save(im_p, format="PNG")
            import hashlib
            sha = hashlib.sha256(im_p.read_bytes()).hexdigest()
            (assets / "sample.png.provenance.json").write_text(json.dumps({"asset": {"sha256": sha}}), encoding="utf-8")

            ir = {
                "schema_version": "1.0",
                "meta": {"title": "Atelier Curation Test", "persona": "champagne-plum", "chrome_mode": "editorial-clean", "brand_mark": "ABC", "density": "reading-first"},
                "slides": [
                    {
                        "id": "s1",
                        "role": "portfolio_wall",
                        "energy": "hero",
                        "display_en": "Portfolio",
                        "action_title": "品牌营销全案",
                        "hero_media": {"path": "assets/sample.png"},
                        "logo_groups": [{"category": "美妆个护", "logos": [{"name": "Sample A", "path": "assets/sample.png"}]}],
                    },
                    {
                        "id": "s2",
                        "role": "concept_diagram",
                        "energy": "shift",
                        "display_en": "Allocation",
                        "action_title": "短板决定上限",
                        "diagram": {
                            "type": "bottleneck_staves",
                            "staves": [{"label": "产品力", "value": 85}, {"label": "心智认知", "value": 36}, {"label": "渠道承接", "value": 78}],
                            "principles": [{"tag": "首要原则", "text": "先补短板，再做放大"}],
                        },
                    },
                    {
                        "id": "s3",
                        "role": "composite_bento",
                        "energy": "hero",
                        "display_en": "Sample B",
                        "action_title": "10 个月完成天猫破局",
                        "kpis": [{"label": "次年销售额", "value": "2.2 亿元"}],
                        "media_items": [{"path": "assets/sample.png", "caption": "联名礼盒"}],
                        "steps": [{"step": "2019.01", "title": "启动重塑"}, {"step": "2019.11", "title": "破亿爆发"}],
                        "chart": {"type": "bar", "action_title": "后续营收", "categories": ["2020", "2024"], "bars": [2.2, 9.09]},
                    },
                ],
            }
            vrep = validate_ir.validate_ir(ir, tmp)
            self.assertTrue(vrep["ok"], f"Validation failed: {vrep['p0']}")
            out_pptx = tmp / "atelier.pptx"
            out_html = tmp / "atelier.html"
            compile_pptx.compile_pptx(ir, out_pptx, tmp)
            compile_html.compile_html(ir, out_html, tmp)
            self.assertEqual(audit_outputs.audit_pptx(out_pptx)["editable_fidelity"], 1.0)
            self.assertTrue(audit_outputs.audit_html(out_html, ir)["ok"])

            self.assertIn("ABC", out_html.read_text(encoding="utf-8"))
            from pptx import Presentation
            self.assertTrue(any(sh.has_text_frame and sh.text == "ABC"
                                for sh in Presentation(out_pptx).slides[0].shapes))

            ing_out = tmp / "ingested"
            ing_res = ingest_pptx.ingest_pptx(out_pptx, ing_out)
            self.assertTrue(ing_res["ok"])
            self.assertEqual(ing_res["slide_count"], 3)
            self.assertGreaterEqual(ing_res["unique_images_extracted"], 1)

    def test_template_bridge_preserves_layouts(self) -> None:
        from pptx import Presentation
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            tpl = tmp / "corp.pptx"
            prs = Presentation()
            prs.slides.add_slide(prs.slide_layouts[0])
            prs.save(str(tpl))

            man = template_bridge.inspect_template(tpl)
            self.assertGreaterEqual(man["layout_count"], 2)

            b2 = json.loads((CASES / "b2_template_content.json").read_text(encoding="utf-8"))
            out = tmp / "filled.pptx"
            fres = template_bridge.fill_template(tpl, b2, out, CASES)
            self.assertTrue(fres["ok"])
            self.assertEqual(fres["slides_added"], 4)
            aud = audit_outputs.audit_pptx(out, tpl)
            self.assertTrue(aud["ok"])
            self.assertTrue(aud["template_preserved"])


if __name__ == "__main__":
    unittest.main()
