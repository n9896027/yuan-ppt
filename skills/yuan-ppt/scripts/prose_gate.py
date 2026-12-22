#!/usr/bin/env python3
"""
prose_gate.py — Credential Fail-Closed Scanner, Anti-AI-Slop Detector, and Zero-Drift
Numerical / Identifier / Citation Verifier for yuan-ppt (zero external dependencies).
"""
from __future__ import annotations

import argparse
import json
import math
import re
import unicodedata
from urllib.parse import urlsplit
import sys
from pathlib import Path
from typing import Any

# Fail-closed credential patterns (never echo matched value)
SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("pem_private_key", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")),
    ("openai_sk", re.compile(r"\bsk-(?:proj-|live-|test-)?[A-Za-z0-9_-]{20,}\b")),
    ("github_pat", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b|\bgithub_pat_[A-Za-z0-9_]{20,}\b")),
    ("aws_access_key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("slack_token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{16,}\b")),
    ("anthropic_key", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}\b")),
    ("bearer", re.compile(r"(?i)\bbearer\s+[a-z0-9._~+/-]{12,}=*")),
    ("google_api_key", re.compile(r"\bAIza[A-Za-z0-9_-]{35}")),
    ("stripe_key", re.compile(r"\b[rs]k_(?:live|test)_[A-Za-z0-9]{16,}")),
    ("gitlab_token", re.compile(r"\bglpat-[\w-]{16,}")),
    ("jwt", re.compile(r"\beyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]{8,}")),
    ("env_file", re.compile(r"(?i)(?<![\w.])\.env(?:\.[\w-]+)*(?![\w.-])")),
    ("private_path", re.compile(r"(?i)(?:/(?:users|home)/|[a-z]:[\\/]users[\\/])[^\\/\s]+|~[/\\]\.(?:ssh|aws|config)\b")),
    ("generic_secret_assign", re.compile(
        r"(?i)(?<![a-z0-9])(?:api[_ -]?key|secret[_ -]?key|(?:access|refresh|auth|id)?[_ -]?token|"
        r"private[_ -]?key|client[_ -]?secret|password|secret[_ -]?access[_ -]?key)"
        r"""['"]?\s*[:=]\s*['"]?[a-z0-9./+=_~-]{8,}"""
    )),
]

# Tier A: High-confidence AI template / slogan clichés (P1/P0)
TIER_A_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("zh_era_opening", re.compile(r"在当今.{0,12}(?:时代背景下|浪潮下|飞速发展)")),
    ("zh_not_only_but_leap", re.compile(r"不仅仅是.{1,20}更是.{1,20}(?:跃迁|重塑|革命|新纪元)")),
    ("zh_buzzword_stack", re.compile(r"(?:全面赋能|降本增效闭环|生态闭环|抓手|颗粒度对齐|打通最后一公里|质的跃迁)")),
    ("zh_summary_cliche", re.compile(r"(?:总而言之|综上所述).{0,10}(?:让我们拭目以待|未来可期|希望这对你有帮助)")),
    ("en_delve_tapestry", re.compile(r"(?i)\b(?:delve into|rich tapestry|testament to|game[- ]changer|paradigm shift in today'?s|navigating the complex landscape)\b")),
    ("en_not_just_but", re.compile(r"(?i)\bnot just\b.{1,35}\bbut a (?:transformative|paradigm|complete|holistic)\b")),
]

# Tier B: Transitional / filler clichés (warning)
TIER_B_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("zh_filler_connector", re.compile(r"(?:与此同时|值得注意的是|不可否认的是|显而易见的是|从这个角度来看|换言之)")),
    ("en_filler_connector", re.compile(r"(?i)\b(?:furthermore|moreover|it is worth noting that|in today's fast-paced world|synergistic|holistic approach)\b")),
]

# Prompt leakage markers forbidden in reader-visible copy/captions
PROMPT_LEAK_RE = re.compile(
    r"(?i)(?:\bzero\s+text\b|\bno\s+letters\b|\bno\s+words\b|\bmonocle\s+isometric\b|\beconomist[- ]print\b|\bnewyorker[- ]ink\b|\bhard\s+constraints:\s*strictly\b|\bgpt-image-2\b|\bprompt:\s)"
)

# Colorful emoji range (banned in formal slide headings/tables/cards)
EMOJI_RE = re.compile(
    "[\U0001F300-\U0001F64F\U0001F680-\U0001F6FF\U0001F900-\U0001FAFF\u2600-\u26FF\u2700-\u27BF]"
)

# Tokens that must stay 100% invariant across copy polish
NUMBER_TOKEN_RE = re.compile(r"(?<![A-Za-z_])[-+]?\d[\d,]*(?:\.\d+)?(?:\s*(?:%|‰|bp|bps|倍|x|X|万|亿|元|美元|USD|RMB|CNY|ms|s|GB|MB|KB|TB|GW|MW|kW|kg|g|cm|mm|px|pt|年|月|日))?")
CITATION_RE = re.compile(r"\[[A-Za-z0-9_-]{1,12}\]")
CODE_TOKEN_RE = re.compile(r"`([^`]+)`")


def scan_secrets_text(text: str, source_label: str = "<input>") -> list[dict[str, Any]]:
    hits: list[dict[str, Any]] = []
    for lineno, line in enumerate(unicodedata.normalize("NFKC", text).splitlines(), 1):
        for name, pat in SECRET_PATTERNS:
            if pat.search(line):
                hits.append({"source": source_label, "line": lineno, "rule": name})
    return hits


SENSITIVE_FIELDS = {"apikey", "secretkey", "accesstoken", "privatekey", "clientsecret", "password",
                    "token", "refreshtoken", "authtoken", "idtoken", "authorization",
                    "awssecretaccesskey", "awsaccesskeyid"}


def scan_secrets_ir(value: Any) -> list[dict[str, Any]]:
    hits = []
    pending = [value]
    while pending:
        node = pending.pop()
        if isinstance(node, dict):
            for key, field_value in node.items():
                hits.extend(scan_secrets_text(key, "JSON key"))
                field = re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKC", key).casefold())
                if field in SENSITIVE_FIELDS and field_value:
                    hits.append({"source": "JSON data", "rule": "sensitive_field"})
                pending.append(field_value)
        elif isinstance(node, list):
            pending.extend(node)
        elif isinstance(node, str):
            hits.extend(scan_secrets_text(node, "JSON string"))
    return hits


INVALID_XML = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")


def valid_web_url(url: str) -> bool:
    """Offline syntax check. DNS and liveness are separate, opt-in checks."""
    if not isinstance(url, str) or re.search(r"[\s\\\x00-\x1f\x7f]", url):
        return False
    try:
        parsed = urlsplit(url)
        return (parsed.scheme in {"http", "https"} and bool(parsed.hostname)
                and parsed.username is None and parsed.port != 0)
    except ValueError:
        return False


def check_ir_fields(value: Any) -> None:
    """Reject invalid text before either renderer can emit a partial document."""
    if isinstance(value, dict):
        for key, item in value.items():
            check_ir_fields(key)
            if key.casefold() in {"url", "href", "hyperlink", "link"} and item not in ("", None):
                if not valid_web_url(item):
                    raise ValueError("unsafe_link")
            check_ir_fields(item)
    elif isinstance(value, list):
        for item in value:
            check_ir_fields(item)
    elif isinstance(value, float) and not math.isfinite(value):
        raise ValueError("nonfinite_number")
    elif isinstance(value, str) and INVALID_XML.search(value):
        raise ValueError("invalid_xml_character")


def input_path(path: Path) -> Path:
    for name in (path.name, path.resolve().name):
        if re.fullmatch(r"(?i)\.env(?:\..*)?|.*\.(?:pem|p12|pfx|key)|id_(?:rsa|ed25519|ecdsa)", name):
            raise ValueError("sensitive input filename")
    return path


def require_clean_ir(ir: Any) -> None:
    if scan_secrets_ir(ir):
        raise ValueError("credential detected in IR")
    check_ir_fields(ir)


def scan_input_secrets(raw: str, source: str, *, is_json: bool) -> list[dict[str, Any]]:
    return scan_secrets_text(raw, source) or (scan_secrets_ir(json.loads(raw)) if is_json else [])


def scan_prose(text: str) -> dict[str, Any]:
    tier_a: list[dict[str, Any]] = []
    tier_b: list[dict[str, Any]] = []
    prompt_leaks: list[dict[str, Any]] = []
    emojis: list[dict[str, Any]] = []

    for lineno, line in enumerate(text.splitlines(), 1):
        for name, pat in TIER_A_PATTERNS:
            for m in pat.finditer(line):
                tier_a.append({"line": lineno, "rule": name, "match": m.group(0)[:48]})
        for name, pat in TIER_B_PATTERNS:
            for m in pat.finditer(line):
                tier_b.append({"line": lineno, "rule": name, "match": m.group(0)[:48]})
        if PROMPT_LEAK_RE.search(line):
            prompt_leaks.append({"line": lineno, "match": PROMPT_LEAK_RE.search(line).group(0)})
        em = EMOJI_RE.findall(line)
        if em:
            emojis.append({"line": lineno, "count": len(em)})

    char_count = max(len(re.sub(r"\s+", "", text)), 1)
    density_per_k = round(((len(tier_a) * 2 + len(tier_b)) / char_count) * 1000.0, 2)
    return {
        "char_count": char_count,
        "tier_a_count": len(tier_a),
        "tier_b_count": len(tier_b),
        "prompt_leak_count": len(prompt_leaks),
        "emoji_count": sum(e["count"] for e in emojis),
        "slop_density_per_1k": density_per_k,
        "tier_a": tier_a,
        "tier_b": tier_b,
        "prompt_leaks": prompt_leaks,
        "emojis": emojis,
    }


def extract_invariants(text: str) -> dict[str, list[str]]:
    nums = sorted(set(m.group(0).strip() for m in NUMBER_TOKEN_RE.finditer(text)))
    cites = sorted(set(CITATION_RE.findall(text)))
    codes = sorted(set(CODE_TOKEN_RE.findall(text)))
    return {"numbers": nums, "citations": cites, "codes": codes}


def diff_invariants(before: str, after: str) -> dict[str, Any]:
    b = extract_invariants(before)
    a = extract_invariants(after)
    drifts: dict[str, dict[str, list[str]]] = {}
    ok = True
    for k in ("numbers", "citations", "codes"):
        missing = sorted(set(b[k]) - set(a[k]))
        added = sorted(set(a[k]) - set(b[k]))
        if missing or added:
            ok = False
        drifts[k] = {"missing": missing, "added": added}
    return {"ok": ok, "drifts": drifts}


def extract_deck_text(ir: dict[str, Any]) -> str:
    parts: list[str] = []
    meta = ir.get("meta", {})
    for k in ("title", "subtitle", "audience", "decision_goal"):
        if meta.get(k):
            parts.append(str(meta[k]))
    for slide in ir.get("slides", []):
        for k in ("kicker", "action_title", "subtitle", "takeaway"):
            if slide.get(k):
                parts.append(str(slide[k]))
        for b in slide.get("bullets", []) or []:
            parts.append(f"{b.get('heading', '')} {b.get('detail', '')} {b.get('metric', '')}")
        for kpi in slide.get("kpis", []) or []:
            parts.append(f"{kpi.get('label', '')} {kpi.get('value', '')} {kpi.get('delta', '')}")
        for st in slide.get("steps", []) or []:
            parts.append(f"{st.get('title', '')} {st.get('detail', '')}")
        comp = slide.get("comparison") or {}
        for side in ("left", "right"):
            obj = comp.get(side) or {}
            if obj.get("title"):
                parts.append(str(obj["title"]))
            for it in obj.get("points", []) or []:
                parts.append(str(it))
        tbl = slide.get("table") or {}
        for row in tbl.get("rows", []) or []:
            parts.append(" ".join(str(c) for c in row))
        chart = slide.get("chart") or {}
        for k in ("action_title", "subtitle", "source"):
            if chart.get(k):
                parts.append(str(chart[k]))
        media = slide.get("media") or {}
        for k in ("alt", "caption"):
            if media.get(k):
                parts.append(str(media[k]))
        notes = slide.get("speaker_notes") or {}
        for tp in notes.get("talk_points", []) or []:
            parts.append(str(tp))
    return "\n".join(parts)


def main() -> None:
    p = argparse.ArgumentParser(description="Yuan-PPT prose anti-slop & zero-drift verifier")
    sub = p.add_subparsers(dest="cmd", required=True)

    ps = sub.add_parser("scan", help="Scan a Markdown/text or deck-ir.json file")
    ps.add_argument("path", type=Path)

    pd = sub.add_parser("diff", help="Verify zero numerical/citation/code drift between two files")
    pd.add_argument("before", type=Path)
    pd.add_argument("after", type=Path)
    pd.add_argument("--strict", action="store_true")

    args = p.parse_args()
    try:
        for path in ([args.path] if args.cmd == "scan" else [args.before, args.after]):
            input_path(path)
    except ValueError:
        p.error("sensitive input filename")
    if args.cmd == "scan":
        raw = args.path.read_text(encoding="utf-8")
        sec = scan_input_secrets(raw, "input", is_json=args.path.suffix.lower() == ".json")
        if sec:
            print(json.dumps({"ok": False, "reason": "credential_detected", "hits": sec}, ensure_ascii=False, indent=2))
            sys.exit(2)
        text = extract_deck_text(json.loads(raw)) if args.path.suffix.lower() == ".json" else raw
        report = scan_prose(text)
        report["ok"] = report["tier_a_count"] == 0 and report["prompt_leak_count"] == 0
        print(json.dumps(report, ensure_ascii=False, indent=2))
        sys.exit(0 if report["ok"] else 1)

    if args.cmd == "diff":
        raw_b = args.before.read_text(encoding="utf-8")
        raw_a = args.after.read_text(encoding="utf-8")
        for lbl, content in ((args.before.name, raw_b), (args.after.name, raw_a)):
            sec = scan_input_secrets(content, "input", is_json=Path(lbl).suffix.lower() == ".json")
            if sec:
                print(json.dumps({"ok": False, "reason": "credential_detected", "hits": sec}, ensure_ascii=False, indent=2))
                sys.exit(2)
        tb = extract_deck_text(json.loads(raw_b)) if args.before.suffix.lower() == ".json" else raw_b
        ta = extract_deck_text(json.loads(raw_a)) if args.after.suffix.lower() == ".json" else raw_a
        res = diff_invariants(tb, ta)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        if args.strict and not res["ok"]:
            sys.exit(1)


if __name__ == "__main__":
    main()
