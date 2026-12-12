"""校准度评价：Hosmer-Lemeshow、校准曲线、Brier 评分与生存校准。

为什么区分度好不等于模型好
--------------------------
AUC 只看排序，不看"预测 30% 的人是否真的有 30% 发病"。一个把所有概率都乘 2 的
模型 AUC 完全不变，但临床上会过度干预。校准度就是查这件事：

* **Hosmer-Lemeshow**：按预测概率分 10 组，比较观察与期望事件数（P<0.05 = 校准差）
* **校准斜率/截距**：以 logit(预测) 为自变量拟合实际结局；理想值 1 和 0
* **Brier 评分**：概率预测的均方误差，越小越好（含区分度与校准两方面信息）
* **ECE**：分箱后 |观察−期望| 的加权平均，比 HL 更直观

生存结局的校准
--------------
在固定时点 t，把患者按预测生存率分组，用 KM 算该组**实际**生存率，与平均预测值
比较（pec 包校准曲线的做法）；同时给 IPW Brier 评分（处理删失）。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats as st

from ..core.config import RunContext
from ..core.io import fmt_p, style
from ..core.result import Result
from ..core.validate import coerce_binary
from .common import parse_exports, resolve_column, wilson_ci
from .nri_idi import _km_censoring
from .survival import km_curve


def hosmer_lemeshow(y, p, g: int = 10) -> dict:
    """Hosmer-Lemeshow 拟合优度检验，返回卡方、P 值与分组明细表。"""
    y = np.asarray(y, float)
    p = np.clip(np.asarray(p, float), 1e-9, 1 - 1e-9)
    q = pd.qcut(pd.Series(p), q=min(g, max(2, len(np.unique(p)))), duplicates="drop")
    d = pd.DataFrame({"y": y, "p": p, "g": q})
    agg = d.groupby("g", observed=True).agg(n=("y", "size"), obs=("y", "sum"), exp=("p", "sum"))
    agg["obs_rate"] = agg["obs"] / agg["n"]
    agg["exp_rate"] = agg["exp"] / agg["n"]
    contrib = ((agg["obs"] - agg["exp"]) ** 2 / agg["exp"].clip(lower=1e-9)
               + (agg["n"] - agg["obs"] - (agg["n"] - agg["exp"])) ** 2
               / (agg["n"] - agg["exp"]).clip(lower=1e-9))
    chi2 = float(contrib.sum())
    dof = max(len(agg) - 2, 1)
    tab = agg.reset_index()
    tab["卡方贡献"] = contrib.to_numpy()
    tab.insert(0, "组", np.arange(1, len(tab) + 1))
    return {"chi2": chi2, "p": float(st.chi2.sf(chi2, dof)), "dof": dof,
            "table": tab.round(4)}


def _calibration_slope(y, p) -> tuple[float, float]:
    """校准斜率与截距（logit 尺度再校准）。"""
    eps = 1e-6
    lp = np.log(np.clip(p, eps, 1 - eps) / (1 - np.clip(p, eps, 1 - eps)))
    X = np.column_stack([np.ones_like(lp), lp])
    beta = np.zeros(2)
    for _ in range(60):
        eta = X @ beta
        mu = 1 / (1 + np.exp(-eta))
        w = np.clip(mu * (1 - mu), 1e-9, None)
        step = np.linalg.pinv((X * w[:, None]).T @ X) @ (X.T @ (y - mu))
        beta += step
        if np.max(np.abs(step)) < 1e-8:
            break
    return float(beta[1]), float(beta[0])


def _lowess(x, y, frac: float = 0.65, n_out: int = 100) -> tuple[np.ndarray, np.ndarray]:
    """局部线性回归平滑（tricube 权），用于画校准曲线。"""
    x = np.asarray(x, float)
    y = np.asarray(y, float)
    order = np.argsort(x)
    x, y = x[order], y[order]
    grid = np.linspace(x.min(), x.max(), n_out)
    out = []
    for g in grid:
        d = np.abs(x - g)
        h = np.quantile(d, frac) or 1.0
        w = np.clip(1 - (d / h) ** 3, 0, None) ** 3
        if w.sum() <= 1e-9:
            out.append(np.nan)
            continue
        Xw = np.column_stack([np.ones_like(x), x - g])
        beta = np.linalg.pinv((Xw * w[:, None]).T @ Xw) @ (Xw.T @ (w * y))
        out.append(float(beta[0]))
    return grid, np.asarray(out)


def _col(v, df: pd.DataFrame | None, what: str) -> pd.Series:
    """列名/数列统一（实现在 common.resolve_column，生存评价等模块共用）。"""
    return resolve_column(v, df, what)


def calibration_binary(
    y, p, df: pd.DataFrame | None = None, run: RunContext | None = None,
    g: int = 10, n_boot: int = 200,
    title: str | None = None, dpi: int = 300, fmt: str = "png", export=None,
    plot: bool = True,
) -> Result:
    """二分类预测概率的校准度评价。

    为什么要给区间
    --------------
    校准斜率的点估计（如 0.87）看不出"偏离 1 是不是抽样波动"；Brier 也一样。
    这里默认做 ``n_boot`` 次重抽样给三者（斜率/截距/Brier）的 95%CI。
    """
    yy = coerce_binary(_col(y, df, "结局列"), "outcome").astype(float).to_numpy()
    pp = pd.to_numeric(_col(p, df, "预测概率列"), errors="coerce").to_numpy(float)
    ok = np.isfinite(pp) & np.isfinite(yy)
    yy, pp = yy[ok], pp[ok]
    if len(yy) < 20:
        raise ValueError("有效样本不足 20 例")
    if len(np.unique(yy)) < 2:
        raise ValueError("结局只有一类，无法评价校准度")
    if pp.min() < 0 or pp.max() > 1:
        raise ValueError("预测值超出 0–1：这一列看起来不是概率（是评分或原始指标？）")

    hl = hosmer_lemeshow(yy, pp, g)
    slope, intercept = _calibration_slope(yy, pp)
    brier = float(np.mean((yy - pp) ** 2))
    prev = float(yy.mean())
    brier_ref = prev * (1 - prev)
    bins = hl["table"].copy()
    bins["平均预测"] = bins["exp_rate"]
    bins["实际发生"] = bins["obs_rate"]
    # 每箱的实际发生率给 Wilson 区间：只给点估计时，读者无法判断"偏离对角线"
    # 是校准偏差还是抽样波动（每箱往往只有二三十人）
    ci = [wilson_ci(int(o), int(n)) for o, n in zip(bins["obs"], bins["n"])]
    bins["实际95%CI下限"] = [round(float(a), 4) for a, _ in ci]
    bins["实际95%CI上限"] = [round(float(b), 4) for _, b in ci]
    ece = float((bins["n"] * np.abs(bins["obs_rate"] - bins["exp_rate"])).sum() / len(yy))
    mce = float(np.max(np.abs(bins["obs_rate"] - bins["exp_rate"])))
    exp_sum, obs_sum = float(bins["exp"].sum()), float(bins["obs"].sum())
    oe = obs_sum / exp_sum if exp_sum > 0 else float("nan")

    # ---- Bootstrap：斜率/截距/Brier 的 95%CI ----
    def _ci(arr) -> tuple[float, float]:
        a = np.asarray(arr, float)
        if a.size < 20:
            return float("nan"), float("nan")
        return float(np.percentile(a, 2.5)), float(np.percentile(a, 97.5))

    bs = {"slope": [], "intercept": [], "brier": []}
    if n_boot and n_boot > 0:
        rng = np.random.default_rng(42)
        n = len(yy)
        for _ in range(int(n_boot)):
            idx = rng.integers(0, n, n)
            if len(np.unique(yy[idx])) < 2:
                continue
            b_s, b_i = _calibration_slope(yy[idx], pp[idx])
            bs["slope"].append(b_s)
            bs["intercept"].append(b_i)
            bs["brier"].append(float(np.mean((yy[idx] - pp[idx]) ** 2)))
    slope_ci, int_ci, brier_ci = _ci(bs["slope"]), _ci(bs["intercept"]), _ci(bs["brier"])

    res = Result.create("校准度评价", run, n=int(len(yy)), prevalence=round(prev, 4),
                        groups=len(bins), n_boot=int(n_boot))
    res.add_table("calibration_bins", bins.rename(columns={"g": "预测概率分组"}))
    res.add_metric("hosmer_lemeshow_chi2", hl["chi2"])
    res.add_metric("hosmer_lemeshow_df", hl["dof"])
    res.add_metric("hosmer_lemeshow_p", fmt_p(hl["p"]))
    res.add_metric("calibration_slope", slope)
    res.add_metric("calibration_slope_ci", [round(slope_ci[0], 4), round(slope_ci[1], 4)])
    res.add_metric("calibration_intercept", intercept)
    res.add_metric("calibration_intercept_ci", [round(int_ci[0], 4), round(int_ci[1], 4)])
    res.add_metric("brier", brier)
    res.add_metric("brier_ci", [round(brier_ci[0], 4), round(brier_ci[1], 4)])
    res.add_metric("brier_skill", float(1 - brier / brier_ref) if brier_ref > 0 else np.nan)
    res.add_metric("ece", ece)
    res.add_metric("mce", mce)
    res.add_metric("observed_expected_ratio", round(oe, 4))

    if hl["p"] < 0.05:
        res.warn("Hosmer-Lemeshow P<0.05：校准不佳。检查是否漏掉非线性项/交互项，"
                 "或模型在训练集上过拟合")
    if abs(slope - 1) > 0.2:
        res.warn(f"校准斜率 {slope:.2f} 偏离 1；>1 表示预测过于保守，<1 表示过度自信")
    if slope_ci[0] == slope_ci[0] and not (slope_ci[0] <= 1 <= slope_ci[1]):
        res.warn(f"斜率的 95%CI（{slope_ci[0]:.2f}–{slope_ci[1]:.2f}）不含 1："
                 f"校准偏差不能用抽样波动解释")
    res.add_text(
        f"Hosmer-Lemeshow χ²={hl['chi2']:.2f}，df={hl['dof']}，P={fmt_p(hl['p'])}；"
        f"校准斜率 {slope:.3f}（95%CI {slope_ci[0]:.3f}–{slope_ci[1]:.3f}），"
        f"截距 {intercept:.3f}；Brier={brier:.3f}"
        f"（95%CI {brier_ci[0]:.3f}–{brier_ci[1]:.3f}），ECE={ece:.3f}，"
        f"观察/期望={oe:.2f}。"
    )
    res.add_text("校准斜率<1 常见于训练集自评（过拟合）；外部验证集上应以 1 为目标。"
                 "HL 检验对分组数与样本量敏感，样本很大时轻微偏离也会 P<0.05，"
                 "应与校准曲线一起看。")

    if plot:
        plt = style()
        # 校准曲线必须是正方形：两轴等长，45° 参考线才真的是"完美校准"
        fig, ax = plt.subplots(figsize=(4.9, 4.9))
        ax.plot([0, 1], [0, 1], "--", color="#bfbfbf", lw=1, label="理想校准")
        err_lo = (bins["obs_rate"] - bins["实际95%CI下限"]).clip(lower=0)
        err_hi = (bins["实际95%CI上限"] - bins["obs_rate"]).clip(lower=0)
        ax.errorbar(bins["exp_rate"], bins["obs_rate"], yerr=[err_lo, err_hi],
                    fmt="o", color="#eb2f96", ms=5, lw=1, capsize=2.5,
                    label="分箱（95%CI）")
        gx, gy = _lowess(pp, yy, frac=0.65)
        ax.plot(gx, gy, color="#2f54eb", lw=1.6, label="局部平滑（lowess）")
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1)
        ax.set_aspect("equal")
        ax.set_xlabel("预测概率")
        ax.set_ylabel("实际发生率")
        ax.set_title(title or "校准曲线", fontsize=11)
        ax.grid(ls=":", color="#ededed")
        ax.set_axisbelow(True)
        ax.text(0.03, 0.97,
                f"斜率 {slope:.2f}（{slope_ci[0]:.2f}–{slope_ci[1]:.2f}）\n"
                f"HL χ²={hl['chi2']:.1f}，P={fmt_p(hl['p'])}\n"
                f"Brier {brier:.3f}",
                transform=ax.transAxes, va="top", fontsize=8.5)
        ax.legend(frameon=False, fontsize=8.5, loc="lower right")
        key = "calibration_curve" if fmt == "png" else f"calibration_curve.{fmt}"
        res.add_figure(fig, key, dpi=dpi)
        plt.close(fig)

        fig, ax = plt.subplots(figsize=(4.9, 2.6))
        ax.hist(pp, bins=20, color="#bfbfbf", edgecolor="white")
        ax.set_xlabel("预测概率")
        ax.set_ylabel("例数")
        ax.set_title("预测概率分布（检查是否集中在两端）", fontsize=10)
        res.add_figure(fig, "prediction_distribution", dpi=dpi)
        plt.close(fig)

    _export_calibration(res, export)
    res.save()
    return res


def _export_calibration(res: Result, export) -> None:
    """导出分箱表（观察/期望、每箱 Wilson 区间、卡方贡献）。"""
    exports = parse_exports(export)
    if not exports:
        return
    from ._docx_table import write_docx_table
    from ._xlsx_table import write_xlsx_table

    key = "calibration_bins"
    if key not in res.tables:
        return
    t = res.tables[key]
    files: list[str] = []
    if "excel" in exports:
        files.append(str(write_xlsx_table(res.run.tables_dir / f"{key}.xlsx",
                                          t.astype(str).values.tolist(),
                                          sheet_name="calibration")))
    if "word" in exports:
        files.append(str(write_docx_table(res.run.tables_dir / f"{key}.docx",
                                          [list(t.columns)] + t.astype(str).values.tolist(),
                                          title="表 校准度的分箱观察值与期望值")))
    if files:
        res.add_metric("files", files)


def _brier_at(t, e, s, tt, G) -> float:
    """单时点 IPW Brier 评分。"""
    w_surv = (t > tt) / G(tt)
    hit = (t <= tt) & (e == 1)
    w_event = hit / np.where(hit, G(np.minimum(t, tt)), 1.0)
    return float(np.mean(w_surv * (1 - s) ** 2 + w_event * s ** 2))


def brier_survival(time, event, pred_surv, times) -> pd.DataFrame:
    """IPW Brier 评分：处理删失的时间相关预测误差。"""
    t = np.asarray(time, float)
    e = np.asarray(event, int)
    S = np.asarray(pred_surv, float)
    G = _km_censoring(t, e)
    rows = [{"time": float(tt), "brier": _brier_at(t, e, S[:, j], float(tt), G)}
            for j, tt in enumerate(np.asarray(times, float))]
    return pd.DataFrame(rows)


def calibration_survival(
    time,
    event,
    pred_surv,
    times,
    run: RunContext | None = None,
    n_groups: int = 4,
    plot: bool = True,
) -> Result:
    """生存模型校准：各时点"预测生存率 vs KM 实际生存率"。

    ``pred_surv`` 形状为 (n, len(times))，列顺序与 ``times`` 一致。
    """
    t = np.asarray(time, float)
    e = np.asarray(event, int)
    S = np.asarray(pred_surv, float)
    times = np.asarray(times, float)
    if S.shape != (len(t), len(times)):
        raise ValueError(f"pred_surv 形状应为 ({len(t)}, {len(times)})，实际 {S.shape}")

    rows = []
    for j, tt in enumerate(times):
        s = S[:, j]
        q = pd.qcut(pd.Series(s), q=n_groups, duplicates="drop", labels=False)
        for g in sorted(pd.unique(q.dropna())):
            m = (q == g).to_numpy()
            if m.sum() < 5:
                continue
            curve = km_curve(t[m], e[m])
            obs = float(curve.loc[curve["time"] <= tt, "surv"].iloc[-1])
            rows.append({"time": float(tt), "组": int(g) + 1, "n": int(m.sum()),
                         "预测生存率": float(s[m].mean()), "KM实际生存率": obs})
    cal = pd.DataFrame(rows)
    brier = brier_survival(t, e, S, times)
    # IPA：以"全队列 KM 生存率"为零模型，比较 Brier 的改善
    G = _km_censoring(t, e)
    base = km_curve(t, e)
    null_bs = []
    for tt in times:
        s0 = float(base.loc[base["time"] <= tt, "surv"].iloc[-1])
        null_bs.append(_brier_at(t, e, np.full(len(t), s0), float(tt), G))
    brier_null = float(np.mean(null_bs))
    ipa = float(1 - brier["brier"].mean() / brier_null) if brier_null > 0 else float("nan")

    res = Result.create("生存模型校准", run, n=int(len(t)), n_times=len(times))
    res.add_table("calibration", cal.round(4))
    res.add_table("brier", brier.round(4))
    res.add_metric("brier_mean", float(brier["brier"].mean()))
    res.add_metric("ipa", float(ipa))
    err = float(np.nanmean(np.abs(cal["预测生存率"] - cal["KM实际生存率"])))
    res.add_metric("mean_abs_calibration_error", err)
    if err > 0.1:
        res.warn(f"平均绝对校准误差 {err:.2f}，预测生存率与实际偏差较大")

    if plot:
        plt = style()
        n = len(times)
        fig, axes = plt.subplots(1, min(n, 3), figsize=(4.2 * min(n, 3), 4.0), squeeze=False)
        for k, tt in enumerate(times[:3]):
            ax = axes[0, k]
            sub = cal[cal["time"] == tt]
            ax.plot([0, 1], [0, 1], "--", color="grey", lw=1)
            ax.plot(sub["预测生存率"], sub["KM实际生存率"], "o-", color="#2f54eb", ms=5)
            ax.set_xlim(0, 1)
            ax.set_ylim(0, 1)
            ax.set_xlabel("预测生存率")
            ax.set_ylabel("KM 实际生存率")
            ax.set_title(f"t={tt:g}")
        res.add_figure(fig, "calibration_survival")
        plt.close(fig)

    res.add_text(
        f"平均 Brier={brier['brier'].mean():.3f}，IPA={ipa:.3f}，"
        f"平均绝对校准误差 {err:.3f}（越小越接近理想）。"
    )
    res.add_text("生存校准必须在外部验证集上评价；训练集自评通常过于乐观。")
    res.save()
    return res
