"""甲基化差异分析（DMP）火山图：把 Δβ / −log10(FDR) 画出投稿级版式。

为什么单独一个模块
------------------
``viz.plots`` 里的通用火山图是给表达谱用的（横轴 log2FC、阈值折半），
DNA 甲基化的语义完全不同：

* 横轴是 **Δβ**（两组平均 β 之差，取值 −1…1，常用阈值 0.1），
* 纵轴通常是 **−log10(FDR)**，不是原始 p，
* 显著但未过 Δβ 阈值的点要单独成色（否则图上看不出"显著但变化小"这一层）。

CMS / SangerBox 那类在线工具把这五类配色（Not / Down / lightblue / lightred / Up）
做成了事实标准，审稿人也习惯。本模块按同一口径实现，并把样式参数（字号、
字体、点径、网格、图例位置、画布尺寸、边距、轴范围）全部外置，
方便按目标期刊要求一键重排，而不是改代码。

五类判定（阈值 ``|Δβ| = delta_cut``、``padj = q_cut``）
---------------------------------------------------------
===========  ==========================  ==========================
类别          条件                         含义
===========  ==========================  ==========================
Not          padj > q_cut                 不显著
Down         padj ≤ q_cut 且 Δβ ≤ −cut    显著低甲基化（深色）
lightblue    padj ≤ q_cut 且 −cut < Δβ < 0 显著、但变化未过阈值
lightred     padj ≤ q_cut 且 0 < Δβ < cut  显著、但变化未过阈值
Up           padj ≤ q_cut 且 Δβ ≥ cut    显著高甲基化（深色）
===========  ==========================  ==========================

统计口径
--------
默认 Welch t + Benjamini-Hochberg，与前端 ``om_engine.js`` 的实现一致，
同一条命令与网页点出来的图应当对得上。β 是 0–1 的比例，t 检验属于近似；
需要更严格时用 ``method="mvalue"``（先做 M = log2(β/(1−β)) 转换再检验，
即 limma 的常用做法），并把两种阈值下的 DMP 数都写进论文，作为敏感性分析。

已知边界
--------
* 不做 limma 的 moderated t（经验贝叶斯方差收缩），样本量小时 p 会偏保守；
  正式投稿建议在 R 里跑 limma 复核一遍关键 DMP。
* 不做基因组坐标与注释（chr:pos、基因名、CpG 岛关系），本模块只吃 CpG 名。
* 不替用户决定阈值；默认 0.1 / 0.05 只是文献惯例，需结合数据分布自证。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np
import pandas as pd

from ..core.io import style as _style

__all__ = [
    "VolcanoStyle",
    "dmp_from_beta",
    "classify_dmp",
    "dmp_volcano",
    "load_beta_matrix",
    "simulate_beta",
    "save_volcano",
]


# ---------------------------------------------------------------------------
# 样式：与在线工具的「图形设置」面板一一对应
# ---------------------------------------------------------------------------
@dataclass
class VolcanoStyle:
    """火山图外观参数。全部有默认值，按需覆盖即可。

    尺寸以 **像素** 给出（按 100 px/inch 折算物理尺寸），这样从网页面板抄过来
    的数字可以直接用；导出 300/600 dpi 时物理尺寸不变，只是像素更密。
    """

    # 画布
    width_px: int = 720
    height_px: int = 560
    pad_top: int = 10
    pad_bottom: int = 10
    pad_left: int = 10
    pad_right: int = 20

    # 文本
    font_family: str = "Arial"        # Arial / Times New Roman / Calibri / 微软雅黑…
    title: str = ""                   # 空=不在图内画标题（期刊惯例：标题写进图注）
    title_auto: bool = False          # True=空标题时自动生成「组A vs 组B：差异甲基化」
    title_size: float = 11.0
    title_color: str = "#1c2230"
    title_bold: bool = True
    axis_label_size: float = 10.0
    tick_size: float = 9.0
    legend_size: float = 9.0
    annot_size: float = 7.5

    # 轴
    xlab: str = "Delta Beta"
    ylab: str = "-log10(FDR)"
    x_min: float | None = None
    x_max: float | None = None
    y_min: float = 0.0
    y_max: float | None = None
    y_cap: float = 40.0               # FDR 下溢（p=0）时纵轴封顶，避免 300 把图撑爆
    x_tick_angle: float = 0.0
    grid_x: bool = False
    grid_y: bool = True

    # 散点
    point_size: float = 0.0           # 面积（pt²）；0=按点数自适应（2 万点时 11 会糊成一片）
    alpha_not: float = 0.45
    alpha_sig: float = 0.85

    # 图例
    legend_show: bool = True
    legend_loc: str = "outside right"  # outside right（默认，不挡点）/ auto / upper right / upper left / lower right / lower left
    legend_frame: bool = True
    legend_counts: bool = True        # 图例里带各类计数

    # 标注
    annotate_top: int = 3             # 每侧标注最显著的 CpG 数，0 = 不标

    # 配色（默认对齐 CNSknowall / CMS 的成图习惯）
    colors: dict = field(default_factory=lambda: {
        "ns": "#bdbdbd",
        "down": "#2f6fbf",
        "lightblue": "#9dc3e6",
        "lightred": "#f2a679",
        "up": "#d43a1e",
    })
    # 阈值线、坐标轴、网格
    line_color: str = "#7d8797"
    axis_color: str = "#3c4657"
    grid_color: str = "#eef1f7"


# ---------------------------------------------------------------------------
# 读数据
# ---------------------------------------------------------------------------
_DUP_SUFFIX = r"([_\-.\s](?:rep|r)?\d+)$"


def _group_from_name(name: str) -> str:
    """从样本名推分组：``Tumor3`` / ``Tumor_rep2`` → ``Tumor``。

    与前端 ``deriveGroups`` 同一规则，保证网页与命令行画同一张图。
    """
    import re

    s = str(name)
    m = re.search(_DUP_SUFFIX, s, flags=re.IGNORECASE)
    if m:
        return s[: m.start()] or s
    stripped = re.sub(r"\d+$", "", s)
    return stripped or s


def load_beta_matrix(
    path: str | Path,
    groups: Mapping[str, str] | None = None,
    sep: str | None = None,
    beta_check: bool = True,
    group_col: str | None = None,
) -> tuple[pd.DataFrame, dict[str, str]]:
    """读 β 矩阵（行 = CpG，列 = 样本，值 0–1）。

    返回 ``(beta, group_map)``。``groups`` 显式给定时优先；否则从列名推。
    缺省分隔符按「制表符多则 tab，否则逗号」自动判定，并吃掉 Excel 的 BOM。
    ``beta_check=False`` 时不校验 0–1，用于把同一套流程套到 log2 强度矩阵上
    （此时横轴含义变成均值差，不是 Δβ，图注必须相应改写）。
    """
    p = Path(path)
    if sep is None:
        head = p.read_text(encoding="utf-8-sig", errors="replace").split("\n", 1)[0]
        sep = "\t" if head.count("\t") >= head.count(",") else ","
    if group_col:
        # 「样本 × 特征 + 一列分组」的常见临床/组学表：转成「特征 × 样本」
        raw = pd.read_csv(p, sep=sep, encoding="utf-8-sig")
        if group_col not in raw.columns:
            raise ValueError(f"表里没有分组列 {group_col!r}，现有列：{list(raw.columns)[:8]}")
        id_col = raw.columns[0]
        num = raw.drop(columns=[id_col, group_col]).apply(pd.to_numeric, errors="coerce")
        keep = [c for c in num.columns if num[c].notna().any()]
        beta = num[keep].T
        beta.columns = raw[id_col].astype(str).to_numpy()
        beta = beta.dropna(axis=0, how="all")
        if beta.empty:
            raise ValueError(f"{p} 转置后没有可用的数值特征")
        gmap = {str(a): str(b) for a, b in zip(raw[id_col], raw[group_col])}
        return beta, gmap

    df = pd.read_csv(p, sep=sep, index_col=0, encoding="utf-8-sig")
    df = df.apply(pd.to_numeric, errors="coerce")
    df = df.dropna(axis=0, how="all")
    if df.empty:
        raise ValueError(f"{p} 里没有可用的数值列")
    if beta_check:
        # 用 numpy 逐行判范围：pandas 3.x 里 bool DataFrame 索引会触发对齐，
        # 把不匹配的位置填成 NaN，看起来「400 行越界」其实一行都没越界。
        v = df.to_numpy(dtype=float)
        with np.errstate(invalid="ignore"):
            over = np.where(np.isfinite(v),
                            (v < -1e-6) | (v > 1 + 1e-6), False).any(axis=1)
        if over.any():
            raise ValueError(
                f"{int(over.sum())} 行数值超出 0–1，不像 β 矩阵。"
                "若这是 M 值或 log2 强度，请加 --generic（横轴按均值差处理）"
                "或改用 viz.plots 的通用火山图。"
            )
    gmap = dict(groups) if groups else {c: _group_from_name(c) for c in df.columns}
    missing = [c for c in df.columns if c not in gmap]
    if missing:
        raise ValueError(f"这些样本没有分组：{missing[:5]}")
    return df, gmap


# ---------------------------------------------------------------------------
# 统计
# ---------------------------------------------------------------------------
def _bh(p: np.ndarray) -> np.ndarray:
    """Benjamini-Hochberg FDR，返回与输入同序的 q 值。"""
    p = np.asarray(p, dtype=float)
    n = p.size
    q = np.full(n, np.nan)
    ok = np.flatnonzero(np.isfinite(p))
    if ok.size == 0:
        return q
    ps = p[ok]
    order = np.argsort(ps)
    ranked = ps[order]
    m = ranked.size
    adj = ranked * m / np.arange(1, m + 1)
    adj = np.minimum.accumulate(adj[::-1])[::-1]
    out = np.empty(m, dtype=float)
    out[order] = np.clip(adj, 0, 1)
    q[ok] = out
    return q


def _welch(a: np.ndarray, b: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """逐行 Welch t 检验，返回 ``(t, df)``。方差为 0 时 t 记 0、df 记 1。"""
    na, nb = a.shape[1], b.shape[1]
    ma, mb = a.mean(axis=1), b.mean(axis=1)
    va = a.var(axis=1, ddof=1) / na
    vb = b.var(axis=1, ddof=1) / nb
    se = np.sqrt(va + vb)
    t = np.zeros_like(ma)
    np.divide(mb - ma, se, out=t, where=se > 0)
    num = (va + vb) ** 2
    den = np.zeros_like(num)
    with np.errstate(divide="ignore", invalid="ignore"):
        if na > 1:
            den += np.where(va > 0, va**2 / (na - 1), 0.0)
        if nb > 1:
            den += np.where(vb > 0, vb**2 / (nb - 1), 0.0)
        df = np.where(den > 0, num / den, 1.0)
    return t, df


def _p_two_sided(t: np.ndarray, df: np.ndarray) -> np.ndarray:
    from scipy import stats

    p = 2 * stats.t.sf(np.abs(t), df)
    return np.clip(np.where(np.isfinite(p), p, 1.0), 0.0, 1.0)


def dmp_from_beta(
    beta: pd.DataFrame,
    groups: Mapping[str, str],
    ref: str,
    alt: str,
    method: str = "welch",
    log2: bool = False,
) -> pd.DataFrame:
    """β 矩阵 → DMP 表（CpG、均值、Δβ、p、padj）。

    ``log2=True`` 先做 log2(x+1) 转换，用于「原始强度/浓度」而不是 β 的场景
    （不转换时量级差异会让 t 统计量下溢，p 全变 0）。

    ``method="welch"``：直接对 β 做 Welch t（与网页端一致）；
    ``method="mvalue"``：先转 M 值再检验，避免比例数据的方差-均值耦合。
    """
    cols = list(beta.columns)
    i_ref = [c for c in cols if groups.get(c) == ref]
    i_alt = [c for c in cols if groups.get(c) == alt]
    if len(i_ref) < 2 or len(i_alt) < 2:
        raise ValueError(f"每组至少 2 个样本（{ref} {len(i_ref)} 个、{alt} {len(i_alt)} 个）")

    b = beta.to_numpy(dtype=float)
    if log2:
        b = np.log2(np.clip(b, 0, None) + 1.0)
    a_ref, a_alt = b[:, [cols.index(c) for c in i_ref]], b[:, [cols.index(c) for c in i_alt]]

    delta = np.nanmean(a_alt, axis=1) - np.nanmean(a_ref, axis=1)
    if method == "mvalue":
        eps = 1e-3
        to_m = lambda x: np.log2(np.clip(x, eps, 1 - eps) / (1 - np.clip(x, eps, 1 - eps)))
        t, df = _welch(to_m(a_ref), to_m(a_alt))
    elif method == "welch":
        t, df = _welch(a_ref, a_alt)
    else:
        raise ValueError(f"method 只支持 welch / mvalue，收到 {method!r}")

    p = _p_two_sided(t, df)
    out = pd.DataFrame({
        "CpG": beta.index.astype(str),
        "mean_ref": np.nanmean(a_ref, axis=1),
        "mean_alt": np.nanmean(a_alt, axis=1),
        "delta_beta": delta,
        "t": t,
        "p": p,
        "padj": _bh(p),
        "n_ref": len(i_ref),
        "n_alt": len(i_alt),
    })
    out["direction"] = np.where(out["delta_beta"] > 0, "hyper", "hypo")
    out.attrs.update(ref=ref, alt=alt, method=method,
                     contrast=f"{alt} vs {ref}")
    return out.sort_values("padj", kind="mergesort").reset_index(drop=True)


def classify_dmp(
    dmp: pd.DataFrame,
    delta_cut: float = 0.1,
    q_cut: float = 0.05,
    delta_col: str = "delta_beta",
    q_col: str = "padj",
) -> np.ndarray:
    """按「显著 × 方向 × 是否过 Δβ 阈值」打五类标签。"""
    d = pd.to_numeric(dmp[delta_col], errors="coerce").to_numpy()
    q = pd.to_numeric(dmp[q_col], errors="coerce").to_numpy()
    sig = np.isfinite(q) & (q <= q_cut)
    cls = np.full(d.shape, "ns", dtype=object)
    cls[sig & (d <= -delta_cut)] = "down"
    cls[sig & (d > -delta_cut) & (d < 0)] = "lightblue"
    cls[sig & (d > 0) & (d < delta_cut)] = "lightred"
    cls[sig & (d >= delta_cut)] = "up"
    return cls


# ---------------------------------------------------------------------------
# 画图
# ---------------------------------------------------------------------------
def _nice_ticks(lo: float, hi: float, n: int = 5) -> np.ndarray:
    """对 [lo, hi] 取好看刻度（1/2/5×10^k）。"""
    if not np.isfinite(lo) or not np.isfinite(hi):
        return np.array([0.0, 1.0])
    if hi <= lo:
        hi = lo + 1
    raw = (hi - lo) / max(n - 1, 1)
    mag = 10 ** np.floor(np.log10(raw)) if raw > 0 else 1
    k = raw / mag
    step = (10 if k >= 7.5 else 5 if k >= 3.5 else 2 if k >= 1.5 else 1) * mag
    start = np.floor(lo / step) * step
    ticks = np.arange(start, hi + step * 0.5, step)
    return ticks[(ticks >= lo - step * 1e-9) & (ticks <= hi + step * 1e-9)]


def _fmt(v: float) -> str:
    """刻度文本：去掉负零、按量级取小数位。"""
    if abs(v) < 1e-9:
        return "0"
    if abs(v) >= 100:
        return f"{v:.0f}"
    if abs(v) >= 1:
        return f"{v:g}"
    return f"{v:.2f}".rstrip("0").rstrip(".")


def _emptiest_corner(
    d: np.ndarray, y: np.ndarray,
    x_lo: float, x_hi: float, y_lo: float, y_hi: float, n: int,
) -> str:
    """四个角里选点最少的一个放图例；都挤则挪到绘图区外右侧。

    火山图右上角恰好是显著点最密的地方，直接把图例钉在 ``upper right``
    会压住最该看清的点。这里按实际数据分布选角，是这张图最常被忽略的一步。
    """
    if n == 0:
        return "upper right"
    xm = x_lo + (x_hi - x_lo) * 0.35
    ym = y_lo + (y_hi - y_lo) * 0.65
    zones = {
        "upper right": (d >= xm) & (y >= ym),
        "upper left": (d <= xm) & (y >= ym),
        "lower right": (d >= xm) & (y <= ym),
        "lower left": (d <= xm) & (y <= ym),
    }
    counts = {k: int(v.sum()) for k, v in zones.items()}
    best = min(counts, key=counts.get)
    # 最空的角也塞了超过 6% 的点 → 图例放外面，宁可用横向空间也不挡数据
    return best if counts[best] <= max(3, int(n * 0.06)) else "outside right"


def dmp_volcano(
    dmp: pd.DataFrame | None = None,
    *,
    beta: pd.DataFrame | None = None,
    groups: Mapping[str, str] | None = None,
    ref: str | None = None,
    alt: str | None = None,
    method: str = "welch",
    delta_cut: float = 0.1,
    q_cut: float = 0.05,
    delta_col: str = "delta_beta",
    q_col: str = "padj",
    label_col: str | None = None,
    style: VolcanoStyle | None = None,
    ax=None,
):
    """画 DMP 火山图。给 ``dmp`` 或给 ``beta + groups`` 二选一。

    Parameters
    ----------
    dmp
        已算好的 DMP 表，至少含 Δβ 列与 padj 列（列名可用 ``delta_col`` /
        ``q_col`` 指定）。
    beta, groups, ref, alt, method
        直接给 β 矩阵时内部调 :func:`dmp_from_beta`。
    delta_cut, q_cut
        阈值。Δβ 默认 0.1，FDR 默认 0.05。
    style
        外观参数，见 :class:`VolcanoStyle`。
    ax
        传轴则画在给定轴上（便于拼图），否则新建 figure。

    Returns
    -------
    dict
        ``{"ax", "fig", "summary", "dmp", "labels"}``，``summary`` 含五类计数
        与阈值，可直接写进图注。
    """
    st = style or VolcanoStyle()
    if dmp is None:
        if beta is None or groups is None:
            raise ValueError("要么给 dmp 表，要么给 beta 矩阵 + groups")
        if ref is None or alt is None:
            levels = list(dict.fromkeys(groups.values()))
            if len(levels) < 2:
                raise ValueError("分组少于 2 组，无法比较")
            ref, alt = levels[0], levels[1]
        dmp = dmp_from_beta(beta, groups, ref, alt, method=method)
    else:
        dmp = dmp.copy()

    lab = label_col or ("CpG" if "CpG" in dmp.columns else dmp.columns[0])
    d = pd.to_numeric(dmp[delta_col], errors="coerce").to_numpy()
    q = pd.to_numeric(dmp[q_col], errors="coerce").to_numpy()
    keep = np.isfinite(d) & np.isfinite(q) & (q >= 0)
    dmp, d, q = dmp[keep].reset_index(drop=True), d[keep], q[keep]
    if dmp.empty:
        raise ValueError("没有可画的点：Δβ 或 padj 全是缺失/0")

    y_raw = -np.log10(np.clip(q, 1e-300, 1.0))
    y = np.minimum(y_raw, st.y_cap)
    cls = classify_dmp(dmp, delta_cut, q_cut, delta_col=delta_col, q_col=q_col)

    # 字体：用户指定的拉丁字体排第一，中文字体自动兜底（否则「高甲基化」会画成方框）
    plt = _style({"font.size": st.tick_size, "axes.linewidth": 0.9})
    if st.font_family:
        from matplotlib import font_manager as fm

        from ..core.fonts import font_stack

        have = {f.name for f in fm.fontManager.ttflist}
        stack = ([st.font_family] if st.font_family in have else []) + font_stack("zh")
        plt.rcParams["font.family"] = list(dict.fromkeys(stack))
    if ax is None:
        fig, ax = plt.subplots(figsize=(st.width_px / 100, st.height_px / 100), dpi=100)
        own = True
    else:
        fig, own = ax.figure, False

    # 要标 CpG 名就得在两侧留出写字的位置，否则最外侧的标注会被坐标轴裁掉
    pad_x = 1.14 if st.annotate_top > 0 else 1.05
    x_lo = st.x_min if st.x_min is not None else min(d.min(), -delta_cut) * pad_x
    x_hi = st.x_max if st.x_max is not None else max(d.max(), delta_cut) * pad_x
    y_hi = st.y_max if st.y_max is not None else max(y.max() * 1.04, -np.log10(q_cut) * 1.2)

    if st.grid_y:
        for t in _nice_ticks(st.y_min, y_hi, 5):
            ax.axhline(t, color=st.grid_color, lw=0.8, zorder=0)
    if st.grid_x:
        for t in _nice_ticks(x_lo, x_hi, 6):
            ax.axvline(t, color=st.grid_color, lw=0.8, zorder=0)

    # 阈值线：先画，点压在上面
    for v in (-delta_cut, delta_cut):
        ax.axvline(v, color=st.line_color, lw=0.8, ls=(0, (4, 3)), zorder=1)
    ax.axhline(-np.log10(q_cut), color=st.line_color, lw=0.8, ls=(0, (4, 3)), zorder=1)

    order = ["ns", "lightblue", "lightred", "down", "up"]
    base = st.point_size if st.point_size and st.point_size > 0 else (
        11.0 if d.size <= 2000 else 6.5 if d.size <= 8000 else 4.2)
    sizes = {"ns": base * 0.8, "lightblue": base, "lightred": base,
             "down": base * 1.25, "up": base * 1.25}
    alphas = {k: (st.alpha_not if k == "ns" else st.alpha_sig) for k in order}
    for k in order:
        m = cls == k
        if not m.any():
            continue
        ax.scatter(d[m], y[m], s=sizes[k], c=st.colors[k], alpha=alphas[k],
                   linewidths=0, zorder=3 if k != "ns" else 2, rasterized=True)

    ax.set_xlim(x_lo, x_hi)
    ax.set_ylim(st.y_min, y_hi)
    ax.set_xticks(_nice_ticks(x_lo, x_hi, 6))
    ax.set_yticks(_nice_ticks(st.y_min, y_hi, 5))
    ax.set_xticklabels([_fmt(v) for v in ax.get_xticks()],
                       fontsize=st.tick_size, rotation=st.x_tick_angle,
                       ha="right" if st.x_tick_angle else "center")
    ax.set_yticklabels([_fmt(v) for v in ax.get_yticks()], fontsize=st.tick_size)
    ax.set_xlabel(st.xlab, fontsize=st.axis_label_size, color=st.axis_color)
    ax.set_ylabel(st.ylab, fontsize=st.axis_label_size, color=st.axis_color)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(st.axis_color)
        ax.spines[side].set_linewidth(0.9)
    ax.tick_params(colors=st.axis_color, width=0.8, length=3.5)

    counts = {k: int((cls == k).sum()) for k in order}
    title = st.title
    if not title and st.title_auto:
        contrast = dmp.attrs.get("contrast", "")
        title = f"{contrast}：差异甲基化" if contrast else "差异甲基化"
    if title:
        ax.set_title(title, fontsize=st.title_size, color=st.title_color,
                     loc="left", pad=10, fontweight="bold" if st.title_bold else "normal")

    if st.legend_show:
        names = {
            "ns": "Not", "down": "Down", "lightblue": "lightblue",
            "lightred": "lightred", "up": "Up",
        }
        handles = [
            plt.Line2D([], [], ls="", marker="o", ms=np.sqrt(sizes[k]) * 0.85,
                       mfc=st.colors[k], mec="none",
                       label=(f"{names[k]} {counts[k]}" if st.legend_counts else names[k]))
            for k in order
        ]
        loc = st.legend_loc
        if loc == "auto":
            loc = _emptiest_corner(d, y, x_lo, x_hi, st.y_min, y_hi, d.size)
        frame_on = st.legend_frame and loc != "outside right"
        kw: dict[str, Any] = dict(fontsize=st.legend_size, frameon=frame_on,
                                  handletextpad=0.35, labelspacing=0.35,
                                  borderpad=0.35)
        if frame_on:
            kw.update(facecolor="white", edgecolor="#e6e9f0", framealpha=0.92)
        if loc == "outside right":
            ax.legend(handles=handles, loc="upper left", bbox_to_anchor=(1.01, 1.0), **kw)
        else:
            ax.legend(handles=handles, loc=loc, **kw)

    if own:
        fig.subplots_adjust(
            left=st.pad_left / 100 + 0.10,
            right=1 - st.pad_right / 100 - (0.20 if st.legend_loc == "outside right" else 0.02),
            bottom=st.pad_bottom / 100 + 0.10,
            top=1 - st.pad_top / 100 - 0.06,
        )

    # 标注放在图例之后画：先知道图例占了哪块区域，才能跳过被它压住的位点
    labels: list[tuple[str, float, float]] = []
    if st.annotate_top > 0:
        names = dmp[lab].astype(str).to_numpy()
        gap = (y_hi - st.y_min) * 0.075
        dx = (x_hi - x_lo) * 0.035
        bb = None
        leg = ax.get_legend()
        if leg is not None and st.legend_loc != "outside right":
            try:
                fig.canvas.draw()
                bb = leg.get_window_extent().transformed(ax.transData.inverted())
            except Exception:
                bb = None
        for sel, ha in ((cls == "up", "left"), (cls == "down", "right")):
            idx = np.flatnonzero(sel)
            if idx.size == 0:
                continue
            rank = idx[np.lexsort((-np.abs(d[idx]), q[idx]))][: st.annotate_top]
            placed = None
            for i in sorted(rank, key=lambda k: -y[k]):
                if bb is not None and bb.contains(d[i], y[i]):
                    continue        # 被图例盖住，宁可不标
                ty = y[i] if placed is None else min(y[i], placed - gap)
                placed = ty
                # 贴边的点把文字朝里放，否则最外侧的标签会被坐标轴裁掉
                frac = (d[i] - x_lo) / (x_hi - x_lo or 1)
                ha_i, off = ha, (dx if ha == "left" else -dx)
                if frac < 0.09:
                    ha_i, off = "left", dx
                elif frac > 0.91:
                    ha_i, off = "right", -dx
                # 文字往外挪，留一条细引线回到原点：点密时靠引线消歧义
                ax.annotate(names[i], xy=(d[i], y[i]),
                            xytext=(d[i] + off, ty),
                            textcoords="data", fontsize=st.annot_size, color="#2b3444",
                            ha=ha_i, va="center", zorder=6, clip_on=True,
                            arrowprops=dict(arrowstyle="-", color="#b0b7c3",
                                            lw=0.6, shrinkA=1, shrinkB=2))
                labels.append((names[i], float(d[i]), float(y[i])))

    summary = {
        "n_capped": int((y_raw > st.y_cap).sum()),
        "contrast": dmp.attrs.get("contrast", f"{alt} vs {ref}" if alt else ""),
        "threshold": {"delta_beta": delta_cut, "fdr": q_cut},
        "counts": counts,
        "n_total": int(dmp.shape[0]),
        "top_up": [x[0] for x in labels if x[1] > 0][: st.annotate_top],
        "top_down": [x[0] for x in labels if x[1] < 0][: st.annotate_top],
    }
    return {"ax": ax, "fig": fig, "summary": summary, "dmp": dmp, "labels": labels}


def simulate_beta(
    n_cpg: int = 20000,
    n_per_group: int = 6,
    frac_dmp: float = 0.12,
    seed: int = 42,
    ref_name: str = "Normal",
    alt_name: str = "Tumor",
) -> tuple[pd.DataFrame, dict[str, str]]:
    """生成**模拟** β 矩阵，用于验证管线与版式（不是真实数据，不得作为结果发表）。

    刻意还原 450K/850K 芯片的三个特征，否则画出来的图不像真的：

    1. β 呈 U 形（多数位点完全甲基化或完全未甲基化，中间值少）；
    2. 只有 10% 左右位点是真差异，|Δβ| 多在 0.1–0.3，少量超过 0.4；
    3. 噪声随 β 接近 0.5 而变大（比例数据的方差-均值耦合）。
    """
    rng = np.random.default_rng(seed)
    low = rng.beta(0.6, 6.0, n_cpg)
    base = np.where(rng.random(n_cpg) < 0.5, low, 1.0 - low)
    base = np.clip(base, 0.01, 0.99)

    is_dmp = rng.random(n_cpg) < frac_dmp
    sign = np.where(rng.random(n_cpg) < 0.5, -1.0, 1.0)
    mag = np.clip(rng.gamma(2.0, 0.10, n_cpg), 0.08, 0.52)
    eff = np.where(is_dmp, sign * mag, 0.0)

    sd = 0.018 + 0.055 * 4 * base * (1 - base)
    cols, gmap = [], {}
    for g, n in ((ref_name, n_per_group), (alt_name, n_per_group)):
        for k in range(1, n + 1):
            name = f"{g}{k}"
            cols.append(name)
            gmap[name] = g
    mat = np.empty((n_cpg, len(cols)))
    for j, name in enumerate(cols):
        shift = eff if gmap[name] == alt_name else 0.0
        mat[:, j] = np.clip(base + shift + rng.normal(0, sd, n_cpg), 0.0, 1.0)

    beta = pd.DataFrame(np.round(mat, 3),
                        index=[f"cg{i:08d}" for i in range(n_cpg)],
                        columns=cols)
    beta.attrs["simulated"] = True
    return beta, gmap


def save_volcano(
    result: dict,
    out_stem: str | Path,
    formats: Sequence[str] = ("png", "pdf", "tiff", "svg"),
    dpi: int = 300,
) -> dict[str, Path]:
    """按多格式保存，返回 ``{格式: 路径}``。

    PNG 用于预览，PDF/SVG 用于排版（矢量可编辑文字），TIFF 是多数投稿系统的硬要求
    （600 dpi + LZW）。
    """
    stem = Path(out_stem)
    stem.parent.mkdir(parents=True, exist_ok=True)
    fig = result["fig"]
    out: dict[str, Path] = {}
    for fmt in formats:
        fmt = fmt.lower().lstrip(".")
        target = stem.with_suffix(f".{fmt}")
        if fmt in ("tif", "tiff"):
            fig.savefig(target, dpi=max(dpi, 600), pil_kwargs={"compression": "tiff_lzw"},
                        bbox_inches="tight", pad_inches=0.02, facecolor="white")
            # 多数投稿系统只收 RGB 的 TIFF，RGBA（带透明通道）会被拒
            from PIL import Image

            Image.open(target).convert("RGB").save(
                target, dpi=(max(dpi, 600), max(dpi, 600)), compression="tiff_lzw")
        elif fmt == "pdf":
            fig.savefig(target, bbox_inches="tight", pad_inches=0.02)
        else:
            fig.savefig(target, dpi=dpi, bbox_inches="tight", pad_inches=0.02)
        out[fmt] = target
    return out
