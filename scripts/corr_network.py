# -*- coding: utf-8 -*-
"""相关性差异网络图：环形布局，节点=代谢物，点色=上下调，点大小=degree，
连线色=相关方向，线宽=|r|。

数据：第一列物质ID，中间若干列为样本（按组前缀分组），最后一列为 logFC。
口径：组内 Pearson/Spearman 相关（n=每组样本数），|r|>=thr 且 p<pval 记为一条边；
      两组分别计算后取并集（任一组成立即保留该边），边的 r 取通过阈值的较大者。

输出：PNG(300dpi,RGB) / PDF / SVG / TIFF + 节点表 + 边表
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib as mpl
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.collections import LineCollection
from scipy import stats

DATA = Path(__file__).resolve().parents[1] / "data/correlation_network/相关性差异网络图.xlsx"
OUT = Path("D:/kunai/output/相关性差异网络图")
STEM = "相关性差异网络图"

R_THR = 0.8          # |r| 阈值
P_THR = 0.05         # p 阈值
LFC_THR = 0.0        # logFC 阈值（与平台参数面板一致；说明文字写的默认 1）

C_UP = "#E8703A"     # 上调
C_DOWN = "#2E9E4F"   # 下调
C_NS = "#A8A8A8"     # 非差异
C_POS = "#F0A9A2"    # 正相关
C_NEG = "#96D5AE"    # 负相关


def corr_p(M: np.ndarray, method: str = "pearson") -> tuple[np.ndarray, np.ndarray]:
    """逐对相关 + 解析 p 值（pearson 用 t 近似，spearman 用 t 近似）。"""
    n = M.shape[1]
    R = np.corrcoef(M)
    r = np.clip(R, -0.999999, 0.999999)
    t = r * np.sqrt(n - 2) / np.sqrt(1 - r**2)
    p = 2 * stats.t.sf(np.abs(t), n - 2)
    np.fill_diagonal(r, 0.0)
    np.fill_diagonal(p, 1.0)
    return r, p


def build(method: str = "pearson"):
    df = pd.read_excel(DATA)
    df.columns = [str(c).strip() for c in df.columns]
    name_col, lfc_col = df.columns[0], df.columns[-1]
    sample_cols = list(df.columns[1:-1])
    names = df[name_col].astype(str).tolist()
    lfc = df[lfc_col].to_numpy(float)

    # 按列名前缀分组（A1..A6 / B1..B6）
    groups: dict[str, list[str]] = {}
    for c in sample_cols:
        groups.setdefault(c.rstrip("0123456789"), []).append(c)

    mats = {g: df[cols].to_numpy(float) for g, cols in groups.items()}
    if method == "spearman":
        mats = {g: np.apply_along_axis(stats.rankdata, 1, M) for g, M in mats.items()}

    res = {g: corr_p(M, method) for g, M in mats.items()}
    n = len(names)
    iu = np.triu_indices(n, 1)

    keep = np.zeros((n, n), bool)
    for g, (r, p) in res.items():
        keep |= (np.abs(r) >= R_THR) & (p < P_THR)
    np.fill_diagonal(keep, False)
    degree = keep.sum(1)

    # 边表：r 取通过阈值的较大 |r|
    edges = []
    for i, j in zip(*iu):
        if not keep[i, j]:
            continue
        cands = [(abs(res[g][0][i, j]), g) for g in res
                 if abs(res[g][0][i, j]) >= R_THR and res[g][1][i, j] < P_THR]
        _, gbest = max(cands)
        rv = res[gbest][0][i, j]
        edges.append({
            "source": names[i], "target": names[j],
            **{f"r_{g}": res[g][0][i, j] for g in res},
            **{f"p_{g}": res[g][1][i, j] for g in res},
            "r_used": rv, "driver_group": gbest,
            "direction": "positive" if rv > 0 else "negative",
        })
    edges = pd.DataFrame(edges)
    return names, lfc, degree, edges, groups, res


def draw(names, lfc, degree, edges, method="pearson"):
    mpl.rcParams.update({
        "font.family": "Arial", "font.size": 8,
        "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none",
        "savefig.facecolor": "white",
    })
    fig = plt.figure(figsize=(7.4, 5.61))
    ax = fig.add_axes([0.004, 0.02, 0.712, 0.94])
    ax.set_aspect("equal")
    ax.axis("off")

    n = len(names)
    # 圆周等距，从正上方起顺时针，按物质编号排列
    th = np.pi / 2 - np.arange(n) * 2 * np.pi / n
    pos = np.column_stack([np.cos(th), np.sin(th)])

    # ---- 连线 ----
    idx = {nm: k for k, nm in enumerate(names)}
    segs, cols, lws = [], [], []
    rmin, rmax = np.abs(edges["r_used"]).min(), np.abs(edges["r_used"]).max()
    for _, e in edges.iterrows():
        segs.append([pos[idx[e["source"]]], pos[idx[e["target"]]]])
        cols.append(C_POS if e["direction"] == "positive" else C_NEG)
        lws.append(0.30 + 1.55 * (abs(e["r_used"]) - rmin) / max(rmax - rmin, 1e-9))
    ax.add_collection(LineCollection(segs, colors=cols, linewidths=lws,
                                     alpha=0.58, zorder=1))

    # ---- 节点 ----
    up = lfc > LFC_THR
    dn = lfc < -LFC_THR
    ns = ~(up | dn)
    face = np.where(up, C_UP, np.where(dn, C_DOWN, C_NS))
    size = 12 + 3.1 * degree ** 1.38
    ax.scatter(pos[:, 0], pos[:, 1], s=size, c=face, edgecolors="white",
               linewidths=0.55, zorder=4)

    # ---- 标签：沿径向外置，左半侧翻转 180° 保证可读 ----
    for k, nm in enumerate(names):
        deg = th[k]
        x, y = np.cos(deg) * 1.058, np.sin(deg) * 1.058
        rot = np.degrees(deg)
        if np.cos(deg) < -1e-9:
            rot += 180
            ha = "right"
        else:
            ha = "left"
        ax.text(x, y, nm, rotation=rot, rotation_mode="anchor", ha=ha, va="center",
                fontsize=4.9, color="#333333", zorder=6)

    # 等跨度的方形视窗，圆形才不会被上下留白挤扁
    ax.set_xlim(-1.25, 1.25)
    ax.set_ylim(-1.25, 1.25)

    # ---- 图例 ----
    axl = fig.add_axes([0.735, 0.14, 0.255, 0.72])
    axl.axis("off")

    def put(handles, title, y, fs=7.0):
        lg = axl.legend(handles=handles, title=title, loc="upper left",
                        bbox_to_anchor=(0.0, y), frameon=False, fontsize=fs,
                        title_fontsize=fs + 0.4, handletextpad=0.7,
                        labelspacing=0.62, borderaxespad=0)
        lg._legend_box.align = "left"
        axl.add_artist(lg)
        return lg

    put([Line2D([], [], color="#7A7A7A", lw=0.45, label=f"{rmin:.3f}"),
         Line2D([], [], color="#7A7A7A", lw=1.85, label=f"{rmax:.3f}")],
        "|r|", 1.00)

    put([Line2D([], [], color=C_POS, lw=1.5, label="Positive"),
         Line2D([], [], color=C_NEG, lw=1.5, label="Negative")],
        "Correlation", 0.755)

    degs = [1, 5, 9, 13, 18]
    put([Line2D([], [], marker="o", linestyle="", markersize=np.sqrt(12 + 3.1 * d ** 1.38),
                markerfacecolor="#7A7A7A", markeredgecolor="white", label=str(d))
         for d in degs], "Degree", 0.545)

    gh = [(C_UP, f"UP ({int(up.sum())})"), (C_DOWN, f"DOWN ({int(dn.sum())})")]
    if int(ns.sum()):
        gh.append((C_NS, f"Not sig ({int(ns.sum())})"))
    put([Line2D([], [], marker="o", linestyle="", markersize=5.6,
                markerfacecolor=c, markeredgecolor="white", label=lab)
         for c, lab in gh], "Group", 0.295)

    axl.text(0.0, 0.045,
             f"n = {len(names)} metabolites\n"
             f"{'Pearson' if method == 'pearson' else 'Spearman'} within group\n"
             f"|r| ≥ {R_THR}, p < {P_THR}\n"
             f"{len(edges)} edges",
             transform=axl.transAxes, fontsize=6.8, color="#444444",
             va="bottom", ha="left", linespacing=1.6)
    return fig


def save(fig, out: Path, stem: str):
    out.mkdir(parents=True, exist_ok=True)
    for ext, kw in (("png", {"dpi": 300}), ("pdf", {}), ("svg", {}),
                    ("tiff", {"dpi": 300, "pil_kwargs": {"compression": "tiff_lzw"}})):
        fig.savefig(out / f"{stem}.{ext}", facecolor="white", **kw)
    from PIL import Image
    for ext, kw in (("png", {}), ("tiff", {"compression": "tiff_lzw"})):
        fp = out / f"{stem}.{ext}"
        im = Image.open(fp)
        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGBA")
            bg = Image.new("RGB", im.size, "white")
            bg.paste(im, mask=im.split()[-1])
            im = bg
        elif im.mode != "RGB":
            im = im.convert("RGB")
        im.save(fp, dpi=(300, 300), **kw)


def main(method="pearson"):
    names, lfc, degree, edges, groups, res = build(method)
    fig = draw(names, lfc, degree, edges, method)
    save(fig, OUT, STEM)
    plt.close(fig)

    up = lfc > LFC_THR
    dn = lfc < -LFC_THR
    node = pd.DataFrame({"name": names, "logFC": lfc, "degree": degree,
                         "group": np.where(up, "UP", np.where(dn, "DOWN", "Not sig"))})
    node.sort_values("degree", ascending=False).to_csv(
        OUT / f"{STEM}_节点表.csv", index=False, encoding="utf-8-sig")
    edges.to_csv(OUT / f"{STEM}_边表.csv", index=False, encoding="utf-8-sig")

    print(f"样本组: { {g: len(v) for g, v in groups.items()} }")
    print(f"|r|>= {R_THR}, p<{P_THR} -> {len(edges)} 条边")
    print(f"  正相关 {int((edges.direction=='positive').sum())} / "
          f"负相关 {int((edges.direction=='negative').sum())}")
    print(f"  各组贡献: {edges.driver_group.value_counts().to_dict()}")
    print(f"UP {int(up.sum())} / DOWN {int(dn.sum())} / Not sig {int((~(up|dn)).sum())}")
    print(f"degree: max {degree.max()}, 孤立点 {int((degree==0).sum())}")
    print(node.sort_values('degree', ascending=False).head(6).to_string(index=False))
    print("saved ->", OUT)


if __name__ == "__main__":
    main()
