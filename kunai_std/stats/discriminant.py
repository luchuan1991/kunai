"""判别分析：线性判别（LDA）、二次判别（QDA）与高斯朴素贝叶斯。

和 Logistic 回归的分工
----------------------
结局是多分类、变量近似正态、样本量不大时，LDA 往往比多项 Logistic 更稳
（参数更少）。QDA 允许各类协方差不同，灵活但吃样本；朴素贝叶斯假设变量独立，
适合变量多、样本少、只要排序不要概率的场景。

判断前提是否成立
----------------
* **LDA**：各类协方差近似相等（可用 Box's M 粗查）；不满足时 QDA
* **QDA**：每类样本 ≥ 变量数×5，否则协方差矩阵奇异
* **朴素贝叶斯**：变量间相关性弱；相关强时概率会被压向 0/1，但排序仍可用

本模块同时给**回代准确率**与**交叉验证准确率**——两者差距大就是过拟合。
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..core.config import RunContext
from ..core.io import style
from ..core.result import Result
from ..core.validate import require_columns
from .linear import design_matrix


def _gauss_logpdf(X, mu, cov) -> np.ndarray:
    p = X.shape[1]
    cov = np.atleast_2d(cov) + 1e-8 * np.eye(p)
    sign, logdet = np.linalg.slogdet(cov)
    if sign <= 0:
        return np.full(len(X), -np.inf)
    diff = X - mu
    sol = np.linalg.solve(cov, diff.T).T
    return -0.5 * (p * np.log(2 * np.pi) + logdet + np.einsum("ij,ij->i", diff, sol))


def lda_fit(X, y) -> dict:
    """线性判别分析：合并协方差 + 类先验，返回判别方向与预测函数所需参数。"""
    X = np.asarray(X, float)
    y = np.asarray(y)
    classes = np.unique(y)
    means = np.array([X[y == c].mean(axis=0) for c in classes])
    priors = np.array([(y == c).mean() for c in classes])
    n, p = X.shape
    Sw = np.zeros((p, p))
    for i, c in enumerate(classes):
        Xc = X[y == c] - means[i]
        Sw += Xc.T @ Xc
    Sw /= max(n - len(classes), 1)
    Sw_inv = np.linalg.pinv(Sw)

    # 判别方向：Sw^{-1} Sb 的特征分解
    overall = X.mean(axis=0)
    Sb = sum(priors[i] * np.outer(means[i] - overall, means[i] - overall)
             for i in range(len(classes)))
    M = Sw_inv @ Sb
    vals, vecs = np.linalg.eig(M)
    order = np.argsort(-vals.real)[: min(len(classes) - 1, p)]
    W = np.real(vecs[:, order])
    # 统一符号，便于解释
    for j in range(W.shape[1]):
        if W[np.argmax(np.abs(W[:, j])), j] < 0:
            W[:, j] *= -1
    return {"classes": classes, "means": means, "priors": priors, "Sw": Sw,
            "Sw_inv": Sw_inv, "W": W, "overall": overall, "discriminant_ratio": vals.real[order]}


def predict_lda(fit: dict, X) -> np.ndarray:
    """LDA 后验概率与类别预测。"""
    X = np.asarray(X, float)
    scores = np.column_stack([
        _gauss_logpdf(X, fit["means"][i], fit["Sw"]) + np.log(max(fit["priors"][i], 1e-12))
        for i in range(len(fit["classes"]))
    ])
    scores -= scores.max(axis=1, keepdims=True)
    prob = np.exp(scores)
    prob /= prob.sum(axis=1, keepdims=True)
    return prob


def qda_fit(X, y) -> dict:
    """二次判别分析：每类单独协方差。"""
    X = np.asarray(X, float)
    y = np.asarray(y)
    classes = np.unique(y)
    covs, means, priors = [], [], []
    for c in classes:
        sub = X[y == c]
        means.append(sub.mean(axis=0))
        covs.append(np.cov(sub, rowvar=False) if len(sub) > 1 else np.eye(X.shape[1]))
        priors.append(len(sub) / len(X))
    return {"classes": classes, "means": np.array(means), "covs": covs, "priors": np.array(priors)}


def predict_qda(fit: dict, X) -> np.ndarray:
    X = np.asarray(X, float)
    scores = np.column_stack([
        _gauss_logpdf(X, fit["means"][i], fit["covs"][i]) + np.log(max(fit["priors"][i], 1e-12))
        for i in range(len(fit["classes"]))
    ])
    scores -= scores.max(axis=1, keepdims=True)
    prob = np.exp(scores)
    return prob / prob.sum(axis=1, keepdims=True)


def nb_fit(X, y) -> dict:
    """高斯朴素贝叶斯（类内对角协方差）。"""
    X = np.asarray(X, float)
    y = np.asarray(y)
    classes = np.unique(y)
    means = np.array([X[y == c].mean(axis=0) for c in classes])
    vars_ = np.array([X[y == c].var(axis=0, ddof=1) for c in classes])
    priors = np.array([(y == c).mean() for c in classes])
    return {"classes": classes, "means": means, "vars": vars_, "priors": priors}


def predict_nb(fit: dict, X) -> np.ndarray:
    X = np.asarray(X, float)
    scores = np.column_stack([
        _gauss_logpdf(X, fit["means"][i], np.diag(fit["vars"][i])) + np.log(max(fit["priors"][i], 1e-12))
        for i in range(len(fit["classes"]))
    ])
    scores -= scores.max(axis=1, keepdims=True)
    prob = np.exp(scores)
    return prob / prob.sum(axis=1, keepdims=True)


def _confusion(y, pred, classes) -> np.ndarray:
    cm = np.zeros((len(classes), len(classes)), dtype=int)
    idx = {c: i for i, c in enumerate(classes)}
    for t, q in zip(y, pred, strict=False):
        if t in idx and q in idx:
            cm[idx[t], idx[q]] += 1
    return cm


def discriminant_analysis(
    df: pd.DataFrame, y: str, xs: list[str], run: RunContext | None = None,
    method: str = "lda", categorical: list[str] | None = None,
    cv: int | str = 5, plot: bool = True,
) -> Result:
    """判别分析主入口：LDA / QDA / 朴素贝叶斯，含交叉验证与判别图。"""
    if method not in {"lda", "qda", "nb"}:
        raise ValueError("method 只能是 lda / qda / nb")
    require_columns(df, [y, *xs], "判别分析")
    data = df[[y, *xs]].dropna().copy()
    if len(data) < 20:
        raise ValueError("有效样本不足 20 例")
    X, names, _ = design_matrix(data, xs, categorical)
    X = X[:, 1:]
    names = names[1:]
    levels = sorted(data[y].astype("string").unique().tolist())
    if len(levels) < 2:
        raise ValueError("结局只有一个类别")
    code = {lv: i for i, lv in enumerate(levels)}
    yv = data[y].astype("string").map(code).to_numpy()

    fit_fn = {"lda": lda_fit, "qda": qda_fit, "nb": nb_fit}[method]
    pred_fn = {"lda": predict_lda, "qda": predict_qda, "nb": predict_nb}[method]
    fit = fit_fn(X, yv)
    prob = pred_fn(fit, X)
    pred = prob.argmax(axis=1)
    acc = float((pred == yv).mean())

    # 交叉验证
    rng = np.random.default_rng(42)
    n = len(X)
    folds = n if cv == "loo" else int(cv)
    folds = max(2, min(folds, n))
    assign = rng.permutation(np.arange(n) % folds)
    correct = 0
    for f in range(folds):
        tr, te = assign != f, assign == f
        if len(np.unique(yv[tr])) < 2 or te.sum() == 0:
            continue
        fm = fit_fn(X[tr], yv[tr])
        pr = pred_fn(fm, X[te]).argmax(axis=1)
        correct += int((pr == yv[te]).sum())
    cv_acc = correct / n

    cm = _confusion(yv, pred, np.arange(len(levels)))
    per = []
    for i, lv in enumerate(levels):
        tp = int(((pred == i) & (yv == i)).sum())
        fp = int(((pred == i) & (yv != i)).sum())
        fn = int(((pred != i) & (yv == i)).sum())
        tn = int(((pred != i) & (yv != i)).sum())
        per.append({"类别": lv, "n": int((yv == i).sum()),
                    "敏感度": round(tp / max(tp + fn, 1), 3),
                    "特异度": round(tn / max(tn + fp, 1), 3),
                    "PPV": round(tp / max(tp + fp, 1), 3)})
    per_df = pd.DataFrame(per)

    res = Result.create("判别分析", run, n=int(n), method=method, n_class=len(levels),
                        n_vars=len(names))
    res.add_table("per_class", per_df)
    res.add_table("confusion", pd.DataFrame(
        cm, index=[f"实际-{lv}" for lv in levels],
        columns=[f"预测-{lv}" for lv in levels]).reset_index(names="实际\\预测"))
    res.add_metric("accuracy", acc)
    res.add_metric("cv_accuracy", cv_acc)
    if method == "lda":
        coef = pd.DataFrame(fit["W"], index=names,
                            columns=[f"判别函数{i + 1}" for i in range(fit["W"].shape[1])])
        res.add_table("discriminant_coefficients", coef.round(4).reset_index(names="变量"))
        res.add_metric("discriminant_ratio", [round(float(v), 4) for v in fit["discriminant_ratio"]])
        res.add_table("class_means", pd.DataFrame(fit["means"], columns=names,
                                                  index=levels).reset_index(names="类别").round(4))
    else:
        res.add_table("class_means", pd.DataFrame(fit["means"], columns=names,
                                                  index=levels).reset_index(names="类别").round(4))

    if acc - cv_acc > 0.1:
        res.warn(f"回代准确率 {acc:.1%} 明显高于交叉验证 {cv_acc:.1%}，提示过拟合")
    if method == "qda":
        small = [lv for i, lv in enumerate(levels) if (yv == i).sum() < 5 * X.shape[1]]
        if small:
            res.warn(f"以下类别样本 <5×变量数，QDA 协方差估计不稳定：{'、'.join(map(str, small))}")
    res.add_text(
        f"{method.upper()}：回代准确率 {acc:.1%}，{folds} 折交叉验证 {cv_acc:.1%}，"
        f"共 {len(levels)} 类、{X.shape[1]} 个自变量。"
    )
    res.add_text("LDA 要求各类协方差近似相等；QDA 放宽此假设但需要更多样本。")

    if plot:
        plt = style()
        if method == "lda" and fit["W"].shape[1] >= 1:
            scores = (X - fit["overall"]) @ fit["W"]
            if scores.shape[1] >= 2:
                fig, ax = plt.subplots()
                for i, lv in enumerate(levels):
                    m = yv == i
                    ax.scatter(scores[m, 0], scores[m, 1], s=16, alpha=0.7, label=str(lv))
                ax.set_xlabel("判别函数 1")
                ax.set_ylabel("判别函数 2")
                ax.set_title(f"LDA 判别图（准确率 {acc:.1%}）")
                ax.legend(frameon=False, fontsize=9)
            else:
                fig, ax = plt.subplots()
                for i, lv in enumerate(levels):
                    ax.hist(scores[yv == i, 0], bins=20, alpha=0.55, label=str(lv), density=True)
                ax.set_xlabel("判别函数 1")
                ax.set_ylabel("密度")
                ax.set_title(f"LDA 判别得分分布（准确率 {acc:.1%}）")
                ax.legend(frameon=False, fontsize=9)
            res.add_figure(fig, "lda_scores")
            plt.close(fig)

        fig, ax = plt.subplots(figsize=(4.6, 4.0))
        im = ax.imshow(cm, cmap="Blues")
        ax.set_xticks(range(len(levels)), levels, rotation=30, ha="right")
        ax.set_yticks(range(len(levels)), levels)
        ax.set_xlabel("预测")
        ax.set_ylabel("实际")
        ax.set_title(f"混淆矩阵（CV {cv_acc:.1%}）")
        for i in range(len(levels)):
            for j in range(len(levels)):
                ax.text(j, i, str(cm[i, j]), ha="center", va="center",
                        color="white" if cm[i, j] > cm.max() * 0.5 else "black")
        fig.colorbar(im, ax=ax, fraction=0.046)
        res.add_figure(fig, "confusion")
        plt.close(fig)

    res.save()
    return res
