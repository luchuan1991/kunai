"""高阶分析图库：韦恩/UpSet、聚类树、分半小提琴、剂量反应、多模型 ROC、PCA、富集气泡等。

与 :mod:`kunai_std.viz.gallery` 的分工
------------------------------------
``gallery`` 收的是"基础分析"那一层：换一种形状把同一份数据画出来（柱、饼、极坐标、
漏斗）。这里收的是**带统计或降维计算**的图：韦恩交集要算集合、RCS 要拟合样条、
PCA/t-SNE 要做分解、ROC 要算 AUC、混淆矩阵要交叉计数。区别不在于难度，而在于
**参数选错时图会"看起来对但结论错"**，所以每张图都在图注里写明口径（用什么检验、
几折、节点在哪）。

设计取舍
--------
1. **只依赖 numpy/pandas/scipy/sklearn/matplotlib**。不引入 statsmodels、patsy、
   matplotlib_venn、seaborn：RCS 的截断幂基、LOESS 的局部加权回归、韦恩的圆位
   都能用十几行手写，比多一个装不上的依赖划算。
2. **统计口径必须写进图注**：RCS 的节点位置、LOESS 的窗宽、t-SNE 的 perplexity、
   混淆矩阵的阈值，不写就等于给审稿人留把柄。
3. **样本过多时自动抽样并声明**：聚类树、t-SNE 在 400 例上还能看，几千例会糊成
   一团，此时抽样并在图注标 n，而不是硬画。

对外命令
--------
``advanced(data, kind, ...)``：``kind`` 取 :data:`KINDS` 里的值。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from matplotlib.patches import Circle

from ..core.io import style
from ..core.result import Result
from ..core.validate import require_columns
from .gallery import _colors, _kde, _label_col, _need, _num

__all__ = ["advanced", "KINDS", "KIND_NAMES"]

KIND_NAMES: dict[str, str] = {
    "venn": "韦恩图",
    "upset": "UpSet 交集图",
    "dendrogram": "层次聚类树",
    "split_violin": "分半小提琴图",
    "beanplot": "豆图",
    "corr_bubble": "相关性气泡矩阵",
    "corr_tri": "三角相关热图",
    "calendar_heat": "日历热图",
    "rcs": "限制性立方样条",
    "roc_multi": "多模型 ROC",
    "importance": "特征重要性",
    "confusion": "混淆矩阵",
    "pca_3d": "3D PCA",
    "pca_biplot": "PCA 双标图",
    "enrich_bubble": "富集气泡图",
    "dot_plot": "标志基因点图",
    "missing_map": "缺失值矩阵",
    "box_sig": "箱线显著性图",
    "loess": "LOESS 平滑散点",
    "par_coord": "平行坐标图",
    "tsne": "t-SNE 降维图",
}

KINDS: list[str] = list(KIND_NAMES)

_HANDLERS: dict = {}


def _plt():
    return style()


def _chart(kind: str):
    def deco(fn):
        _HANDLERS[kind] = fn
        return fn

    return deco


def _finish(fig, kind: str, note: str, **meta) -> Result:
    plt = _plt()
    name = KIND_NAMES.get(kind, kind)
    res = Result.create(name, None, **meta)
    res.add_figure(fig, kind)
    plt.close(fig)
    res.add_text(note or f"已生成{name}。")
    res.save()
    return res


def _numeric_matrix(df: pd.DataFrame, cols: list[str], ctx: str) -> pd.DataFrame:
    require_columns(df, cols, ctx)
    mat = df[cols].apply(pd.to_numeric, errors="coerce")
    mat = mat.dropna()
    if len(mat) < 3:
        raise ValueError(f"{ctx}：去掉缺失后样本不足 3 例，换几列完整的指标")
    return mat


def _p_stars(p: float) -> str:
    if not np.isfinite(p):
        return ""
    if p < 0.001:
        return "***"
    if p < 0.01:
        return "**"
    if p < 0.05:
        return "*"
    return "ns"


# ---------------------------------------------------------------------------
# 集合：韦恩 / UpSet
# ---------------------------------------------------------------------------
def _membership(df: pd.DataFrame, cols: list[str], rule: str) -> pd.DataFrame:
    """把每列翻成"是否属于该集合"的布尔矩阵。"""
    out = {}
    for c in cols:
        s = pd.to_numeric(df[c], errors="coerce")
        if s.notna().sum() >= max(3, len(df) * 0.5) and rule != "nonzero":
            out[c] = s > s.median()
            out[c] = out[c].fillna(False)
        elif s.notna().sum() >= max(3, len(df) * 0.5):
            out[c] = (s.fillna(0) != 0)
        else:
            out[c] = df[c].notna()
    return pd.DataFrame(out)


_RULE_CN = {"gt_median": "高于各列中位数者", "nonzero": "非空且不为 0 者"}


@_chart("venn")
def _venn(plt, df, p):
    """韦恩图：2–3 个集合的重叠（集合定义见 rule，图注写明）。"""
    cols = [c for c in (p.get("cols") or []) if c]
    if len(cols) < 2:
        raise ValueError("韦恩图需要 2 列（每列一个集合）")
    if len(cols) > 3:
        raise ValueError("韦恩图最多 3 组；4 组以上请用「UpSet 交集图」")
    rule = p.get("rule") or "gt_median"
    m = _membership(df, cols, rule)
    a, b = m[cols[0]].to_numpy(), m[cols[1]].to_numpy()
    fig, ax = plt.subplots(figsize=(5.0, 4.6))
    colors = _colors(len(cols))
    if len(cols) == 2:
        ax.add_patch(Circle((0.82, 0), 1.0, facecolor=colors[0], alpha=.32, edgecolor=colors[0]))
        ax.add_patch(Circle((1.58, 0), 1.0, facecolor=colors[1], alpha=.32, edgecolor=colors[1]))
        n1, n2, both = int((a & ~b).sum()), int((b & ~a).sum()), int((a & b).sum())
        ax.text(0.55, 0, f"{n1}", ha="center", va="center", fontsize=11)
        ax.text(1.85, 0, f"{n2}", ha="center", va="center", fontsize=11)
        ax.text(1.2, 0, f"{both}", ha="center", va="center", fontsize=11, fontweight="bold")
        ax.text(0.62, 1.02, cols[0], ha="center", fontsize=9.5, color=colors[0])
        ax.text(1.78, 1.02, cols[1], ha="center", fontsize=9.5, color=colors[1])
        ax.set_xlim(-0.34, 2.74)
        note = (f"{cols[0]} 独有 {n1}，{cols[1]} 独有 {n2}，交集 {both}；"
                f"集合定义＝{_RULE_CN.get(rule, rule)}")
    else:
        c = m[cols[2]].to_numpy()
        # 经典三圆布局：上排两个、下方一个，两两相交
        ax.add_patch(Circle((1.0, 1.15), 1.0, facecolor=colors[0], alpha=.30, edgecolor=colors[0]))
        ax.add_patch(Circle((2.0, 1.15), 1.0, facecolor=colors[1], alpha=.30, edgecolor=colors[1]))
        ax.add_patch(Circle((1.5, 0.45), 1.0, facecolor=colors[2], alpha=.30, edgecolor=colors[2]))
        cnt = {
            "100": int((a & ~b & ~c).sum()), "010": int((~a & b & ~c).sum()),
            "001": int((~a & ~b & c).sum()), "110": int((a & b & ~c).sum()),
            "101": int((a & ~b & c).sum()), "011": int((~a & b & c).sum()),
            "111": int((a & b & c).sum()),
        }
        pos = {"100": (0.62, 1.55), "010": (2.38, 1.55), "001": (1.5, 0.02),
               "110": (1.5, 1.72), "101": (1.02, 0.72), "011": (1.98, 0.72), "111": (1.5, 1.1)}
        for key, (px, py) in pos.items():
            ax.text(px, py, str(cnt[key]), ha="center", va="center", fontsize=10,
                    fontweight="bold" if key == "111" else "normal")
        ax.text(0.62, 2.22, cols[0], ha="center", fontsize=9.5, color=colors[0])
        ax.text(2.38, 2.22, cols[1], ha="center", fontsize=9.5, color=colors[1])
        ax.text(1.5, -0.62, cols[2], ha="center", fontsize=9.5, color=colors[2])
        ax.set_xlim(-0.1, 3.1)
        ax.set_ylim(-0.8, 2.4)
        note = (f"三集合韦恩：三重交集 {cnt['111']}，两两交集 "
                f"{cnt['110']}/{cnt['101']}/{cnt['011']}；集合定义＝{_RULE_CN.get(rule, rule)}")
    ax.set_aspect("equal")
    ax.axis("off")
    fig.tight_layout()
    return fig, note + "。"


@_chart("upset")
def _upset(plt, df, p):
    """UpSet 图：按交集大小排序的条形 + 点阵，4 组以上集合的正确画法。"""
    cols = [c for c in (p.get("cols") or []) if c]
    if len(cols) < 2:
        raise ValueError("UpSet 图至少需要 2 列（每列一个集合）")
    cols = cols[:6]
    rule = p.get("rule") or "gt_median"
    m = _membership(df, cols, rule)
    counts: dict[tuple, int] = {}
    for _, row in m.iterrows():
        key = tuple(int(row[c]) for c in cols)
        if sum(key) == 0:
            continue
        counts[key] = counts.get(key, 0) + 1
    if not counts:
        raise ValueError("没有任何交集可画，检查集合列或换一种集合定义")
    items = sorted(counts.items(), key=lambda kv: -kv[1])[: max(3, int(p.get("top") or 15))]
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(max(5.4, .52 * len(items) + 2.2), 4.6),
                                   gridspec_kw={"height_ratios": [2.2, 1.0]}, sharex=True)
    xs = np.arange(len(items))
    ax1.bar(xs, [v for _k, v in items], color=_colors(1)[0], width=.62, edgecolor="white")
    for x, (_k, v) in zip(xs, items):
        ax1.text(x, v, str(v), ha="center", va="bottom", fontsize=8)
    ax1.set_ylabel("交集样本数", fontsize=9)
    ax1.set_ylim(0, max(v for _k, v in items) * 1.18)
    for s in ("top", "right"):
        ax1.spines[s].set_visible(False)
    for x, (key, _v) in zip(xs, items):
        on = [i for i, b in enumerate(key) if b]
        ax2.plot([x, x], [min(on), max(on)], color="#33415c", linewidth=1.4, zorder=1)
        for i, b in enumerate(key):
            ax2.scatter(x, i, s=26, color="#33415c" if b else "#dbe2ee", zorder=2,
                        edgecolors="white", linewidths=.5)
    ax2.set_yticks(range(len(cols)), cols, fontsize=8)
    ax2.set_ylim(-.6, len(cols) - .4)
    ax2.invert_yaxis()
    ax2.set_xticks([])
    for s in ("top", "right", "left", "bottom"):
        ax2.spines[s].set_visible(False)
    fig.tight_layout()
    note = (f"显示前 {len(items)} 个交集（共 {len(counts)} 个非空组合）；"
            f"集合定义＝{_RULE_CN.get(rule, rule)}")
    return fig, note + "。"


# ---------------------------------------------------------------------------
# 聚类 / 分布
# ---------------------------------------------------------------------------
@_chart("dendrogram")
def _dendrogram(plt, df, p):
    """层次聚类树：样本间 Ward 距离，看分群与离群样本。"""
    from scipy.cluster import hierarchy

    cols = [c for c in (p.get("cols") or []) if c]
    if len(cols) < 2:
        raise ValueError("聚类树至少需要 2 个数值列")
    mat = _numeric_matrix(df, cols, "层次聚类树")
    sampled = False
    if len(mat) > 80:
        mat = mat.sample(80, random_state=20260101)
        sampled = True
    z = (mat - mat.mean()) / mat.std(ddof=0).replace(0, np.nan)
    z = z.fillna(0.0)
    link = hierarchy.linkage(z.to_numpy(), method="ward")
    fig, ax = plt.subplots(figsize=(6.2, 3.8))
    hierarchy.dendrogram(link, ax=ax, no_labels=True, color_threshold=0.7 * link[:, 2].max(),
                         above_threshold_color="#9aa4b5")
    ax.set_ylabel("Ward 距离", fontsize=9)
    ax.set_xlabel(f"样本（n={len(mat)}{'，已随机抽样' if sampled else ''}）", fontsize=9)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    note = (f"按 {len(cols)} 个指标（列内 z 标准化）对样本做 Ward 层次聚类，"
            f"虚线高度＝最长距离的 70%，可作为切 k 的参考")
    if sampled:
        note += "；样本超过 80 例，已随机抽 80 例作图"
    return fig, note + "。"


@_chart("split_violin")
def _split_violin(plt, df, p):
    """分半小提琴：两组同位置左右各一半，分布差异比并列小提琴更紧凑。"""
    from scipy import stats as st

    x = _need(p, "x", "分半小提琴图")
    y = _need(p, "y", "分半小提琴图")
    d = df.assign(_v=_num(df, y, "分半小提琴图"))
    d = d[d["_v"].notna()]
    groups = list(dict.fromkeys(_label_col(d, x)))
    if len(groups) != 2:
        raise ValueError(f"{x} 有 {len(groups)} 个水平，分半小提琴需要正好 2 组")
    fig, ax = plt.subplots(figsize=(4.8, 3.9))
    colors = _colors(2)
    data = [d[_label_col(d, x) == g]["_v"].to_numpy() for g in groups]
    for gi, vals in enumerate(data):
        parts = ax.violinplot([vals], positions=[1], widths=.8, showextrema=False,
                              showmedians=False)
        for body in parts["bodies"]:
            body.set_facecolor(colors[gi])
            body.set_edgecolor(colors[gi])
            body.set_alpha(.72)
            verts = body.get_paths()[0].vertices
            # 一半留左、一半留右：按顶点 x 与中心的相对位置裁掉另一侧
            verts[:, 0] = np.where(gi == 0, np.minimum(verts[:, 0], 1.0),
                                   np.maximum(verts[:, 0], 1.0))
        rng = np.random.default_rng(20260101)
        side = (gi - .5) * .16
        ax.scatter(1 + side + rng.normal(0, .02, len(vals)), vals, s=11, alpha=.55,
                   color=colors[gi], edgecolors="none")
    pval = st.mannwhitneyu(data[0], data[1], alternative="two-sided").pvalue
    for gi, g in enumerate(groups):
        ax.plot([], [], color=colors[gi], linewidth=6, alpha=.7, label=f"{g}（n={len(data[gi])}）")
    ax.legend(frameon=False, fontsize=8, loc="upper right")
    ax.set_xticks([1], [f"{groups[0]} vs {groups[1]}"], fontsize=8.5)
    ax.set_ylabel(y, fontsize=9)
    ymax = max(np.nanmax(data[0]), np.nanmax(data[1]))
    ax.text(1, ymax * 1.02, f"Mann-Whitney P={pval:.3g} {_p_stars(pval)}", ha="center",
            fontsize=8.5)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    return fig, (f"左右两半分别为 {groups[0]} 与 {groups[1]}，中间线为合并后的分布；"
                 f"组间比较用 Mann-Whitney U 检验，P={pval:.3g}。")


@_chart("beanplot")
def _beanplot(plt, df, p):
    """豆图：密度轮廓 + 每个个体的"豆" + 均值线，小样本显示全部观测。"""
    x = _need(p, "x", "豆图")
    y = _need(p, "y", "豆图")
    d = df.assign(_v=_num(df, y, "豆图"))
    d = d[d["_v"].notna()]
    cats = list(dict.fromkeys(_label_col(d, x)))
    fig, ax = plt.subplots(figsize=(max(4.6, .66 * len(cats) + 2.0), 3.8))
    colors = _colors(len(cats))
    lo, hi = float(d["_v"].min()), float(d["_v"].max())
    grid = np.linspace(lo, hi, 200)
    for i, c in enumerate(cats):
        v = d[_label_col(d, x) == c]["_v"].to_numpy()
        dens = _kde(v, grid)
        dens = dens / (dens.max() or 1) * .36
        ax.fill_betweenx(grid, i - dens, i + dens, color=colors[i], alpha=.35, linewidth=0)
        ax.plot(i - dens, grid, color=colors[i], linewidth=1.0)
        ax.plot(i + dens, grid, color=colors[i], linewidth=1.0)
        rng = np.random.default_rng(20260101 + i)
        ax.scatter(i + rng.normal(0, .035, len(v)), v, s=12, color=_shade_dark(colors[i]),
                   alpha=.8, edgecolors="none", zorder=3)
        ax.hlines(float(np.mean(v)), i - .3, i + .3, color="#33415c", linewidth=1.8)
        ax.text(i, lo - (hi - lo) * .06, f"n={len(v)}", ha="center", fontsize=7.4, color="#5b6472")
    ax.set_xticks(np.arange(len(cats)), cats, fontsize=8)
    ax.set_ylabel(y, fontsize=9)
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", color="#eef1f7", linewidth=.7)
    ax.set_axisbelow(True)
    fig.tight_layout()
    return fig, f"每个点为一个观测，实横线＝组均值；共 {len(cats)} 组、n={len(d)}。"


def _shade_dark(color: str) -> tuple:
    from matplotlib.colors import to_rgb

    r, g, b = to_rgb(color)
    return (r * .72, g * .72, b * .72)


# ---------------------------------------------------------------------------
# 相关 / 时间
# ---------------------------------------------------------------------------
@_chart("corr_bubble")
def _corr_bubble(plt, df, p):
    """相关性气泡矩阵：颜色与面积同时编码相关系数，比色块更容易比较。"""
    cols = [c for c in (p.get("cols") or []) if c]
    if len(cols) < 2:
        raise ValueError("相关性气泡矩阵至少需要 2 个数值列")
    mat = _numeric_matrix(df, cols, "相关性气泡矩阵")
    corr = mat.corr()
    k = len(cols)
    fig, ax = plt.subplots(figsize=(max(4.6, .62 * k + 2.2), max(4.0, .58 * k + 1.8)))
    xs, ys, sizes, cs = [], [], [], []
    for i in range(k):
        for j in range(k):
            r = float(corr.iloc[i, j])
            xs.append(j)
            ys.append(k - 1 - i)
            sizes.append(abs(r) * 420 + 8)
            cs.append(r)
    sc = ax.scatter(xs, ys, s=sizes, c=cs, cmap="RdBu_r", vmin=-1, vmax=1,
                    edgecolors="#ffffff", linewidths=.8)
    for i in range(k):
        for j in range(k):
            r = float(corr.iloc[i, j])
            ax.text(j, k - 1 - i, f"{r:.2f}", ha="center", va="center", fontsize=7.4,
                    color="white" if abs(r) > .55 else "#33415c")
    ax.set_xticks(range(k), cols, rotation=35, ha="right", fontsize=8)
    ax.set_yticks(range(k), list(reversed(cols)), fontsize=8)
    ax.set_xlim(-.6, k - .4)
    ax.set_ylim(-.6, k - .4)
    ax.grid(color="#eef1f7", linewidth=.7)
    ax.set_axisbelow(True)
    for s in ("top", "right", "left", "bottom"):
        ax.spines[s].set_visible(False)
    fig.subplots_adjust(left=.16, right=.84, top=.96, bottom=.20)
    cax = fig.add_axes([0.87, 0.22, 0.02, 0.6])
    cb = fig.colorbar(sc, cax=cax)
    cb.set_label("Pearson r", fontsize=8)
    return fig, f"{k} 个指标两两 Pearson 相关；气泡面积正比于 |r|，颜色红正蓝负，n={len(mat)}。"


@_chart("corr_tri")
def _corr_tri(plt, df, p):
    """三角相关热图：只画下三角，格内写 r 与显著性星号，投稿常用版式。"""
    from scipy import stats as st

    cols = [c for c in (p.get("cols") or []) if c]
    if len(cols) < 2:
        raise ValueError("三角相关热图至少需要 2 个数值列")
    mat = _numeric_matrix(df, cols, "三角相关热图")
    k = len(cols)
    corr = mat.corr().to_numpy()
    pmat = np.ones((k, k))
    for i in range(k):
        for j in range(i):
            pmat[i, j] = st.pearsonr(mat.iloc[:, i], mat.iloc[:, j]).pvalue
    masked = np.full((k, k), np.nan)
    for i in range(k):
        for j in range(i + 1):
            masked[i, j] = corr[i, j]
    fig, ax = plt.subplots(figsize=(max(4.4, .62 * k + 2.0), max(3.8, .56 * k + 1.6)))
    im = ax.imshow(masked, cmap="RdBu_r", vmin=-1, vmax=1)
    for i in range(k):
        for j in range(i + 1):
            r = corr[i, j]
            star = "" if i == j else _p_stars(pmat[i, j])
            ax.text(j, i, f"{r:.2f}\n{star}" if star else f"{r:.2f}", ha="center", va="center",
                    fontsize=7.6, color="white" if abs(r) > .6 else "#33415c")
    ax.set_xticks(range(k), cols, rotation=35, ha="right", fontsize=8)
    ax.set_yticks(range(k), cols, fontsize=8)
    ax.set_ylim(k - .5, -.5)
    for s in ax.spines.values():
        s.set_visible(False)
    cb = fig.colorbar(im, ax=ax, shrink=.75, pad=.02)
    cb.set_label("Pearson r", fontsize=8)
    fig.tight_layout()
    return fig, ("下三角为 Pearson r，星号为显著性（* P<0.05，** P<0.01，*** P<0.001）；"
                 f"n={len(mat)}。")


@_chart("calendar_heat")
def _calendar_heat(plt, df, p):
    """日历热图：把逐日数值铺到"月 × 日"网格上，找聚集与周期。"""
    x = _need(p, "x", "日历热图")
    y = _need(p, "y", "日历热图")
    dates = pd.to_datetime(df[x], errors="coerce")
    vals = _num(df, y, "日历热图")
    d = pd.DataFrame({"d": dates, "v": vals}).dropna()
    if d.empty:
        raise ValueError(f"{x} 列解析不出日期，请用 2026-01-31 这类格式")
    d["year"], d["month"], d["day"] = d["d"].dt.year, d["d"].dt.month, d["d"].dt.day
    years = sorted(d["year"].unique())
    years = years[:2]
    fig, axes = plt.subplots(len(years), 1, figsize=(7.0, 2.2 * len(years) + 1.2), squeeze=False)
    for ax, yr in zip(axes[:, 0], years):
        sub = d[d["year"] == yr].groupby(["month", "day"])["v"].mean().reset_index()
        grid = np.full((12, 31), np.nan)
        for _, row in sub.iterrows():
            grid[int(row["month"]) - 1, int(row["day"]) - 1] = row["v"]
        im = ax.imshow(grid, aspect="auto", cmap="YlGnBu")
        ax.set_yticks(range(12), [f"{m}月" for m in range(1, 13)], fontsize=7)
        ax.set_xticks(range(0, 31, 5), [str(i + 1) for i in range(0, 31, 5)], fontsize=7)
        ax.set_xlabel("日", fontsize=8)
        ax.tick_params(length=0)
        ax.set_title(f"{yr} 年", fontsize=9)
        for s in ax.spines.values():
            s.set_visible(False)
    fig.subplots_adjust(left=.08, right=.86, top=.90, bottom=.10, hspace=.35)
    cax = fig.add_axes([0.885, 0.16, 0.018, 0.68])
    cb = fig.colorbar(im, cax=cax)
    cb.set_label(y, fontsize=8)
    return fig, (f"{y} 的逐日均值铺在「月 × 日」网格上（最多显示 2 年）；"
                 f"共 {d['d'].dt.date.nunique()} 个日期、{len(d)} 条记录，空白格为当日无数据。")


# ---------------------------------------------------------------------------
# 回归 / 分类
# ---------------------------------------------------------------------------
def _rcs_basis(z: np.ndarray, knots: np.ndarray) -> np.ndarray:
    """Harrell 限制性立方样条基：截断幂 + 线性项，保证尾部线性。"""
    k = len(knots)

    def tp(u, t):
        return np.where(u > t, (u - t) ** 3, 0.0)

    scale = (knots[-1] - knots[0]) ** 2
    cols = [z]
    for j in range(k - 2):
        col = (tp(z, knots[j])
               - tp(z, knots[-2]) * (knots[-1] - knots[j]) / (knots[-1] - knots[-2])
               + tp(z, knots[-1]) * (knots[-2] - knots[j]) / (knots[-1] - knots[-2]))
        cols.append(col / scale)
    return np.column_stack(cols)


@_chart("rcs")
def _rcs(plt, df, p):
    """限制性立方样条：剂量-反应非线性关系，尾部强制线性不炸。"""
    x = _need(p, "x", "限制性立方样条")
    y = _need(p, "y", "限制性立方样条")
    k = int(p.get("k") or 4)
    k = max(3, min(k, 6))
    dx = pd.to_numeric(df[x], errors="coerce")
    dy = pd.to_numeric(df[y], errors="coerce")
    d = pd.DataFrame({"x": dx, "y": dy}).dropna()
    if len(d) < 20:
        raise ValueError("做样条至少需要 20 例完整数据")
    pct = np.linspace(5, 95, k)
    knots = np.percentile(d["x"], pct)
    k = len(knots)
    basis = _rcs_basis(d["x"].to_numpy(float), knots)
    binary = d["y"].nunique() == 2
    grid = np.linspace(d["x"].min(), d["x"].max(), 200)
    gb = _rcs_basis(grid, knots)
    ref = float(np.median(d["x"]))
    fig, ax = plt.subplots(figsize=(5.6, 3.8))
    if binary:
        from sklearn.linear_model import LogisticRegression

        lr = LogisticRegression(max_iter=2000).fit(basis, d["y"].astype(int))
        yy = lr.predict_proba(gb)[:, 1]
        ax.plot(grid, yy, color="#c0392b", linewidth=2.0)
        ylabel = f"{y} 的预测概率"
        note = (f"logistic 回归 + {k} 节点（{', '.join(f'{v:.0f}' for v in knots)}）"
                f"限制性立方样条；曲线为预测概率")
    else:
        X = np.column_stack([np.ones(len(basis)), basis])
        beta, *_ = np.linalg.lstsq(X, d["y"].to_numpy(float), rcond=None)
        resid = d["y"].to_numpy(float) - X @ beta
        dof = max(len(d) - X.shape[1], 1)
        sigma2 = float(resid @ resid) / dof
        cov = sigma2 * np.linalg.pinv(X.T @ X)
        Xg = np.column_stack([np.ones(len(gb)), gb])
        pred = Xg @ beta
        se = np.sqrt(np.einsum("ij,jk,ik->i", Xg, cov, Xg))
        ax.fill_between(grid, pred - 1.96 * se, pred + 1.96 * se, color="#c0392b", alpha=.16,
                        linewidth=0)
        ax.plot(grid, pred, color="#c0392b", linewidth=2.0)
        ylabel = y
        note = (f"线性回归 + {k} 节点（{', '.join(f'{v:.0f}' for v in knots)}）"
                f"限制性立方样条，阴影为 95% 置信带")
    ax.axvline(ref, color="#9aa4b5", linewidth=.9, linestyle="--")
    ax.plot(d["x"], np.full(len(d), ax.get_ylim()[0]), "|", color="#5b6472", alpha=.45,
            markersize=5)
    ax.set_xlabel(x, fontsize=9)
    ax.set_ylabel(ylabel, fontsize=9)
    ax.set_title(f"{x} 与 {y} 的剂量-反应关系", fontsize=10)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    note += f"；虚线为 {x} 的中位数（{ref:.1f}），底部短竖线为样本分布，n={len(d)}"
    return fig, note + "。"


@_chart("roc_multi")
def _roc_multi(plt, df, p):
    """多模型 ROC：同一结局下多个预测值并列比较 AUC。"""
    from sklearn.metrics import roc_auc_score, roc_curve

    y = _need(p, "y", "多模型 ROC")
    cols = [c for c in (p.get("cols") or []) if c]
    if not cols:
        raise ValueError("请选择至少一列预测值/评分")
    yy = pd.to_numeric(df[y], errors="coerce")
    fig, ax = plt.subplots(figsize=(4.8, 4.2))
    colors = _colors(len(cols))
    rows = []
    for i, c in enumerate(cols):
        s = pd.to_numeric(df[c], errors="coerce")
        d = pd.DataFrame({"y": yy, "s": s}).dropna()
        if d["y"].nunique() != 2:
            raise ValueError(f"结局列 {y} 需要二分类（0/1）")
        fpr, tpr, _ = roc_curve(d["y"], d["s"])
        auc = roc_auc_score(d["y"], d["s"])
        ax.plot(fpr, tpr, color=colors[i], linewidth=1.9, label=f"{c}（AUC={auc:.3f}）")
        rows.append(f"{c} {auc:.3f}")
    ax.plot([0, 1], [0, 1], color="#9aa4b5", linestyle="--", linewidth=1)
    ax.set_xlabel("1 − 特异度", fontsize=9)
    ax.set_ylabel("敏感度", fontsize=9)
    ax.set_xlim(-.01, 1.01)
    ax.set_ylim(-.01, 1.01)
    ax.legend(frameon=False, fontsize=8, loc="lower right")
    ax.spines[["top", "right"]].set_visible(False)
    ax.set_aspect("equal")
    fig.tight_layout()
    return fig, f"结局＝{y}，预测值列 {len(cols)} 个：" + "；".join(rows) + "。"


@_chart("importance")
def _importance(plt, df, p):
    """特征重要性：给定列与结局，按单变量关联强度排序（建模前的粗筛）。"""
    from sklearn.metrics import roc_auc_score

    y = _need(p, "y", "特征重要性")
    cols = [c for c in (p.get("cols") or []) if c]
    if not cols:
        raise ValueError("请至少选择一个候选特征列")
    yy = pd.to_numeric(df[y], errors="coerce")
    binary = yy.nunique() == 2
    rows = []
    for c in cols:
        s = pd.to_numeric(df[c], errors="coerce")
        d = pd.DataFrame({"y": yy, "s": s}).dropna()
        if len(d) < 5:
            continue
        if binary:
            auc = roc_auc_score(d["y"], d["s"])
            rows.append((c, float(abs(auc - .5) * 2), f"AUC={auc:.3f}"))
        else:
            r = float(np.corrcoef(d["s"], d["y"])[0, 1])
            rows.append((c, abs(r), f"r={r:+.3f}"))
    if not rows:
        raise ValueError("没有可用的特征列（缺失太多或全为常数）")
    rows.sort(key=lambda t: t[1])
    fig, ax = plt.subplots(figsize=(5.4, max(2.6, .42 * len(rows) + 1.3)))
    ax.barh([r[0] for r in rows], [r[1] for r in rows], color=_colors(1)[0], height=.62,
            edgecolor="white")
    for i, r in enumerate(rows):
        ax.text(r[1], i, " " + r[2], va="center", fontsize=7.4, color="#33415c")
    ax.set_xlabel("效应强度（二分类＝|AUC−0.5|×2；连续＝|r|）", fontsize=9)
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="x", color="#eef1f7", linewidth=.7)
    ax.set_axisbelow(True)
    fig.tight_layout()
    return fig, (f"对结局 {y}（{'二分类' if binary else '连续'}）逐列算单变量效应强度并排序；"
                 "这是建模前的粗筛，不等同于多因素调整后的重要性。")


@_chart("confusion")
def _confusion(plt, df, p):
    """混淆矩阵：真实 vs 预测的交叉计数，附准确率与 Kappa。"""
    x = _need(p, "x", "混淆矩阵")
    y = _need(p, "y", "混淆矩阵")
    tab = pd.crosstab(_label_col(df, x), _label_col(df, y))
    labels = list(dict.fromkeys(list(tab.index) + list(tab.columns)))
    tab = tab.reindex(index=labels, columns=labels, fill_value=0)
    mat = tab.to_numpy()
    total = mat.sum()
    acc = float(np.trace(mat)) / total if total else float("nan")
    po = acc
    pe = float((mat.sum(0) * mat.sum(1)).sum()) / total ** 2 if total else float("nan")
    kappa = (po - pe) / (1 - pe) if pe < 1 else float("nan")
    fig, ax = plt.subplots(figsize=(4.6, 4.0))
    ax.imshow(mat, cmap="Blues")
    for i in range(len(labels)):
        for j in range(len(labels)):
            v = int(mat[i, j])
            share = 100 * v / mat[i].sum() if mat[i].sum() else 0
            ax.text(j, i, f"{v}\n{share:.0f}%", ha="center", va="center", fontsize=8,
                    color="white" if v > mat.max() * .55 else "#33415c")
    ax.set_xticks(range(len(labels)), labels, fontsize=8)
    ax.set_yticks(range(len(labels)), labels, fontsize=8)
    ax.set_xlabel(f"预测（{y}）", fontsize=9)
    ax.set_ylabel(f"真实（{x}）", fontsize=9)
    for s in ax.spines.values():
        s.set_visible(False)
    fig.tight_layout()
    return fig, (f"行为真实值、列为预测值；准确率 {acc:.1%}，Cohen's κ={kappa:.3f}，n={int(total)}。"
                 "百分比为该真实类别内的行占比。")


# ---------------------------------------------------------------------------
# 降维
# ---------------------------------------------------------------------------
def _pca(mat: pd.DataFrame, k: int = 3):
    z = (mat - mat.mean()) / mat.std(ddof=0).replace(0, np.nan)
    z = z.fillna(0.0)
    u, s, vt = np.linalg.svd(z.to_numpy(), full_matrices=False)
    scores = u[:, :k] * s[:k]
    ev = (s ** 2) / (s ** 2).sum()
    return scores, vt[:k], ev[:k], z


@_chart("pca_3d")
def _pca_3d(plt, df, p):
    """3D PCA：三个主成分的样本分布，看分组是否自然分开。"""
    cols = [c for c in (p.get("cols") or []) if c]
    if len(cols) < 3:
        raise ValueError("3D PCA 至少需要 3 个数值列")
    mat = df[cols].apply(pd.to_numeric, errors="coerce")
    keep = mat.notna().all(axis=1)
    mat, idx = mat[keep], mat.index[keep]
    scores, _load, ev, _z = _pca(mat, 3)
    by = p.get("by")
    fig = plt.figure(figsize=(5.8, 4.8))
    ax = fig.add_subplot(projection="3d")
    if by:
        groups = _label_col(df.loc[idx], by).to_numpy()
        levels = list(dict.fromkeys(groups))[:6]
        for i, g in enumerate(levels):
            m = groups == g
            ax.scatter(scores[m, 0], scores[m, 1], scores[m, 2], s=22, alpha=.8,
                       color=_colors(len(levels))[i], label=str(g), edgecolors="white",
                       linewidths=.3)
        ax.legend(frameon=False, fontsize=7.6, loc="upper left")
    else:
        ax.scatter(scores[:, 0], scores[:, 1], scores[:, 2], s=22, alpha=.8,
                   color=_colors(1)[0], edgecolors="white", linewidths=.3)
    ax.set_xlabel(f"PC1（{ev[0]:.0%}）", fontsize=8)
    ax.set_ylabel(f"PC2（{ev[1]:.0%}）", fontsize=8)
    ax.set_zlabel(f"PC3（{ev[2]:.0%}）", fontsize=8)
    ax.view_init(elev=20, azim=-62)
    ax.grid(False)
    fig.subplots_adjust(left=.02, right=.98, top=.98, bottom=.04)
    return fig, (f"{len(cols)} 个指标标准化后做 PCA，前三个主成分累计解释 "
                 f"{ev.sum():.0%} 方差；n={len(mat)}"
                 + (f"，按 {by} 着色" if by else "") + "。")


@_chart("pca_biplot")
def _pca_biplot(plt, df, p):
    """PCA 双标图：样本得分 + 变量载荷箭头，解释主成分到底被谁驱动。"""
    cols = [c for c in (p.get("cols") or []) if c]
    if len(cols) < 2:
        raise ValueError("PCA 双标图至少需要 2 个数值列")
    mat = df[cols].apply(pd.to_numeric, errors="coerce")
    keep = mat.notna().all(axis=1)
    mat, idx = mat[keep], mat.index[keep]
    scores, load, ev, _z = _pca(mat, 2)
    by = p.get("by")
    fig, ax = plt.subplots(figsize=(5.6, 4.6))
    if by:
        groups = _label_col(df.loc[idx], by).to_numpy()
        levels = list(dict.fromkeys(groups))[:6]
        for i, g in enumerate(levels):
            m = groups == g
            ax.scatter(scores[m, 0], scores[m, 1], s=20, alpha=.7,
                       color=_colors(len(levels))[i], label=str(g), edgecolors="white",
                       linewidths=.3)
        ax.legend(frameon=False, fontsize=7.6)
    else:
        ax.scatter(scores[:, 0], scores[:, 1], s=20, alpha=.7, color=_colors(1)[0],
                   edgecolors="white", linewidths=.3)
    scale = np.abs(scores[:, :2]).max() * .85
    for j, name in enumerate(cols):
        vx, vy = load[0, j], load[1, j]
        ax.arrow(0, 0, vx * scale, vy * scale, color="#c0392b", width=.004,
                 head_width=scale * .045, length_includes_head=True, alpha=.85)
        ax.text(vx * scale * 1.12, vy * scale * 1.12, name, color="#c0392b", fontsize=8)
    ax.axhline(0, color="#e6ebf4", linewidth=.8)
    ax.axvline(0, color="#e6ebf4", linewidth=.8)
    ax.set_xlabel(f"PC1（{ev[0]:.0%}）", fontsize=9)
    ax.set_ylabel(f"PC2（{ev[1]:.0%}）", fontsize=9)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    return fig, (f"散点为样本在前两个主成分的得分，红色箭头为变量载荷（方向即贡献方向）；"
                 f"PC1 解释 {ev[0]:.0%}、PC2 解释 {ev[1]:.0%}，n={len(mat)}。")


@_chart("tsne")
def _tsne(plt, df, p):
    """t-SNE：只看局部邻近结构的非线性降维，解释时不要说"距离＝差异大小"。"""
    from sklearn.manifold import TSNE

    cols = [c for c in (p.get("cols") or []) if c]
    if len(cols) < 3:
        raise ValueError("t-SNE 至少需要 3 个数值列")
    mat = df[cols].apply(pd.to_numeric, errors="coerce")
    keep = mat.notna().all(axis=1)
    mat, idx = mat[keep], mat.index[keep]
    z = (mat - mat.mean()) / mat.std(ddof=0).replace(0, np.nan)
    z = z.fillna(0.0).to_numpy()
    perp = float(min(30, max(5, len(z) / 4)))
    emb = TSNE(n_components=2, perplexity=perp, init="pca", random_state=20260101,
               learning_rate="auto").fit_transform(z)
    by = p.get("by")
    fig, ax = plt.subplots(figsize=(5.2, 4.4))
    if by:
        groups = _label_col(df.loc[idx], by).to_numpy()
        levels = list(dict.fromkeys(groups))[:8]
        for i, g in enumerate(levels):
            m = groups == g
            ax.scatter(emb[m, 0], emb[m, 1], s=20, alpha=.78, color=_colors(len(levels))[i],
                       label=str(g), edgecolors="white", linewidths=.3)
        ax.legend(frameon=False, fontsize=7.6)
    else:
        ax.scatter(emb[:, 0], emb[:, 1], s=20, alpha=.78, color=_colors(1)[0],
                   edgecolors="white", linewidths=.3)
    ax.set_xlabel("t-SNE 1", fontsize=9)
    ax.set_ylabel("t-SNE 2", fontsize=9)
    ax.set_xticks([])
    ax.set_yticks([])
    for s in ax.spines.values():
        s.set_visible(False)
    fig.tight_layout()
    return fig, (f"{len(cols)} 个指标标准化后做 t-SNE（perplexity={perp:.0f}，随机种子 20260101），"
                 f"n={len(z)}。t-SNE 保留的是局部邻域，坐标轴无单位，不要据此推断距离大小。")


# ---------------------------------------------------------------------------
# 富集 / 单细胞
# ---------------------------------------------------------------------------
@_chart("enrich_bubble")
def _enrich_bubble(plt, df, p):
    """富集气泡图：通路为行，−log10P 为横轴，气泡大小＝基因数。"""
    label = _need(p, "label", "富集气泡图")
    x = _need(p, "x", "富集气泡图")
    pv = pd.to_numeric(df[x], errors="coerce")
    cnt = pd.to_numeric(df[p["size"]], errors="coerce") if p.get("size") else None
    d = pd.DataFrame({"lab": _label_col(df, label), "p": pv})
    if cnt is not None:
        d["n"] = cnt
    d = d.dropna(subset=["p"])
    d = d[d["p"] > 0]
    if d.empty:
        raise ValueError(f"{x} 列没有可用的 P 值（需 >0）")
    d["nlp"] = -np.log10(d["p"])
    top = max(3, int(p.get("top") or 15))
    d = d.nlargest(top, "nlp").iloc[::-1]
    fig, ax = plt.subplots(figsize=(6.0, max(2.8, .40 * len(d) + 1.4)))
    sizes = (d["n"] if "n" in d else pd.Series(np.ones(len(d)), index=d.index))
    s = 40 + 320 * (sizes / max(sizes.max(), 1))
    sc = ax.scatter(d["nlp"], np.arange(len(d)), s=s, c=d["p"], cmap="viridis_r",
                    edgecolors="white", linewidths=.7)
    ax.set_yticks(np.arange(len(d)), d["lab"], fontsize=8)
    # 数值放到右侧留白列，不压在气泡上（气泡半径随基因数变化，压在圆心必然遮挡）
    xmax = float(d["nlp"].max())
    ax.set_xlim(0, xmax * 1.22)
    for i, val in enumerate(d["nlp"]):
        ax.text(xmax * 1.20, i, f"{val:.2f}", va="center", ha="right", fontsize=7.4,
                color="#33415c")
    ax.set_xlabel("−log10(P)（右侧数字为该值）", fontsize=9)
    ref = -np.log10(0.05)
    ax.axvline(ref, color="#c0392b", linestyle="--", linewidth=1)
    ax.text(ref, len(d) - .35, " P=0.05", color="#c0392b", fontsize=7.6)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.grid(axis="x", color="#eef1f7", linewidth=.7)
    ax.set_axisbelow(True)
    fig.tight_layout()
    note = f"前 {len(d)} 条通路按 −log10(P) 排序" + (f"，气泡大小＝{p['size']}" if p.get("size") else "")
    return fig, note + "；红色虚线为 P=0.05。"


@_chart("dot_plot")
def _dot_plot(plt, df, p):
    """标志基因点图：基因 × 分群的气泡，大小＝阳性比例、颜色＝平均表达。"""
    gene = _need(p, "label", "标志基因点图")
    grp = _need(p, "x", "标志基因点图")
    expr = _need(p, "value", "标志基因点图")
    pct = p.get("size")
    d = pd.DataFrame({"g": _label_col(df, gene), "c": _label_col(df, grp),
                      "e": pd.to_numeric(df[expr], errors="coerce")})
    if pct:
        d["p"] = pd.to_numeric(df[pct], errors="coerce")
        d["p"] = d["p"] / (100 if d["p"].max() > 1 else 1)
    else:
        d["p"] = 0.6
    piv = d.pivot_table(index="g", columns="c", values="e", aggfunc="mean")
    ppiv = d.pivot_table(index="g", columns="c", values="p", aggfunc="mean")
    top = max(3, int(p.get("top") or 12))
    genes = piv.mean(axis=1).nlargest(top).index
    piv, ppiv = piv.loc[genes], ppiv.loc[genes]
    fig, ax = plt.subplots(figsize=(max(4.8, .60 * piv.shape[1] + 2.2),
                                    max(3.0, .34 * piv.shape[0] + 1.4)))
    xs, ys, sz, cc = [], [], [], []
    for i, g in enumerate(piv.index):
        for j, c in enumerate(piv.columns):
            xs.append(j)
            ys.append(i)
            sz.append(30 + 320 * float(np.nan_to_num(ppiv.loc[g, c])))
            cc.append(float(np.nan_to_num(piv.loc[g, c])))
    sc = ax.scatter(xs, ys, s=sz, c=cc, cmap="Reds", edgecolors="#8a8f99", linewidths=.5)
    ax.set_xticks(range(piv.shape[1]), piv.columns, rotation=35, ha="right", fontsize=8)
    ax.set_yticks(range(piv.shape[0]), piv.index, fontsize=7.6)
    ax.set_xlim(-.6, piv.shape[1] - .4)
    ax.set_ylim(-.6, piv.shape[0] - .4)
    ax.invert_yaxis()
    ax.tick_params(length=0)
    for s in ax.spines.values():
        s.set_visible(False)
    fig.subplots_adjust(left=.18, right=.80, top=.96, bottom=.20)
    cax = fig.add_axes([0.84, 0.22, 0.022, 0.6])
    cb = fig.colorbar(sc, cax=cax)
    cb.set_label(f"{expr} 均值", fontsize=8)
    return fig, (f"{piv.shape[0]} 个标志物 × {piv.shape[1]} 个分群；气泡面积＝阳性比例"
                 + (f"（{pct}）" if pct else "（未提供比例列，统一大小）")
                 + f"，颜色＝{expr} 均值。")


# ---------------------------------------------------------------------------
# 质控 / 统计标注 / 平滑 / 多指标
# ---------------------------------------------------------------------------
@_chart("missing_map")
def _missing_map(plt, df, p):
    """缺失值矩阵：哪些列缺、缺在哪一段，决定插补还是删列。"""
    from matplotlib.colors import ListedColormap

    cols = [c for c in (p.get("cols") or []) if c] or list(df.columns)
    cols = cols[:40]
    require_columns(df, cols, "缺失值矩阵")
    sub = df[cols]
    if len(sub) > 200:
        sub = sub.sample(200, random_state=20260101)
    mask = sub.isna().to_numpy().astype(int)
    fig, ax = plt.subplots(figsize=(max(4.8, .40 * len(cols) + 2.4), 4.2))
    # 两色离散映射：完整＝浅灰底、缺失＝红块。用连续 Greys 时"零缺失"会整片空白，
    # 用户看不出这是图还是没画出来。
    ax.imshow(mask, aspect="auto", cmap=ListedColormap(["#e9eef7", "#c0392b"]),
              vmin=0, vmax=1, interpolation="nearest")
    ax.set_xticks(range(len(cols)), cols, rotation=40, ha="right", fontsize=7.6)
    ax.set_yticks([])
    ax.tick_params(length=0)
    ax.set_ylabel(f"样本（n={len(sub)}" + ("，已抽样" if len(df) > 200 else "") + "）", fontsize=8.5)
    for j in range(len(cols)):
        rate = float(sub[cols[j]].isna().mean())
        if rate > 0:
            ax.text(j, -1.0, f"{rate:.0%}", ha="center", fontsize=7, color="#c0392b")
    ax.set_ylim(len(sub) - .5, -1.8)
    for s in ax.spines.values():
        s.set_visible(False)
    overall = float(sub.isna().mean().mean())
    if overall == 0:
        ax.text(len(cols) / 2 - .5, len(sub) / 2, "所选列无缺失（0%）", ha="center",
                va="center", fontsize=11, color="#5b6472")
    fig.tight_layout()
    return fig, (f"浅灰＝有值、红块＝缺失；整体缺失率 {overall:.1%}，列顶部红字为各列缺失率。"
                 "缺失 >20% 的列建议先看业务含义再决定插补或剔除。")


@_chart("box_sig")
def _box_sig(plt, df, p):
    """箱线显著性图：箱线 + 两两检验括号，论文里最常被要求的那一版。"""
    from scipy import stats as st

    x = _need(p, "x", "箱线显著性图")
    y = _need(p, "y", "箱线显著性图")
    d = df.assign(_v=_num(df, y, "箱线显著性图"))
    d = d[d["_v"].notna()]
    cats = list(dict.fromkeys(_label_col(d, x)))
    if len(cats) < 2:
        raise ValueError(f"{x} 只有 1 个水平，无法做组间比较")
    groups = [d[_label_col(d, x) == c]["_v"].to_numpy() for c in cats]
    fig, ax = plt.subplots(figsize=(max(4.4, .70 * len(cats) + 2.0), 4.0))
    bp = ax.boxplot(groups, patch_artist=True, widths=.56, showfliers=False,
                    medianprops={"color": "#33415c", "linewidth": 1.6})
    colors = _colors(len(cats))
    for i, patch in enumerate(bp["boxes"]):
        patch.set_facecolor(colors[i])
        patch.set_alpha(.30)
        patch.set_edgecolor(_shade_dark(colors[i]))
    rng = np.random.default_rng(20260101)
    for i, v in enumerate(groups):
        ax.scatter(i + 1 + rng.normal(0, .055, len(v)), v, s=12, alpha=.6, color=colors[i],
                   edgecolors="none", zorder=3)
    ymax = max(np.nanmax(g) for g in groups)
    span = ymax - min(np.nanmin(g) for g in groups)
    step = span * .10
    level = 1
    pairs = [(i, j) for i in range(len(cats)) for j in range(i + 1, len(cats))]
    for i, j in pairs:
        pv = st.mannwhitneyu(groups[i], groups[j], alternative="two-sided").pvalue
        top = ymax + step * level
        ax.plot([i + 1, i + 1, j + 1, j + 1], [top - step * .25, top, top, top - step * .25],
                color="#33415c", linewidth=1)
        ax.text((i + 2 + j) / 2, top, _p_stars(pv), ha="center", va="bottom", fontsize=8.5)
        level += 1
        if level > 4:
            break
    kw = st.kruskal(*groups).pvalue
    ax.set_xticks(np.arange(1, len(cats) + 1), cats, fontsize=8)
    ax.set_ylabel(y, fontsize=9)
    ax.set_ylim(min(np.nanmin(g) for g in groups) - span * .04, ymax + step * (level + .5))
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", color="#eef1f7", linewidth=.7)
    ax.set_axisbelow(True)
    fig.tight_layout()
    return fig, (f"箱体为四分位，点为个体；括号内为两两 Mann-Whitney 检验"
                 f"（* P<0.05，** P<0.01，*** P<0.001，ns 不显著），"
                 f"整体 Kruskal-Wallis P={kw:.3g}，n={len(d)}。")


@_chart("loess")
def _loess(plt, df, p):
    """LOESS 平滑散点：局部加权回归，非线性趋势的"无假设"画法。"""
    x = _need(p, "x", "LOESS 平滑散点")
    y = _need(p, "y", "LOESS 平滑散点")
    d = pd.DataFrame({"x": pd.to_numeric(df[x], errors="coerce"),
                      "y": pd.to_numeric(df[y], errors="coerce")}).dropna()
    if len(d) < 10:
        raise ValueError("LOESS 至少需要 10 例完整数据")
    frac = float(p.get("k") or 4) / 10
    frac = min(max(frac, .15), .9)
    xs, ys = d["x"].to_numpy(float), d["y"].to_numpy(float)
    grid = np.linspace(xs.min(), xs.max(), 160)
    span = max(int(np.ceil(frac * len(xs))), 4)
    fit, se = np.empty(len(grid)), np.empty(len(grid))
    for i, g in enumerate(grid):
        dist = np.abs(xs - g)
        idx = np.argsort(dist)[:span]
        w = (1 - (dist[idx] / (dist[idx].max() + 1e-9)) ** 3) ** 3
        Xw = np.column_stack([np.ones(len(idx)), xs[idx]])
        W = np.diag(w)
        beta = np.linalg.pinv(Xw.T @ W @ Xw) @ Xw.T @ W @ ys[idx]
        fit[i] = beta[0] + beta[1] * g
        resid = ys[idx] - Xw @ beta
        dof = max(len(idx) - 2, 1)
        s2 = float((w * resid ** 2).sum() / dof)
        cov = s2 * np.linalg.pinv(Xw.T @ W @ Xw)
        se[i] = np.sqrt(max(cov[0, 0] + 2 * g * cov[0, 1] + g ** 2 * cov[1, 1], 0))
    fig, ax = plt.subplots(figsize=(5.4, 3.8))
    ax.scatter(xs, ys, s=14, color="#9aa4b5", alpha=.65, edgecolors="none", label="样本")
    ax.fill_between(grid, fit - 1.96 * se, fit + 1.96 * se, color="#c0392b", alpha=.15,
                    linewidth=0)
    ax.plot(grid, fit, color="#c0392b", linewidth=2.0, label="LOESS")
    ax.set_xlabel(x, fontsize=9)
    ax.set_ylabel(y, fontsize=9)
    ax.legend(frameon=False, fontsize=8)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    return fig, (f"局部线性 LOESS，窗宽＝{frac:.0%}（约 {span} 个最近邻），"
                 f"阴影为逐点标准误的 95% 带；n={len(d)}。")


@_chart("par_coord")
def _par_coord(plt, df, p):
    """平行坐标：多个指标横向展开，每条折线一个样本，看整体画像与分群。"""
    cols = [c for c in (p.get("cols") or []) if c]
    if len(cols) < 3:
        raise ValueError("平行坐标至少需要 3 个指标列")
    mat = df[cols].apply(pd.to_numeric, errors="coerce")
    keep = mat.notna().all(axis=1)
    mat, idx = mat[keep], mat.index[keep]
    norm = (mat - mat.min()) / (mat.max() - mat.min()).replace(0, np.nan)
    norm = norm.fillna(.5)
    if len(norm) > 200:
        norm = norm.sample(200, random_state=20260101)
        idx = norm.index
    by = p.get("by")
    fig, ax = plt.subplots(figsize=(6.2, 3.8))
    xs = np.arange(len(cols))
    if by:
        groups = _label_col(df.loc[idx], by).to_numpy()
        levels = list(dict.fromkeys(groups))[:6]
        for i, g in enumerate(levels):
            sub = norm[groups == g]
            for _, row in sub.iterrows():
                ax.plot(xs, row.to_numpy(), color=_colors(len(levels))[i], alpha=.25, linewidth=1)
            ax.plot([], [], color=_colors(len(levels))[i], linewidth=2, label=str(g))
        ax.legend(frameon=False, fontsize=8, ncol=min(3, len(levels)))
    else:
        for _, row in norm.iterrows():
            ax.plot(xs, row.to_numpy(), color="#5b6472", alpha=.18, linewidth=.9)
    ax.set_xticks(xs, cols, fontsize=8)
    ax.set_ylim(-.05, 1.05)
    ax.set_yticks([0, .5, 1], ["min", "中位", "max"], fontsize=7.5)
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="x", color="#eef1f7", linewidth=.8)
    ax.set_axisbelow(True)
    fig.tight_layout()
    return fig, (f"{len(cols)} 个指标各自 min-max 归一化到 0–1，每条线一个样本；"
                 f"n={len(norm)}" + (f"，按 {by} 着色" if by else "") + "。")


# ---------------------------------------------------------------------------
# 统一入口
# ---------------------------------------------------------------------------
def advanced(
    data: pd.DataFrame,
    kind: str = "venn",
    x: str | None = None,
    y: str | None = None,
    by: str | None = None,
    cols: list[str] | None = None,
    label: str | None = None,
    value: str | None = None,
    size: str | None = None,
    top: int = 15,
    k: int = 4,
    rule: str = "gt_median",
    title: str = "",
    fmt: str = "png",
):
    """高阶分析图库统一入口：``kind`` 决定画哪种图，其余为列映射。"""
    kind = (kind or "").strip().lower()
    handler = _HANDLERS.get(kind)
    if handler is None:
        raise ValueError(f"未知图形类型：{kind!r}；可选 {', '.join(KINDS)}")
    if data is None or len(data) == 0:
        raise ValueError("数据为空，先上传 CSV/Excel 或选择示例数据")
    p = {"x": x, "y": y, "by": by, "cols": cols or [], "label": label,
         "value": value, "size": size, "top": top, "k": k, "rule": rule}
    plt = _plt()
    fig, note = handler(plt, data.copy(), p)
    if title:
        fig.suptitle(title, fontsize=11)
    return _finish(fig, kind, note, n=int(len(data)))
