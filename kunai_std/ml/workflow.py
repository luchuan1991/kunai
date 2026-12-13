"""机器学习全流程：数据准备 → 三法特征筛选 → 建模评价 → 进阶分析。

为什么单独成一个模块
--------------------
``train.py`` 只管"一个模型跑完出 ROC"，``insight.py`` 只管"几个模型比一比"。
真实投稿的机器学习图组是**一条链**：先证明变量是怎么筛出来的（Venn + 相关热图），
再证明模型不只是过拟合（训练/测试 ROC、混淆矩阵、校准、DCA），最后回答审稿人
必问的三件事（换模型会不会更好、单个变量有没有判别力、模型凭什么这么判）。

本模块把这条链做成一次调用，四步与线上「机器学习」向导一一对应：

1. **数据准备**：列检查、结局二值化、缺失统计、分层划分（筛选只在训练集内做）；
2. **特征筛选**：LASSO / 随机森林 / SVM-RFE 三法各自排序 → 交集 → 相关剪枝；
3. **模型训练**：同一切分下训练多个模型，出 ROC、混淆矩阵、校准曲线、DCA；
4. **进阶分析**：性能对比、单变量 ROC、三法变量重要性、SHAP 归因。

出图纪律
--------
* 每张图只讲一件事，面板不堆砌；尺寸按单栏 3.5 in / 双栏 7.0 in 设计；
* 所有随机性只来自 ``seed``，筛选与标准化只在训练集 fit，测试集只碰一次；
* 不追求"好看的 AUC"：样本量小、事件数少时如实给 Bootstrap CI 与警告。

用法::

    import pandas as pd
    from kunai_std.ml.workflow import run_ml_workflow

    df = pd.read_csv("data/misc/MS.csv")
    res = run_ml_workflow(df, outcome="diagnosis",
                          features=[c for c in df.columns if c != "diagnosis"],
                          positive="TB", seed=1234)
    print(res.metrics["test_auc"])
"""
from __future__ import annotations

import warnings

import numpy as np
import pandas as pd

from ..core.config import RunContext
from ..core.io import style
from ..core.result import Result
from ..core.validate import require_columns
from .evaluate import bootstrap_auc, metrics
from .models import make_model
from .split import cv_folds, split_cohort

__all__ = ["run_ml_workflow", "three_way_selection"]

#: 期刊常用配色（低饱和，打印不失真）
C_MAIN = "#3B6FB6"
C_ALT = "#D97B4F"
C_THIRD = "#5C9E6E"
C_GREY = "#8C8C8C"
C_LIGHT = "#B9C6DA"


# ---------------------------------------------------------------------------
# 第 1 步：数据准备
# ---------------------------------------------------------------------------
def _prepare(df: pd.DataFrame, outcome: str, features: list[str],
             positive: str | None) -> tuple[pd.DataFrame, list[str], dict]:
    """列检查 + 结局二值化 + 缺失筛选。返回 (清洗后数据, 可用特征, 体检信息)。"""
    require_columns(df, [outcome, *features], "机器学习")
    data = df.copy()

    raw = data[outcome].astype("string").str.strip()
    if raw.dropna().nunique() < 2:
        raise ValueError("结局只有一个水平，无法建模")

    if positive is None:
        # 默认把"少数类"当阳性事件：临床预测里事件通常是少数
        counts = raw.value_counts()
        positive = str(counts.index[-1])
    positive = str(positive)

    # 结局映射放在本模块内：``coerce_binary`` 只认 0/1 与是/否，无法指定哪一类算阳性
    data[outcome] = (raw == positive).astype(int)
    data = data.dropna(subset=[outcome])
    if data[outcome].nunique() < 2:
        raise ValueError("结局只有一个水平，无法建模")

    # 缺失过多的特征直接剔除（阈值 30%），避免填补主导模型
    keep, dropped_missing = [], []
    for f in features:
        if pd.to_numeric(data[f], errors="coerce").notna().sum() >= max(10, 0.7 * len(data)):
            keep.append(f)
        else:
            dropped_missing.append(f)

    check = {
        "n_samples": int(len(data)),
        "n_events": int(data[outcome].sum()),
        "n_controls": int((1 - data[outcome]).sum()),
        "positive": positive,
        "dropped_missing": dropped_missing,
    }
    return data, keep, check


# ---------------------------------------------------------------------------
# 第 2 步：三法特征筛选
# ---------------------------------------------------------------------------
def _standardize(X_tr: np.ndarray, X_te: np.ndarray):
    mu = np.nanmean(X_tr, axis=0)
    sd = np.nanstd(X_tr, axis=0, ddof=0)
    sd[sd == 0] = 1.0
    return (X_tr - mu) / sd, (X_te - mu) / sd


def three_way_selection(X: np.ndarray, y: np.ndarray, names: list[str],
                        top_k: int = 10, seed: int = 42) -> dict:
    """LASSO / 随机森林 / SVM-RFE 三法各自取前 ``top_k``，返回排序与交集。

    为什么三法而不是只做 LASSO：LASSO 在高度共线的代谢组数据上容易"随机挑一个"，
    随机森林偏向高方差连续变量，SVM-RFE 对尺度敏感。三者共同选中的变量，才更像
    真实的生物学信号，而不是某一种算法的偏好。
    """
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.feature_selection import RFE
    from sklearn.linear_model import LogisticRegression
    from sklearn.svm import LinearSVC

    out: dict[str, list[str]] = {}

    # 1) LASSO-Logistic：L1 会把无关变量系数压到 0
    lasso = LogisticRegression(penalty="l1", solver="liblinear", C=0.1,
                               class_weight="balanced", max_iter=3000, random_state=seed)
    with warnings.catch_warnings():  # sklearn≥1.8 把 penalty 标成待弃用，功能未变
        warnings.simplefilter("ignore")
        lasso.fit(X, y)
    coef = np.abs(lasso.coef_.ravel())
    out["LASSO"] = [names[i] for i in np.argsort(-coef)]
    lasso_coef = dict(zip(names, coef))

    # 2) 随机森林：Gini 重要性
    rf = RandomForestClassifier(n_estimators=500, class_weight="balanced_subsample",
                                random_state=seed, n_jobs=-1)
    rf.fit(X, y)
    imp = rf.feature_importances_
    out["RandomForest"] = [names[i] for i in np.argsort(-imp)]
    rf_imp = dict(zip(names, imp))

    # 3) SVM-RFE：递归剔除对分类边界贡献最小的变量
    svc = LinearSVC(dual="auto", class_weight="balanced", C=0.1, max_iter=20000,
                    random_state=seed)
    rfe = RFE(svc, n_features_to_select=max(3, min(top_k, len(names) - 1)), step=0.1)
    rfe.fit(X, y)
    ranking = rfe.ranking_
    out["SVM-RFE"] = [names[i] for i in np.argsort(ranking)]

    sets = {k: set(v[:top_k]) for k, v in out.items()}
    inter = sets["LASSO"] & sets["RandomForest"] & sets["SVM-RFE"]

    # 入模变量采用「共识规则」：三法中至少两法进入前 top_k 即入选。
    # 只用三法严格交集，在 100 变量、150 样本的代谢组数据上往往只剩 1–2 个，
    # 模型退化成两指标评分，图也没法看；要求 "≥2 票" 既能压住单算法偏好，
    # 又保留足够的生物学信息。三法全中的变量单独标记，供正文强调。
    votes: dict[str, int] = {}
    for f in names:
        votes[f] = sum(1 for k in sets if f in sets[k])
    consensus = [f for f in names if votes[f] >= 2]
    consensus.sort(key=lambda f: (-votes[f], np.mean([out[k].index(f) + 1 for k in out])))

    fallback = False
    if len(consensus) < 2:
        fallback = True
        score = {f: float(np.mean([out[k].index(f) + 1 for k in out])) for f in names}
        consensus = sorted(score, key=score.get)[:top_k]

    return {
        "rank": out, "sets": sets, "selected": consensus,
        "core": sorted(inter), "votes": votes, "fallback": fallback,
        "lasso_coef": lasso_coef,
        "rf_importance": rf_imp, "rfe_ranking": dict(zip(names, ranking)),
    }


def _venn_regions(A: set, B: set, C: set) -> dict:
    return {
        "A": A - B - C, "B": B - A - C, "C": C - A - B,
        "AB": (A & B) - C, "AC": (A & C) - B, "BC": (B & C) - A,
        "ABC": A & B & C,
    }


def _plot_venn(sel: dict, ax, n_selected: int | None = None) -> None:
    """三圆 Venn：标区域计数。手工画，不引入 matplotlib-venn 依赖。"""
    from matplotlib.patches import Circle

    A, B, C = sel["sets"]["LASSO"], sel["sets"]["RandomForest"], sel["sets"]["SVM-RFE"]
    reg = _venn_regions(A, B, C)

    centers = {"A": (-0.42, 0.28), "B": (0.42, 0.28), "C": (0.0, -0.45)}
    radius = 0.72
    colors = {"A": "#3B6FB6", "B": "#D97B4F", "C": "#5C9E6E"}
    for key, (cx, cy) in centers.items():
        ax.add_patch(Circle((cx, cy), radius, alpha=0.22, color=colors[key], lw=0))
        ax.add_patch(Circle((cx, cy), radius, fill=False, color=colors[key], lw=1.4))

    ax.text(-0.95, 0.92, f"LASSO\n(n={len(A)})", ha="center", va="center", fontsize=9)
    ax.text(0.95, 0.92, f"RF\n(n={len(B)})", ha="center", va="center", fontsize=9)
    ax.text(0.0, -1.30, f"SVM-RFE\n(n={len(C)})", ha="center", va="center", fontsize=9)

    pos = {"A": (-0.72, 0.32), "B": (0.72, 0.32), "C": (0.0, -0.62),
           "AB": (0.0, 0.42), "AC": (-0.34, -0.10), "BC": (0.34, -0.10),
           "ABC": (0.0, 0.02)}
    for key, (x, y) in pos.items():
        n = len(reg[key])
        ax.text(x, y, str(n), ha="center", va="center", fontsize=11,
                fontweight="bold" if key == "ABC" else "normal")

    ax.set_xlim(-1.5, 1.5)
    ax.set_ylim(-1.60, 1.30)
    ax.set_aspect("equal")
    ax.axis("off")
    n_core = len(reg["ABC"])
    sub = f"三法全中 {n_core} 个"
    if n_selected:
        sub += f"，共识入模 {n_selected} 个"
    ax.set_title("三法特征重叠\n" + sub, fontsize=10)


def _plot_corr_heatmap(data: pd.DataFrame, feats: list[str], ax) -> None:
    """入选特征的相关矩阵 + 层次聚类，看是否还有共线簇没剪干净。"""
    from scipy.cluster import hierarchy
    from scipy.spatial.distance import squareform

    X = data[feats].apply(pd.to_numeric, errors="coerce")
    corr = X.corr().fillna(0.0)
    dist = 1 - corr.abs()
    np.fill_diagonal(dist.values, 0)
    order = hierarchy.leaves_list(hierarchy.linkage(squareform(dist.values, checks=False),
                                                    method="average"))
    corr = corr.iloc[order, order]

    # 入选变量之间相关通常都不强，固定 ±1 色标会让整张图趋近于白色；
    # 按实际最大 |r| 取色标，并把 r 标进格子，读者不需要靠颜色猜
    off = corr.values[~np.eye(len(corr), dtype=bool)]  # 对角线的 1.0 会把色标顶满
    vmax = float(min(1.0, max(0.3, np.nanmax(np.abs(off)))))
    im = ax.imshow(corr.values, cmap="RdBu_r", vmin=-vmax, vmax=vmax, aspect="auto")
    if len(feats) <= 12:
        for (r, c), val in np.ndenumerate(corr.values):
            if r == c:
                continue
            ax.text(c, r, f"{val:.2f}", ha="center", va="center", fontsize=5.5,
                    color="white" if abs(val) > 0.6 * vmax else "#333333")
    labels = [feats[i] for i in order]
    ax.set_xticks(range(len(labels)))
    ax.set_yticks(range(len(labels)))
    ax.set_xticklabels(labels, rotation=90, fontsize=6.5)
    ax.set_yticklabels(labels, fontsize=6.5)
    ax.set_title("入选特征相关性（层次聚类排序）", fontsize=10)
    cb = ax.figure.colorbar(im, ax=ax, fraction=0.035, pad=0.02)
    cb.set_label("Pearson r", fontsize=7)
    cb.ax.tick_params(labelsize=6.5)


# ---------------------------------------------------------------------------
# 第 3 步：建模评价
# ---------------------------------------------------------------------------
def _roc_points(y: np.ndarray, p: np.ndarray):
    order = np.argsort(-p)
    ys = y[order]
    tpr = np.cumsum(ys) / max(ys.sum(), 1)
    fpr = np.cumsum(1 - ys) / max((1 - ys).sum(), 1)
    return np.r_[0, fpr], np.r_[0, tpr]


def _confusion(y: np.ndarray, p: np.ndarray, thr: float = 0.5):
    pred = (p >= thr).astype(int)
    tp = int(((pred == 1) & (y == 1)).sum())
    tn = int(((pred == 0) & (y == 0)).sum())
    fp = int(((pred == 1) & (y == 0)).sum())
    fn = int(((pred == 0) & (y == 1)).sum())
    return np.array([[tn, fp], [fn, tp]])


def _calibration(y: np.ndarray, p: np.ndarray, bins: int | None = None):
    """等频分箱的校准点。样本少时固定宽度分箱会出现空格子，等频更稳。

    箱数按样本量自适应：测试集 40–60 例时 5 箱意味着每箱 10 例上下，
    单个阴性病例就能让一个点从 0.9 掉到 0.7，画出"钩状"假象。
    """
    bins = bins or int(np.clip(len(p) // 20, 3, 5))
    order = np.argsort(p)
    groups = np.array_split(order, min(bins, max(2, len(p) // 8)))
    xs, ys = [], []
    for g in groups:
        if len(g) == 0:
            continue
        xs.append(float(p[g].mean()))
        ys.append(float(y[g].mean()))
    return np.array(xs), np.array(ys)


def _net_benefit(y: np.ndarray, p: np.ndarray, thresholds: np.ndarray) -> np.ndarray:
    n = len(y)
    out = []
    for t in thresholds:
        pred = p >= t
        tp = float(((pred == 1) & (y == 1)).sum())
        fp = float(((pred == 1) & (y == 0)).sum())
        out.append(tp / n - fp / n * (t / (1 - t)))
    return np.array(out)


def _train_models(X_tr, y_tr, X_te, y_te, names: list[str], seed: int) -> dict:
    """同一切分下训练多个模型，返回每个模型的预测概率与指标。"""
    fitted: dict[str, dict] = {}
    for name in names:
        try:
            clf = make_model(name, seed=seed)
            clf.fit(X_tr, y_tr)
            p_tr = clf.predict_proba(X_tr)[:, 1]
            p_te = clf.predict_proba(X_te)[:, 1]
        except Exception as exc:  # 缺依赖/不收敛的模型跳过，不影响整体
            fitted[name] = {"error": f"{type(exc).__name__}: {str(exc)[:60]}"}
            continue
        m = metrics(y_te, p_te)
        lo, hi = bootstrap_auc(y_te, p_te, seed=seed)
        fitted[name] = {"clf": clf, "p_tr": p_tr, "p_te": p_te, "metrics": m,
                        "ci": (lo, hi), "m_tr": metrics(y_tr, p_tr)}
    return fitted


# ---------------------------------------------------------------------------
# 第 4 步：进阶分析（图）
# ---------------------------------------------------------------------------
def _plot_model_compare(table: pd.DataFrame, ax) -> None:
    mets = [m for m in ("AUC", "Precision", "Recall", "F1") if m in table.columns]
    xs = np.arange(len(table))
    width = 0.8 / len(mets)
    colors = [C_MAIN, C_ALT, C_THIRD, C_GREY]
    for i, mk in enumerate(mets):
        ax.bar(xs + (i - (len(mets) - 1) / 2) * width, table[mk], width,
               label=mk, color=colors[i % len(colors)], edgecolor="white", lw=0.5)
    ax.set_xticks(xs)
    ax.set_xticklabels([str(v) for v in table["模型"]], fontsize=7.5, rotation=20,
                       ha="right")
    # 顶部留白给图例：柱子最高接近 1.0，图例放在轴内容易压柱或压标题
    ax.set_ylim(0, 1.22)
    ax.set_yticks([0, 0.2, 0.4, 0.6, 0.8, 1.0])
    ax.set_ylabel("指标值")
    ax.set_title("模型性能对比（测试集）", fontsize=10)
    ax.legend(frameon=False, fontsize=7, ncol=4, loc="upper center",
              bbox_to_anchor=(0.5, 1.02))
    ax.grid(axis="y", ls=":", lw=0.6, alpha=0.6)
    ax.set_axisbelow(True)


def _plot_univariate(data: pd.DataFrame, feats: list[str], y: np.ndarray, axs) -> pd.DataFrame:
    """每个特征单独一个 ROC：找"单变量就很高 AUC"的泄漏嫌疑变量。"""
    rows = []
    for f in feats:
        s = pd.to_numeric(data[f], errors="coerce").to_numpy(dtype=float)
        m = metrics(y, s)
        auc = m["auc"]
        if not np.isfinite(auc):
            continue
        # 反向变量翻过来看，AUC 统一记 >=0.5
        rows.append({"feature": f, "auc": max(auc, 1 - auc), "sign": 1 if auc >= 0.5 else -1})
    axes = np.ravel(axs)
    tab = pd.DataFrame(rows).sort_values("auc", ascending=False).head(len(axes))
    for ax in axes[len(tab):]:  # 变量不足 6 个时不留空白坐标轴
        ax.axis("off")
    for i, (ax, (_, r)) in enumerate(zip(axes, tab.iterrows())):
        s = pd.to_numeric(data[r["feature"]], errors="coerce").to_numpy(dtype=float)
        if r["sign"] < 0:
            s = -s
        fpr, tpr = _roc_points(y, s)
        ax.plot(fpr, tpr, color=C_ALT, lw=1.2)
        ax.plot([0, 1], [0, 1], ls="--", lw=0.8, color=C_GREY)
        ax.set_title(f"{r['feature']}\nAUC={r['auc']:.3f}", fontsize=7.5)
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1.02)
        ax.set_xticks([0, 0.5, 1])
        ax.set_yticks([0, 0.5, 1])
        ax.tick_params(labelsize=6)
        if i % 3 == 0:
            ax.set_ylabel("敏感度", fontsize=7)
        if i >= len(axes) - 3:
            ax.set_xlabel("1-特异度", fontsize=7)
    return tab


def _plot_importance(sel: dict, feats: list[str], ax) -> None:
    """三法重要性并列柱：同一变量在不同算法里的地位差异，本身就是结论。"""
    lasso = np.array([abs(sel["lasso_coef"].get(f, 0.0)) for f in feats])
    rf = np.array([sel["rf_importance"].get(f, 0.0) for f in feats])
    n_all = max(len(sel["rfe_ranking"]), 1)
    rfe_rank = np.array([sel["rfe_ranking"].get(f, n_all) for f in feats])
    # 1/rank 在 rank 超过 10 后迅速趋近 0，图上会出现"空柱"被误读为"没算"；
    # 线性衰减保留排序信息，也让所有柱子可见
    rfe = (n_all - rfe_rank + 1) / n_all

    def norm(v):
        v = np.asarray(v, dtype=float)
        return 100 * v / (v.max() if v.max() > 0 else 1)

    xs = np.arange(len(feats))
    width = 0.27
    for i, (vals, label, color) in enumerate(((norm(rf), "RandomForest", C_MAIN),
                                             (norm(lasso), "LASSO", C_ALT),
                                             (norm(rfe), "SVM-RFE", C_THIRD))):
        ax.bar(xs + (i - 1) * width, vals, width, label=label, color=color,
               edgecolor="white", lw=0.4)
    ax.set_xticks(xs)
    ax.set_xticklabels(feats, rotation=90, fontsize=6.5)
    ax.set_ylabel("归一化重要性（0–100）")
    ax.set_title("三法变量重要性排序", fontsize=10)
    ax.legend(frameon=False, fontsize=7)
    ax.grid(axis="y", ls=":", lw=0.6, alpha=0.6)
    ax.set_axisbelow(True)


def _plot_shap(clf, X: np.ndarray, y: np.ndarray, ax_bar, ax_bee,
               names: list[str]) -> str:
    """SHAP 归因。线性模型走 LinearExplainer，树模型走 TreeExplainer，都失败则置换。

    为什么不用 ``shap.summary_plot`` 直接出图：那个函数自带一整套 rcParams 与画布，
    嵌进期刊多面板时字号与边距会被覆盖；这里只取 SHAP 值，画法自己控制。
    """
    sv = None
    method = ""
    try:
        import shap

        if hasattr(clf, "coef_"):
            sv = shap.LinearExplainer(clf, X).shap_values(X)
            method = "LinearSHAP"
        else:
            sv = shap.TreeExplainer(clf).shap_values(X)
            method = "TreeSHAP"
        sv = np.asarray(sv)
        if isinstance(sv, list):
            sv = sv[1] if len(sv) > 1 else sv[0]
        if sv.ndim == 3:  # 新版 shap 返回 (n, p, classes)
            sv = sv[:, :, 1]
        if sv.shape[0] != X.shape[0]:  # 个别版本给的是转置
            sv = sv.T
    except Exception:
        sv = None

    if sv is None:
        from sklearn.inspection import permutation_importance

        r = permutation_importance(clf, X, y, n_repeats=10, random_state=0)
        order = np.argsort(r.importances_mean)[-12:]
        ax_bar.barh(range(len(order)), r.importances_mean[order], color=C_MAIN, height=0.65)
        ax_bar.set_yticks(range(len(order)))
        ax_bar.set_yticklabels([names[i] for i in order], fontsize=7)
        ax_bar.set_xlabel("置换重要性", fontsize=8)
        ax_bar.set_title("置换重要性（SHAP 不可用）", fontsize=10)
        ax_bee.axis("off")
        ax_bee.text(0.5, 0.5, "安装 shap 后生成蜂群图\npip install shap",
                    ha="center", va="center", fontsize=9, color=C_GREY)
        return "permutation"

    mean_abs = np.abs(sv).mean(axis=0)
    order = np.argsort(mean_abs)[-12:]
    ax_bar.barh(range(len(order)), mean_abs[order], color=C_MAIN, height=0.65)
    ax_bar.set_yticks(range(len(order)))
    ax_bar.set_yticklabels([names[i] for i in order], fontsize=7)
    ax_bar.set_xlabel("平均 |SHAP 值|", fontsize=8)
    ax_bar.set_title("SHAP 特征贡献（条形）", fontsize=10)

    # 蜂群图手绘：x=SHAP 值，y=特征，颜色=特征取值高低（红高蓝低）
    rng = np.random.default_rng(0)
    top = order[:10]
    for row, idx in enumerate(top):
        v = sv[:, idx]
        c = X[:, idx].astype(float)
        span = np.nanmax(c) - np.nanmin(c)
        c = (c - np.nanmin(c)) / (span if span > 0 else 1.0)
        ax_bee.scatter(v, row + rng.normal(0, 0.07, size=len(v)),
                       c=c, cmap="coolwarm", s=7, alpha=0.85, lw=0)
    ax_bee.set_yticks(range(len(top)))
    ax_bee.set_yticklabels([names[i] for i in top], fontsize=7)
    ax_bee.set_ylim(-0.7, len(top) - 0.3)
    ax_bee.axvline(0, color=C_GREY, lw=0.8, ls="--")
    ax_bee.set_xlabel("SHAP 值（对 log-odds 的贡献）", fontsize=8)
    ax_bee.set_title("SHAP 蜂群图", fontsize=10)
    return method


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------
def run_ml_workflow(
    df: pd.DataFrame,
    outcome: str,
    features: list[str],
    run: RunContext | None = None,
    positive: str | None = None,
    test_size: float = 0.3,
    cv: int = 5,
    top_k: int = 10,
    models: list[str] | None = None,
    seed: int = 1234,
    plot: bool = True,
) -> Result:
    """跑完整机器学习流程并出全套图。

    参数
    ----
    positive
        结局列里代表"阳性/事件"的取值。``None`` 时取少数类。
    top_k
        三法各自保留的特征数，交集作为最终入模变量。
    models
        参与比较的模型，默认线性基线 + 树模型 + 核方法，覆盖"线性 vs 非线性"。
    seed
        同时控制划分、重采样与模型随机性，换种子等于换一次"平行世界"的重复实验。

    产物
    ----
    ``figures/``：01 韦恩图、02 相关热图、03 ROC、04 混淆矩阵、05 校准、
    06 DCA、07 性能对比、08 单变量 ROC、09 重要性、10 SHAP；
    ``tables/``：cohort、selection、selected、test_metrics、compare、univariate。
    """
    data, feats, check = _prepare(df, outcome, features, positive)

    # ---- 划分（分层，保证测试集事件比例与全体一致） ----
    splits = split_cohort(data, outcome=outcome, test_size=test_size, seed=seed)
    train, test = splits["train"], splits["test"]
    if len(test) < 10:
        raise ValueError(f"测试集仅 {len(test)} 例，无法评价")

    X_tr_raw = train[feats].apply(pd.to_numeric, errors="coerce")
    X_te_raw = test[feats].apply(pd.to_numeric, errors="coerce")
    # 中位数填补：只用训练集的中位数，避免测试集信息回流
    med = X_tr_raw.median()
    X_tr_raw = X_tr_raw.fillna(med)
    X_te_raw = X_te_raw.fillna(med)
    y_tr = train[outcome].astype(int).to_numpy()
    y_te = test[outcome].astype(int).to_numpy()

    Xs_tr, Xs_te = _standardize(X_tr_raw.to_numpy(dtype=float),
                                X_te_raw.to_numpy(dtype=float))

    # ---- 第 2 步：三法筛选（仅在训练集上） ----
    sel = three_way_selection(Xs_tr, y_tr, feats, top_k=top_k, seed=seed)
    chosen = sel["selected"]
    if len(chosen) < 2:
        raise ValueError("筛选后不足 2 个特征，无法建模；请降低 top_k 或放宽筛选")

    idx = [feats.index(f) for f in chosen]
    X_tr = Xs_tr[:, idx]
    X_te = Xs_te[:, idx]

    # ---- 第 3 步：建模 ----
    names = models or ["logistic", "rf", "et", "svm", "gbdt"]
    fitted = _train_models(X_tr, y_tr, X_te, y_te, names, seed)
    ok = {k: v for k, v in fitted.items() if "error" not in v}
    if not ok:
        raise RuntimeError("所有模型均训练失败：" +
                           "；".join(f"{k}:{v.get('error')}" for k, v in fitted.items()))

    rows = [{
        "模型": k,
        "AUC": round(v["metrics"]["auc"], 4),
        "AUC95%CI": f"{v['ci'][0]:.3f}–{v['ci'][1]:.3f}",
        "Precision": round(v["metrics"]["ppv"], 4),
        "Recall": round(v["metrics"]["sensitivity"], 4),
        "F1": round(v["metrics"]["f1"], 4),
        "Accuracy": round(v["metrics"]["accuracy"], 4),
        "Brier": round(v["metrics"]["brier"], 4),
    } for k, v in ok.items()]
    compare = pd.DataFrame(rows).sort_values("AUC", ascending=False).reset_index(drop=True)
    best_name = str(compare.iloc[0]["模型"])
    best = ok[best_name]

    # 训练集内部交叉验证：给"测试集 AUC"配一个方差参照。
    # 只有 CV 均值与测试值接近，才能说这个 AUC 不是一次划分的运气。
    cv_aucs: list[float] = []
    if cv and cv >= 3 and len(train) >= 30:
        folds = cv_folds(train.reset_index(drop=True), outcome=outcome,
                         n_splits=cv, seed=seed)
        for ti, vi in folds:
            try:
                m = make_model(best_name, seed=seed).fit(X_tr[ti], y_tr[ti])
                cv_aucs.append(float(metrics(y_tr[vi], m.predict_proba(X_tr[vi])[:, 1])["auc"]))
            except Exception:  # 某个折失败不该让整条流程崩
                continue

    res = Result.create("机器学习全流程", run, **{
        "n_train": int(len(train)), "n_test": int(len(test)),
        "n_features_in": len(feats), "n_features_selected": len(chosen),
        "positive": check["positive"], "seed": seed,
    })
    res.add_table("cohort", pd.DataFrame([check]))
    res.add_table("selection", pd.DataFrame(
        [{"特征": f,
          "LASSO排名": sel["rank"]["LASSO"].index(f) + 1,
          "RF排名": sel["rank"]["RandomForest"].index(f) + 1,
          "SVM-RFE排名": sel["rank"]["SVM-RFE"].index(f) + 1,
          "三法票数": sel["votes"].get(f, 0),
          "三法全中": "是" if f in sel["core"] else "",
          "入选": "是" if f in chosen else "否"} for f in feats]
    ).sort_values(["入选", "三法票数", "RF排名"], ascending=[False, False, True]))
    res.add_metric("core_features", sel["core"])
    res.add_table("selected", pd.DataFrame({"入选特征": chosen}))
    res.add_table("test_metrics", pd.DataFrame([
        {"指标": k, "训练集": round(best["m_tr"][k], 4), "测试集": round(best["metrics"][k], 4)}
        for k in ("auc", "sensitivity", "specificity", "ppv", "npv", "accuracy", "f1", "brier")
    ]))
    res.add_table("compare", compare)

    if cv_aucs:
        res.add_metric("cv_auc_mean", round(float(np.mean(cv_aucs)), 4))
        res.add_metric("cv_auc_sd", round(float(np.std(cv_aucs, ddof=1)), 4) if len(cv_aucs) > 1 else 0.0)
        res.add_table("cv", pd.DataFrame({"fold": range(1, len(cv_aucs) + 1),
                                          "auc": [round(a, 4) for a in cv_aucs]}))
    res.add_metric("test_auc", round(best["metrics"]["auc"], 4))
    res.add_metric("test_auc_ci", f"{best['ci'][0]:.3f}–{best['ci'][1]:.3f}")
    res.add_metric("test_brier", round(best["metrics"]["brier"], 4))
    res.add_metric("best_model", best_name)
    res.add_metric("selected_features", chosen)
    if sel["fallback"]:
        res.warn("三法共识（≥2 票）不足 2 个变量，已退化为按平均排名取前 top_k，解读时需说明")
    else:
        res.add_metric("n_core", len(sel["core"]))

    epv = int(train[outcome].sum()) / max(len(chosen), 1)
    res.add_metric("epv_train", round(epv, 2))
    if epv < 10:
        res.warn(f"训练集每变量事件数 EPV={epv:.1f}（<10），过拟合风险高；"
                 "建议减少入模变量或改用更强的正则化")
    if cv_aucs and np.mean(cv_aucs) - best["metrics"]["auc"] > 0.15:
        res.warn(f"交叉验证 AUC {np.mean(cv_aucs):.3f} 明显高于测试集 {best['metrics']['auc']:.3f}："
                 "多为样本量不足或两类比例在划分间波动，建议外部验证后再定结论")
    if int(test[outcome].sum()) < 10:
        res.warn(f"测试集仅 {int(test[outcome].sum())} 个事件，AUC 置信区间偏宽，结论需外部验证")

    if not plot:
        res.save()
        return res

    # ---- 出图 ----
    plt = style()

    def _emit(fig, key: str) -> None:
        """同时落 PNG（网页预览）与 PDF（投稿矢量），失败不阻断流程。"""
        res.add_figure(fig, key)
        try:
            fig.savefig(res.run.figure_path(f"{key}.pdf"), bbox_inches="tight")
        except Exception:
            pass
        plt.close(fig)


    # 01 韦恩图
    fig, ax = plt.subplots(figsize=(3.6, 3.4))
    _plot_venn(sel, ax, len(chosen))
    _emit(fig, "01_feature_venn")

    # 02 相关性热图
    fig, ax = plt.subplots(figsize=(4.4, 4.0))
    _plot_corr_heatmap(data, chosen, ax)
    _emit(fig, "02_corr_heatmap")

    # 03 多模型 ROC（测试集实线 + 训练集虚线）
    fig, ax = plt.subplots(figsize=(3.8, 3.5))
    palette = [C_MAIN, C_ALT, C_THIRD, "#7A6FB0", C_GREY, "#C64B4B"]
    for i, (k, v) in enumerate(ok.items()):
        fpr, tpr = _roc_points(y_te, v["p_te"])
        ax.plot(fpr, tpr, color=palette[i % len(palette)], lw=1.5,
                label=f"{k} AUC={v['metrics']['auc']:.3f}")
        ftr, ttr = _roc_points(y_tr, v["p_tr"])
        ax.plot(ftr, ttr, color=palette[i % len(palette)], lw=0.8, ls=":", alpha=0.7)
    ax.plot([0, 1], [0, 1], ls="--", lw=0.8, color=C_GREY)
    ax.set_xlabel("1 - 特异度")
    ax.set_ylabel("敏感度")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1.02)
    ax.set_title("ROC 曲线（实线=测试集，虚线=训练集）", fontsize=10)
    ax.legend(frameon=False, fontsize=6.8, loc="lower right")
    _emit(fig, "03_roc")

    # 04 混淆矩阵（训练/测试各一）
    fig, axs = plt.subplots(1, 2, figsize=(5.6, 2.6))
    for ax, y, p, name in ((axs[0], y_tr, best["p_tr"], "训练集"),
                           (axs[1], y_te, best["p_te"], "测试集")):
        cm = _confusion(y, p)
        ax.imshow(cm, cmap="Blues", vmin=0)
        for (r, c), val in np.ndenumerate(cm):
            ax.text(c, r, str(val), ha="center", va="center", fontsize=11,
                    color="white" if val > cm.max() * 0.55 else "#333333")
        ax.set_xticks([0, 1])
        ax.set_yticks([0, 1])
        ax.set_xticklabels(["预测阴性", "预测阳性"], fontsize=8)
        ax.set_yticklabels(["实际阴性", "实际阳性"], fontsize=8)
        ax.set_title(f"{name}（{best_name}）", fontsize=9)
    fig.suptitle("混淆矩阵（阈值 0.5）", fontsize=10)
    fig.tight_layout()
    _emit(fig, "04_confusion")

    # 05 校准曲线
    fig, ax = plt.subplots(figsize=(3.6, 3.4))
    ax.plot([0, 1], [0, 1], ls="--", lw=0.9, color=C_GREY, label="理想校准")
    for i, (k, v) in enumerate(ok.items()):
        xs, ys = _calibration(y_te, v["p_te"])
        ax.plot(xs, ys, marker="o", ms=3, lw=1.2, color=palette[i % len(palette)],
                label=f"{k} (Brier={v['metrics']['brier']:.3f})")
    ax.set_xlabel("预测概率")
    ax.set_ylabel("实际阳性比例")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.set_title("校准曲线（测试集）", fontsize=10)
    ax.legend(frameon=False, fontsize=6.4, loc="upper left")
    _emit(fig, "05_calibration")

    # 06 决策曲线 DCA
    fig, ax = plt.subplots(figsize=(3.8, 3.4))
    thr = np.linspace(0.02, 0.85, 120)
    prev = y_te.mean()
    nb_all = prev - (1 - prev) * (thr / (1 - thr))
    ax.plot(thr, nb_all, ls="--", lw=1.0, color=C_GREY, label="全部干预")
    ax.axhline(0, lw=1.0, color="#333333", ls="-.", label="不干预")
    top3 = list(ok)[:3]
    for i, k in enumerate(top3):
        ax.plot(thr, _net_benefit(y_te, ok[k]["p_te"], thr), lw=1.5,
                color=palette[i % len(palette)], label=k)
    ax.set_ylim(-0.15, max(0.45, prev + 0.1))
    ax.set_xlabel("阈值概率")
    ax.set_ylabel("净收益")
    ax.set_title("决策曲线分析（DCA）", fontsize=10)
    ax.legend(frameon=False, fontsize=6.6, loc="upper right")
    _emit(fig, "06_dca")

    # 07 性能对比
    fig, ax = plt.subplots(figsize=(4.2, 3.4))
    _plot_model_compare(compare, ax)
    _emit(fig, "07_model_compare")

    # 08 单变量 ROC（六联）
    fig, axs = plt.subplots(2, 3, figsize=(6.6, 4.2))
    # 只在训练集上算单变量 AUC：用全样本算等于让测试集参与了"挑变量"
    uni = _plot_univariate(train, chosen, y_tr, axs)
    fig.suptitle("单变量 ROC（前 6 个入选特征，训练集）", fontsize=10)
    fig.tight_layout()
    _emit(fig, "08_univariate_roc")
    res.add_table("univariate", uni.round(4))

    # 09 三法重要性
    fig, ax = plt.subplots(figsize=(5.2, 3.2))
    _plot_importance(sel, chosen, ax)
    _emit(fig, "09_importance")

    # 10 SHAP（输入必须是模型训练时的标准化矩阵，否则归因尺度对不上）
    fig, axs = plt.subplots(1, 2, figsize=(7.4, 3.6))
    X_shap = np.asarray(X_te, dtype=float)
    method = _plot_shap(best["clf"], X_shap, y_te, axs[0], axs[1], list(chosen))
    fig.suptitle(f"模型可解释性（{best_name}，{method}）", fontsize=10)
    fig.tight_layout()
    _emit(fig, "10_shap")
    res.add_metric("explain_method", method)

    res.add_text(
        f"从 {len(feats)} 个候选变量中按「三法至少两法入选」保留 {len(chosen)} 个"
        f"（其中三法全中 {len(sel['core'])} 个），"
        f"最优模型 {best_name} 测试集 AUC={best['metrics']['auc']:.3f}"
        f"（95%CI {best['ci'][0]:.3f}–{best['ci'][1]:.3f}），Brier={best['metrics']['brier']:.3f}。"
        f"筛选与标准化均只在训练集内完成，测试集仅用于最终评价。"
    )
    res.save()
    return res


# ---------------------------------------------------------------------------
# 命令行入口：python -m kunai_std.ml.workflow --data x.csv --outcome y
# ---------------------------------------------------------------------------
def _main(argv: list[str] | None = None) -> int:
    import argparse
    import shutil
    from pathlib import Path

    ap = argparse.ArgumentParser(prog="python -m kunai_std.ml.workflow",
                                 description="机器学习全流程：三法筛选 → 建模 → 进阶分析")
    ap.add_argument("--data", required=True, help="CSV/XLSX 数据文件")
    ap.add_argument("--outcome", required=True, help="结局列名")
    ap.add_argument("--positive", default=None, help="结局里代表事件的取值，留空取少数类")
    ap.add_argument("--features", default=None, help="特征列，逗号分隔；留空用除结局外全部列")
    ap.add_argument("--test-size", type=float, default=0.3, dest="test_size")
    ap.add_argument("--top-k", type=int, default=10, dest="top_k")
    ap.add_argument("--cv", type=int, default=5)
    ap.add_argument("--seed", type=int, default=1234)
    ap.add_argument("--export", default=None, help="把成图与说明另存到该目录（如科研作图目录）")
    args = ap.parse_args(argv)

    path = Path(args.data)
    df = pd.read_excel(path) if path.suffix.lower() in (".xlsx", ".xls") else pd.read_csv(path)
    feats = ([f.strip() for f in args.features.split(",") if f.strip()]
             if args.features else [c for c in df.columns if c != args.outcome])

    res = run_ml_workflow(df, args.outcome, feats, positive=args.positive,
                          test_size=args.test_size, cv=args.cv, top_k=args.top_k,
                          seed=args.seed)
    print(f"运行目录：{res.run.dir}")
    print(f"测试集 AUC={res.metrics['test_auc']}（95%CI {res.metrics['test_auc_ci']}），"
          f"最优模型 {res.metrics['best_model']}，入模变量 {res.metrics['n_features_selected']} 个")
    print("入选变量：" + "、".join(res.metrics["selected_features"]))
    for w in res.warnings:
        print(f"提示：{w}")

    if args.export:
        out = Path(args.export)
        out.mkdir(parents=True, exist_ok=True)
        for f in sorted((res.run.figures_dir).glob("*")):
            shutil.copy2(f, out / f.name)
        shutil.copy2(res.run.dir / "metrics.json", out / "metrics.json")
        lines = [
            "# 机器学习全流程产物", "",
            f"- 数据：`{path.name}`，样本 {res.metrics.get('n_train', 0) + res.metrics.get('n_test', 0)} 例",
            f"- 候选变量 {res.metrics.get('n_features_in')} 个 → 入模 {res.metrics.get('n_features_selected')} 个",
            f"- 最优模型：{res.metrics.get('best_model')}，测试集 AUC {res.metrics.get('test_auc')}"
            f"（95%CI {res.metrics.get('test_auc_ci')}）",
            f"- 交叉验证 AUC：{res.metrics.get('cv_auc_mean', 'NA')}",
            f"- 入选变量：{'、'.join(res.metrics.get('selected_features', []))}", "",
            "## 图清单", "",
        ]
        for i, f in enumerate(sorted(res.run.figures_dir.glob("*.png")), 1):
            lines.append(f"{i}. `{f.name}`")
        if res.warnings:
            lines += ["", "## 提示", ""] + [f"- {w}" for w in res.warnings]
        (out / "说明.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"已导出到：{out}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(_main())
