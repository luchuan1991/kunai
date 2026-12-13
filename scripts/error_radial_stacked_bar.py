# -*- coding: utf-8 -*-
"""误差环状分组堆积柱状图（极坐标环形堆积柱 + 误差棒 + 显著性字母）。

数据：四列 = 一级分类(XX) / 二级分类(TT) / 三级分类(CC) / 数值(Val)。
- 角度：XX × TT 共 9 个扇形，XX 为 120° 大区，区内 TT 各 40°。
- 径向：CC 三层自内向外堆积，层高 = 该格均值。
- 误差棒：默认 SD，另出一版 SE（同图不同口径）。
- 字母：每个 CC 层内对 9 个扇形做单因素 ANOVA，显著后再做多重比较并标 CLD 字母
  （ANOVA 不显著按规范不做事后比较，整层不标字母）。

运行：python scripts/error_radial_stacked_bar.py
"""

from __future__ import annotations

from itertools import combinations
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from PIL import Image
from scipy import stats

# ---------------------------------------------------------------- 路径与开关
ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "charts" / "radar_polar" / "误差环状分组堆积柱状图.xlsx"
OUT_STEM = ROOT / "误差环状分组堆积柱状图"
OUT_TAB = ROOT / "误差环状分组堆积柱状图_统计结果.xlsx"

POSTHOC = "lsd"  # "lsd" | "tukey" | "scheffe"（ANOVA 显著时才用得上）
ALPHA = 0.05
LABELS = "auto"  # "auto"：该层 ANOVA 显著才标字母；True 强制标注；False 不标

CC_COLORS = {"cc1": "#C08F5E", "cc2": "#8E3A9E", "cc3": "#5F6FC0"}
# 误差棒用同色系深色，长须越过上层时也能看出归属
ERR_COLORS = {"cc1": "#7A4E22", "cc2": "#4E1A5C", "cc3": "#2C3877"}
ERR_COLOR_DEFAULT = "#2A2A2A"
CENTER_HOLE = 2.0  # 中心孔半径（数据单位）
SLOT_DEG = 40.0  # 每个扇形槽的角度
BAR_DEG = 34.0  # 柱体占用角度（留 6° 间隙）
CAP_DEG = 2.0  # 误差棒帽半宽（角度）

plt.rcParams.update(
    {
        "font.family": ["Arial", "DejaVu Sans"],
        "font.size": 9,
        "axes.linewidth": 0.8,
        "figure.facecolor": "white",
        "savefig.facecolor": "white",
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "svg.fonttype": "none",
    }
)


# ------------------------------------------------------------------ 统计工具
def anova_oneway(groups: list[np.ndarray]) -> tuple[float, float]:
    f, p = stats.f_oneway(*groups)
    return float(f), float(p)


def pairwise_pvalues(groups: list[np.ndarray], method: str) -> np.ndarray:
    """返回 k×k 的 p 值矩阵（对称，对角线为 1）。"""
    k = len(groups)
    n = np.array([len(g) for g in groups], float)
    m = np.array([g.mean() for g in groups])
    v = np.array([g.var(ddof=1) for g in groups])
    pmat = np.ones((k, k))
    df_w = n.sum() - k
    mse = float(((n - 1) * v).sum() / df_w)
    if method == "lsd":
        for i, j in combinations(range(k), 2):
            se = np.sqrt(mse * (1 / n[i] + 1 / n[j]))
            pmat[i, j] = pmat[j, i] = 2 * (1 - stats.t.cdf(abs(m[i] - m[j]) / se, df_w))
    elif method == "tukey":
        pmat = np.asarray(stats.tukey_hsd(*groups).pvalue)
    elif method == "scheffe":
        for i, j in combinations(range(k), 2):
            se = np.sqrt(mse * (1 / n[i] + 1 / n[j]))
            t = abs(m[i] - m[j]) / se
            pmat[i, j] = pmat[j, i] = 1 - stats.f.cdf(t**2 / (k - 1), k - 1, df_w)
    else:
        raise ValueError(method)
    return pmat


def cld_letters(pmat: np.ndarray, alpha: float) -> list[str]:
    """紧凑字母显示：用不显著图的极大团（Bron–Kerbosch）分配字母。"""
    k = pmat.shape[0]
    adj = [set(j for j in range(k) if j != i and pmat[i, j] >= alpha) for i in range(k)]
    cliques: list[set[int]] = []

    def bron_kerbosch(r: set[int], pset: set[int], xset: set[int]) -> None:
        if not pset and not xset:
            cliques.append(set(r))
            return
        pivot = max(pset | xset, key=lambda u: len(adj[u] & pset), default=None)
        cand = pset - (adj[pivot] if pivot is not None else set())
        for v in list(cand):
            bron_kerbosch(r | {v}, pset & adj[v], xset & adj[v])
            pset.discard(v)
            xset.add(v)

    bron_kerbosch(set(), set(range(k)), set())

    cliques = [c for c in cliques if len(c) > 1]
    covered = set().union(*cliques) if cliques else set()
    cliques += [{i} for i in range(k) if i not in covered]
    cliques.sort(key=lambda c: (-len(c), min(c)))

    letters = ["" for _ in range(k)]
    for idx, clique in enumerate(cliques):
        ch = chr(ord("a") + idx % 26)
        for i in clique:
            letters[i] += ch
    return letters


# ---------------------------------------------------------------------- 绘图
def draw(
    agg: pd.DataFrame,
    l1: str,
    l2: str,
    l3: str,
    x_levels: list[str],
    t_levels: list[str],
    c_levels: list[str],
    err_col: str,
    out_stem: Path,
    letters: dict[tuple[str, str, str], str],
) -> None:
    rmax = 0.0
    err_top_max = 0.0
    for x in x_levels:
        for t in t_levels:
            rmax = max(rmax, CENTER_HOLE + agg[(agg[l1] == x) & (agg[l2] == t)]["mean"].sum())

    fig = plt.figure(figsize=(7.4, 7.4))
    ax = fig.add_subplot(111, projection="polar")
    ax.set_theta_zero_location("N")
    ax.set_theta_direction(-1)

    for xi, x in enumerate(x_levels):
        for ti, t in enumerate(t_levels):
            slot = xi * len(t_levels) + ti
            theta_c = np.deg2rad(slot * SLOT_DEG + SLOT_DEG / 2)
            bottom = CENTER_HOLE
            for cc in c_levels:
                row = agg[(agg[l1] == x) & (agg[l2] == t) & (agg[l3] == cc)]
                if row.empty:
                    continue
                h = float(row["mean"].iloc[0])
                e = float(row[err_col].iloc[0])
                ax.bar(
                    theta_c,
                    h,
                    width=np.deg2rad(BAR_DEG),
                    bottom=bottom,
                    color=CC_COLORS.get(cc, "#999999"),
                    edgecolor="white",
                    linewidth=0.7,
                    zorder=3,
                )
                # 误差棒手工绘制（极坐标 errorbar 的帽会跨点连线）：层顶向上的径向线段 + 上帽
                # 单侧绘制，避免下端穿入下一层柱体造成误读
                r_top = bottom + h
                upper = r_top + e
                err_top_max = max(err_top_max, upper)
                ec = ERR_COLOR_DEFAULT
                ax.plot([theta_c, theta_c], [r_top, upper], color=ec, linewidth=0.8,
                        solid_capstyle="butt", zorder=4)
                ax.plot([theta_c - np.deg2rad(CAP_DEG), theta_c + np.deg2rad(CAP_DEG)], [upper, upper],
                        color=ec, linewidth=1.0, solid_capstyle="butt", zorder=4)
                if (x, t, cc) in letters:
                    ax.text(theta_c, upper + rmax * 0.03, letters[(x, t, cc)], ha="center",
                            va="bottom", fontsize=7.2, color="#1F1F1F", zorder=6)
                bottom += h

    # 网格与半径范围（上限含误差棒，避免出界）
    r_lim = max(rmax, err_top_max) * 1.05
    ax.set_yticks(np.arange(5, np.ceil(r_lim / 5.0) * 5 + 0.1, 5))
    ax.set_yticklabels([])
    ax.set_ylim(0, r_lim * 1.16)
    ax.grid(True, axis="y", color="#BDBDBD", linestyle=(0, (4, 4)), linewidth=0.7, zorder=0)
    ax.grid(False, axis="x")
    ax.set_xticks([])
    ax.spines["polar"].set_visible(False)

    # 二级分类标签（外圈）与一级分类标签（更大半径、区块中心）
    for xi in range(len(x_levels)):
        for ti, t in enumerate(t_levels):
            theta_c = np.deg2rad((xi * len(t_levels) + ti) * SLOT_DEG + SLOT_DEG / 2)
            ax.text(theta_c, r_lim * 1.02, t, ha="center", va="center", fontsize=9.5, color="#1A1A1A")
    for xi, x in enumerate(x_levels):
        theta_c = np.deg2rad(xi * len(t_levels) * SLOT_DEG + len(t_levels) * SLOT_DEG / 2)
        ax.text(theta_c, r_lim * 1.135, x, ha="center", va="center", fontsize=11,
                fontweight="bold", color="#1A1A1A")
        if 0 < xi:
            ax.plot([np.deg2rad(xi * len(t_levels) * SLOT_DEG)] * 2, [CENTER_HOLE, r_lim * 1.06],
                    color="#C8C8C8", linewidth=0.7, linestyle=(0, (3, 3)), zorder=1)

    handles = [Patch(facecolor=CC_COLORS.get(cc, "#999999"), edgecolor="white", label=cc) for cc in c_levels]
    handles.append(Line2D([], [], color="#2A2A2A", linewidth=0.85,
                          label=f"Error bar (+1 {err_col.upper()})"))
    fig.legend(handles=handles, loc="lower center", ncol=len(handles), frameon=False, fontsize=9,
               handlelength=1.1, handleheight=0.9, columnspacing=1.2, bbox_to_anchor=(0.5, 0.012))

    fig.subplots_adjust(left=0.02, right=0.98, top=0.98, bottom=0.09)
    out_stem.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(f"{out_stem}.png", dpi=300)
    fig.savefig(f"{out_stem}.pdf")
    fig.savefig(f"{out_stem}.svg")
    fig.savefig(f"{out_stem}.tif", dpi=300, pil_kwargs={"compression": "tiff_lzw"})
    plt.close(fig)

    for suffix, kw in ((".png", {"dpi": (300, 300)}), (".tif", {"compression": "tiff_lzw", "dpi": (300, 300)})):
        with Image.open(f"{out_stem}{suffix}") as im:
            if im.mode != "RGB":
                im.convert("RGB").save(f"{out_stem}{suffix}", **kw)


# ---------------------------------------------------------------------- 主流程
def main() -> None:
    df = pd.read_excel(DATA)
    df = df.rename(columns={c: c.strip() for c in df.columns})
    l1, l2, l3, val = df.columns[0], df.columns[1], df.columns[2], df.columns[3]
    df[val] = pd.to_numeric(df[val], errors="coerce")
    df = df.dropna(subset=[l1, l2, l3, val])

    x_levels = list(dict.fromkeys(df[l1]))
    t_levels = list(dict.fromkeys(df[l2]))
    c_levels = list(dict.fromkeys(df[l3]))

    agg = (
        df.groupby([l1, l2, l3])[val]
        .agg(["mean", "std", "count"])
        .reset_index()
        .rename(columns={"std": "sd", "count": "n"})
    )
    agg["se"] = agg["sd"] / np.sqrt(agg["n"])

    # 每层 CC 内 9 个扇形（XX×TT）的单因素 ANOVA + 事后比较
    stat_rows: list[dict] = []
    letters: dict[tuple[str, str, str], str] = {}
    for cc in c_levels:
        cells = [(x, t) for x in x_levels for t in t_levels]
        groups = [df[(df[l1] == x) & (df[l2] == t) & (df[l3] == cc)][val].to_numpy(float) for x, t in cells]
        f_stat, p_anova = anova_oneway(groups)
        stat_rows.append({"层": cc, "ANOVA F": f_stat, "ANOVA p": p_anova, "组数": len(groups)})

        use_letters = (p_anova < ALPHA) if LABELS == "auto" else bool(LABELS)
        if use_letters:
            pmat = pairwise_pvalues(groups, POSTHOC)
            for (x, t), s in zip(cells, cld_letters(pmat, ALPHA), strict=True):
                letters[(x, t, cc)] = s
            for i, j in combinations(range(len(cells)), 2):
                stat_rows.append({
                    "层": cc,
                    "比较": f"{cells[i][0]}/{cells[i][1]} vs {cells[j][0]}/{cells[j][1]}",
                    "p": pmat[i, j],
                })

    draw(agg, l1, l2, l3, x_levels, t_levels, c_levels, "sd", OUT_STEM, letters)
    draw(agg, l1, l2, l3, x_levels, t_levels, c_levels, "se", OUT_STEM.with_name(OUT_STEM.name + "_标准误"), letters)

    # ------------------------------------------------------------ 统计结果表
    with pd.ExcelWriter(OUT_TAB) as xw:
        agg.rename(columns={"mean": "均值", "sd": "标准差", "n": "例数"})[
            [l1, l2, l3, "例数", "均值", "标准差", "se"]
        ].to_excel(xw, sheet_name="分组统计", index=False)
        pd.DataFrame(stat_rows).to_excel(xw, sheet_name="检验结果", index=False)

    print(f"n = {len(df)}  分组 = {len(agg)}  扇形 = {len(x_levels) * len(t_levels)}")
    for row in stat_rows:
        if "ANOVA F" in row:
            print(f"{row['层']}: F={row['ANOVA F']:.3f}  p={row['ANOVA p']:.4f}")
    print("字母标注:", letters if letters else "无（各层 ANOVA 均不显著）")
    print("saved:", f"{OUT_STEM}.[png|pdf|svg|tif]", f"{OUT_STEM}_标准误.[png|pdf|svg|tif]", OUT_TAB, sep="\n  ")


if __name__ == "__main__":
    main()
