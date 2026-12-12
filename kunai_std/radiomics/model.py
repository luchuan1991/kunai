"""影像组学建模：Rad-score、二分类、多分类、生存（Cox + KM 分层）。

与 HuangSir step4/step5 的对应
----------------------------
| HuangSir | 本模块 |
|----------|--------|
| 分类（LR/SVM/RF/XGB/LGBM） | :func:`train_classification`（委托 kunai_std.ml，算法集一致） |
| 生存（Cox + 风险分层 KM） | :func:`train_survival`（Cox 自实现 + Harrell C-index） |
| 多分类 | :func:`train_multiclass`（One-vs-Rest，需 sklearn） |
| Rad-score 公式 | :func:`rad_score`（特征 z 标准化后线性加权，权重来自 Lasso/Logistic） |
| 高级验证（校准/DCA） | 交给 :func:`kunai_std.stats.prediction.prediction_model` |

C-index 说明：用 Harrell 一致性指数（与 ``lifelines.concordance_index`` 定义一致），
风险越大=越危险，因此计算时用 ``risk`` 而非 ``-risk``。
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..core.config import RunContext
from ..core.result import Result


def concordance_index(time, risk, event) -> float:
    """Harrell's C：风险高者更早发生事件的比例（0.5 = 随机）。"""
    t = np.asarray(time, dtype=float)
    r = np.asarray(risk, dtype=float)
    e = np.asarray(event, dtype=int)
    concordant, comparable = 0.0, 0.0
    for i in np.where(e == 1)[0]:
        later = t > t[i]
        if not later.any():
            continue
        comparable += later.sum()
        concordant += (r[i] > r[later]).sum() + 0.5 * (r[i] == r[later]).sum()
    return float(concordant / comparable) if comparable else float("nan")


def rad_score(df: pd.DataFrame, features: list[str], coefs: dict[str, float],
              zscore: bool = True) -> pd.Series:
    """按系数算 Rad-score。``coefs`` 来自 Lasso/Logistic 的系数表。"""
    X = df[features].apply(pd.to_numeric, errors="coerce")
    if zscore:
        mu = X.mean()
        sd = X.std(ddof=1).replace(0, 1)
        X = (X - mu) / sd
    score = sum(X[f] * float(coefs.get(f, 0.0)) for f in features)
    return score.rename("RadScore")


def train_classification(
    df: pd.DataFrame,
    outcome: str,
    features: list[str],
    model: str = "logit_np",
    run: RunContext | None = None,
    **kwargs,
) -> Result:
    """二分类：直接复用机器学习线（同一套划分/编码/评价，避免两套口径）。"""
    from ..ml.train import train_classifier

    return train_classifier(df, outcome=outcome, features=features, model=model, run=run, **kwargs)


def train_multiclass(
    df: pd.DataFrame,
    outcome: str,
    features: list[str],
    run: RunContext | None = None,
    test_size: float = 0.3,
    seed: int = 42,
) -> Result:
    """多分类（One-vs-Rest）。指标给 macro-AUC 与准确率。"""
    try:
        from sklearn.linear_model import LogisticRegression
        from sklearn.metrics import roc_auc_score
        from sklearn.model_selection import train_test_split
        from sklearn.preprocessing import StandardScaler
    except ImportError as exc:
        raise ImportError("多分类需要 scikit-learn：pip install scikit-learn") from exc

    data = df[[outcome, *features]].copy()
    data[features] = data[features].apply(pd.to_numeric, errors="coerce")
    data = data.dropna(subset=[outcome])
    data[features] = data[features].fillna(data[features].median())
    y = data[outcome].astype("category")
    classes = list(y.cat.categories)
    yc = y.cat.codes.to_numpy()

    X_tr, X_te, y_tr, y_te = train_test_split(
        data[features].to_numpy(float), yc, test_size=test_size, random_state=seed, stratify=yc
    )
    scaler = StandardScaler().fit(X_tr)
    model = LogisticRegression(max_iter=2000, multi_class="ovr").fit(scaler.transform(X_tr), y_tr)
    prob = model.predict_proba(scaler.transform(X_te))
    pred = prob.argmax(axis=1)
    acc = float((pred == y_te).mean())
    try:
        auc = float(roc_auc_score(y_te, prob, multi_class="ovr", average="macro"))
    except ValueError:
        auc = float("nan")

    res = Result.create("影像组学多分类", run, n_classes=len(classes),
                        n_train=len(X_tr), n_test=len(X_te))
    res.add_table("confusion", pd.DataFrame(
        pd.crosstab(pd.Series([classes[i] for i in y_te], name="实际"),
                    pd.Series([classes[i] for i in pred], name="预测"))
    ))
    res.add_metric("accuracy", round(acc, 4))
    res.add_metric("macro_auc", round(auc, 4) if auc == auc else None)
    res.add_metric("classes", classes)
    res.add_text(f"{len(classes)} 分类，测试集准确率 {acc:.1%}，macro-AUC {auc:.3f}。")
    res.save()
    return res


def train_survival(
    df: pd.DataFrame,
    time: str,
    event: str,
    features: list[str],
    run: RunContext | None = None,
    clinical: list[str] | None = None,
) -> Result:
    """生存建模：Cox（多因素）→ Rad-score → 中位分层 KM → C-index。"""
    from ..stats.survival import cox_fit, survival_analysis

    cols = list(dict.fromkeys([time, event, *features, *(clinical or [])]))
    data = df[cols].copy()
    data[features] = data[features].apply(pd.to_numeric, errors="coerce")
    data = data.dropna()
    if len(data) < 20:
        raise ValueError(f"有效样本仅 {len(data)} 例，不足以做生存建模")

    X = data[features].to_numpy(float)
    mu, sd = X.mean(axis=0), X.std(axis=0, ddof=1)
    sd[sd == 0] = 1.0
    Xz = (X - mu) / sd
    t = data[time].to_numpy(float)
    e = data[event].to_numpy(int)

    fit = cox_fit(Xz, t, e)
    beta = fit["beta"]
    risk = Xz @ beta
    cidx = concordance_index(t, risk, e)

    from scipy import stats as st

    se = fit["se"]
    z = np.divide(beta, se, out=np.full_like(beta, np.nan), where=se > 0)
    p = 2 * st.norm.sf(np.abs(z))
    coef_table = pd.DataFrame({
        "特征": features, "β": beta, "SE": se,
        "HR": np.exp(beta), "HR_2.5%": np.exp(beta - 1.96 * se), "HR_97.5%": np.exp(beta + 1.96 * se),
        "P值": [f"{v:.3g}" for v in p],
    }).sort_values("P值")

    res = Result.create("影像组学生存模型", run, n=int(len(data)), events=int(e.sum()))
    res.add_table("cox", coef_table.round(4))
    res.add_table("rad_score", pd.DataFrame({"ID": data.index.astype(str), "RadScore": risk,
                                             "time": t, "event": e}).round(4))
    res.add_metric("c_index", round(cidx, 4))
    res.add_metric("coef", {f: round(float(b), 4) for f, b in zip(features, beta)})

    # 风险分层（中位）→ KM
    group = np.where(risk > np.median(risk), "高风险", "低风险")
    km_df = pd.DataFrame({time: t, event: e, "risk_group": group})
    km = survival_analysis(km_df, time=time, event=event, group="risk_group", plot=True)
    km_rows = [
        {"分组": k.replace("median_", ""), "中位生存": v}
        for k, v in km.metrics.items() if k.startswith("median_")
    ]
    km_rows.append({"分组": "Log-rank P", "中位生存": km.metrics.get("logrank_p")})
    res.add_table("km_summary", pd.DataFrame(km_rows))
    if km.figures:
        res.figures.extend(km.figures)
    res.add_metric("logrank_p", km.metrics.get("logrank_p"))

    if cidx < 0.6:
        res.warn(f"C-index={cidx:.3f} 偏低（<0.6），模型区分度不足，检查特征稳定性与样本量")
    res.add_text(
        f"C-index={cidx:.3f}；事件 {int(e.sum())}/{len(data)} 例。"
        "Rad-score 为中位分层依据，KM 曲线的 P 值来自 Log-rank。"
    )
    res.save()
    return res
