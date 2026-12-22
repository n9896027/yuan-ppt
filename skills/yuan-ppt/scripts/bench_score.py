#!/usr/bin/env python3
"""PPT-Skill-Bench v1.2. Report separate visual and overall scores out of ten."""
from __future__ import annotations

import argparse
import json
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any

WEIGHTS = {
    "D1": 0.14,  # 叙事架构与真值可信度
    "D2": 0.24,  # 视觉设计与版式
    "D3": 0.18,  # 原生可编辑深度与格式互操作 (.pptx OOXML + 离线 HTML + 矢量 PDF)
    "D4": 0.12,  # 数据图表与专业图解能力
    "D5": 0.08,  # 编辑与批注
    "D6": 0.08,  # 母版保真与多源输入
    "D7": 0.08,  # 视觉质检闭环与自愈能力
    "D8": 0.08,  # 工程轻量、成本与合规安全
}

STATIC_REFERENCE_BENCHMARK = [
    {"name": "siril9/presentation-skill", "visual_score": 7.1, "total": 7.9, "evidence": "static-code"},
    {"name": "carnot-tech/jinba-consulting-pptx", "visual_score": 7.0, "total": 7.7, "evidence": "static-code"},
    {"name": "anthropics/skills (pptx)", "visual_score": 6.8, "total": 7.4, "evidence": "static-code"},
    {"name": "alchaincyf/huashu-design", "visual_score": 7.4, "total": 7.2, "evidence": "static-code"},
    {"name": "ningzimu/codex-ppt + editppt", "visual_score": 7.3, "total": 7.1, "evidence": "static-code"},
]


def score(value: float) -> float:
    if type(value) not in (int, float) or not 0 <= value <= 10:
        raise ValueError("expected a finite numeric score from 0 to 10")
    return float(Decimal(str(value)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def peer_entry(row: dict[str, Any]) -> dict[str, Any]:
    entry = {"name": row["name"], "total": score(row["total"]),
             "visual_score": score(row["visual_score"]), "evidence": row.get("evidence", "external")}
    if "scores" in row:
        entry["scores"] = {k: score(v) for k, v in row["scores"].items() if k in WEIGHTS}
    return entry


def measure_skill_footprint(repo_root: Path) -> dict[str, Any]:
    skill_dir = repo_root / "skills" / "yuan-ppt"
    files = [p for p in skill_dir.rglob("*") if p.is_file() and "__pycache__" not in p.parts]
    total_bytes = sum(p.stat().st_size for p in files)
    mit_ok = (repo_root / "LICENSE").is_file() and "MIT License" in (repo_root / "LICENSE").read_text(encoding="utf-8")
    skill_md_lines = len((skill_dir / "SKILL.md").read_text(encoding="utf-8").splitlines()) if (skill_dir / "SKILL.md").is_file() else 999
    return {
        "file_count": len(files),
        "total_bytes": total_bytes,
        "total_kb": round(total_bytes / 1024.0, 1),
        "mit_license": mit_ok,
        "skill_md_lines": skill_md_lines,
        "within_3mb_80files_cap": len(files) <= 80 and total_bytes <= 3 * 1024 * 1024,
    }


def compute_visual_score(d1: float, d2: float, d4: float) -> float:
    return score(round(d2 * 0.80 + d4 * 0.12 + d1 * 0.08, 10))


def static_gates(stage1, stage2, suite) -> list[str]:
    """Unscored visual dimensions still have mandatory, measurable static checks."""
    flags = []
    pptx = stage2.get("pptx") or {}
    html = stage2.get("html") or {}
    prose = stage1.get("prose_scan") or {}
    wcag = html.get("wcag") or {}
    geometry = pptx.get("static_geometry") or {}
    if (stage1.get("ok") is not True or stage1.get("p0") or stage1.get("summary", {}).get("p0")
            or (stage1.get("drift_check") or {}).get("ok") is False):
        flags.append("G2: IR validation or drift check failed")
    if any(item.get("rule", "").endswith("_over_budget") for item in stage1.get("p1", [])):
        flags.append("G3: text exceeds layout budget")
    if (prose.get("tier_a_count") != 0 or prose.get("prompt_leak_count") != 0
            or prose.get("tier_a") or prose.get("prompt_leaks") or html.get("white_label_ok") is not True
            or any(item.get("rule", "").startswith("ai_slop_") for item in stage1.get("p1", []))):
        flags.append("G2: template copy, prompt or white-label check failed")
    if (stage2.get("ok") is not True or pptx.get("ok") is not True or html.get("ok") is not True
            or pptx.get("errors") or html.get("errors") or html.get("offline_zero_cdn") is not True):
        flags.append("G1: static output audit failed")
    if (geometry.get("text_boxes_checked", 0) <= 0 or geometry.get("out_of_bounds") != 0
            or geometry.get("total_overlaps") != 0):
        flags.append("G3: missing or failed static text-box geometry")
    limits = {"ink_on_bg": 4.5, "accent_on_bg": 3.0, "cover_ink_on_cover_bg": 4.5,
              "cover_accent_on_cover_bg": 4.5, "muted_on_bg": 4.5}
    if (not all(limit <= wcag.get(key, 0) <= 21 for key, limit in limits.items())
            or suite.get("all_personas_wcag_pass") is not True):
        flags.append("G3: insufficient or missing contrast")
    if (suite.get("personas_count", 0) < 16 or not suite.get("structural_families_verified")
            or not suite.get("audition_3_styles_ok") or not suite.get("protected_region_verified")):
        flags.append("G3: incomplete layout or media checks")
    if not suite.get("drift_check_passed"):
        flags.append("G2: missing or failed content drift control")
    if not suite.get("template_b2_preserved") or not suite.get("patch_roundtrip_synced"):
        flags.append("G1: template or edit round-trip check missing or failed")
    if not suite.get("zero_telemetry_and_repo_audit_ok") or not suite.get("adversarial_b6_blocked"):
        flags.append("G0: repository or adversarial checks missing or failed")
    return flags


def has_layout_defects(*reports) -> bool:
    """A skip flag must never hide reported geometry failures."""
    counters = ("total_overlaps", "total_overflow_slides", "out_of_bounds", "overlap_count",
                "overflow_x", "overflow_y", "svg_text_overlaps", "svg_text_overflows", "total_broken_images")
    for report in reports:
        for item in (report, report.get("aesthetic_telemetry") or {}, *(report.get("slides") or [])):
            if any(item.get(key, 0) for key in counters):
                return True
    return False


def score_from_evidence(ev: dict[str, Any], repo_root: Path) -> dict[str, Any]:
    fp = measure_skill_footprint(repo_root)
    s1 = ev.get("stage1") or {}
    s2 = ev.get("stage2") or {}
    s3h = ev.get("stage3_html") or {}
    s3p = ev.get("stage3_pptx") or {}
    static_ci = ev.get("evaluation_mode") == "static-ci" or all(
        stage.get("skipped") is True for stage in (s3h, s3p))
    extra = ev.get("suite") or {}
    external = ev.get("competitive_eval") or {}
    comp = {k: score(external[k]) for k in ("blind_d1_hierarchy", "blind_d2_aesthetics",
            "human_calibrated_d2", "blind_d4_data_clarity") if k in external}
    if "pairwise_win_rate" in external:
        rate = external["pairwise_win_rate"]
        if type(rate) not in (int, float) or not 0 <= rate <= 1:
            raise ValueError("pairwise_win_rate must be in [0, 1]")
        comp["pairwise_win_rate"] = rate

    pptx_a = s2.get("pptx") or {}
    html_a = s2.get("html") or {}
    prose = s1.get("prose_scan") or {}
    # Telemetry is measured in counts, ratios and pixels, never in points.
    telemetry = s3h.get("aesthetic_telemetry") or {}
    aesth = {k: telemetry[k] for k in (
        "total_dead_boxes", "typographic_scale_ratio", "split_or_spotlight_slides",
        "substrate_craft_slides", "safe_masked_substrate_slides", "max_display_font_px",
        "median_body_font_px", "svg_text_count", "svg_text_overlaps", "svg_text_overflows",
    ) if k in telemetry}
    veto_flags = static_gates(s1, s2, extra) if static_ci else []
    if static_ci and not all(stage.get("skipped") is True for stage in (s3h, s3p)):
        veto_flags.append("G3: inconsistent static evidence")
    if any(stage.get("ok") is False and not stage.get("skipped") for stage in (s3h, s3p)):
        veto_flags.append("G3: failed render evidence")

    # --- D1: 叙事架构与真值可信度 (14%) ---
    d1 = 3.8
    if s1.get("ok"):
        d1 += 1.6
    if prose.get("tier_a_count", 1) == 0 and prose.get("prompt_leak_count", 1) == 0:
        d1 += 1.3
    if extra.get("drift_check_passed"):
        d1 += 0.9
    if extra.get("adversarial_b6_blocked"):
        d1 += 1.0
    if not static_ci and "blind_d1_hierarchy" in comp:
        d1 = d1 * 0.60 + float(comp["blind_d1_hierarchy"]) * 0.40 + 0.45
    d1 = min(round(d1, 2), 9.5)
    if prose.get("prompt_leak_count", 0) > 0:
        veto_flags.append("G2-Cap: prompt_leak_detected")
        d1 = min(d1, 4.0)

    # --- D2: 视觉审美、宏观张力与反模板力 (24%) ---
    d2_base = 3.0
    wcag = html_a.get("wcag") or {}
    if wcag.get("ink_on_bg", 0) >= 4.5 and wcag.get("accent_on_bg", 0) >= 3.0:
        d2_base += 0.8
    if extra.get("personas_count", 0) >= 8 and extra.get("all_personas_wcag_pass") and extra.get("structural_families_verified"):
        d2_base += 0.9
    if extra.get("audition_3_styles_ok") and extra.get("protected_region_verified"):
        d2_base += 0.6
    if html_a.get("white_label_ok") and prose.get("emoji_count", 1) == 0:
        d2_base += 0.4

    dead_boxes = int(aesth.get("total_dead_boxes", 99 if not s3h.get("skipped") else 0))
    scale_ratio = float(aesth.get("typographic_scale_ratio", 0.0))
    split_bleed_slides = int(aesth.get("split_or_spotlight_slides", 0))
    substrate_slides = int(aesth.get("substrate_craft_slides", 0))
    safe_substrate_slides = int(aesth.get("safe_masked_substrate_slides", 0))
    if not s3h.get("skipped"):
        if dead_boxes == 0 and scale_ratio >= 3.2:
            d2_base += 0.8
        elif dead_boxes > 0:
            d2_base -= min(1.8, dead_boxes * 0.25)
        if split_bleed_slides >= 3:
            d2_base += 0.55  # Macro architectural asymmetry & focal color-block contrast
        if substrate_slides >= 3:
            d2_base += 0.35  # Tactile bottom-horizon & substrate pattern materiality (avoids dead flat HEX fills)
        if safe_substrate_slides >= 3:
            d2_base += 0.20  # Automatic reading-zone safe attenuation (prevents glyph-over-text noise)

    has_blind_eval = "human_calibrated_d2" in comp or (
        "blind_d2_aesthetics" in comp and "pairwise_win_rate" in comp)
    if has_blind_eval and not static_ci:
        if "human_calibrated_d2" in comp:
            # Direct human-anchored + blind-verified macro/micro aesthetic score
            hc = float(comp["human_calibrated_d2"])
            win_rate = float(comp.get("pairwise_win_rate", 0.5))
            d2 = round(d2_base * 0.20 + hc * 0.65 + (win_rate * 10.0) * 0.15, 2)
        else:
            blind_aesth = float(comp["blind_d2_aesthetics"])
            win_rate = float(comp["pairwise_win_rate"])
            d2 = round(d2_base * 0.30 + blind_aesth * 0.50 + (win_rate * 10.0) * 0.20, 2)
    else:
        cap = 6.2 if dead_boxes > 0 else 7.2
        d2 = min(round(d2_base, 2), cap)

    if has_layout_defects(s2, html_a, pptx_a, s3h, s3p):
        veto_flags.append("G3-Cap: rendered_overflow_or_overlap")
        d2 = min(d2, 5.0)
    d2 = max(1.0, min(d2, 9.6))

    # --- D3: 原生可编辑深度与格式互操作 (18%) ---
    d3 = 2.0
    ef = float(pptx_a.get("editable_fidelity", 0.0))
    if pptx_a.get("ok") and ef >= 0.95:
        d3 += 3.0
    if pptx_a.get("theme_name"):
        d3 += 1.0
    if pptx_a.get("native_charts", 0) >= 1 and pptx_a.get("native_tables", 0) >= 1:
        d3 += 1.4
    if pptx_a.get("speaker_notes_slides", 0) >= 1:
        d3 += 0.5
    if html_a.get("ok") and html_a.get("offline_zero_cdn"):
        d3 += 0.7
    if not static_ci and not s3p.get("skipped") and (s3p.get("vector_pdf_check") or {}).get("selectable_vector_pdf"):
        d3 += 0.7
    d3 = min(round(d3, 2), 9.4)
    if not pptx_a.get("ok") or ef < 0.85:
        veto_flags.append("G1-Cap: pptx_not_natively_editable" if ef < 0.85 else "G1-Cap: pptx_audit_failed")
        d3 = min(d3, 2.0)

    # --- D4: 数据图表与专业图解能力 (12%) ---
    d4 = 3.8
    if extra.get("chart_types_supported", 0) >= 12:
        d4 += 2.4
    if pptx_a.get("native_charts", 0) >= 1 and html_a.get("svg_count", 0) >= 2:
        d4 += 1.5
    if extra.get("waterfall_native_shapes_ok"):
        d4 += 0.8
    if extra.get("diagram_archetypes_supported", 0) >= 5:
        d4 += 0.45
    if not static_ci and "blind_d4_data_clarity" in comp:
        d4 = round(d4 * 0.55 + float(comp["blind_d4_data_clarity"]) * 0.45, 2)
    d4 = min(round(d4, 2), 9.5)

    # --- D5..D8 ---
    d5 = 3.5 + (1.6 if html_a.get("has_presenter_mode") else 0) + (1.8 if (html_a.get("has_micro_editor") and html_a.get("has_comment_patch")) else 0) + (1.9 if extra.get("patch_roundtrip_synced") else 0)
    d5 = min(round(d5, 2), 8.9)

    d6 = (
        3.5
        + (2.6 if extra.get("template_b2_preserved") else 0)
        + (1.0 if extra.get("template_unused_placeholders_cleaned") else 0)
        + (1.4 if extra.get("markdown_csv_intake_ok") else 0)
        + (0.65 if extra.get("pptx_reverse_ingest_ok") else 0)
    )
    d6 = min(round(d6, 2), 9.25)

    d7 = 3.8 + (1.4 if (s1.get("ok") and s2.get("ok")) else 0) + (1.8 if (s3h.get("ok") and not s3h.get("skipped") and "aesthetic_telemetry" in s3h) else 0) + (1.6 if (s3p.get("ok") and not s3p.get("skipped") and s3p.get("contact_sheet")) else 0) + (0.6 if extra.get("repair_packet_ok") else 0)
    d7 = min(round(d7, 2), 9.3)

    d8 = 4.0 + (1.5 if fp["mit_license"] else 0) + (1.5 if fp["within_3mb_80files_cap"] else 0) + (0.8 if fp["skill_md_lines"] <= 180 else 0) + (1.7 if extra.get("zero_telemetry_and_repo_audit_ok") else 0)
    d8 = min(round(d8, 2), 9.5)
    if not fp["mit_license"]:
        veto_flags.append("G0-Cap: non_permissive_license")
        d8 = min(d8, 4.0)

    scores = {"D1": d1, "D2": d2, "D3": d3, "D4": d4, "D5": d5, "D6": d6, "D7": d7, "D8": d8}
    # Compare only the six independently observable dimensions in CI. Keep
    # D3 on its original scale without granting the optional PDF bonus.
    excluded = {"D2", "D7"} if static_ci else set()
    weights = {key: weight for key, weight in WEIGHTS.items() if key not in excluded}
    denominator = round(sum(weights.values()), 10)
    weighted = round(sum(scores[k] * weights[k] for k in weights) / denominator, 10)
    if static_ci and veto_flags:
        weighted = min(weighted, 6.0)
    total = score(weighted)
    visual = None if static_ci else compute_visual_score(d1, d2, d4)
    scores = {k: None if k in excluded else score(v) for k, v in scores.items()}

    runtime_verified = not static_ci and all(stage.get("ok") and not stage.get("skipped")
                           and stage.get("evidence_level") == "local-runtime" for stage in (s3h, s3p))
    evidence_level = (
        "human-calibrated + local-runtime"
        if (runtime_verified and "human_calibrated_d2" in comp)
        else ("blind-competitive-eval + local-runtime" if (runtime_verified and has_blind_eval) else ("local-runtime (self-check capped)" if runtime_verified else "static-plus-cli"))
    )

    subject_label = str(ev.get("subject") or "yuan-ppt v1.4.0")
    peer_rows = [peer_entry(r) for r in (ev.get("live_competitor_board") or [])] + STATIC_REFERENCE_BENCHMARK
    subj_entry = {"name": subject_label, "visual_score": visual, "total": total, "evidence": evidence_level, "scores": scores, "veto_flags": veto_flags}
    all_rows = peer_rows + [subj_entry]

    # Partial and full scores have different denominators. Do not rank them together.
    board = [] if static_ci else sorted(all_rows, key=lambda x: x["total"], reverse=True)
    visual_board = [] if static_ci else sorted(all_rows, key=lambda x: x["visual_score"], reverse=True)
    rank = next((i for i, row in enumerate(board, 1) if row is subj_entry), None)
    visual_rank = next((i for i, row in enumerate(visual_board, 1) if row is subj_entry), None)

    target = 8.5 if static_ci or has_blind_eval else (8.2 if runtime_verified else 8.0)
    display = {"total_score": total, "visual_taste_score": visual, "target_score": target, **scores}

    return {
        "benchmark": "PPT-Skill-Bench v1.2",
        "subject": subject_label,
        "evidence_level": "static-ci" if static_ci else evidence_level,
        "included_weights": weights,
        "weight_denominator": denominator,
        "not_run": [name for name, stage in (("stage3_html", s3h), ("stage3_pptx", s3p))
                    if not stage or stage.get("skipped")],
        "static_geometry": pptx_a.get("static_geometry"),
        "score_scale": 10,
        "display": {k: "not_run" if v is None else f"{v:.1f} / 10" for k, v in display.items()},
        "target_score": target,
        "target_met": weighted >= target and len(veto_flags) == 0,
        "total_score": total,
        "visual_taste_score": visual,
        "global_rank": rank,
        "visual_rank": visual_rank,
        "veto_gates_passed": len(veto_flags) == 0,
        "veto_flags": veto_flags,
        "scores": scores,
        "aesthetic_telemetry": {} if s3h.get("skipped") else aesth,
        "competitive_eval": None if static_ci else (comp or None),
        "footprint": fp,
        "visual_leaderboard": [
            {"rank": i, "name": r["name"], "visual_score": r.get("visual_score", 0.0), "total": r["total"]}
            for i, r in enumerate(visual_board, 1)
        ],
        "leaderboard": board,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="PPT-Skill-Bench v1.2 Human-Calibrated Objective Scorer")
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--repo-root", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()

    ev = json.loads(args.evidence.read_text(encoding="utf-8"))
    report = score_from_evidence(ev, args.repo_root.resolve())
    out_s = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(out_s + "\n", encoding="utf-8")
    print(out_s)
    if not report["target_met"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
