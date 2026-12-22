"""Offline acceptance checks with synthetic text and small in-memory packages."""
import hashlib
import io
import json
import os
import stat
import subprocess
import sys
from pathlib import Path
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile, ZipInfo

import pytest
from lxml import etree
from pptx import Presentation

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/yuan-ppt"
CASES = SKILL / "evals/cases"
sys.path.insert(0, str(SKILL / "scripts"))

import deck_security
from compile_html import compile_html
from compile_pptx import compile_pptx
from ingest_pptx import ingest_pptx
from prose_gate import input_path, require_clean_ir, scan_secrets_ir, scan_secrets_text
from template_bridge import fill_template, inspect_template
from validate_ir import validate_ir


def fixture(name="b1_commercial_dd"):
    return json.loads((CASES / (name + ".json")).read_text(encoding="utf-8"))


def archive(entries):
    buf = io.BytesIO()
    with ZipFile(buf, "w", ZIP_DEFLATED) as z:
        for name, data in entries:
            z.writestr(name, data)
    return buf.getvalue()


@pytest.mark.parametrize("name", [
    "../slide.xml", "/slide.xml", "a//slide.xml", "a/./slide.xml", "a/../slide.xml",
    "a/%2e%2e/file.xml", "C:/slide.xml", "ppt\\file.xml", "ppt/file.xml:extra",
])
def test_reject_member_name(tmp_path, name):
    src = tmp_path / "input.pptx"
    src.write_bytes(archive([(name, "<x/>")]))
    with pytest.raises(ValueError, match="member name"):
        ingest_pptx(src, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_link_entries_and_case_duplicates(tmp_path):
    src = tmp_path / "test.pptx"
    link = ZipInfo("ppt/item")
    link.create_system = 3
    link.external_attr = (stat.S_IFLNK | 0o777) << 16
    src.write_bytes(archive([(link, "unused")]))
    with pytest.raises(ValueError, match="link"):
        inspect_template(src)
    src.write_bytes(archive([("a.xml", "<x/>"), ("A.xml", "<x/>")]))
    with pytest.raises(ValueError, match="duplicate"):
        inspect_template(src)
    alias = tmp_path / "alias.pptx"
    alias.symlink_to(src)
    with pytest.raises(ValueError, match="regular file"):
        ingest_pptx(alias, tmp_path / "out")


@pytest.mark.parametrize("limit,maximum,reason", [
    ("MAX_ENTRIES", 1, "too many"), ("MAX_MEMBER", 40, "expansion"),
    ("MAX_EXPANDED", 80, "expansion"), ("MAX_RATIO", 2, "expansion"),
    ("MAX_PACKAGE", 100, "compressed"), ("MAX_XML", 40, "XML part"),
])
def test_reject_over_budget(tmp_path, monkeypatch, limit, maximum, reason):
    path = tmp_path / "test.pptx"
    path.write_bytes(archive([("a.xml", "<a>" + " " * 40 + "</a>"),
                              ("b.xml", "<b>" + " " * 40 + "</b>")]))
    monkeypatch.setattr(deck_security, limit, maximum)
    with pytest.raises(ValueError, match=reason):
        inspect_template(path)


@pytest.mark.parametrize("payload,error", [
    (b"invalid", BadZipFile), (archive([("bad.xml", "<bad>")]), etree.XMLSyntaxError),
    (archive([("doc.xml", '<!DOCTYPE a [<!ENTITY e "local">]><a>&e;</a>')]), ValueError),
])
def test_refuse_malformed_input(tmp_path, payload, error):
    src = tmp_path / "deck.pptx"
    src.write_bytes(payload)
    with pytest.raises(error):
        inspect_template(src)


@pytest.mark.parametrize("mode,target", [
    ("External", "https://example.org"), ("external", "file:unused"),
    ("Internal", "//example.org"), ("Internal", "../../outside"),
    ("Internal", "file:unused"), ("Internal", "javascript:void(0)"),
])
@pytest.mark.parametrize("embedded", [False, True])
def test_only_internal_relationships(tmp_path, mode, target, embedded):
    rel = (f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
           f'<Relationship TargetMode="{mode}" Target="{target}"/></Relationships>')
    payload = archive([("ppt/_rels/a.xml.rels", rel)])
    src = tmp_path / "deck.pptx"
    src.write_bytes(archive([("ppt/embeddings/chart.xlsx", payload)]) if embedded else payload)
    with pytest.raises(ValueError, match="relationship"):
        fill_template(src, {}, tmp_path / "out.pptx", tmp_path)
    assert not (tmp_path / "out.pptx").exists()


@pytest.mark.parametrize("label", ["=1+1", "+123", "-123", "@item", "{=1+1}",
                                    "https://example.org", "中文 A&B <C> \"D\" 'E'"])
def test_chart_sheet_and_series_are_literal(tmp_path, label):
    ir = fixture()
    chart_slide = next(s for s in ir["slides"] if s.get("chart"))
    ir["slides"] = [chart_slide]
    chart_slide["chart"] = {"type": "bar", "categories": [label], "bar_label": label, "bars": [-3]}
    path = tmp_path / "deck.pptx"
    compile_pptx(ir, path, tmp_path)
    with ZipFile(path) as outer:
        chart = etree.fromstring(outer.read("ppt/charts/chart1.xml"))
        assert label in chart.xpath('//*[local-name()="v"]/text()')
        with ZipFile(io.BytesIO(outer.read(next(n for n in outer.namelist() if n.endswith(".xlsx"))))) as book:
            sheet = etree.fromstring(book.read("xl/worksheets/sheet1.xml"))
            assert not sheet.xpath('//*[local-name()="f" or local-name()="hyperlink"]')
            assert len(sheet.xpath('//*[local-name()="c" and @t="s"]')) == 2
            assert "-3" in sheet.xpath('//*[local-name()="v"]/text()')
            strings = etree.fromstring(book.read("xl/sharedStrings.xml"))
            assert label in strings.xpath('//*[local-name()="t"]/text()')


@pytest.mark.parametrize("control", ["\0", "\x07", "\x0b", "\x1f", "\ud800", "\ufffe", "\uffff"])
def test_invalid_xml_rejected_before_writing(tmp_path, control):
    ir = fixture()
    ir["meta"]["title"] += control
    assert validate_ir(ir, tmp_path)["reason"] == "invalid_xml_character"
    for compiler in (compile_html, compile_pptx):
        with pytest.raises(ValueError, match="invalid_xml_character"):
            compiler(ir, tmp_path / "out", tmp_path)
        assert not (tmp_path / "out").exists()


@pytest.mark.parametrize("url", ["javascript:void(0)", "FiLe:unused", "//example.org", "data:,x",
                                 "ftp://example.org", "https://", "https://x:99999",
                                 " https://example.org", "http://user@example.org", "http:\t//example.org"])
def test_offline_link_guard(tmp_path, url):
    ir = fixture()
    ir["ledger"]["sources"][0]["url"] = url
    assert validate_ir(ir, tmp_path)["reason"] == "unsafe_link"
    for compiler in (compile_html, compile_pptx):
        with pytest.raises(ValueError, match="unsafe_link"):
            compiler(ir, tmp_path / "out", tmp_path)
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize("url", ["http://example.org/a?x=1&y=2", "HTTPS://example.org/中文"])
def test_safe_syntax_does_not_use_network(tmp_path, url, monkeypatch):
    monkeypatch.setattr("socket.getaddrinfo", lambda *a, **kw: pytest.fail("unexpected DNS"))
    ir = fixture()
    ir["ledger"]["sources"][0]["url"] = url
    assert validate_ir(ir, tmp_path)["ok"]


@pytest.mark.parametrize("sample", [
    "Bearer " + "x" * 20, "sk-proj-" + "x" * 30, "ghp_" + "x" * 25,
    "glpat-" + "x" * 20, "xoxb-" + "x" * 24, "AKIA" + "X" * 16,
    "AIza" + "x" * 35, "sk_live_" + "x" * 24, "-----BEGIN " + "OPENSSH PRIVATE KEY" + "-----",
    "API_KEY=" + "x" * 18, "SERVICE_ACCESS_TOKEN=" + "a" * 20,
    "ＡＰＩ＿ＫＥＹ＝" + "X" * 16, "config/.env.local", ".env",
    "/Users/" + "sample/Desktop/brief", "/home/" + "sample/doc", r"C:\Users\sample\file",
])
def test_redacted_synthetic_examples(sample):
    hits = scan_secrets_text(sample)
    assert hits and sample not in json.dumps(hits, ensure_ascii=False)
    with pytest.raises(ValueError, match="credential"):
        require_clean_ir({"notes": [sample]})


@pytest.mark.parametrize("value", ["api_key", "refreshToken", "authorization", "PRIVATE-KEY", "ＰＡＳＳＷＯＲＤ"])
def test_redaction_and_cli_exit(tmp_path, value):
    src = tmp_path / "test.json"
    src.write_text(json.dumps({"slides": [{value: "unused-example"}]}), encoding="utf-8")
    result = subprocess.run([sys.executable, str(SKILL / "scripts/validate_ir.py"), "--ir", str(src)],
                            capture_output=True, text=True)
    assert result.returncode == 2
    assert "credential_detected" in result.stderr
    assert "unused-example" not in result.stdout + result.stderr


@pytest.mark.parametrize("value", ["Token budget", "API key rotation policy", "assets/photo.png",
                                   "process.env", "token_count", "增长 -18%", "envoy", "public key"])
def test_normal_text_is_allowed(value):
    assert not scan_secrets_ir({"summary": value})


def test_sensitive_filename_checked_without_opening(tmp_path):
    with pytest.raises(ValueError, match="sensitive"):
        input_path(tmp_path / ".env.example")


def test_ingest_blocks_split_sensitive_text_before_extraction(tmp_path):
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[0])
    p = slide.shapes.title.text_frame.paragraphs[0]
    for text in ["Bearer ", "x" * 24]:
        p.add_run().text = text
    path = tmp_path / "fixture.pptx"
    prs.save(path)
    with pytest.raises(ValueError, match="credential"):
        ingest_pptx(path, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def check_zip(z):
    assert z.namelist() == sorted(z.namelist())
    assert all(i.date_time == (1980, 1, 1, 0, 0, 0) for i in z.infolist())
    for name in z.namelist():
        if name.endswith(".xlsx"):
            with ZipFile(io.BytesIO(z.read(name))) as book:
                check_zip(book)


@pytest.mark.parametrize("script,suffix", [("compile_html", "html"), ("compile_pptx", "pptx"),
                                            ("template_bridge", "pptx")])
def test_reproducible_across_processes(tmp_path, script, suffix):
    args = [sys.executable, str(SKILL / "scripts" / (script + ".py"))]
    if script == "template_bridge":
        template = tmp_path / "template.pptx"
        Presentation().save(template)
        args += ["fill", "--template", str(template)]
    args += ["--ir", str(CASES / "b1_commercial_dd.json")]
    digests = []
    for seed in ("17", "99"):
        dest = tmp_path / f"deck-{seed}.{suffix}"
        subprocess.run(args + ["--out", str(dest)], env=dict(os.environ, PYTHONHASHSEED=seed),
                       capture_output=True, text=True, check=True)
        if suffix == "pptx":
            with ZipFile(dest) as z:
                check_zip(z)
        digests.append(hashlib.sha256(dest.read_bytes()).hexdigest())
    assert digests[0] == digests[1]


def test_potx_conversion_is_in_memory_and_preserves_layouts(tmp_path):
    buf = io.BytesIO()
    Presentation().save(buf)
    with ZipFile(buf) as z:
        payload = archive([(name, z.read(name).replace(b"presentationml.presentation.main+xml",
                                                      b"presentationml.template.main+xml"))
                           for name in z.namelist()])
    src = tmp_path / "company.potx"
    src.write_bytes(payload)
    count = inspect_template(src)["layout_count"]
    dest = tmp_path / "out.pptx"
    fill_template(src, fixture("b2_template_content"), dest, tmp_path)
    assert src.read_bytes() == payload
    result = Presentation(dest)
    assert len(result.slide_layouts) == count
    assert len(result.slides) == 4


def test_ingest_does_not_overwrite_existing_files(tmp_path):
    src = tmp_path / "input.pptx"
    Presentation().save(src)
    out = tmp_path / "assets"
    out.mkdir()
    existing = out / "deck-ir.json"
    existing.write_text("keep")
    with pytest.raises(FileExistsError):
        ingest_pptx(src, out)
    assert existing.read_text() == "keep"


def test_in_place_patch_writes_valid_json(tmp_path):
    src = tmp_path / "deck-ir.json"
    src.write_text(json.dumps(fixture()))
    patch = tmp_path / "patch.json"
    patch.write_text(json.dumps({"edits": [
        {"slide_id": "s02-summary", "field": "action_title", "value": "Revised & ready"}
    ]}))
    subprocess.run([sys.executable, str(SKILL / "scripts/apply_patch.py"), "--ir", str(src),
                    "--patch", str(patch), "--out", str(src)], check=True, capture_output=True)
    assert json.loads(src.read_text())["slides"][1]["action_title"] == "Revised & ready"
    assert src.read_bytes().endswith(b"\n")


@pytest.mark.parametrize("root_name", ["Users", "home"])
def test_repository_privacy_pattern_still_detects_home_directories(root_name):
    from runpy import run_path

    pattern = run_path(str(ROOT / "scripts/check_repository.py"))["PRIVATE_PATH_RE"]
    assert pattern.search(f"/{root_name}/example-user/docs")
    assert not pattern.search(f"/{root_name}/[pattern]")
