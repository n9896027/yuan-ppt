import io
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import pytest
from lxml import etree
from pptx import Presentation

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/yuan-ppt/scripts"))

from apply_patch import apply_patch
from chart_engine import fmt_num
from compile_html import build_runtime_js
from compile_pptx import add_native_chart, PERSONAS, inject_theme_xml
from deck_security import asset_path, checked_package, parse_package_xml, read_image
from prose_gate import scan_input_secrets


def test_overview_and_presenter_keep_text_out_of_html_sinks():
    marker = "<em>literal title</em>"
    runtime = build_runtime_js([{"id": "s1", "title": marker, "talk_points": [marker]}], marker)
    assert marker not in runtime
    assert r"\u003cem>" in runtime
    assert "innerHTML" not in runtime
    assert "JSON.stringify(NOTES)" not in runtime
    assert fmt_num(1, 0, marker).endswith("&lt;em&gt;literal title&lt;/em&gt;")


def test_asset_boundary_rejects_link_and_non_image(tmp_path):
    assets = tmp_path / "deck"
    assets.mkdir()
    source = tmp_path / "synthetic.txt"
    source.write_text("synthetic bytes only")
    link = assets / "asset.png"
    link.symlink_to(source)
    with pytest.raises(ValueError):
        asset_path(assets, link.name)
    with pytest.raises(ValueError):
        asset_path(assets, str(source))
    with pytest.raises(OSError):
        read_image(source)


def test_package_entry_limits_and_dtd(tmp_path, monkeypatch):
    import deck_security

    path = tmp_path / "archive.pptx"
    with ZipFile(path, "w", ZIP_DEFLATED) as archive:
        archive.writestr("docProps/core.xml", "<document/>")
        archive.writestr("docProps/app.xml", "<document/>")
    monkeypatch.setattr(deck_security, "MAX_ENTRIES", 1)
    with pytest.raises(ValueError, match="too many entries"):
        with checked_package(path):
            pytest.fail("entry limit was not enforced")
    with pytest.raises(ValueError, match="DTD"):
        parse_package_xml(b"<!DOCTYPE document><document/>")


def test_patch_uses_editor_fields_and_skips_invalid_index():
    source = {"slides": [{"id": "s1", "role": "cover"}]}
    updated, report = apply_patch(source, {"edits": [
        {"slide_id": "s1", "field": "role", "value": "closing"},
        {"slide_id": "s1", "field": "steps[missing].title", "value": "Text"},
        {"slide_id": "s1", "field": "subtitle", "value": "Plain text"},
    ]})
    assert updated["slides"] == [{"id": "s1", "role": "cover", "subtitle": "Plain text"}]
    assert report["applied_edits"] == 1
    assert len(report["skipped"]) == 2


def test_secret_metadata_is_reported_without_value():
    data = r'{"meta":{"private\u005fkey":"synthetic-value-never-a-credential"}}'
    hits = scan_input_secrets(data, "input", is_json=True)
    assert hits == [{"source": "JSON data", "rule": "sensitive_field"}]


def test_native_chart_labels_stay_literal_and_package_dates_are_fixed(tmp_path):
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    persona = PERSONAS["executive-navy"]
    spec = {"type": "bar", "categories": ["=1+1", "Q2"], "bars": [2, 3]}
    add_native_chart(slide, 1, 1, 5, 3, spec, persona)
    path = tmp_path / "fixture.pptx"
    prs.save(path)
    inject_theme_xml(path, persona)
    with ZipFile(path) as zip_file:
        assert all(entry.date_time == (1980, 1, 1, 0, 0, 0) for entry in zip_file.infolist())
        workbook = next(n for n in zip_file.namelist() if n.endswith(".xlsx"))
        with ZipFile(io.BytesIO(zip_file.read(workbook))) as embedded:
            worksheet = etree.fromstring(embedded.read("xl/worksheets/sheet1.xml"))
            assert worksheet.xpath('//*[local-name()="f"]') == []
            assert b"=1+1" in embedded.read("xl/sharedStrings.xml")
            assert b"2000-01-01T00:00:00Z" in embedded.read("docProps/core.xml")
