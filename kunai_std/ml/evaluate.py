"""二分类模型评价：指标 + Bootstrap 置信区间。

指标选择说明
------------
* **AUC**：区分度主指标，附 95%CI（Bootstrap，固定种子）
* **敏感度/特异度**：默认取约登指数最佳阈值；也可指定临床阈值
* **PPV/NPV**：随患病率变化，必须与样本患病率一起报告
* **Brier 分数**：整体准确度（概率校准），越小越好，0–1

不做 Delong 检验（需要额外实现且用途有限），组间 AUC 比较请用 Bootstrap 差值。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats as st

from ..core.config import RunContext
from ..core.result import Result
from ..core.validate import coerce_binary


def metrics(y: np.ndarray, p: np.ndarray, threshold: float | None = None) -> dict:
    """核心指标字典（供训练与评价共用，不落盘）。"""
    y = np.asarray(y, dtype=int)
    p = np.asarray(p, dtype=float)
    if threshold is None:
        # 约登指数
        best_t, best_j = 0.5, -1.0
        for t in np.unique(np.round(p, 4)):
            tp = ((p >= t) & (y == 1)).sum()
            fp = ((p >= t) & (y == 0)).sum()
            sens = tp / max((y == 1).sum(), 1)
            spec = 1 - fp / max((y == 0).sum(), 1)
            if sens + spec - 1 > best_j:
                best_t, best_j = float(t), sens + spec - 1
        threshold = best_t

    pred = p >= threshold
    tp = int((pred & (y == 1)).sum())
    fp = int((pred & (y == 0)).sum())
    tn = int((~pred & (y == 0)).sum())
    fn = int((~pred & (y == 1)).sum())
    pos, neg = p[y == 1], p[y == 0]
    auc = float("nan")
    if pos.size and neg.size:
        ranks = st.rankdata(np.concatenate([pos, neg]))
        auc = float((ranks[: pos.size].sum() - pos.size * (pos.size + 1) / 2) / (pos.size * neg.size))

    sens = tp / max(tp + fn, 1)
    spec = tn / max(tn + fp, 1)
    ppv = tp / max(tp + fp, 1)
    npv = tn / max(tn + fn, 1)
    f1 = 2 * ppv * sens / max(ppv + sens, 1e-9)
    return {
        "auc": auc, "threshold": float(threshold),
        "sensitivity": sens, "specificity": spec,
        "ppv": ppv, "npv": npv, "accuracy": (tp + tn) / max(len(y), 1),
        "f1": f1, "brier": float(np.mean((p - y) ** 2)),
        "tp": tp, "fp": fp, "tn": tn, "fn": fn, "n": int(len(y)),
        "prevalence": float(y.mean()) if len(y) else float("nan"),
    }


def bootstrap_auc(
    y: np.ndarray, p: np.ndarray, n_boot: int = 500, seed: int = 42
) -> tuple[float, float]:
    rng = np.random.default_rng(seed)
    vals = []
    n = len(y)
    for _ in range(n_boot):
        idx = rng.integers(0, n, n)
        if len(np.unique(np.asarray(y)[idx])) < 2:
            continue
        vals.append(metrics(np.asarray(y)[idx], np.asarray(p)[idx])["auc"])
    vals = [v for v in vals if np.isfinite(v)]
    if not vals:
        return float("nan"), float("nan")
    return float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))


def evaluate_binary(
    y_true: np.ndarray | pd.Series,
    prob: np.ndarray | pd.Series,
    run: RunContext | None = None,
    threshold: float | None = None,
    n_boot: int = 500,
    label: str = "模型",
) -> Result:
    """评价一组预测概率，返回 Result（含指标表与 ROC 数据）。"""
    yy = coerce_binary(pd.Series(y_true), "outcome").astype(float).to_numpy()
    pp = pd.to_numeric(pd.Series(prob), errors="coerce").to_numpy(dtype=float)
    mask = np.isfinite(pp) & ~pd.isna(yy)
    yy, pp = yy[mask], pp[mask]
    if len(yy) < 10:
        raise ValueError("有效样本太少（<10），评价无意义")

    m = metrics(yy, pp, threshold)
    lo, hi = bootstrap_auc(yy, pp, n_boot=n_boot)
    res = Result.create(f"{label}评价", run, n=m["n"], prevalence=m["prevalence"])
    res.add_table("metrics", pd.DataFrame([{
        "指标": k, "值": round(v, 4) if isinstance(v, float) else v
    } for k, v in m.items()]))
    res.add_metric("auc", m["auc"])
    res.add_metric("auc_ci", f"{lo:.3f}–{hi:.3f}")
    res.add_metric("sensitivity", round(m["sensitivity"], 3))
    res.add_metric("specificity", round(m["specificity"], 3))
    res.add_metric("brier", round(m["brier"], 4))
    res.add_metric("threshold", round(m["threshold"], 3))
    res.add_text(
        f"AUC={m['auc']:.3f}（95%CI {lo:.3f}–{hi:.3f}），阈值 {m['threshold']:.3f} 时"
        f"敏感度 {m['sensitivity']:.1%}、特异度 {m['specificity']:.1%}、Brier={m['brier']:.3f}。"
    )
    res.save()
    return res


def compare_two_models(
    y_true, prob_a, prob_b, run: RunContext | None = None, n_boot: int = 500, seed: int = 42
) -> Result:
    """两个模型 AUC 的差值与 Bootstrap 95%CI（不依赖 DeLong）。"""
    yy = coerce_binary(pd.Series(y_true), "outcome").astype(float).to_numpy()
    pa = pd.to_numeric(pd.Series(prob_a), errors="coerce").to_numpy(dtype=float)
    pb = pd.to_numeric(pd.Series(prob_b), errors="coerce").to_numpy(dtype=float)
    mask = np.isfinite(pa) & np.isfinite(pb) & ~pd.isna(yy)
    yy, pa, pb = yy[mask], pa[mask], pb[mask]

    auc_a = metrics(yy, pa)["auc"]
    auc_b = metrics(yy, pb)["auc"]
    rng = np.random.default_rng(seed)
    diffs = []
    for _ in range(n_boot):
        idx = rng.integers(0, len(yy), len(yy))
        if len(np.unique(yy[idx])) < 2:
            continue
        diffs.append(metrics(yy[idx], pa[idx])["auc"] - metrics(yy[idx], pb[idx])["auc"])
    diffs = [d for d in diffs if np.isfinite(d)]
    lo, hi = (float(np.percentile(diffs, 2.5)), float(np.percentile(diffs, 97.5))) if diffs else (
        float("nan"), float("nan"))

    res = Result.create("两模型 AUC 比较", run, n=int(len(yy)))
    res.add_table("compare", pd.DataFrame([
        {"模型": "A", "AUC": round(auc_a, 4)},
        {"模型": "B", "AUC": round(auc_b, 4)},
        {"模型": "A−B", "AUC": round(auc_a - auc_b, 4),
         "95%CI": f"{lo:.4f}–{hi:.4f}", "P": "<0.05" if lo > 0 or hi < 0 else "≥0.05"},
    ]))
    res.add_metric("auc_a", auc_a)
    res.add_metric("auc_b", auc_b)
    res.add_metric("delta_ci", (lo, hi))
    res.save()
    return res


def metric_summary(y_true, prob, threshold: float | None = None,
                   n_boot: int = 500, seed: int = 42) -> dict:
    """单个模型的全套指标（dict，不落盘）：AUC+CI、敏感度、特异度、PPV/NPV、Brier。

    与 :func:`evaluate_binary` 的差别只是**返回类型**：这里给字典，方便拼一张大表；
    需要图、表、summary.md 时用前者。
    """
    yy = coerce_binary(pd.Series(y_true), "outcome").astype(float).to_numpy()
    pp = pd.to_numeric(pd.Series(prob), errors="coerce").to_numpy(dtype=float)
    mask = np.isfinite(pp) & ~pd.isna(yy)
    yy, pp = yy[mask], pp[mask]
    if len(yy) < 5:
        raise ValueError("有效样本不足 5 例")
    m = metrics(yy, pp, threshold)
    lo, hi = bootstrap_auc(yy, pp, n_boot=n_boot, seed=seed) if n_boot > 0 else (np.nan, np.nan)
    out = {
        "N": m["n"], "阳性数": int((yy == 1).sum()), "患病率": round(float(m["prevalence"]), 3),
        "AUC": round(m["auc"], 4),
        "AUC_95CI": f"{lo:.3f}-{hi:.3f}" if n_boot > 0 else "—",
        "阈值": round(m["threshold"], 3), "敏感度": round(m["sensitivity"], 3),
        "特异度": round(m["specificity"], 3), "PPV": round(m["ppv"], 3),
        "NPV": round(m["npv"], 3), "准确率": round(m["accuracy"], 3),
        "F1": round(m["f1"], 3), "Brier": round(m["brier"], 4),
    }
    return out


def metrics_table(y_true, models: dict[str, np.ndarray],
                  threshold: float | None = None, n_boot: int = 0) -> pd.DataFrame:
    """多个模型一次评价成表（每行一个模型），供论文 Table 2 直接用。

    ``models`` 形如 ``{"临床模型": p1, "组学模型": p2, "融合模型": p3}``。
    默认不做 Bootstrap（快），需要 CI 时传 ``n_boot=500``。
    """
    rows = []
    for name, prob in models.items():
        row = {"模型": name}
        row.update(metric_summary(y_true, prob, threshold, n_boot=n_boot))
        rows.append(row)
    return pd.DataFrame(rows)


def threshold_table(y_true, prob,
                    thresholds: tuple[float, ...] = (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9),
                    ) -> pd.DataFrame:
    """阈值敏感性表：同一模型在不同决策点上的敏感度/特异度/约登指数。

    临床落地常需要"宁可多收 20% 假阳性也不漏诊"的口径，这张表就是依据；
    只报 0.5 一个阈值会被问"为什么选 0.5"。
    """
    rows = []
    for t in thresholds:
        m = metrics(
            coerce_binary(pd.Series(y_true), "outcome").astype(float).to_numpy(),
            pd.to_numeric(pd.Series(prob), errors="coerce").to_numpy(dtype=float),
            t,
        )
        rows.append({"阈值": t, "敏感度": round(m["sensitivity"], 3),
                     "特异度": round(m["specificity"], 3),
                     "约登": round(m["sensitivity"] + m["specificity"] - 1, 3),
                     "PPV": round(m["ppv"], 3), "NPV": round(m["npv"], 3)})
    table = pd.DataFrame(rows)
    return table.sort_values("约登", ascending=False).reset_index(drop=True)
