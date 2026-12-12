"""超参数搜索：网格 / 随机 / 分层交叉验证。

为什么需要它
------------
"Lasso-Cox 调了几个 λ""随机森林树深度取多少"是方法学段必须写清楚的东西。
手工试参数的结果无法复现，也说不清选择依据。本模块把搜索过程本身变成产物：
每组参数的 CV 表现全部落表，最优组按**预先声明的指标**选出，不做事后挑选。

三个容易被忽略的细节，这里都处理了：

1. **折外评估**：每组参数的分数是 K 折折外的平均值，不是全数据拟合后再打分
2. **同折比较**：所有参数组合共用同一套折划分，否则参数间不可比
3. **不稳定提示**：最优与次优差距 <0.01 时会明确提示"差异在噪声范围内"，
   避免把随机波动写成"最优参数"

依赖说明：模型来自 :func:`kunai_std.ml.make_model`，默认 ``logit_np`` 零依赖可跑；
装了 scikit-learn 才能用 rf/xgb/lgbm 等。
"""
from __future__ import annotations

import itertools
from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np
import pandas as pd

from ..core.config import RunContext
from ..core.io import style
from ..core.result import Result
from ..core.validate import coerce_binary
from .curves import _stratified_folds, roc_curve
from .features import TabularEncoder
from .models import make_model


def param_grid(**kwargs: Sequence[Any]) -> list[dict[str, Any]]:
    """把 ``a=[1,2], b=['x','y']`` 展开成 4 组参数的列表（笛卡尔积）。

    保持首次出现的顺序，便于把结果表与论文里的"参数范围"对应。
    标量与字符串按单值处理（``{"max_depth": 5}`` 视作 1 组），
    否则 ``list(5)`` 会直接抛 ``TypeError: 'int' object is not iterable``。
    """

    def as_values(v: Any) -> list[Any]:
        if isinstance(v, (str, bytes)) or not hasattr(v, "__iter__"):
            return [v]
        return list(v)

    keys = list(kwargs)
    values = [as_values(kwargs[k]) for k in keys]
    if not keys:
        return []
    return [dict(zip(keys, combo, strict=False)) for combo in itertools.product(*values)]


def _to_py(v: Any) -> Any:
    """DataFrame 取出来的是 numpy 标量，写 metrics.json 前必须转原生类型。"""
    if isinstance(v, np.integer):
        return int(v)
    if isinstance(v, np.floating):
        return float(v)
    if isinstance(v, np.bool_):
        return bool(v)
    return v


def _fit_fold(model: str, params: dict, Xtr, ytr, Xva, yva, seed: int) -> float:
    clf = make_model(model, seed=seed, **params).fit(Xtr, ytr)
    if len(np.unique(yva)) < 2:
        return float("nan")
    return roc_curve(yva, clf.predict_proba(Xva)[:, 1])[1]


def _prepare(
    df: pd.DataFrame,
    outcome: str,
    features: Sequence[str],
    categorical: Sequence[str] | None,
    cv: int,
    seed: int,
):
    """数据准备只做一次：清洗、编码列划分、分层折。

    队列（:mod:`kunai_std.ml.queue`）要在**组合之间**暂停，如果每组参数都重新清洗编码，
    暂停就得等一轮完整搜索结束。所以把准备与打分拆开：prep 复用，组合逐个跑。
    """
    data = df.dropna(subset=[outcome]).copy()
    data[outcome] = coerce_binary(data[outcome], outcome)
    y = data[outcome].astype(int).to_numpy()
    cat = list(categorical) if categorical else [
        c for c in features if not pd.api.types.is_numeric_dtype(data[c])
    ]
    num = [c for c in features if c not in cat]
    folds = _stratified_folds(y, cv, seed)
    return data, y, folds, cat, num


def _score_combo(
    prep,
    features: Sequence[str],
    model: str,
    params: dict,
    seed: int,
    metric: str,
) -> dict:
    """单个参数组合的 K 折折外评分（所有组合共用同一套折，保证可比）。"""
    data, y, folds, cat, num = prep
    scores: list[float] = []
    failed = ""
    for f in folds:
        tr = np.setdiff1d(np.arange(len(data)), f)
        try:
            enc = TabularEncoder(numeric=num, categorical=cat)
            Xtr = enc.fit_transform(data.iloc[tr][list(features)])
            Xva = enc.transform(data.iloc[f][list(features)])
            s = _fit_fold(model, params, Xtr, y[tr], Xva, y[f], seed)
            if np.isfinite(s):
                scores.append(s)
        except Exception as exc:  # 某组参数不合法不应中断整个搜索
            failed = f"{type(exc).__name__}: {exc}"
            break
    return {
        "CV_" + metric: round(float(np.mean(scores)), 4) if scores else None,
        "SD": round(float(np.std(scores, ddof=1)), 4) if len(scores) > 1 else None,
        "折数": len(scores),
        "错误": failed,
    }


def _search(
    df: pd.DataFrame,
    outcome: str,
    features: Sequence[str],
    candidates: list[dict],
    model: str,
    cv: int,
    seed: int,
    categorical: Sequence[str] | None,
    metric: str,
) -> pd.DataFrame:
    prep = _prepare(df, outcome, features, categorical, cv, seed)
    rows = []
    for params in candidates:
        rows.append({**params, **_score_combo(prep, features, model, params, seed, metric)})
    table = pd.DataFrame(rows)
    key = "CV_" + metric
    table = table.sort_values(key, ascending=False, na_position="last").reset_index(drop=True)
    return table


def grid_search(
    df: pd.DataFrame,
    outcome: str,
    features: Sequence[str],
    grid: Mapping[str, Sequence[Any]] | list[dict],
    model: str = "logit_np",
    cv: int = 5,
    seed: int = 42,
    categorical: Sequence[str] | None = None,
    metric: str = "auc",
    run: RunContext | None = None,
    plot: bool = True,
    max_combos: int = 200,
) -> Result:
    """穷举网格搜索：所有组合的 CV 指标全部入表，最优组单独标注。"""
    candidates = grid if isinstance(grid, list) else param_grid(**grid)
    if not candidates:
        raise ValueError("参数网格为空")
    if len(candidates) > max_combos:
        raise ValueError(
            f"组合数 {len(candidates)} 超过 {max_combos}；请缩小网格或改用 random_search"
        )

    table = _search(df, outcome, features, candidates, model, cv, seed, categorical, metric)
    key = "CV_" + metric
    ok = table.loc[table[key].notna()]
    if ok.empty:
        errs = table.loc[table["错误"].astype(str).str.len() > 0, "错误"]
        hint = f"首个错误：{errs.iloc[0]}" if len(errs) else ""
        raise RuntimeError(f"所有参数组合都失败。{hint}（检查模型名与参数名是否匹配）")

    best = ok.iloc[0]
    best_params = {k: _to_py(best[k]) for k in candidates[0]}
    res = Result.create(f"超参数搜索（{model}）", run,
                        model=model, cv=cv, n_combos=len(candidates), seed=seed)
    res.add_table("search", table)
    res.add_metric("best_params", best_params)
    res.add_metric(f"best_cv_{metric}", float(best[key]))
    if len(ok) > 1:
        gap = float(best[key] - ok.iloc[1][key])
        res.add_metric("gap_to_second", round(gap, 4))
        if gap < 0.01:
            res.warn(f"最优与次优仅差 {gap:.4f}，差异在噪声范围内，不宜宣称某参数显著更优")
    res.add_text(
        f"{len(candidates)} 组参数 × {cv} 折；最优 {metric}={best[key]:.4f}，"
        f"参数 {res.metrics['best_params']}。"
    )

    if plot and len(table) > 1:
        plt = style()
        fig, ax = plt.subplots(figsize=(6, 3.6))
        vals = table[key].to_numpy(dtype=float)
        ax.plot(np.arange(len(vals)), vals, "o-", color="#2f54eb", ms=4)
        ax.set_xlabel("参数组合（按表现排序）")
        ax.set_ylabel(f"CV {metric.upper()}")
        ax.set_title("Grid search")
        res.add_figure(fig, "search_curve")
        plt.close(fig)

    res.save()
    return res


def random_search(
    df: pd.DataFrame,
    outcome: str,
    features: Sequence[str],
    grid: Mapping[str, Sequence[Any]],
    n_iter: int = 30,
    model: str = "logit_np",
    cv: int = 5,
    seed: int = 42,
    categorical: Sequence[str] | None = None,
    metric: str = "auc",
    run: RunContext | None = None,
    plot: bool = True,
) -> Result:
    """随机搜索：网格空间大时（>200 组）比穷举更划算，覆盖度反而更好。"""
    all_combos = param_grid(**grid)
    if not all_combos:
        raise ValueError("参数网格为空")
    rng = np.random.default_rng(seed)
    n = min(n_iter, len(all_combos))
    pick = rng.choice(len(all_combos), size=n, replace=False)
    candidates = [all_combos[i] for i in pick]
    return grid_search(df, outcome, features, candidates, model=model, cv=cv, seed=seed,
                       categorical=categorical, metric=metric, run=run, plot=plot)
