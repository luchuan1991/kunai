"""网格搜索：同一份数据上跑「模型 × 超参」的组合，出一张可排序的对照表。

为什么放在 ml 线而不是前端
------------------------
前端只负责收集网格（JSON）与展示；重复切分、折内评估、失败组合的隔离都在这里做，
否则「网页跑出来的数」和「命令行跑出来的数」会不一致 —— 这是最容易被审稿人抓的点。

评估口径
--------
* 只在一份**分层留出的测试集**上做最终报告，交叉验证只用于挑组合（避免乐观偏倚）；
* 某个组合在该模型上不支持（如给随机森林搜 ``C``）→ 记「跳过」，不算失败；
* 真正抛异常（缺包、数值不收敛）→ 记「失败」并保留原因，不让整张表崩掉。

命令::

    kunai-std ml grid --data clinic.csv --outcome outcome --features age,crp \\
        --grid '{"model":["logit_np","logistic"],"C":[0.1,1,10]}'
"""
from __future__ import annotations

import itertools
import json
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from ..core.config import RunContext
from ..core.gaputil import auroc, progress
from ..core.result import Result

#: 各模型支持的超参（用于「跳过」判定，避免把 TypeError 当失败刷屏）
PARAM_SUPPORT: dict[str, set[str]] = {
    "C": {"logistic", "svm"},
    "gamma": {"svm"},
    "kernel": {"svm"},
    "n_estimators": {"random_forest", "extra_trees", "gradient_boosting", "xgboost", "lightgbm"},
    "max_depth": {"random_forest", "extra_trees", "gradient_boosting", "xgboost", "lightgbm"},
    "learning_rate": {"gradient_boosting", "xgboost", "lightgbm"},
    "n_neighbors": {"knn"},
    "max_iter": {"logit_np", "logistic", "mlp"},
}

#: 必须是整数的超参（表格里混入 NaN 会变成 float）
INT_PARAMS = {"n_estimators", "n_neighbors", "max_iter", "max_depth", "random_state"}

DEFAULT_GRID = {"model": ["logit_np", "logistic", "random_forest"], "C": [0.1, 1.0],
                "n_estimators": [200, 400]}


def _prepare(df: pd.DataFrame, outcome: str, features: list[str], impute: bool = True):
    data = df.copy()
    y = pd.to_numeric(data[outcome], errors="coerce")
    keep = y.notna()
    data, y = data.loc[keep], y.loc[keep].astype(int)
    X = data[features].copy()
    # 类别列 one-hot：医学表里 sex/stage 这类列几乎必然存在，不转就报错
    obj = [c for c in X.columns if X[c].dtype == object or str(X[c].dtype).startswith("category")]
    if obj:
        X = pd.get_dummies(X, columns=obj, drop_first=True)
    X = X.apply(pd.to_numeric, errors="coerce")
    if impute:
        # 注意：在**全表**上取中位数再拆分 = 信息泄漏（测试集的分布参与了训练端插补）。
        # 交叉验证/留出评价请传 impute=False，拆分后再用训练集中位数填充。
        X = X.fillna(X.median(numeric_only=True)).fillna(0.0)
    return X.to_numpy(float), y.to_numpy(int), list(X.columns)


def _expand(grid: dict, max_combos: int, default_model: str = "logit_np") -> list[dict]:
    """按模型展开：只把「该模型支持的超参」组成笛卡尔积。

    直接对全部键做笛卡尔积会得到一堆无效组合（如 logit_np + C、logistic + n_estimators），
    实测会「所有组合都被跳过」——用户看到的是「跑完了但没结果」。
    """
    models = grid.get("model") or [default_model]
    if not isinstance(models, (list, tuple)):
        models = [models]
    combos: list[dict] = []
    for name in models:
        keys = [k for k in grid if k != "model"
                and (k not in PARAM_SUPPORT or name in PARAM_SUPPORT[k])]
        vals = [grid[k] if isinstance(grid[k], (list, tuple)) else [grid[k]] for k in keys]
        for v in itertools.product(*vals):
            combos.append({"model": name, **dict(zip(keys, v))})
            if len(combos) >= max_combos:
                return combos
    return combos


def _folds(y: np.ndarray, k: int, seed: int):
    rng = np.random.default_rng(seed)
    idx = np.arange(len(y))
    parts = []
    for c in np.unique(y):
        ci = idx[y == c]
        rng.shuffle(ci)
        parts.append(np.array_split(ci, k))
    for i in range(k):
        te = np.concatenate([p[i] for p in parts])
        tr = np.setdiff1d(idx, te)
        yield tr, te


@dataclass
class GridConfig:
    model: str = "logit_np"
    param_grid: dict = field(default_factory=lambda: dict(DEFAULT_GRID))
    cv: int = 5
    test_size: float = 0.3
    seed: int = 42
    max_combos: int = 60
    scoring: str = "auc"


def grid_search(df: pd.DataFrame, outcome: str, features: list[str],
                model: str = "logit_np", param_grid: dict | str | None = None,
                cv: int = 5, test_size: float = 0.3, seed: int = 42,
                max_combos: int = 60, run: RunContext | None = None) -> Result:
    """在给定网格上做交叉验证选型，并在留出集上报告最优组合。"""
    from ..ml.models import available_models, make_model

    res = Result.create("网格搜索", run, cv=cv, test_size=test_size, seed=seed)
    grid = param_grid
    if isinstance(grid, str):
        try:
            grid = json.loads(grid) if grid.strip() else None
        except json.JSONDecodeError as exc:
            raise ValueError(f"param_grid 不是合法 JSON：{exc}") from exc
    if not grid:
        grid = dict(DEFAULT_GRID)

    X, y, feat_names = _prepare(df, outcome, features, impute=False)
    res.add_metric("样本量", int(len(y)))
    res.add_metric("阳性数", int(y.sum()))
    res.add_metric("实际特征数（含 one-hot）", len(feat_names))

    # 分层留出
    rng = np.random.default_rng(seed)
    tr_parts, te_parts = [], []
    for c in np.unique(y):
        ci = np.where(y == c)[0]
        rng.shuffle(ci)
        cut = max(1, int(round(len(ci) * test_size)))
        te_parts.append(ci[:cut])
        tr_parts.append(ci[cut:])
    te = np.concatenate(te_parts)
    tr = np.concatenate(tr_parts)

    # 只用**训练集**的中位数插补，再套到测试集；列全缺失时退化为 0
    med = np.nanmedian(X[tr], axis=0)
    med = np.where(np.isfinite(med), med, 0.0)
    X = np.where(np.isnan(X), med, X)

    combos = _expand(grid, max_combos, model)
    avail = set(available_models())
    rows = []
    for i, combo in enumerate(combos, 1):
        name = str(combo.get("model", model))
        kwargs = {k: v for k, v in combo.items() if k != "model"}
        skipped = [k for k in kwargs if k in PARAM_SUPPORT and name not in PARAM_SUPPORT[k]]
        if name not in avail:
            rows.append({**combo, "CV_AUC": np.nan, "状态": "不可用（未安装/未注册）"})
            progress(f"[{i}/{len(combos)}] {name} 不可用")
            continue
        if skipped:
            rows.append({**combo, "CV_AUC": np.nan, "状态": f"跳过（{name} 不支持 {', '.join(skipped)}）"})
            continue
        aucs = []
        try:
            for tr_i, te_i in _folds(y[tr], cv, seed):
                m = make_model(name, seed=seed, **kwargs)
                m.fit(X[tr][tr_i], y[tr][tr_i])
                p = m.predict_proba(X[tr][te_i])[:, 1]
                aucs.append(auroc(y[tr][te_i], p))
        except Exception as exc:
            rows.append({**combo, "CV_AUC": np.nan, "状态": f"失败：{type(exc).__name__}"})
            progress(f"[{i}/{len(combos)}] {name} 失败：{type(exc).__name__}")
            continue
        rows.append({**combo, "CV_AUC": round(float(np.mean(aucs)), 4),
                     "CV_SD": round(float(np.std(aucs)), 4), "状态": "完成"})
        progress(f"[{i}/{len(combos)}] {name} {kwargs} CV-AUC={np.mean(aucs):.3f}")

    table = pd.DataFrame(rows)
    if "CV_AUC" not in table or table["CV_AUC"].isna().all():
        res.add_table("网格结果", table)
        res.warn("没有任何组合跑通：先确认依赖（scikit-learn）与参数名是否被模型支持")
        res.save()
        return res

    table = table.sort_values("CV_AUC", ascending=False, na_position="last").reset_index(drop=True)
    res.add_table("网格结果（按 CV AUC 排序）", table)
    best = table.iloc[0]
    best_name = str(best.get("model", model))
    # 只取「该模型真正支持且非空」的超参：不同模型的网格列不同，直接整行塞会带进 NaN
    best_kwargs = {}
    for k in grid:
        if k == "model" or k not in table.columns:
            continue
        v = best[k]
        if pd.isna(v):
            continue
        if k in PARAM_SUPPORT and best_name not in PARAM_SUPPORT[k]:
            continue
        if k in INT_PARAMS:
            best_kwargs[k] = int(round(float(v)))     # 列里有 NaN → dtype 变 float，RF 会拒收 300.0
        elif isinstance(v, (np.floating, float)):
            best_kwargs[k] = float(v)
        elif isinstance(v, (np.integer, int)):
            best_kwargs[k] = int(v)
        else:
            best_kwargs[k] = v

    # 用全部训练集重训 + 留出集报告
    final = make_model(best_name, seed=seed, **best_kwargs)
    final.fit(X[tr], y[tr])
    p_te = final.predict_proba(X[te])[:, 1]
    test_auc = auroc(y[te], p_te)
    res.add_metric("最优模型", f"{best_name} {best_kwargs}".strip())
    res.add_metric("最优 CV AUC", float(best["CV_AUC"]))
    res.add_metric("留出集 AUC", round(test_auc, 4))
    res.add_metric("跑通组合数", int((table["状态"] == "完成").sum()))
    res.add_metric("总组合数", len(combos))
    res.add_text("CV 只用于挑组合，最终数字以留出集为准；同一 seed 复跑差异应 <0.005。")

    try:
        import matplotlib.pyplot as plt

        from ..core.io import style

        style()
        top = table[table["状态"] == "完成"].head(12)
        labels = [f"{r.get('model', model)}" for _, r in top.iterrows()]
        fig, ax = plt.subplots(figsize=(6.4, 3.2))
        ax.barh(range(len(top))[::-1], top["CV_AUC"].values, xerr=top.get("CV_SD", 0))
        ax.set_yticks(range(len(top))[::-1], labels, fontsize=8)
        ax.set_xlabel("交叉验证 AUC")
        ax.set_xlim(max(0.4, float(top["CV_AUC"].min()) - 0.05), 1.0)
        ax.set_title("网格搜索 Top-12")
        res.add_figure(fig, "grid_top")
    except Exception as exc:
        res.warn(f"图未生成：{type(exc).__name__}")

    res.save()
    return res
