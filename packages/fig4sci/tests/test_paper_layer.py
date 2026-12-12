"""纸感卡片层（R1–R4 / R11）回归测试。

覆盖：语义粉彩板的饱和度契约、``paper`` 预设的 rcParams 落地、字号比例、
mm 建图、卡片容器、面板标号的锚点锁定与标题避让，以及 AST 化的导出识别。
"""

from __future__ import annotations

import json

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pytest
from matplotlib.colors import to_rgb

import fig4sci
from fig4sci import (
    MATH_BASE_MIN_PT,
    PASTEL_FILLS,
    PASTEL_SEMANTIC,
    TYPE_SCALE,
    FigureStyle,
    add_panel_label,
    apply_publication_style,
    create_subplots,
    mm_figsize,
    panel_anchor,
    panel_card,
    panel_label,
    reset_panel_anchor,
    type_size,
)
from fig4sci.validate import _export_hints, check_resolution, check_vector_exports


def _sat(hex_color: str) -> float:
    r, g, b = to_rgb(hex_color)
    mx, mn = max(r, g, b), min(r, g, b)
    return 0.0 if mx == 0 else (mx - mn) / mx


# --------------------------------------------------------------------------- #
# R1 双层语义粉彩板
# --------------------------------------------------------------------------- #
def test_pastel_semantic_covers_all_roles():
    for key in ("paper", "data", "encoder", "fuse", "inter", "aux", "container",
                "edge", "ours", "base", "warn", "ok", "ink", "ink_muted"):
        assert key in PASTEL_SEMANTIC, key
        assert PASTEL_SEMANTIC[key].startswith("#")
        assert len(PASTEL_SEMANTIC[key]) == 7
    assert len(PASTEL_FILLS) == 6


def test_pastel_fills_are_low_saturation():
    """语料实测彩色饱和度中位 0.16；填充色必须全部落在 0.25 以内。"""
    sats = [_sat(c) for c in PASTEL_FILLS] + [_sat(PASTEL_SEMANTIC["paper"])]
    assert max(sats) <= 0.25
    assert float(np.median(sats)) <= 0.20


def test_only_one_saturated_accent():
    """语料规律：饱和色只给"本方法"一处，基线用中性冷灰。"""
    assert _sat(PASTEL_SEMANTIC["ours"]) >= 0.35
    assert _sat(PASTEL_SEMANTIC["base"]) < 0.20        # 基线是灰，不抢注意力
    assert all(_sat(c) < 0.35 for c in PASTEL_FILLS)


def test_ink_is_not_pure_black():
    assert PASTEL_SEMANTIC["ink"].lower() != "#000000"
    assert _sat(PASTEL_SEMANTIC["ink"]) < 0.05


# --------------------------------------------------------------------------- #
# R2 paper 预设与字号契约
# --------------------------------------------------------------------------- #
def test_paper_preset_writes_rcparams():
    style = apply_publication_style("paper")
    assert isinstance(style, FigureStyle)
    assert style.font_size == 7
    assert plt.rcParams["axes.linewidth"] == 0.7
    assert plt.rcParams["axes.edgecolor"] == PASTEL_SEMANTIC["ink"]
    assert plt.rcParams["text.color"] == PASTEL_SEMANTIC["ink"]
    assert plt.rcParams["xtick.color"] == PASTEL_SEMANTIC["ink"]
    assert plt.rcParams["xtick.major.width"] == 0.7
    assert plt.rcParams["xtick.major.size"] == 2.4
    assert plt.rcParams["mathtext.default"] == "it"
    assert plt.rcParams["axes.titlepad"] == 3.0


def test_default_preset_keeps_legacy_look():
    apply_publication_style("default")
    assert plt.rcParams["axes.edgecolor"] == "#000000"
    assert plt.rcParams["mathtext.default"] == "regular"


def test_type_scale_and_math_floor():
    assert TYPE_SCALE == {"panel_title": 1.07, "label": 1.0, "footnote": 0.75}
    assert type_size("panel_title", "paper") == 7.49
    assert type_size("footnote", "paper") == 5.25
    assert type_size("label", FigureStyle(font_size=16)) == 16
    assert MATH_BASE_MIN_PT >= 5 / 0.7  # 5 pt 下限 ÷ mathtext 的 0.7 缩放
    with pytest.raises(KeyError):
        type_size("no-such-level", "paper")
    with pytest.raises(KeyError):
        type_size("label", "no-such-preset")


def test_mm_figsize_matches_journal_widths():
    assert mm_figsize(89, 60) == (3.504, 2.362)
    w, h = mm_figsize(183, 132)
    assert w == pytest.approx(7.205, abs=1e-3)
    assert h == pytest.approx(5.197, abs=1e-3)
    assert mm_figsize(183)[1] > 0
    with pytest.raises(ValueError):
        mm_figsize(0)
    with pytest.raises(ValueError):
        mm_figsize(183, -1)


# --------------------------------------------------------------------------- #
# R3 卡片容器
# --------------------------------------------------------------------------- #
def test_panel_card_returns_patch_and_title():
    fig, axes = create_subplots(1, 1, figsize=(3, 2))
    ax = axes[0]
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 10)
    patch, title = panel_card(ax, 1, 1, 4, 3, title="Encoder")
    assert patch in ax.patches
    assert patch.get_facecolor()[:3] == to_rgb(PASTEL_SEMANTIC["data"])
    assert title is not None and title.get_text() == "Encoder"
    assert title.get_fontweight() == "bold"
    # 标题居中于卡片、贴着上边界内缩
    assert title.get_position()[0] == pytest.approx(3.0)
    assert title.get_position()[1] == pytest.approx(3.85)
    plt.close(fig)


def test_panel_card_dashed_and_defaults():
    fig, axes = create_subplots(1, 1, figsize=(3, 2))
    ax = axes[0]
    patch, title = panel_card(ax, 0, 0, 2, 2, style="dashed")
    assert patch.get_linestyle() == (0, (3, 2))
    assert title is None
    # 圆角默认取短边 10%
    assert patch.get_boxstyle().rounding_size == pytest.approx(0.2)
    plt.close(fig)


def test_panel_card_rejects_bad_input():
    fig, axes = create_subplots(1, 1, figsize=(3, 2))
    ax = axes[0]
    with pytest.raises(ValueError):
        panel_card(ax, 0, 0, 0, 2)
    with pytest.raises(ValueError):
        panel_card(ax, 0, 0, 2, 2, style="dotted")
    with pytest.raises(ValueError):
        panel_card(ax, 0, 0, 2, 2, title_pad_frac=0.9)
    plt.close(fig)


# --------------------------------------------------------------------------- #
# R4 面板标号：锚点锁定 + 标题避让
# --------------------------------------------------------------------------- #
def test_panel_label_defaults_to_left_top():
    reset_panel_anchor()
    fig, axes = create_subplots(1, 2, figsize=(4, 2))
    text = panel_label(axes[0], "a")
    assert text.get_text() == "a"
    assert text.get_fontweight() == "bold"
    assert panel_anchor(fig) == "left-top"
    plt.close(fig)


def test_panel_label_rejects_mixed_anchors():
    reset_panel_anchor()
    fig, axes = create_subplots(1, 2, figsize=(4, 2))
    panel_label(axes[0], "a", anchor="left-top")
    with pytest.raises(ValueError, match="锚点"):
        panel_label(axes[1], "b", anchor="bottom-center")
    plt.close(fig)


def test_panel_label_custom_coords_bypass_registry():
    reset_panel_anchor()
    fig, axes = create_subplots(1, 2, figsize=(4, 2))
    panel_label(axes[0], "a", anchor="bottom-center")
    text = panel_label(axes[1], "b", x=0.01, y=0.98)   # 深色图版用法
    assert panel_anchor(fig) == "bottom-center"
    assert text.get_position() == (0.01, 0.98)
    plt.close(fig)


def test_panel_label_bottom_center_clears_xlabel():
    reset_panel_anchor()
    fig, axes = create_subplots(1, 1, figsize=(3, 2))
    ax = axes[0]
    ax.set_xlabel("Fold")
    text = panel_label(ax, "c", anchor="bottom-center")
    assert text.get_position()[1] == pytest.approx(-0.32)
    plt.close(fig)


def test_panel_label_avoids_title_collision():
    reset_panel_anchor()
    fig, axes = create_subplots(1, 1, figsize=(4, 2))
    ax = axes[0]
    ax.set_title("Discrimination", loc="left")
    text = panel_label(ax, "b")
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    label_box = text.get_window_extent(renderer)
    title_box = ax.title.get_window_extent(renderer)
    assert label_box.x1 <= title_box.x0 + 1e-6   # 标号整体落在标题左侧
    plt.close(fig)


def test_add_panel_label_keeps_legacy_signature():
    reset_panel_anchor()
    fig, axes = create_subplots(1, 2, figsize=(4, 2))
    add_panel_label(axes[0], "a")
    assert axes[0].texts[0].get_text() == "a"
    add_panel_label(axes[1], "b", x=0.01, y=0.98, color="white")
    assert axes[1].texts[0].get_color() == "white"
    plt.close(fig)


# --------------------------------------------------------------------------- #
# R11 AST 化的导出识别
# --------------------------------------------------------------------------- #
def test_export_hints_reads_fstring_loop():
    src = (
        "import os\n"
        "OUT = 'figs'\n"
        "for ext, dpi in [('png', 600), ('pdf', 600)]:\n"
        "    fig.savefig(f'{OUT}/fig.{ext}', dpi=dpi or 600)\n"
    )
    hints = _export_hints(src)
    assert hints.formats == frozenset({"png", "pdf"})
    assert 600 in hints.dpi_values


def test_export_hints_reads_formats_kwarg():
    src = "finalize_figure(fig, 'out/fig', formats=['png', 'pdf', 'svg'], dpi=600)\n"
    hints = _export_hints(src)
    assert {"png", "pdf", "svg"} <= set(hints.formats)
    assert hints.dpi_values == (600,)


def test_vector_check_accepts_loop_export():
    src = (
        "import matplotlib.pyplot as plt\n"
        "fig, ax = plt.subplots()\n"
        "for ext in ('png', 'pdf', 'svg'):\n"
        "    fig.savefig(f'out/fig.{ext}', dpi=600)\n"
    )
    assert check_vector_exports(src, "python").level == "PASS"
    assert check_resolution(src, "python").level == "PASS"


def test_vector_check_still_fails_without_vector_export():
    src = "fig.savefig('out/fig.png', dpi=600)\n"
    finding = check_vector_exports(src, "python")
    assert finding.level == "FAIL"
    assert "SVG" in finding.message and "PDF" in finding.message


def test_export_hints_survive_broken_source():
    hints = _export_hints("def (:\n")
    assert hints.formats == frozenset()
    assert hints.dpi_values == ()


def test_paper_layer_exposed_in_all():
    for name in (
        "PASTEL_SEMANTIC",
        "PASTEL_FILLS",
        "TYPE_SCALE",
        "MATH_BASE_MIN_PT",
        "panel_card",
        "panel_label",
        "panel_anchor",
        "reset_panel_anchor",
        "mm_figsize",
        "type_size",
        "PANEL_ANCHORS",
    ):
        assert name in fig4sci.__all__, name
        assert hasattr(fig4sci, name), name


# --------------------------------------------------------------------------- #
# 自家 API 计入预检证据（R11 配套）
# --------------------------------------------------------------------------- #
def test_style_api_counts_as_font_and_editable_evidence():
    from fig4sci.validate import check_editable_text, check_font_family

    src = "from fig4sci import apply_publication_style\napply_publication_style('paper')\n"
    assert check_font_family(src, "python").level == "PASS"
    assert check_editable_text(src, "python").level == "PASS"


def test_mm_figsize_counts_as_final_width():
    from fig4sci.validate import check_dimensions

    src = "fig = plt.figure(figsize=mm_figsize(183, 128))\n"
    assert check_dimensions(src, "python").level == "PASS"
    narrow = "fig = plt.figure(figsize=mm_figsize(120, 90))\n"
    assert check_dimensions(narrow, "python").level == "WARN"


def test_dpi_resolved_through_loop_variable():
    from fig4sci.validate import check_resolution

    src = (
        "for suffix, dpi in (('png', 600), ('pdf', 600)):\n"
        "    fig.savefig(f'out/fig.{suffix}', dpi=dpi)\n"
    )
    assert check_resolution(src, "python").level == "PASS"


def test_panel_label_clamped_inside_canvas():
    """满宽顶带的 -0.06 偏移会把标号推出画布，必须夹回白边内。"""
    reset_panel_anchor()
    fig = plt.figure(figsize=(4, 3))
    ax = fig.add_axes([0.0, 0.5, 1.0, 0.5])   # 左右顶格
    ax.set_axis_off()
    text = panel_label(ax, "a")
    fig.canvas.draw()
    assert text.get_window_extent(fig.canvas.get_renderer()).x0 >= 0
    plt.close(fig)


# --------------------------------------------------------------------------- #
# R12 成图像素级验收（audit-figure）
# --------------------------------------------------------------------------- #
def _make_png(path, *, bg=(255, 255, 255), blocks=(), ink=0, margin=60, size=(900, 620)):
    """造一张可控成图：白底 + 若干色块 + 可选墨色像素，四边留白。"""
    from PIL import Image, ImageDraw

    im = Image.new("RGB", size, bg)
    draw = ImageDraw.Draw(im)
    for x0, y0, x1, y1, color in blocks:
        draw.rectangle([x0, y0, x1, y1], fill=color)
    if ink:
        for i in range(0, size[0] - 2 * margin, 7):
            draw.rectangle([margin + i, size[1] // 2, margin + i + 3, size[1] // 2 + 3],
                           fill=(ink, ink, ink))
    im.save(path)
    return path


def test_audit_figure_passes_on_pastel_cards(tmp_path):
    from fig4sci import PASTEL_SEMANTIC as C
    from fig4sci import audit_figure

    png = _make_png(
        tmp_path / "good.png",
        blocks=[
            (100, 80, 340, 300, C["data"]),
            (380, 80, 620, 300, C["encoder"]),
            (660, 80, 860, 300, C["fuse"]),
        ],
        ink=38,
        margin=70,
        size=(960, 640),
    )
    report = audit_figure(png, width_mm=183)
    assert report.counts["FAIL"] == 0
    assert report.ready()
    ids = {f.check_id: f for f in report.findings}
    assert ids["V-01"].level == "PASS"
    assert ids["V-04"].level == "PASS"
    assert ids["V-07"].level == "PASS"
    assert ids["V-10"].level == "MANUAL"      # 没给 PDF
    assert ids["V-11"].level == "MANUAL"


def test_audit_figure_flags_saturated_palette(tmp_path):
    from fig4sci import audit_figure

    png = _make_png(
        tmp_path / "loud.png",
        blocks=[
            (60, 60, 260, 260, (230, 20, 30)),      # 红
            (300, 60, 500, 260, (20, 210, 40)),     # 绿
            (540, 60, 740, 260, (20, 60, 230)),     # 蓝
            (60, 320, 260, 520, (240, 200, 20)),    # 黄
            (300, 320, 500, 520, (200, 20, 220)),   # 品红
        ],
        ink=0,
        margin=40,
        size=(880, 600),
    )
    report = audit_figure(png, width_mm=183)
    ids = {f.check_id: f for f in report.findings}
    assert ids["V-01"].level == "FAIL"          # 饱和度中位远超 0.35
    assert ids["V-02"].level == "WARN"          # 高饱和尾巴超 P90 上限（该项定为 WARN）
    assert not report.ready()


def test_audit_figure_flags_tight_and_black(tmp_path):
    from fig4sci import audit_figure

    png = _make_png(
        tmp_path / "tight.png",
        blocks=[(4, 4, 700, 500, (235, 225, 205))],   # 彩色铺满到边，不留白
        ink=0,
        margin=0,
        size=(720, 520),
    )
    report = audit_figure(png, width_mm=183)
    ids = {f.check_id: f for f in report.findings}
    assert ids["V-07"].level == "FAIL"          # 白边 < 2 mm
    assert ids["V-06"].level in ("PASS", "WARN")


def test_audit_figure_reports_black_ink_and_dpi(tmp_path):
    from fig4sci import audit_figure

    png = _make_png(tmp_path / "ink.png", blocks=[(200, 200, 400, 400, (0, 0, 0))],
                    ink=0, margin=60, size=(800, 600))
    report = audit_figure(png, width_mm=100)
    ids = {f.check_id: f for f in report.findings}
    assert ids["V-09"].level == "WARN"          # 纯黑面积过大（WARN 不拦交付）
    assert report.dpi > 0
    assert report.ready()                       # WARN 不阻断
    assert not report.ready(strict=True)        # strict 下 WARN 算未通过
    assert report.to_dict()["ready"] is True


def test_audit_figure_missing_file_raises(tmp_path):
    from fig4sci import audit_figure

    with pytest.raises(FileNotFoundError):
        audit_figure(tmp_path / "nope.png")


def test_cli_audit_figure_json(tmp_path, capsys):
    from fig4sci.cli import main

    png = _make_png(tmp_path / "cli.png", blocks=[(100, 100, 300, 300, (246, 235, 212))],
                    ink=40, margin=70, size=(900, 600))
    code = main(["audit-figure", str(png), "--width-mm", "183", "--json"])
    payload = json.loads(capsys.readouterr().out)
    assert payload["size"] == [900, 600]
    assert "findings" in payload
    assert code in (0, 1)


# --------------------------------------------------------------------------- #
# R5/R6/R9/R10 版式图元
# --------------------------------------------------------------------------- #
def _primitive_axes(w=6.0, h=4.0):
    apply_publication_style("paper")
    fig = plt.figure(figsize=(w, h))
    ax = fig.add_axes([0.05, 0.05, 0.90, 0.90])
    ax.set_axis_off()
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 60)
    return fig, ax


def test_tensor_block_geometry_and_order():
    from fig4sci import tensor_block

    fig, ax = _primitive_axes()
    faces = tensor_block(ax, 10, 20, 8, 10, n=3, depth_x=1.0, depth_y=0.8, dims="H × W × C")
    assert len(faces) == 3
    # 从后到前返回：末位是最前面那片，位于 (10, 20)
    front = faces[-1]
    assert front.get_x() == pytest.approx(10)
    assert front.get_y() == pytest.approx(20)
    assert faces[0].get_x() == pytest.approx(12)
    # 后画的片 zorder 更低，前面的片盖住后面的
    assert faces[-1].get_zorder() > faces[0].get_zorder()
    assert any("H × W × C" in t.get_text() for t in ax.texts)
    plt.close(fig)


def test_tensor_block_single_and_validation():
    from fig4sci import tensor_block

    fig, ax = _primitive_axes()
    assert len(tensor_block(ax, 0, 0, 5, 5, n=1)) == 1
    with pytest.raises(ValueError):
        tensor_block(ax, 0, 0, 5, 5, n=0)
    with pytest.raises(ValueError):
        tensor_block(ax, 0, 0, -1, 5)
    plt.close(fig)


def test_legend_box_layout_scales_with_axes_not_data():
    from fig4sci import legend_box

    fig, ax = _primitive_axes()
    patch, texts = legend_box(ax, [(r"$\oplus$", "element-wise add"), ("---", "95% CI")],
                              loc="lower right", width=0.4)
    assert len(texts) == 4
    height_before = patch.get_height()
    # 换 xlim 不应改变图例盒尺寸（尺寸按点值换算，不跟数据坐标）
    ax.set_xlim(0, 500)
    fig2, ax2 = _primitive_axes()
    patch2, _ = legend_box(ax2, [(r"$\oplus$", "element-wise add"), ("---", "95% CI")],
                           loc="lower right", width=0.4)
    assert patch2.get_height() == pytest.approx(height_before, rel=0.15)
    plt.close(fig)
    plt.close(fig2)


def test_legend_box_title_and_validation():
    from fig4sci import legend_box, symbol_table

    fig, ax = _primitive_axes()
    patch, texts = symbol_table(ax, [(r"$\times$", "rejected")], width=0.3)
    assert any(t.get_text() == "Symbols" for t in texts)

    with pytest.raises(ValueError):
        legend_box(ax, [])
    with pytest.raises(ValueError):
        legend_box(ax, [("a", "b")], cols=0)
    # 承载 axes 太矮时直接报错，而不是静默溢出压住相邻面板
    tiny = fig.add_axes([0.1, 0.1, 0.2, 0.02])
    with pytest.raises(ValueError, match="axes 高度"):
        legend_box(tiny, [("a", "b")] * 6, cols=1)
    plt.close(fig)


def test_stage_ruler_ticks_and_labels():
    from fig4sci import stage_ruler

    fig, ax = _primitive_axes()
    ruler = stage_ruler(ax, [(0, 40, "Pre"), (40, 100, "Model")], y=5)
    assert len(ruler["labels"]) == 2
    assert len(ruler["ticks"]) == 3          # 段首 + 两个段末
    assert ruler["labels"][0].get_position()[0] == pytest.approx(20)
    assert ruler["labels"][1].get_position()[0] == pytest.approx(70)
    with pytest.raises(ValueError):
        stage_ruler(ax, [])
    plt.close(fig)


def test_bus_arrow_label_clears_arc():
    from fig4sci import bus_arrow

    fig, ax = _primitive_axes()
    patch = bus_arrow(ax, (10, 40), (90, 40), rad=-0.2, label="shared")
    assert patch.get_linewidth() >= 1.2      # 母线必须明显粗于流程细箭头
    label = ax.texts[-1]
    apex = 40 + 0.2 * 80 * 0.5
    assert label.get_position()[1] > apex    # 标签在弧顶之上
    plt.close(fig)


def test_primitives_never_drop_below_five_points():
    """7 pt 基准下，任何图元的默认字号都不得跌破 5 pt（PDF 实测口径）。"""
    from fig4sci import bus_arrow, legend_box, stage_ruler, tensor_block

    fig, ax = _primitive_axes()
    tensor_block(ax, 10, 20, 8, 10, n=2, dims="H × W × C")
    stage_ruler(ax, [(0, 50, "Pre"), (50, 100, "Model")], y=4)
    bus_arrow(ax, (10, 50), (90, 50), label="shared")
    legend_box(ax, [("a", "b"), ("c", "d")], loc="upper left")
    sizes = [t.get_fontsize() for t in ax.texts]
    assert sizes and min(sizes) >= 5.0, sizes
    plt.close(fig)


# --------------------------------------------------------------------------- #
# R7 胶囊标签 / 语义注释，R8 缩放框
# --------------------------------------------------------------------------- #
def test_pill_badge_wraps_text_bbox():
    from fig4sci import PASTEL_SEMANTIC as C
    from fig4sci import pill_badge

    fig, ax = _primitive_axes()
    patch, label = pill_badge(ax, 50, 30, "supported", tone="ok")
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    text_bb = label.get_window_extent(renderer).transformed(ax.transData.inverted())
    box = patch.get_bbox()
    assert box.x0 <= text_bb.x0 and box.x1 >= text_bb.x1
    assert box.y0 <= text_bb.y0 and box.y1 >= text_bb.y1
    assert patch.get_edgecolor()[:3] == to_rgb(C["ok"])
    assert label.get_color() == C["ok"]
    plt.close(fig)


def test_pill_badge_grows_with_fontsize():
    from fig4sci import pill_badge

    fig, ax = _primitive_axes()
    small, _ = pill_badge(ax, 30, 30, "AUROC 0.93", tone="ours", fontsize=5)
    big, _ = pill_badge(ax, 70, 30, "AUROC 0.93", tone="ours", fontsize=9)
    assert big.get_bbox().width > small.get_bbox().width
    with pytest.raises(ValueError):
        pill_badge(ax, 50, 50, "x", tone="loud")
    plt.close(fig)


def test_ink_annotation_semantics_and_marker():
    from fig4sci import PASTEL_SEMANTIC as C
    from fig4sci import ink_annotation

    fig, ax = _primitive_axes()
    fail = ink_annotation(ax, (30, 40), "rejected", kind="fail", arrow_from=(10, 50))
    ok = ink_annotation(ax, (60, 40), "supported", kind="ok")
    assert fail["text"].get_color() == C["warn"]
    assert ok["text"].get_color() == C["ok"]
    assert fail["marker"] is not None and ok["marker"] is not None
    assert fail["arrow"] is not None and ok["arrow"] is None
    assert fail["text"].get_text() == "rejected"
    with pytest.raises(ValueError):
        ink_annotation(ax, (1, 1), "x", kind="maybe")
    plt.close(fig)


def test_zoom_callout_frames_and_connector():
    from fig4sci import zoom_callout

    fig, ax = _primitive_axes()
    parts = zoom_callout(ax, (5, 30, 10, 8), (60, 30, 12, 10))
    assert len(parts["frames"]) == 2
    start, end = parts["connector"]._posA_posB  # noqa: SLF001 —— matplotlib 未暴露只读接口
    assert start == pytest.approx((15, 34))      # 源框右边中点
    assert end == pytest.approx((60, 35))        # 目标框左边中点
    empty = zoom_callout(ax, (5, 10, 10, 8), (60, 10, 12, 10), frames=False)
    assert empty["frames"] == []
    with pytest.raises(ValueError):
        zoom_callout(ax, (0, 0, 0, 5), (10, 10, 5, 5))
    plt.close(fig)


def test_zoom_callout_picks_vertical_edge_when_stacked():
    from fig4sci import zoom_callout

    fig, ax = _primitive_axes()
    parts = zoom_callout(ax, (40, 10, 10, 8), (40, 40, 10, 8))
    start, end = parts["connector"]._posA_posB  # noqa: SLF001 —— matplotlib 未暴露只读接口
    assert start == pytest.approx((45, 18))      # 上边中点
    assert end == pytest.approx((45, 40))        # 下边中点
    plt.close(fig)


# --------------------------------------------------------------------------- #
# 验收器自身的两条守卫
# --------------------------------------------------------------------------- #
def test_rule_levels_come_from_thresholds(tmp_path, monkeypatch):
    """阈值必须单点定义：改 THRESHOLDS 就要改判定，不能在分支里硬编码。"""
    from fig4sci import audit_figure
    from fig4sci.audit_figure import THRESHOLDS

    png = _make_png(
        tmp_path / "single-source.png",
        blocks=[(100, 100, 400, 400, (246, 235, 212))],
        ink=40,
        margin=70,
        size=(900, 600),
    )
    base = {f.check_id: f for f in audit_figure(png, width_mm=183).findings}
    assert base["V-04"].level == "PASS"

    monkeypatch.setitem(THRESHOLDS["V-04"], "max", 0)
    monkeypatch.setitem(THRESHOLDS["V-04"], "level", "FAIL")
    strict = {f.check_id: f for f in audit_figure(png, width_mm=183).findings}
    assert strict["V-04"].level == "FAIL"           # 级别跟着阈值走
    assert "超过上限 0" in strict["V-04"].message    # 文案也跟着阈值走


def test_tight_bbox_export_passes_margin_rule(tmp_path):
    """finalize_figure 的 tight 裁剪留白必须满足 V-07（≥2 mm）。"""
    from fig4sci import audit_figure, create_subplots, finalize_figure

    apply_publication_style("paper")
    fig, axes = create_subplots(1, 1, figsize=mm_figsize(183, 100))
    axes[0].plot([0, 1, 2], [0, 1, 4])
    axes[0].set_ylabel("AUROC")
    axes[0].set_xlabel("Fold")
    out = finalize_figure(fig, tmp_path / "tight", formats=["png"], dpi=300,
                          bbox_inches="tight")
    report = audit_figure(out[0], width_mm=183)
    ids = {f.check_id: f for f in report.findings}
    assert ids["V-07"].level == "PASS", ids["V-07"].message


def test_mathtext_escape_rule_catches_tab_trap():
    """`"$g<\\tau$"` 里的 \\t 会变成制表符，渲染成 "g < au"——必须被预检抓住。"""
    from fig4sci.validate import check_mathtext_escapes

    bad = 'ax.text(1, 1, "defer if $g<\\tau$")\n'
    assert check_mathtext_escapes(bad, "python").level == "WARN"
    good = 'ax.text(1, 1, r"defer if $g<\\tau$")\n'
    assert check_mathtext_escapes(good, "python").level == "PASS"
    # 不含 $ 的普通路径不算 mathtext，不该被误报
    plain = 'path = "C:////temp////fig"\n'
    assert check_mathtext_escapes(plain, "python").level == "PASS"
