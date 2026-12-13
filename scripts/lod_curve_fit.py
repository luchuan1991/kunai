# -*- coding: utf-8 -*-
"""剂量-反应曲线（LOD 评定）复现。

模型：二参数 log-logistic（下渐近 0、上渐近 1）
    P(x) = 1 / (1 + exp(-b * (ln x - ln e)))
    e 为 50% 阳性率对应浓度（EC50），b 为斜率。
该模型经逐像素比对验证与平台曲线一致（x=0.023→69.5%、0.092→91.6%、0.796→99.1%）。

LOD：P(x) = 0.95 的解析解。
95% 置信带：参数 delta 法。
LOD 的 95% CI：Fieller 反解（上界曲线达 95% 处为下限，下界曲线达 95% 处为上限）。
"""

import numpy as np
import pandas as pd
from scipy.optimize import curve_fit

XLSX = "data/regression/剂量-反应曲线（LOD评定）.xlsx"
P_LOD = 0.95


def model(x, b, e):
    return 1.0 / (1.0 + np.exp(-b * (np.log(x) - np.log(e))))


def pred_se(xv, b, e, cov):
    """预测值标准误（delta 法）。"""
    u = b * (np.log(xv) - np.log(e))
    p = 1.0 / (1.0 + np.exp(-u))
    dp = p * (1 - p)                      # dP/du
    g1 = dp * (np.log(xv) - np.log(e))    # dP/db
    g2 = dp * (-b / e)                    # dP/de
    var = g1 * g1 * cov[0, 0] + 2 * g1 * g2 * cov[0, 1] + g2 * g2 * cov[1, 1]
    return np.sqrt(np.maximum(var, 0.0))


def solve_p(target, b, e):
    return float(np.exp(np.log(e) + np.log(1.0 / target - 1.0) / (-b)))


df = pd.read_excel(XLSX)
x = df.iloc[:, 0].to_numpy(float)
y = df.iloc[:, 1].to_numpy(float)
order = np.argsort(x)
x, y = x[order], y[order]

popt, pcov = curve_fit(model, x, y, p0=[1.2, 0.012], maxfev=200000)
b, e = popt
resid = y - model(x, b, e)
rss = float((resid ** 2).sum())
res_var = rss / (len(x) - 2)
cov_abs = pcov * res_var / np.mean(resid ** 2) * 1.0

lod = solve_p(P_LOD, b, e)

grid = np.logspace(np.log10(0.002), np.log10(0.8), 800)
p = model(grid, b, e)
se = pred_se(grid, b, e, cov_abs)
lo_band, hi_band = p - 1.96 * se, p + 1.96 * se

i_hi = int(np.argmax(hi_band >= P_LOD))
i_lo = int(np.argmax(lo_band >= P_LOD))

print(f"b={b:.4f}  e(EC50)={e:.5f}  RSS={rss:.5f}  res_sd={np.sqrt(res_var):.4f}")
print(f"LOD(P=0.95) = {lod:.4f}")
print("拟合曲线抽查（与平台像素读数对照）:")
for xv, ref in [(0.010, 44.3), (0.023, 69.5), (0.092, 91.6), (0.217, 96.2), (0.796, 99.1)]:
    print(f"  x={xv:.3f}  fit={model(xv,b,e)*100:5.1f}%  平台={ref:4.1f}%  "
          f"band=[{model(xv,b,e)*100-196*pred_se(xv,b,e,cov_abs):.1f},"
          f"{model(xv,b,e)*100+196*pred_se(xv,b,e,cov_abs):.1f}]")
print(f"LOD 95%CI (Fieller) = [{grid[i_hi]:.4f}, {grid[i_lo]:.4f}]")
