# -*- coding: utf-8 -*-
"""两组检验柱状图：表达量矩阵 + 分组表 + 比较组表 → 差异物质上下调计数柱状图

三张输入表：
  数据一：首行样本 ID、首列物质 ID 的表达量矩阵
  数据二：样本 → 分组（两列，无表头也可）
  数据三：比较组（第一列比第二列，即 实验组 vs 对照组）

参数：差异算法（t / Wilcoxon）、检验值（P / Q）、阈值、log2FC 阈值、是否配对。
输出：左侧竖向并排柱 + 右侧横向并排柱（UP 蓝 / DOWN 橙），柱顶标数量。

output/两组检验柱状图/两组检验柱状图.{png,pdf,svg,tif}
output/两组检验柱状图/差异分析结果.{xlsx,csv}
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.stats.multitest import multipletests

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

DATA_EXPR = Path(__file__).resolve().parents[1] / "data/group_compare/两组检验柱状图.xlsx"
DATA_GROUP = Path(__file__).resolve().parents[1] / "data/group_compare/两组检验柱状图 (1).xlsx"
DATA_COMP = Path(__file__).resolve().parents[1] / "data/group_compare/两组检验柱状图 (2).xlsx"
OUT_DIR = Path(r"D:/kunai/output/两组检验柱状图")

TEST = "t_test"      # t_test | wilcox_test
USE_Q = False         # 检验值：False=P，True=Q（BH 校正）
ALPHA = 0.05
LOG2FC = 1.0
PAIRED = False
SUFFIX = "_Metabo"
COL_UP = "#3B33D6"
COL_DOWN = "#F0952E"

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "DejaVu Sans"],
    "axes.unicode_minus": False,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})


def read_pairs(path: Path) -> list[tuple[str, str]]:
    """比较组表 / 分组表：首行若像数据则一并保留（平台约定首行即数据）。"""
    raw = pd.read_excel(path, header=None)
    return [(str(a).strip(), str(b).strip()) for a, b in raw.itertuples(index=False)]


def main() -> None:
    expr = pd.read_excel(DATA_EXPR).set_index("id")
    pairs = read_pairs(DATA_GROUP)
    comps = read_pairs(DATA_COMP)

    sample2group = {s: g for s, g in pairs}
    groups = sorted(set(sample2group.values()))
    samples = [s for s in expr.columns if s in sample2group]
    if not samples:
        raise SystemExit("表达量表的样本名与分组表的样本名对不上")

    rows = []
    for e, c in comps:
        es = [s for s in samples if sample2group[s] == e]
        cs = [s for s in samples if sample2group[s] == c]
        if not es or not cs:
            raise SystemExit(f"比较组 {e} vs {c} 缺少样本")
        pv, lfc, mids = [], [], []
        for mid in expr.index:
            a = expr.loc[mid, es].to_numpy(float)
            b = expr.loc[mid, cs].to_numpy(float)
            if PAIRED:
                p = (stats.wilcoxon(a, b).pvalue if TEST == "wilcox_test"
                     else stats.ttest_rel(a, b).pvalue)
            else:
                p = (stats.mannwhitneyu(a, b, alternative="two-sided").pvalue
                     if TEST == "wilcox_test" else stats.ttest_ind(a, b, equal_var=True).pvalue)
            pv.append(p)
            lfc.append(np.log2(max(a.mean(), 1e-12) / max(b.mean(), 1e-12)))
            mids.append(mid)
        qv = multipletests(pv, method="fdr_bh")[1] if USE_Q else pv
        for mid, p, q, l in zip(mids, pv, qv, lfc):
            sig = (q < ALPHA) and (abs(l) > LOG2FC)
            rows.append({"比较组": f"{e}vs{c}", "物质": mid,
                         "实验组均值": expr.loc[mid, es].astype(float).mean(),
                         "对照组均值": expr.loc[mid, cs].astype(float).mean(),
                         "log2FC": l, "P值": p, "Q值": q,
                         "是否显著": "yes" if sig else "no",
                         "方向": ("UP" if l > 0 else "DOWN") if sig else ""})

    res = pd.DataFrame(rows)
    summary = []
    for name in res["比较组"].unique():
        d = res[(res["比较组"] == name) & (res["是否显著"] == "yes")]
        summary.append({"比较组": name, "UP": int((d["方向"] == "UP").sum()),
                        "DOWN": int((d["方向"] == "DOWN").sum()),
                        "合计": len(d)})
    sm = pd.DataFrame(summary)

    labels = [s + SUFFIX for s in sm["比较组"]]
    up = sm["UP"].to_numpy()
    dn = sm["DOWN"].to_numpy()
    x = np.arange(len(labels))
    w = 0.34

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(8.6, 4.0),
                                   gridspec_kw={"width_ratios": [1, 1], "wspace": 0.78})
    for ax, horiz in ((ax1, False), (ax2, True)):
        if not horiz:
            b1 = ax.bar(x - w / 2, dn, w, color=COL_DOWN, edgecolor="none", label="DOWN")
            b2 = ax.bar(x + w / 2, up, w, color=COL_UP, edgecolor="none", label="UP")
            for bars in (b1, b2):
                for r in bars:
                    ax.text(r.get_x() + r.get_width() / 2, r.get_height() * 1.02,
                            f"{int(r.get_height())}", ha="center", va="bottom", fontsize=6.5)
            ax.set_xticks(x)
            ax.set_xticklabels(labels, fontsize=7, rotation=0)
            ax.set_ylabel("Number", fontsize=8)
            ax.set_ylim(0, max(up.max(), dn.max()) * 1.18)
        else:
            b1 = ax.barh(x - w / 2, dn, w, color=COL_DOWN, edgecolor="none", label="DOWN")
            b2 = ax.barh(x + w / 2, up, w, color=COL_UP, edgecolor="none", label="UP")
            for bars in (b1, b2):
                for r in bars:
                    ax.text(r.get_width() * 1.02, r.get_y() + r.get_height() / 2,
                            f"{int(r.get_width())}", ha="left", va="center", fontsize=6.5)
            ax.set_yticks(x)
            ax.set_yticklabels(labels, fontsize=7)
            ax.set_xlabel("Number", fontsize=8)
            ax.set_xlim(0, max(up.max(), dn.max()) * 1.18)
            ax.invert_yaxis()
        ax.legend(frameon=False, fontsize=7, loc="center left",
                  bbox_to_anchor=(1.015, 0.5), handlelength=0.9, labelspacing=0.5)
        ax.tick_params(axis="both", labelsize=7, length=2.5, width=0.6)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        for s in ("left", "bottom"):
            ax.spines[s].set_linewidth(0.7)
            ax.spines[s].set_color("#333333")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for ext in ("png", "pdf", "svg", "tif"):
        kw = {"dpi": 300} if ext in ("png", "tif") else {}
        fig.savefig(OUT_DIR / f"两组检验柱状图.{ext}", facecolor="white", **kw)
    # 交付前去掉 alpha 通道：期刊要求 RGB、白底
    from PIL import Image as _Img
    for _e in ("png", "tif"):
        _p = OUT_DIR / f"两组检验柱状图.{_e}"
        _im = _Img.open(_p)
        if _im.mode == "RGBA":
            _bg = _Img.new("RGB", _im.size, (255, 255, 255))
            _bg.paste(_im, mask=_im.split()[-1])
            _im.close()
            _tmp = _p.with_name(_p.stem + "_conv" + _p.suffix)
            _bg.save(_tmp, dpi=(300, 300), **({"compression": "tiff_lzw"} if _e == "tif" else {}))
            _bg.close()
            _tmp.replace(_p)
        else:
            _im.close()
    plt.close(fig)

    res["P值"] = res["P值"].map(lambda v: f"{v:.6g}")
    res["Q值"] = res["Q值"].map(lambda v: f"{v:.6g}")
    res["log2FC"] = res["log2FC"].map(lambda v: f"{v:.4f}")
    res.to_excel(OUT_DIR / "差异分析结果.xlsx", index=False)
    res.to_csv(OUT_DIR / "差异分析结果.csv", index=False, encoding="utf-8-sig")
    print(sm.to_string(index=False))
    print(f"阈值：{TEST} + {'Q' if USE_Q else 'P'}<{ALPHA} + |log2FC|>{LOG2FC}")


if __name__ == "__main__":
    main()
