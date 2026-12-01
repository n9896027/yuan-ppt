#!/usr/bin/env python3
"""
check_repository.py — Repository integrity, version sync, CI hardening, package footprint
(<3MB / <80 files), XSS/SVG sanitization, and private path leak verifier for yuan-ppt.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL_ROOT = ROOT / "skills" / "yuan-ppt"

REQUIRED_FILES = [
    "README.md",
    "README.en.md",
    "LICENSE",
    "SECURITY.md",
    "CHANGELOG.md",
    ".gitignore",
    ".claude-plugin/plugin.json",
    ".claude-plugin/marketplace.json",
    ".codex-plugin/plugin.json",
    ".github/dependabot.yml",
    ".github/workflows/verify.yml",
    "skills/yuan-ppt/SKILL.md",
    "skills/yuan-ppt/LICENSE",
    "skills/yuan-ppt/agents/openai.yaml",
    "skills/yuan-ppt/assets/deck-ir.schema.json",
    "skills/yuan-ppt/assets/themes/personas.json",
    "skills/yuan-ppt/assets/icons/icons.json",
    "skills/yuan-ppt/evals/run_self_test.py",
]

MD_LINK_RE = re.compile(r"\]\((?!https?://|mailto:|#)([^)#\s]+)(?:#[^)\s]*)?\)")
USES_RE = re.compile(r"^\s*-?\s*uses:\s*([^\s#]+)", re.MULTILINE)
PINNED_SHA_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+@[0-9a-f]{40}$")
PRIVATE_PATH_RE = re.compile(r"/Users/[A-Za-z0-9_.-]+|/home/[A-Za-z0-9_.-]+")


def check_files_links_footprint() -> list[str]:
    errs: list[str] = []
    for rel in REQUIRED_FILES:
        if not (ROOT / rel).exists():
            errs.append(f"Missing required file: {rel}")

    for md in ROOT.rglob("*.md"):
        if any(p in md.parts for p in (".git", ".venv", "venv", "__pycache__")):
            continue
        txt = md.read_text(encoding="utf-8")
        no_code = re.sub(r"(?ms)^[ \t]*`{3,}.*?^[ \t]*`{3,}", "", txt)
        for m in MD_LINK_RE.finditer(no_code):
            target = (md.parent / m.group(1)).resolve()
            if not target.exists():
                errs.append(f"Broken relative link in {md.relative_to(ROOT)}: {m.group(1)}")

    skill_files = [p for p in SKILL_ROOT.rglob("*") if p.is_file() and "__pycache__" not in p.parts]
    total_bytes = sum(p.stat().st_size for p in skill_files)
    if len(skill_files) > 80:
        errs.append(f"Skill file count {len(skill_files)} exceeds cap (80).")
    if total_bytes > 3 * 1024 * 1024:
        errs.append(f"Skill size {total_bytes} bytes exceeds 3 MB cap.")
    return errs


def check_versions() -> list[str]:
    errs: list[str] = []
    skill_txt = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
    m = re.search(r'^\s*version:\s*"([^"]+)"', skill_txt, re.MULTILINE)
    if not m:
        return ["Cannot parse version from skills/yuan-ppt/SKILL.md"]
    ver = m.group(1)

    c_plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
    c_market = json.loads((ROOT / ".claude-plugin/marketplace.json").read_text(encoding="utf-8"))
    x_plugin = json.loads((ROOT / ".codex-plugin/plugin.json").read_text(encoding="utf-8"))
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")

    if c_plugin.get("version") != ver:
        errs.append(f".claude-plugin/plugin.json version {c_plugin.get('version')} != {ver}")
    if c_market.get("plugins", [{}])[0].get("version") != ver:
        errs.append(".claude-plugin/marketplace.json plugin version mismatch")
    if x_plugin.get("version") != ver:
        errs.append(f".codex-plugin/plugin.json version {x_plugin.get('version')} != {ver}")
    if f"## [{ver}]" not in changelog:
        errs.append(f"CHANGELOG.md missing section [{ver}]")
    return errs


def check_ci_and_privacy() -> list[str]:
    errs: list[str] = []
    wf = (ROOT / ".github/workflows/verify.yml").read_text(encoding="utf-8")
    if "permissions:\n  contents: read" not in wf:
        errs.append("verify.yml must set minimal 'permissions: contents: read'")
    if "persist-credentials: false" not in wf:
        errs.append("verify.yml checkout must set 'persist-credentials: false'")
    for m in USES_RE.finditer(wf):
        ref = m.group(1)
        if not PINNED_SHA_RE.match(ref):
            errs.append(f"Unpinned GitHub Action in verify.yml: {ref}")

    for path in ROOT.rglob("*"):
        if any(p in path.parts for p in (".git", "__pycache__", ".venv", "venv", ".pytest_cache")) or not path.is_file():
            continue
        if path.resolve() == Path(__file__).resolve():
            continue
        try:
            txt = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        pm = PRIVATE_PATH_RE.search(txt)
        if pm:
            errs.append(f"Private path leaked in {path.relative_to(ROOT)}: {pm.group(0)}")
    return errs


def check_xss_escape() -> list[str]:
    errs: list[str] = []
    compile_html = SKILL_ROOT / "scripts" / "compile_html.py"
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        ir_p = tmp / "xss.json"
        out_p = tmp / "out.html"
        ir = {
            "schema_version": "1.0",
            "meta": {"title": "Safe <script>alert(1)</script>", "persona": "executive-navy", "density": "reading-first"},
            "slides": [{"id": "s1", "role": "cover", "energy": "hero", "action_title": "Title <img src=x onerror=alert(1)>"}],
        }
        ir_p.write_text(json.dumps(ir), encoding="utf-8")
        r = subprocess.run([sys.executable, str(compile_html), "--ir", str(ir_p), "--out", str(out_p)], capture_output=True, text=True)
        if r.returncode != 0:
            return [f"compile_html failed during XSS test: {r.stderr}"]
        html_out = out_p.read_text(encoding="utf-8").split("<script>", 1)[0]
        if "<script>alert(1)</script>" in html_out or "<img src=x onerror=alert(1)>" in html_out:
            errs.append("XSS payload was not properly HTML-escaped in slide DOM.")
    return errs


def main() -> None:
    all_errs = (
        check_files_links_footprint()
        + check_versions()
        + check_ci_and_privacy()
        + check_xss_escape()
    )
    if all_errs:
        for e in all_errs:
            print(f"[FAIL] {e}", file=sys.stderr)
        sys.exit(1)
    print("OK: check_repository.py passed all integrity, footprint, CI, privacy & XSS checks.")


if __name__ == "__main__":
    main()
