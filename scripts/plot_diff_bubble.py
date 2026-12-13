# -*- coding: utf-8 -*-
"""差异气泡图

数据一：首列物质 ID、第二列亚群/类别（Class）、其余列为样本表达量
数据二：样本 → 分组（第一组为实验组，第二组为对照组）

每个物质算 log2FC 与检验 P 值：
  x   = log2(实验组均值 / 对照组均值)
  y   = 亚群类别（按数据出现顺序自上而下）
  size= -log10(P)，越大越显著
  颜色= 亚群类别

输出：output/差异气泡图/  PNG(300dpi, RGB) / PDF / SVG / TIFF + 差异结果.xlsx
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

plt.rcParams["font.family"] = "Arial"
plt.rcParams["pdf.fonttype"] = 42
plt.rcParams["svg.fonttype"] = "none"
plt.rcParams["axes.unicode_minus"] = False

ROOT = Path(__file__).resolve().parents[1]
F_EXPR = ROOT / "data" / "group_compare" / "差异气泡图.xlsx"
F_GROUP = ROOT / "data" / "group_compare" / "差异气泡图 (1).xlsx"
NAME = "差异气泡图"
OUT_DIR = ROOT / "output" / NAME
OUT_DIR.mkdir(parents=True, exist_ok=True)

TEST = "t_test"          # t_test（Welch 校正）/ wilcox_test
COLOR_ALPHA = 0.72
EDGE_ALPHA = 0.95

# 亚群配色：蓝 → 青 → 灰绿 → 橄榄 → 卡其 → 棕（按类别出现顺序取样）
PALETTE = [
    "#6E9BC0", "#5B8CAE", "#4E7E9C", "#4A7488", "#4E7078",
    "#5C8085", "#688B87", "#74937F", "#82997A", "#909C74",
    "#A0A272", "#B0A876", "#C0AE80", "#CBAB7F", "#C79C74",
    "#BE8B66", "#B3785A", "#A8634C",
]


def darken(hex_color, k=0.78):
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return "#%02X%02X%02X" % (int(r * k), int(g * k), int(b * k))


def main():
    expr = pd.read_excel(F_EXPR)
    grp = pd.read_excel(F_GROUP, header=None)
    expr.columns = ["name", "Class"] + [str(c) for c in expr.columns[2:]]

    # 分组表：样本 → 组名；无表头时首行即为数据
    gmap = {}
    for _, r in grp.iterrows():
        s, g = str(r.iloc[0]).strip(), str(r.iloc[1]).strip()
        if not s or not g or s.lower() in ("sample", "sampleid"):
            continue
        gmap[s] = g
    groups = list(dict.fromkeys(gmap.values()))
    if len(groups) < 2:
        raise SystemExit("分组数量不足 2 组")
    g_exp, g_ctl = groups[0], groups[1]        # 第一组实验组，第二组对照组
    samples = [c for c in expr.columns[2:] if c in gmap]
    s_exp = [s for s in samples if gmap[s] == g_exp]
    s_ctl = [s for s in samples if gmap[s] == g_ctl]

    classes = list(dict.fromkeys(expr["Class"].astype(str)))
    exp = expr[s_exp].apply(pd.to_numeric, errors="coerce")
    ctl = expr[s_ctl].apply(pd.to_numeric, errors="coerce")
    m_exp, m_ctl = exp.mean(axis=1), ctl.mean(axis=1)
    lfc = np.log2(m_exp.clip(lower=1e-12) / m_ctl.clip(lower=1e-12))

    if TEST == "wilcox_test":
        p = [stats.mannwhitneyu(r_exp, r_ctl).pvalue
             for r_exp, r_ctl in zip(exp.values, ctl.values)]
    else:
        p = [stats.ttest_ind(r_exp, r_ctl, equal_var=False).pvalue
             for r_exp, r_ctl in zip(exp.values, ctl.values)]
    p = np.asarray(p, dtype=float)
    nlp = -np.log10(np.clip(p, 1e-300, 1))

    res = pd.DataFrame({
        "物质": expr["name"].astype(str), "亚群": expr["Class"].astype(str),
        "实验组均值": m_exp.round(6).values, "对照组均值": m_ctl.round(6).values,
        "log2FC": np.round(lfc, 4), "P值": p, "-log10P": np.round(nlp, 4),
    })

    # ---------------- 绘图 ----------------
    fig = plt.figure(figsize=(7.6, 4.95), facecolor="white")
    ax = fig.add_axes([0.088, 0.118, 0.705, 0.855])
    ax.set_facecolor("white")

    rng = np.random.default_rng(20261125)
    nY = len(classes)
    for i, cl in enumerate(classes):
        idx = np.where(expr["Class"].astype(str).values == cl)[0]
        if not len(idx):
            continue
        col = PALETTE[i % len(PALETTE)]
        jitter = rng.uniform(-0.3, 0.3, size=len(idx))
        ax.scatter(lfc[idx], np.full(len(idx), nY - 1 - i) + jitter,
                   s=5.0 + 15.0 * nlp[idx], c=col, alpha=COLOR_ALPHA,
                   edgecolors=darken(col), linewidths=0.4, zorder=3)

    ax.axvline(0, color="#9A9A9A", lw=0.7, ls=(0, (3, 2.2)), zorder=1)

    ax.set_ylim(-0.75, nY - 0.25)
    ax.set_yticks(range(nY))
    ax.set_yticklabels(list(reversed(classes)), fontsize=5.6)
    ax.set_xlabel("log2(Fold Change)", fontsize=8, fontweight="bold", labelpad=4)
    ax.tick_params(axis="x", labelsize=7, width=0.7, length=3, pad=2.5)
    ax.tick_params(axis="y", width=0.7, length=3, pad=2.5)
    for s in ax.spines.values():
        s.set_linewidth(0.7)
        s.set_color("#4D4D4D")

    ax.set_xlim(np.floor(lfc.min()) - 0.3, np.ceil(lfc.max()) + 0.3)

    # 图例：-log10(P) 的三档气泡
    handles = [plt.scatter([], [], s=12.0 + 22.0 * v, facecolors="none",
                           edgecolors="#8C8C8C", linewidths=0.7) for v in (0, 2, 4)]
    leg = ax.legend(handles, ["0", "2", "4"], title="-Log10(P-value)",
                    loc="center left", bbox_to_anchor=(1.005, 0.58), frameon=False,
                    fontsize=6.2, title_fontsize=6.4, labelspacing=1.15,
                    handletextpad=0.9, borderaxespad=0.0)
    leg._legend_box.align = "left"
    for t in leg.get_texts():
        t.set_color("#1A1A1A")

    for ext in ("png", "pdf", "svg", "tif"):
        fig.savefig(OUT_DIR / "{}.{}".format(NAME, ext), dpi=300, facecolor="white")
    plt.close(fig)

    from PIL import Image as _Img
    for e in ("png", "tif"):
        pth = OUT_DIR / "{}.{}".format(NAME, e)
        im = _Img.open(pth)
        if im.mode != "RGBA":
            im.close()
            continue
        bg = _Img.new("RGB", im.size, (255, 255, 255))
        bg.paste(im, mask=im.split()[-1])
        im.close()
        tmp = pth.with_name(pth.stem + "_conv" + pth.suffix)
        bg.save(tmp, dpi=(300, 300), **({"compression": "tiff_lzw"} if e == "tif" else {}))
        bg.close()
        tmp.replace(pth)

    with pd.ExcelWriter(OUT_DIR / "差异结果.xlsx") as w:
        res.to_excel(w, sheet_name="逐物质结果", index=False)
        (res.groupby("亚群").agg(n=("物质", "size"),
                                 log2FC中位=("log2FC", "median"),
                                 P中位=("P值", "median"),
                                 显著数=("P值", lambda s: int((s < 0.05).sum())))
         .reindex(classes).round(4).to_excel(w, sheet_name="亚群汇总"))

    print("样本：{}={} / {}={}".format(g_exp, s_exp, g_ctl, s_ctl))
    print("亚群 {} 个，物质 {} 个".format(nY, len(res)))
    print("log2FC {:.2f} ~ {:.2f}；-log10P 最大 {:.2f}".format(lfc.min(), lfc.max(), nlp.max()))
    print("P<0.05：{} 个（{:.1%}）".format(int((p < 0.05).sum()), (p < 0.05).mean()))


if __name__ == "__main__":
    main()
