"""模型库：统一接口 ``fit / predict_proba``，名字即模型。

为什么保留一个纯 numpy 的 logistic
---------------------------------
医院内网装 sklearn 有时会被依赖链卡住（scipy 版本冲突）。``logit_np`` 用本库
自己的 Newton 求解器，保证"至少能跑一个基线模型"，且结果与 sklearn 的
``LogisticRegression(penalty=None)`` 数值一致（同一极大似然解）。

其余模型全部走 sklearn，按需导入；没装时给出明确的安装命令，而不是 ImportError 裸奔。
"""
from __future__ import annotations

import numpy as np
import pandas as pd

SKLEARN_HINT = "pip install scikit-learn（内网可用离线 wheel：pip install --no-index -f wheelhouse scikit-learn）"

ALIASES = {
    "lr": "logistic", "logistic": "logistic", "logit": "logistic",
    "svm": "svm", "rf": "random_forest", "randomforest": "random_forest",
    "et": "extra_trees", "extratrees": "extra_trees",
    "xgb": "xgboost", "xgboost": "xgboost",
    "lgbm": "lightgbm", "lightgbm": "lightgbm",
    "knn": "knn", "mlp": "mlp", "gbdt": "gradient_boosting",
    "logit_np": "logit_np", "np_logit": "logit_np",
}

TREE_MODELS = {"random_forest", "extra_trees", "xgboost", "lightgbm", "gradient_boosting"}


class LogisticRegressionNP:
    """纯 numpy logistic 回归（含截距），接口与 sklearn 对齐。"""

    def __init__(self, max_iter: int = 100):
        self.max_iter = max_iter
        self.beta: np.ndarray | None = None
        self.classes_ = np.array([0, 1])

    def fit(self, X, y):
        from ..stats.logistic import logit_fit

        X = np.asarray(X, dtype=float)
        y = np.asarray(y, dtype=float)
        X1 = np.column_stack([np.ones(len(X)), X])
        self.beta = logit_fit(X1, y, max_iter=self.max_iter)["beta"]
        return self

    def predict_proba(self, X):
        X = np.asarray(X, dtype=float)
        z = self.beta[0] + X @ self.beta[1:]
        p = 1 / (1 + np.exp(-z))
        return np.column_stack([1 - p, p])

    def predict(self, X, threshold: float = 0.5):
        return (self.predict_proba(X)[:, 1] >= threshold).astype(int)

    @property
    def coef_(self):
        return self.beta[1:].reshape(1, -1)

    @property
    def intercept_(self):
        return np.array([self.beta[0]])


def make_model(name: str, task: str = "binary", seed: int = 42, **kwargs):
    """按名字构造模型。``task`` ∈ {binary, multiclass, regression}。"""
    key = ALIASES.get(name.lower().strip(), name.lower().strip())

    if key == "logit_np":
        return LogisticRegressionNP(**kwargs)

    try:
        from sklearn.ensemble import (
            ExtraTreesClassifier,
            GradientBoostingClassifier,
            RandomForestClassifier,
        )
        from sklearn.linear_model import LogisticRegression, Ridge
        from sklearn.neighbors import KNeighborsClassifier
        from sklearn.neural_network import MLPClassifier
        from sklearn.svm import SVC
    except ImportError as exc:  # pragma: no cover
        raise ImportError(f"模型 {name} 需要 scikit-learn：{SKLEARN_HINT}") from exc

    if task == "regression":
        return Ridge(alpha=1.0)

    if key == "logistic":
        # C / penalty 等透传，网格搜索才搜得动；不传时行为与原来完全一致
        return LogisticRegression(max_iter=kwargs.pop("max_iter", 2000), C=kwargs.pop("C", 1.0),
                                  solver="lbfgs", **kwargs)
    if key == "svm":
        return SVC(probability=True, kernel=kwargs.pop("kernel", "rbf"),
                   C=kwargs.pop("C", 1.0), gamma=kwargs.pop("gamma", "scale"),
                   random_state=seed, **kwargs)
    if key == "random_forest":
        return RandomForestClassifier(
            n_estimators=kwargs.pop("n_estimators", 300), random_state=seed, n_jobs=-1
        )
    if key == "extra_trees":
        return ExtraTreesClassifier(
            n_estimators=kwargs.pop("n_estimators", 300), random_state=seed, n_jobs=-1
        )
    if key == "gradient_boosting":
        return GradientBoostingClassifier(
            n_estimators=kwargs.pop("n_estimators", 100),
            learning_rate=kwargs.pop("learning_rate", 0.1),
            max_depth=kwargs.pop("max_depth", 3), random_state=seed, **kwargs)
    if key == "knn":
        return KNeighborsClassifier(n_neighbors=kwargs.pop("n_neighbors", 5))
    if key == "mlp":
        return MLPClassifier(hidden_layer_sizes=(64, 32), max_iter=800, random_state=seed)
    if key == "xgboost":
        try:
            from xgboost import XGBClassifier

            return XGBClassifier(
                n_estimators=kwargs.pop("n_estimators", 400), learning_rate=0.05,
                max_depth=4, subsample=0.9, colsample_bytree=0.9,
                eval_metric="logloss", random_state=seed, n_jobs=-1,
            )
        except ImportError as exc:
            raise ImportError("xgboost 未安装：pip install xgboost") from exc
    if key == "lightgbm":
        try:
            from lightgbm import LGBMClassifier

            return LGBMClassifier(
                n_estimators=kwargs.pop("n_estimators", 400), learning_rate=0.05,
                num_leaves=31, random_state=seed, n_jobs=-1, verbose=-1,
            )
        except ImportError as exc:
            raise ImportError("lightgbm 未安装：pip install lightgbm") from exc

    raise ValueError(f"未知模型 {name}（可用：{sorted(set(ALIASES.values()))}）")


def available_models() -> list[str]:
    """当前环境实际可用的模型名（用于命令行提示）。"""
    names = ["logit_np"]
    try:
        import sklearn  # noqa: F401

        names += ["logistic", "svm", "random_forest", "extra_trees", "knn", "mlp", "gradient_boosting"]
    except ImportError:
        return names
    for mod, name in (("xgboost", "xgboost"), ("lightgbm", "lightgbm")):
        try:
            __import__(mod)
            names.append(name)
        except ImportError:
            pass
    return names


def feature_importance(model, feature_names: list[str]) -> pd.DataFrame | None:
    """树模型的 gain/impurity 重要性；线性模型返回系数。"""
    if hasattr(model, "feature_importances_"):
        values = np.asarray(model.feature_importances_, dtype=float)
        kind = "重要性"
    elif hasattr(model, "coef_"):
        coef = np.asarray(model.coef_)
        values = coef.reshape(-1) if coef.ndim > 1 else coef
        if values.size != len(feature_names):
            return None
        kind = "系数"
    else:
        return None
    df = pd.DataFrame({"特征": feature_names, kind: values})
    return df.reindex(df[kind].abs().sort_values(ascending=False).index).reset_index(drop=True)
