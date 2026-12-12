"""建模进阶分析：多模型性能对比、单变量 ROC。

为什么单独成一个模块
--------------------
``train.py`` 回答"这个模型表现如何"，这里回答审稿人紧接着会问的两个问题：

1. **换一个模型会不会更好**（``compare_models``）——同一划分、同一编码器、
   同一评价口径下把几个模型放在一张分组柱状图里，避免"各自调参各报一个 AUC"
   这种不可比的比较；
2. **哪个变量单独就有判别力**（``uni_roc``）——每个特征单独算 AUC 并列成
   小多图，是筛选变量、发现"某个指标异常高 AUC"（多半是泄漏）最快的办法。

两者都复用 ``train`` 的编码器与划分函数，保证与主模型完全同源，
不出现"对比图里的 AUC 和训练结果对不上"。
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..core.config import RunContext
from ..core.io import style
from ..core.result import Result
from ..core.validate import coerce_binary, require_columns
from .curves import roc_curve
from .evaluate import metrics
from .features import TabularEncoder
from .models import make_model
from .split import split_cohort

__all__ = ["compare_models", "uni_roc"]

#: 默认对比的模型组合：一个零依赖基线 + 两个树模型，覆盖"线性 vs 非线性"
DEFAULT_MODELS = ["logit_np", "rf", "gbdt"]


def compare_models(
    df: pd.DataFrame,
    outcome: str,
    features: list[str],
    models: list[str] | None = None,
    test_size: float = 0.3,
    missing: str = "median",
    categorical: list[str] | None = None,
    seed: int = 42,
    plot: bool = True,
    run: RunContext | None = None,
) -> Result:
    """同一划分下对比多个模型的 Precision / Recall / F1 / AUC。

    关键设计：**只划分一次**，所有模型共用同一个测试集。若每个模型各自划分，
    差异里混入了抽样噪声，读者无法判断"是模型更好还是运气更好"。
    """
    require_columns(df, [outcome, *features], "模型对比")
    names = [m.strip() for m in (models or DEFAULT_MODELS) if m and m.strip()]
    if len(names) < 2:
        raise ValueError("至少选两个模型才有对比意义")

    data = df.copy()
    data[outcome] = coerce_binary(data[outcome], outcome)
    data = data.dropna(subset=[outcome])
    if data[outcome].nunique() < 2:
        raise ValueError("结局只有一个水平，无法建模")

    categorical = categorical or [c for c in features
                                  if not pd.api.types.is_numeric_dtype(data[c])]
    splits = split_cohort(data, outcome=outcome, test_size=test_size, seed=seed)
    train, test = splits["train"], splits["test"]
    if len(test) < 10:
        raise ValueError(f"测试集仅 {len(test)} 例，无法评价")

    enc = TabularEncoder(numeric=[c for c in features if c not in categorical],
                         categorical=categorical, missing=missing)
    X_tr = enc.fit_transform(train[features])
    X_te = enc.transform(test[features])
    y_tr = train[outcome].astype(int).to_numpy()
    y_te = test[outcome].astype(int).to_numpy()

    rows, curves = [], {}
    skipped = []
    for name in names:
        try:
            clf = make_model(name, seed=seed).fit(X_tr, y_tr)
            p_te = clf.predict_proba(X_te)[:, 1]
            m = metrics(y_te, p_te)
            rows.append({
                "模型": name,
                "AUC": round(float(m["auc"]), 4),
                "Precision": round(float(m["ppv"]), 4),
                "Recall": round(float(m["sensitivity"]), 4),
                "F1": round(float(m["f1"]), 4),
                "Accuracy": round(float(m["accuracy"]), 4),
                "Brier": round(float(m["brier"]), 4),
                "n_test": int(len(y_te)),
            })
            tbl, _ = roc_curve(y_te, p_te)
            curves[name] = tbl
        except Exception as exc:  # 缺 sklearn/xgboost 时只跳过该模型，不影响其余
            skipped.append(f"{name}：{type(exc).__name__}: {str(exc)[:80]}")

    if not rows:
        raise RuntimeError("所有模型都无法训练；" + "；".join(skipped))

    table = pd.DataFrame(rows).sort_values("AUC", ascending=False).reset_index(drop=True)
    best = table.iloc[0]
    res = Result.create("多模型性能对比", run, n_test=int(len(y_te)),
                        n_features=int(X_tr.shape[1]), best_model=str(best["模型"]),
                        best_auc=float(best["AUC"]))
    res.add_table("compare", table)
    if skipped:
        res.warn("以下模型被跳过：" + "；".join(skipped))

    if plot:
        plt = style()
        fig, ax = plt.subplots(figsize=(max(4.8, 0.62 * len(table) * 4 + 1.6), 3.9))
        metrics_names = ["Precision", "Recall", "F1", "AUC"]
        width = 0.8 / len(metrics_names)
        colors = ["#4C72B0", "#DD8452", "#55A868", "#C44E52"]
        xs = np.arange(len(table))
        for mi, mk in enumerate(metrics_names):
            ax.bar(xs + (mi - (len(metrics_names) - 1) / 2) * width, table[mk].to_numpy(),
                   width * 0.92, label=mk, color=colors[mi], edgecolor="white", linewidth=.6)
        ax.set_xticks(xs, table["模型"].astype(str), rotation=0 if len(table) <= 4 else 20)
        ax.set_ylim(0, 1.02)
        ax.set_ylabel("取值（测试集）")
        ax.set_title("模型性能对比")
        ax.legend(frameon=False, fontsize=8, ncol=4, loc="upper center",
                  bbox_to_anchor=(0.5, -0.12))
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(axis="y", color="#e8ebf2", linewidth=.7)
        ax.set_axisbelow(True)
        fig.tight_layout()
        res.add_figure(fig, "compare")
        plt.close(fig)

        # ROC 叠加图：同一测试集上把几条曲线放一起，比只看 AUC 数字直观
        fig2, ax2 = plt.subplots(figsize=(4.4, 4.1))
        for i, (name, tbl) in enumerate(curves.items()):
            ax2.plot(tbl["1-specificity"], tbl["sensitivity"], lw=1.7,
                     color=colors[i % len(colors)],
                     label=f"{name} (AUC={float(table.loc[table['模型'] == name, 'AUC'].iloc[0]):.3f})")
        ax2.plot([0, 1], [0, 1], ls="--", lw=1, color="#b9c2d4")
        ax2.set_xlabel("1 − 特异度")
        ax2.set_ylabel("敏感度")
        ax2.set_title("ROC 曲线（同一测试集）")
        ax2.legend(frameon=False, fontsize=7.5, loc="lower right")
        ax2.spines[["top", "right"]].set_visible(False)
        fig2.tight_layout()
        res.add_figure(fig2, "roc_overlay")
        plt.close(fig2)

    res.add_text(f"在 {len(y_te)} 例测试集上对比 {len(table)} 个模型；"
                 f"最优为 {best['模型']}（AUC={best['AUC']:.3f}）。")
    res.save()
    return res


def uni_roc(
    df: pd.DataFrame,
    outcome: str,
    features: list[str],
    max_panels: int = 6,
    bins: int = 5,
    run: RunContext | None = None,
) -> Result:
    """逐个特征画单变量 ROC（连续变量直接用原值当分数）。

    ``max_panels`` 只画前若干个——一张图上 20 个小 ROC 谁都看不清，
    完整的 AUC 表在 ``tables/uni_auc.csv`` 里，图只是给人看的入口。

    方向：AUC<0.5 时自动翻转分数（"值越低风险越高"），并在标题标注 ↺，
    否则读者会以为是模型错了。
    """
    require_columns(df, [outcome, *features], "单变量 ROC")
    data = df.copy()
    data[outcome] = coerce_binary(data[outcome], outcome)
    data = data.dropna(subset=[outcome])
    if data[outcome].nunique() < 2:
        raise ValueError("结局只有一个水平，无法计算 ROC")

    y = data[outcome].astype(int).to_numpy()
    rows, panels = [], []
    for col in features:
        s = data[col]
        if pd.api.types.is_numeric_dtype(s):
            v = pd.to_numeric(s, errors="coerce")
            v = v.fillna(v.median())
        else:
            # 分类变量：按类别的事件率编码（比随手 factorize 更接近临床含义）
            grp = data.groupby(s.astype(str))[outcome].mean()
            v = s.astype(str).map(grp)
            v = pd.to_numeric(v, errors="coerce").fillna(float(y.mean()))
        arr = v.to_numpy(dtype=float)
        flipped = False
        try:
            tbl, auc = roc_curve(y, arr)
            if auc < 0.5:
                tbl, auc = roc_curve(y, -arr)
                flipped = True
        except Exception:
            continue
        rows.append({"变量": col, "AUC": round(float(auc), 4), "方向": "反向" if flipped else "正向",
                     "n": int(len(y))})
        panels.append((col, tbl, auc, flipped))

    if not rows:
        raise ValueError("没有可用于 ROC 的变量（可能全为缺失或单一取值）")

    table = pd.DataFrame(rows).sort_values("AUC", ascending=False).reset_index(drop=True)
    res = Result.create("单变量 ROC", run, n=int(len(y)), n_vars=int(len(table)))
    res.add_table("uni_auc", table)

    plt = style()
    show = sorted(panels, key=lambda p: -p[2])[:max(1, int(max_panels))]
    ncol = 3 if len(show) >= 3 else len(show)
    nrow = int(np.ceil(len(show) / ncol))
    fig, axes = plt.subplots(nrow, ncol, figsize=(3.1 * ncol, 2.9 * nrow), squeeze=False)
    for i, (col, tbl, auc, flipped) in enumerate(show):
        ax = axes[i // ncol][i % ncol]
        # 阶梯线才是 ROC 的正确画法（阈值离散变化），折线会把分类变量画成斜线
        ax.step(tbl["1-specificity"], tbl["sensitivity"], where="post", lw=1.6, color="#4C72B0")
        ax.plot([0, 1], [0, 1], ls="--", lw=.9, color="#b9c2d4")
        ax.set_title(f"{col}{' ↺' if flipped else ''}", fontsize=9)
        ax.text(.97, .06, f"AUC={auc:.3f}", ha="right", va="bottom", fontsize=8,
                transform=ax.transAxes)
        ax.set_xlabel("1−特异度", fontsize=7.5)
        ax.set_ylabel("敏感度", fontsize=7.5)
        ax.tick_params(labelsize=7)
        ax.spines[["top", "right"]].set_visible(False)
    for j in range(len(show), nrow * ncol):
        axes[j // ncol][j % ncol].axis("off")
    fig.suptitle("单变量 ROC（↺ 表示按反方向计算）", fontsize=10)
    fig.tight_layout()
    res.add_figure(fig, "uni_roc")
    plt.close(fig)
    res.add_text(f"共 {len(table)} 个变量；AUC 最高为 {table.iloc[0]['变量']}"
                 f"（{table.iloc[0]['AUC']:.3f}）。单变量高 AUC 需排查泄漏（该变量是否参与了结局定义）。")
    res.save()
    return res
