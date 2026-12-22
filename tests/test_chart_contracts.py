"""Check SVG geometry, number domains, label contrast and native diagram parity."""
import math
import re
import sys
from pathlib import Path

import pytest
from lxml import etree
from pptx import Presentation

SCRIPTS = Path(__file__).resolve().parents[1] / "skills/yuan-ppt/scripts"
sys.path.insert(0, str(SCRIPTS))

from audit_outputs import wcag_contrast
from chart_engine import RAW_PERSONAS, RENDERERS, render_chart_svg
from compile_html import compile_html
from compile_pptx import compile_pptx


DARK = [pid for pid, p in RAW_PERSONAS.items() if p.get("dark")]
CASES = {
    "zeros": [0, 0],
    "negative": [-4, -2],
    "single": [5],
    "large": [1e100, 2e100],
    "long": [4, 8],
}


def chart(kind, case):
    points = CASES[case]
    a, b = points[0], points[-1]
    text = "中文与多字节标签" * 16 if case == "long" else "数值"
    cats = [f"{text}{i}" for i in range(len(points))]
    driver = {"label": text, "low_outcome": a, "high_outcome": b}
    data = {
        "combo_bar_line": {"categories": cats, "bars": points, "line": points},
        "waterfall": {"steps": [{"kind": "total", "label": cat, "value": v}
                                for cat, v in zip(cats, points)]},
        "marimekko": {"columns": [{"size": a, "label": text, "segments": [{"name": text, "share": b}]}]},
        "tornado": {"base_value": a, "drivers": [driver]},
        "diverging_bar": {"base_value": a, "drivers": [driver]},
        "football_field": {"methods": [{"low": a, "high": b, "label": text}]},
        "quadrant_biplot": {"points": [{"label": text, "x": a, "y": b}]},
        "sankey": {"stages": [[{"id": k, "label": text, "value": a}] for k in ("a", "b")],
                   "links": [{"source": "a", "target": "b", "value": a}]},
        "slopegraph": {"left_period": "Q1", "right_period": "Q2",
                       "series": [{"name": text, "start": a, "end": b}]},
        "small_multiples": {"categories": cats, "panels": [{"name": text, "values": points}]},
        "heatmap_matrix": {"row_labels": [text], "col_labels": cats, "matrix": [points]},
        "odi_opportunity": {"outcomes": [{"outcome": text, "importance": b, "satisfaction": a}]},
        "kpi_strip": {"kpis": [{"label": text, "value": b, "sparkline": points}]},
        "stacked_100_bar": {"bars": [{"label": text, "segments": [{"name": text, "value": b}]}]},
    }
    assert set(data) == set(RENDERERS)
    return {"type": kind, **data[kind]}


@pytest.mark.parametrize("kind", sorted(RENDERERS))
@pytest.mark.parametrize("case", CASES)
def test_chart_edge_matrix(kind, case):
    spec = chart(kind, case)
    if kind in {"marimekko", "sankey"} and case in {"negative", "zeros"}:
        with pytest.raises(ValueError, match="Marimekko|Sankey"):
            render_chart_svg(spec)
        return
    if kind == "odi_opportunity" and case in {"large", "negative"}:
        with pytest.raises(ValueError, match="ODI"):
            render_chart_svg(spec)
        return

    svg = render_chart_svg(spec, "technical-sublime")
    assert svg == render_chart_svg(spec, "technical-sublime")
    root = etree.fromstring(svg.encode())
    assert root.tag.endswith("}svg")
    assert root.findall(".//{*}text")
    if case == "long":
        assert "中文" in svg
    width, height = map(float, root.get("viewBox").split()[2:])
    for el in root.iter():
        for key, value in el.attrib.items():
            if key in ("x", "y", "x1", "x2", "y1", "y2", "cx", "cy", "width", "height", "r", "rx"):
                n = float(value.rstrip("%"))
                assert math.isfinite(n)
                if key in ("width", "height", "r", "rx"):
                    assert n >= 0
                else:
                    assert -1 <= n <= (width if "x" in key else height) + 1
            if key in ("points", "d", "transform"):
                assert not re.search(r"nan|inf", value, re.I)


@pytest.mark.parametrize("pid", DARK)
@pytest.mark.parametrize("kind", ["marimekko", "stacked_100_bar", "heatmap_matrix"])
def test_labels_have_contrast_without_changing_data_color(pid, kind):
    spec = chart(kind, "single")
    if kind == "stacked_100_bar":
        spec["bars"][0]["segments"][0]["value"] = 75
    root = etree.fromstring(render_chart_svg(spec, pid).encode())
    bg = root.find(".//{*}g/{*}rect")
    fg = bg.getnext()
    assert fg.tag.endswith("}text")
    assert wcag_contrast(bg.get("fill"), fg.get("fill")) >= 4.5
    if kind != "heatmap_matrix":
        assert bg.get("fill") == RAW_PERSONAS[pid]["series"][0]


@pytest.mark.parametrize("value", ["NaN", "-Infinity", float("inf"), float("nan"), 10**350])
def test_numbers_outside_svg_range(value):
    with pytest.raises(ValueError):
        render_chart_svg({"type": "bar", "categories": ["a"], "values": [value]})


def test_chart_escapes_unit_once():
    spec = chart("waterfall", "single")
    spec["unit"] = 'A&B <单位>'
    root = etree.fromstring(render_chart_svg(spec).encode())
    assert "5A&B <单位>" in list(root.itertext())


MARKER = "甲 & 乙"
DIAGRAMS = [
    {"type": "venn_lenses", "lenses": [{"title": MARKER}]},
    {"type": "ascending_staircase", "stages": [{"title": MARKER}]},
    {"type": "decision_branch", "steps": [{"title": MARKER}]},
    {"type": "bottleneck_staves", "staves": [{"label": MARKER, "value": 45}]},
    {"type": "storyboard_qa", "qa_card": {"product_name": MARKER}},
]


@pytest.mark.parametrize("diagram", DIAGRAMS, ids=lambda item: item["type"])
def test_editable_diagram_and_svg(tmp_path, diagram):
    ir = {"meta": {"title": "Review", "persona": "technical-sublime"},
          "slides": [{"role": "concept_diagram", "id": "s1", "action_title": "Review", "diagram": diagram}]}
    html = tmp_path / "diagram.html"
    pptx = tmp_path / "diagram.pptx"
    compile_html(ir, html, tmp_path)
    compile_pptx(ir, pptx, tmp_path)
    assert MARKER in etree.HTML(html.read_text(encoding="utf-8")).xpath("//svg//text/text()")
    slide = Presentation(pptx).slides[0]
    assert any(MARKER in shape.text for shape in slide.shapes if shape.has_text_frame)


@pytest.mark.parametrize("kind", sorted(RENDERERS))
def test_native_chart_or_editable_data_fallback(kind, tmp_path):
    spec = chart(kind, "single")
    ir = {"meta": {"title": "Review", "persona": "technical-sublime"},
          "slides": [{"role": "chart_insight", "id": "s1", "action_title": "Review", "chart": spec}]}
    path = tmp_path / "test.pptx"
    compile_pptx(ir, path, tmp_path)
    shapes = Presentation(path).slides[0].shapes
    if kind in {"combo_bar_line", "stacked_100_bar", "tornado", "diverging_bar", "quadrant_biplot"}:
        chart_obj = next(sh.chart for sh in shapes if sh.has_chart)
        assert len(chart_obj.series) > 0
    elif kind == "waterfall":
        assert any(sh.has_text_frame and "数值" in sh.text for sh in shapes)
    else:
        table = next(sh.table for sh in shapes if sh.has_table)
        assert any("5" in cell.text for cell in table.iter_cells())
        assert not any("见同源" in cell.text for cell in table.iter_cells())


def test_tornado_accepts_native_deviation_data():
    spec = {"type": "tornado", "base_value": 5, "items": [{"label": "销量", "low": -2, "high": 3}]}
    labels = list(etree.fromstring(render_chart_svg(spec).encode()).itertext())
    assert "销量" in labels and "3" in labels and "8" in labels


def test_zero_bar_is_between_signed_extremes():
    spec = {"type": "bar", "categories": ["a", "b", "c"], "values": [-4, 0, 4]}
    rects = etree.fromstring(render_chart_svg(spec).encode()).findall(".//{*}g/{*}rect")
    negative, zero, positive = rects
    assert zero.get("y") == negative.get("y")
    assert float(zero.get("height")) == 0
    assert float(positive.get("y")) + float(positive.get("height")) == pytest.approx(float(zero.get("y")), abs=0.1)
