"""可解释性：置换重要性 + 线性模型系数 + 单例解释（贡献分解）。

为什么用置换重要性而不是 SHAP
----------------------------
SHAP 需要额外依赖（shap 包 + numba），在医院内网装机成本高。置换重要性只需
模型能 ``predict_proba``，对任意模型都成立，且临床医生更容易理解：
"把这一列打乱后，AUC 掉多少" = 这个变量有多重要。

局限（要写进论文局限段）：相关变量之间会分摊重要性，单个系数不能解释为因果效应。
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..core.config import RunContext
from ..core.io import style
from ..core.result import Result
from ..core.validate import coerce_binary, require_columns
from .evaluate import metrics
from .features import TabularEncoder
from .models import feature_importance, make_model


def explain_model(
    df: pd.DataFrame,
    outcome: str,
    features: list[str],
    model: str = "logit_np",
    run: RunContext | None = None,
    categorical: list[str] | None = None,
    n_repeats: int = 10,
    seed: int = 42,
    plot: bool = True,
) -> Result:
    """训练一个模型并给出可解释性分析（置换重要性 + 系数 + 贡献图）。"""
    require_columns(df, [outcome, *features], "可解释性分析")
    data = df.copy()
    data[outcome] = coerce_binary(data[outcome], outcome)
    data = data.dropna(subset=[outcome])
    categorical = categorical or [c for c in features if not pd.api.types.is_numeric_dtype(data[c])]

    enc = TabularEncoder(
        numeric=[c for c in features if c not in categorical], categorical=categorical
    )
    X = enc.fit_transform(data[features])
    y = data[outcome].astype(int).to_numpy()

    clf = make_model(model, seed=seed).fit(X, y)
    base = metrics(y, clf.predict_proba(X)[:, 1])["auc"]

    rng = np.random.default_rng(seed)
    rows = []
    for col in X.columns:
        drops = []
        for _ in range(n_repeats):
            Xp = X.copy()
            Xp[col] = rng.permutation(Xp[col].to_numpy())
            drops.append(base - metrics(y, clf.predict_proba(Xp)[:, 1])["auc"])
        rows.append({
            "特征": col,
            "AUC下降": round(float(np.mean(drops)), 4),
            "SD": round(float(np.std(drops, ddof=1)), 4),
        })
    perm = pd.DataFrame(rows).sort_values("AUC下降", ascending=False).reset_index(drop=True)

    res = Result.create(f"可解释性（{model}）", run, n=int(len(y)), base_auc=round(base, 4))
    res.add_table("permutation", perm)
    coef = feature_importance(clf, list(X.columns))
    if coef is not None:
        res.add_table("coefficients", coef.round(4))
        linear = clf.coef_.reshape(-1) if hasattr(clf, "coef_") else None
        if linear is not None and len(linear) == len(X.columns):
            # 单例贡献分解：对每个样本给出各特征对 logit 的贡献
            contrib = X.mul(pd.Series(linear, index=X.columns), axis=1)
            top = contrib.abs().mean(axis=0).sort_values(ascending=False).index[:10]
            res.add_table("mean_contribution", pd.DataFrame({
                "特征": top, "平均|贡献|": contrib[top].abs().mean().round(4).to_numpy(),
            }))

    res.add_metric("top_features", perm.head(5)["特征"].tolist())
    res.add_text(
        "置换重要性含义：打乱该特征后 AUC 的平均下降。"
        "相关变量会分摊重要性，不能解读为因果效应。"
    )

    if plot:
        plt = style()
        top = perm.head(12).iloc[::-1]
        fig, ax = plt.subplots(figsize=(7, max(3, 0.35 * len(top) + 1.5)))
        ax.barh(top["特征"], top["AUC下降"], xerr=top["SD"], color="#2f54eb", alpha=0.85)
        ax.set_xlabel("AUC 下降（置换后）")
        ax.set_title("Permutation importance")
        res.add_figure(fig, "importance")
        plt.close(fig)

    res.save()
    return res


def shap_values(
    model,
    X: pd.DataFrame,
    background: int = 50,
    n_permutations: int = 64,
    seed: int = 42,
    task: str = "binary",
) -> dict:
    """特征贡献（SHAP 值）：线性模型精确解，其余用蒙特卡洛采样近似。

    为什么自己实现
    --------------
    ``shap`` 包依赖 numba/llvmlite，内网环境经常装不上。而临床上 90% 的"可解释性"
    要求集中在两类模型：

    * **线性模型**（Logistic/Cox）：SHAP 有闭式解 ``φ_j = β_j (x_j − E[x_j])``，
      与 SHAP 包结果**完全一致**，不需要采样
    * **树模型/黑盒**：用"随机特征子集 + 置换"近似 Shapley 值（KernelSHAP 的
      蒙特卡洛版本），带 ``n_permutations`` 次平均，方差可控

    返回 ``{"values": DataFrame, "base_value": float, "feature_names": [...]}``：
    ``values`` 的行是样本、列是特征，单位是 logit（二分类）或原尺度（回归）。
    二分类下 ``sigmoid(base_value + 行和)`` 应等于模型预测概率——这是自检点。
    """
    if not isinstance(X, pd.DataFrame):
        X = pd.DataFrame(X)
    names = list(X.columns)
    Xv = X.to_numpy(dtype=float)

    coef = getattr(model, "coef_", None)
    if coef is not None:
        beta = np.asarray(coef, dtype=float).reshape(-1)
        if beta.size != len(names):
            raise ValueError(f"系数长度 {beta.size} 与特征数 {len(names)} 不一致")
        intercept = float(np.asarray(getattr(model, "intercept_", [0.0])).reshape(-1)[0])
        means = Xv.mean(axis=0)
        values = (Xv - means) * beta
        # base value 取期望输出：E[z] = β0 + Σβ_j E[x_j]。
        # 若直接用 β0，则 base+Σφ = β0+Σβ_j(x_j−x̄_j) ≠ 模型 z，重构概率对不上。
        base = float(intercept + beta @ means)
        return {"values": pd.DataFrame(values, columns=names), "base_value": base,
                "feature_names": names, "X": X, "method": "exact-linear"}

    predict = getattr(model, "predict_proba", None) or getattr(model, "predict", None)
    if predict is None:
        raise TypeError("模型既无 coef_ 也无 predict_proba/predict，无法计算贡献")

    def f(mat: np.ndarray) -> np.ndarray:
        out = predict(pd.DataFrame(mat, columns=names))
        arr = np.asarray(out, dtype=float)
        return arr[:, -1] if arr.ndim == 2 else arr

    rng = np.random.default_rng(seed)
    n, m = Xv.shape
    bg = Xv[rng.choice(n, size=min(background, n), replace=False)]
    base_value = float(np.mean(f(bg)))
    values = np.zeros_like(Xv)

    for i in range(n):
        phi = np.zeros(m)
        for _ in range(n_permutations):
            order = rng.permutation(m)
            for pos, j in enumerate(order):
                keep = np.zeros(m, dtype=bool)
                keep[order[:pos]] = True
                with_j = Xv[i].copy()
                without_j = Xv[i].copy()
                # 未入模型的其它特征用背景均值替代，保证"只差这一个特征"
                with_j[~keep] = bg.mean(0)[~keep]
                without_j[~keep] = bg.mean(0)[~keep]
                without_j[j] = bg.mean(0)[j]
                phi[j] += f(with_j[None, :])[0] - f(without_j[None, :])[0]
        values[i] = phi / n_permutations
    return {"values": pd.DataFrame(values, columns=names), "base_value": base_value,
            "feature_names": names, "X": X, "method": "monte-carlo"}


def shap_summary(shap: dict, top: int = 12, run: RunContext | None = None,
                 plot: bool = True) -> Result:
    """SHAP 蜂群图 + 平均绝对贡献排序。

    **蜂群图比条形图信息多**：横轴是贡献方向，颜色是特征本身的取值高低，
    一眼能看出"这个特征高值推高风险还是降低风险"，而条形图只能给出重要性大小。
    """
    values: pd.DataFrame = shap["values"]
    order = values.abs().mean(axis=0).sort_values(ascending=False).index[:top]
    res = Result.create("SHAP 特征贡献", run, n=int(len(values)), method=shap.get("method"))
    res.add_table("importance", pd.DataFrame({
        "特征": order,
        "平均|贡献|": values[order].abs().mean().round(4).to_numpy(),
        "贡献方向": np.where(values[order].mean() > 0, "推高", "降低"),
    }))
    res.add_metric("base_value", round(float(shap["base_value"]), 4))
    res.add_metric("top_features", order.tolist()[:5])

    if plot:
        plt = style()
        fig, ax = plt.subplots(figsize=(7, max(3, 0.4 * len(order) + 1.2)))
        rng = np.random.default_rng(0)
        Xsrc = shap.get("X")
        for row, feat in enumerate(order[::-1]):
            v = values[feat].to_numpy()
            if isinstance(Xsrc, pd.DataFrame) and feat in Xsrc.columns:
                raw = pd.to_numeric(Xsrc[feat], errors="coerce").to_numpy(dtype=float)
                span = np.nanmax(raw) - np.nanmin(raw)
                color = (raw - np.nanmin(raw)) / (span if span else 1.0)
            else:
                color = np.abs(v) / (np.abs(v).max() or 1.0)
            ax.scatter(v, row + rng.normal(0, 0.08, len(v)), c=color, cmap="coolwarm",
                       s=10, alpha=0.8, edgecolors="none")
        ax.set_yticks(range(len(order)))
        ax.set_yticklabels(order[::-1])
        ax.set_xlabel("SHAP 值（对 logit 的贡献）")
        ax.axvline(0, color="#bfbfbf", lw=1)
        ax.set_title("SHAP summary")
        res.add_figure(fig, "shap_beeswarm")
        plt.close(fig)

    res.add_text(
        "线性模型的 SHAP 有闭式解、与 shap 包一致；树模型为蒙特卡洛近似，"
        "多次运行会有小幅波动，方法学需注明近似方法。"
    )
    res.save()
    return res
