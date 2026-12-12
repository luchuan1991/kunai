"""特征筛选：稳定性（ICC）→ 方差 → 相关性 → 单变量 → Lasso。

与 HuangSir step3 的对应
-----------------------
HuangSir 的筛选链：ICC 稳定性（多勾画/多中心）→ 相关系数去冗余 → LASSO → 单因素。
顺序有讲究：**先用 ICC 剔掉"不稳定"的特征，再做相关性剪枝**，否则会把稳定但高相关的
特征误删，留下不稳定但独立的特征。

本模块的每一步都能单独跑，也能用 :func:`select_features` 串起来（返回 Result 记录
每一步删了什么、为什么）。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats as st

from ..core.config import RunContext
from ..core.result import Result


def icc_filter(
    df: pd.DataFrame, features: list[str], threshold: float = 0.75, n_readers: int = 2
) -> tuple[list[str], pd.DataFrame]:
    """ICC 稳定性筛选。

    要求 ``df`` 里每个特征有 ``n_readers`` 列（列名形如 ``feat__r1``/``feat__r2``），
    或用参数传入配对列。ICC<0.75 视为不稳定（Koo & Li 2016 的常用界值）。
    """
    rows = []
    for f in features:
        cols = [c for c in df.columns if c == f or c.startswith(f"{f}__r")]
        if len(cols) < n_readers:
            rows.append({"特征": f, "ICC": None, "保留": "是", "备注": "缺少重复勾画，默认保留"})
            continue
        data = df[cols[:n_readers]].apply(pd.to_numeric, errors="coerce").dropna()
        if len(data) < 5:
            rows.append({"特征": f, "ICC": None, "保留": "是", "备注": "样本不足"})
            continue
        from ..stats.reliability import icc21

        try:
            icc = icc21(data)["icc"]
        except Exception:
            icc = float("nan")
        keep = (icc == icc) and icc >= threshold
        rows.append({"特征": f, "ICC": round(float(icc), 4) if icc == icc else None,
                     "保留": "是" if keep else "否", "备注": ""})
    table = pd.DataFrame(rows)
    kept = table.loc[table["保留"] == "是", "特征"].tolist()
    return kept, table


def variance_filter(df: pd.DataFrame, features: list[str], eps: float = 1e-8) -> tuple[list[str], list[str]]:
    """去掉常数/近常数特征（方差≈0 的列对模型无信息，且会让标准化除零）。"""
    kept, dropped = [], []
    for f in features:
        v = pd.to_numeric(df[f], errors="coerce").var(ddof=1)
        (kept if (v == v and v > eps) else dropped).append(f)
    return kept, dropped


def corr_prune(
    df: pd.DataFrame, features: list[str], threshold: float = 0.9, by: str | None = None
) -> tuple[list[str], list[tuple[str, str, float]]]:
    """相关剪枝：|r|≥阈值时保留方差更大（信息量更多）的一个。"""
    corr = df[features].apply(pd.to_numeric, errors="coerce").corr().abs()
    order = (
        df[features].apply(pd.to_numeric, errors="coerce").var(ddof=1).sort_values(ascending=False).index
    )
    kept: list[str] = []
    dropped: list[tuple[str, str, float]] = []
    for f in order:
        clash = next(
            ((f, k, float(corr.loc[f, k])) for k in kept if corr.loc[f, k] >= threshold), None
        )
        if clash:
            dropped.append(clash)
        else:
            kept.append(f)
    return kept, dropped


def univariate(
    df: pd.DataFrame, features: list[str], outcome: str, task: str = "binary"
) -> pd.DataFrame:
    """单变量统计：二分类用 AUC/秩和，生存用 Cox 单因素（近似用 log-rank 分组）。"""
    rows = []
    y = df[outcome]
    for f in features:
        x = pd.to_numeric(df[f], errors="coerce")
        ok = x.notna() & y.notna()
        if ok.sum() < 10:
            continue
        if task == "binary":
            yy = pd.to_numeric(y[ok], errors="coerce")
            if yy.nunique() < 2:
                continue
            from ..ml.evaluate import metrics

            auc = metrics(yy.to_numpy(), x[ok].to_numpy(dtype=float))["auc"]
            p = st.mannwhitneyu(x[ok][yy == 1], x[ok][yy == 0]).pvalue
            rows.append({"特征": f, "AUC": round(float(auc), 4),
                         "P值": float(p), "方向": "正" if auc >= 0.5 else "负"})
        else:
            rho, p = st.spearmanr(x[ok], pd.to_numeric(y[ok], errors="coerce"))
            rows.append({"特征": f, "Spearman": round(float(rho), 4), "P值": float(p)})
    out = pd.DataFrame(rows)
    return out.sort_values("P值").reset_index(drop=True) if not out.empty else out


def lasso_select(
    df: pd.DataFrame, features: list[str], outcome: str, seed: int = 42, max_features: int = 20
) -> tuple[list[str], pd.DataFrame]:
    """Lasso（需要 sklearn）。返回入选特征与系数表。"""
    try:
        from sklearn.linear_model import LassoCV, LogisticRegressionCV
    except ImportError as exc:
        raise ImportError("Lasso 需要 scikit-learn：pip install scikit-learn") from exc

    X = df[features].apply(pd.to_numeric, errors="coerce")
    X = X.fillna(X.median())
    y = pd.to_numeric(df[outcome], errors="coerce")
    mask = y.notna()
    X, y = X[mask], y[mask]

    if y.nunique() <= 2:
        model = LogisticRegressionCV(
            Cs=10, cv=5, penalty="l1", solver="liblinear", max_iter=2000, random_state=seed
        )
        model.fit(X, y)
        coef = model.coef_.reshape(-1)
    else:
        model = LassoCV(cv=5, random_state=seed, max_iter=10000).fit(X, y)
        coef = model.coef_

    table = pd.DataFrame({"特征": features, "系数": coef})
    table["abs"] = table["系数"].abs()
    table = table.sort_values("abs", ascending=False).drop(columns="abs").reset_index(drop=True)
    chosen = table.loc[table["系数"].abs() > 1e-8, "特征"].tolist()[:max_features]
    return chosen, table


def select_features(
    df: pd.DataFrame,
    outcome: str | None = None,
    features: list[str] | None = None,
    run: RunContext | None = None,
    icc_threshold: float = 0.75,
    corr_threshold: float = 0.9,
    use_lasso: bool = True,
    max_features: int = 20,
    task: str = "binary",
) -> Result:
    """完整筛选链：ICC → 方差 → 相关 → （可选）Lasso。"""
    features = features or [c for c in df.columns if c not in {outcome, "ID"}]
    res = Result.create("影像组学特征筛选", run, n_in=len(features), task=task)

    kept, icc_tab = icc_filter(df, features, icc_threshold)
    res.add_table("icc", icc_tab)
    res.add_metric("n_after_icc", len(kept))

    kept, dropped_var = variance_filter(df, kept)
    kept, corr_dropped = corr_prune(df, kept, corr_threshold)
    res.add_metric("n_after_corr", len(kept))
    if corr_dropped:
        res.add_table("corr_dropped", pd.DataFrame(
            [{"被删": a, "保留": b, "r": round(r, 3)} for a, b, r in corr_dropped]
        ))

    if outcome and outcome in df.columns:
        uni = univariate(df, kept, outcome, task)
        if not uni.empty:
            res.add_table("univariate", uni.head(50))
            sig = uni.loc[uni["P值"] < 0.05, "特征"].tolist()
            if len(sig) >= 5:
                kept = sig

    lasso_tab = None
    if use_lasso and outcome and len(kept) >= 5:
        try:
            chosen, lasso_tab = lasso_select(df, kept, outcome, max_features=max_features)
            if chosen:
                kept = chosen
            res.add_table("lasso", lasso_tab.head(50))
        except ImportError as exc:
            res.warn(str(exc))
    elif use_lasso and not outcome:
        res.warn("未提供 outcome，跳过 Lasso（无监督筛选只能到相关性）")

    res.add_metric("selected", kept)
    res.add_metric("n_out", len(kept))
    res.add_text(
        f"{len(features)} → {len(kept)} 个特征；"
        f"ICC≥{icc_threshold}、|r|<{corr_threshold}"
        + ("、Lasso 非零" if lasso_tab is not None else "")
        + "。筛选必须在训练集内完成，外部验证集不得重复筛选。"
    )
    res.save()
    return res
