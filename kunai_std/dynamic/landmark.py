"""动态预测与时间验证：模型不是训一次用一辈子。

临床部署的真实问题是：模型在 2024 年训练，2025 年换了一批患者、换了透析机、
改了超滤方案，还准不准？静态的"训练/验证 7:3"回答不了。本模块给三件事：

1. **时间外部验证**（temporal split）：用早期数据训练、最后 N 个月做验证，
   模拟"上线后遇到新病人"的场景。文档里的"最后 6 个月作验证集"就是这一条。
2. **滚动更新**（rolling refit）：每过一段就纳入新数据重训，比较"固定模型 vs 定期更新"
   的性能差异。更新带来的提升，才是模型维护的量化依据。
3. **动态 AUC 曲线**：把验证期按时间分箱，看区分度是否随时间漂移。
   曲线往下掉说明数据分布变了（或定义变了），需要重新校准/重训。

为什么不用普通 K 折交叉验证
--------------------------
K 折会把"未来的病人"打散进训练集，等于让模型偷看未来。时间序列/纵向临床数据
必须按时间切，且切点之后的数据在训练时完全不可见。
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..core.config import RunContext
from ..core.io import fmt_p, style
from ..core.result import Result
from ..core.validate import coerce_binary, require_columns
from ..stats.linear import design_matrix
from ..stats.logistic import logit_fit

__all__ = ["temporal_split", "dynamic_eval", "rolling_refit"]


def temporal_split(
    panel: pd.DataFrame, time: str, holdout_frac: float = 0.3,
    holdout_units: int | None = None, by_time: bool = True,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """按时间切分：早期训练、晚期验证。

    ``holdout_frac``
        后 30% 的时间作为验证期（默认）。
    ``holdout_units``
        直接指定"最后 N 个时间单位"（如最后 6 个月 = 6，需 ``time`` 为月序号；
        为毫秒时间戳时请先自行换算成月）。
    """
    require_columns(panel, [time], "时间切分")
    d = panel.copy()
    d[time] = pd.to_numeric(d[time], errors="coerce")
    d = d[np.isfinite(d[time])]
    cut = (float(d[time].max() - holdout_units) if holdout_units
           else float(d[time].quantile(1 - holdout_frac)))
    train = d[d[time] <= cut].copy()
    test = d[d[time] > cut].copy()
    if len(train) < 30 or len(test) < 20:
        raise ValueError(f"切分后训练 {len(train)} / 验证 {len(test)} 行，样本不足")
    return train, test


def _fit_lr(df: pd.DataFrame, features: list[str], y: str) -> dict:
    """标准化后再拟合：透析变量的量纲差两个数量级（收缩压 140、超滤率 8），
    不标准化会让 Hessian 病态、Newton 迭代发散（SVD 不收敛）。
    """
    X, names, _ = design_matrix(df, features)
    yv = coerce_binary(df[y], y).astype(float).to_numpy()
    Xn = X[:, 1:]
    ok = np.isfinite(Xn).all(axis=1) & np.isfinite(yv)
    if ok.sum() < 30 or len(np.unique(yv[ok])) < 2:
        raise ValueError(f"可用样本仅 {int(ok.sum())} 行（含缺失），无法拟合")
    Xn, yv = Xn[ok], yv[ok]
    mu = Xn.mean(axis=0)
    sd = Xn.std(axis=0)
    sd[sd <= 0] = 1.0
    Z = np.column_stack([np.ones(len(Xn)), (Xn - mu) / sd])
    fit = logit_fit(Z, yv)
    return {"beta": fit["beta"], "mu": mu, "sd": sd, "features": features}


def _predict(fit: dict, df: pd.DataFrame) -> np.ndarray:
    X, _, _ = design_matrix(df, fit["features"])
    Xn = (X[:, 1:] - fit["mu"]) / fit["sd"]
    # 预测时遇到缺失（窗口不足）按训练均值处理，即标准化后的 0
    Xn = np.nan_to_num(Xn, nan=0.0, posinf=0.0, neginf=0.0)
    Z = np.column_stack([np.ones(len(X)), Xn])
    return 1.0 / (1.0 + np.exp(-(Z @ fit["beta"])))


def _auc(y: np.ndarray, p: np.ndarray) -> float:
    from ..stats.prediction import auc

    return float(auc(y, p))


def dynamic_eval(
    panel: pd.DataFrame,
    y: str,
    features: list[str],
    time: str,
    id: str,
    holdout_frac: float = 0.3,
    holdout_units: int | None = None,
    bins: int = 6,
    refit_every: int | None = None,
    plot: bool = True,
    run: RunContext | None = None,
) -> Result:
    """时间验证 + 动态 AUC 曲线（可带滚动重训）。

    ``refit_every``
        每隔多少个时间单位用"截至当时的所有数据"重训一次；``None`` 表示不更新
        （固定模型）。两者对比就是"模型要不要定期重训"的答案。

    输出
    ----
    ``overall``：训练期/验证期的 AUC、Brier、校准斜率；
    ``by_period``：验证期按时间分箱的动态 AUC；
    ``auc_curve`` / ``calibration``：两张图。
    """
    train, test = temporal_split(panel, time, holdout_frac=holdout_frac,
                                 holdout_units=holdout_units)
    fit0 = _fit_lr(train, features, y)
    test = test[np.isfinite(pd.to_numeric(test[y], errors="coerce"))].copy()
    yv = coerce_binary(test[y], y).astype(float).to_numpy()

    p_static = _predict(fit0, test)
    from ..stats.prediction import calibration_slope

    res = Result.create("动态预测与时间验证", run, n_train=int(len(train)),
                        n_test=int(len(test)), refit_every=refit_every or 0)

    def _block(pred: np.ndarray, label: str) -> dict:
        a = _auc(yv, pred)
        slope, _ = calibration_slope(yv, np.clip(pred, 1e-6, 1 - 1e-6))
        brier = float(np.mean((pred - yv) ** 2))
        return {"模型": label, "验证 AUC": round(a, 3), "Brier": round(brier, 3),
                "校准斜率": round(slope, 2), "n": len(yv)}

    rows = [_block(p_static, "固定模型（训练期数据）")]

    # 滚动重训：把验证期按时间切段，每段用"当时之前的所有数据"重训
    per_rows = []
    if refit_every:
        tvals = np.sort(test[time].unique())
        step = max(int(refit_every), 1)
        p_roll = np.full(len(test), np.nan)
        for i in range(0, len(tvals), step):
            seg_times = tvals[i:i + step]
            cutoff = float(seg_times[0])
            hist = panel[pd.to_numeric(panel[time], errors="coerce") < cutoff]
            if hist[y].nunique() < 2 or len(hist) < 50:
                continue
            fit_k = _fit_lr(hist, features, y)
            mask = test[time].isin(seg_times).to_numpy()
            p_roll[mask] = _predict(fit_k, test[mask])
        ok = np.isfinite(p_roll)
        if ok.sum() >= 20:
            rows.append(_block(p_roll[ok], f"滚动更新（每 {step} 个时间单位重训）"))
            res.add_metric("refit_rows", int(ok.sum()))

    res.add_table("overall", pd.DataFrame(rows))

    # 动态 AUC：验证期按时间分箱
    q = pd.qcut(test[time], q=min(bins, test[time].nunique()), duplicates="drop")
    for seg, idx in test.groupby(q, observed=True).groups.items():
        sub = test.loc[idx]
        ys = coerce_binary(sub[y], y).astype(float).to_numpy()
        ps = _predict(fit0, sub)
        if ys.sum() < 5 or (1 - ys).sum() < 5:
            continue
        per_rows.append({
            "时间段": str(seg), "n": len(sub), "事件数": int(ys.sum()),
            "AUC": round(_auc(ys, ps), 3),
            "事件率": f"{ys.mean():.1%}",
        })
    per = pd.DataFrame(per_rows)
    if not per.empty:
        res.add_table("by_period", per)
        drift = float(per["AUC"].iloc[-1] - per["AUC"].iloc[0])
        res.add_metric("auc_drift", round(drift, 3))
        if drift < -0.1:
            res.warn(f"验证期 AUC 从前段 {per['AUC'].iloc[0]:.3f} 降到后段 "
                     f"{per['AUC'].iloc[-1]:.3f}，提示分布漂移，需要重训或重新校准")

    if plot:
        plt = style()
        if not per.empty:
            fig, ax = plt.subplots(figsize=(7.0, 4.2))
            ax.plot(range(len(per)), per["AUC"], "o-", color="#2f54eb", lw=1.8)
            ax.axhline(0.5, color="grey", ls="--", lw=0.9)
            ax.set_xticks(range(len(per)))
            ax.set_xticklabels(per["时间段"], rotation=45, ha="right", fontsize=8)
            ax.set_ylim(0.4, 1.0)
            ax.set_xlabel("验证期时间段（按时间顺序）")
            ax.set_ylabel("AUC")
            ax.set_title("动态 AUC：验证期内的区分度漂移")
            fig.tight_layout()
            res.add_figure(fig, "auc_curve")
            plt.close(fig)

    base = rows[0]
    res.add_text(
        f"时间验证：训练期 {len(train)} 行 / 验证期 {len(test)} 行；"
        f"验证 AUC={base['验证 AUC']:.3f}，Brier={base['Brier']:.3f}，"
        f"校准斜率={base['校准斜率']:.2f}。"
    )
    if len(rows) > 1:
        delta = rows[1]["验证 AUC"] - rows[0]["验证 AUC"]
        res.add_text(
            f"滚动更新后验证 AUC={rows[1]['验证 AUC']:.3f}（Δ={delta:+.3f}）；"
            + ("更新有价值，建议部署时定期重训。" if delta > 0.01
               else "更新未带来实质提升，可降低重训频率。")
        )
    res.add_text(
        "时间验证比随机拆分更接近真实部署；若验证期结论明显变差，"
        "应先查定义/流程是否变了，再考虑重训。"
    )
    res.save()
    return res


def rolling_refit(
    panel: pd.DataFrame, y: str, features: list[str], time: str,
    step: int = 10, min_train: int = 200,
) -> pd.DataFrame:
    """逐段重训的明细：每段的训练量、验证 AUC。"""
    tvals = np.sort(pd.to_numeric(panel[time], errors="coerce").dropna().unique())
    rows = []
    yv_all = coerce_binary(panel[y], y).astype(float)
    for i in range(0, len(tvals), max(step, 1)):
        seg = tvals[i:i + max(step, 1)]
        cut = float(seg[0])
        t = pd.to_numeric(panel[time], errors="coerce")
        hist = panel[t < cut]
        if len(hist) < min_train or hist[y].nunique() < 2:
            continue
        fit = _fit_lr(hist, features, y)
        cur = panel[t.isin(seg)]
        if len(cur) < 10:
            continue
        ys = yv_all.loc[cur.index].to_numpy()
        if ys.sum() < 3 or (1 - ys).sum() < 3:
            continue
        rows.append({"起始时间": cut, "训练量": len(hist), "验证量": len(cur),
                     "AUC": round(_auc(ys, _predict(fit, cur)), 3)})
    return pd.DataFrame(rows)
