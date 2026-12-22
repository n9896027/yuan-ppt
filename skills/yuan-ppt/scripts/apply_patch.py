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
import re
import tempfile
from pathlib import Path
from typing import Any

from prose_gate import input_path, require_clean_ir

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPT_DIR.parent
PERSONAS = json.loads((SKILL_ROOT / "assets" / "themes" / "personas.json").read_text(encoding="utf-8"))


EDITABLE_FIELDS = {"action_title", "subtitle", "takeaway"}
EDITABLE_ITEMS = {
    "bullets": {"heading", "detail", "metric"},
    "kpis": {"label", "value", "delta"},
    "steps": {"title", "detail"},
}
ITEM_PATH = re.compile(r"(bullets|kpis|steps)\[([0-9]{1,6})\]\.([a-z_]+)")


def set_nested_field(slide: dict[str, Any], field_path: str, value: Any) -> bool:
    if not isinstance(value, str):
        return False
    if field_path in EDITABLE_FIELDS:
        slide[field_path] = value
        return True
    match = ITEM_PATH.fullmatch(field_path)
    if match is None:
        return False
    name, raw_index, field = match.groups()
    items = slide.get(name) or []
    index = int(raw_index)
    if field not in EDITABLE_ITEMS[name] or not isinstance(items, list) or index >= len(items) or not isinstance(items[index], dict):
        return False
    items[index][field] = value
    return True


def apply_patch(ir: dict[str, Any], patch: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    if patch.get("schema_version", "1.0") != "1.0":
        raise ValueError("unsupported patch schema version")
    require_clean_ir(ir)
    require_clean_ir(patch)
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

    ir = json.loads(input_path(args.ir).read_text(encoding="utf-8"))
    patch = json.loads(input_path(args.patch).read_text(encoding="utf-8"))
    updated, summary = apply_patch(ir, patch)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=args.out.parent, delete=False) as fp:
            tmp = Path(fp.name)
            json.dump(updated, fp, ensure_ascii=False, indent=2, allow_nan=False)
            fp.write("\\n")
        tmp.replace(args.out)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
