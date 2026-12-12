# -*- coding: utf-8 -*-
"""
nomogram —— 列线图（开源实现，合并版）。

合并自两条去 onekey 化产线：
  - risk_nomogram：基于逻辑回归的完整列线图（solutions 版，支持 save_name 存图）。
  - draw_nomogram / nomogram：简化列线图与兼容入口（开源版，sol14/26/27/39
    通过 `nomogram.nomogram(...)` 调用）。
"""
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt


def draw_nomogram(coefs, intercept=0.0, feature_names=None, figsize=(10, 6), title="Nomogram"):
    """基于逻辑回归系数绘制简化列线图。"""
    coefs = dict(coefs)
    feature_names = feature_names or list(coefs.keys())
    fig, ax = plt.subplots(figsize=figsize)
    max_pts = 100.0
    y = 0.0
    for feat in feature_names:
        c = coefs.get(feat, 0.0)
        ax.plot([0, max_pts], [y, y], color="black", lw=1)
        for tt in np.linspace(0, 1, 6):
            x = tt * max_pts
            ax.text(x, y + 0.02, f"{c * (tt - 0.5) * 2:.1f}", ha="center", fontsize=7)
        ax.text(-4, y, feat, ha="right", va="center", fontsize=9)
        y += 1.0
    ax.set_xlim(-8, max_pts + 10)
    ax.set_ylim(-1, len(feature_names) + 1)
    ax.axis("off")
    ax.set_title(title)
    plt.tight_layout()
    return fig


def risk_nomogram(df, result='label', columns=None, width=8000, height=3000,
                  x_range='0.01,0.25,0.5,0.75,0.99', figsize=None, save_name=None, **kwargs):
    """基于逻辑回归的列线图。

    参数：
        df: 含特征列与结果列的数据
        result: 结果列名
        columns: 用于建模的特征列
        save_name: 若提供，则把图保存到该路径（否则仅返回 ax）
    """
    from sklearn.linear_model import LogisticRegression
    df = pd.DataFrame(df)
    if columns is None:
        columns = [c for c in df.columns if c != result]
    columns = [c for c in columns if c in df.columns]
    X = df[columns].astype(float)
    y = df[result].values.ravel()
    model = LogisticRegression(max_iter=1000)
    model.fit(X, y)
    coefs = model.coef_[0]
    intercept = model.intercept_[0]

    n_feat = len(columns)
    if figsize is None:
        figsize = (max(10, n_feat * 3.5), 8)
    fig, ax = plt.subplots(figsize=figsize)
    top = 0.55  # points 轴高度
    feat_height = (top - 0.08) / max(1, n_feat)

    # 计算每个特征到 points 的映射（points = coef * (x - xmin)/(xmax-xmin) * 100）
    point_ranges = []
    for i, c in enumerate(columns):
        xmin, xmax = X[c].min(), X[c].max()
        span = xmax - xmin if xmax != xmin else 1.0
        prange = abs(coefs[i]) * 100
        point_ranges.append((xmin, xmax, span, prange))
    total_max = max(1.0, sum(p[3] for p in point_ranges))

    for i, c in enumerate(columns):
        ypos = top - (i + 0.5) * feat_height
        xmin, xmax, span, prange = point_ranges[i]
        ax.text(-0.02, ypos + feat_height * 0.25, c, ha='right', va='center',
                fontsize=9, transform=ax.get_yaxis_transform())
        for j in range(6):
            frac = j / 5.0
            x_val = xmin + frac * span
            points = coefs[i] * frac * 100
            point_x = points / total_max
            ax.plot([point_x, point_x], [ypos, ypos + feat_height * 0.9],
                    color='black', lw=1)
            ax.text(point_x, ypos - feat_height * 0.3, f'{x_val:.2f}',
                    ha='center', va='top', fontsize=8)
        ax.plot([0, 1], [ypos, ypos], color='black', lw=1)

    # Total points 轴
    tp_y = top + 0.12
    ax.plot([0, 1], [tp_y, tp_y], color='black', lw=1)
    for j in range(6):
        frac = j / 5.0
        ax.text(frac, tp_y + 0.02, f'{frac * total_max:.0f}',
                ha='center', va='bottom', fontsize=8)

    # 概率轴
    prob_vals = [float(x) for x in x_range.split(',')]
    p_y = tp_y + 0.18
    ax.plot([0, 1], [p_y, p_y], color='black', lw=1)
    for p in prob_vals:
        logit = np.log(p / (1 - p)) if 0 < p < 1 else (np.inf if p >= 1 else -np.inf)
        frac = (logit - intercept) / total_max
        ax.text(frac, p_y + 0.02, f'{p:.2f}', ha='center', va='bottom', fontsize=8)

    ax.set_xlim(-0.05, 1.05)
    ax.set_ylim(-0.1, 1.1)
    ax.axis('off')
    ax.set_title('Nomogram', fontsize=12)
    plt.tight_layout()
    if save_name:
        import os
        parent = os.path.dirname(save_name)
        if parent:
            os.makedirs(parent, exist_ok=True)
        fig.savefig(save_name, dpi=300, bbox_inches='tight')
    return ax


def nomogram(data=None, **kwargs):
    """兼容入口（sol14/26/27/39 通过 ``nomogram.nomogram(...)`` 调用）。"""
    if data is not None:
        return risk_nomogram(data, **kwargs)
    return draw_nomogram(**kwargs)
