"""medspectra 端到端演示。

运行：python -m medspectra.demo
"""

from __future__ import annotations

import numpy as np

from medspectra.preprocessing import snv, msc, savgol, derivative
from medspectra.variable_selection import cars, uve, spa
from medspectra.modeling import plsr, rpd, rmse
from medspectra.sensor_features import rgb_to_lab, color_features


def demo():
    rng = np.random.default_rng(3)
    n_samples, n_wl = 40, 100
    wl = np.linspace(400, 1000, n_wl)

    # 造光谱：前 10 个波长段与 y 真实相关（模拟 NIR 水吸收 970nm 附近）
    X = rng.normal(0, 1, (n_samples, n_wl))
    X += 0.05 * np.sin(wl / 50)[None, :]
    true_region = np.arange(60, 70)  # 970nm 附近
    y = X[:, true_region].mean(axis=1) * 3 + rng.normal(0, 0.3, n_samples)

    # 1. 预处理
    print("【预处理】")
    X_snv = snv(X)
    X_msc = msc(X)
    print(f"  SNV 后每样本均值≈0: {np.abs(X_snv.mean(axis=1)).max():.2e}")
    print(f"  SNV 后每样本 std≈1: {np.abs(X_snv.std(axis=1) - 1).max():.2e}")
    x_sm = savgol(X[0], 15, 3)
    print(f"  SG 平滑后首光谱噪声降低: std {X[0].std():.3f} -> {x_sm.std():.3f}")

    # 2. 变量选择
    print("\n【变量选择】")
    idx_cars = cars(X_snv, y, n_iter=20)
    idx_uve = uve(X_snv, y)
    idx_spa = spa(X_snv, y, n_select=15)
    print(f"  CARS 选中 {len(idx_cars)} 个变量，命中真实区(60-69) {len(set(idx_cars) & set(true_region))} 个")
    print(f"  UVE  选中 {len(idx_uve)} 个变量，命中真实区 {len(set(idx_uve) & set(true_region))} 个")
    print(f"  SPA  选中 {len(idx_spa)} 个变量")

    # 3. 建模 + RPD（用全谱 vs CARS 选变量对比）
    print("\n【建模 + RPD】")
    split = n_samples // 2
    tr, te = slice(0, split), slice(split, n_samples)
    m_full = plsr(X_snv[tr], y[tr], n_comp=5)
    yhat_full = np.asarray(m_full.predict(X_snv[te])).ravel()
    m_sel = plsr(X_snv[tr][:, idx_cars], y[tr], n_comp=5)
    yhat_sel = np.asarray(m_sel.predict(X_snv[te][:, idx_cars])).ravel()
    print(f"  全谱   R²={np.corrcoef(y[te], yhat_full)[0,1]**2:.3f}  RPD={rpd(y[te], yhat_full):.2f}  RMSE={rmse(y[te], yhat_full):.3f}")
    print(f"  CARS选 R²={np.corrcoef(y[te], yhat_sel)[0,1]**2:.3f}  RPD={rpd(y[te], yhat_sel):.2f}  RMSE={rmse(y[te], yhat_sel):.3f}")

    # 4. 电子眼色度
    print("\n【电子眼 CIELAB】")
    red = np.array([[200, 30, 30], [180, 25, 25], [220, 35, 40]], dtype=float)   # 红舌
    pale = np.array([[220, 180, 180], [210, 170, 175], [230, 190, 185]], dtype=float)  # 淡白舌
    lab_red = rgb_to_lab(red)
    lab_pale = rgb_to_lab(pale)
    print(f"  红舌   L*a*b* 均值: {np.round(lab_red.mean(0),1)}")
    print(f"  淡白舌 L*a*b* 均值: {np.round(lab_pale.mean(0),1)}")
    print(f"  红舌 a*(红绿轴) {lab_red.mean(0)[1]:.1f} > 淡白舌 {lab_pale.mean(0)[1]:.1f}（a* 越大越红）")
    print(f"  色度特征向量维度: {color_features(red).shape}")


if __name__ == "__main__":
    demo()
