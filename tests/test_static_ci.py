"""Static CI acceptance using generated artifacts and independent one-fault controls."""
import copy
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
from pptx import Presentation
from pptx.util import Inches

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/yuan-ppt"
SCRIPTS = SKILL / "scripts"


def run_json(script, *args, expected):
    result = subprocess.run([sys.executable, "-W", "error", str(script), *map(str, args)],
                            cwd=ROOT, text=True, capture_output=True, timeout=90)
    assert result.returncode == expected, result.stderr or result.stdout
    return json.loads(result.stdout)


@pytest.fixture(scope="module")
def ci_artifacts(tmp_path_factory):
    folder = tmp_path_factory.mktemp("static-ci")
    report = run_json(SKILL / "evals/run_self_test.py", "--ci", "--out-dir", folder, expected=0)
    evidence = json.loads((folder / "evidence-bundle.json").read_text(encoding="utf-8"))
    return folder, evidence, report


def rescore(tmp_path, evidence, expected=1):
    src = tmp_path / "evidence.json"
    src.write_text(json.dumps(evidence), encoding="utf-8")
    return run_json(SCRIPTS / "bench_score.py", "--evidence", src, "--repo-root", ROOT, expected=expected)


def assert_blocked(report):
    assert report["evidence_level"] == "static-ci"
    assert report["total_score"] < 7.0
    assert not report["veto_gates_passed"] and report["veto_flags"]
    assert report["target_met"] is False


def test_clean_static_benchmark(ci_artifacts):
    folder, evidence, report = ci_artifacts
    assert report["evidence_level"] == "static-ci"
    assert report["target_met"] and report["total_score"] >= report["target_score"] == 8.5
    assert report["weight_denominator"] == 0.68
    assert set(report["included_weights"]) == {"D1", "D3", "D4", "D5", "D6", "D8"}
    assert report["not_run"] == ["stage3_html", "stage3_pptx"]
    assert not report["aesthetic_telemetry"]
    assert not report["leaderboard"] and not report["visual_leaderboard"]
    for stage in report["not_run"]:
        assert evidence[stage] == {"skipped": True, "status": "not_run"}
    assert not (folder / "b1/dist/deck.pdf").exists()
    for key in ["D2", "D7", "visual_taste_score"]:
        assert report["display"][key] == "not_run"
    assert report["scores"]["D2"] is report["scores"]["D7"] is report["visual_taste_score"] is None
    assert report["static_geometry"]["text_boxes_checked"] > 0
    assert report["static_geometry"]["out_of_bounds"] == report["static_geometry"]["total_overlaps"] == 0


@pytest.mark.parametrize("fault", ["collision", "outside", "contrast", "jargon", "placeholder", "muted"])
def test_real_static_defects_block_benchmark(ci_artifacts, tmp_path, fault):
    folder, original, _ = ci_artifacts
    ev = copy.deepcopy(original)
    base = folder / "b1"
    if fault in {"collision", "outside"}:
        deck = Presentation(base / "dist/deck.pptx")
        slide = deck.slides[0]
        anchor = next(sh for sh in slide.shapes if sh.has_text_frame and sh.text.strip())
        x = anchor.left if fault == "collision" else deck.slide_width + Inches(0.1)
        slide.shapes.add_textbox(x, anchor.top, anchor.width, anchor.height).text = "Additional label"
        path = tmp_path / "negative.pptx"
        deck.save(path)
        audit = run_json(SCRIPTS / "audit_outputs.py", "--pptx", path, expected=1)
        geometry = audit["pptx"]["static_geometry"]
        assert geometry["total_overlaps" if fault == "collision" else "out_of_bounds"] > 0
        ev["stage2"]["pptx"] = audit["pptx"]
    elif fault in {"contrast", "muted"}:
        raw = (base / "dist/deck.html").read_text(encoding="utf-8")
        bg = re.search(r"--bg:\s*(#[0-9a-fA-F]{6});", raw)[1]
        path = tmp_path / "negative.html"
        # The muted control rounds to 4.50 against #F7F8FB, but fails before rounding.
        token, color = ("ink", bg) if fault == "contrast" else ("muted", "#5a7782")
        path.write_text(re.sub(rf"--{token}:\s*#[0-9a-fA-F]{{6}};", f"--{token}: {color};", raw, count=1),
                        encoding="utf-8")
        audit = run_json(SCRIPTS / "audit_outputs.py", "--html", path, expected=1)
        ratio = audit["html"]["wcag"][f"{token}_on_bg"]
        if fault == "contrast":
            assert ratio == 1.0
        else:
            assert 4.495 < ratio < 4.5
        ev["stage2"]["html"] = audit["html"]
    else:
        ir = json.loads((base / "deck-ir.json").read_text(encoding="utf-8"))
        ir["slides"][0]["subtitle"] = "全面赋能，生态闭环" if fault == "jargon" else "Lorem ipsum"
        # Preserve the real deck's asset base.
        src = base / f"{fault}.json"
        src.write_text(json.dumps(ir), encoding="utf-8")
        ev["stage1"] = run_json(SCRIPTS / "validate_ir.py", "--ir", src,
                                expected=0 if fault == "jargon" else 1)
        if fault == "jargon":
            assert ev["stage1"]["prose_scan"]["tier_a_count"] > 0
        else:
            assert "placeholder_leak" in {item["rule"] for item in ev["stage1"]["p0"]}
    # Even a stale passing outer summary cannot override a failed sub-report.
    assert_blocked(rescore(tmp_path, ev))


@pytest.mark.parametrize("stage,key", [
    ("stage3_html", "total_overflow_slides"), ("stage3_html", "total_overlaps"),
    ("stage3_pptx", "out_of_bounds"), ("stage3_html", "svg_text_overlaps"),
    ("stage3_html", "svg_text_overflows"), ("stage3_html", "total_broken_images"),
])
def test_skip_does_not_suppress_reported_defects(ci_artifacts, tmp_path, stage, key):
    ev = copy.deepcopy(ci_artifacts[1])
    ev[stage][key] = 1
    assert_blocked(rescore(tmp_path, ev))


@pytest.mark.parametrize("check", ["all_personas_wcag_pass", "adversarial_b6_blocked",
                                   "zero_telemetry_and_repo_audit_ok", "drift_check_passed",
                                   "template_b2_preserved", "patch_roundtrip_synced"])
def test_missing_required_static_check_is_not_renormalized(ci_artifacts, tmp_path, check):
    ev = copy.deepcopy(ci_artifacts[1])
    del ev["suite"][check]
    assert_blocked(rescore(tmp_path, ev))


@pytest.mark.parametrize("rule", ["title_over_budget", "bullet_over_budget", "ai_slop_jargon"])
def test_layout_and_template_warnings_fail_ci(ci_artifacts, tmp_path, rule):
    ev = copy.deepcopy(ci_artifacts[1])
    ev["stage1"]["p1"].append({"rule": rule})
    assert_blocked(rescore(tmp_path, ev))


def test_no_bonus_for_unrun_stages(ci_artifacts, tmp_path):
    _, original, clean = ci_artifacts
    ev = copy.deepcopy(original)
    ev["stage3_pptx"]["vector_pdf_check"] = {"selectable_vector_pdf": True}
    ev["suite"]["repair_packet_ok"] = True
    ev["competitive_eval"] = {"blind_d1_hierarchy": 10, "human_calibrated_d2": 10}
    assert rescore(tmp_path, ev, expected=0)["total_score"] == clean["total_score"]


def test_below_target_alone_fails_ci(ci_artifacts, tmp_path):
    ev = copy.deepcopy(ci_artifacts[1])
    ev["suite"]["chart_types_supported"] = 0
    ev["suite"]["waterfall_native_shapes_ok"] = False
    report = rescore(tmp_path, ev)
    assert report["veto_gates_passed"] and not report["target_met"]
    assert report["total_score"] < report["target_score"]
