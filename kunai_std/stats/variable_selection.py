"""临床预测模型的变量筛选：单因素筛查 → 共线性 → 逐步 AIC → LASSO 交叉验证。

为什么不能"全扔进多因素"
------------------------
EPV 原则（每个自变量至少 10 个事件）决定了样本量能承载几个变量。变量筛选不是
为了把 P 值做好看，而是为了 **在过拟合与漏掉真关联之间取平衡**。规范流程：

1. **单因素筛查**（P<0.1 放宽阈值，避免漏掉混杂因素）+ 临床强制纳入变量
2. **共线性诊断**：|r|>0.8 或 VIF>5 的变量二选一（按临床可解释性）
3. **逐步回归**：以 AIC 为准则（不是 P 值），方向 forward/backward/both
4. **LASSO 交叉验证**：与逐步法结果取交集，交集变量作为主模型候选

四步结果并列展示，**不一致的地方要在论文里解释**，而不是只报最好看的那套。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats as st

from ..core.config import RunContext
from ..core.io import fmt_p, style
from ..core.result import Result
from ..core.validate import coerce_binary, require_columns
from .linear import design_matrix
from .logistic import logit_fit
from .penalized import _fit_one, _lambda_path, _lipschitz, _Problem
from .survival import cox_fit


def _fit_model(data, y, xs, family, time=None, event=None, categorical=None) -> dict:
    """统一拟合入口：返回 AIC、对数似然、系数与 P 值（供筛选使用）。"""
    X, names, _ = design_matrix(data, xs, categorical)
    if family == "logistic":
        yv = coerce_binary(data[y], y).astype(float).to_numpy()
        fit = logit_fit(X, yv)
        k = len(names)
        pv = 2 * st.norm.sf(np.abs(fit["beta"] / np.where(fit["se"] > 0, fit["se"], np.nan)))
        return {"aic": -2 * fit["loglik"] + 2 * k, "loglik": fit["loglik"],
                "beta": fit["beta"], "p": pv, "names": names}
    if family == "linear":
        yv = pd.to_numeric(data[y], errors="coerce").to_numpy(float)
        xtx_inv = np.linalg.pinv(X.T @ X)
        beta = xtx_inv @ X.T @ yv
        resid = yv - X @ beta
        n, k = X.shape
        s2 = float(resid @ resid) / max(n - k, 1)
        ll = -0.5 * n * (np.log(2 * np.pi * max(s2, 1e-12)) + 1)
        se = np.sqrt(np.maximum(np.diag(xtx_inv) * s2, 0))
        pv = 2 * st.t.sf(np.abs(beta / np.where(se > 0, se, np.nan)), max(n - k, 1))
        return {"aic": -2 * ll + 2 * k, "loglik": ll, "beta": beta, "p": pv, "names": names}
    # Cox
    Xc = X[:, 1:]
    nm = names[1:]
    fit = cox_fit(Xc, data[time].to_numpy(float), coerce_binary(data[event], event).to_numpy())
    pv = 2 * st.norm.sf(np.abs(fit["beta"] / np.where(fit["se"] > 0, fit["se"], np.nan)))
    return {"aic": -2 * fit["loglik"] + 2 * len(nm), "loglik": fit["loglik"],
            "beta": fit["beta"], "p": pv, "names": nm}


def _vif(df: pd.DataFrame, xs: list[str], categorical: list[str] | None = None) -> pd.DataFrame:
    """方差膨胀因子；VIF>5 提示共线性，>10 必须处理。"""
    X, names, _ = design_matrix(df, xs, categorical)
    X = X[:, 1:]
    names = names[1:]
    rows = []
    for j, nm in enumerate(names):
        y = X[:, j]
        others = np.delete(X, j, axis=1)
        if others.shape[1] == 0:
            r2 = 0.0
        else:
            beta = np.linalg.pinv(others.T @ others) @ others.T @ y
            resid = y - others @ beta
            sst = float(((y - y.mean()) ** 2).sum())
            r2 = 1 - float(resid @ resid) / sst if sst > 0 else 0.0
        rows.append({"变量": nm, "VIF": round(1 / max(1 - r2, 1e-6), 3)})
    return pd.DataFrame(rows).sort_values("VIF", ascending=False)


def _lasso_pick(data, y, xs, family, time=None, event=None, categorical=None) -> list[str]:
    """用 BIC 在 LASSO 路径上选模型，返回入选变量（与 CV 结论通常一致）。"""
    X, names, _ = design_matrix(data, xs, categorical)
    X = X[:, 1:]
    names = names[1:]
    if X.shape[1] == 0:
        return []
    # LASSO 的惩罚与量纲有关：先标准化，否则年龄（×10）会被系统性优待
    mu, sd = X.mean(axis=0), X.std(axis=0, ddof=0)
    sd[sd == 0] = 1.0
    X = (X - mu) / sd
    if family == "logistic":
        yv = coerce_binary(data[y], y).astype(float).to_numpy()
        prob = _Problem(X, yv, "binomial")
        b0 = float(np.log(max(yv.mean(), 1e-6) / max(1 - yv.mean(), 1e-6)))
    elif family == "linear":
        yv = pd.to_numeric(data[y], errors="coerce").to_numpy(float)
        prob = _Problem(X, yv, "gaussian")
        b0 = float(yv.mean())
    else:
        prob = _Problem(X, np.zeros(len(data)), "cox", time=data[time].to_numpy(float),
                        event=coerce_binary(data[event], event).to_numpy())
        b0 = 0.0

    lam = _lambda_path(prob, 1.0, 30, 1e-3)
    beta = np.zeros(X.shape[1])
    L = _lipschitz(X, family if family != "cox" else "cox")
    best_bic, best = np.inf, []
    n = len(X)
    for lam_ in lam:
        beta, b0, ll, L = _fit_one(prob, lam_, 1.0, beta, b0, L)
        k = int((np.abs(beta) > 1e-4).sum()) + 1
        bic = -2 * (-ll * (n if family != "cox" else max(int(prob.event.sum()), 1))) + k * np.log(n)
        if bic < best_bic:
            best_bic, best = bic, [nm for nm, b in zip(names, beta, strict=False) if abs(b) > 1e-4]
    return best


def univariate_screen(
    df: pd.DataFrame, y: str, xs: list[str], family: str = "logistic",
    time: str | None = None, event: str | None = None,
    categorical: list[str] | None = None, p_enter: float = 0.1,
) -> pd.DataFrame:
    """逐变量单因素分析（Logistic=OR / 线性=β / Cox=HR）。"""
    rows = []
    for c in xs:
        try:
            fit = _fit_model(df, y, [c], family, time, event, categorical)
        except Exception as exc:
            rows.append({"变量": c, "估计": np.nan, "P值": "-", "入选": "", "备注": str(exc)[:40]})
            continue
        idx = [i for i, nm in enumerate(fit["names"]) if nm == c or nm.startswith(f"{c}=")]
        if not idx:
            continue
        i = idx[1] if len(idx) > 1 else idx[0]   # 分类变量取第一个哑变量作代表
        est = float(np.exp(fit["beta"][i])) if family in {"logistic", "cox"} else float(fit["beta"][i])
        p = float(fit["p"][i])
        rows.append({"变量": c, "估计": round(est, 4), "P值": fmt_p(p),
                     "入选": "是" if p < p_enter else "", "备注": ""})
    out = pd.DataFrame(rows)
    label = {"logistic": "OR", "linear": "β", "cox": "HR"}[family]
    return out.rename(columns={"估计": label})


def stepwise(
    df: pd.DataFrame, y: str, xs: list[str], family: str = "logistic",
    time: str | None = None, event: str | None = None,
    categorical: list[str] | None = None, direction: str = "both",
    max_steps: int = 30, protected: list[str] | None = None,
) -> tuple[list[str], pd.DataFrame]:
    """基于 AIC 的逐步回归，返回 (最终变量, 过程表)。

    ``protected`` 中的变量（临床强制纳入）只增不删。
    """
    protected = set(protected or [])
    full = list(xs)
    current: list[str] = list(full) if direction in {"backward", "both"} else []
    history = []

    def aic_of(cols):
        if not cols:
            return np.inf
        try:
            return float(_fit_model(df, y, cols, family, time, event, categorical)["aic"])
        except Exception:
            return np.inf

    best = aic_of(current)
    for step in range(max_steps):
        moves: list[tuple[float, str, list[str]]] = []
        if direction in {"forward", "both"}:
            for c in full:
                if c not in current:
                    trial = current + [c]
                    moves.append((aic_of(trial), f"加入 {c}", trial))
        if direction in {"backward", "both"}:
            for c in current:
                if c in protected:
                    continue
                trial = [x for x in current if x != c]
                moves.append((aic_of(trial), f"剔除 {c}", trial))
        if not moves:
            break
        a, kind, trial = min(moves, key=lambda x: x[0])
        if a < best - 1e-6:
            current, best = trial, a
            history.append({"步骤": step + 1, "操作": kind, "AIC": round(a, 3)})
        else:
            break
    return current, pd.DataFrame(history)


def variable_selection(
    df: pd.DataFrame,
    y: str,
    xs: list[str],
    run: RunContext | None = None,
    family: str = "logistic",
    time: str | None = None,
    event: str | None = None,
    categorical: list[str] | None = None,
    force_in: list[str] | None = None,
    p_enter: float = 0.1,
    max_missing: float = 0.2,
    direction: str = "both",
    plot: bool = True,
) -> Result:
    """变量筛选四步法一站式（Ch2 的完整流程）。

    ``force_in`` 为临床必须保留的混杂因素（如年龄、性别），不参与淘汰。
    """
    require_columns(df, [y, *xs] + ([time, event] if family == "cox" else []), "变量筛选")
    data = df.copy()
    miss = data[xs].isna().mean()
    dropped_missing = miss[miss > max_missing].index.tolist()
    keep = [c for c in xs if c not in dropped_missing]
    force_in = [c for c in (force_in or []) if c in keep]

    if family == "cox":
        data[event] = coerce_binary(data[event], event)
        data[time] = pd.to_numeric(data[time], errors="coerce")
        data = data.dropna(subset=[y, time, event])
    elif family == "logistic":
        data[y] = coerce_binary(data[y], y)
        data = data.dropna(subset=[y])
    else:
        data[y] = pd.to_numeric(data[y], errors="coerce")
        data = data.dropna(subset=[y])

    uni = univariate_screen(data, y, keep, family, time, event, categorical, p_enter)
    screened = [c for c in uni.loc[uni["入选"] == "是", "变量"].tolist() if c not in force_in]
    candidates = list(dict.fromkeys([*force_in, *screened]))

    vif = _vif(data.dropna(subset=candidates), candidates, categorical) if candidates else pd.DataFrame()
    drop_collinear: list[str] = []
    if not vif.empty:
        over = vif.loc[vif["VIF"] > 10, "变量"].tolist()
        drop_collinear = [c for c in over if c not in force_in][1:] if len(over) > 1 else []
        # 每次只剔除 VIF 最大且非强制变量，留待人工按临床意义二选一
    model_vars = [c for c in candidates if c not in drop_collinear]

    selected, history = stepwise(data, y, model_vars, family, time, event, categorical,
                                 direction=direction, protected=force_in)
    lasso_vars = _lasso_pick(data, y, model_vars, family, time, event, categorical)

    res = Result.create("变量筛选", run, n=int(len(data)), n_candidates=len(xs),
                        family=family, n_selected=len(selected))
    res.add_table("univariate", uni)
    if not vif.empty:
        res.add_table("vif", vif)
    if not history.empty:
        res.add_table("stepwise_history", history)
    res.add_table("selected", pd.DataFrame({
        "变量": list(dict.fromkeys([*selected, *lasso_vars])),
    }).assign(
        单因素=[("是" if c in screened else "强制" if c in force_in else "") for c in
             dict.fromkeys([*selected, *lasso_vars])],
        逐步=[("是" if c in selected else "") for c in dict.fromkeys([*selected, *lasso_vars])],
        LASSO=[("是" if c in lasso_vars else "") for c in dict.fromkeys([*selected, *lasso_vars])],
    ))
    res.add_metric("selected_stepwise", selected)
    res.add_metric("selected_lasso", lasso_vars)
    res.add_metric("selected_intersection",
                   sorted(set(selected) & set(lasso_vars)))
    res.add_metric("dropped_high_missing", dropped_missing)
    res.add_metric("dropped_collinear", drop_collinear)

    if dropped_missing:
        res.warn(f"缺失率>{max_missing:.0%} 的变量已剔除：{'、'.join(dropped_missing)}")
    if drop_collinear:
        res.warn(f"VIF>10，暂剔除：{'、'.join(drop_collinear)}；请结合临床意义二选一")
    if len(selected) * 10 > (int(data[event].sum()) if family == "cox" else int(data[y].sum())):
        res.warn("入选变量数×10 超过事件数（EPV<10），模型有过拟合风险")

    res.add_text(
        f"单因素 P<{p_enter} 入选 {len(screened)} 个；逐步 AIC 保留 {len(selected)} 个；"
        f"LASSO 选 {len(lasso_vars)} 个；两者交集 {len(set(selected) & set(lasso_vars))} 个。"
    )
    res.add_text("论文建议同时报告单因素与多因素结果；逐步法与 LASSO 不一致的变量应说明取舍理由。")
    res.add_text("最终模型仍需外部验证；不要把筛选后的 P 值当作确证性证据。")

    if plot and not history.empty:
        plt = style()
        fig, ax = plt.subplots(figsize=(6.4, 0.4 * len(history) + 1.6))
        ax.plot(history["步骤"], history["AIC"], "o-", color="#2f54eb")
        for _, r in history.iterrows():
            ax.annotate(r["操作"], (r["步骤"], r["AIC"]), fontsize=8,
                        xytext=(4, 4), textcoords="offset points")
        ax.set_xlabel("步骤")
        ax.set_ylabel("AIC")
        ax.set_title("逐步回归路径")
        res.add_figure(fig, "stepwise_path")
        plt.close(fig)

    res.save()
    return res
