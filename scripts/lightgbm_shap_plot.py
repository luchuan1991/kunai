# -*- coding: utf-8 -*-
"""lightGBM 非线性回归 图2（SHAP 蜂群图）平台卡片复现。

数据：data/prediction_model/lightGBM非线性回归.xlsx，100 行；y 为响应，x1–x8 为 8 个特征（均 0–1）。
当前环境无 lightgbm（Python 3.13 无预编译包），改用同为梯度提升树的 XGBoost，
用 pred_contrib=True 直接取 TreeSHAP 值，再按 shap.summary_plot 的蜂群算法绘制：
每个特征一行，横轴为 SHAP 值，颜色深浅表示该特征取值高低，点沿纵轴按密度抖动。
"""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import xgboost as xgb
from matplotlib.colors import LinearSegmentedColormap

XLSX = "data/prediction_model/lightGBM非线性回归.xlsx"
OUT = Path("figures/lightGBM非线性回归_平台复现")
OUT.mkdir(parents=True, exist_ok=True)

CMAP = LinearSegmentedColormap.from_list(
    "shap_purple_orange", ["#7B2D8E", "#C84A9B", "#F5A623"])

plt.rcParams.update({
    "font.family": "Arial",
    "axes.linewidth": 0.9,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "savefig.facecolor": "white",
})

df = pd.read_excel(XLSX)
feats = [c for c in df.columns if c != "y"]
X = df[feats]
y = df["y"]

model = xgb.XGBRegressor(n_estimators=300, max_depth=3, learning_rate=0.08,
                         subsample=0.9, colsample_bytree=0.9, random_state=42)
model.fit(X, y)

contrib = model.get_booster().predict(xgb.DMatrix(X), pred_contribs=True)
shap = contrib[:, :-1]                       # 最后一列是 base value
order = np.argsort(-np.abs(shap).mean(0))

fig, ax = plt.subplots(figsize=(6.8, 4.6), dpi=300)

for row, j in enumerate(order[::-1]):        # 最重要的排最上
    sv = shap[:, j]
    fv = X[feats[j]].to_numpy(float)
    fv = (fv - fv.min()) / (fv.max() - fv.min() + 1e-12)

    nb = 60
    bins = np.linspace(sv.min(), sv.max(), nb + 1)
    idx = np.clip(np.digitize(sv, bins) - 1, 0, nb - 1)
    ypos = np.zeros_like(sv)
    for b in np.unique(idx):
        m = idx == b
        k = m.sum()
        if k == 1:
            ypos[m] = row
        else:
            ypos[m] = row + np.linspace(-0.36, 0.36, k)

    ax.scatter(sv, ypos, c=fv, cmap=CMAP, s=11, alpha=0.95,
               edgecolors="none", zorder=3)

labels = [feats[j] for j in order[::-1]]
ax.set_yticks(range(len(labels)))
ax.set_yticklabels(labels, fontsize=8)
ax.set_ylim(-0.8, len(labels) - 0.2)
ax.set_xlabel("SHAP value (impact on model output)", fontsize=8.5, labelpad=6)
ax.tick_params(axis="x", labelsize=7.5, length=3, width=0.8, pad=3)
ax.tick_params(axis="y", length=0, pad=5)

for s in ("top", "right"):
    ax.spines[s].set_visible(False)
for s in ("left", "bottom"):
    ax.spines[s].set_color("#666666")

ax.axvline(0, color="#BBBBBB", lw=0.8, ls=(0, (3, 3)), zorder=1)

fig.subplots_adjust(left=0.115, right=0.985, top=0.975, bottom=0.135)

base = OUT / "lightGBM非线性回归_SHAP蜂群图"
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

imp = np.abs(shap).mean(0)
for j in np.argsort(-imp):
    print(f"{feats[j]:4s} mean|SHAP| = {imp[j]:.4f}")
print("saved:", base.with_suffix(".png"))
