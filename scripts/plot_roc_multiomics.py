"""关联 ROC (multi-omics ROC comparison).

两套组学数据分别按样本计算"组学得分"(物质 z-score 的均值), 再取两者均值为
Combined 得分, 以分组为标签绘制 ROC 曲线并比较 AUC.

输出 data/关联ROC_output/: png(300dpi RGB) / pdf / svg / tiff(LZW)
                          + ROC_数据点.csv + ROC_阈值指标.csv
"""
import os

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import MultipleLocator
from sklearn.metrics import roc_curve, roc_auc_score

plt.rcParams.update({
    "font.family": "Arial",
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "svg.fonttype": "none",
    "axes.unicode_minus": False,
})

OMICS1 = ("data/prediction_model/关联ROC.xlsx", "Proteins")     # 数据一
OMICS2 = ("data/prediction_model/关联ROC1.xlsx", "Metabolites")  # 数据二
GROUP_FILE = "data/prediction_model/关联ROC2.xlsx"

OUTDIR = "data/关联ROC_output"
STEM = "关联ROC"

COLORS = {"Proteins": "#3B6FD4", "Metabolites": "#E8494A", "Combined": "#9B5FC0"}
DIAG = "#9ECAE1"


def load_mat(path):
    df = pd.read_excel(path)
    ids = df.iloc[:, 0].astype(str).str.strip()
    mat = df.iloc[:, 1:].apply(pd.to_numeric, errors="coerce")
    mat.index = ids
    return mat


def zscore(mat, cols):
    v = mat[cols].astype(float).values
    sd = v.std(axis=1, ddof=1, keepdims=True)
    sd[sd < 1e-12] = 1.0
    return (v - v.mean(axis=1, keepdims=True)) / sd


def score(mat, cols):
    """组学得分 = 该组学全部物质 z-score 的样本均值 (不做逐特征方向校正)."""
    return zscore(mat, cols).mean(axis=0)


def orient_omics(s, y):
    """组学层面方向校正: 若 AUC < 0.5 说明得分与阳性方向相反, 整体取反.

    只翻转整个得分向量, 不改变物质之间的相对关系, 保留真实的相互抵消.
    """
    return (-s if roc_auc_score(y, s) < 0.5 else s)


def main():
    os.makedirs(OUTDIR, exist_ok=True)
    g = pd.read_excel(GROUP_FILE)
    gmap = dict(zip(g.iloc[:, 0].astype(str).str.strip(), g.iloc[:, 1].astype(str).str.strip()))
    labels = sorted(set(gmap.values()))
    if len(labels) != 2:
        raise SystemExit(f"分组必须恰好两类, 当前 {labels}")
    pos = labels[1]

    m1, m2 = load_mat(OMICS1[0]), load_mat(OMICS2[0])
    cols = [c for c in m1.columns if c in gmap and c in m2.columns]
    y = np.array([1 if gmap[c] == pos else 0 for c in cols])

    s1_raw, s2_raw = score(m1, cols), score(m2, cols)
    s1, s2 = orient_omics(s1_raw, y), orient_omics(s2_raw, y)
    sc = {"Proteins": s1, "Metabolites": s2, "Combined": (s1 + s2) / 2}
    raw = {"Proteins": s1_raw, "Metabolites": s2_raw,
           "Combined": (s1_raw + s2_raw) / 2}

    fig, ax = plt.subplots(figsize=(5.2, 4.8), facecolor="white")
    fig.subplots_adjust(left=0.135, right=0.975, bottom=0.125, top=0.975)
    ax.set_axisbelow(True)
    ax.grid(True, which="major", color="#E8E8E8", linewidth=0.8)
    ax.grid(True, which="minor", color="#F2F2F2", linewidth=0.6)
    ax.xaxis.set_minor_locator(MultipleLocator(0.1))
    ax.yaxis.set_minor_locator(MultipleLocator(0.1))

    ax.plot([0, 1], [0, 1], color=DIAG, linewidth=1.0, zorder=1)

    rows, pts = [], []
    aucs = {}
    for name in ("Metabolites", "Proteins", "Combined"):
        s = sc[name]
        fpr, tpr, thr = roc_curve(y, s, drop_intermediate=False)
        auc = roc_auc_score(y, s)
        aucs[name] = auc
        ax.step(fpr, tpr, where="post", color=COLORS[name],
                linewidth=2.6 if name == "Combined" else 1.6,
                linestyle=(0, (3.2, 2.2)) if name == "Combined" else "-",
                label=f"{name}(AUC: {auc:.3f})", zorder=3 if name != "Combined" else 2)
        pts.append(pd.DataFrame({"omics": name, "fpr": fpr, "tpr": tpr}))
        # 约登指数最优点
        j = int(np.argmax(tpr - fpr))
        tn = ((s < thr[j]) & (y == 0)).sum()
        fp = ((s >= thr[j]) & (y == 0)).sum()
        fn = ((s < thr[j]) & (y == 1)).sum()
        tp = ((s >= thr[j]) & (y == 1)).sum()
        rows.append({
            "omics": name, "AUC": round(auc, 4), "cutoff": round(float(thr[j]), 4),
            "sensitivity": round(tp / max(tp + fn, 1), 3),
            "specificity": round(tn / max(tn + fp, 1), 3),
            "PPV": round(tp / max(tp + fp, 1), 3),
            "NPV": round(tn / max(tn + fn, 1), 3),
            "accuracy": round((tp + tn) / len(y), 3),
        })

    ax.set_xlim(-0.02, 1.02)
    ax.set_ylim(-0.02, 1.02)
    ax.set_xticks(np.arange(0, 1.01, 0.2))
    ax.set_yticks(np.arange(0, 1.01, 0.2))
    ax.set_xlabel("False positive rate", fontsize=10)
    ax.set_ylabel("True positive rate", fontsize=10)
    ax.tick_params(axis="both", which="major", labelsize=8.2, length=3.2, width=0.8,
                   direction="out", colors="#333333")
    ax.tick_params(axis="both", which="minor", length=1.6, width=0.6, colors="#333333")
    for sp in ax.spines.values():
        sp.set_linewidth(0.8)
        sp.set_color("#8A8A8A")

    leg = ax.legend(loc="lower right", frameon=False, fontsize=7.2,
                    handlelength=1.6, borderpad=0.2, labelspacing=0.45)
    leg._legend_box.align = "left"

    for ext, kw in (("png", dict(dpi=300)), ("pdf", {}), ("svg", {}),
                    ("tiff", dict(dpi=300, pil_kwargs={"compression": "tiff_lzw"}))):
        fig.savefig(f"{OUTDIR}/{STEM}.{ext}", facecolor="white", **kw)
    fig.savefig(f"{OUTDIR}/{STEM}_preview.png", dpi=130, facecolor="white")
    plt.close(fig)

    from PIL import Image
    for ext in ("png", "tiff"):
        path = f"{OUTDIR}/{STEM}.{ext}"
        im = Image.open(path)
        if im.mode != "RGB":
            kwargs = {"dpi": (300, 300)}
            if ext == "tiff":
                kwargs["compression"] = "tiff_lzw"
            im.convert("RGB").save(path, **kwargs)

    tab = pd.DataFrame(rows)
    tab.to_csv(f"{OUTDIR}/ROC_阈值指标.csv", index=False, encoding="utf-8-sig")
    pd.concat(pts).to_csv(f"{OUTDIR}/ROC_数据点.csv", index=False,
                          encoding="utf-8-sig", float_format="%.4f")

    print("分组:", labels, "| 阳性组:", pos, "| 样本", len(cols))
    print(tab.to_string(index=False))
    print("原始(未翻转) AUC:",
          {k: round(float(roc_auc_score(y, v)), 3) for k, v in raw.items()})
    # 逐特征方向校正的乐观口径, 供对照
    alt = {}
    for nm, mat in (("Proteins", m1), ("Metabolites", m2)):
        Z = zscore(mat, cols)
        sign = np.sign(Z[:, y == 1].mean(axis=1) - Z[:, y == 0].mean(axis=1))
        sign[sign == 0] = 1.0
        alt[nm] = (Z * sign[:, None]).mean(axis=0)
    alt["Combined"] = (alt["Proteins"] + alt["Metabolites"]) / 2
    print("逐特征定向 AUC:",
          {k: round(float(roc_auc_score(y, v)), 3) for k, v in alt.items()})
    print(f"[ok] {OUTDIR}")


if __name__ == "__main__":
    main()
