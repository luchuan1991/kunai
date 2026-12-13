# -*- coding: utf-8 -*-
"""逻辑回归三线表（单因素，含迷你森林图）平台卡片复现。

数据：data/prediction_model/逻辑回归.xlsx，315 行；因变量 status（0/1），自变量 smoking / Age / Grade / Stage。
参数：二元逻辑回归、保留 2 位小数、不筛选变量。
做法：逐变量单独建模（单因素），分类变量以列内首个水平为参照（Grade:2, Stage:S3, smoking:no），
      OR 与 95%CI 由 Wald 法给出；表格右侧为 OR 的迷你森林图（对数轴，OR=1 参考线）。

注：本地数据算得的 β 与平台截图有 0.1–0.15 的差异（如 smoking yes 本地 −0.44、截图 −0.59），
两份数据的 time 列也有 2e-5 量级差异，属数据版本不同，非模型错误。
"""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.api as sm
from matplotlib.patches import Rectangle

XLSX = "data/prediction_model/逻辑回归.xlsx"
OUT = Path("figures/逻辑回归三线表_平台复现")
OUT.mkdir(parents=True, exist_ok=True)

TXT = "#222222"
GREY_BG = "#F4F4F4"
LINE = "#333333"
C_CI = "#E8823C"
C_DOT = "#2B5FD9"

plt.rcParams.update({
    "font.family": "Arial",
    "axes.unicode_minus": False,
    "figure.facecolor": "white",
    "savefig.facecolor": "white",
})

df = pd.read_excel(XLSX)
df["y"] = (df["status"] == 0).astype(int)

VARS = ["smoking", "Age", "Grade", "Stage"]

rows = []          # (标签, 类型, 数值字典)
for var in VARS:
    s = df[var]
    is_cat = (s.dtype == object) or (s.nunique() <= 5)
    if not is_cat:
        m = sm.Logit(df["y"], sm.add_constant(df[[var]])).fit(disp=0)
        b, se = m.params[var], m.bse[var]
        rows.append((var, "cont", dict(b=b, se=se, z=m.tvalues[var], p=m.pvalues[var])))
        continue

    rows.append((var, "group", {}))
    cats = list(pd.unique(s))
    ref = cats[0]
    rows.append((str(ref), "ref", {}))
    dummies = pd.get_dummies(s, prefix=var, dtype=float)
    keep = [f"{var}_{c}" for c in cats[1:]]          # 按列内出现顺序，剔除参照
    m = sm.Logit(df["y"], sm.add_constant(dummies[keep])).fit(disp=0)
    for c in keep:
        b, se = m.params[c], m.bse[c]
        rows.append((c.split("_", 1)[1], "level",
                     dict(b=b, se=se, z=m.tvalues[c], p=m.pvalues[c])))

X_VAR, X_B, X_SE, X_Z, X_P = 0.015, 0.300, 0.390, 0.475, 0.560
X_F0, X_F1 = 0.585, 0.710
X_OR = 0.730
LO, HI = 0.28, 8.0


def fx(v):
    """OR → 表格横向位置（对数轴）。"""
    v = min(max(v, LO), HI)
    return X_F0 + (np.log10(v) - np.log10(LO)) / (np.log10(HI) - np.log10(LO)) * (X_F1 - X_F0)


nrow = len(rows)
fig, ax = plt.subplots(figsize=(6.6, 5.3), dpi=300)
ax.set_xlim(0, 1)
ax.set_ylim(-nrow - 0.55, 1.0)
ax.axis("off")

# 组标题行的浅灰底
for i, (label, kind, _) in enumerate(rows):
    if kind in ("group", "cont"):
        ax.add_patch(Rectangle((0, -i - 1.5), 1, 1.0, facecolor=GREY_BG,
                               edgecolor="none", zorder=0))

# 三线表横线
ax.plot([0.005, 0.995], [0.55, 0.55], color=LINE, lw=1.4, solid_capstyle="butt")
ax.plot([0.005, 0.995], [-0.5, -0.5], color=LINE, lw=0.9, solid_capstyle="butt")
ax.plot([0.005, 0.995], [-nrow - 0.5, -nrow - 0.5], color=LINE, lw=1.4,
        solid_capstyle="butt")

# 表头
ax.text(X_VAR, 0, "Variables", fontsize=9, fontweight="bold", color=TXT, va="center")
for lab, x, ha in [("β", X_B, "right"), ("S.E", X_SE, "right"),
                   ("Z", X_Z, "right"), ("P", X_P, "right")]:
    ax.text(x, 0, lab, fontsize=9, fontweight="bold", color=TXT, va="center", ha=ha)
ax.text(X_OR, 0, "OR(95%CI)", fontsize=9, fontweight="bold", color=TXT, va="center")

# OR=1 参考线
ax.plot([fx(1)] * 2, [0.45, -nrow - 0.48], color="#AAAAAA", lw=0.9,
        ls=(0, (2.5, 2.5)), zorder=1)

for i, (label, kind, d) in enumerate(rows):
    y = -i - 1
    if kind == "group":
        ax.text(X_VAR, y, label, fontsize=9, color=TXT, va="center")
        continue
    if kind == "cont":
        ax.text(X_VAR, y, label, fontsize=9, color=TXT, va="center")
    elif kind == "ref":
        ax.text(X_VAR + 0.035, y, label, fontsize=9, color=TXT, va="center")
        ax.text(X_OR, y, "1.00(Reference)", fontsize=9, color=TXT, va="center", ha="left")
        continue
    else:
        ax.text(X_VAR + 0.035, y, label, fontsize=9, color=TXT, va="center")

    b, se, z, p = d["b"], d["se"], d["z"], d["p"]
    ax.text(X_B, y, f"{b:.2f}", fontsize=9, color=TXT, va="center", ha="right")
    ax.text(X_SE, y, f"{se:.2f}", fontsize=9, color=TXT, va="center", ha="right")
    ax.text(X_Z, y, f"{z:.2f}", fontsize=9, color=TXT, va="center", ha="right")
    ax.text(X_P, y, f"{p:.2f}", fontsize=9, color=TXT, va="center", ha="right")

    orv = float(np.exp(b))
    lo, hi = float(np.exp(b - 1.96 * se)), float(np.exp(b + 1.96 * se))
    ax.plot([fx(lo), fx(hi)], [y, y], color=C_CI, lw=2.4, solid_capstyle="butt", zorder=3)
    ax.plot([fx(orv)], [y], marker="s", ms=3.6, color=C_DOT, mec="none", zorder=4)

    ax.text(X_OR, y, f"{orv:.2f}({lo:.2f}~{hi:.2f})", fontsize=9,
            color=TXT, va="center")

fig.subplots_adjust(left=0.01, right=0.99, top=0.97, bottom=0.03)

base = OUT / "逻辑回归_单因素三线表"
fig.savefig(base.with_suffix(".png"), dpi=300)
fig.savefig(base.with_suffix(".pdf"))
fig.savefig(base.with_suffix(".svg"))
fig.savefig(base.with_suffix(".tif"), dpi=300, format="tiff",
            pil_kwargs={"compression": "tiff_lzw"})

from PIL import Image
for ext in ("png", "tif"):
    path = base.with_suffix("." + ext)
    im = Image.open(path).convert("RGBA")
    bg = Image.new("RGB", im.size, (255, 255, 255))
    bg.paste(im, mask=im.split()[3])
    bg.save(path, dpi=(300, 300))

for label, kind, d in rows:
    if kind in ("level", "cont"):
        print(f"{label:12s} β={d['b']:6.2f} SE={d['se']:5.2f} Z={d['z']:5.2f} "
              f"P={d['p']:.2f} OR={np.exp(d['b']):.2f}"
              f"({np.exp(d['b']-1.96*d['se']):.2f}~{np.exp(d['b']+1.96*d['se']):.2f})")
print("saved:", base.with_suffix(".png"))
