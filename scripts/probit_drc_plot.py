# -*- coding: utf-8 -*-
"""剂量-反应曲线（Probit 模型）平台卡片复现。

数据（正文给定 5 个剂量水平）：
    剂量 Dose  实验总数 Total  死亡数 Response
    10.2 / 50 / 44 ; 7.7 / 49 / 42 ; 5.1 / 46 / 24 ; 3.8 / 48 / 16 ; 2.6 / 50 / 6

模型：二项 Probit  Φ⁻¹(p) = β0 + β1·Dose，log 预处理=不处理、偏移 +0。
输出：预测曲线 + 95% 置信上/下限（probit 尺度 ±1.96 SE 后反变换），并标注 EC50。
"""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import statsmodels.api as sm
from matplotlib.lines import Line2D
from scipy import stats

OUT = Path("figures/剂量反应曲线Probit_平台复现")
OUT.mkdir(parents=True, exist_ok=True)

DOSE = np.array([10.2, 7.7, 5.1, 3.8, 2.6])
TOTAL = np.array([50, 49, 46, 48, 50])
RESP = np.array([44, 42, 24, 16, 6])

C_LINE = "#4A4A4A"
C_TITLE = "#333333"

plt.rcParams.update({
    "font.family": "Microsoft YaHei",
    "axes.unicode_minus": False,
    "axes.linewidth": 0.8,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "savefig.facecolor": "white",
})

order = np.argsort(DOSE)
dose, total, resp = DOSE[order], TOTAL[order], RESP[order]

X = sm.add_constant(dose)
y = np.column_stack([resp, total - resp])
model = sm.GLM(y, X, family=sm.families.Binomial(
    link=sm.families.links.Probit())).fit()

b0, b1 = model.params
cov = model.cov_params()
ec50 = float(-b0 / b1)

grid = np.linspace(0, dose.max() * 1.18, 400)
G = sm.add_constant(grid)
eta = G @ model.params
p = stats.norm.cdf(eta)

dp = stats.norm.pdf(eta)
grad = np.column_stack([dp, dp * grid])
se = np.sqrt(np.einsum("ij,jk,ik->i", grad, cov, grad))
lo = stats.norm.cdf(eta - 1.96 * se)
hi = stats.norm.cdf(eta + 1.96 * se)

fig, ax = plt.subplots(figsize=(5.7, 4.7), dpi=300)
ax.set_axisbelow(True)

ax.plot(grid, hi, color=C_LINE, lw=1.0, ls=(0, (1.2, 2.2)), zorder=2)
ax.plot(grid, lo, color=C_LINE, lw=1.0, ls=(0, (1.2, 2.2)), zorder=2)
ax.plot(grid, p, color=C_LINE, lw=1.1, ls="-", zorder=3)

ax.set_title("剂量反应图", fontsize=11, color=C_TITLE, pad=14)
ax.set_xlabel("剂量", fontsize=8.5, labelpad=5)
ax.set_ylabel("概率", fontsize=8.5, labelpad=8)

ax.set_xlim(0, grid.max())
ax.set_ylim(0, 1.0)
ax.set_yticks([0, 0.25, 0.50, 0.75, 1.00])
ax.set_yticklabels([f"{v:.2f}" for v in [0, 0.25, 0.50, 0.75, 1.00]])
ax.xaxis.set_major_locator(matplotlib.ticker.MultipleLocator(2))
ax.xaxis.set_major_formatter(matplotlib.ticker.FormatStrFormatter("%.2f"))
ax.tick_params(axis="both", labelsize=7.5, length=2.6, width=0.7, pad=3)

for s in ax.spines.values():
    s.set_color("#B0B0B0")
    s.set_linewidth(0.8)

handles = [
    Line2D([], [], color=C_LINE, lw=1.1, ls="-", label="剂量"),
    Line2D([], [], color=C_LINE, lw=1.0, ls=(0, (1.2, 2.2)), label="95% 下限"),
    Line2D([], [], color=C_LINE, lw=1.0, ls=(0, (1.2, 2.2)), label="95% 上限"),
]
ax.legend(handles=handles, loc="center left", bbox_to_anchor=(1.02, 0.47),
          frameon=False, fontsize=7.5, handlelength=2.6,
          handletextpad=0.6, labelspacing=0.5, borderaxespad=0)

fig.subplots_adjust(left=0.115, right=0.795, top=0.90, bottom=0.14)

base = OUT / "剂量反应曲线_Probit模型"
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

print(f"probit: Φ⁻¹(p) = {b0:.4f} + {b1:.4f}·Dose   (SE {model.bse[0]:.4f}, {model.bse[1]:.4f})")
print(f"EC50 = {ec50:.3f}")
for v in (0.1, 0.5, 0.9):
    z = stats.norm.ppf(v)
    print(f"  ED{int(v*100):02d} = {(z - b0)/b1:.3f}")
print("saved:", base.with_suffix(".png"))
