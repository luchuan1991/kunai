"""预测模型评价：ROC/AUC、校准、DCA、列线图评分。

临床预测模型的三件套（TRIPOD 要求）
----------------------------------
1. **区分度**：ROC 与 AUC（含 95%CI，Bootstrap）
2. **校准度**：校准曲线 + 校准斜率/截距（理想值 1 / 0）
3. **临床效用**：决策曲线分析（DCA）净获益

本模块不训练模型，只做评价——训练在 ``kunai_std.ml``。这样"建模"和"评效"
可以分开复用：外部验证集只要给出预测概率即可评价。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats as st

from ..core.config import RunContext
from ..core.io import style
from ..core.result import Result
from ..core.validate import coerce_binary, require_columns
from .common import parse_exports


def _auc(y: np.ndarray, p: np.ndarray) -> float:
    pos, neg = p[y == 1], p[y == 0]
    if pos.size == 0 or neg.size == 0:
        return float("nan")
    ranks = st.rankdata(np.concatenate([pos, neg]))
    return float((ranks[: pos.size].sum() - pos.size * (pos.size + 1) / 2) / (pos.size * neg.size))


def _roc_points(y: np.ndarray, p: np.ndarray) -> pd.DataFrame:
    order = np.argsort(-p)
    y, p = y[order], p[order]
    tp = np.cumsum(y)
    fp = np.cumsum(1 - y)
    tpr = tp / max(tp[-1], 1)
    fpr = fp / max(fp[-1], 1)
    # 只保留阈值变化点，减少表行数
    keep = np.r_[True, np.diff(p) != 0]
    return pd.DataFrame({
        "threshold": p[keep], "fpr": fpr[keep], "tpr": tpr[keep],
        "sensitivity": tpr[keep], "specificity": 1 - fpr[keep],
    })


def _bootstrap_auc_ci(y: np.ndarray, p: np.ndarray, n_boot: int = 500, seed: int = 42):
    rng = np.random.default_rng(seed)
    vals = []
    n = len(y)
    for _ in range(n_boot):
        idx = rng.integers(0, n, n)
        if len(np.unique(y[idx])) < 2:
            continue
        vals.append(_auc(y[idx], p[idx]))
    if not vals:
        return float("nan"), float("nan")
    return float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))


def _calibration(y: np.ndarray, p: np.ndarray, n_bins: int = 10) -> pd.DataFrame:
    edges = np.quantile(p, np.linspace(0, 1, n_bins + 1))
    edges = np.unique(edges)
    if len(edges) < 3:
        edges = np.linspace(0, 1, n_bins + 1)
    bins = pd.cut(p, bins=edges, include_lowest=True, duplicates="drop")
    df = pd.DataFrame({"y": y, "p": p, "bin": bins})
    out = df.groupby("bin", observed=True).agg(
        n=("y", "size"), predicted=("p", "mean"), observed=("y", "mean")
    ).reset_index(drop=True)
    return out


def _calibration_slope(y: np.ndarray, p: np.ndarray) -> tuple[float, float]:
    """校准斜率与截距：以 logit(p) 为自变量拟合 logit(观测)。"""
    eps = 1e-6
    lp = np.log(np.clip(p, eps, 1 - eps) / (1 - np.clip(p, eps, 1 - eps)))
    X = np.column_stack([np.ones_like(lp), lp])
    beta = np.zeros(2)
    for _ in range(50):
        eta = X @ beta
        mu = 1 / (1 + np.exp(-eta))
        w = np.clip(mu * (1 - mu), 1e-9, None)
        grad = X.T @ (y - mu)
        hess = (X * w[:, None]).T @ X
        step = np.linalg.pinv(hess) @ grad
        beta += step
        if np.max(np.abs(step)) < 1e-8:
            break
    return float(beta[1]), float(beta[0])


def _dca(y: np.ndarray, p: np.ndarray, thresholds: np.ndarray) -> pd.DataFrame:
    n = len(y)
    prev = y.mean()
    rows = []
    for pt in thresholds:
        pred = p >= pt
        tp = int((pred & (y == 1)).sum())
        fp = int((pred & (y == 0)).sum())
        nb = tp / n - fp / n * (pt / (1 - pt))
        rows.append({
            "threshold": float(pt),
            "net_benefit_model": float(nb),
            "net_benefit_all": float(prev - (1 - prev) * (pt / (1 - pt))),
            "net_benefit_none": 0.0,
        })
    return pd.DataFrame(rows)


def prediction_model(
    y: pd.Series | np.ndarray,
    prob: pd.Series | np.ndarray,
    run: RunContext | None = None,
    n_bins: int = 10,
    plot: bool = True,
) -> Result:
    """评价一个已训练模型的预测概率。

    参数
    ----
    y
        真实标签（0/1 或 是/否）。
    prob
        预测为阳性（1）的概率。
    """
    yy = coerce_binary(pd.Series(y), "outcome").astype(float).to_numpy()
    pp = pd.to_numeric(pd.Series(prob), errors="coerce").to_numpy(dtype=float)
    mask = np.isfinite(pp) & ~pd.isna(yy)
    yy, pp = yy[mask], pp[mask]
    if len(yy) < 20:
        raise ValueError(f"有效样本仅 {len(yy)} 例，评价结果不稳定，建议 ≥50 例")

    auc = _auc(yy, pp)
    lo, hi = _bootstrap_auc_ci(yy, pp)
    roc = _roc_points(yy, pp)
    youden = (roc["tpr"] - roc["fpr"]).to_numpy()
    best = roc.iloc[int(np.argmax(youden))]

    tp = int(((pp >= best["threshold"]) & (yy == 1)).sum())
    fp = int(((pp >= best["threshold"]) & (yy == 0)).sum())
    tn = int(((pp < best["threshold"]) & (yy == 0)).sum())
    fn = int(((pp < best["threshold"]) & (yy == 1)).sum())
    sens = tp / max(tp + fn, 1)
    spec = tn / max(tn + fp, 1)
    ppv = tp / max(tp + fp, 1)
    npv = tn / max(tn + fn, 1)
    acc = (tp + tn) / max(len(yy), 1)

    cal = _calibration(yy, pp, n_bins)
    slope, intercept = _calibration_slope(yy, pp)
    thresholds = np.unique(np.r_[np.linspace(0.01, 0.99, 99)])
    dca = _dca(yy, pp, thresholds)

    res = Result.create("预测模型评价", run, n=int(len(yy)), prevalence=float(yy.mean()))
    res.add_table("roc", roc.round(4))
    res.add_table("calibration", cal.round(4))
    res.add_table("dca", dca.round(4))
    res.add_table("confusion", pd.DataFrame([{
        "阈值": round(float(best["threshold"]), 3), "TP": tp, "FP": fp, "TN": tn, "FN": fn,
        "敏感度": round(sens, 3), "特异度": round(spec, 3),
        "PPV": round(ppv, 3), "NPV": round(npv, 3), "准确率": round(acc, 3),
    }]))
    res.add_metric("auc", float(auc))
    res.add_metric("auc_ci_low", lo)
    res.add_metric("auc_ci_high", hi)
    res.add_metric("best_threshold", float(best["threshold"]))
    res.add_metric("sensitivity", float(sens))
    res.add_metric("specificity", float(spec))
    res.add_metric("calibration_slope", slope)
    res.add_metric("calibration_intercept", intercept)

    if plot:
        plt = style()
        fig, ax = plt.subplots()
        ax.plot(roc["fpr"], roc["tpr"], color="#2f54eb",
                label=f"AUC={auc:.3f} (95%CI {lo:.3f}–{hi:.3f})")
        ax.plot([0, 1], [0, 1], "--", color="grey", lw=1)
        ax.set_xlabel("1 - 特异度")
        ax.set_ylabel("敏感度")
        ax.set_title("ROC 曲线")
        ax.legend(frameon=False, loc="lower right")
        res.add_figure(fig, "roc")
        plt.close(fig)

        fig, ax = plt.subplots()
        ax.plot([0, 1], [0, 1], "--", color="grey", lw=1, label="理想校准")
        ax.plot(cal["predicted"], cal["observed"], "o-", color="#eb2f96", label="本模型")
        ax.set_xlabel("预测概率")
        ax.set_ylabel("实际发生率")
        ax.set_title(f"校准曲线（斜率 {slope:.2f}，截距 {intercept:.2f}）")
        ax.legend(frameon=False)
        res.add_figure(fig, "calibration")
        plt.close(fig)

        fig, ax = plt.subplots()
        ax.plot(dca["threshold"], dca["net_benefit_model"], color="#2f54eb", label="模型")
        ax.plot(dca["threshold"], dca["net_benefit_all"], "--", color="grey", label="全部干预")
        ax.axhline(0, color="black", lw=0.8, label="不干预")
        ax.set_xlabel("阈值概率")
        ax.set_ylabel("净获益")
        ax.set_ylim(bottom=min(-0.05, float(dca["net_benefit_model"].min())))
        ax.set_title("决策曲线分析（DCA）")
        ax.legend(frameon=False)
        res.add_figure(fig, "dca")
        plt.close(fig)

    if abs(slope - 1) > 0.3:
        res.warn(f"校准斜率 {slope:.2f} 偏离 1 较多，预测概率可能系统性偏高/偏低")
    res.add_text(
        f"AUC={auc:.3f}（95%CI {lo:.3f}–{hi:.3f}）；约登指数最佳阈值 {best['threshold']:.3f} 时"
        f"敏感度 {sens:.1%}、特异度 {spec:.1%}。"
    )
    res.save()
    return res


def _level_label(nm: str, xv: float) -> str:
    """把哑变量的 0/1 换成能读的字。

    列线图原样打印 "0 / 1" 时，护士站根本不知道哪个是"有糖尿病"。这里按
    design_matrix 生成的 "变量=水平" 命名反推：1 → 水平名，0 → 无 / 非<水平>。
    """
    if "=" in nm:
        lev = nm.split("=", 1)[1]
        if xv >= 0.5:
            return lev
        return "无" if lev in ("有", "是", "阳性") else f"非{lev}"
    return f"{xv:g}"


def nomogram(
    df: pd.DataFrame,
    y: str,
    xs: list[str],
    run: RunContext | None = None,
    categorical: list[str] | None = None,
    title: str | None = None,
    dpi: int = 300,
    fmt: str = "png",
    export=None,
    plot: bool = True,
) -> Result:
    """Logistic 列线图（nomogram）：把回归系数换算成"打分卡"，床旁可手算。

    做法（与 rms::nomogram 同思路）
    ------------------------------
    1. 拟合 logistic 模型，取各变量对线性预测值的**贡献** ``β·x``
    2. 贡献跨度最大的变量映射为 0–100 分，其余变量按比例缩放
    3. 总分 T 与线性预测值一一对应：``lp = lp_min + (R/100)·T``，
       概率 ``p = 1/(1+e^-lp)``

    输出两张东西：列线图（图）+ 打分表（每个变量最小值/中位数/最大值对应多少分），
    后者给护士站用——不需要电脑也能算出风险。

    注意：列线图只适用于**线性可加**的 logistic 模型；有交互项或非线性项时不能用。
    """
    from .linear import design_matrix
    from .logistic import logit_fit

    # 分类变量必须同时在自变量里才不会丢。医生常把「性别」只填进分类变量那一栏，
    # 结果模型里根本没有这个变量，列线图上也看不到 —— 这里按意图合并
    if categorical:
        extra = [c for c in categorical if c not in xs]
        if extra:
            xs = list(dict.fromkeys([*xs, *extra]))
    cols = list(dict.fromkeys([y, *xs]))
    require_columns(df, cols, "列线图")
    data = df[cols].copy()
    data[y] = coerce_binary(data[y], y).astype(float)
    data = data.dropna()
    if len(data) < 30:
        raise ValueError("样本过少（<30），列线图不稳定")

    X, names, refs = design_matrix(data, xs, categorical)
    fit = logit_fit(X, data[y].to_numpy(dtype=float))
    beta = fit["beta"]

    # 每个变量的贡献范围
    terms: list[dict] = []
    for i, nm in enumerate(names):
        if i == 0:
            continue
        contrib = beta[i] * X[:, i]
        terms.append({
            "name": nm, "idx": i, "beta": float(beta[i]),
            "min": float(contrib.min()), "max": float(contrib.max()),
            "range": float(contrib.max() - contrib.min()),
            "x_min": float(X[:, i].min()), "x_max": float(X[:, i].max()),
            "x_med": float(np.median(X[:, i])),
        })
    R = max(t["range"] for t in terms) or 1.0
    lp_min = float(beta[0] + sum(t["min"] for t in terms))
    total_max = 100 * sum(t["range"] for t in terms) / R

    rows = []
    for t in terms:
        # 哑变量只有 0/1 两种取值，中位数通常就是 0，再列一行"非X"纯属重复
        pairs = (("最小", t["x_min"]), ("最大", t["x_max"])) if "=" in t["name"] else (
            ("最小", t["x_min"]), ("中位", t["x_med"]), ("最大", t["x_max"]))
        for tag, xv in pairs:
            c = t["beta"] * xv
            rows.append({
                "变量": t["name"], "取值": round(xv, 3), "位置": tag,
                "含义": _level_label(t["name"], xv),
                "得分": round(100 * (c - t["min"]) / R, 1),
            })
    points_tbl = pd.DataFrame(rows)

    res = Result.create("列线图 Nomogram", run, n=int(len(data)), n_terms=len(terms))
    res.add_table("nomogram_points", points_tbl)
    res.add_metric("total_points_max", round(total_max, 1))
    res.add_metric("lp_min", round(lp_min, 4))
    res.add_metric("points_per_lp", round(R / 100, 4))
    if refs:
        res.add_metric("reference_levels", refs)
        res.add_text("分类变量参考水平：" + "；".join(f"{k}={v}" for k, v in refs.items()))

    def prob(total: float) -> float:
        return float(1 / (1 + np.exp(-(lp_min + R / 100 * total))))

    # 总分→风险对照表：护士站拿纸笔算完总分直接查表，不用电脑
    grid_t = np.linspace(0, total_max, 21)
    res.add_table("nomogram_mapping", pd.DataFrame({
        "总分": np.round(grid_t, 1),
        "预测风险": [round(prob(float(x)), 4) for x in grid_t],
    }))
    res.add_metric("risk_at_total0", round(prob(0.0), 4))
    res.add_metric("risk_at_total_max", round(prob(float(total_max)), 4))

    res.add_text(
        f"总分 0–{total_max:.0f}；每 1 分对应线性预测值增加 {R / 100:.4f}。"
        f"总分 {total_max * 0.5:.0f} 时风险约 {prob(total_max * 0.5):.1%}。"
    )

    if plot:
        plt = style()
        nrow = len(terms)
        # 画布要同时容下两把尺子：上面得分 0–100，下面总分 0–total_max。
        # total_max 恒 ≥100（等于各变量跨度之和除以最大跨度），只按 108 给画布，
        # 右侧概率刻度会画到坐标区外面
        xmax = max(108.0, total_max * 1.04)
        fig, ax = plt.subplots(figsize=(max(7.6, 0.055 * xmax + 2.2), 0.62 * nrow + 2.2))
        ax.set_xlim(-8, xmax)
        ax.set_ylim(-3.3, nrow + 0.8)
        ax.axis("off")
        # 顶部 Points 轴
        ax.plot([0, 100], [nrow, nrow], color="black", lw=1.2)
        for p in range(0, 101, 20):
            ax.plot([p, p], [nrow, nrow - 0.12], color="black", lw=0.9)
            ax.text(p, nrow + 0.12, f"{p}", ha="center", va="bottom", fontsize=9)
        ax.text(-6, nrow, "得分", ha="right", va="center", fontsize=10, fontweight="bold")

        for k, t in enumerate(terms):
            yv = nrow - 1 - k
            span = 100 * t["range"] / R
            ax.plot([0, span], [yv, yv], color="#2f54eb", lw=1.6)
            pts, labs = [], []
            for xv in (t["x_min"], t["x_max"]):
                c = t["beta"] * xv
                pts.append(100 * (c - t["min"]) / R)
                labs.append(_level_label(t["name"], xv))
            # 轴很短时（哑变量常见，跨度只有几分）两个端点标签会叠在一起，
            # 中文尤其明显：'非男男'。错开一行放
            stagger = abs(pts[1] - pts[0]) < 8
            for i, (pt, lab) in enumerate(zip(pts, labs)):
                ax.plot([pt, pt], [yv, yv + 0.1], color="#2f54eb", lw=1)
                dy = 0.16 if (not stagger or i == 0) else 0.42
                ax.text(pt, yv - dy, lab, ha="center", va="top", fontsize=8.5)
            ax.text(-6, yv, t["name"].split("=")[0], ha="right", va="center", fontsize=9.5)

        # 底部两把尺子：先总分（等距），再风险（logit 尺度，刻度不均匀）
        ax.plot([0, total_max], [-1.0, -1.0], color="black", lw=1.2)
        for q in np.linspace(0, total_max, 6):
            ax.plot([q, q], [-1.0, -0.88], color="black", lw=0.9)
            ax.text(q, -1.16, f"{q:.0f}", ha="center", va="top", fontsize=8.5)
        ax.text(-6, -1.0, "总分", ha="right", va="center", fontsize=9.5, fontweight="bold")

        ax.plot([0, total_max], [-2.1, -2.1], color="black", lw=1.2)
        for p_tick in (0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95):
            lp = float(np.log(p_tick / (1 - p_tick)))
            t_val = (lp - lp_min) / (R / 100)
            if 0 <= t_val <= total_max:
                ax.plot([t_val, t_val], [-2.1, -1.98], color="black", lw=0.9)
                ax.text(t_val, -2.26, f"{p_tick:.2f}", ha="center", va="top", fontsize=8.5)
        ax.text(-6, -2.1, "预测风险", ha="right", va="center", fontsize=9.5, fontweight="bold")
        ax.set_title(title or "Logistic 列线图", fontsize=11)
        key = "nomogram" if fmt == "png" else f"nomogram.{fmt}"
        res.add_figure(fig, key, dpi=dpi)
        plt.close(fig)

    res.add_text("列线图要求模型线性可加；若存在交互或样条项，请改用其他展示方式。")
    _export_nomogram(res, export)
    res.save()
    return res


# ---------------------------------------------------------------------------
# 供「预测模型全流程」复用：同一套 AUC / 校准 / DCA 口径，不另写一份
# ---------------------------------------------------------------------------
auc = _auc
roc_points = _roc_points
calibration_table = _calibration
calibration_slope = _calibration_slope
decision_curve = _dca
bootstrap_auc_ci = _bootstrap_auc_ci


# ---------------------------------------------------------------------------
# 决策曲线分析（DCA）
# ---------------------------------------------------------------------------
def _runs(mask: np.ndarray) -> list[tuple[int, int]]:
    """连续 True 段的 [起, 止] 下标。用来找"模型优于全干预"的阈值区间。"""
    out, start = [], None
    for i, m in enumerate(mask):
        if m and start is None:
            start = i
        elif not m and start is not None:
            out.append((start, i - 1))
            start = None
    if start is not None:
        out.append((start, len(mask) - 1))
    return out


def dca(
    df: pd.DataFrame,
    outcome: str,
    models: list[str] | None = None,
    run: RunContext | None = None,
    t_min: float = 0.01,
    t_max: float = 0.99,
    n_points: int = 99,
    n_boot: int = 200,
    title: str | None = None,
    dpi: int = 300,
    fmt: str = "png",
    export=None,
    plot: bool = True,
) -> Result:
    """决策曲线分析：净收益 vs 阈值概率（Vickers 2006 口径）。

    净收益怎么算
    ------------
    ``NB = TP/n − (FP/n)·[pₜ/(1−pₜ)]``：把假阳性按"阈值比"折算成真阳性的代价。
    两条参考线：全干预（treat all，所有人都按阳性处理）与不干预（NB=0）。
    模型只有在**某段阈值区间内高于全干预**才有临床价值，这段区间就是它的适用人群。

    ``models`` 必须是 0–1 的预测概率；原始指标值无法解释成概率，也就没有阈值可言。
    """
    if not models:
        raise ValueError("至少选择一列预测概率")
    require_columns(df, [outcome] + list(models), "决策曲线")
    if not 0 < t_min < t_max < 1:
        raise ValueError("阈值范围需满足 0 < 下限 < 上限 < 1")
    data = df[[outcome] + list(models)].dropna()
    if len(data) < 30:
        raise ValueError(f"有效样本仅 {len(data)} 例")
    yy = coerce_binary(data[outcome], outcome).astype(float).to_numpy()
    if len(np.unique(yy)) < 2:
        raise ValueError("结局只有一类，画不出决策曲线")

    probs = {}
    for m in models:
        v = pd.to_numeric(data[m], errors="coerce").to_numpy(float)
        if not np.all(np.isfinite(v)):
            raise ValueError(f"「{m}」含无法转为数值的内容")
        if v.min() < 0 or v.max() > 1:
            raise ValueError(f"「{m}」取值超出 0–1，不是预测概率（阈值概率无从谈起）")
        probs[m] = v

    grid = np.linspace(t_min, t_max, int(n_points))
    base = _dca(yy, probs[models[0]], grid)
    wide = pd.DataFrame({"阈值概率": base["threshold"],
                         "全干预净收益": base["net_benefit_all"].round(4),
                         "不干预净收益": base["net_benefit_none"].round(4)})
    curves = {}
    for m in models:
        t = _dca(yy, probs[m], grid)
        curves[m] = t
        wide[f"{m} 净收益"] = t["net_benefit_model"].round(4)

    res = Result.create("决策曲线分析", run, n=int(len(yy)),
                        prevalence=round(float(yy.mean()), 4),
                        n_models=len(models),
                        threshold_range=f"{t_min:g}–{t_max:g}")
    res.add_table("dca", wide)

    # ---- Bootstrap 置信带 ----
    ci_rows = []
    if n_boot and n_boot > 0:
        rng = np.random.default_rng(42)
        n = len(yy)
        draws = {m: [] for m in models}
        for _ in range(int(n_boot)):
            idx = rng.integers(0, n, n)
            if len(np.unique(yy[idx])) < 2:
                continue
            for m in models:
                draws[m].append(_dca(yy[idx], probs[m][idx], grid)["net_benefit_model"].to_numpy())
        for m in models:
            arr = np.asarray(draws[m], float)
            if arr.size < 20:
                continue
            lo = np.percentile(arr, 2.5, axis=0)
            hi = np.percentile(arr, 97.5, axis=0)
            for i, pt in enumerate(grid):
                ci_rows.append({"阈值概率": round(float(pt), 4), "模型": m,
                                "净收益": round(float(curves[m]["net_benefit_model"].iloc[i]), 4),
                                "95%CI下限": round(float(lo[i]), 4),
                                "95%CI上限": round(float(hi[i]), 4)})
        if ci_rows:
            res.add_table("dca_ci", pd.DataFrame(ci_rows))

    # ---- 汇总：最优阈值、优于全干预的区间、每百人净减少干预 ----
    all_nb = base["net_benefit_all"].to_numpy()
    summary = []
    for m in models:
        nb = curves[m]["net_benefit_model"].to_numpy()
        better = (nb > all_nb + 1e-12) & (nb > 0)
        runs = _runs(better)
        if runs:
            a, b = max(runs, key=lambda r: r[1] - r[0])
            span = f"{grid[a]:.2f}–{grid[b]:.2f}"
            mid = (a + b) // 2
            gain = float(nb[mid] - all_nb[mid])
            per100 = float(gain / (grid[mid] / (1 - grid[mid])) * 100)
        else:
            span, mid, gain, per100 = "无", 0, float("nan"), float("nan")
        summary.append({
            "模型": m,
            "优于全干预的阈值区间": span,
            "区间宽度": "-" if not runs else round(float(grid[b] - grid[a]), 3),
            "区间中点净收益": None if gain != gain else round(float(nb[mid]), 4),
            "中点每 100 人净减少干预": None if per100 != per100 else round(per100, 1),
        })
        res.add_metric(f"dca_better_span_{m}", span)
        res.add_metric(f"dca_gain_mid_{m}", None if gain != gain else round(gain, 4))
    res.add_table("dca_summary", pd.DataFrame(summary))

    # 几个临床上常用的阈值单列一张表：审稿人问"在 20% 阈值上到底能省多少干预"，
    # 直接给数比让人从图上读数靠谱
    marks = [x for x in (0.05, 0.1, 0.15, 0.2, 0.3, 0.4, 0.5) if t_min <= x <= t_max]
    if marks:
        rows = []
        for m in models:
            for pt in marks:
                i = int(np.argmin(np.abs(grid - pt)))
                g = float(curves[m]["net_benefit_model"].iloc[i] - all_nb[i])
                rows.append({
                    "阈值概率": round(float(grid[i]), 3),
                    "模型": m,
                    "模型净收益": round(float(curves[m]["net_benefit_model"].iloc[i]), 4),
                    "全干预净收益": round(float(all_nb[i]), 4),
                    "净收益提高": round(g, 4),
                    "每 100 人净减少干预": round(float(g / (grid[i] / (1 - grid[i])) * 100), 1),
                })
        res.add_table("dca_at_thresholds", pd.DataFrame(rows))

    if all(row["优于全干预的阈值区间"] == "无" for row in summary):
        res.warn("所选范围内没有任何阈值让模型优于「全部干预」，这批数据里该模型的临床净收益为负")
    res.add_text(
        f"净收益按 Vickers 口径：NB = TP/n − (FP/n)×pₜ/(1−pₜ)。"
        f"阈值概率 pₜ 是「愿意为避免 1 例漏诊而接受多少例过度干预」的临床判断；"
        f"曲线上高于「全干预」与「不干预」的那一段，才是这个模型值得用的风险区间。"
        f"本次扫描 {t_min:g}–{t_max:g}，{n_points} 个点。"
    )
    res.add_text("净收益是人群层面的期望值，不能解读为某个具体病人的获益；"
                 "不同阈值下的结论不同，报告时应给出适用阈值区间而不是单点。")

    if plot:
        plt = style()
        palette = ["#2f54eb", "#eb2f96", "#52c41a", "#fa8c16", "#722ed1", "#13c2c2"]
        fig, ax = plt.subplots(figsize=(6.2, 4.4))
        for i, m in enumerate(models):
            col = palette[i % len(palette)]
            ax.plot(grid, curves[m]["net_benefit_model"], color=col, lw=1.9, label=m)
            band = [r for r in ci_rows if r["模型"] == m]
            if band:
                ax.fill_between(grid, [r["95%CI下限"] for r in band],
                                [r["95%CI上限"] for r in band], color=col, alpha=0.12, lw=0)
            # 在"优于全干预"的区间两端加细竖线，标出适用人群的风险范围
            nb = curves[m]["net_benefit_model"].to_numpy()
            better = (nb > base["net_benefit_all"].to_numpy() + 1e-12) & (nb > 0)
            runs = _runs(better)
            if runs:
                a2, b2 = max(runs, key=lambda r: r[1] - r[0])
                for xx in (grid[a2], grid[b2]):
                    ax.axvline(float(xx), color=col, lw=0.8, ls=(0, (1, 2)), alpha=0.55)
        ax.plot(grid, base["net_benefit_all"], "--", color="#8c8c8c", lw=1.3, label="全部干预")
        ax.plot(grid, base["net_benefit_none"], ":", color="#262626", lw=1.3, label="不干预")
        lo = min(0.0, float(base["net_benefit_all"].min()))
        ax.set_ylim(bottom=max(lo, -0.1) - 0.01, top=max(
            0.05, float(max(curves[m]["net_benefit_model"].max() for m in models)) * 1.15))
        ax.set_xlim(t_min, t_max)
        ax.set_xlabel("阈值概率 pₜ")
        ax.set_ylabel("净收益")
        ax.set_title(title or "决策曲线分析（DCA）", fontsize=11)
        ax.grid(ls=":", color="#ededed")
        ax.set_axisbelow(True)
        ax.legend(frameon=False, fontsize=9, loc="upper right")
        key = "dca_curve" if fmt == "png" else f"dca_curve.{fmt}"
        res.add_figure(fig, key, dpi=dpi)
        plt.close(fig)

    _export_dca(res, export)
    res.save()
    return res


def _export_dca(res: Result, export) -> None:
    exports = parse_exports(export)
    if not exports:
        return
    from ._docx_table import write_docx_table
    from ._xlsx_table import write_xlsx_table

    plans = [("dca_summary", "表 决策曲线：各模型优于全干预的阈值区间"),
             ("dca_at_thresholds", "表 常用阈值下的净收益与净减少干预"),
             ("dca", "表 各阈值下的净收益明细")]
    files: list[str] = []
    for key, caption in plans:
        if key not in res.tables:
            continue
        t = res.tables[key]
        if "excel" in exports:
            files.append(str(write_xlsx_table(res.run.tables_dir / f"{key}.xlsx",
                                              t.astype(str).values.tolist(),
                                              sheet_name=key[:28])))
        if "word" in exports:
            files.append(str(write_docx_table(res.run.tables_dir / f"{key}.docx",
                                              [list(t.columns)] + t.astype(str).values.tolist(),
                                              title=caption)))
    if files:
        res.add_metric("files", files)


def _export_nomogram(res: Result, export) -> None:
    """导出打分卡与总分-风险对照表（护士站直接印这一页）。"""
    exports = parse_exports(export)
    if not exports:
        return
    from ._docx_table import write_docx_table
    from ._xlsx_table import write_xlsx_table

    plans = [("nomogram_points", "表 列线图打分卡（各变量取值对应得分）"),
             ("nomogram_mapping", "表 总分与预测风险对照")]
    files: list[str] = []
    for key, caption in plans:
        if key not in res.tables:
            continue
        t = res.tables[key]
        if "excel" in exports:
            files.append(str(write_xlsx_table(res.run.tables_dir / f"{key}.xlsx",
                                              t.astype(str).values.tolist(),
                                              sheet_name=key[:28])))
        if "word" in exports:
            files.append(str(write_docx_table(res.run.tables_dir / f"{key}.docx",
                                              [list(t.columns)] + t.astype(str).values.tolist(),
                                              title=caption)))
    if files:
        res.add_metric("files", files)
