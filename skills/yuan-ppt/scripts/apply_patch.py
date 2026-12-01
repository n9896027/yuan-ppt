#!/usr/bin/env python3
"""
apply_patch.py — Bidirectional Round-Trip Patcher for Yuan-PPT.

Applies browser-exported `deck-patch.json` (inline text edits from E-mode +
`@slide-comment` annotations from C-mode + persona/density switches) back onto
canonical `deck-ir.json` atomically, preserving untouched fields and recording
manual_locks so future Agent updates never clobber user edits.
"""
from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPT_DIR.parent
PERSONAS = json.loads((SKILL_ROOT / "assets" / "themes" / "personas.json").read_text(encoding="utf-8"))


def set_nested_field(slide: dict[str, Any], field_path: str, value: Any) -> bool:
    """Apply safe dotted/indexed field path like 'action_title', 'bullets[0].detail', 'kpis[1].value'."""
    parts = [p for p in field_path.replace("]", "").split(".") if p]
    cur: Any = slide
    for idx, part in enumerate(parts):
        is_last = idx == len(parts) - 1
        if "[" in part:
            key, raw_i = part.split("[", 1)
            arr_i = int(raw_i)
            if not isinstance(cur, dict) or key not in cur or not isinstance(cur[key], list):
                return False
            if arr_i < 0 or arr_i >= len(cur[key]):
                return False
            if is_last:
                cur[key][arr_i] = value
                return True
            cur = cur[key][arr_i]
        else:
            if not isinstance(cur, dict):
                return False
            if is_last:
                cur[part] = value
                return True
            if part not in cur or not isinstance(cur[part], (dict, list)):
                cur[part] = {}
            cur = cur[part]
    return False


def apply_patch(ir: dict[str, Any], patch: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    updated = copy.deepcopy(ir)
    applied_edits = 0
    applied_comments = 0
    skipped: list[str] = []

    meta_patch = patch.get("meta") or {}
    if meta_patch.get("persona") in PERSONAS:
        updated.setdefault("meta", {})["persona"] = meta_patch["persona"]
    if meta_patch.get("density") in ("speaker-led", "reading-first"):
        updated.setdefault("meta", {})["density"] = meta_patch["density"]

    slides_by_id = {s.get("id"): s for s in updated.get("slides", []) if s.get("id")}
    locks: set[str] = set(updated.get("manual_locks") or [])

    for edit in patch.get("edits") or []:
        sid = edit.get("slide_id")
        field = edit.get("field")
        val = edit.get("value")
        if sid not in slides_by_id or not field:
            skipped.append(f"edit:{sid}:{field}")
            continue
        if set_nested_field(slides_by_id[sid], str(field), val):
            applied_edits += 1
            locks.add(f"{sid}.{field}")
        else:
            skipped.append(f"edit:{sid}:{field}")

    for cmt in patch.get("comments") or []:
        sid = cmt.get("slide_id")
        text = str(cmt.get("text", "")).strip()
        if sid not in slides_by_id or not text:
            skipped.append(f"comment:{sid}")
            continue
        slide = slides_by_id[sid]
        comments = slide.setdefault("comments", [])
        cid = cmt.get("id") or f"c-{len(comments) + 1}"
        if not any(existing.get("id") == cid for existing in comments):
            comments.append({
                "id": cid,
                "target": str(cmt.get("target") or "slide"),
                "text": text,
                "resolved": bool(cmt.get("resolved", False)),
            })
            applied_comments += 1

    if locks:
        updated["manual_locks"] = sorted(locks)

    summary = {
        "ok": True,
        "applied_edits": applied_edits,
        "applied_comments": applied_comments,
        "manual_locks_count": len(locks),
        "skipped": skipped,
    }
    return updated, summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Apply browser-exported deck-patch.json to canonical deck-ir.json")
    parser.add_argument("--ir", type=Path, required=True)
    parser.add_argument("--patch", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    ir = json.loads(args.ir.read_text(encoding="utf-8"))
    patch = json.loads(args.patch.read_text(encoding="utf-8"))
    updated, summary = apply_patch(ir, patch)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    tmp = args.out.with_suffix(args.out.suffix + ".tmp")
    tmp.write_text(json.dumps(updated, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(args.out)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
