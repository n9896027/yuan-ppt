#!/usr/bin/env python3
"""
bench_score.py — Executable PPT-Skill-Bench v1.2 Human-Calibrated Dual-Ruler Scoring Engine.

Key Calibration Upgrades in PPT-Skill-Bench v1.2 (Anchored to Human Subjective Ground Truth):
  1. Separates `visual_taste_score` (0..100 Pure Visual Rank) from `total_score` (0..100 Full-Stack Skill Score),
     so native OOXML / license points NEVER disguise a #3 visual deck as #1 in aesthetics!
  2. Elevates `D2` (Visual Architecture, Macro Color-Block Rhythm & Anti-Slop) weight from 16% -> 24%
     (the single largest weight in the benchmark) and decomposes `D2` into:
       - Macro Composition & Surface Tension (55%): full-bleed split geometry, focal spotlight anchoring,
         multi-slide color/surface pacing, modern typographic authority (where human eyes judge #1 guizang
         & #2 frontend-slides above uniform framed decks)
       - Spatial Balance & Density (25%): zero half-empty boxes (`dead_boxes == 0`), balanced vertical fill
       - Micro Execution & Cleanliness (20%): WCAG contrast, zero collisions, zero HUD/watermark pollution
  3. Preserves strict anti-inflation ceiling: without external human/blind comparative calibration,
     `D2` is strictly capped at <= 7.20.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

WEIGHTS = {
    "D1": 0.14,  # 叙事架构与真值可信度
    "D2": 0.24,  # 视觉审美、版式张力与反模板力 (v1.2: 升至第一大权重 24%，对齐人类宏观视觉锚点)
    "D3": 0.18,  # 原生可编辑深度与格式互操作 (.pptx OOXML + 离线 HTML + 矢量 PDF)
    "D4": 0.12,  # 数据图表与专业图解能力
    "D5": 0.08,  # 二次编辑体验与人机协同
    "D6": 0.08,  # 母版保真与多源输入
    "D7": 0.08,  # 视觉质检闭环与自愈能力
    "D8": 0.08,  # 工程轻量、成本与合规安全
}

STATIC_REFERENCE_BENCHMARK = [
    {"name": "siril9/presentation-skill", "stars": 112, "visual_score": 71.0, "total": 78.60, "evidence": "static-code"},
    {"name": "carnot-tech/jinba-consulting-pptx", "stars": 1681, "visual_score": 70.0, "total": 76.80, "evidence": "static-code"},
    {"name": "anthropics/skills (pptx)", "stars": 202644, "visual_score": 68.0, "total": 74.20, "evidence": "static-code"},
    {"name": "alchaincyf/huashu-design", "stars": 31306, "visual_score": 74.0, "total": 71.50, "evidence": "static-code"},
    {"name": "ningzimu/codex-ppt + editppt", "stars": 8286, "visual_score": 73.0, "total": 70.80, "evidence": "static-code"},
]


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


def compute_visual_score_100(d1: float, d2: float, d4: float) -> float:
    """Human-anchored pure visual presentation score (0..100): 80% D2 Macro/Micro Aesthetics + 12% D4 Charts + 8% D1 Hierarchy."""
    return round((d2 * 0.80 + d4 * 0.12 + d1 * 0.08) * 10.0, 2)


def score_from_evidence(ev: dict[str, Any], repo_root: Path) -> dict[str, Any]:
    fp = measure_skill_footprint(repo_root)
    s1 = ev.get("stage1") or {}
    s2 = ev.get("stage2") or {}
    s3h = ev.get("stage3_html") or {}
    s3p = ev.get("stage3_pptx") or {}
    extra = ev.get("suite") or {}
    comp = ev.get("competitive_eval") or {}

    pptx_a = s2.get("pptx") or {}
    html_a = s2.get("html") or {}
    prose = s1.get("prose_scan") or {}
    aesth = s3h.get("aesthetic_telemetry") or {}
    veto_flags: list[str] = []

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
    if "blind_d1_hierarchy" in comp:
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

    if comp and ("human_calibrated_d2" in comp or ("blind_d2_aesthetics" in comp and "pairwise_win_rate" in comp)):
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
        cap = 6.20 if dead_boxes > 0 else 7.20
        d2 = min(round(d2_base, 2), cap)

    if s3h.get("total_overflow_slides", 0) > 0 or s3h.get("total_overlaps", 0) > 0:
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
    if (s3p.get("vector_pdf_check") or {}).get("selectable_vector_pdf"):
        d3 += 0.7
    d3 = min(round(d3, 2), 9.4)
    if not pptx_a.get("ok") or ef < 0.85:
        veto_flags.append("G1-Cap: pptx_not_natively_editable")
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
    if "blind_d4_data_clarity" in comp:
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
    total = round(sum(scores[k] * WEIGHTS[k] * 10.0 for k in WEIGHTS), 2)
    visual_100 = compute_visual_score_100(d1, d2, d4)

    runtime_verified = (s3h.get("evidence_level") == "local-runtime") and (s3p.get("evidence_level") == "local-runtime")
    has_blind_eval = bool(comp and ("human_calibrated_d2" in comp or "blind_d2_aesthetics" in comp))
    evidence_level = (
        "human-anchored + blind-eval + local-runtime"
        if (runtime_verified and "human_calibrated_d2" in comp)
        else ("blind-competitive-eval + local-runtime" if (runtime_verified and has_blind_eval) else ("local-runtime (self-check capped)" if runtime_verified else "static-plus-cli"))
    )

    subject_label = str(ev.get("subject") or "yuan-ppt v1.3.0")
    peer_rows = list(ev.get("live_competitor_board") or []) + STATIC_REFERENCE_BENCHMARK
    subj_entry = {"name": subject_label, "stars": 0, "visual_score": visual_100, "total": total, "evidence": evidence_level, "scores": scores, "veto_flags": veto_flags}
    all_rows = peer_rows + [subj_entry]

    board = sorted(all_rows, key=lambda x: x["total"], reverse=True)
    visual_board = sorted(all_rows, key=lambda x: x.get("visual_score", 0.0), reverse=True)
    rank = next(i for i, row in enumerate(board, 1) if row["name"] == subject_label)
    visual_rank = next(i for i, row in enumerate(visual_board, 1) if row["name"] == subject_label)

    target = 85.0 if has_blind_eval else (82.0 if runtime_verified else 80.0)

    return {
        "benchmark": "PPT-Skill-Bench v1.2",
        "subject": subject_label,
        "evidence_level": evidence_level,
        "target_score": target,
        "target_met": total >= target and len(veto_flags) == 0,
        "total_score": total,
        "visual_taste_score": visual_100,
        "global_rank": rank,
        "visual_rank": visual_rank,
        "veto_gates_passed": len(veto_flags) == 0,
        "veto_flags": veto_flags,
        "scores": scores,
        "aesthetic_telemetry": aesth,
        "competitive_eval": comp or None,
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
    out_s = json.dumps(report, ensure_ascii=False, indent=2)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(out_s + "\n", encoding="utf-8")
    print(out_s)


if __name__ == "__main__":
    main()
