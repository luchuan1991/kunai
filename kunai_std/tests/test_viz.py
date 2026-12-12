"""富集分析（ORA/GSEA）与出版图表的测试。

数值校验用可手算的小例子，不靠"跑通即通过"：
- ORA：M=10, K=5, n=4, k=3 → P = (C(5,3)C(5,1)+C(5,4)C(5,0))/C(10,4) = 55/210
- GSEA：把某个基因集搬到排序顶端，NES 必须显著为正；随机集 p 必须大
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd

import kunai_std as ks

ROOT = Path(__file__).resolve().parents[2]


# ---------------------------------------------------------------------------
# 富集
# ---------------------------------------------------------------------------
def test_ora_matches_hand_calculation():
    universe = [f"G{i}" for i in range(10)]
    sets = {"手工通路": universe[:5]}
    query = universe[:3] + ["G7"]          # 交集 3，输入 4（G7 在背景内）
    df = ks.omics.ora(query, sets, universe=universe, min_size=1)
    expect = (math.comb(5, 3) * math.comb(5, 1) + math.comb(5, 4)) / math.comb(10, 4)
    assert abs(df.iloc[0]["p"] - expect) < 1e-12
    assert abs(df.iloc[0]["fold"] - (3 / 4) / (5 / 10)) < 1e-9
    assert df.iloc[0]["overlap"] == 3


def test_ora_builtin_library():
    libs = ks.omics.libraries()
    assert set(["kegg", "go_bp", "hallmark"]).issubset(set(libs["library"]))
    assert int(libs.loc[libs.library == "kegg", "sets"].iloc[0]) > 200

    kegg = ks.omics.load_gene_sets("kegg")
    universe = sorted({g for v in kegg.values() for g in v})
    rng = np.random.default_rng(0)
    planted = kegg["Arginine biosynthesis"][:20]
    query = sorted(set(rng.choice(universe, 250, replace=False)) | set(planted))
    df = ks.omics.ora(query, kegg, universe=universe, min_size=10)
    assert not df.empty
    assert df["p"].iloc[0] <= df["p"].iloc[-1]
    assert (df["fdr"] >= df["p"] - 1e-12).all()
    assert df.iloc[0]["term"] == "Arginine biosynthesis"


def test_gmt_roundtrip():
    import tempfile

    sets = {"通路A": ["TP53", "EGFR", "MYC"], "通路B": ["CD8A", "CD4"]}
    tmp = Path(tempfile.mkdtemp(prefix="kunai_gmt_"))
    p = ks.omics.write_gmt(sets, tmp / "my.gmt")
    back = ks.omics.read_gmt(p)
    assert back["通路A"] == ["TP53", "EGFR", "MYC"]
    assert ks.omics.ora(["TP53", "EGFR"], p, universe=["TP53", "EGFR", "MYC", "CD4"],
                        min_size=1).iloc[0]["overlap"] == 2


def test_gsea_recovers_planted_set():
    rng = np.random.default_rng(1)
    n = 600
    genes = [f"GENE{i}" for i in range(n)]
    vals = np.linspace(3, -3, n)
    planted = genes[:25]                     # 顶端 25 个
    sets = {"植入通路": planted,
            "随机通路": list(rng.choice(genes[30:], 25, replace=False))}
    ranks = pd.Series(vals, index=genes)
    df = ks.omics.gsea_preranked(ranks, sets, n_perm=300, min_size=10)

    hit = df[df.term == "植入通路"].iloc[0]
    assert hit["NES"] > 2.0
    assert hit["p"] < 0.05
    assert hit["direction"] == "激活"
    other = df[df.term == "随机通路"].iloc[0]
    assert other["p"] > hit["p"]


def test_gsea_rejects_oversized_library():
    rng = np.random.default_rng(2)
    ranks = pd.Series(rng.normal(size=400), index=[f"G{i}" for i in range(400)])
    big = {f"set{i}": [f"G{j}" for j in rng.choice(400, 20, replace=False)]
           for i in range(900)}
    try:
        ks.omics.enrichment("gsea", ranks=ranks, gene_sets=big, n_perm=10)
    except ValueError as exc:
        assert "十几分钟" in str(exc) or "500 条" in str(exc)
    else:
        raise AssertionError("900 条通路应被拦下（避免跑几十分钟）")


def test_enrichment_pipeline_writes_outputs():
    kegg = ks.omics.load_gene_sets("kegg")
    universe = sorted({g for v in kegg.values() for g in v})
    rng = np.random.default_rng(3)
    query = sorted(set(rng.choice(universe, 200, replace=False))
                   | set(kegg["Arginine biosynthesis"][:15]))
    res = ks.omics.enrichment("ora", genes=query, gene_sets="kegg", universe=universe)
    assert res.metrics["n_significant"] >= 1
    assert not res.tables["enrichment"].empty
    assert len(res.figures) == 2
    assert all(Path(f).exists() and Path(f).stat().st_size > 1000 for f in res.figures)


# ---------------------------------------------------------------------------
# 出版图表
# ---------------------------------------------------------------------------
def _close(fig):
    import matplotlib.pyplot as plt

    plt.close(fig)


def test_sankey_multicolumn():
    flows = [("筛查", "纳入", 356), ("筛查", "排除", 56),
             ("纳入", "训练", 249), ("纳入", "验证", 107)]
    fig = ks.viz.sankey(flows)
    # 三列：每列节点一个矩形 → 至少 5 个节点（筛查/排除/纳入/训练/验证）
    assert len(fig.axes) == 1
    assert len(fig.axes[0].patches) >= 5
    _close(fig)


def test_clustered_heatmap_axes():
    rng = np.random.default_rng(0)
    mat = pd.DataFrame(rng.normal(size=(12, 8)),
                       index=[f"G{i}" for i in range(12)],
                       columns=[f"S{i}" for i in range(8)])
    fig = ks.viz.clustered_heatmap(mat)
    # 热图 + 上树 + 左树 + 色条
    assert len(fig.axes) == 4
    _close(fig)


def test_raincloud_and_waterfall():
    rng = np.random.default_rng(1)
    df = pd.DataFrame({"v": np.r_[rng.normal(10, 2, 40), rng.normal(13, 2, 40)],
                       "g": ["A"] * 40 + ["B"] * 40})
    f1 = ks.viz.raincloud(df, "v", "g")
    assert len(f1.axes[0].collections) >= 3      # 两组散点 + 至少一个填充
    _close(f1)

    f2 = ks.viz.waterfall([3, -1, 5, -2], labels=list("abcd"), cumulative=True)
    assert len(f2.axes) == 2                      # 主图 + 累积值副轴
    _close(f2)


def test_network_degree_sizing():
    edges = [("A", "B", 1.0), ("A", "C", 0.5), ("B", "C", 0.2), ("C", "D", 0.9)]
    fig = ks.viz.network(edges)
    sc = fig.axes[0].collections[0]
    sizes = sc.get_sizes()
    assert sizes.size == 4
    assert sizes.max() > sizes.min()               # 度数不同 → 大小不同
    _close(fig)


def test_km_with_risk_table():
    rng = np.random.default_rng(2)
    t = np.r_[rng.exponential(10, 60), rng.exponential(18, 60)]
    c = rng.exponential(20, 120)
    df = pd.DataFrame({"time": np.minimum(t, c), "event": (t <= c).astype(int),
                       "grp": ["A"] * 60 + ["B"] * 60})
    fig = ks.viz.km_with_risk_table(df, "time", "event", "grp")
    assert len(fig.axes) == 2
    # 风险人数表里应有 2 行 × (n_ticks) 个数字
    texts = [t.get_text() for t in fig.axes[1].texts]
    assert "120" not in texts[:1]                  # 组名是 A/B，不是数字
    assert sum(1 for x in texts if x.isdigit()) >= 8
    _close(fig)


def test_panel_grid_callable_and_figure():
    import tempfile

    import matplotlib.pyplot as plt

    tmp = Path(tempfile.mkdtemp(prefix="kunai_fig_"))

    pg = ks.viz.panel_grid([
        lambda ax: ax.plot([0, 1, 2], [0, 1, 4]),
        lambda ax: ax.bar([0, 1], [3, 1]),
    ], ncol=2, figsize=(8, 3.4))
    assert len(pg.axes) == 2
    paths = ks.viz.save(pg, tmp / "fig1.png", formats=("png", "pdf", "tiff"))
    assert set(paths) == {"png", "pdf", "tiff"}
    assert all(p.exists() and p.stat().st_size > 500 for p in paths.values())
    _close(pg)

    src = plt.figure()
    src.add_subplot(111).plot([1, 2, 3])
    pg2 = ks.viz.panel_grid([src], ncol=1, figsize=(4, 3))
    assert len(pg2.axes) == 1
    _close(pg2)
    _close(src)


# ---------------------------------------------------------------------------
# 复合柱饼图：数值可手算，护栏必须真拦
# ---------------------------------------------------------------------------
def test_bar_pie_totals_swap_and_guards():
    import pytest

    from kunai_std.viz.shapes import bar_pie

    df = pd.DataFrame({"年龄段": ["<20", "20-40", ">40"],
                       "甲": [1, 2, 3], "乙": [4, 5, 6]})
    # 合计 = 1+2+3+4+5+6 = 21；互换横纵轴后总数不能变（同一份数据换个读法）
    for swap in (False, True):
        res = bar_pie(df, "年龄段", ["甲", "乙"], swap=swap)
        assert "合计 21" in "".join(res.text)
        assert res.figures and all(Path(p).stat().st_size > 500 for p in res.figures)

    # 汇总方式只认三档：写错必须报错，不能静默退回 sum
    with pytest.raises(ValueError, match="未知汇总方式"):
        bar_pie(df, "年龄段", ["甲", "乙"], agg="avg")
    # 扇区/饼数上限：超过 7 列或 8 个类目，饼径会小到读不出字
    with pytest.raises(ValueError, match="最多 7 个系列"):
        bar_pie(df, "年龄段", [f"c{i}" for i in range(8)])
    wide = pd.DataFrame({"k": [f"L{i}" for i in range(9)],
                         "a": range(9), "b": range(9)})
    with pytest.raises(ValueError, match="最多 8 个类目"):
        bar_pie(wide, "k", ["a", "b"])


# ---------------------------------------------------------------------------
# 截断百分比堆积：截断开关与护栏
# ---------------------------------------------------------------------------
def test_bar_pct_cut_break_switch_and_guards():
    import pytest

    from kunai_std.viz.shapes import bar_pct_cut

    # 一个大块（I=80）+ 三个小块：各分组归一化后 I 占 80%，必须触发截断
    df = pd.DataFrame({
        "var": ["I", "A", "B", "C"],
        "g1": [800, 100, 60, 40],
        "g2": [1600, 200, 120, 80],
    })
    res = bar_pct_cut(df, "var", ["g1", "g2"])
    note = "".join(res.text)
    assert "2 组 × 4 个变量" in note and "处截断" in note
    assert res.figures and all(Path(p).stat().st_size > 500 for p in res.figures)

    # cut_low=-1 显式关掉截断：同一份数据应回落到完整 0–100 轴
    flat = bar_pct_cut(df, "var", ["g1", "g2"], cut_low=-1)
    assert "按设置未截断" in "".join(flat.text)

    # 最大块只有 34%（<45%）：自动模式不截断，画普通百分比堆积
    even = pd.DataFrame({"var": list("ABC"), "g1": [1, 1, 1], "g2": [2, 2, 2]})
    assert "无需截断" in "".join(bar_pct_cut(even, "var", ["g1", "g2"]).text)

    with pytest.raises(ValueError, match="至少要 2 个分组列"):
        bar_pct_cut(df, "var", ["g1"])
    with pytest.raises(ValueError, match="超过 20 个"):
        bar_pct_cut(pd.DataFrame({"var": [f"v{i}" for i in range(21)],
                                  "g1": range(21), "g2": range(21)}),
                    "var", ["g1", "g2"])
    with pytest.raises(ValueError, match="没有可用数值"):
        bar_pct_cut(pd.DataFrame({"var": ["x", "y"], "g1": ["a", "b"], "g2": [1, 2]}),
                    "var", ["g1", "g2"])


def test_bar_pct_order_and_ramp_switch():
    from kunai_std.viz.shapes import bar_pct

    df = pd.DataFrame({
        "cell": ["A", "B", "C"],
        "s1": [1, 2, 7],
        "s2": [1, 2, 7],
    })
    # 默认按表内行序（与平台截图一致），色板为分类多色
    note = "".join(bar_pct(df, "cell", ["s1", "s2"]).text)
    assert "按表内行序" in note

    # 排序开关：big_top=False 即「从下往上降序」——合计最大的落在底部
    note2 = "".join(bar_pct(df, "cell", ["s1", "s2"], sort_share=True,
                            big_top=False).text)
    assert "大的在底部" in note2
    note3 = "".join(bar_pct(df, "cell", ["s1", "s2"], sort_share=True,
                            big_top=True).text)
    assert "大的在顶部" in note3


def test_river_origami_smoothing_and_switch():
    import pytest

    from kunai_std.viz.shapes import _smooth_shares, river_origami

    vals = np.array([[30.0, 60.0, 10.0], [50.0, 20.0, 40.0], [20.0, 20.0, 50.0]])
    sm = _smooth_shares(vals, np.arange(3.0), np.linspace(0, 2, 41))
    assert sm.shape == (3, 41)
    assert sm.min() >= 0.0                        # 插值不得插出负占比
    assert np.allclose(sm.sum(axis=0), 100.0)     # 每一列仍是 100%

    df = pd.DataFrame({"v": ["a", "b", "c"], "s1": [1, 2, 7], "s2": [2, 4, 4],
                       "s3": [3, 3, 4]})
    res = river_origami(df, "v", ["s1", "s2", "s3"])
    note = "".join(res.text)
    assert "3 组 × 3 个变量" in note and "极坐标环" in note
    assert res.figures and all(Path(p).stat().st_size > 500 for p in res.figures)

    # 关掉极坐标只留直角版，图注不该再提环
    plain = "".join(river_origami(df, "v", ["s1", "s2", "s3"], polar=False).text)
    assert "极坐标环" not in plain

    with pytest.raises(ValueError, match="至少要 2 个分组列"):
        river_origami(df, "v", ["s1"])


def test_bar_count_stack_totals_match_hand_sum():
    from kunai_std.viz.shapes import bar_count_stack

    # 两组、每组三个变量：合计 6 与 60，全表 66
    df = pd.DataFrame({"v": ["A", "B", "C"],
                       "g1": [1, 2, 3], "g2": [10, 20, 30]})
    note = "".join(bar_count_stack(df, "v", ["g1", "g2"]).text)
    assert "绝对计数" in note
    assert "合计 6–60" in note            # 最小柱 6、最大柱 60
    assert "合计 66" in note              # 全表 66

    # 关掉标注不影响出图，图注不再提"低于 x% 不标字"
    res = bar_count_stack(df, "v", ["g1", "g2"], show_pct=False, show_total=False)
    assert "不标字" not in "".join(res.text)
    assert res.figures and all(Path(p).stat().st_size > 500 for p in res.figures)


def test_matrix_stack_normalisation_and_guards():
    import pytest

    from kunai_std.viz.shapes import matrix_stack

    df = pd.DataFrame({
        "g1": ["WD", "WD", "WD", "Rev", "Rev", "Rev"],
        "g2": ["3mo", "4mo", "6mo"] * 2,
        "m1": [1.0, 2.0, 3.0, 3.0, 2.0, 1.0],       # 3mo: WD 25% / Rev 75%
        "m2": [1.0, 1.0, 1.0, 1.0, 1.0, 1.0],       # 全等 → 每根柱 50/50
    })
    res = matrix_stack(df, "g1", "g2", ["m1", "m2"])
    note = "".join(res.text)
    assert "2 个指标 × 3 个时间点" in note and "柱高不代表绝对量" in note
    assert res.figures and all(Path(p).stat().st_size > 500 for p in res.figures)

    # 正负混在同一根柱里：占比无从谈起，必须报错
    bad = df.copy()
    bad.loc[3, "m1"] = -3.0
    with pytest.raises(ValueError, match="正负值混在一起"):
        matrix_stack(bad, "g1", "g2", ["m1"])

    # 堆叠项超过 4 个水平：色板与图例都分不清
    wide = pd.DataFrame({"g1": list("abcdef"), "g2": list("123456"), "m": range(6)})
    with pytest.raises(ValueError, match="堆叠项应有 2–4 个水平"):
        matrix_stack(wide, "g1", "g2", ["m"])


def test_facet_stack_line_guards_and_note():
    import pytest

    from kunai_std.viz.shapes import facet_stack_line

    grid = [(s_, t_) for s_ in "ABC" for t_ in ["3", "4", "6"]]   # 系列 × 时间全组合
    df = pd.DataFrame(grid, columns=["s", "t"])
    df["p"] = "P1"
    df["v"] = [0.5, 0.4, 0.6, 0.25, 0.3, 0.2, 0.25, 0.3, 0.2]
    res = facet_stack_line(df, "s", "t", "p", "v")
    note = "".join(res.text)
    assert "1 个面板" in note
    assert "B/C 叠成平滑色带" in note and "A 单独画折线" in note
    assert res.figures and all(Path(p).stat().st_size > 500 for p in res.figures)

    with pytest.raises(ValueError, match="不在"):
        facet_stack_line(df, "s", "t", "p", "v", line="Z")
    with pytest.raises(ValueError, match="只有 1 个时间点"):
        facet_stack_line(df[df["t"] == "3"], "s", "t", "p", "v")


def test_pie_collection_guards_and_note():
    import pytest

    from kunai_std.viz.shapes import pie_collection

    df = pd.DataFrame({"name": ["brain", "heart", "lungs"],
                       "Restored": [98, 131, 199],
                       "Not Restored": [30, 59, 103]})
    res = pie_collection(df, "name", ["Restored", "Not Restored"])
    note = "".join(res.text)
    assert "3 个类别 × 2 个构成项" in note and "饼的大小不表示样本量" in note
    assert res.figures and all(Path(p).stat().st_size > 500 for p in res.figures)

    with pytest.raises(ValueError, match="至少要 2 个构成项"):
        pie_collection(df, "name", ["Restored"])
    with pytest.raises(ValueError, match="最多 4 个"):
        pie_collection(df, "name", ["Restored", "Not Restored", "Restored", "Not Restored",
                                    "Restored"])
    with pytest.raises(ValueError, match="合计为 0"):
        zero = pd.DataFrame({"name": ["a", "b"], "x": [0, 1], "y": [0, 2]})
        pie_collection(zero, "name", ["x", "y"])


def test_matrix_stack_show_pct_switch():
    from kunai_std.viz.shapes import matrix_stack

    df = pd.DataFrame({"g1": list("ABC") * 2, "g2": ["3", "3", "3", "6", "6", "6"],
                       "m": [1, 1, 1, 1, 2, 1]})
    plain = "".join(matrix_stack(df, "g1", "g2", ["m"]).text)
    assert "段内数字" not in plain
    marked = "".join(matrix_stack(df, "g1", "g2", ["m"], show_pct=True).text)
    assert "段内数字为该段占本柱的百分比" in marked


def test_bar_stack_break_guards_and_note():
    import pytest

    from kunai_std.viz.shapes import bar_stack_break

    df = pd.DataFrame({"tax": ["a", "b", "c"],
                       "s1": [0.15, 0.24, 0.30], "s2": [0.10, 0.45, 0.20]})
    res = bar_stack_break(df, "tax", ["s1", "s2"], cut_low=0.3, cut_high=0.4, zoom=5)
    note = "".join(res.text)
    assert "剪掉 0.3–0.4" in note and "放大 5 倍" in note
    assert "不可跨段比较斜率" in note
    assert res.figures and all(Path(p).stat().st_size > 500 for p in res.figures)

    with pytest.raises(ValueError, match="非负"):
        bad = df.copy()
        bad.loc[0, "s1"] = -0.1
        bar_stack_break(bad, "tax", ["s1", "s2"])
    with pytest.raises(ValueError, match="不合理"):
        bar_stack_break(df, "tax", ["s1", "s2"], cut_low=0.9, cut_high=1.5)
    with pytest.raises(ValueError, match="zoom"):
        bar_stack_break(df, "tax", ["s1", "s2"], zoom=0.5)


def test_bar_3d_group_stack_guards_and_note():
    import pytest

    from kunai_std.viz.shapes import bar_3d_group_stack

    df = pd.DataFrame({"c": ["KR", "DE", "SA", "FR"],
                       "g": ["Asia", "Europe", "Asia", "Europe"],
                       "A": [590, 643, 378, 582], "B": [582, 612, 367, 571]})
    res = bar_3d_group_stack(df, "c", "g", ["A", "B"])
    note = "".join(res.text)
    assert "2 列 × 2 组 × 4 个分类" in note and "遮挡" in note
    assert res.figures and all(Path(p).stat().st_size > 500 for p in res.figures)

    with pytest.raises(ValueError, match="不能画负值"):
        bad = df.copy()
        bad.loc[0, "A"] = -5
        bar_3d_group_stack(bad, "c", "g", ["A", "B"])
    with pytest.raises(ValueError, match="至少要有 2 个横轴列"):
        bar_3d_group_stack(df, "c", "g", ["A"])
