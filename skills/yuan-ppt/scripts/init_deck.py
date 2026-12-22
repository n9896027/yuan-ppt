#!/usr/bin/env python3
"""
init_deck.py — Initialize a Yuan-PPT workspace, scaffold deck-ir.json from Markdown/CSV,
or generate 3-persona real-content cover auditions ("Show, don't tell").
Zero external dependencies (Python 3 standard library only).
"""
from __future__ import annotations

import argparse
import csv
import html
import json
import re
from datetime import date
from pathlib import Path
from typing import Any

from prose_gate import input_path, require_clean_ir, scan_secrets_text
SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPT_DIR.parent
PERSONAS = json.loads((SKILL_ROOT / "assets" / "themes" / "personas.json").read_text(encoding="utf-8"))


def starter_ir(title: str, persona: str = "executive-navy", density: str = "reading-first", audience: str = "决策层") -> dict[str, Any]:
    require_clean_ir([title, audience])
    return {
        "schema_version": "1.0",
        "meta": {
            "title": title,
            "subtitle": "基于一手证据与确定性模型的决策简报",
            "audience": audience,
            "decision_goal": "明确关键结论与下一阶段行动边界",
            "persona": persona,
            "density": density,
            "language": "zh-CN",
            "author": "",
            "date": date.today().isoformat(),
            "duration_minutes": 15,
            "narrative_framework": "SCQA",
            "white_label": True,
        },
        "ledger": {
            "sources": [
                {"id": "S1", "title": "项目基线输入材料", "evidence_type": "fact", "date": date.today().isoformat()}
            ],
            "computed_metrics": [],
        },
        "slides": [
            {
                "id": "s01-cover",
                "role": "cover",
                "energy": "hero",
                "narrative_stage": "state",
                "kicker": "EXECUTIVE BRIEFING",
                "action_title": title,
                "subtitle": "基于一手证据与确定性模型的决策简报",
                "evidence_type": "fact",
                "source_ids": ["S1"],
                "speaker_notes": {
                    "purpose": "30 秒定调核心议题与本次汇报期望达成的决定",
                    "talk_points": ["点明本次汇报对象与决策目标", "预告后续核心证据结构"],
                    "transition": "先看核心结论摘要",
                    "minutes": 1.0,
                },
            },
            {
                "id": "s02-summary",
                "role": "executive_summary",
                "energy": "steady",
                "narrative_stage": "insight",
                "kicker": "EXECUTIVE SUMMARY",
                "action_title": "核心结论先行：三大发现直接决定下一阶段资源配置",
                "takeaway": "建议优先聚焦高确定性路径，同时设定可量化证伪红线。",
                "evidence_type": "fact",
                "source_ids": ["S1"],
                "bullets": [
                    {"heading": "核心发现一", "detail": "填入经核实的量化现状与根因机制", "icon": "target", "evidence_type": "fact"},
                    {"heading": "核心发现二", "detail": "填入结构性机会窗口与关键对比幅度", "icon": "trend-up", "evidence_type": "observation"},
                    {"heading": "核心发现三", "detail": "填入主要风险约束与阶段性验收门槛", "icon": "shield-alert", "evidence_type": "inference"},
                ],
                "speaker_notes": {
                    "purpose": "一页交代全篇逻辑主线",
                    "talk_points": ["先抛结论再展开证据", "明确风险边界"],
                    "transition": "下面展开具体数据拆解",
                    "minutes": 2.0,
                },
            },
            {
                "id": "s03-closing",
                "role": "closing",
                "energy": "hero",
                "narrative_stage": "act",
                "kicker": "NEXT STEPS",
                "action_title": "明确负责人、里程碑与复盘节点，立即启动验证",
                "subtitle": "所有关键数字均登记在证据总账中，支持双轨同步迭代",
                "evidence_type": "fact",
                "source_ids": ["S1"],
                "speaker_notes": {
                    "purpose": "收束行动项并进入问答",
                    "talk_points": ["复述拍板事项", "邀请评委提问"],
                    "minutes": 1.5,
                },
            },
        ],
    }


def parse_markdown_to_ir(md_path: Path, persona: str, density: str, csv_path: Path | None = None) -> dict[str, Any]:
    markdown = input_path(md_path).read_text(encoding="utf-8")
    if scan_secrets_text(markdown, "Markdown"):
        raise ValueError("credential detected in Markdown")
    lines = markdown.splitlines()
    deck_title = md_path.stem.replace("-", " ").replace("_", " ").strip() or "演示文稿"
    sections: list[dict[str, Any]] = []
    cur: dict[str, Any] | None = None

    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        if line.startswith("# ") and not sections and cur is None:
            deck_title = line[2:].strip()
        elif line.startswith("## "):
            if cur:
                sections.append(cur)
            cur = {"title": line[3:].strip(), "bullets": []}
        elif line.startswith(("- ", "* ")) and cur is not None:
            item = line[2:].strip()
            if "：" in item or ":" in item:
                sep = "：" if "：" in item else ":"
                h, d = item.split(sep, 1)
                cur["bullets"].append({"heading": h.strip(), "detail": d.strip(), "icon": "check-circle", "evidence_type": "fact"})
            else:
                cur["bullets"].append({"heading": f"要点 {len(cur['bullets']) + 1}", "detail": item, "icon": "check-circle", "evidence_type": "fact"})
        elif cur is not None and not line.startswith("#"):
            cur["bullets"].append({"heading": "核心依据", "detail": line, "icon": "file-text", "evidence_type": "observation"})
    if cur:
        sections.append(cur)

    ir = starter_ir(deck_title, persona=persona, density=density)
    ir["ledger"]["sources"][0]["title"] = f"本地文档 {md_path.name}"
    slides = [ir["slides"][0]]

    for idx, sec in enumerate(sections, 2):
        sid = f"s{idx:02d}-" + re.sub(r"[^a-z0-9]+", "-", sec["title"].lower()).strip("-")[:18]
        if not re.match(r"^[a-z0-9]", sid):
            sid = f"s{idx:02d}-sec"
        slides.append({
            "id": sid,
            "role": "executive_summary" if idx % 2 == 0 else "evidence_wall",
            "energy": "shift" if idx % 3 == 0 else "steady",
            "narrative_stage": "ground",
            "kicker": f"SECTION {idx - 1:02d}",
            "action_title": sec["title"],
            "evidence_type": "fact",
            "source_ids": ["S1"],
            "bullets": sec["bullets"][:5] or [{"heading": "核心论点", "detail": sec["title"], "icon": "target", "evidence_type": "fact"}],
            "speaker_notes": {"purpose": sec["title"], "talk_points": [b["detail"] for b in sec["bullets"][:3]], "minutes": 1.5},
        })

    if csv_path and csv_path.is_file():
        with input_path(csv_path).open(encoding="utf-8", newline="") as fp:
            rows = list(csv.reader(fp))
        require_clean_ir(rows)
        if len(rows) >= 2:
            headers = rows[0]
            data_rows = rows[1:7]
            ir["ledger"]["sources"].append({"id": "S2", "title": f"本地数据表 {csv_path.name}", "evidence_type": "fact", "date": date.today().isoformat()})
            slides.append({
                "id": f"s{len(slides) + 1:02d}-csv-data",
                "role": "table_matrix",
                "energy": "steady",
                "narrative_stage": "ground",
                "kicker": "QUANTITATIVE DATA",
                "action_title": f"{csv_path.stem} 原始数据对账与核心指标分布",
                "evidence_type": "fact",
                "source_ids": ["S2"],
                "table": {"headers": headers[:6], "rows": [r[:6] for r in data_rows]},
                "speaker_notes": {"purpose": "展示本地 CSV 实测数据", "talk_points": ["全部数据直接源自 CSV 文件，零心算"], "minutes": 2.0},
            })

    slides.append(ir["slides"][-1])
    ir["slides"] = slides
    return ir


def render_audition_previews(ir: dict[str, Any], out_dir: Path, persona_ids: list[str]) -> dict[str, Any]:
    """Generate 3 real-content single-slide HTML previews using the full compile_html v1.1 engine so each persona shows genuine structural differences."""
    import sys as _sys
    _sys.path.insert(0, str(SCRIPT_DIR))
    from compile_html import compile_html as _compile_html

    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[dict[str, str]] = []
    # Keep first 2 slides (Cover + Executive Summary) so user sees both cover & content layout family!
    preview_slides = (ir.get("slides") or [])[:2]
    for idx, pid in enumerate(persona_ids[:3]):
        t = PERSONAS[pid]
        fname = f"audition-{chr(97 + idx)}-{pid}.html"
        fpath = out_dir / fname
        sub_ir = {
            **ir,
            "meta": {**(ir.get("meta") or {}), "persona": pid},
            "slides": preview_slides,
        }
        _compile_html(sub_ir, fpath, out_dir)
        written.append({"persona": pid, "name": t["name"], "family": t.get("layout_family", ""), "file": str(fpath)})

    idx_html = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>3 风格真实首屏与内页试镜</title>
<style>body{{margin:0;padding:24px;background:#0D1015;color:#f3f4f6;font-family:-apple-system,sans-serif}}
.grid{{display:grid;grid-template-columns:repeat(3,1fr);gap:18px}}.card{{background:#171B22;border:1px solid #2D3544;border-radius:6px;padding:14px}}
iframe{{width:100%;aspect-ratio:16/9;border:none;background:#000}}h2{{font-size:15px;margin:0 0 8px}}p{{font-size:12px;color:#9ca3af;margin:8px 0 0}}</style></head>
<body><h1>3 套结构人格真实试镜（点击框内按 → 可同时对比封面与正文版式骨架）</h1><div class="grid">
{''.join(f'<div class="card"><h2>{chr(65+i)} · {html.escape(w["name"])}</h2><iframe src="{Path(w["file"]).name}"></iframe><p>Persona: <code>{w["persona"]}</code> · Family: <code>{w["family"]}</code></p></div>' for i, w in enumerate(written))}
</div></body></html>"""
    index_path = out_dir / "audition-index.html"
    index_path.write_text(idx_html, encoding="utf-8")
    return {"index": str(index_path), "previews": written}


def main() -> None:
    parser = argparse.ArgumentParser(description="Yuan-PPT workspace initializer, Markdown/CSV scaffolder & 3-style auditioner")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init")
    p_init.add_argument("--dir", type=Path, required=True)
    p_init.add_argument("--title", required=True)
    p_init.add_argument("--persona", default="executive-navy", choices=sorted(PERSONAS))
    p_init.add_argument("--density", default="reading-first", choices=["speaker-led", "reading-first"])
    p_init.add_argument("--audience", default="决策层")

    p_md = sub.add_parser("from-markdown")
    p_md.add_argument("--md", type=Path, required=True)
    p_md.add_argument("--csv", type=Path)
    p_md.add_argument("--out", type=Path, required=True)
    p_md.add_argument("--persona", default="executive-navy", choices=sorted(PERSONAS))
    p_md.add_argument("--density", default="reading-first", choices=["speaker-led", "reading-first"])

    p_aud = sub.add_parser("audition")
    p_aud.add_argument("--ir", type=Path, required=True)
    p_aud.add_argument("--out-dir", type=Path, required=True)
    p_aud.add_argument("--personas", default="swiss-editorial,champagne-plum,cobalt-blueprint")

    p_list = sub.add_parser("list-personas", help="List all structural layout families and WCAG-verified personas")
    p_list.add_argument("--json", action="store_true", dest="as_json")

    args = parser.parse_args()
    if args.cmd == "list-personas":
        by_family: dict[str, list[dict[str, Any]]] = {}
        for pid, p in PERSONAS.items():
            fam = str(p.get("layout_family") or "other")
            by_family.setdefault(fam, []).append({
                "id": pid,
                "name": p["name"],
                "dark": bool(p.get("dark", False)),
                "chrome_mode": p.get("chrome_mode", "audit"),
                "best_for": p.get("best_for") or [],
            })
        if args.as_json:
            print(json.dumps({"families_count": len(by_family), "personas_count": len(PERSONAS), "families": by_family}, ensure_ascii=False, indent=2))
        else:
            print(f"Yuan-PPT Visual Catalog: {len(by_family)} structural layout families × {len(PERSONAS)} WCAG-verified personas\n")
            for fam, items in by_family.items():
                print(f"[{fam}]")
                for it in items:
                    mode = "dark" if it["dark"] else "light"
                    tags = " / ".join(it["best_for"][:3])
                    print(f"  - {it['id']:20s} ({mode:5s})  {it['name']}  | {tags}")
        return
    if args.cmd == "init":
        args.dir.mkdir(parents=True, exist_ok=True)
        for sub_d in ("assets", "dist", "qa"):
            (args.dir / sub_d).mkdir(exist_ok=True)
        ir_path = args.dir / "deck-ir.json"
        ir_path.write_text(json.dumps(starter_ir(args.title, args.persona, args.density, args.audience), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"ok": True, "ir": str(ir_path)}, ensure_ascii=False))
    elif args.cmd == "from-markdown":
        ir = parse_markdown_to_ir(args.md, args.persona, args.density, args.csv)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(ir, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"ok": True, "ir": str(args.out), "slides": len(ir["slides"])}, ensure_ascii=False))
    elif args.cmd == "audition":
        ir = json.loads(input_path(args.ir).read_text(encoding="utf-8"))
        pids = [p.strip() for p in args.personas.split(",") if p.strip() in PERSONAS]
        if len(pids) < 3:
            pids = ["executive-navy", "swiss-editorial", "technical-sublime"]
        res = render_audition_previews(ir, args.out_dir, pids)
        print(json.dumps({"ok": True, **res}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
