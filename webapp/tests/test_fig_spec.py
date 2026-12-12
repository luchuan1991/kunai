"""投稿图表体检的口径测试。

盯五件事：
1) 期刊尺寸换算与 px 需求对得上（Nature 单栏 89 mm @300 dpi = 1051 px）；
2) 字号缩水要真的算出来：3000 px 画布上的 12 pt 缩到 89 mm 只剩 4.2 pt，必须判不合格；
3) 配色：Nature 8 色在正常视觉下没问题，但完全色盲下有一对分不开（这是真实结论，不是 bug）；
4) 红/绿在绿色盲下要塌成同一色。

注意：图片文件层面的 dpi/像素/命名检查属 `kunai_std.serving.repro:precheck`，
本模块刻意不重复实现，所以这里也没有 audit 用例。
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import fig_spec as fs  # noqa: E402


def test_nature_single_column_needs_1051px():
    r = fs.convert({"journal": "nature", "column": "single", "dpi": 300})
    assert r["width_mm"] == 89
    assert r["need_px"] == 1051
    assert r["format"] == "EPS/PDF"


def test_font_shrink_detected():
    r = fs.convert({"journal": "nature", "column": "single", "dpi": 300,
                    "canvas_px": 3000, "font_pt": 12, "line_pt": 0.75})
    assert r["font"]["eff_pt"] == pytest.approx(4.2, abs=0.05)
    assert r["font"]["scale"] == pytest.approx(0.35, abs=0.01)
    assert r["passed"] is False
    assert any(c["key"] == "font" and not c["ok"] for c in r["checks"])
    # 同一张画布要写到 20 pt 才够 7 pt
    assert r["advice"]["font_pt_at_canvas"] == pytest.approx(20.0, abs=0.5)


def test_ok_case_passes():
    r = fs.convert({"journal": "nature", "column": "single", "dpi": 600,
                    "canvas_px": 1051, "font_pt": 8, "line_pt": 0.5, "height_mm": 100})
    assert r["passed"] is True, r["verdict"]


def test_height_and_width_limits():
    r = fs.convert({"journal": "nature", "column": "single", "height_mm": 300})
    assert any(c["key"] == "height" and not c["ok"] for c in r["checks"])
    r2 = fs.convert({"journal": "nature", "column": "single", "width_mm": 120})
    assert any(c["key"] == "width" and not c["ok"] for c in r2["checks"])


@pytest.mark.parametrize("bad", [
    {"journal": "nope"}, {"journal": "nature", "dpi": 50}, {"journal": "nature", "width_mm": 5},
])
def test_convert_rejects_bad_input(bad):
    with pytest.raises(ValueError):
        fs.convert(bad)


def test_nature8_is_visible_normally_but_not_for_dichromats():
    r = fs.palette({"colors": fs.PALETTES["nature8"]})
    assert r["min_de"] > 25                       # 正常视觉完全够用
    assert r["min_de_cvd"] < 10                   # 完全色盲下确实有一对分不开
    assert r["passed"] is False
    assert sorted(r["worst"]["deutan"]["pair"]) == [2, 5]


def test_red_green_collapses_under_deuteranopia():
    r = fs.palette({"colors": ["#D62728", "#2CA02C"]})
    p = r["pairs"][0]
    assert p["dE"] > 100                          # 正常视觉差得很远
    assert p["deutan"] < 12                       # 绿色盲下几乎一样
    assert r["min_de_cvd"] < 10


def test_viridis_is_cvd_safe():
    r = fs.palette({"colors": fs.PALETTES["viridis6"]})
    assert r["min_de_cvd"] >= 10, r["pairs"]


@pytest.mark.parametrize("bad", [
    {"colors": ["#FFFFFF"]},
    {"colors": ["#GGGGGG", "#000000"]},
    {"colors": ["#%02X%02X%02X" % (i * 20, i * 20, i * 20) for i in range(13)]},
])
def test_palette_rejects_bad_input(bad):
    with pytest.raises(ValueError):
        fs.palette(bad)
