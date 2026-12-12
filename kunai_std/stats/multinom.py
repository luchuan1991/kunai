"""多分类 Logistic 回归：K 类结局的 RRR、分类准确率与混淆矩阵。

临床场景
--------
结局不止两个水平时（病理分级 I/II/III、证候分型、疗效 显效/有效/无效），
二分类 Logistic 会被迫合并类别，丢掉信息。正确做法是 **多项 Logistic**：

``log[P(Y=k)/P(Y=参考)] = β₀ₖ + β₁ₖx₁ + … ``

每个非参考类别各有一套系数，``exp(β)`` 是**相对风险比（RRR）**，不是 OR。
参考类别默认取排序后的第一个水平（与 R ``nnet::multinom`` 的 ``ref`` 一致），
论文中必须写明参考是谁。

实现说明
--------
自解 Newton-Raphson（不依赖 sklearn/statsmodels）：

* softmax 用「减行最大值」保证数值稳定
* Hessian 按类别分块解析计算，块 (k,l) = ``Σᵢ pᵢₖ(δₖₗ − pᵢₗ)xᵢxᵢᵀ``
* 步长减半保证对数似然单调不降

评价口径与二分类一致：AUC 用 one-vs-rest 后取宏平均，另给每类敏感度/特异度/PPV。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats as st

from ..core.config import RunContext
from ..core.io import fmt_p, p_stars, style
from ..core.result import Result
from ..core.validate import require_columns
from .linear import design_matrix


def _softmax(eta: np.ndarray) -> np.ndarray:
    """eta: (n, K-1)，参考类别的线性预测固定为 0。返回 (n, K) 概率。"""
    n = eta.shape[0]
    E = np.hstack([np.zeros((n, 1)), eta])
    E = E - E.max(axis=1, keepdims=True)
    ex = np.exp(E)
    return ex / ex.sum(axis=1, keepdims=True)


def _nll_grad(B: np.ndarray, X: np.ndarray, Y: np.ndarray, k: int) -> tuple[float, np.ndarray]:
    """多项对数似然的负值与梯度（展平）。Y 为 one-hot。"""
    p = X.shape[1]
    Bm = B.reshape(k - 1, p)
    eta = X @ Bm.T
    P = _softmax(eta)
    ll = float(np.log(np.clip(P[np.arange(len(Y)), Y.argmax(axis=1)], 1e-15, None)).sum())
    G = -((Y[:, 1:] - P[:, 1:]).T @ X)
    return -ll, G.ravel()


def multinom_fit(
    X: np.ndarray, y: np.ndarray, n_class: int, max_iter: int = 100, tol: float = 1e-9
) -> dict:
    """多项 Logistic 的 Newton-Raphson 拟合。

    ``y`` 为 0…K−1 的整数编码，0 为参考类别。返回系数矩阵、SE、协方差、概率与对数似然。
    """
    X = np.asarray(X, dtype=float)
    y = np.asarray(y, dtype=int)
    n, p = X.shape
    Y = np.zeros((n, n_class))
    Y[np.arange(n), y] = 1.0
    B = np.zeros((n_class - 1) * p)
    k = n_class

    for _it in range(max_iter):
        nll, g = _nll_grad(B, X, Y, k)
        Bm = B.reshape(k - 1, p)
        P = _softmax(X @ Bm.T)
        H = np.zeros(((k - 1) * p, (k - 1) * p))
        for a in range(k - 1):
            for b in range(k - 1):
                w = P[:, a + 1] * ((1.0 if a == b else 0.0) - P[:, b + 1])
                H[a * p:(a + 1) * p, b * p:(b + 1) * p] = (X * w[:, None]).T @ X
        try:
            step = np.linalg.solve(H + 1e-8 * np.eye(H.shape[0]), -g)
        except np.linalg.LinAlgError:
            step = np.linalg.pinv(H) @ (-g)
        scale = 1.0
        for _ in range(25):
            cand = B + scale * step
            if _nll_grad(cand, X, Y, k)[0] <= nll + 1e-12:
                break
            scale /= 2
        B = B + scale * step
        if np.max(np.abs(scale * step)) < tol:
            break

    nll, _ = _nll_grad(B, X, Y, k)
    P = _softmax(X @ B.reshape(k - 1, p).T)
    H = np.zeros(((k - 1) * p, (k - 1) * p))
    for a in range(k - 1):
        for b in range(k - 1):
            w = P[:, a + 1] * ((1.0 if a == b else 0.0) - P[:, b + 1])
            H[a * p:(a + 1) * p, b * p:(b + 1) * p] = (X * w[:, None]).T @ X
    cov = np.linalg.pinv(H)
    se = np.sqrt(np.maximum(np.diag(cov), 0)).reshape(k - 1, p)
    return {
        "beta": B.reshape(k - 1, p), "se": se, "cov": cov, "prob": P,
        "loglik": -nll, "iter": _it + 1, "n": n, "p": p, "n_class": k,
    }


def predict_multinom(X: np.ndarray, beta: np.ndarray) -> np.ndarray:
    """给定设计矩阵与系数矩阵，返回 (n, K) 类别概率。"""
    return _softmax(np.asarray(X, float) @ np.asarray(beta, float).T)


def multinom(
    df: pd.DataFrame,
    y: str,
    xs: list[str],
    run: RunContext | None = None,
    categorical: list[str] | None = None,
    plot: bool = True,
    reference: str | None = None,
) -> Result:
    """多项 Logistic 回归主入口。

    参数
    ----
    y
        多分类结局（3 类及以上；两类请用 :func:`kunai_std.stats.logit`）。
    xs / categorical
        自变量；分类自变量自动哑变量化，参考水平为排序后第一个。
    """
    cols = list(dict.fromkeys([y, *xs]))
    require_columns(df, cols, "多分类 Logistic")
    data = df[cols].dropna().copy()
    if len(data) < 30:
        raise ValueError(f"有效样本仅 {len(data)} 例，多分类模型不稳定（建议 ≥10 EPV）")

    levels = sorted(data[y].astype("string").unique().tolist())
    if len(levels) < 3:
        raise ValueError(f"结局只有 {len(levels)} 个水平，请改用二分类 logit")
    # 参考类别默认取**样本量最大**的类：参考类越大，各对比的估计越稳。
    # 原来按字典序取第一个，遇上「腺癌 / 鳞癌 / 小细胞癌」这类命名会把小类选成参考，
    # RRR 的置信区间宽到没有解释价值，而表面上一切正常。
    counts = data[y].astype("string").value_counts()
    if reference:
        ref = str(reference).strip()
        if ref not in levels:
            raise ValueError(f"参考类别「{ref}」不在结局取值中，可选：{levels}")
    else:
        ref = str(counts.idxmax())
    levels = [ref] + [lv for lv in levels if lv != ref]
    code = {lv: i for i, lv in enumerate(levels)}
    yv = data[y].astype("string").map(code).to_numpy(dtype=int)

    X, names, refs = design_matrix(data, xs, categorical)
    fit = multinom_fit(X, yv, len(levels))
    beta, se = fit["beta"], fit["se"]
    k, p = beta.shape
    z = np.divide(beta, se, out=np.full_like(beta, np.nan), where=se > 0)
    pval = 2 * st.norm.sf(np.abs(z))
    # 分离时 β 极大，exp 会溢出成 inf + 刷一串 RuntimeWarning；结果表里给 inf 是诚实的，
    # 但日志不必被警告淹没（下面有专门的分离告警说明原因）
    with np.errstate(over="ignore"):
        rrr = np.exp(beta)
        lo, hi = np.exp(beta - 1.96 * se), np.exp(beta + 1.96 * se)

    rows = []
    for a, lv in enumerate(levels[1:]):
        for j, nm in enumerate(names):
            rows.append({
                "对比类别": lv, "参考类别": levels[0], "变量": nm,
                "β": beta[a, j], "SE": se[a, j], "RRR": rrr[a, j],
                "RRR 95%CI下限": lo[a, j], "RRR 95%CI上限": hi[a, j],
                "Z": z[a, j],
                "P值": fmt_p(float(pval[a, j])) + p_stars(float(pval[a, j])),
            })
    coef = pd.DataFrame(rows)

    prob = fit["prob"]
    pred = prob.argmax(axis=1)
    acc = float((pred == yv).mean())
    logloss = float(-np.log(np.clip(prob[np.arange(len(yv)), yv], 1e-15, None)).mean())
    n_par = (len(levels) - 1) * p
    aic = -2 * fit["loglik"] + 2 * n_par
    bic = -2 * fit["loglik"] + np.log(len(yv)) * n_par

    # 每类 one-vs-rest 指标
    per = []
    aucs = []
    for i, lv in enumerate(levels):
        yi = (yv == i).astype(int)
        pi = prob[:, i]
        tp = int(((pred == i) & (yi == 1)).sum())
        fp = int(((pred == i) & (yi == 0)).sum())
        fn = int(((pred != i) & (yi == 1)).sum())
        tn = int(((pred != i) & (yi == 0)).sum())
        sens = tp / max(tp + fn, 1)
        spec = tn / max(tn + fp, 1)
        ppv = tp / max(tp + fp, 1)
        npv = tn / max(tn + fn, 1)
        auc = _auc(yi, pi)
        aucs.append(auc)
        per.append({"类别": lv, "n": int(yi.sum()), "敏感度": round(sens, 3),
                    "特异度": round(spec, 3), "PPV": round(ppv, 3), "NPV": round(npv, 3),
                    "AUC(one-vs-rest)": round(auc, 3)})
    per_df = pd.DataFrame(per)

    cm = np.zeros((len(levels), len(levels)), dtype=int)
    for t, q in zip(yv, pred, strict=False):
        cm[t, q] += 1
    cm_df = pd.DataFrame(cm, index=[f"实际-{lv}" for lv in levels],
                         columns=[f"预测-{lv}" for lv in levels]).reset_index(names="实际\\预测")

    res = Result.create("多分类 Logistic", run, n=int(len(yv)), n_class=len(levels),
                        reference=levels[0], n_predictors=p - 1)
    # 完全分离：某个类别能被某变量完全区分时，β 会发散到 ±∞，RRR 直接显示 inf、
    # 置信区间宽到无意义。这是数据问题不是程序问题，但必须说清，否则会被当成"效应极大"
    if np.any(np.abs(beta) > 15) or np.any(se > 10):
        res.warn("存在完全分离或准分离（β 或 SE 异常大）：某类别可能被某个变量完全区分，"
                 "对应 RRR 与其置信区间不可解释。建议合并类别、减少变量或改用惩罚回归（Firth）。")
    # 整体检验：每个变量在 k-1 个对比上是联合效应，逐对比的 P 不能替代它
    overall = []
    for t in xs:
        rest = [x for x in xs if x != t]
        Xr = design_matrix(data, rest, categorical)[0] if rest else np.ones((len(yv), 1))
        try:
            fr = multinom_fit(Xr, yv, len(levels))
            stat = max(2 * (fit["loglik"] - fr["loglik"]), 0.0)
            # 多分类下每去掉一列，参数减少 (k-1) 个（每个对比各一个系数）；
            # 只按列数差算自由度会把 df=2 报成 1，P 值偏小、更容易"显著"
            dof = (X.shape[1] - Xr.shape[1]) * (len(levels) - 1)
            pv = float(st.chi2.sf(stat, dof)) if dof > 0 else float("nan")
            overall.append({"变量": t, "LR χ²": round(stat, 3), "df": dof,
                            "P(整体)": fmt_p(pv) + p_stars(pv)})
        except Exception:                      # 某个变量退化不影响主结果
            continue
    overall_df = pd.DataFrame(overall)

    res.add_table("coef", coef.round(4))
    if not overall_df.empty:
        res.add_table("overall", overall_df)
    res.add_table("per_class", per_df)
    res.add_table("confusion", cm_df)
    res.add_metric("accuracy", acc)
    res.add_metric("macro_auc", float(np.nanmean(aucs)))
    res.add_metric("logloss", logloss)
    res.add_metric("aic", float(aic))
    res.add_metric("bic", float(bic))
    if refs:
        res.add_metric("reference_levels", refs)

    if acc < 0.6:
        res.warn(f"分类准确率仅 {acc:.1%}，类别间区分度不足，检查变量或合并稀有类别")
    rare = per_df[per_df["n"] < 10]
    if not rare.empty:
        res.warn("以下类别样本 <10 例，对应 RRR 极不稳定：" + "、".join(rare["类别"].astype(str)))

    res.add_text(
        f"以「{levels[0]}」为参考，{len(levels)} 类结局的总体准确率 {acc:.1%}，"
        f"宏平均 AUC {np.nanmean(aucs):.3f}。RRR>1 表示相对参考类别风险升高。"
    )
    res.add_text("多项 Logistic 假设类别间相互独立（IIA）；若结局有等级顺序，建议改用有序 Logistic。")
    if not overall_df.empty:
        res.add_text("「P(整体)」是把该变量的 k-1 个对比合并做似然比检验；"
                     "逐个对比的 P 只说明某一类相对参考类的差异，不能当变量的总体效应。")
    # 这一步没有拆分训练/测试：准确率与 AUC 是同一批数据算的，必然偏乐观
    res.warn("准确率、AUC 与混淆矩阵均为**训练集自身表现**（未拆分样本）；"
             "写进论文前需在独立验证集或交叉验证中重新评估")
    res.add_text(
        f"参考类别：{ref}（n={int(counts.get(ref, 0))}）"
        + ("，按指定值确定。" if reference else "，默认取样本量最大的类；"
           "如需换成临床上的正常/对照类，在「参考类别」中指定。")
    )

    if plot:
        plt = style()
        fig, ax = plt.subplots(figsize=(5.4, 4.6))
        im = ax.imshow(cm, cmap="Blues")
        ax.set_xticks(range(len(levels)), levels, rotation=30, ha="right")
        ax.set_yticks(range(len(levels)), levels)
        ax.set_xlabel("预测类别")
        ax.set_ylabel("实际类别")
        ax.set_title(f"混淆矩阵（准确率 {acc:.1%}）")
        for i in range(len(levels)):
            for j in range(len(levels)):
                ax.text(j, i, str(cm[i, j]), ha="center", va="center",
                        color="white" if cm[i, j] > cm.max() * 0.5 else "black")
        fig.colorbar(im, ax=ax, fraction=0.046)
        res.add_figure(fig, "confusion_matrix")
        plt.close(fig)

    res.save()
    return res


def _auc(y: np.ndarray, p: np.ndarray) -> float:
    """Mann-Whitney 形式的 AUC（对并列取平均秩）。"""
    pos, neg = p[y == 1], p[y == 0]
    if pos.size == 0 or neg.size == 0:
        return float("nan")
    ranks = st.rankdata(np.concatenate([pos, neg]))
    return float((ranks[: pos.size].sum() - pos.size * (pos.size + 1) / 2) / (pos.size * neg.size))
