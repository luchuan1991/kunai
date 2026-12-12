"""六种"投稿必需但缺"的图。

| 函数 | 用途 | 典型场景 |
|---|---|---|
| :func:`sankey` | 桑基图 | 患者筛选流程、治疗线转换、队列去向 |
| :func:`waterfall` | 瀑布图 | 突变频率、标志物变化排序、个体疗效 |
| :func:`network` | 网络图 | 靶点-通路、共表达、证候-症状关联 |
| :func:`clustered_heatmap` | 聚类热图 | 表达谱、标志物矩阵、影像组学特征 |
| :func:`raincloud` | 雨云图 | 两组连续变量分布（比箱线图信息更多） |
| :func:`km_with_risk_table` | KM + 风险人数表 | 生存分析标配 |

全部只用 numpy/scipy/matplotlib，配色默认 Okabe-Ito 色盲友好色板。
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..core import theme
from ..core.io import style


def _pal() -> list:
    """实时取当前主题色（``theme.use()`` 切换后立即生效）。"""
    return theme.palette()


__all__ = ["sankey", "waterfall", "network", "clustered_heatmap", "raincloud",
           "km_with_risk_table", "annotated_heatmap"]


# ---------------------------------------------------------------------------
# 桑基图
# ---------------------------------------------------------------------------
def _flows_frame(flows) -> pd.DataFrame:
    if isinstance(flows, pd.DataFrame):
        if flows.shape[1] < 3:
            raise ValueError("flows 需要三列：source、target、value")
        df = flows.iloc[:, :3].copy()
        df.columns = ["source", "target", "value"]
    elif isinstance(flows, dict):
        rows = [{"source": k[0], "target": k[1], "value": v} for k, v in flows.items()]
        df = pd.DataFrame(rows)
    else:  # [(s, t, v), ...]
        df = pd.DataFrame(list(flows), columns=["source", "target", "value"])
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    df = df.dropna(subset=["value"])
    df = df[df["value"] > 0]
    if df.empty:
        raise ValueError("没有正值流量")
    return df


def sankey(
    flows: pd.DataFrame,
    ax=None,
    node_width: float = 0.05,
    gap: float = 0.02,
    alpha: float = 0.45,
    colors=None,
    value_fmt: str = "{:.0f}",
    label_fontsize: int = 9,
    title: str = "",
):
    """多级桑基图：按有向层级**自动分列**，流宽正比于数值。

    参数
    ----
    flows : DataFrame(source, target, value) / dict[(source, target)] = value / [(s, t, v)]
    colors : ``{节点: 颜色}``；不传时按所在列取色板颜色
    value_fmt : 流量数字格式，贴在图带中部；传 ``None`` 不标注
    gap : 同列节点之间的垂直间距（占画布高度比例）

    返回
    ----
    Figure

    说明
    ----
    列数由"最长路径"推导，所以 ``筛查 → 纳入 → 训练集/验证集`` 会自动排成三列，
    不会像两列实现那样把"纳入"重复画两次。有环的流向（如治疗转换 A→B→A）会
    退化为两列——分层本身不成立，此时更建议改用 :func:`network`。
    """
    style()
    import matplotlib.pyplot as plt

    df = _flows_frame(flows)
    src_all = df["source"].astype(str).to_numpy()
    tgt_all = df["target"].astype(str).to_numpy()
    val_all = df["value"].to_numpy(dtype=float)
    names = list(dict.fromkeys(list(src_all) + list(tgt_all)))
    n = len(names)

    # ---- 分层：最长路径松弛；第 n 轮仍在变化说明有环
    level = dict.fromkeys(names, 0)
    cyclic = False
    for step in range(n):
        changed = False
        for s_, t_ in zip(src_all, tgt_all):
            if level[t_] < level[s_] + 1:
                level[t_] = level[s_] + 1
                changed = True
        if not changed:
            break
        if step == n - 1:
            cyclic = True
    if cyclic:
        srcs = set(src_all)
        level = {k: (0 if k in srcs else 1) for k in names}
    ncol = max(level.values()) + 1
    cols = [[k for k in names if level[k] == i] for i in range(ncol)]

    out_sum = df.groupby("source")["value"].sum().to_dict()
    in_sum = df.groupby("target")["value"].sum().to_dict()

    def _val(k):
        i, o = in_sum.get(k, 0.0), out_sum.get(k, 0.0)
        return o if level[k] == 0 else (i if level[k] == ncol - 1 else max(i, o))

    # ---- 竖直布局：首列按出现顺序，后续列按前驱重心排序以减少交叉
    pos, node_h = {}, {}
    for ci, col in enumerate(cols):
        if ci > 0:
            def _bary(k):
                ys = [sum(pos[s_]) / 2 for s_, t_ in zip(src_all, tgt_all)
                      if t_ == k and s_ in pos]
                return -sum(ys) / len(ys) if ys else 0.0

            col = sorted(col, key=_bary)
        total = sum(_val(k) for k in col) or 1.0
        scale = (1.0 - gap * max(len(col) - 1, 0)) / total
        y = 1.0
        for k in col:
            h = _val(k) * scale
            pos[k] = (y - h, y)
            node_h[k] = h
            y -= h + gap

    left, right = 0.13, 0.87
    xcols = [left] if ncol == 1 else list(np.linspace(left, right - node_width, ncol))
    if colors is None:
        colors = {k: _pal()[level[k] % len(_pal())] for k in names}

    fig, ax = (plt.subplots(figsize=(9.0, 5.4), layout="constrained")
               if ax is None else (ax.figure, ax))

    out_cur = {k: pos[k][1] for k in names}
    in_cur = {k: pos[k][1] for k in names}
    order = np.argsort([level[s_] for s_ in src_all], kind="stable")

    for i in order:
        s_, t_, v = src_all[i], tgt_all[i], val_all[i]
        h_out = v * node_h[s_] / max(out_sum.get(s_, v), 1e-9)
        h_in = v * node_h[t_] / max(in_sum.get(t_, v), 1e-9)
        y0t, y0b = out_cur[s_], out_cur[s_] - h_out
        y1t, y1b = in_cur[t_], in_cur[t_] - h_in
        out_cur[s_] -= h_out
        in_cur[t_] -= h_in

        xa = xcols[level[s_]] + node_width
        xb = xcols[level[t_]]
        xs = np.linspace(xa, xb, 90)
        u = (xs - xa) / max(xb - xa, 1e-9)
        sm = u * u * (3 - 2 * u)
        top = y0t + (y1t - y0t) * sm
        bot = y0b + (y1b - y0b) * sm
        ax.fill_between(xs, bot, top, color=colors.get(s_, _pal()[0]),
                        alpha=alpha, lw=0)
        if value_fmt and (y0t - y0b) >= 0.035:
            ax.text((xa + xb) / 2, (y0t + y0b) / 2, value_fmt.format(v),
                    ha="center", va="center", fontsize=label_fontsize - 1,
                    color="#2b2b2b")

    for k in names:
        b, t = pos[k]
        ci = level[k]
        ax.add_patch(plt.Rectangle((xcols[ci], b), node_width, t - b,
                                   color=colors.get(k, _pal()[0]), lw=0, zorder=3))
        label = f"{k} ({int(round(_val(k)))})"
        if ci == 0:
            ax.text(xcols[ci] - 0.012, (b + t) / 2, label, ha="right", va="center",
                    fontsize=label_fontsize, zorder=4)
        elif ci == ncol - 1:
            ax.text(xcols[ci] + node_width + 0.012, (b + t) / 2, label, ha="left",
                    va="center", fontsize=label_fontsize, zorder=4)
        else:
            # 中间列：贴着节点放，且"最下方节点"标签改放下侧，
            # 否则会压住从上方汇入的图带
            is_bottom = k == cols[ci][-1]
            if is_bottom:
                ax.text(xcols[ci] + node_width / 2, b - 0.014, label, ha="center",
                        va="top", fontsize=label_fontsize - 1, zorder=4)
            else:
                ax.text(xcols[ci] + node_width / 2, t + 0.012, label, ha="center",
                        va="bottom", fontsize=label_fontsize - 1, zorder=4)

    ax.set_xlim(0, 1)
    ax.set_ylim(-0.09, 1.10)
    ax.axis("off")
    if title:
        ax.set_title(title, fontsize=12)
    return fig


# ---------------------------------------------------------------------------
# 瀑布图
# ---------------------------------------------------------------------------
def waterfall(
    values: pd.DataFrame,
    labels=None,
    ax=None,
    top: int | None = None,
    colors: tuple[str, str] = ("#D55E00", "#0072B2"),
    cumulative: bool = False,
    ylabel: str = "",
    rotate: int = 90,
):
    """瀑布图：按数值大小排序的竖条，可选累积曲线。

    常见用法：突变频率（每根柱=一个基因的突变率）、个体疗效（每根柱=一个患者的
    肿瘤缩小比例）、标志物变化幅度。正值与负值用两种颜色（橙/蓝，不是红/绿，
    保证色盲审稿人可分辨）。
    """
    style()
    import matplotlib.pyplot as plt

    v = np.asarray(values, dtype=float).ravel()
    lab = list(labels) if labels is not None else [str(i + 1) for i in range(v.size)]
    order = np.argsort(-v)
    if top:
        order = order[:top]
    v, lab = v[order], [lab[i] for i in order]

    # 宽度按条数长，但 30 条会算出 10.8 inch（274mm）——超过 A4 横向整页。
    # 卡在 9.4 inch（239mm），序号仍然放得下。
    fig, ax = (plt.subplots(figsize=(max(6.4, min(0.28 * v.size + 2.4, 9.4)), 4.4),
                            layout="constrained") if ax is None else (ax.figure, ax))
    bar_colors = [colors[0] if x > 0 else colors[1] for x in v]
    ax.bar(range(v.size), v, color=bar_colors, edgecolor="white", linewidth=0.5)
    ax.axhline(0, c="#333", lw=0.9)
    ax.set_xticks(range(v.size))
    ax.set_xticklabels(lab, rotation=rotate, fontsize=8 if v.size > 20 else 9,
                       ha="center" if rotate in (0, 90) else "right")
    ax.set_ylabel(ylabel or "数值")

    if cumulative:
        ax2 = ax.twinx()
        ax2.plot(range(v.size), np.cumsum(v), color="#009E73", lw=1.6, marker="o", ms=3)
        ax2.set_ylabel("累积值", color="#009E73")
        ax2.tick_params(axis="y", colors="#009E73")
        ax2.spines["right"].set_visible(True)
    return fig


# ---------------------------------------------------------------------------
# 网络图
# ---------------------------------------------------------------------------
def _spring_layout(n: int, iu, iv, w, iters: int = 260, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    pos = rng.normal(0, 0.4, (n, 2))
    k = 1.0 / np.sqrt(max(n, 2))
    for it in range(iters):
        delta = pos[:, None, :] - pos[None, :, :]
        dist = np.linalg.norm(delta, axis=2)
        np.fill_diagonal(dist, 1e9)
        rep = ((k * k) / (dist ** 2))[:, :, None] * delta
        disp = rep.sum(axis=1)
        if iu.size:
            d = pos[iu] - pos[iv]
            dd = np.maximum(np.linalg.norm(d, axis=1), 1e-6)
            f = (dd * dd / k) * w
            pull = (f / dd)[:, None] * d
            np.add.at(disp, iu, -pull)
            np.add.at(disp, iv, pull)
        step = 0.12 * (1 - it / iters) + 0.01     # 退火，防震荡
        norm = np.linalg.norm(disp, axis=1, keepdims=True)
        pos += step * disp / np.maximum(norm, 1e-9)
        pos -= pos.mean(axis=0)
        r = np.abs(pos).max()
        if r > 0:
            pos /= r
    return pos


def network(
    edges: pd.DataFrame,
    nodes=None,
    ax=None,
    layout: str = "spring",
    node_size=None,
    node_color=None,
    labels: bool = True,
    label_fontsize: int = 8,
    edge_color: str = "#B0B0B0",
    seed: int = 0,
    title: str = "",
):
    """网络图（力导向或环形布局），不依赖 networkx。

    参数
    ----
    edges : DataFrame[u, v, weight] 或 [(u, v), ...] / [(u, v, w), ...]
    nodes : 节点顺序（不传则按出现先后）
    layout : ``spring``（看模块结构）或 ``circle``（看整体连接度）
    node_size : 标量或 ``{节点: 大小}``；不传按度中心性缩放
    """
    style()
    import matplotlib.pyplot as plt

    if isinstance(edges, pd.DataFrame):
        cols = list(edges.columns)
        e = edges.iloc[:, :2].astype(str)
        w = pd.to_numeric(edges[cols[2]], errors="coerce").fillna(1.0) if len(cols) > 2 \
            else pd.Series(np.ones(len(edges)))
    else:
        rows = list(edges)
        if rows and len(rows[0]) == 2:
            rows = [(a, b, 1.0) for a, b in rows]
        e = pd.DataFrame([(str(a), str(b)) for a, b, _ in rows], columns=["u", "v"])
        w = pd.Series([float(c) for _, _, c in rows])

    names = list(nodes) if nodes is not None else list(dict.fromkeys(list(e.u) + list(e.v)))
    idx = {nm: i for i, nm in enumerate(names)}
    e = e[e.u.isin(idx) & e.v.isin(idx)]
    iu = e.u.map(idx).to_numpy(dtype=int)
    iv = e.v.map(idx).to_numpy(dtype=int)
    ww = w.loc[e.index].to_numpy(dtype=float)
    ww = ww / max(ww.max(), 1e-9)

    n = len(names)
    if layout == "circle":
        ang = np.linspace(0, 2 * np.pi, n, endpoint=False)
        pos = np.column_stack([np.cos(ang), np.sin(ang)])
    else:
        pos = _spring_layout(n, iu, iv, ww, seed=seed)

    deg = np.zeros(n)
    np.add.at(deg, iu, 1)
    np.add.at(deg, iv, 1)
    if node_size is None:
        size = 60 + 320 * (deg / max(deg.max(), 1))
    elif isinstance(node_size, dict):
        size = np.array([node_size.get(k, 60) for k in names], dtype=float)
    else:
        size = np.full(n, float(node_size))
    if isinstance(node_color, dict):
        color = [node_color.get(k, _pal()[0]) for k in names]
    else:
        color = node_color or _pal()[0]

    fig, ax = (plt.subplots(figsize=(6.8, 6.0), layout="constrained")
               if ax is None else (ax.figure, ax))
    for a, b, wgt in zip(iu, iv, ww):
        ax.plot([pos[a, 0], pos[b, 0]], [pos[a, 1], pos[b, 1]], color=edge_color,
                lw=0.5 + 2.6 * wgt, alpha=0.35 + 0.45 * wgt, zorder=1)
    ax.scatter(pos[:, 0], pos[:, 1], s=size, c=color, edgecolors="white",
               linewidths=1.2, zorder=2)
    if labels:
        for i, nm in enumerate(names):
            ax.text(pos[i, 0], pos[i, 1] - 0.055, str(nm), ha="center", va="top",
                    fontsize=label_fontsize, zorder=3)
    ax.set_aspect("equal")
    ax.axis("off")
    if title:
        ax.set_title(title, fontsize=12)
    return fig


# ---------------------------------------------------------------------------
# 聚类热图
# ---------------------------------------------------------------------------
def clustered_heatmap(
    data,
    row_cluster: bool = True,
    col_cluster: bool = True,
    zscore: str | None = "row",
    cmap: str = "RdBu_r",
    vmin: float | None = None,
    vmax: float | None = None,
    annot: bool = False,
    figsize: tuple[float, float] | None = None,
    label_fontsize: int = 8,
    cbar_label: str = "",
    label_side: str = "right",
):
    """带行列层次聚类的热图（比 ``corr_heatmap`` 多了树）。

    参数
    ----
    data : DataFrame（行=基因/特征，列=样本）
    zscore : ``"row"``（按行标准化，表达谱默认）、``"col"``、``None``（原始值）
    annot : 格子太小时不建议开；行列数 ≤ 15 时开也能看清
    label_side : 行名放 ``"right"``（默认，避开左侧树）或 ``"left"``

    说明
    ----
    坐标轴位置全部手工计算，不用 constrained/tight 布局——因为树、热图、色条三者的
    相对宽度必须可预测，交给自动布局会在不同 matplotlib 版本上漂移。
    """
    style()
    import matplotlib.pyplot as plt
    from scipy.cluster.hierarchy import dendrogram, linkage

    raw = pd.DataFrame(data)
    df = raw.apply(pd.to_numeric, errors="coerce")
    # 首列若是基因名/样本名（整列都不是数），拿来当行名；原来被当"全空列"直接删掉了，
    # 于是图上只剩 1、2、3 这样的行号，读者没法把格子对回基因
    if df.shape[1] and df.iloc[:, 0].isna().all() and raw.shape[1] > 1:
        df.index = raw.iloc[:, 0].astype(str).to_numpy()
        df = df.iloc[:, 1:]
    df = df.dropna(axis=0, how="all").dropna(axis=1, how="all")
    if df.empty:
        raise ValueError("数据全为空")

    mat = df.to_numpy(dtype=float)
    if zscore == "row":
        mu = np.nanmean(mat, axis=1, keepdims=True)
        sd = np.nanstd(mat, axis=1, keepdims=True)
        mat = (mat - mu) / np.where(sd == 0, 1, sd)
        cbar_label = cbar_label or "Row z-score"
    elif zscore == "col":
        mu = np.nanmean(mat, axis=0, keepdims=True)
        sd = np.nanstd(mat, axis=0, keepdims=True)
        mat = (mat - mu) / np.where(sd == 0, 1, sd)
        cbar_label = cbar_label or "Column z-score"
    mat = np.nan_to_num(mat, nan=0.0)

    row_order = np.arange(df.shape[0])
    col_order = np.arange(df.shape[1])
    row_link = col_link = None
    if row_cluster and df.shape[0] > 2:
        row_link = linkage(mat, method="average", metric="euclidean")
        row_order = dendrogram(row_link, no_plot=True)["leaves"][::-1]
    if col_cluster and df.shape[1] > 2:
        col_link = linkage(mat.T, method="average", metric="euclidean")
        col_order = dendrogram(col_link, no_plot=True)["leaves"]

    n_r, n_c = df.shape
    fw = figsize[0] if figsize else max(5.0, 0.26 * n_c + 3.4)
    # 高度原本按行数线性长：1000 行会得到 202 inch（5.1 米高）的 PNG。
    # 单行 0.2 inch 是「一行能看清」的下限，但画布本身要卡在 A4 竖排以内。
    fh = figsize[1] if figsize else max(4.4, min(11.7, 0.20 * n_r + 2.2))
    fig = plt.figure(figsize=(fw, fh))

    # ---- 手工布局：左树 | 热图 | 行名 | 色条 ；上树在热图正上方
    lw = 0.14 if row_link is not None else 0.02
    tw = 0.12 if col_link is not None else 0.02
    bot = 0.10 + min(0.30, 0.014 * n_c)          # 留出旋转的列名
    right_pad = 0.02
    # 行名区宽度按最长的那条算：ENSG 编号 15 个字符，写死 0.16 会被色条压掉尾巴
    if label_side == "right":
        def _in(sv):
            return sum(label_fontsize if ord(ch) > 0x2e80 else label_fontsize * 0.55
                       for ch in str(sv)) / 72.0
        need = max((_in(v) for v in df.index), default=0) + 0.10
        label_w = min(0.45, max(0.16, need / fw))
    else:
        label_w = 0.0
    heat_x = lw + 0.015
    heat_w = 1 - heat_x - label_w - 0.14 - right_pad     # 0.14 给色条
    heat_y = bot
    heat_h = 1 - tw - bot - 0.06

    ax_main = fig.add_axes([heat_x, heat_y, heat_w, heat_h])
    im = ax_main.imshow(mat[np.ix_(row_order, col_order)], aspect="auto", cmap=cmap,
                        vmin=vmin, vmax=vmax, interpolation="nearest")
    ax_main.set_yticks(range(n_r))
    ax_main.set_yticklabels(df.index[row_order], fontsize=label_fontsize)
    ax_main.set_xticks(range(n_c))
    ax_main.set_xticklabels(df.columns[col_order], fontsize=label_fontsize, rotation=90)
    for s in ax_main.spines.values():
        s.set_visible(False)
    if label_side == "right":
        ax_main.yaxis.tick_right()
        ax_main.tick_params(axis="y", length=0, pad=3)
    if annot and n_r * n_c <= 400:
        hi = np.nanmax(np.abs(mat)) * 0.6
        for i in range(n_r):
            for j in range(n_c):
                val = mat[row_order[i], col_order[j]]
                ax_main.text(j, i, f"{val:.1f}", ha="center", va="center", fontsize=7,
                             color="white" if abs(val) > hi else "#333")

    if col_link is not None:
        ax_c = fig.add_axes([heat_x, heat_y + heat_h, heat_w, tw - 0.01])
        dendrogram(col_link, ax=ax_c, no_labels=True, color_threshold=0,
                   above_threshold_color="#777")
        ax_c.axis("off")
    if row_link is not None:
        ax_r = fig.add_axes([0.01, heat_y, lw - 0.015, heat_h])
        dendrogram(row_link, ax=ax_r, orientation="left", no_labels=True,
                   color_threshold=0, above_threshold_color="#777")
        ax_r.invert_yaxis()
        ax_r.axis("off")

    cb_ax = fig.add_axes([1 - right_pad - 0.11, heat_y + heat_h * 0.25, 0.025, heat_h * 0.5])
    cb = fig.colorbar(im, cax=cb_ax)
    cb.set_label(cbar_label or "value")
    cb.outline.set_linewidth(0.6)
    return fig


# ---------------------------------------------------------------------------
# 雨云图
# ---------------------------------------------------------------------------
def raincloud(
    data,
    value: str,
    group: str,
    ax=None,
    colors=None,
    point_size: float = 12,
    seed: int = 0,
    ylabel: str | None = None,
):
    """雨云图：半边小提琴（分布）+ 箱线（分位）+ 抖动散点（原始数据）。

    比箱线图多给审稿人两件东西：分布形状与样本量。≥3 组也能用。
    """
    style()
    import matplotlib.pyplot as plt
    from scipy import stats as st

    df = pd.DataFrame(data)[[value, group]].dropna()
    levels = list(dict.fromkeys(df[group].astype(str)))
    if len(levels) < 2:
        raise ValueError("至少需要两组")
    rng = np.random.default_rng(seed)

    fig, ax = (plt.subplots(figsize=(max(4.6, 1.5 * len(levels) + 1.8), 4.4),
                            layout="constrained") if ax is None else (ax.figure, ax))
    colors = colors or {lv: _pal()[i % len(_pal())] for i, lv in enumerate(levels)}

    for i, lv in enumerate(levels):
        vals = df.loc[df[group].astype(str) == lv, value].to_numpy(dtype=float)
        if vals.size < 3:
            continue
        c = colors[lv]
        grid = np.linspace(vals.min(), vals.max(), 160)
        dens = st.gaussian_kde(vals)(grid)
        dens = dens / dens.max() * 0.34
        ax.fill_betweenx(grid, i - dens, i, color=c, alpha=0.55, lw=0)

        bp = ax.boxplot([vals], positions=[i + 0.02], widths=0.09, vert=True,
                        patch_artist=True, showfliers=False, zorder=3)
        for box in bp["boxes"]:
            box.set(facecolor="white", edgecolor=c, linewidth=1.3)
        for part in ("whiskers", "caps", "medians"):
            for line in bp[part]:
                line.set(color=c, linewidth=1.3)

        jitter = rng.uniform(0.05, 0.30, vals.size)
        ax.scatter(i + jitter, vals, s=point_size, color=c, alpha=0.65,
                   edgecolors="none", zorder=2)

    ax.set_xticks(range(len(levels)))
    ax.set_xticklabels(levels, fontsize=10)
    ax.set_ylabel(ylabel or value)
    ax.set_xlim(-0.55, len(levels) - 0.25)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    return fig


# ---------------------------------------------------------------------------
# KM + 风险人数表
# ---------------------------------------------------------------------------
def km_with_risk_table(
    data,
    time: str,
    event: str,
    group: str | None = None,
    ax=None,
    ticks: list[float] | None = None,
    n_ticks: int = 5,
    colors=None,
    xlabel: str = "随访时间",
    ylabel: str = "生存概率",
    show_p: bool = True,
    ylim: tuple[float, float] = (0.0, 1.02),
):
    """Kaplan-Meier 曲线 + Number at risk 表（一张图，直接投稿）。

    ``event``：1=事件发生，0=删失。删失点用竖线标记；P 值来自 log-rank
    （复用 ``stats.survival.logrank``）。
    """
    style()
    import matplotlib.pyplot as plt

    from ..stats.survival import km_curve, logrank

    df = pd.DataFrame(data)[[time, event] + ([group] if group else [])].copy()
    df[time] = pd.to_numeric(df[time], errors="coerce")
    df[event] = pd.to_numeric(df[event], errors="coerce")
    df = df.dropna()

    levels = list(dict.fromkeys(df[group].astype(str))) if group else ["全部"]
    colors = colors or {lv: _pal()[i % len(_pal())] for i, lv in enumerate(levels)}

    fig = plt.figure(figsize=(7.0, 6.0), layout="constrained")
    gs = fig.add_gridspec(2, 1, height_ratios=[3.4, 1.0], hspace=0.06)
    ax1 = fig.add_subplot(gs[0]) if ax is None else ax
    ax2 = fig.add_subplot(gs[1], sharex=ax1)

    t_max = float(df[time].max())
    if ticks is not None:
        xt = list(ticks)
    else:
        mid = [round(float(x), 1) for x in np.linspace(0, t_max, n_ticks + 2)[1:-1]]
        xt = list(dict.fromkeys([0.0] + mid + [round(t_max, 1)]))

    for lv in levels:
        sub = df[df[group].astype(str) == lv] if group else df
        tv = sub[time].to_numpy(dtype=float)
        ev = sub[event].to_numpy(dtype=int)
        curve = km_curve(tv, ev)
        if curve.empty:
            continue
        step_x = np.r_[curve["time"].to_numpy(), t_max]
        step_y = np.r_[curve["surv"].to_numpy(), curve["surv"].to_numpy()[-1]]
        ax1.step(step_x, step_y, where="post", color=colors[lv], lw=1.9,
                 label=f"{lv} (n={len(sub)})")
        cens = tv[ev == 0]
        if cens.size:
            ax1.plot(cens, np.interp(cens, step_x, step_y), "|", color=colors[lv],
                     ms=7, mew=1.4, ls="none")

    if show_p and group and len(levels) > 1:
        try:
            from ..core.io import fmt_p

            _, p, _ = logrank(df[time].to_numpy(dtype=float),
                              df[event].to_numpy(dtype=int),
                              df[group].astype(str).to_numpy())
            ax1.text(0.03, 0.06, f"Log-rank P = {fmt_p(p)}", transform=ax1.transAxes,
                     fontsize=10)
        except Exception:
            pass

    ax1.set_ylabel(ylabel)
    ax1.set_ylim(*ylim)
    ax1.set_xlim(0, t_max * 1.02)
    ax1.legend(frameon=False, loc="upper right", fontsize=9)
    ax1.tick_params(labelbottom=False)

    rows = []
    for lv in levels:
        sub = df[df[group].astype(str) == lv] if group else df
        tv = sub[time].to_numpy(dtype=float)
        rows.append([int((tv >= t).sum()) for t in xt])
    ax2.set_ylim(-0.6, len(rows) - 0.4)
    for i, (lv, row) in enumerate(zip(levels, rows)):
        y = len(rows) - 1 - i
        ax2.text(-0.10, y, lv, ha="right", va="center", fontsize=9,
                 color=colors.get(lv, "#333"), transform=ax2.get_yaxis_transform())
        for t, n_at in zip(xt, row):
            ax2.text(t, y, str(n_at), ha="center", va="center", fontsize=9)
    ax2.set_yticks([])
    ax2.set_xlabel(xlabel)
    ax2.set_xticks(xt)
    ax2.tick_params(axis="x", labelsize=9)
    for s in ("top", "right", "left"):
        ax2.spines[s].set_visible(False)
    ax2.set_title("Number at risk", fontsize=9, loc="left", pad=2)
    return fig


def annotated_heatmap(
    data,
    row_annot: pd.DataFrame | None = None,
    col_annot: pd.DataFrame | None = None,
    row_cluster: bool = True,
    col_cluster: bool = True,
    zscore: str | None = "row",
    cmap: str = "RdBu_r",
    vmin: float = -2.0,
    vmax: float = 2.0,
    figsize: tuple[float, float] | None = None,
    title: str = "",
    row_label_fontsize: float = 6.0,
    show_row_labels: bool = True,
    cbar_label: str = "z-score",
):
    """带注释条的热图：行/列各可挂多列注释（分类色块或连续渐变色条）。

    与 :func:`clustered_heatmap` 的分工：那个只有树，这张图上面和左边有注释轨道——
    机制类论文常见的"基因表达 × 临床/影像特征"联合图就需要它（顶部标分组、
    侧边标通路归属，读者一眼能看出模块与性状的对应关系）。

    参数
    ----
    data
        ``行=基因/特征，列=样本`` 的 DataFrame。
    row_annot / col_annot
        注释表，index 必须与 ``data`` 的行/列名对齐；每列一个轨道。
        - 类别型（字符串/低基数）：自动分配离散色块 + 图例名
        - 数值型（>2 个不同值）：归一化成渐变色条
    zscore
        ``"row"`` / ``"col"`` / ``None``。表达谱默认按行标准化，否则高表达基因吃掉全部色阶。

    返回 matplotlib ``Figure``；调用方用 ``viz.save(fig, "name.pdf")`` 落盘。
    """
    from matplotlib.gridspec import GridSpec

    plt = style()
    df = pd.DataFrame(data)
    if df.empty:
        raise ValueError("data 为空")
    x = df.to_numpy(dtype=float)
    if zscore == "row":
        mu = np.nanmean(x, axis=1, keepdims=True)
        sd = np.nanstd(x, axis=1, keepdims=True)
        x = (x - mu) / np.where(sd == 0, 1, sd)
    elif zscore == "col":
        mu = np.nanmean(x, axis=0, keepdims=True)
        sd = np.nanstd(x, axis=0, keepdims=True)
        x = (x - mu) / np.where(sd == 0, 1, sd)
    x = np.clip(x, vmin, vmax)

    row_order = np.arange(df.shape[0])
    col_order = np.arange(df.shape[1])
    if row_cluster and df.shape[0] > 2:
        from scipy.cluster.hierarchy import leaves_list, linkage

        row_order = leaves_list(linkage(np.nan_to_num(x), method="average"))
    if col_cluster and df.shape[1] > 2:
        from scipy.cluster.hierarchy import leaves_list, linkage

        col_order = leaves_list(linkage(np.nan_to_num(x.T), method="average"))
    x = x[row_order][:, col_order]
    rows = df.index.to_numpy()[row_order]
    cols = df.columns.to_numpy()[col_order]

    ra = row_annot.reindex(df.index) if row_annot is not None else pd.DataFrame(index=df.index)
    ca = col_annot.reindex(df.columns) if col_annot is not None else pd.DataFrame(index=df.columns)
    n_ra, n_ca = ra.shape[1], ca.shape[1]
    left_w = 0.10 * n_ra
    top_h = 0.08 * n_ca
    if figsize is None:
        figsize = (max(4.0, 0.18 * df.shape[1] + left_w + 1.2),
                   max(3.0, 0.14 * df.shape[0] + top_h + 1.0))

    fig = plt.figure(figsize=figsize)
    gs = GridSpec(2 + n_ca, 1 + n_ra, figure=fig,
                  width_ratios=[left_w, 1.0] if n_ra else [1.0],
                  height_ratios=[top_h] * n_ca + [0.22, 1.0] if n_ca else [0.22, 1.0],
                  wspace=0.02, hspace=0.05)

    col0 = 1 if n_ra else 0
    heat_ax = fig.add_subplot(gs[n_ca + 1, col0])
    im = heat_ax.imshow(x, aspect="auto", cmap=cmap, vmin=vmin, vmax=vmax,
                        interpolation="nearest")
    heat_ax.set_xticks([])
    if show_row_labels:
        heat_ax.set_yticks(range(len(rows)))
        heat_ax.set_yticklabels([str(r) for r in rows], fontsize=row_label_fontsize)
    else:
        heat_ax.set_yticks([])
    for s in heat_ax.spines.values():
        s.set_visible(False)

    cax = fig.add_subplot(gs[n_ca + 1, col0])
    cax.axis("off")
    fig.colorbar(im, ax=heat_ax, fraction=0.02, pad=0.01, label=cbar_label)

    # 顶部注释轨道（每个变量一条）
    for k, name in enumerate(ca.columns):
        ax = fig.add_subplot(gs[k, col0], sharex=heat_ax)
        _annot_track(ax, ca[name].to_numpy()[col_order], "v", name)
        if k == 0:
            ax.set_title(title, fontsize=9, pad=6)

    # 左侧注释轨道
    for k, name in enumerate(ra.columns):
        ax = fig.add_subplot(gs[n_ca + 1, k])
        _annot_track(ax, ra[name].to_numpy()[row_order], "h", name)

    # 样本名：列多时不标，避免糊成一片
    if df.shape[1] <= 40:
        heat_ax.set_xticks(range(len(cols)))
        heat_ax.set_xticklabels([str(c) for c in cols], rotation=90, fontsize=6)
    return fig


def _annot_track(ax, values, orient: str, name: str) -> None:
    """画一条注释轨道：类别用离散色块，数值用渐变；类别数少时在轨道上写名字。"""
    from matplotlib.colors import ListedColormap, Normalize

    s = pd.Series(values)
    ax.set_axis_off()
    if pd.api.types.is_numeric_dtype(s) and s.nunique() > 2:
        norm = Normalize(vmin=float(s.min()), vmax=float(s.max()) or 1.0)
        mat = norm(s.to_numpy(dtype=float)).reshape(1, -1) if orient == "v" else \
            norm(s.to_numpy(dtype=float)).reshape(-1, 1)
        ax.imshow(mat, aspect="auto", cmap="viridis", vmin=0, vmax=1)
        ax.text(-0.02, 0.5, name, transform=ax.transAxes, ha="right", va="center", fontsize=6)
        return

    cats = pd.Categorical(s.astype(str))
    codes = cats.codes.reshape(1, -1) if orient == "v" else cats.codes.reshape(-1, 1)
    cmap = ListedColormap(_pal()[:len(cats.categories)])
    ax.imshow(codes, aspect="auto", cmap=cmap, vmin=-0.5, vmax=len(cats.categories) - 0.5)
    if orient == "v":
        ax.text(-0.02, 0.5, name, transform=ax.transAxes, ha="right", va="center", fontsize=6)
    else:
        ax.text(1.02, 0.5, f"{name}: " + "/".join(map(str, cats.categories[:4])),
                transform=ax.transAxes, ha="left", va="center", fontsize=5.5)
