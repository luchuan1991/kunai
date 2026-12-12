"""fig4sci 基础回归测试：API 行为 + 示例注册 + 路径解析。

跑法：``pytest packages/fig4sci/tests -q``（或仓库根 ``pytest tests`` 汇总时一并执行）。
"""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")  # 必须在 pyplot 之前设置，CI 无显示环境

import matplotlib.pyplot as plt
import numpy as np
import pytest

import fig4sci
from fig4sci import (
    DEFAULT_COLORS,
    PALETTE,
    FigureStyle,
    annotate_bars,
    apply_publication_style,
    create_subplots,
    finalize_figure,
    make_grouped_bar,
    make_heatmap,
    make_scatter,
    make_sphere_illustration,
    make_trend,
)
from fig4sci.demos import catalog, list_demos, list_scripts, resolve_demo
from fig4sci.paths import output_root


def test_palette_and_defaults():
    assert PALETTE["blue_main"] == "#0F4D92"
    assert len(DEFAULT_COLORS) == 6
    assert all(c.startswith("#") for c in DEFAULT_COLORS)


def test_apply_publication_style_preset_and_override():
    applied = apply_publication_style("bars")
    assert applied.font_size == 24
    assert plt.rcParams["axes.spines.top"] is False

    applied = apply_publication_style(font_size=18, axes_linewidth=2)
    assert isinstance(applied, FigureStyle)
    assert plt.rcParams["font.size"] == 18

    with pytest.raises(KeyError):
        apply_publication_style("no-such-preset")


def test_create_subplots_is_flat():
    fig, axes = create_subplots(2, 3, figsize=(6, 3))
    assert axes.shape == (6,)
    assert axes[0].figure is fig
    plt.close(fig)


def test_grouped_bar_annotate_and_validation():
    fig, axes = create_subplots(1, 2, figsize=(6, 3))
    container = make_grouped_bar(
        axes[0], ["A", "B", "C"], [[1, 2, 3], [2, 1, 2]], ["X", "Y"], annotate=True
    )
    assert container is not None
    assert len(axes[0].patches) == 6
    annotate_bars(axes[0], container, fmt="{:.1f}")

    with pytest.raises(ValueError):
        make_grouped_bar(axes[1], ["A", "B"], [[1, 2, 3]], ["X"])
    plt.close(fig)


def test_trend_heatmap_scatter_sphere():
    fig, axes = create_subplots(1, 4, figsize=(12, 3))
    x = np.arange(5)
    mean = np.linspace(0.5, 0.9, 5)
    make_trend(axes[0], x, [mean, np.column_stack([mean, np.full(5, 0.03)])], ["A", "B"])
    make_heatmap(axes[1], np.random.default_rng(0).random((4, 4)), annotate=True)
    make_scatter(axes[2], x, mean, label="samples")
    make_sphere_illustration(axes[3], resolution=32)
    plt.close(fig)


def test_finalize_figure_multi_format(tmp_path):
    fig, axes = create_subplots(1, 1, figsize=(4, 3))
    axes[0].plot([0, 1, 2], [0, 1, 4])
    saved = finalize_figure(fig, tmp_path / "sub" / "fig1", formats=["png", "pdf"], dpi=120)
    assert [p.suffix for p in saved] == [".png", ".pdf"]
    assert all(p.exists() and p.stat().st_size > 0 for p in saved)

    # 无后缀时沿用显式后缀，未给 formats 则按后缀判定
    fig2, axes2 = create_subplots(1, 1, figsize=(3, 2))
    axes2[0].plot([0, 1], [0, 1])
    saved2 = finalize_figure(fig2, tmp_path / "fig2.svg", dpi=100)
    assert saved2[0].suffix == ".svg"

    with pytest.raises(ValueError):
        finalize_figure(plt.figure(), tmp_path / "bad", formats=["docx"])


def test_demo_registry():
    demos = list_demos()
    assert len(demos) >= 9
    assert all(d.startswith("figure_") for d in demos)

    resolved = resolve_demo("VIGIL")
    assert resolved.name == "figure_VIGIL"
    assert resolve_demo("figure_VIGIL") == resolved
    assert list_scripts(resolved)

    with pytest.raises(FileNotFoundError):
        resolve_demo("no-such-demo")

    table = catalog()
    assert "figure_ImmunoStruct" in table


def test_output_root_env_override(tmp_path, monkeypatch):
    monkeypatch.setenv("FIG4SCI_OUT_DIR", str(tmp_path / "out"))
    resolved = output_root(create=True)
    assert resolved == (tmp_path / "out").resolve()
    assert resolved.is_dir()


def test_version_exposed():
    assert fig4sci.__version__.count(".") >= 1


# --------------------------------------------------------------------------- #
# 收敛自 nature-figure 的能力（配色板 / 面板标号 / 森林图 / 自检）
# --------------------------------------------------------------------------- #
def test_palette_variants_and_is_dark():
    from fig4sci import (
        DEFAULT_COLORS_NMI_PASTEL,
        PALETTE_NATURE_CLINICAL,
        PALETTE_NMI_PASTEL,
        is_dark,
    )

    assert PALETTE_NMI_PASTEL["baseline_dark"] == "#484878"
    assert len(DEFAULT_COLORS_NMI_PASTEL) == 6
    assert PALETTE_NATURE_CLINICAL["week26"] == "#5B8FD6"

    assert is_dark("#B64342") is True
    assert is_dark("#FFD700") is False
    assert is_dark("#fff") is False  # 三位简写
    with pytest.raises(ValueError):
        is_dark("not-a-color")


def test_panel_label_and_dark_image_ax():
    from fig4sci import add_panel_label, style_dark_image_ax

    fig, axes = create_subplots(1, 2, figsize=(6, 3))
    add_panel_label(axes[0], "a")
    assert axes[0].texts and axes[0].texts[0].get_text() == "a"

    style_dark_image_ax(axes[1])
    assert axes[1].get_facecolor()[:3] == (0.0, 0.0, 0.0)
    assert not any(spine.get_visible() for spine in axes[1].spines.values())
    plt.close(fig)


def test_forest_plot_and_validation():
    from fig4sci import make_forest_plot

    fig, axes = create_subplots(1, 2, figsize=(10, 3))
    make_forest_plot(
        axes[0],
        ["Age >= 65", "Male", "CKD 3-4"],
        [1.82, 1.15, 2.40],
        [1.21, 0.86, 1.55],
        [2.74, 1.54, 3.72],
        ref=1.0,
        xlabel="HR (95% CI)",
        log_scale=True,
    )
    assert len(axes[0].get_yticklabels()) == 3

    with pytest.raises(ValueError):  # 长度不一致
        make_forest_plot(axes[1], ["A", "B"], [1.0], [0.8, 0.9], [1.2, 1.1])
    with pytest.raises(ValueError):  # 上下界传反
        make_forest_plot(axes[1], ["A"], [1.0], [1.5], [0.8])
    with pytest.raises(ValueError):  # 对数轴上非正值
        make_forest_plot(axes[1], ["A"], [0.0], [-1.0], [1.0], log_scale=True)
    plt.close(fig)


def test_grouped_bar_spread_returns_list():
    fig, axes = create_subplots(1, 1, figsize=(5, 3))
    bars = make_grouped_bar(
        axes[0],
        ["A", "B"],
        [[1.0, 2.0], [1.5, 1.8]],
        ["X", "Y"],
        series_spread=[[0.1, 0.2], [0.15, 0.1]],
        error_kw={"capsize": 4},
        annotate=True,
    )
    assert isinstance(bars, list) and len(bars) == 2
    assert len(axes[0].patches) == 4
    plt.close(fig)


def test_trend_accepts_runs_matrix():
    """(R, N) 重复运行矩阵应按行求均值并画阴影带。"""
    fig, axes = create_subplots(1, 1, figsize=(4, 3))
    x = np.arange(6)
    runs = np.vstack([np.linspace(0, 1, 6), np.linspace(0.1, 1.1, 6)])
    assert runs.shape == (2, 6)
    make_trend(axes[0], x, [runs], ["Model"])
    assert len(axes[0].collections) == 1  # fill_between 产生的 PolyCollection
    plt.close(fig)


def test_validate_source_flags_bad_script():
    from fig4sci import validate_source
    from fig4sci.validate import summarize

    bad = """
import matplotlib.pyplot as plt
plt.rcParams['svg.fonttype'] = 'path'
plt.rcParams['font.size'] = 3
fig.savefig('fig.png', dpi=60)
"""
    findings = {row.check_id: row for row in validate_source(bad, "python")}
    assert findings["EDITABLE-TEXT"].level == "FAIL"
    assert findings["FONT-SIZE"].level == "FAIL"
    assert findings["RASTER-DPI"].level == "FAIL"
    assert summarize(list(findings.values()))["ready"] is False


def test_audit_pdf_detects_small_text(tmp_path):
    from fig4sci import audit_pdf, finalize_figure

    fig, axes = create_subplots(1, 1, figsize=(3, 2))
    axes[0].text(0.5, 0.5, "tiny", fontsize=3)
    fig.savefig(tmp_path / "tiny.pdf", format="pdf")
    plt.close(fig)

    result = audit_pdf((tmp_path / "tiny.pdf").read_bytes(), minimum_pt=5.0)
    assert result["auditable"] is True
    assert result["below_minimum_count"] >= 1
    assert result["minimum_found_pt"] < 5.0

    # 正常字号应通过
    fig2, axes2 = create_subplots(1, 1, figsize=(3, 2))
    axes2[0].set_title("normal", fontsize=12)
    finalize_figure(fig2, tmp_path / "normal.pdf", dpi=100)
    ok = audit_pdf((tmp_path / "normal.pdf").read_bytes(), minimum_pt=5.0)
    assert ok["below_minimum_count"] == 0


def test_safety_helpers():
    from fig4sci import interp_monotone, label_y_above

    # 递减网格应被正确翻转，不会静默出错
    assert interp_monotone(1.5, [3, 2, 1], [30, 20, 10]) == pytest.approx(15.0)
    with pytest.raises(ValueError):
        interp_monotone(1.5, [1, 1, 2], [1, 2, 3])  # 含重复点

    y = label_y_above([1.0, 2.0], spread=[0.1, 0.2])
    assert y > 2.2


# --------------------------------------------------------------------------- #
# CLI 子命令
# --------------------------------------------------------------------------- #
def test_cli_check_and_arg_passthrough(tmp_path, capsys):
    """check 必须能跑通；紧跟子命令的 --xxx 选项不能被 argparse 吞掉。"""
    from fig4sci import cli

    assert cli.main(["check", "--self-test"]) == 0

    script = tmp_path / "plot_partial.py"
    script.write_text(
        "import matplotlib.pyplot as plt\n"
        "plt.rcParams['font.family'] = 'sans-serif'\n"
        "plt.rcParams['svg.fonttype'] = 'none'\n"
        "plt.rcParams['pdf.fonttype'] = 42\n"
        "plt.rcParams['font.size'] = 12\n"
        "fig.savefig('x.png', dpi=600)\n",
        encoding="utf-8",
    )
    # 只出了 PNG，矢量导出缺失 → 不应判为 ready（退出码 1 而不是 0）
    assert cli.main(["check", str(script)]) == 1
    assert "EXPORT-VECTOR" in capsys.readouterr().out

    assert cli.main(["list", "--nonsense"]) == 2  # 未知参数应被拒绝而不是静默忽略


def test_cli_audit_pdf(tmp_path):
    from fig4sci import cli

    fig, axes = create_subplots(1, 1, figsize=(3, 2))
    axes[0].set_title("title", fontsize=12)
    fig.savefig(tmp_path / "ok.pdf", format="pdf")
    plt.close(fig)
    assert cli.main(["audit-pdf", str(tmp_path / "ok.pdf"), "--min-pt", "5"]) == 0


def test_validate_r_log_guard():
    """R 源码里的 any(... <= 0) 守卫应被识别（fig4sci-rmd 的模板就靠它）。"""
    from fig4sci import validate_source

    source = (
        "if (log_scale) {\n"
        '  if (any(df[cols] <= 0)) stop("must be positive")\n'
        "}\n"
        "p <- p + scale_x_log10()\n"
    )
    findings = {row.check_id: row for row in validate_source(source, "r")}
    assert findings["LOG-GUARD"].level == "PASS"


def test_cli_template_demo(tmp_path):
    """五类模板之一走 CLI 出图：必须有图 + QA JSON，且 demo 标注落盘。"""
    from fig4sci import cli

    prefix = tmp_path / "volcano"
    assert cli.main(["template", "volcano", "--demo", "--output", str(prefix)]) == 0
    assert (tmp_path / "volcano.svg").is_file()
    assert (tmp_path / "volcano.pdf").is_file()
    qa = tmp_path / "volcano.qa.json"
    assert qa.is_file()
    assert "demo" in qa.read_text(encoding="utf-8").lower()


# --------------------------------------------------------------------------- #
# 技术路线图（roadmap）
# --------------------------------------------------------------------------- #
def test_cjk_font_selected():
    """中文字体检测必须从候选中选到已安装字体（本机有 Microsoft YaHei）。"""
    from fig4sci import setup_cjk_font

    chosen = setup_cjk_font()
    assert isinstance(chosen, str) and chosen
    # 至少字体族第一个应被写入 rcParams
    import matplotlib

    assert matplotlib.rcParams["font.family"] == ["sans-serif"]
    assert matplotlib.rcParams["font.sans-serif"][0] == chosen


def test_roadmap_demo_structure():
    """IMN 复刻图应含队列/三研究内容/融合/结局等节点与泳道。"""
    from fig4sci import imn_roadmap

    rm = imn_roadmap()
    assert len(rm.nodes) >= 20
    assert len(rm.edges) >= 15
    assert len(rm.bands) == 5
    ids = set(rm.nodes)
    assert {"q1", "q2", "fuse", "mtl", "diag"} <= ids
    # 所有箭头两端都必须已注册
    for e in rm.edges:
        assert e.source in ids and e.target in ids


def test_roadmap_spec_roundtrip(tmp_path):
    """to_spec / from_spec 往返后节点、边、泳道数量不变，JSON 可再读。"""
    import json

    from fig4sci import Roadmap, draw_roadmap

    rm = Roadmap(title="test", rows=3, cols=3)
    rm.add_band(0, 0, "first")
    rm.add_node("a", "A", 0, 0, kind="data")
    rm.add_node("b", "B", 1, 1, kind="process", face="#123456")
    rm.link("a", "b", "step")
    spec = rm.to_spec()

    rm2 = Roadmap.from_spec(spec)
    assert len(rm2.nodes) == 2 and len(rm2.edges) == 1 and len(rm2.bands) == 1
    assert rm2.nodes["b"].style.get("face") == "#123456"

    p = tmp_path / "spec.json"
    p.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
    out = draw_roadmap(p, tmp_path / "fig", formats=["png"], dpi=80)
    assert out and out[0].is_file()


def test_roadmap_bad_refs_raise():
    """箭头引用未注册节点、非法类型、越界位置都应抛 ValueError。"""
    import pytest

    from fig4sci import Roadmap

    rm = Roadmap(rows=3, cols=3)
    rm.add_node("a", "A", 0, 0)
    rm.link("a", "ghost")
    with pytest.raises(ValueError, match="未注册节点"):
        rm.draw()

    with pytest.raises(ValueError, match="类型"):
        rm.add_node("bad", "X", 0, 0, kind="nope")

    rm2 = Roadmap(rows=2, cols=2)
    rm2.add_node("oob", "X", 0, 1, colspan=5)
    with pytest.raises(ValueError, match="网格"):
        rm2.draw()


def test_cli_roadmap_demo(tmp_path):
    """CLI --demo imn 与 --spec 两条路径都要出图。"""
    import json

    from fig4sci import cli, imn_roadmap

    assert (
        cli.main(
            [
                "roadmap",
                "--demo",
                "imn",
                "--name",
                "rm_demo",
                "--out",
                str(tmp_path),
                "--formats",
                "png",
                "--dpi",
                "80",
            ]
        )
        == 0
    )
    assert (tmp_path / "rm_demo.png").is_file()

    p = tmp_path / "s.json"
    p.write_text(json.dumps(imn_roadmap().to_spec(), ensure_ascii=False), encoding="utf-8")
    assert (
        cli.main(
            [
                "roadmap",
                "--spec",
                str(p),
                "--name",
                "rm_spec",
                "--out",
                str(tmp_path),
                "--formats",
                "png",
                "--dpi",
                "80",
            ]
        )
        == 0
    )
    assert (tmp_path / "rm_spec.png").is_file()


# --------------------------------------------------------------------------- #
# 彩色分区 / 卡片看板（scheme）
# --------------------------------------------------------------------------- #
def test_scheme_board_saves(tmp_path):
    """内置卡片看板图应能出图，且不是空文件。"""
    from fig4sci import Scheme, imn_board

    s = imn_board()
    assert isinstance(s, Scheme)
    assert s.width > 800 and s.height > 500
    out = s.save(tmp_path / "board", formats=["png", "pdf"], dpi=80)
    assert len(out) == 2
    assert all(p.is_file() and p.stat().st_size > 4000 for p in out)


def test_scheme_primitives(tmp_path):
    """各图元（横幅/卡片/小图/图例/网络/占位图）都不应抛异常。"""
    from fig4sci import Scheme, mix

    assert mix("#FFFFFF", "#000000", 1.0).upper() == "#000000"
    s = Scheme(width=420, height=320, title="测试")
    s.banner(0, 0, 420, 38, "横幅", meta="指标")
    s.card(10, 48, 190, 92, title="卡片", badge="研究内容 1", body="正文要点\n第二行")
    s.box(10, 150, 90, 40, "小框", dashed=True)
    s.vbar(10, 200, 34, 100, "竖条")
    s.arrow((110, 170), (160, 170))
    s.chain([(110, 220), (150, 220), (150, 260)])
    s.net(180, 150, 110, 70, layers=(3, 4, 2))
    s.legend([("甲", "#C00000"), ("乙", "#4E79B5")], 200, 250, bg="#FFFFFF")
    for kind in ("tongue", "slide", "grid", "texture"):
        s.deco(kind, 300, 150, 60, 50, seed=2)
    for kind in ("area", "sigmoid", "bars", "heat", "blocks", "km"):
        s.spark(kind, 300, 220, 90, 60, accent="#4E79B5", seed=3)
    out = s.save(tmp_path / "prims", formats=["png"], dpi=70)
    assert out[0].is_file()


def test_cli_scheme_demo(tmp_path):
    from fig4sci import cli

    assert cli.main(["scheme", "--demo", "imn", "--out", str(tmp_path), "--dpi", "70"]) == 0
    assert (tmp_path / "imn_roadmap_board.png").is_file()


# --------------------------------------------------------------------------- #
# 玫瑰图族（rose.py）
# --------------------------------------------------------------------------- #
def test_rose_chart_sorts_and_scales():
    """降序玫瑰：扇区数正确、最长扇区落在 12 点、面积按 √值 收缩。"""
    from matplotlib.patches import Wedge

    from fig4sci import make_rose_chart

    cats = ["a", "b", "c", "d"]
    vals = [4.0, 1.0, 9.0, 2.0]
    fig, ax = plt.subplots(figsize=(6, 6))
    make_rose_chart(ax, cats, vals, sort=True, inner=0.0, dotted_ring=False)
    wedges = [p for p in ax.patches if isinstance(p, Wedge)]
    assert len(wedges) == 4
    # 排序后最大值 9 在最前，中心角 90°，外半径 1.0（inner=0 时线性到 1）
    first = wedges[0]
    assert first.theta1 < 90 < first.theta2
    assert first.r == pytest.approx(1.0)
    # 按 √值 收缩：4/9 的开方约 0.667，最小值 1/9 约 0.333
    assert wedges[1].r == pytest.approx((4.0 / 9.0) ** 0.5, rel=1e-6)
    assert wedges[3].r == pytest.approx((1.0 / 9.0) ** 0.5, rel=1e-6)
    plt.close(fig)


def test_rose_chart_keeps_order_when_unsorted():
    """保序玫瑰：不打乱传入顺序，第一片仍以 12 点为中。"""
    from matplotlib.patches import Wedge

    from fig4sci import make_rose_chart

    fig, ax = plt.subplots(figsize=(6, 6))
    make_rose_chart(ax, ["X", "Y"], [1.0, 5.0], sort=False, inner=0.0, dotted_ring=False)
    wedges = [p for p in ax.patches if isinstance(p, Wedge)]
    assert wedges[0].r == pytest.approx((1.0 / 5.0) ** 0.5)   # X=1 未被挪到后面
    assert wedges[1].r == pytest.approx(1.0)
    plt.close(fig)


def test_rose_chart_rejects_bad_input():
    from fig4sci import make_rose_chart

    fig, ax = plt.subplots(figsize=(4, 4))
    with pytest.raises(ValueError):
        make_rose_chart(ax, ["a", "b"], [1.0])          # 长度不一致
    with pytest.raises(ValueError):
        make_rose_chart(ax, ["a"], [float("nan")])      # NaN
    with pytest.raises(ValueError):
        make_rose_chart(ax, ["a"], [-1.0])              # 负值
    plt.close(fig)


def test_stacked_rose_is_linear_and_additive():
    """堆叠玫瑰必须线性：段厚正比于数值，顶点半径 = 累计值。"""
    from matplotlib.patches import Wedge

    from fig4sci import make_stacked_rose

    fig, ax = plt.subplots(figsize=(6, 6))
    make_stacked_rose(ax, ["m1", "m2"], [[2.0, 2.0], [1.0, 1.0]],
                      ["s1", "s2"], inner=0.0, dotted_ring=False, legend=False)
    wedges = [p for p in ax.patches if isinstance(p, Wedge)]
    assert len(wedges) == 4
    # 第一片花瓣：两段各占一半，累计顶点 1.0
    assert wedges[0].r == pytest.approx(0.5)
    assert wedges[1].r == pytest.approx(1.0)
    # 第二片花瓣合计 2，正好是最大合计的一半
    assert wedges[3].r == pytest.approx(0.5)
    plt.close(fig)


def test_bridge_rose_equal_angles_and_share_labels():
    """桥式玫瑰默认等角 36°，标签带 n 与占比。"""
    from matplotlib.patches import Wedge

    from fig4sci import make_bridge_rose

    fig, ax = plt.subplots(figsize=(8, 4))
    make_bridge_rose(ax, ["A", "B", "C", "D", "E"], [5.1, 4.3, 3.4, 2.6, 1.9])
    wedges = [p for p in ax.patches if isinstance(p, Wedge)]
    assert len(wedges) == 5
    sweeps = [w.theta2 - w.theta1 for w in wedges]
    assert all(s == pytest.approx(36.0) for s in sweeps)
    labels = " ".join(t.get_text() for t in ax.texts)
    assert "29.5%" in labels and "n=5.1" in labels
    plt.close(fig)


def test_flatten_rgb_strips_alpha(tmp_path):
    """导出的位图压平后应为 RGB，且分辨率保持不变。"""
    from PIL import Image

    from fig4sci import flatten_rgb

    target = tmp_path / "alpha.png"
    Image.new("RGBA", (40, 30), (255, 0, 0, 128)).save(target, dpi=(300, 300))
    assert Image.open(target).mode == "RGBA"

    flatten_rgb(target)

    with Image.open(target) as img:
        assert img.mode == "RGB"
        assert img.size == (40, 30)


def test_half_donut_encodes_by_angle():
    """半环饼图：半径恒定、角度正比于数值，标签保留原始精度与占比。"""
    from matplotlib.patches import Wedge

    from fig4sci import make_half_donut

    vals = [36717.39, 3749.67, 6117.77, 27981.49]
    fig, ax = plt.subplots(figsize=(7, 4))
    make_half_donut(ax, ["A", "B", "C", "D"], vals, inner=0.5)
    wedges = [p for p in ax.patches if isinstance(p, Wedge)]
    assert len(wedges) == 4
    # 半径恒定，只有角度在变
    assert all(w.r == pytest.approx(1.0) for w in wedges)
    assert all(w.width == pytest.approx(0.5) for w in wedges)
    sweeps = np.array([w.theta2 - w.theta1 for w in wedges])
    assert sweeps.sum() == pytest.approx(180.0 - 4 * 0.6, abs=0.01)   # 每段扣掉两侧白隙
    # 补回两侧白隙后应等于 180° 按占比分配的角度（A 占 49.24% → 88.63°）
    expected = 180.0 * np.array(vals) / np.sum(vals)
    assert sweeps + 0.6 == pytest.approx(expected, abs=0.05)
    assert sweeps[1] < sweeps[2] < sweeps[3] < sweeps[0]              # B < C < D < A
    labels = " ".join(t.get_text() for t in ax.texts)
    assert "36717.39" in labels        # 不能被 %g 截成 36717.4
    assert "49.2%" in labels
    plt.close(fig)


def test_donut_3d_layers_and_depth():
    """3D 甜甜圈：侧壁与顶面分层绘制，depth=0 时退化为一层。"""
    from matplotlib.patches import Ellipse, Polygon

    from fig4sci import make_donut_3d

    vals = [22, 16, 12, 8, 8, 8]
    fig, ax = plt.subplots(figsize=(7, 4))
    make_donut_3d(ax, list("ABCDEF"), vals)
    polys = [p for p in ax.patches if isinstance(p, Polygon)]
    ells = [p for p in ax.patches if isinstance(p, Ellipse)]
    assert len(polys) == 12        # 6 段侧壁 + 6 段顶面
    assert len(ells) == 2          # 孔 + 孔内白面
    # 侧壁必须压在顶面之下，否则会盖住扇区
    walls = [p for p in polys if p.get_zorder() == 2]
    tops = [p for p in polys if p.get_zorder() == 3]
    assert len(walls) == 6 and len(tops) == 6
    labels = " ".join(t.get_text() for t in ax.texts)
    assert "29.7%" in labels and "n=22" in labels
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(7, 4))
    make_donut_3d(ax, list("ABCDEF"), vals, depth=0.0)
    polys = [p for p in ax.patches if isinstance(p, Polygon)]
    assert len(polys) == 6         # 无侧壁
    plt.close(fig)


def test_pie_bubbles_area_scales_with_total():
    """比例气泡：半径按 √总量，面积才正比于总量。"""
    from matplotlib.patches import Wedge

    from fig4sci import make_pie_bubbles

    matrix = [[4, 50], [8, 50], [4, 50]]      # 合计 16 与 150
    fig, ax = plt.subplots(figsize=(6, 3))
    make_pie_bubbles(ax, ["t1", "t2"], matrix, ["A", "B", "C"], show_total=True)
    wedges = [p for p in ax.patches if isinstance(p, Wedge)]
    r1 = max(w.r for w in wedges if w.center[0] == 0)
    r2 = max(w.r for w in wedges if w.center[0] == 1)
    assert r2 / r1 == pytest.approx((150 / 16) ** 0.5, rel=1e-6)   # 不是 150/16
    assert any("n=16" in t.get_text() for t in ax.texts)
    plt.close(fig)


def test_proportion_bar_sums_to_100():
    """100% 堆叠柱：每根柱子堆到 100，比例与原始计数一致。"""
    from fig4sci import make_proportion_bar

    matrix = [[4, 9], [8, 6], [4, 6]]        # 合计 16 / 21
    fig, ax = plt.subplots(figsize=(6, 3))
    bars = make_proportion_bar(ax, ["t1", "t2"], matrix, ["A", "B", "C"])
    heights = [[patch.get_height() for patch in container] for container in bars]
    assert sum(h[0] for h in heights) == pytest.approx(100.0, abs=1e-6)
    assert sum(h[1] for h in heights) == pytest.approx(100.0, abs=1e-6)
    assert heights[0][0] == pytest.approx(25.0)      # 4/16
    assert heights[0][1] == pytest.approx(9 / 21 * 100)
    plt.close(fig)


def test_build_hierarchy_max_aggregate():
    """层级构建：隐式根取子树总量，max 聚合不让父环小于子环。"""
    from fig4sci import build_hierarchy

    edges = [("b", "a", 20), ("c", "b", 15), ("d", "c", 12), ("e", "d", 3),
             ("bb", "aa", 26), ("cc", "bb", 23)]
    nodes, roots, depth = build_hierarchy(edges)
    assert roots == ["a", "aa"]
    assert nodes["a"]["total"] == pytest.approx(20)      # max(0, 20)
    assert nodes["b"]["total"] == pytest.approx(20)      # max(20, 15)
    assert nodes["c"]["total"] == pytest.approx(15)      # max(15, 12)
    assert nodes["e"]["depth"] == 4
    assert depth == 5


def test_build_hierarchy_rejects_bad_input():
    from fig4sci import build_hierarchy

    with pytest.raises(ValueError):
        build_hierarchy([("a", "b", 1), ("b", "a", 1)])           # 成环
    with pytest.raises(ValueError):
        # 父节点重名 → 不知道该挂到哪个同名节点上
        build_hierarchy([("x", "dup", 1), ("y", "dup", 2),
                         ("dup", None, 1), ("dup", None, 2)])
    with pytest.raises(ValueError):
        build_hierarchy([("a", None, -1)])                        # 负值


def test_sunburst_rings_inherit_parent_arc():
    """旭日图：单子节点链上，各环角度等于根的角度；环半径逐层递增。"""
    from matplotlib.patches import Wedge

    from fig4sci import make_sunburst

    edges = [("b", "a", 20), ("c", "b", 15), ("d", "c", 12),
             ("bb", "aa", 26), ("cc", "bb", 23)]
    fig, ax = plt.subplots(figsize=(5, 5))
    make_sunburst(ax, edges)
    wedges = [p for p in ax.patches if isinstance(p, Wedge)]
    assert len(wedges) == 7                       # a↔b↔c↔d 四环 + aa↔bb↔cc 三环
    sweeps = sorted(round(w.theta2 - w.theta1, 1) for w in wedges)
    # 每个父节点只有一个子节点 → 整条链共用一个角度；两条链共 2 种角度
    assert len(set(sweeps)) == 2
    assert sweeps.count(max(sweeps)) == 3         # aa 链（26/46）
    assert sweeps.count(min(sweeps)) == 4         # a 链（20/46）
    assert max(sweeps) == pytest.approx(360 * 26 / 46, abs=0.6)
    plt.close(fig)


def test_hierarchy_allows_duplicate_labels():
    """同名的两个节点挂在不同父节点下，应按路径区分而不是报错。"""
    from fig4sci import build_hierarchy

    edges = [("Uncle Leo", "Grandpa", 9), ("Cousin Jenny", "Uncle Nike", 6),
             ("Cousin Jenny", "Uncle Nik2e", 8)]
    nodes, roots, _ = build_hierarchy(edges)
    jenny = [n for n in nodes.values() if n["id"] == "Cousin Jenny"]
    assert len(jenny) == 2
    assert {n["parent"] for n in jenny} == {"Uncle Nike", "Uncle Nik2e"}
    assert "Cousin Jenny#2" in nodes


def test_sunburst_hides_labels_that_do_not_fit():
    """放不下的标签不画，保证不出现压字。"""
    from fig4sci import make_sunburst

    edges = [("A", "root", 50), ("a very long label name", "root", 1)]
    fig = plt.figure(figsize=(4, 4))
    ax = fig.add_axes((0, 0, 1, 1))
    make_sunburst(ax, edges, fontsize=8)
    labels = {t.get_text() for t in ax.texts}
    assert "A" in labels
    assert "a very long label name" not in labels     # 只占 7°，字放不下
    plt.close(fig)


def test_pie_bubbles_equal_radius():
    """scale="equal" 时半径恒定，退化为一组并排饼图（只比占比）。"""
    from matplotlib.patches import Wedge

    from fig4sci import make_pie_bubbles

    matrix = [[4, 50], [8, 50], [4, 50]]
    fig, ax = plt.subplots(figsize=(6, 3))
    make_pie_bubbles(ax, ["t1", "t2"], matrix, ["A", "B", "C"],
                     scale="equal", max_radius=0.4)
    radii = {round(w.r, 6) for w in ax.patches if isinstance(w, Wedge)}
    assert radii == {0.4}
    plt.close(fig)


def test_scatter_pie_one_pie_per_point():
    """坐标饼图：每点一个饼，扇区数 = 点数 × 构成项数。"""
    from matplotlib.patches import Wedge

    from fig4sci import make_scatter_pie

    fig, ax = plt.subplots(figsize=(5, 3))
    ax.set_xlim(0, 5)
    ax.set_ylim(0, 100)
    make_scatter_pie(ax, [1, 2, 3], [10, 50, 90], [[3, 1, 2], [1, 1, 2]], ["p", "q"])
    assert len([p for p in ax.patches if isinstance(p, Wedge)]) == 6
    with pytest.raises(ValueError):
        make_scatter_pie(ax, [1, 2, 3], [10, 50, 90], [[1, 2], [1, 2]], ["p", "q"])
    with pytest.raises(ValueError):
        make_scatter_pie(ax, [1], [10], [[0], [0]], ["p", "q"])
    plt.close(fig)


def test_exploded_pie_and_rank_bar():
    """分裂饼：扇区数 + 侧壁数；排序条形：降序且强调项被换色。"""
    from matplotlib.patches import Polygon, Wedge

    from fig4sci import make_exploded_pie, make_rank_bar

    fig, ax = plt.subplots(figsize=(4, 4))
    make_exploded_pie(ax, list("ABCDEF"), [22, 16, 12, 8, 8, 8], depth=0.05)
    assert len([p for p in ax.patches if isinstance(p, Wedge)]) == 6
    assert len([p for p in ax.patches if isinstance(p, Polygon)]) == 6     # 外弧侧壁
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(4, 3))
    bars = make_rank_bar(ax, list("ABCD"), [5, 20, 12, 20], highlight=[2, 3],
                         highlight_color="#BAB0AC")
    widths = [b.get_width() for b in bars]
    assert widths == sorted(widths, reverse=True)          # 降序
    assert widths[0] == pytest.approx(20)
    plt.close(fig)


def test_pie_3d_sort_and_layers():
    """3D 饼：每片一层顶面 + 一层侧壁；sort=True 时最大扇区从 12 点开始。"""
    from matplotlib.patches import Polygon

    from fig4sci import make_pie_3d

    fig = plt.figure(figsize=(5, 3))
    ax = fig.add_axes((0, 0, 1, 1))
    make_pie_3d(ax, ["A", "B", "C"], [1998, 2356, 2018], sort=True)
    polys = [p for p in ax.patches if isinstance(p, Polygon)]
    assert len(polys) == 6                      # 3 顶面 + 3 侧壁
    tops = [p for p in polys if p.get_zorder() == 3]
    walls = [p for p in polys if p.get_zorder() == 2]
    assert len(tops) == 3 and len(walls) == 3
    # 排序后 A(2356) 在最前，其顶面应覆盖 12 点方向（y 最大值接近 squash 且 x≈0）
    xs = tops[0].get_xy()[:, 0]
    ys = tops[0].get_xy()[:, 1]
    assert xs.max() > 0.4 and ys.max() > 0.4
    assert any("37.0%" in t.get_text() for t in ax.texts)
    plt.close(fig)


def test_double_donut_grid_layers():
    """双层圆环：每格一片内圈饼扇区 + 一片外圈环扇区。"""
    from matplotlib.patches import Wedge

    from fig4sci import make_double_donut_grid

    fig = plt.figure(figsize=(6, 4))
    ax = fig.add_axes((0, 0, 1, 1))
    make_double_donut_grid(ax, ["g1", "g2"], [10, 20],
                           [[0.7, 0.4], [0.3, 0.6]], ["p", "q"],
                           [[0.2, 0.5], [0.8, 0.5]], ["L", "N"], ncols=2)
    wedges = [p for p in ax.patches if isinstance(p, Wedge)]
    assert len(wedges) == 8          # 2 组 × (2 内圈 + 2 外圈)
    inner = [w for w in wedges if w.width is None]       # 实心饼：width=None，从圆心铺满
    outer = [w for w in wedges if w.width is not None]   # 环：只占外侧一圈
    assert len(inner) == 4 and len(outer) == 4
    with pytest.raises(ValueError):
        make_double_donut_grid(ax, ["g1", "g2"], [1, 2], [[1.0]], ["p"],
                               [[0.5, 0.5], [0.5, 0.5]], ["L", "N"])
    plt.close(fig)


def test_moon_matrix_angles_and_clamp():
    """月亮饼：黑扇区角度 = 值/满月值，超过满月按满月封顶。"""
    from matplotlib.patches import Wedge

    from fig4sci import make_moon_matrix

    fig = plt.figure(figsize=(5, 4))
    ax = fig.add_axes((0, 0, 1, 1))
    make_moon_matrix(ax, ["r1", "r2"], ["c1", "c2", "c3"],
                     [[5, 2, 0], [7, 1, 4]], full=5, legend=False)
    wedges = [p for p in ax.patches if isinstance(p, Wedge)]
    assert len(wedges) == 5                      # 0 的那格不画扇区
    sweeps = sorted(round(w.theta2 - w.theta1, 3) for w in wedges)
    # 1/5=20%→72°，2/5=40%→144°，4/5=80%→288°，5/5 与超限的 7 都封顶到 360°
    assert sweeps == [72.0, 144.0, 288.0, 360.0, 360.0]
    with pytest.raises(ValueError):
        make_moon_matrix(ax, ["r1"], ["c1", "c2"], [[1, 2], [3, 4]])   # 2×2 对不上 1 行
    plt.close(fig)


def test_parent_child_hub_single():
    """两组子母图：父级饼只画一份（两个扇区），子级条形成对出现在左右。"""
    from matplotlib.patches import Wedge

    from fig4sci import make_parent_child

    fig = plt.figure(figsize=(7, 4))
    ax = fig.add_axes((0, 0, 1, 1))
    make_parent_child(ax, [("A", 70), ("B", 105)],
                      {"A": [("A1", 16), ("A2", 12), ("A3", 42)],
                       "B": [("B1", 15), ("B2", 25), ("B3", 65)]})   # 各自求和等于父级
    wedges = [p for p in ax.patches if isinstance(p, Wedge)]
    assert len(wedges) == 2                       # 父级只画一份，不重复
    assert sum(w.theta2 - w.theta1 for w in wedges) == pytest.approx(360.0)
    labels = " ".join(t.get_text() for t in ax.texts)
    assert "22.9%" in labels                      # 16/70
    assert "23.8%" in labels                      # 25/105
    with pytest.raises(ValueError):
        make_parent_child(ax, [("A", 1), ("B", 1), ("C", 1)], {"A": [("a", 1)]})
    with pytest.raises(ValueError):
        make_parent_child(ax, [("A", 1)], {"B": [("b", 1)]})
    plt.close(fig)
