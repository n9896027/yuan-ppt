"""Verify the public score schema, precision, bounds, evidence and gates."""
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills/yuan-ppt/scripts"
sys.path.insert(0, str(SCRIPTS))

from bench_score import WEIGHTS, compute_visual_score, score, score_from_evidence


def assert_points(value):
    assert type(value) is float
    assert 0 <= value <= 10
    assert re.fullmatch(r"\d{1,2}\.\d", json.dumps(value))


def test_cli_outputs_ten_point_json(tmp_path):
    src = tmp_path / "evidence.json"
    dest = tmp_path / "output.json"
    src.write_text(json.dumps({
        "live_competitor_board": [{"name": "A", "total": 8.55, "visual_score": 8,
                                   "scores": {"D1": 7.45}}],
        "competitive_eval": {"blind_d2_aesthetics": 8.55, "pairwise_win_rate": 0.756},
        "stage3_html": {"aesthetic_telemetry": {"median_body_font_px": 20, "total_dead_boxes": 3}},
    }))
    result = subprocess.run([sys.executable, str(SCRIPTS / "bench_score.py"), "--evidence", str(src),
                             "--repo-root", str(ROOT), "--out", str(dest)],
                            capture_output=True, text=True)
    # An incomplete evidence bundle must still serialize the report before failing.
    assert result.returncode == 1
    report = json.loads(result.stdout)
    assert report == json.loads(dest.read_text())
    assert report["score_scale"] == 10
    assert set(report["scores"]) == set(WEIGHTS)
    assert report["competitive_eval"] == {"blind_d2_aesthetics": 8.6, "pairwise_win_rate": 0.756}
    assert report["aesthetic_telemetry"] == {"median_body_font_px": 20, "total_dead_boxes": 3}
    assert report["display"]["target_score"] == "8.5 / 10"
    for field in ("total_score", "target_score", "visual_taste_score", *WEIGHTS):
        value = report["scores"][field] if field in WEIGHTS else report[field]
        assert_points(value)
        assert report["display"][field] == f"{value:.1f} / 10"
    for board in ("leaderboard", "visual_leaderboard"):
        for row in report[board]:
            assert_points(row["total"])
            assert_points(row["visual_score"])
            for value in row.get("scores", {}).values():
                assert_points(value)
            assert "stars" not in row


@pytest.mark.parametrize("value", [-0.1, 10.1, 85, True, float("nan"), float("inf"), "8.5"])
def test_invalid_scale_rejected(value):
    with pytest.raises(ValueError):
        score_from_evidence({"competitive_eval": {"human_calibrated_d2": value}}, ROOT)
    with pytest.raises(ValueError):
        score_from_evidence({"live_competitor_board": [
            {"name": "sample", "total": value, "visual_score": 7.1}]}, ROOT)


@pytest.mark.parametrize("value", [-0.1, 1.01, float("nan"), True])
def test_win_rate_is_not_points(value):
    with pytest.raises(ValueError):
        score_from_evidence({"competitive_eval": {"pairwise_win_rate": value}}, ROOT)


def test_visual_weights_and_rounding():
    assert sum(WEIGHTS.values()) == pytest.approx(1)
    assert score(8.45) == 8.5
    assert compute_visual_score(10, 10, 10) == 10.0
    assert compute_visual_score(0, 10, 0) == 8.0
    assert compute_visual_score(10, 0, 10) == 2.0


@pytest.mark.parametrize("skipped,target", [(True, 8.0), (False, 8.2)])
def test_evidence_level_requires_both_renderers(skipped, target):
    stage = {"ok": True, "evidence_level": "local-runtime"}
    report = score_from_evidence({"stage3_html": stage, "stage3_pptx": {**stage, "skipped": skipped}}, ROOT)
    assert report["target_score"] == target
    assert ("local-runtime" in report["evidence_level"]) == (not skipped)


@pytest.mark.parametrize("dead,overlap,limit", [(0, 0, 7.2), (1, 0, 6.2), (0, 1, 5.0)])
def test_visual_cap_and_overlap_veto(dead, overlap, limit):
    report = score_from_evidence({
        "stage1": {"prose_scan": {"emoji_count": 0}},
        "stage2": {"html": {"wcag": {"ink_on_bg": 7, "accent_on_bg": 5}, "white_label_ok": True},
                   "pptx": {"ok": True, "editable_fidelity": 1}},
        "suite": {"personas_count": 16, "all_personas_wcag_pass": True, "structural_families_verified": True,
                  "audition_3_styles_ok": True, "protected_region_verified": True},
        "stage3_html": {"total_overlaps": overlap, "aesthetic_telemetry": {
            "total_dead_boxes": dead, "typographic_scale_ratio": 4,
            "split_or_spotlight_slides": 5, "substrate_craft_slides": 5, "safe_masked_substrate_slides": 5}},
    }, ROOT)
    assert report["scores"]["D2"] == limit
    assert report["veto_gates_passed"] == (overlap == 0)
    if overlap:
        assert not report["target_met"]
