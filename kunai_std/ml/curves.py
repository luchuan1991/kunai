"""评估曲线：ROC / PR / 学习曲线 / 多模型 ROC 叠加。

为什么不用 sklearn 的现成曲线
----------------------------
1. 本库默认零重依赖（本机无 sklearn 也能出图），曲线是论文里必出的图，不能挂在可选依赖上。
2. sklearn 的 ``roc_curve`` 不返回约登指数与对应阈值，而临床报告必须写"阈值取多少"。
3. 学习曲线真正要回答的是"**样本量再加有没有用**"，不是画两条线好看——
   训练集与验证集 AUC 的间隙比绝对高低更能说明过拟合。
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

import numpy as np
import pandas as pd
from scipy import stats as st

from ..core.config import RunContext
from ..core.io import style
from ..core.result import Result
from ..core.validate import coerce_binary, binary_array
from .features import TabularEncoder
from .models import make_model


def roc_curve(y, p, drop_intermediate: bool = True) -> tuple[pd.DataFrame, float]:
    """ROC 曲线点集与 AUC。

    返回的 DataFrame 列：``cutoff / sensitivity / 1-specificity / youden``。
    ``youden``（约登指数 = 敏感度+特异度−1）最大处即推荐阈值。
    """
    yv = binary_array(pd.Series(y), "outcome")
    pv = pd.to_numeric(pd.Series(p), errors="coerce").to_numpy(dtype=float)
    mask = np.isfinite(pv)
    yv, pv = yv[mask], pv[mask]
    if len(np.unique(yv)) < 2:
        raise ValueError("只有一个类别，ROC 无定义")

    order = np.argsort(-pv)
    yv, pv = yv[order], pv[order]

    # AUC 必须在 drop_intermediate 之前算：那一步只压缩曲线点（cutoff 去重），
    # 若在压缩后的 pv 上再用原始 yv 做布尔索引，长度对不上会直接 IndexError。
    pos, neg = pv[yv == 1], pv[yv == 0]
    ranks = st.rankdata(np.concatenate([pos, neg]))
    auc = (ranks[: pos.size].sum() - pos.size * (pos.size + 1) / 2) / (pos.size * neg.size)

    tp = np.cumsum(yv)
    fp = np.cumsum(1 - yv)
    tpr = tp / max(tp[-1], 1)
    fpr = fp / max(fp[-1], 1)
    if drop_intermediate:
        keep = np.r_[True, np.diff(pv) != 0]
        tpr, fpr, pv = tpr[keep], fpr[keep], pv[keep]
    table = pd.DataFrame({
        "cutoff": pv, "sensitivity": tpr, "1-specificity": fpr,
        "youden": tpr - fpr,
    })
    return table, float(auc)


def pr_curve(y, p) -> tuple[pd.DataFrame, float]:
    """PR 曲线与平均精度（AP）。

    阳性率低时 PR 曲线比 ROC 更能暴露"看起来 AUC 0.85、实际精确率 0.3"的问题。
    """
    yv = binary_array(pd.Series(y), "outcome")
    pv = pd.to_numeric(pd.Series(p), errors="coerce").to_numpy(dtype=float)
    mask = np.isfinite(pv)
    yv, pv = yv[mask], pv[mask]
    order = np.argsort(-pv)
    yv, pv = yv[order], pv[order]
    tp = np.cumsum(yv)
    fp = np.cumsum(1 - yv)
    precision = tp / np.maximum(tp + fp, 1)
    recall = tp / max(tp[-1], 1)
    keep = np.r_[True, np.diff(pv) != 0]
    table = pd.DataFrame({"cutoff": pv[keep], "precision": precision[keep],
                          "recall": recall[keep]})
    # numpy 2.x 移除了 np.trapz，用 scipy 的实现（本库本来依赖 scipy）
    from scipy.integrate import trapezoid

    # recall 随 cutoff 下降而递增，直接用原序积分（反序会得到负值）
    ap = float(trapezoid(precision[keep], recall[keep]))
    return table, ap


def _stratified_folds(y: np.ndarray, k: int, seed: int) -> list[np.ndarray]:
    """分层 K 折的验证集索引（零依赖，不引 sklearn）。"""
    rng = np.random.default_rng(seed)
    folds = [[] for _ in range(k)]
    for cls in (0, 1):
        idx = np.where(y == cls)[0]
        rng.shuffle(idx)
        for j, part in enumerate(np.array_split(idx, k)):
            folds[j].extend(part.tolist())
    return [np.array(sorted(f), dtype=int) for f in folds]


def learning_curve(
    df: pd.DataFrame,
    outcome: str,
    features: Sequence[str],
    sizes: Sequence[float] = (0.3, 0.5, 0.7, 0.9, 1.0),
    cv: int = 3,
    model: str = "logit_np",
    categorical: Sequence[str] | None = None,
    seed: int = 42,
    run: RunContext | None = None,
    plot: bool = True,
) -> Result:
    """学习曲线：样本量 vs 训练/验证 AUC。

    判读方式：验证曲线仍在上升 → 加样本有用；两条线间隙大且验证低 → 过拟合，
    应减特征或加正则，而不是继续堆样本。
    """
    data = df.dropna(subset=[outcome]).copy()
    data[outcome] = coerce_binary(data[outcome], outcome)
    cat = list(categorical) if categorical else [
        c for c in features if not pd.api.types.is_numeric_dtype(data[c])
    ]
    num = [c for c in features if c not in cat]

    rows = []
    for frac in sizes:
        n_sub = max(int(len(data) * frac), cv * 4)
        idx = np.random.default_rng(seed).permutation(len(data))[:n_sub]
        sub = data.iloc[idx].reset_index(drop=True)
        ys = sub[outcome].astype(int).to_numpy()
        if len(np.unique(ys)) < 2:
            continue
        folds = _stratified_folds(ys, cv, seed)
        tr_aucs, va_aucs = [], []
        for f in folds:
            tr = np.setdiff1d(np.arange(len(sub)), f)
            enc = TabularEncoder(numeric=num, categorical=cat)
            Xtr = enc.fit_transform(sub.iloc[tr][list(features)])
            Xva = enc.transform(sub.iloc[f][list(features)])
            clf = make_model(model, seed=seed).fit(Xtr, ys[tr])
            for X, yy, bucket in ((Xtr, ys[tr], tr_aucs), (Xva, ys[f], va_aucs)):
                pr = clf.predict_proba(X)[:, 1]
                if len(np.unique(yy)) > 1:
                    bucket.append(roc_curve(yy, pr)[1])
        if tr_aucs and va_aucs:
            rows.append({"样本量": n_sub, "训练AUC": round(float(np.mean(tr_aucs)), 4),
                         "验证AUC": round(float(np.mean(va_aucs)), 4),
                         "间隙": round(float(np.mean(tr_aucs) - np.mean(va_aucs)), 4)})

    table = pd.DataFrame(rows)
    if table.empty:
        raise ValueError("样本太少，无法绘制学习曲线")
    res = Result.create("学习曲线", run, n=int(len(data)), model=model, cv=cv)
    res.add_table("learning_curve", table)
    gap = float(table["间隙"].iloc[-1])
    res.add_metric("final_gap", round(gap, 4))
    if gap > 0.1:
        res.warn(f"训练与验证 AUC 相差 {gap:.3f}，提示过拟合：先减特征再谈加样本")
    slope = float(table["验证AUC"].iloc[-1] - table["验证AUC"].iloc[0])
    res.add_text(
        f"验证 AUC 从 {table['验证AUC'].iloc[0]:.3f} 升到 {table['验证AUC'].iloc[-1]:.3f}"
        f"（Δ={slope:+.3f}）；末尾间隙 {gap:.3f}。"
    )

    if plot:
        plt = style()
        fig, ax = plt.subplots(figsize=(5.2, 4))
        ax.plot(table["样本量"], table["训练AUC"], "o-", label="训练集", color="#d4380d")
        ax.plot(table["样本量"], table["验证AUC"], "s-", label="验证集", color="#2f54eb")
        ax.set_xlabel("训练样本量")
        ax.set_ylabel("AUC")
        ax.set_ylim(0.5, 1.02)
        ax.legend(frameon=False)
        ax.set_title("Learning curve")
        res.add_figure(fig, "learning_curve")
        plt.close(fig)

    res.save()
    return res


def cv_roc(
    y,
    oof: Mapping[str, np.ndarray],
    run: RunContext | None = None,
    title: str = "多模型 ROC",
) -> Result:
    """把多个模型的**折外预测**画在一张 ROC 上（论文 Figure 常用）。

    ``oof`` 必须是折外（out-of-fold）概率，不能是训练集拟合值——后者会让 AUC 虚高
    0.05–0.15。键名即图例名。
    """
    yv = binary_array(pd.Series(y), "outcome")
    res = Result.create(title, run, n=int(len(yv)), models=list(oof))
    rows = []
    plt = style()
    fig, ax = plt.subplots(figsize=(4.8, 4.4))
    colors = ["#2f54eb", "#d4380d", "#389e0d", "#d48806", "#722ed1", "#08979c"]
    for i, (name, prob) in enumerate(oof.items()):
        table, auc = roc_curve(yv, prob)
        rows.append({"模型": name, "AUC": round(auc, 4)})
        ax.plot(table["1-specificity"], table["sensitivity"], lw=1.6,
                color=colors[i % len(colors)], label=f"{name} (AUC={auc:.3f})")
    ax.plot([0, 1], [0, 1], "--", color="#bfbfbf", lw=1)
    ax.set_xlabel("1-特异度")
    ax.set_ylabel("敏感度")
    ax.legend(frameon=False, loc="lower right", fontsize=8)
    ax.set_title(title)
    res.add_table("auc", pd.DataFrame(rows))
    res.add_figure(fig, "roc")
    plt.close(fig)
    res.add_metric("best", max(rows, key=lambda r: r["AUC"])["模型"] if rows else None)
    res.save()
    return res
