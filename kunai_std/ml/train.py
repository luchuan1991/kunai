"""分类建模主流程：划分 → 编码 → 交叉验证 → 训练 → 测试集评价 → 出表出图。

一次调用得到的产物
------------------
* ``metrics.json``：AUC（含 CI）、敏感度、特异度、Brier、CV 均值
* ``tables/cv.csv`` / ``tables/coef.csv`` / ``tables/test_metrics.csv``
* ``figures/roc.png``
* ``model.pkl``（可选，joblib；方便后续外部验证）

可复现性：所有随机性来自 ``seed``；编码器在训练集上 fit，验证/测试只 transform。
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..core.config import RunContext
from ..core.io import style
from ..core.result import Result
from ..core.validate import coerce_binary, require_columns
from .evaluate import bootstrap_auc, metrics
from .features import TabularEncoder
from .models import available_models, feature_importance, make_model
from .split import cv_folds, split_cohort


def train_classifier(
    df: pd.DataFrame,
    outcome: str,
    features: list[str],
    model: str = "logit_np",
    run: RunContext | None = None,
    categorical: list[str] | None = None,
    test_size: float = 0.3,
    cv: int = 5,
    missing: str = "median",
    by_center: str | None = None,
    test_center: str | None = None,
    seed: int = 42,
    save_model: bool = True,
    plot: bool = True,
) -> Result:
    """训练并评价一个二分类模型。

    参数
    ----
    model
        ``logit_np``（零依赖）/ ``logistic`` / ``rf`` / ``et`` / ``xgb`` / ``lgbm`` / ``svm`` / ``knn`` / ``mlp``。
        可用 ``kunai_std.ml.available_models()`` 查当前环境能跑哪些。
    by_center / test_center
        多中心时按中心留出测试集（外部验证），优先于随机划分。
    """
    require_columns(df, [outcome, *features], "建模")
    data = df.copy()
    data[outcome] = coerce_binary(data[outcome], outcome)
    data = data.dropna(subset=[outcome])
    if data[outcome].nunique() < 2:
        raise ValueError("结局只有一个水平，无法建模")

    categorical = categorical or [
        c for c in features if not pd.api.types.is_numeric_dtype(data[c])
    ]
    splits = split_cohort(
        data, outcome=outcome, test_size=test_size,
        by_center=by_center, test_center=test_center, seed=seed,
    )
    train, test = splits["train"], splits["test"]
    if len(test) < 10:
        raise ValueError(f"测试集仅 {len(test)} 例，无法评价")

    # 编码：只在训练集 fit
    enc = TabularEncoder(
        numeric=[c for c in features if c not in categorical],
        categorical=categorical, missing=missing,
    )
    X_tr = enc.fit_transform(train[features])
    X_te = enc.transform(test[features])
    y_tr = train[outcome].astype(int).to_numpy()
    y_te = test[outcome].astype(int).to_numpy()

    # 交叉验证（仅训练集）
    cv_rows = []
    if cv and cv >= 3 and len(train) >= 30:
        folds = cv_folds(train.reset_index(drop=True), outcome=outcome, n_splits=cv, seed=seed)
        idx_tr = train.reset_index(drop=True)
        X_all = enc.transform(idx_tr[features])
        y_all = idx_tr[outcome].astype(int).to_numpy()
        for i, (ti, vi) in enumerate(folds, 1):
            m = make_model(model, seed=seed)
            m.fit(X_all.iloc[ti], y_all[ti])
            p = m.predict_proba(X_all.iloc[vi])[:, 1]
            mm = metrics(y_all[vi], p)
            cv_rows.append({"fold": i, "n_valid": len(vi), "auc": round(mm["auc"], 4)})
    cv_table = pd.DataFrame(cv_rows) if cv_rows else pd.DataFrame()

    # 最终模型
    clf = make_model(model, seed=seed)
    clf.fit(X_tr, y_tr)
    p_tr = clf.predict_proba(X_tr)[:, 1]
    p_te = clf.predict_proba(X_te)[:, 1]
    m_tr, m_te = metrics(y_tr, p_tr), metrics(y_te, p_te)
    lo, hi = bootstrap_auc(y_te, p_te, seed=seed)

    res = Result.create(f"分类建模（{model}）", run,
                        model=model, n_train=int(len(train)), n_test=int(len(test)),
                        n_features=int(X_tr.shape[1]))
    res.add_table("test_metrics", pd.DataFrame([
        {"指标": k, "训练集": round(m_tr[k], 4) if isinstance(m_tr[k], float) else m_tr[k],
         "测试集": round(m_te[k], 4) if isinstance(m_te[k], float) else m_te[k]}
        for k in ("auc", "sensitivity", "specificity", "ppv", "npv", "accuracy", "f1", "brier")
    ]))
    if not cv_table.empty:
        res.add_table("cv", cv_table)
        res.add_metric("cv_auc_mean", round(float(cv_table["auc"].mean()), 4))
        res.add_metric("cv_auc_sd", round(float(cv_table["auc"].std(ddof=1)), 4))

    imp = feature_importance(clf, list(X_tr.columns))
    if imp is not None:
        res.add_table("importance", imp.head(20).round(4))

    res.add_metric("test_auc", round(m_te["auc"], 4))
    res.add_metric("test_auc_ci", f"{lo:.3f}–{hi:.3f}")
    res.add_metric("test_brier", round(m_te["brier"], 4))
    res.add_metric("n_imputed", int(enc.n_imputed))
    events_train = int(train[outcome].sum())
    epv = events_train / max(X_tr.shape[1], 1)
    res.add_metric("epv_train", round(epv, 2))
    if epv < 10:
        res.warn(f"训练集每变量事件数 EPV={epv:.1f}（<10），模型易过拟合，建议减变量或做正则化")
    test_events = int(test[outcome].sum())
    if test_events < 10:
        res.warn(f"测试集仅 {test_events} 个事件，AUC 置信区间会很宽，结论需谨慎")

    overfit = m_tr["auc"] - m_te["auc"]
    if overfit > 0.15:
        res.warn(f"训练-测试 AUC 差 {overfit:.2f}，存在过拟合迹象：减少特征或加正则")

    if plot:
        plt = style()
        from .evaluate import metrics as _m

        fig, ax = plt.subplots()
        for name, yy, pp, color in (("训练集", y_tr, p_tr, "#8c8c8c"),
                                    ("测试集", y_te, p_te, "#2f54eb")):
            order = np.argsort(-pp)
            y_sorted = yy[order]
            tpr = np.cumsum(y_sorted) / max(y_sorted.sum(), 1)
            fpr = np.cumsum(1 - y_sorted) / max((1 - y_sorted).sum(), 1)
            ax.plot(fpr, tpr, color=color,
                    label=f"{name} AUC={_m(yy, pp)['auc']:.3f}")
        ax.plot([0, 1], [0, 1], "--", color="grey", lw=1)
        ax.set_xlabel("1 - 特异度")
        ax.set_ylabel("敏感度")
        ax.set_title(f"ROC（{model}）")
        ax.legend(frameon=False, loc="lower right")
        res.add_figure(fig, "roc")
        plt.close(fig)

    if save_model:
        try:
            import joblib

            joblib.dump({"model": clf, "encoder": enc, "features": features,
                         "categorical": categorical}, res.run.path("model.pkl"))
            res.add_metric("model_file", "model.pkl")
        except ImportError:
            res.warn("未安装 joblib，模型未保存（pip install joblib）")

    res.add_text(
        f"测试集 AUC={m_te['auc']:.3f}（95%CI {lo:.3f}–{hi:.3f}）；"
        f"交叉验证 AUC={res.metrics.get('cv_auc_mean', 'NA')}。"
        f"编码阶段填补 {enc.n_imputed} 个缺失值。"
    )
    res.save()
    return res


def train_multiple(
    df: pd.DataFrame,
    outcome: str,
    features: list[str],
    models: list[str] | None = None,
    run: RunContext | None = None,
    **kwargs,
) -> Result:
    """一次训练多个模型并汇总比较（论文"算法对比"表）。"""
    models = models or [m for m in available_models() if m != "svm"][:5]
    rows = []
    runs = []
    for name in models:
        try:
            r = train_classifier(df, outcome=outcome, features=features, model=name,
                                 run=run, plot=False, save_model=False, **kwargs)
            runs.append((name, r))
            rows.append({
                "模型": name,
                "测试AUC": r.metrics.get("test_auc"),
                "AUC95%CI": r.metrics.get("test_auc_ci"),
                "CV_AUC": r.metrics.get("cv_auc_mean"),
                "Brier": r.metrics.get("test_brier"),
            })
        except Exception as exc:
            rows.append({"模型": name, "测试AUC": None, "备注": f"失败：{type(exc).__name__}"})

    table = pd.DataFrame(rows).sort_values("测试AUC", ascending=False, na_position="last")
    res = Result.create("多模型比较", run, n_models=len(models))
    res.add_table("models", table)
    best = table.iloc[0]["模型"] if not table.empty else None
    res.add_metric("best_model", best)
    res.add_text("模型选择应结合外部验证与临床可解释性，不能只看 AUC 最高。")
    res.save()
    return res
