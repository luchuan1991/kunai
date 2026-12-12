# -*- coding: utf-8 -*-
"""模型比选：小网格搜索 + 嵌套验证，**效果不好时给「换设计」而不是换个算法**。

为什么单独做这一块，而不是扩 ``ml_model``：

* 平台原来的建模是「你选算法、我跑一遍」，超参不调、不做外层验证，
  得到的 AUC 是**乐观偏倚**的（同一批数据既选模型又评模型）。
* 更重要的一点：AUC 0.55 时继续在算法上找，是在噪声里挑最大值。
  这种情况正确的输出不是「用随机森林吧」，而是**「这批变量预测不了这个结局，
  要么换预测域，要么换终点，要么换设计」**。

所以本模块的输出分三块，缺一不可：

1. **比选表**：每个模型的外层合并表现 + 每折选出的超参（不是只报一个「最优」）；
2. **诊断**：单变量筛查（查泄漏）、过拟合差、校准斜率、事件数 / EPV；
3. **判读**：``usable`` / ``marginal`` / ``no_signal``，以及对应的下一步。

``no_signal`` 时**不给推荐模型**，只给重设计方向——这是刻意的：
把 0.55 的模型包装成「最优模型」是这类系统最容易犯的错。

复现信息（种子、折数、网格、库版本、数据 SHA-256）全部落盘到
``var/modelsel/``，声明段落里的每个数字都能回查。
"""
from __future__ import annotations

import hashlib
import json
import math
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

SEED = 42
OUTER_FOLDS = 5
INNER_FOLDS = 3
BOOT = 400

#: 判读阈值（改这三个数就改了整份结论，故集中在此并有测试守着）
SIGNAL_FLOOR = 0.60      # 低于此值视为「没有可用判别能力」
USABLE = 0.70            # 达到此值才敢说「可用」
LEAK_AUC = 0.95          # 单变量 AUC 超过此值 → 先查泄漏
OVERFIT_GAP = 0.10       # 内层最优 − 外层 超过此值 → 选择性偏倚明显


# ---------------------------------------------------------------------------
# 一、设计矩阵
# ---------------------------------------------------------------------------
@dataclass
class Design:
    X: np.ndarray
    y: np.ndarray
    names: list[str]
    n: int
    events: int
    event_rate: float
    dropped: list[dict[str, str]] = field(default_factory=list)
    time: np.ndarray | None = None
    sha256: str = ""
    outcome_levels: list[Any] = field(default_factory=list)


def _onehot(s: pd.Series, name: str, max_levels: int = 10) -> tuple[pd.DataFrame, str | None]:
    """低基数类别列转哑变量。层级太多就丢掉——那种列基本是 ID，塞进模型只会过拟合。"""
    v = s.astype("object").where(s.notna(), "（缺失）")
    levels = list(pd.unique(v))
    if len(levels) > max_levels:
        return pd.DataFrame(), f"{name}：{len(levels)} 个取值，疑似 ID 列，已排除"
    return pd.get_dummies(v, prefix=name, drop_first=False, dtype=float), None


def build_design(df: pd.DataFrame, features: list[str], *,
                 outcome: str | None = None,
                 time: str | None = None, event: str | None = None) -> Design:
    """把原始表变成 ``X``（float，允许 NaN 交给管线插补）。

    两条对齐原则：

    * 编码只做一次、且**不看结局**，所以不构成标签泄漏；缩放与插补必须在 CV 内部做，
      那部分放进 Pipeline。这条界线容易搞混，故写在这里。
    * ``X`` / ``y`` / ``time`` 必须来自**同一批行**，否则交叉验证的折会对不上。
      所以先算行掩码，再统一 ``.loc``。
    """
    dropped: list[dict[str, str]] = []
    blocks: list[pd.DataFrame] = []
    for c in features:
        if c not in df.columns:
            dropped.append({"column": c, "why": "列不存在"})
            continue
        col = df[c]
        num = pd.to_numeric(col, errors="coerce")
        if num.notna().sum() >= max(3, int(0.5 * max(1, col.notna().sum()))):
            if num.nunique(dropna=True) <= 1:
                dropped.append({"column": c, "why": "取值唯一，无信息"})
                continue
            blocks.append(num.rename(c).to_frame())
        else:
            d, why = _onehot(col, c)
            if why:
                dropped.append({"column": c, "why": why})
            elif d.shape[1]:
                blocks.append(d)
            else:
                dropped.append({"column": c, "why": "无法编码"})
    if not blocks:
        raise ValueError("没有可用的预测变量（全部被排除）")

    Xdf = pd.concat(blocks, axis=1)

    # 行掩码：生存看时间+事件，二分类看结局
    mask = pd.Series(True, index=df.index)
    y = np.array([])
    t_arr = None
    levels: list[Any] = []
    if time is not None and event is not None:
        tv = pd.to_numeric(df[time], errors="coerce")
        ev = pd.to_numeric(df[event], errors="coerce")
        mask &= tv.notna() & ev.notna() & (tv >= 0)
        if int((ev > 0).sum()) == 0:
            raise ValueError(f"事件列「{event}」没有阳性事件（全为 0）")
        t_arr = tv[mask].to_numpy(dtype=float)
        y = (ev[mask] > 0).astype(float).to_numpy()
    elif outcome is not None:
        yv = pd.to_numeric(df[outcome], errors="coerce")
        levels = sorted(yv.dropna().unique())
        if len(levels) != 2:
            raise ValueError(f"结局「{outcome}」需恰好 2 个取值，实际 {len(levels)} 个")
        mask &= yv.notna()
        y = (yv[mask] == levels[1]).astype(float).to_numpy()

    Xdf = Xdf.loc[mask]
    keep = [c for c in Xdf.columns if Xdf[c].notna().sum() >= 3]
    for c in Xdf.columns:
        if c not in keep:
            dropped.append({"column": c, "why": "缺失过多（有效值 <3）"})
    Xdf = Xdf[keep]
    if Xdf.shape[1] == 0:
        raise ValueError("没有可用的预测变量（缺失过多）")

    n = int(Xdf.shape[0])
    if n == 0:
        raise ValueError("有效样本为 0（结局或时间列缺失过多）")
    if len(y) != n:
        raise ValueError(f"内部错误：X 有 {n} 行但 y 有 {len(y)} 行")
    events = int(y.sum())
    return Design(X=Xdf.to_numpy(dtype=float), y=y, names=list(Xdf.columns),
                  n=n, events=events, event_rate=events / n if n else 0.0,
                  dropped=dropped, time=t_arr, outcome_levels=levels)


# ---------------------------------------------------------------------------
# 二、模型族：只放「临床上真会被写进 Methods」的几类
# ---------------------------------------------------------------------------
def _pipe(scaler: bool, est: Any) -> Any:
    from sklearn.impute import SimpleImputer
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler

    steps: list[tuple[str, Any]] = [("imp", SimpleImputer(strategy="median"))]
    if scaler:
        steps.append(("sc", StandardScaler()))
    steps.append(("m", est))
    return Pipeline(steps)


def _zoo_binary() -> list[dict[str, Any]]:
    from sklearn.calibration import CalibratedClassifierCV
    from sklearn.ensemble import (ExtraTreesClassifier, HistGradientBoostingClassifier,
                                  RandomForestClassifier)
    from sklearn.linear_model import LogisticRegression
    from sklearn.svm import SVC

    return [
        {
            "id": "lr_l2", "label": "岭正则 Logistic（L2）", "family": "线性",
            "why": "临床预测的默认基线；系数可解释、校准通常最好，审稿人最认",
            "complex": False,
            "build": lambda: _pipe(True, LogisticRegression(
                l1_ratio=0.0, solver="lbfgs", max_iter=4000)),
            "grid": {"m__C": [0.01, 0.1, 1.0, 10.0]},
        },
        {
            "id": "lr_en", "label": "弹性网 Logistic（L1+L2）", "family": "线性+选择",
            "why": "变量多于事件数时首选；会自动把无用变量系数压到 0",
            "complex": False,
            "build": lambda: _pipe(True, LogisticRegression(
                solver="saga", max_iter=6000, tol=1e-4)),
            "grid": {"m__C": [0.05, 0.2, 1.0], "m__l1_ratio": [0.2, 0.5, 0.8]},
        },
        {
            "id": "svm_rbf", "label": "RBF 核 SVM", "family": "核方法",
            "why": "能拟合非线性边界；概率经 Platt 校准，故校准曲线要单看",
            "complex": True,
            # probability=True 在 sklearn 1.9 已弃用，官方替代是 CalibratedClassifierCV；
            # 顺带把「概率是否可信」变成模型自带的一环，而不是靠外部事后补
            "build": lambda: _pipe(True, CalibratedClassifierCV(
                SVC(kernel="rbf", random_state=SEED),
                method="sigmoid", cv=3, ensemble=False)),
            "grid": {"m__estimator__C": [0.5, 2.0, 10.0],
                     "m__estimator__gamma": ["scale", 0.01]},
        },
        {
            "id": "gbm", "label": "梯度提升树（HistGB）", "family": "集成-提升",
            "why": "表格数据的强基线；能自动处理缺失与交互，但小样本易过拟合",
            "complex": True,
            "build": lambda: HistGradientBoostingClassifier(
                max_iter=200, early_stopping=False, random_state=SEED),
            "grid": {"max_depth": [2, 3], "learning_rate": [0.05, 0.1],
                     "l2_regularization": [0.0, 1.0]},
        },
        {
            "id": "rf", "label": "随机森林", "family": "集成-装袋",
            "why": "稳健、对异常值不敏感；概率偏保守（趋向中间），校准常需重做",
            "complex": True,
            "build": lambda: _pipe(False, RandomForestClassifier(
                n_estimators=200, random_state=SEED, n_jobs=1)),
            "grid": {"m__max_depth": [None, 4], "m__min_samples_leaf": [1, 5]},
        },
        {
            "id": "et", "label": "极端随机树", "family": "集成-装袋",
            "why": "切分点随机化，方差比 RF 更小；适合特征多、样本少的场景",
            "complex": True,
            "build": lambda: _pipe(False, ExtraTreesClassifier(
                n_estimators=200, random_state=SEED, n_jobs=1)),
            "grid": {"m__max_depth": [None, 4], "m__min_samples_leaf": [1, 5]},
        },
    ]


def _zoo_survival() -> list[dict[str, Any]]:
    """生存：只有 Cox 的两种正则形式。

    没接 RSF / DeepSurv 不是省事：本环境没有 ``sksurv``，而自行实现一个
    未经外部验证的生存集成模型，产出的是「看起来先进」却无法辩护的结果。
    Cox 的弹性网已经是低事件数下最稳、也最容易被审稿人接受的选择。
    """
    return [
        {
            "id": "cox_l2", "label": "岭 Cox（L2）", "family": "半参数",
            "why": "生存分析的默认基线；比例风险假设可检验",
            "complex": False,
            "grid": {"penalizer": [0.01, 0.1, 1.0], "l1_ratio": [0.0]},
        },
        {
            "id": "cox_en", "label": "弹性网 Cox", "family": "半参数+选择",
            "why": "高维或强共线时比岭 Cox 稳；能把无用变量压到 0",
            "complex": True,
            "grid": {"penalizer": [0.01, 0.1, 1.0], "l1_ratio": [0.5, 0.9]},
        },
    ]


# ---------------------------------------------------------------------------
# 三、指标
# ---------------------------------------------------------------------------
def _auc(y: np.ndarray, p: np.ndarray) -> float:
    from sklearn.metrics import roc_auc_score

    if len(np.unique(y)) < 2:
        return float("nan")
    return float(roc_auc_score(y, p))


def _boot_auc_ci(y: np.ndarray, p: np.ndarray, n_boot: int = BOOT,
                 seed: int = SEED) -> tuple[float, float]:
    rng = np.random.default_rng(seed)
    vals: list[float] = []
    n = len(y)
    for _ in range(n_boot):
        idx = rng.integers(0, n, n)
        yy = y[idx]
        if len(np.unique(yy)) < 2:
            continue
        vals.append(_auc(yy, p[idx]))
    if not vals:
        return (float("nan"), float("nan"))
    return (float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5)))


def _calibration(y: np.ndarray, p: np.ndarray) -> dict[str, Any]:
    """校准斜率 + CITL。两点就能看出「排序对但概率偏」。"""
    p = np.clip(p, 1e-6, 1 - 1e-6)
    logit = np.log(p / (1 - p))
    slope = float("nan")
    try:
        from sklearn.linear_model import LogisticRegression

        m = LogisticRegression(C=1e6, solver="lbfgs", max_iter=1000)
        m.fit(logit.reshape(-1, 1), y)
        slope = float(m.coef_[0][0])
    except Exception:  # noqa: BLE001 - 拟合失败不影响主结论
        pass
    return {
        "slope": round(slope, 3) if not math.isnan(slope) else None,
        "citl": round(float(p.mean() - y.mean()), 3),
        "mean_pred": round(float(p.mean()), 3),
        "observed": round(float(y.mean()), 3),
    }


def _brier(y: np.ndarray, p: np.ndarray) -> float:
    return float(np.mean((p - y) ** 2))


def _youden(y: np.ndarray, p: np.ndarray) -> dict[str, float]:
    from sklearn.metrics import roc_curve

    fpr, tpr, thr = roc_curve(y, p)
    i = int(np.argmax(tpr - fpr))
    return {"threshold": round(float(thr[i]), 4),
            "sensitivity": round(float(tpr[i]), 4),
            "specificity": round(float(1 - fpr[i]), 4)}


def _univariate(X: np.ndarray, y: np.ndarray, names: list[str]) -> list[dict[str, Any]]:
    """逐个变量的单变量 AUC。两个用途：

    * 找出「一个变量就近乎完美」的**泄漏嫌疑**（AUC ≥ 0.95）；
    * 找出「全军覆没」的**无信号证据**（全部 |AUC−0.5| 很小）。
    """
    out: list[dict[str, Any]] = []
    for j, name in enumerate(names):
        col = X[:, j]
        ok = ~np.isnan(col)
        if ok.sum() < 10 or len(np.unique(y[ok])) < 2:
            continue
        a = _auc(y[ok], col)
        if math.isnan(a):
            continue
        out.append({"feature": name, "auc": round(a, 3),
                    "abs_dev": round(abs(a - 0.5), 3)})
    out.sort(key=lambda d: -d["abs_dev"])
    return out


# ---------------------------------------------------------------------------
# 四、嵌套交叉验证
# ---------------------------------------------------------------------------
def _meta(spec: dict[str, Any]) -> dict[str, Any]:
    return {"id": spec["id"], "label": spec["label"], "family": spec["family"],
            "why": spec["why"], "complex": spec["complex"]}


def _mode_params(ps: list[dict[str, Any]]) -> dict[str, Any]:
    """每折选出的超参取众数，并给出分布——只报一个「最优」是假的。"""
    if not ps:
        return {}
    keys = set().union(*[set(p) for p in ps])
    out: dict[str, Any] = {}
    for k in sorted(keys):
        vals = [p.get(k) for p in ps if k in p]
        if not vals:
            continue
        best, cnt = None, -1
        for v in set(map(repr, vals)):
            n = sum(1 for x in vals if repr(x) == v)
            if n > cnt:
                best, cnt = next(x for x in vals if repr(x) == v), n
        out[k] = best
        out[f"{k}__分布"] = f"{cnt}/{len(vals)} 折"
    return out


def _run_binary(d: Design, folds_o: int, folds_i: int, seed: int) -> list[dict[str, Any]]:
    from sklearn.model_selection import GridSearchCV, StratifiedKFold

    outer = StratifiedKFold(n_splits=folds_o, shuffle=True, random_state=seed)
    results: list[dict[str, Any]] = []
    for spec in _zoo_binary():
        oof = np.full(d.n, np.nan)
        inner_best: list[float] = []
        params_per_fold: list[dict[str, Any]] = []
        failed = 0
        for tr, te in outer.split(d.X, d.y):
            if len(np.unique(d.y[tr])) < 2:
                failed += 1
                continue
            # n_jobs=-1 放在 GridSearchCV 这一层：并行的是「超参组合 × 内层折」，
            # 每个估计器内部再开并行会抢核，反而更慢
            gs = GridSearchCV(spec["build"](), spec["grid"], scoring="roc_auc",
                              cv=folds_i, n_jobs=-1, refit=True)
            try:
                gs.fit(d.X[tr], d.y[tr])
                oof[te] = gs.predict_proba(d.X[te])[:, 1]
                inner_best.append(float(gs.best_score_))
                params_per_fold.append(gs.best_params_)
            except Exception:  # noqa: BLE001 - 单个模型失败不能让整表挂掉
                failed += 1
        ok = ~np.isnan(oof)
        if ok.sum() < 20 or len(np.unique(d.y[ok])) < 2:
            results.append({**_meta(spec), "ok": False, "failed_folds": failed,
                            "reason": "该模型在所有折上都未能产出可用预测"})
            continue
        auc = _auc(d.y[ok], oof[ok])
        lo, hi = _boot_auc_ci(d.y[ok], oof[ok], seed=seed)
        inner_mean = float(np.mean(inner_best)) if inner_best else None
        results.append({
            **_meta(spec), "ok": True,
            "auc": round(auc, 4), "auc_ci": [round(lo, 4), round(hi, 4)],
            "brier": round(_brier(d.y[ok], oof[ok]), 4),
            "calibration": _calibration(d.y[ok], oof[ok]),
            "youden": _youden(d.y[ok], oof[ok]),
            "inner_cv_mean": round(inner_mean, 4) if inner_mean is not None else None,
            "overfit_gap": (round(inner_mean - auc, 4)
                            if inner_mean is not None else None),
            "best_params": _mode_params(params_per_fold),
            "params_by_fold": params_per_fold,
            "failed_folds": failed,
        })
    return results


def _run_survival(d: Design, folds_o: int, folds_i: int, seed: int) -> list[dict[str, Any]]:
    from lifelines import CoxPHFitter
    from lifelines.utils import concordance_index
    from sklearn.model_selection import KFold

    assert d.time is not None
    T, E = d.time, d.y
    cols = [f"x{i}" for i in range(d.X.shape[1])]

    def risk(train_idx: np.ndarray, test_idx: np.ndarray,
             pen: float, l1: float) -> np.ndarray:
        tr = pd.DataFrame(d.X[train_idx], columns=cols)
        tr["_T"], tr["_E"] = T[train_idx], E[train_idx]
        cph = CoxPHFitter(penalizer=pen, l1_ratio=l1)
        cph.fit(tr, duration_col="_T", event_col="_E", show_progress=False)
        return cph.predict_partial_hazard(
            pd.DataFrame(d.X[test_idx], columns=cols)).to_numpy()

    results: list[dict[str, Any]] = []
    for spec in _zoo_survival():
        oof = np.full(d.n, np.nan)
        chosen: list[dict[str, Any]] = []
        failed = 0
        for tr, te in KFold(n_splits=folds_o, shuffle=True, random_state=seed).split(d.X):
            best: tuple[float, float, float] | None = None
            for pen in spec["grid"]["penalizer"]:
                for l1 in spec["grid"]["l1_ratio"]:
                    scores: list[float] = []
                    for tr2, va in KFold(n_splits=folds_i, shuffle=True,
                                         random_state=seed).split(tr):
                        try:
                            r = risk(tr[tr2], tr[va], pen, l1)
                            scores.append(float(concordance_index(
                                T[tr[va]], -r, E[tr[va]])))
                        except Exception:  # noqa: BLE001
                            continue
                    if scores and (best is None or np.mean(scores) > best[0]):
                        best = (float(np.mean(scores)), pen, l1)
            if best is None:
                failed += 1
                continue
            try:
                oof[te] = risk(tr, te, best[1], best[2])
                chosen.append({"penalizer": best[1], "l1_ratio": best[2]})
            except Exception:  # noqa: BLE001
                failed += 1
        ok = ~np.isnan(oof)
        if ok.sum() < 20:
            results.append({**_meta(spec), "ok": False, "failed_folds": failed,
                            "reason": "Cox 在所有折上都未收敛，"
                                      "通常意味着事件数太少或变量共线过强"})
            continue
        c = float(concordance_index(T[ok], -oof[ok], E[ok]))
        results.append({
            **_meta(spec), "ok": True, "cindex": round(c, 4),
            "best_params": _mode_params(chosen), "params_by_fold": chosen,
            "failed_folds": failed,
        })
    return results


# ---------------------------------------------------------------------------
# 五、判读：什么时候**不给**模型
# ---------------------------------------------------------------------------
def _jt(*parts: Any) -> str:
    """中文与拉丁/数字相邻时补一个空格，否则不加。

    Python 里手写 f"...合并 {metric} 为 ..." 会同时出现两种错：
    ``AUC为``（缺空格）与 ``C 指数 为``（多空格）。规则只有一条——
    只在字符类别切换处留空格。
    """
    out = ""
    for p in parts:
        s = str(p)
        if not s:
            continue
        if out and out[-1].isascii() != s[0].isascii():
            out += " "
        out += s
    return out


def _verdict(results: list[dict[str, Any]], mode: str) -> dict[str, Any]:
    key = "auc" if mode == "binary" else "cindex"
    metric = "AUC" if mode == "binary" else "C 指数"
    ok = [r for r in results if r.get("ok") and r.get(key) is not None]
    if not ok:
        return {"code": "no_signal", "label": "无法评估", "primary": None,
                "score": None, "score_ci": None,
                "reasons": ["所有候选模型都未能产出可用预测，先看下面的失败原因"]}
    best = max(ok, key=lambda r: r[key])
    v = float(best[key])
    ci = best.get("auc_ci")            # 只有二分类算了 bootstrap 区间
    lo = ci[0] if ci else None
    reasons: list[str] = []
    if v < SIGNAL_FLOOR or (lo is not None and lo <= 0.5):
        code, label = "no_signal", "无可用判别能力"
        s = "最好的候选是「" + best["label"] + "」，" + _jt("外层合并", metric, "仅", f"{v:.3f}")
        if lo is not None:
            s += f"（95% CI {lo:.3f}–{ci[1]:.3f}）"
        s += "。"
        if lo is not None and lo <= 0.5:
            s += "区间覆盖 0.5，等于尚未排除「与随机猜测无差别」。"
        reasons.append(s + "这批变量与这个结局之间没有可用的判别信号。")
    elif v < USABLE:
        code, label = "marginal", "信号偏弱"
        reasons.append(
            "最好的是「" + best["label"] + "」，" + _jt("外层合并", metric, "为", f"{v:.3f}") + "：有信号但偏弱，"
            "只能定位为探索性 / 假设生成，不能写成「可用于临床决策」。")
    else:
        code, label = "usable", "可用"
        reasons.append("「" + best["label"] + "」" + _jt("外层合并", metric, "为", f"{v:.3f}") + "，达到可用区间；"
                       "仍需外部验证才能主张可推广。")
    return {"code": code, "label": label, "primary": best["id"],
            "primary_label": best["label"], "score": round(v, 4),
            "score_ci": ci, "reasons": reasons}


def _recommend(results: list[dict[str, Any]], verdict: dict[str, Any],
               mode: str) -> dict[str, Any] | None:
    """给主模型建议——**no_signal 时返回 None**，不给假推荐。"""
    if verdict["code"] == "no_signal":
        return None
    key = "auc" if mode == "binary" else "cindex"
    ok = [r for r in results if r.get("ok") and r.get(key) is not None]
    simple = [r for r in ok if not r["complex"]]
    complex_ = [r for r in ok if r["complex"]]
    base = max(simple, key=lambda r: r[key]) if simple else None
    bestc = max(complex_, key=lambda r: r[key]) if complex_ else None
    pick = max(ok, key=lambda r: r[key])

    cautions: list[str] = []
    if base and bestc and (bestc[key] - base[key]) < 0.01:
        pick = base
        diff = bestc[key] - base[key]
        if diff > 0:
            why = (f"复杂模型最好也只比「{base['label']}」高 {diff:+.3f}，"
                   "落在交叉验证的波动范围内。")
        else:
            why = (f"复杂模型的表现并不优于「{base['label']}」（{diff:+.3f}）。")
        cautions.append(
            why + "除非有明确的非线性机制，否则选简单模型：系数可解释、易复核、外推更稳。")

    gap = pick.get("overfit_gap")
    if gap is not None and gap > OVERFIT_GAP:
        cautions.append(
            f"内层最优 {pick['inner_cv_mean']:.3f} 与外层 {pick[key]:.3f} 相差 "
            f"{gap:.3f}，超过 {OVERFIT_GAP:.2f}：存在明显的选择性偏倚。"
            "若直接报告内层分数，AUC 会虚高这么多。")

    cal = pick.get("calibration") or {}
    slope = cal.get("slope")
    if isinstance(slope, (int, float)) and (slope < 0.7 or slope > 1.4):
        cautions.append(
            f"校准斜率 {slope:.2f}（理想 1.0），概率刻度偏了：排序可用，"
            "但预测值不能直接当风险告诉患者，需重校准（Platt / isotonic），"
            "或换用校准更好的模型。")

    return {"model": pick["id"], "label": pick["label"],
            "score": round(float(pick[key]), 4), "is_complex": pick["complex"],
            "why": pick["why"], "cautions": cautions, "need_author_confirm": True}


def _redesign(d: Design, verdict: dict[str, Any], diag: dict[str, Any],
              mode: str) -> list[dict[str, Any]]:
    """把「效果不好」翻译成可执行的换设计方向。"""
    items: list[dict[str, Any]] = []
    n, ev, k = d.n, d.events, max(1, len(d.names))
    epv = ev / k

    if diag.get("leakage"):
        lk = diag["leakage"]
        items.append({
            "code": "check_leakage", "priority": "P0",
            "title": "先查标签泄漏，不是先换模型",
            "what": f"单变量「{lk['feature']}」单独就能达到 AUC {lk['auc']:.3f}。",
            "why": "真实临床变量几乎不可能单变量近乎完美预测结局。常见原因："
                   "把结局的组成部分当成预测因子、时间窗重叠、"
                   "随访期内发生的信息被当成基线（如「本次住院做了 PTA」），"
                   "或该列本身就是事后判定。",
            "cost": "半天检查，可能省掉整轮返工",
        })

    if epv < 10:
        items.append({
            "code": "epv_low", "priority": "P0",
            "title": f"事件数不足：{ev} 个事件 / {k} 个候选因子（EPV={epv:.1f}）",
            "what": f"按 EPV≥10 至少要 {10 * k} 个事件，现在还差 {max(0, 10 * k - ev)} 个。",
            "why": "事件少时所有模型的交叉验证都会抖，AUC 的置信区间宽到无法比较模型；"
                   "此时「谁最高」很可能只是噪声。",
            "cost": f"减变量（降到 ≤{max(1, ev // 10)} 个）最快；加样本或延长随访次之",
        })

    if verdict["code"] == "no_signal" and not diag.get("leakage"):
        uni = diag.get("univariate") or []
        top = uni[0] if uni else None
        weak_all = bool(top) and top["abs_dev"] <= 0.10
        items.append({
            "code": "change_predictor_domain", "priority": "P0",
            "title": "换预测域：现有变量与结局几乎没有关联",
            "what": ((f"最强的单变量是「{top['feature']}」，AUC {top['auc']:.3f}"
                      if top else "所有单变量 AUC 都在 0.5 附近")
                     + ("；全部变量 |AUC−0.5| ≤ 0.10，等于集体无信息。" if weak_all else "。")),
            "why": "血管通路失功的主因是局部血流动力学与穿刺损伤累积，"
                   "常规血生化（白蛋白、CRP）只是间接反映。缺了直接测量，"
                   "再强的模型也学不到东西——这不是模型容量问题。",
            "cost": "补 3–5 个通路特异变量即可，不必重做整个研究",
            "examples": ["通路血流量 Qa 及其 3 / 6 个月下降斜率",
                         "静态静脉压、动态静脉压比值",
                         "既往 PTA 或溶栓次数、上次干预至本次的间隔",
                         "穿刺方式（绳梯 / 扣眼）与同一部位穿刺频次",
                         "通路龄、吻合口位置与口径"],
        })
        items.append({
            "code": "change_endpoint", "priority": "P1",
            "title": "换终点：把「失功」拆成可测量的中间终点",
            "what": "把复合终点拆为：首次影像学狭窄≥50%、首次 PTA、通路废弃、血栓形成。",
            "why": "复合终点各成分的驱动因素不同（血栓偏血流与压迫，狭窄偏内膜增生），"
                   "混在一起会互相稀释，表现就是「怎么建模都 0.6」。",
            "cost": "只需重新界定结局并从病历回溯，不必重新采血",
        })
        items.append({
            "code": "change_design", "priority": "P1",
            "title": "换设计：横断面 → 纵向（重复测量）",
            "what": "同一患者按 3–6 个月间隔重复测 Qa 与静脉压，用变化轨迹预测失功。",
            "why": "失功是过程不是状态。单时点测量丢掉了唯一有信息量的部分——趋势。"
                   "这也是本领域公开模型普遍停在 AUC 0.6–0.7 的原因。",
            "cost": "前瞻随访 6–12 个月；样本可少（每人多次测量）",
        })

    if verdict["code"] == "marginal":
        items.append({
            "code": "downgrade_claim", "priority": "P0",
            "title": "先降级表述，再谈补强",
            "what": "结论写成「探索性、假设生成」，明确不做临床决策建议；"
                    "报告区间与校准曲线，不只报点估计。",
            "why": "AUC 0.6x 写成「可用于风险分层」是这一领域最常见的方法学硬伤，"
                   "也是拒稿首要理由。老实写成探索性研究反而更容易发。",
            "cost": "改措辞，零成本",
        })
        items.append({
            "code": "add_predictor", "priority": "P1",
            "title": "补 2–3 个通路特异变量，通常能把 AUC 推过 0.75",
            "what": "优先补 Qa 下降斜率、既往干预次数、通路龄。",
            "why": "现有变量集缺的是机制上游的测量，不是模型容量。",
            "cost": "回顾性回溯病历多取 3 列即可，1–2 周",
        })

    if verdict["code"] == "usable":
        items.append({
            "code": "external_validation", "priority": "P0",
            "title": "下一步是外部验证，不是继续调模型",
            "what": "换一家医院（或另一时间段）的独立队列，用**固定**的超参与系数重跑一次，"
                    "只报这一次的结果。",
            "why": "外层交叉验证仍属**内部**验证（TRIPOD+AI 2a）。要主张「可推广」必须 2b 外部验证；"
                   "把 2a 写成 2b 是这一领域最常见的越界表述，也是审稿人一眼能看出的问题。",
            "cost": "联合 1–2 家中心回顾性采数，3–6 个月；比继续调模型更能提高录用率",
        })

    if mode == "binary" and d.event_rate < 0.10:
        items.append({
            "code": "imbalance", "priority": "P1",
            "title": f"事件率仅 {d.event_rate:.1%}：报告 PR-AUC，别只看 ROC",
            "what": "补充 PR-AUC（平均精度）与阴性预测值；若做重采样，只在训练折内做。",
            "why": "极不平衡时 ROC-AUC 会被大量真阴性撑高，看起来「还不错」，"
                   "而临床上真正关心的是阳性召回。",
            "cost": "换指标，零成本",
        })

    # 「把阴性结果写成结论」只在真的没信号时才成立；模型可用时给这条会让人
    # 以为系统在劝退，反而干扰判断
    if not items and verdict["code"] == "no_signal":
        items.append({
            "code": "negative_result", "priority": "P0",
            "title": "把阴性结果本身写成结论",
            "what": "报告「在现有变量集下未能建立可用预测模型」，并给出各模型表现与区间。",
            "why": "阴性结果在方法学上是有效结论，前提是做够了：多模型、嵌套验证、"
                   "校准与区间都报全。这比硬凑一个 0.6 的模型更有发表价值。",
            "cost": "改写作口径",
        })

    order = {"P0": 0, "P1": 1, "P2": 2}
    items.sort(key=lambda x: order.get(x["priority"], 9))
    return items


# ---------------------------------------------------------------------------
# 六、声明与报告
# ---------------------------------------------------------------------------
def _declaration(d: Design, results: list[dict[str, Any]], verdict: dict[str, Any],
                 rec: dict[str, Any] | None, mode: str) -> str:
    key = "auc" if mode == "binary" else "cindex"
    metric = "ROC-AUC" if mode == "binary" else "C 指数"
    ok = [r for r in results if r.get("ok") and r.get(key) is not None]
    names = "、".join(r["label"] for r in ok)
    head = (f"本研究比较了 {len(ok)} 种候选模型（{names}），以 {d.n} 例、{d.events} 个事件为基础，"
            f"采用 {OUTER_FOLDS} 折外层 × {INNER_FOLDS} 折内层的嵌套交叉验证："
            f"内层以网格搜索选择超参数（优化目标为 {metric}），外层仅用于评估，"
            "以避免同一批数据既选模型又评模型带来的乐观偏倚。"
            f"随机种子固定为 {SEED}。")
    if verdict["code"] == "no_signal":
        tail = (f"各候选模型的外层合并表现均未达到预设的可用门槛（{metric} < {SIGNAL_FLOOR}），"
                "故本研究未建立预测模型，仅报告模型比选结果作为阴性发现。")
    else:
        assert rec is not None
        tail = ("最终选定「" + rec["label"] + "」作为主模型，"
                + _jt("外层合并", metric, "为", f"{rec['score']:.3f}")
                + "。各候选模型的完整比较、校准与过拟合诊断见补充表；"
                "相关限制已在讨论部分说明。")
    return head + tail + "（本节由系统按实际运行结果生成，需作者核对后定稿。）"


def _markdown(d: Design, results: list[dict[str, Any]], verdict: dict[str, Any],
              rec: dict[str, Any] | None, redesign: list[dict[str, Any]],
              diag: dict[str, Any], mode: str) -> str:
    key = "auc" if mode == "binary" else "cindex"
    metric = "AUC" if mode == "binary" else "C 指数"
    L: list[str] = [f"# 模型比选报告（{'二分类结局' if mode == 'binary' else '生存结局'}）", ""]
    L.append(f"> 数据 {d.n} 例 / {d.events} 个事件（{d.event_rate:.1%}）/ "
             f"{len(d.names)} 个候选因子；外层 {OUTER_FOLDS} 折 × 内层 {INNER_FOLDS} 折嵌套验证。"
             f"数据 SHA-256：`{(d.sha256 or '')[:16]}`")
    L.append("")
    L.append(f"**判读：{verdict['label']}**（`{verdict['code']}`）")
    for r in verdict["reasons"]:
        L.append(f"- {r}")
    L.append("")

    L.append("## 比选表")
    L.append("")
    if mode == "binary":
        L.append("| 模型 | 家族 | 外层 AUC | 95% CI | 校准斜率 | Brier | 内层最优 | 过拟合差 |")
        L.append("|---|---|---|---|---|---|---|---|")
    else:
        L.append("| 模型 | 家族 | 外层 C 指数 | 每折超参（众数） |")
        L.append("|---|---|---|---|")
    for r in results:
        if not r.get("ok"):
            L.append(f"| {r['label']} | {r['family']} | 失败：{r.get('reason', '')} | | | | | |")
            continue
        if mode == "binary":
            cal = r.get("calibration") or {}
            L.append(f"| {r['label']} | {r['family']} | **{r['auc']:.3f}** "
                     f"| {r['auc_ci'][0]:.3f}–{r['auc_ci'][1]:.3f} "
                     f"| {cal.get('slope')} | {r['brier']:.3f} "
                     f"| {r.get('inner_cv_mean')} | {r.get('overfit_gap')} |")
        else:
            bp = r.get("best_params") or {}
            L.append(f"| {r['label']} | {r['family']} | **{r['cindex']:.3f}** "
                     f"| penalizer={bp.get('penalizer')} l1_ratio={bp.get('l1_ratio')} |")
    L.append("")

    if rec:
        L.append("## 建议主模型")
        L.append("")
        L.append(f"**{rec['label']}**（" + _jt("外层", metric, "为", f"{rec['score']:.3f}") + "）。" + rec["why"])
        if rec["cautions"]:
            L.append("")
            for c in rec["cautions"]:
                L.append(f"- 注意：{c}")
        L.append("")
        L.append("> 建议仅供参考：**主模型的选择是方法学声明，必须由作者确认**。")
    else:
        L.append("## 不建议给出主模型")
        L.append("")
        L.append("外层表现未达可用门槛。此时挑一个最高分包装成模型，"
                 "会让读者以为存在可用的预测能力。")
    L.append("")

    if redesign:
        L.append("## 下一步：换设计，而不是换算法")
        L.append("")
        for it in redesign:
            L.append(f"### {it['priority']} · {it['title']}")
            L.append("")
            L.append(f"- **怎么做**：{it['what']}")
            L.append(f"- **为什么**：{it['why']}")
            L.append(f"- **代价**：{it['cost']}")
            for ex in it.get("examples") or []:
                L.append(f"- 例：{ex}")
            L.append("")

    uni = diag.get("univariate") or []
    if uni:
        L.append("## 单变量筛查（查泄漏 / 查无信号）")
        L.append("")
        L.append("| 变量 | 单变量 AUC | |AUC−0.5| |")
        L.append("|---|---|---|")
        for u in uni[:8]:
            L.append(f"| {u['feature']} | {u['auc']:.3f} | {u['abs_dev']:.3f} |")
        L.append("")
        L.append("> 单变量 AUC ≥ 0.95 要先排查泄漏；全部 ≤ 0.60 说明这批变量本身没有信号。")
        L.append("")
    return "\n".join(L)


# ---------------------------------------------------------------------------
# 七、入口
# ---------------------------------------------------------------------------
def zoo() -> dict[str, Any]:
    """可比的模型族（供前端展示「我们到底比了什么」）。"""
    keep = ("id", "label", "family", "why", "complex", "grid")
    return {
        "ok": True,
        "binary": [{k: v for k, v in s.items() if k in keep} for s in _zoo_binary()],
        "survival": [{k: v for k, v in s.items() if k in keep} for s in _zoo_survival()],
        "thresholds": {"signal_floor": SIGNAL_FLOOR, "usable": USABLE,
                       "leak": LEAK_AUC, "overfit": OVERFIT_GAP},
        "cv": {"outer": OUTER_FOLDS, "inner": INNER_FOLDS, "seed": SEED},
        "not_included": [
            "XGBoost / LightGBM：本环境未安装，不写「支持」以免误导",
            "RSF / DeepSurv：需 sksurv，且未见外部验证，暂不纳入",
        ],
    }


def select(df: pd.DataFrame, features: list[str], *,
           outcome: str | None = None, time: str | None = None,
           event: str | None = None, seed: int = SEED,
           persist: bool = True, out_dir: Path | None = None) -> dict[str, Any]:
    """跑一次完整的模型比选并给判读。

    ``time`` 与 ``event`` 都给 → 生存模式；否则按 ``outcome`` 做二分类。
    """
    mode = "survival" if (time and event) else "binary"
    if mode == "binary" and not outcome:
        raise ValueError("二分类模式需要 outcome（结局列）")

    d = build_design(df, features,
                     outcome=outcome if mode == "binary" else None,
                     time=time, event=event)
    d.sha256 = _frame_hash(df)

    if d.events < 10:
        return {"ok": False, "mode": mode, "data": _data_block(d),
                "reason": f"事件数只有 {d.events} 个，无法做交叉验证（至少要 10 个，"
                          "且 10 个也只是勉强）。请先扩大样本或延长随访。",
                "redesign": _redesign(d, {"code": "no_signal"}, {}, mode)}

    results = (_run_survival(d, OUTER_FOLDS, INNER_FOLDS, seed) if mode == "survival"
               else _run_binary(d, OUTER_FOLDS, INNER_FOLDS, seed))
    verdict = _verdict(results, mode)
    rec = _recommend(results, verdict, mode)

    uni = _univariate(d.X, d.y, d.names) if mode == "binary" else []
    leak = uni[0] if (uni and uni[0]["auc"] >= LEAK_AUC) else None
    diag: dict[str, Any] = {"univariate": uni, "leakage": leak,
                            "epv": round(d.events / max(1, len(d.names)), 2)}
    redesign = _redesign(d, verdict, diag, mode)
    out: dict[str, Any] = {
        "ok": True, "mode": mode, "data": _data_block(d),
        "cv": {"outer": OUTER_FOLDS, "inner": INNER_FOLDS, "seed": seed},
        "results": results, "verdict": verdict, "recommendation": rec,
        "redesign": redesign, "diagnostics": diag,
        "declaration": _declaration(d, results, verdict, rec, mode),
        "markdown": _markdown(d, results, verdict, rec, redesign, diag, mode),
        "versions": _versions(),
        "disclaimer": ("比选结果只说明「在这批数据上、这套验证下表现如何」，"
                       "不代表外部可推广。主模型的选择是方法学声明，须由作者确认并承担署名责任。"),
    }
    if persist:
        out["artifact"] = _persist(out, out_dir)
    return out


def _data_block(d: Design) -> dict[str, Any]:
    return {"n": d.n, "events": d.events, "event_rate": round(d.event_rate, 4),
            "features_used": d.names, "n_features": len(d.names),
            "dropped": d.dropped, "sha256": d.sha256}


def _frame_hash(df: pd.DataFrame) -> str:
    """对「列名 + 值」做哈希：只哈希列名会让不同数据得到同一个值。"""
    h = hashlib.sha256()
    h.update("|".join(map(str, df.columns)).encode("utf-8"))
    h.update(df.to_csv(index=False).encode("utf-8"))
    return h.hexdigest()


def _versions() -> dict[str, str]:
    import sklearn

    out = {"python": f"{sys.version_info.major}.{sys.version_info.minor}",
           "sklearn": sklearn.__version__}
    try:
        import lifelines

        out["lifelines"] = lifelines.__version__
    except Exception:  # noqa: BLE001
        pass
    return out


def _persist(out: dict[str, Any], out_dir: Path | None) -> dict[str, str]:
    """把整份结果落盘，供稿件与审计引用（不含任何患者级数据）。"""
    base = Path(out_dir) if out_dir else (Path(__file__).resolve().parents[2]
                                          / "var" / "modelsel")
    base.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    rid = f"{stamp}-{(out['data']['sha256'] or '')[:8]}"
    path = base / f"{rid}.json"
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"path": str(path), "run_id": rid}
