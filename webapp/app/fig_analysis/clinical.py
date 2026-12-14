"""回归、特征选择、交叉验证与非负分解。"""
import numpy as np
import pandas as pd
from scipy.optimize import nnls
from scipy.special import expit
from scipy.stats import linregress, t
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import LeaveOneOut, StratifiedKFold, cross_val_predict, train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


def interval(x, y, ax):
    if x.shape[1] != 1 or np.ptp(x[:, 0]) == 0:
        raise ValueError("预测区间需要一个有变异的连续自变量")
    x = x[:, 0]
    fit = linregress(x, y)
    grid = np.linspace(min(x), max(x), 60)
    pred = fit.intercept + fit.slope * grid
    variance = np.sum((y - fit.intercept - fit.slope * x)**2) / (len(x)-2)
    leverage = 1/len(x) + (grid-x.mean())**2 / np.sum((x-x.mean())**2)
    half = t.ppf(.975, len(x)-2) * np.sqrt(variance * (1 + leverage))
    ax.scatter(x, y, alpha=.35, s=14)
    ax.fill_between(grid, pred-half, pred+half, alpha=.18)
    ax.plot(grid, pred)
    return f"一元线性回归 · 个体 95% 预测区间 · R² = {fit.rvalue**2:.3f}", {
        "预测区间": pd.DataFrame(dict(x=grid, prediction=pred, lower=pred-half, upper=pred+half))}


def wqs(x, y, features, ax):
    # 正向高斯 WQS 的约束最小二乘等价于非负系数归一化，截距不惩罚。
    train, valid = train_test_split(np.arange(len(y)), test_size=.4, random_state=42)
    cuts = np.quantile(x[train], [.25, .5, .75], axis=0)
    q = (x[:, None, :] > cuts).sum(axis=1)
    rng = np.random.default_rng(42)
    weights = []
    for _ in range(100):
        idx = rng.choice(train, len(train))
        coef, _ = nnls(q[idx]-q[idx].mean(axis=0), y[idx]-y[idx].mean())
        if coef.sum() > 0:
            weights.append(coef / coef.sum())
    if not weights:
        raise ValueError("正向 WQS 的训练权重均为零，请检查暴露方向")
    w = np.mean(weights, axis=0)
    index = q[valid] @ w
    fit = linregress(index, y[valid])
    ax.barh(features, w)
    ax.axvline(1/len(w), ls="--", color="#b64a65")
    ax.set_xlabel("Weight")
    return f"正向四分位 WQS · {len(weights)} 次有效重抽样 · 验证集 β = {fit.slope:.4g}，P = {fit.pvalue:.4g}", {
        "权重": pd.DataFrame({"feature": features, "weight": w}),
        "验证集": pd.DataFrame({"row": valid+1, "WQS": index, "y": y[valid]}),
        "回归": pd.DataFrame([fit._asdict()])}


def decompose(df, ax, signatures=False):
    from sklearn.decomposition import NMF
    x = df.drop(columns="sample")
    values = x.to_numpy(float)
    if min(values.shape) < 2:
        raise ValueError("至少需要两个样本和两个特征")
    if df["sample"].duplicated().any() or (values < 0).any() or np.linalg.matrix_rank(values) < 2:
        raise ValueError("样本须唯一，矩阵须非负且秩至少为 2")
    if signatures:
        import re
        if len(x.columns) != 96 or not all(re.fullmatch(r"[ACGT]\[(C>[AGT]|T>[ACG])\][ACGT]", c) for c in x):
            raise ValueError("需提供 96 个不同的 SBS96 通道，例如 A[C>A]A")
    model = NMF(n_components=2, init="nndsvda", random_state=42, max_iter=3000)
    scores = model.fit_transform(values)
    norms = model.components_.sum(axis=1)
    if min(norms) <= 0:
        raise ValueError("存在退化成分，请检查输入矩阵")
    scores *= norms
    names = ["C1", "C2"]
    exposures = pd.DataFrame(scores, columns=names)
    exposures.insert(0, "sample", df["sample"])
    profiles = pd.DataFrame((model.components_ / norms[:, None]).T, columns=names)
    profiles.insert(0, "feature", x.columns)
    exposures.head(25).set_index("sample").plot.bar(stacked=True, ax=ax, rot=45, width=.78)
    ax.set_ylabel("Component contribution")
    rel = model.reconstruction_err_ / np.linalg.norm(values)
    return f"NMF · 2 个成分 · 相对重构误差 {rel:.2%} · 图示前 25 例", {"样本贡献": exposures, "特征谱": profiles}


def combinations(x, y, ax):
    from sklearn.base import clone
    from sklearn.svm import SVC
    from sklearn.feature_selection import SelectKBest, f_classif
    from sklearn.neighbors import KNeighborsClassifier
    from sklearn.tree import DecisionTreeClassifier
    from sklearn.naive_bayes import GaussianNB
    from sklearn.discriminant_analysis import LinearDiscriminantAnalysis
    from sklearn.ensemble import RandomForestClassifier, ExtraTreesClassifier
    from sklearn.linear_model import RidgeClassifier

    models = {
        "Logistic": LogisticRegression(), "Ridge": RidgeClassifier(),
        "LDA": LinearDiscriminantAnalysis(solver="lsqr", shrinkage="auto"),
        "GaussianNB": GaussianNB(), "RBF-SVM": SVC(), "Linear-SVM": SVC(kernel="linear"),
        "KNN": KNeighborsClassifier(n_neighbors=5), "Tree": DecisionTreeClassifier(random_state=42),
        "Forest": RandomForestClassifier(n_estimators=30, random_state=42),
        "ExtraTrees": ExtraTreesClassifier(n_estimators=30, random_state=42),
    }
    from sklearn.model_selection import cross_val_score
    cv = StratifiedKFold(3, shuffle=True, random_state=42)
    results = []
    for name, model in models.items():
        for k in range(1, 11):
            # 特征筛选及尺度变换严格位于折内。小特征集也保留 10 个不同的模型设置。
            params = {
                "Logistic": ("C", k/5), "Ridge": ("alpha", k/5),
                "LDA": ("shrinkage", k/10), "GaussianNB": ("var_smoothing", 10.**(-k)),
                "RBF-SVM": ("C", k/5), "Linear-SVM": ("C", k/5),
                "KNN": ("n_neighbors", k), "Tree": ("max_depth", k),
                "Forest": ("max_depth", k), "ExtraTrees": ("max_depth", k),
            }
            param, val = params[name]
            estimator = clone(model).set_params(**{param: val})
            count = int(np.ceil(x.shape[1]*k/10))
            pipeline = make_pipeline(StandardScaler(), SelectKBest(f_classif, k=count), estimator)
            scores = cross_val_score(pipeline, x, y, cv=cv, scoring="roc_auc", error_score="raise")
            results.append([name, count, param, val, scores.mean(), scores.std()])
    baseline = make_pipeline(StandardScaler(), LogisticRegression(C=.01))
    scores = cross_val_score(baseline, x, y, cv=cv, scoring="roc_auc", error_score="raise")
    results.append(["Logistic baseline", x.shape[1], "C", .01, scores.mean(), scores.std()])
    table = pd.DataFrame(results, columns=["model", "features", "param", "value", "AUC", "SD"])
    table = table.sort_values("AUC", ascending=False)
    top = table.head(10).iloc[::-1]
    labels = [f"{r.model} · {r.param}={r.value:g}" for r in top.itertuples()]
    ax.barh(labels, top.AUC, xerr=top.SD, capsize=3)
    ax.set_xlabel("3-fold AUC ± SD")
    return f"101 组模型与特征配置 · 三折交叉验证 · 最高平均 AUC {table.AUC.max():.3f} · 图示前 10", {"模型比较": table}


def nomogram(x, y, names, ax):
    model = make_pipeline(StandardScaler(), LogisticRegression()).fit(x, y)
    z = model[0].transform(x)
    slopes = model[1].coef_[0]
    effects = slopes * z
    lo = effects.min(axis=0)
    scale = np.ptp(effects, axis=0).max()/100
    if scale == 0:
        raise ValueError("回归系数均为零")
    points = (effects-lo)/scale
    intercept = model[1].intercept_[0] + lo.sum()
    total = points.max(axis=0).sum()
    for i, name in enumerate(names):
        ticks = np.linspace(0, points[:, i].max(), 5) if points[:, i].max() > 1 else [0]
        ax.plot(ticks, [i+2]*len(ticks), "|-", ms=9)
        limits = sorted([x[:, i].min(), x[:, i].max()], reverse=slopes[i]<0)
        for pos, val in zip(ticks, np.linspace(*limits, len(ticks))):
            ax.text(pos, i+2.2, f"{val:.2g}", ha="center", fontsize=8)
    grid = np.linspace(0, total, 7)
    risk = expit(intercept + scale * grid)
    for i, labels in enumerate([risk, grid]):
        ax.plot(grid/total*100, [i]*len(grid), "|-", color="#364e67")
        for pos, label in zip(grid/total*100, labels):
            ax.text(pos, i+.2, f"{label:.3g}", ha="center", fontsize=8)
    ax.set_yticks(range(len(names)+2), ["Risk", "Total points", *names])
    ax.set_ylim(-.35, len(names)+1.8)
    ax.xaxis.tick_top()
    frame = pd.DataFrame(points, columns=names)
    frame["total_points"] = points.sum(axis=1)
    frame["risk"] = expit(intercept + scale*points.sum(axis=1))
    return "标准化 Logistic 列线图 · 按各变量分值之和换算预测概率", {"各样本分值": frame,
            "总分换算": pd.DataFrame({"points": grid, "risk": risk})}


def run(key, df, ax):
    if key == "nmf":
        return decompose(df, ax)
    y = df["y"].to_numpy(float)
    features = df.drop(columns="y")
    names = list(features)
    x = features.to_numpy(float)
    if len(y) < 16 or not names or len(names) > 80 or np.ptp(y) == 0 or (np.ptp(x, axis=0) == 0).any():
        raise ValueError("至少 16 行，需 1–80 个有变异的特征及有变异的 y")
    if key == "pred_interval":
        ax.set(xlabel=names[0], ylabel="y")
        return interval(x, y, ax)
    if key == "wqs":
        return wqs(x, y, names, ax)
    if set(y) != {0, 1} or min(np.bincount(y.astype(int))) < 3:
        raise ValueError("y 须为 0/1 且各至少 3 例")
    if key == "ml_combo":
        return combinations(x, y, ax)
    if key == "bio_nomogram":
        return nomogram(x, y, names, ax)
    if key == "multi_cal":
        from sklearn.calibration import calibration_curve
        if x.min() < 0 or x.max() > 1:
            raise ValueError("各模型的预测概率须在 0–1 之间")
        tables = {}
        ax.plot([0, 1], [0, 1], "--", color="#94a3b8")
        for name, prob in zip(names, x.T):
            obs, pred = calibration_curve(y, prob, n_bins=10, strategy="quantile")
            ax.plot(pred, obs, "o-", label=name)
            tables[name] = pd.DataFrame({"predicted": pred, "observed": obs})
        ax.legend()
        ax.set(xlabel="Mean prediction", ylabel="Observed fraction")
        return f"{len(names)} 个模型 · 按预测概率分位数分箱", tables
    if key == "boruta":
        from boruta import BorutaPy
        from sklearn.ensemble import RandomForestClassifier
        forest = RandomForestClassifier(max_depth=5, class_weight="balanced", random_state=42)
        fit = BorutaPy(forest, n_estimators=80, random_state=42, max_iter=40).fit(x, y)
        med = np.nanmedian(fit.importance_history_[1:], axis=0)
        ax.barh(names, med, color=np.where(fit.support_, "#178576", "#a7bad1"))
        ax.set_xlabel("Median importance")
        return f"Boruta · 确认 {fit.support_.sum()} 项 · 待定 {fit.support_weak_.sum()} 项", {
            "选择结果": pd.DataFrame(dict(feature=names, rank=fit.ranking_, confirmed=fit.support_,
                                       tentative=fit.support_weak_, importance=med))}
    model = make_pipeline(StandardScaler(), LogisticRegression())
    if key == "leave_one_out":
        prob = cross_val_predict(model, x, y, cv=LeaveOneOut(), method="predict_proba")[:, 1]
        ax.scatter(np.arange(len(y))+1, y-prob, c=y, cmap="coolwarm")
        ax.axhline(0, ls="--")
        ax.set(xlabel="Held-out row", ylabel="Observed – predicted")
        return f"留一验证 · AUC = {roc_auc_score(y, prob):.3f}", {
            "逐例预测": pd.DataFrame(dict(row=np.arange(len(y))+1, y=y, probability=prob, residual=y-prob))}
    model.fit(x, y)
    base = model.predict_proba(x)[:, 1]
    delta = []
    for j in range(len(names)):
        shifted = x.copy()
        shifted[:, j] += x[:, j].std()
        delta.append((model.predict_proba(shifted)[:, 1] - base).mean())
    ax.barh(names, delta)
    ax.set_xlabel("Mean probability change")
    return "Logistic 回归 · 每次将一个变量提高 1 个标准差，计算平均概率变化", {
        "敏感性": pd.DataFrame(dict(feature=names, delta=delta))}
