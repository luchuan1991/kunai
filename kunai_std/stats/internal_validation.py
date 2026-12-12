"""内部验证：Bootstrap 乐观度校正（Harrell's optimism bootstrap）。

为什么需要它
------------
在同一批数据上"建模 + 评价"，得到的 AUC / C-index 天生偏高。原因不是程序写错，
而是**模型见过这些数据**——挑选变量、估计系数、甚至挑模型类型，都用到了同一批
样本的信息。这个偏差叫乐观度（optimism）。

乐观度的估计方法（Harrell 1996；Steyerberg 2009 第 17 章）
--------------------------------------------------------
1. 原样本拟合一次，得到 apparent 指标（AUC 或 C-index）；
2. 抽一个与原始样本等大的有放回样本（bootstrap），在其上**重新拟合**；
3. 用这个新模型（a）在 bootstrap 样本上算指标、（b）回到原样本上算指标；
   两者之差就是这一轮的乐观度——差的是"模型在自己拟合过的数据上的虚高"；
4. 重复 B 轮，取平均乐观度，从 apparent 里减掉，得到校正指标。

**关键点**：必须是"重新拟合 + 回到原样本评价"。只在 bootstrap 样本上算指标、或
不重新拟合只重采样评价，都不是乐观度。

校准斜率同步校正
----------------
把线性预测子 lp 当唯一自变量，在原样本上再拟合一个模型，斜率理论值 = 1；
bootstrap 模型在原样本上的斜率通常 < 1，缺的部分就是过拟合的量。
校正后的斜率 = 1 − 平均乐观度，也就是**收缩系数（shrinkage factor）**：
外部样本上建议把 lp 乘以这个系数再用。

口径与边界
----------
* 只做**内部验证**。外部验证（另一个中心/另一段时间）不适用乐观度，直接在外部
  样本上评价即可，不要用本函数。
* 校准斜率 < 0.9 提示明显过拟合；> 1 说明预测过于保守（少见，多为样本波动）。
* EPV（每个自变量的事件数）< 10 时乐观度很大，校正后仍偏乐观，应优先减少变量
  或用惩罚回归（见 ``stats.penalized``）。
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..core.config import RunContext
from ..core.io import style
from ..core.result import Result
from ..core.validate import coerce_binary, require_columns
from .linear import design_matrix
from .logistic import logit_fit
from .prediction import _auc
from .survival import cox_fit
from .survpred import c_index


def _event_flag(df: pd.DataFrame, event: str) -> np.ndarray:
    return coerce_binary(df[event], event).astype(int).to_numpy()


def _design(df: pd.DataFrame, xs: list[str], categorical: list[str] | None):
    """一次构造设计矩阵，bootstrap 时按行索引切片。

    不在每轮重采样后重新构造：某一轮里若某个分类水平恰好没抽到，重构造会少一列，
    各轮的 beta 维度不一致，既没法比较也没法回到原样本上预测。
    """
    X, names, refs = design_matrix(df[xs], xs, categorical)
    return np.asarray(X, float), names, refs


def _fit_beta(X: np.ndarray, y: np.ndarray) -> np.ndarray | None:
    """logistic 重拟合；分离/奇异时返回 None（该轮不参与平均）。"""
    if np.unique(y).size < 2:
        return None
    fit = logit_fit(X, y.astype(float))
    beta = fit["beta"]
    if not np.all(np.isfinite(beta)) or np.max(np.abs(beta)) > 25:
        return None                      # 准分离：系数炸开，AUC 虚高
    return beta


def _calibration_slope_logit(y: np.ndarray, lp: np.ndarray) -> float:
    """在原样本上拟合 ``logit(y) = a + b·lp``，返回 b（理论值 1）。"""
    Z = np.column_stack([np.ones(len(lp)), lp])
    fit = logit_fit(Z, y.astype(float))
    return float(fit["beta"][1])


def _calibration_slope_cox(t: np.ndarray, e: np.ndarray, lp: np.ndarray) -> float:
    """单变量 Cox 的斜率（无截距），理论值 1。"""
    fit = cox_fit(lp.reshape(-1, 1), t, e)
    return float(fit["beta"][0])


def bootstrap_optimism(
    df: pd.DataFrame,
    y: str | None = None,
    xs: list[str] | None = None,
    time: str | None = None,
    event: str | None = None,
    n_boot: int = 200,
    categorical: list[str] | None = None,
    seed: int = 42,
    plot: bool = True,
    run: RunContext | None = None,
) -> Result:
    """Bootstrap 乐观度校正：AUC / C-index 与校准斜率的内部验证。

    参数
    ----
    df
        建模数据（一行一个体）。
    y, xs
        logistic 模型：结局列（0/1）与预测变量。
    time, event
        Cox 模型：随访时间与事件指示。给了这两个参数就走 Cox，忽略 ``y``。
    n_boot
        重采样轮数。论文里常用 200~1000；少于 200 时乐观度本身的标准误偏大。
    categorical
        强制按分类处理的列（其余字符串列自动识别）。
    """
    xs = [c for c in (xs or []) if c]
    if not xs:
        raise ValueError("请选择预测变量（建模用的那几个变量）")
    is_cox = bool(time and event)
    if is_cox:
        require_columns(df, [time, event, *xs], "内部验证")
        d = df[[time, event, *xs]].dropna().copy()
        t = d[time].to_numpy(float)
        e = _event_flag(d, event)
    else:
        if not y:
            raise ValueError("logistic 模型需要指定结局列（0/1）")
        require_columns(df, [y, *xs], "内部验证")
        d = df[[y, *xs]].dropna().copy()
        d[y] = coerce_binary(d[y], y).astype(float)
        yv = d[y].to_numpy(float)
        t = e = None

    n = len(d)
    if n < 30:
        raise ValueError(f"可用样本仅 {n} 例，Bootstrap 校正不可靠（建议 ≥ 100）")
    n_events = int(e.sum()) if is_cox else int(yv.sum())
    if n_events < 10:
        raise ValueError(f"事件数仅 {n_events} 例，无法估计乐观度（建议 ≥ 20）")

    X, names, refs = _design(d, xs, categorical)
    k = X.shape[1] - 1                       # 不含截距的自变量个数

    # ---------------- 原样本：apparent ----------------
    if is_cox:
        fit0 = cox_fit(X[:, 1:], t, e)
        beta0 = np.concatenate([[0.0], np.asarray(fit0["beta"], float)])
    else:
        beta0 = _fit_beta(X, yv)
        if beta0 is None:
            raise ValueError("原样本拟合失败（结局单一或完全分离），请检查变量")
    lp0 = X @ beta0
    if is_cox:
        c_app = float(c_index(t, e, lp0)["c_index"])
        metric_cn = "C-index"
    else:
        c_app = float(_auc(yv, lp0))
        metric_cn = "AUC"

    # ---------------- Bootstrap 轮次 ----------------
    rng = np.random.default_rng(seed)
    rows = []
    skipped = 0
    step = max(1, int(n_boot) // 10)
    for b in range(1, int(n_boot) + 1):
        # Cox 每轮要遍历全部事件时间，B=200 / n=380 约 40 秒；不打印进度会像卡死
        if b % step == 0:
            print(f"  bootstrap {b}/{n_boot} …", flush=True)
        idx = rng.integers(0, n, n)
        Xb = X[idx]
        if is_cox:
            tb, eb = t[idx], e[idx]
            if int(eb.sum()) < 5:
                skipped += 1
                continue
            fitb = cox_fit(Xb[:, 1:], tb, eb)
            beta_b = np.concatenate([[0.0], np.asarray(fitb["beta"], float)])
            if not np.all(np.isfinite(beta_b)):
                skipped += 1
                continue
            c_boot = float(c_index(tb, eb, Xb @ beta_b)["c_index"])
            lp_orig = X @ beta_b
            c_orig = float(c_index(t, e, lp_orig)["c_index"])
            slope_orig = _calibration_slope_cox(t, e, lp_orig)
        else:
            beta_b = _fit_beta(Xb, yv[idx])
            if beta_b is None:
                skipped += 1
                continue
            c_boot = float(_auc(yv[idx], Xb @ beta_b))
            lp_orig = X @ beta_b
            c_orig = float(_auc(yv, lp_orig))
            slope_orig = _calibration_slope_logit(yv, lp_orig)
        if not np.isfinite(c_boot) or not np.isfinite(c_orig):
            skipped += 1
            continue
        rows.append({"轮次": b, f"{metric_cn}(bootstrap)": round(c_boot, 4),
                     f"{metric_cn}(回到原样本)": round(c_orig, 4),
                     "乐观度": round(c_boot - c_orig, 4),
                     "校准斜率(在原样本)": round(slope_orig, 4)})

    if len(rows) < max(20, n_boot // 3):
        raise ValueError(f"有效轮次只有 {len(rows)}/{n_boot}，样本或事件数不足以做 Bootstrap 校正")
    detail = pd.DataFrame(rows)
    opt_c = detail["乐观度"].to_numpy(float)
    opt_s = 1.0 - detail["校准斜率(在原样本)"].to_numpy(float)

    c_corr = c_app - float(opt_c.mean())
    slope_corr = 1.0 - float(opt_s.mean())
    c_boot_all = detail[f"{metric_cn}(bootstrap)"].to_numpy(float)
    ci_lo, ci_hi = np.percentile(c_boot_all, [2.5, 97.5])

    res = Result.create(
        "内部验证（Bootstrap 乐观度校正）", run, n=int(n), events=int(n_events),
        n_vars=int(k), model="cox" if is_cox else "logistic", n_boot=int(n_boot),
    )
    res.add_metric("c_apparent", round(c_app, 4))
    res.add_metric("optimism", round(float(opt_c.mean()), 4))
    res.add_metric("c_corrected", round(c_corr, 4))
    res.add_metric("metric", metric_cn)
    res.add_metric("slope_corrected", round(slope_corr, 4))
    res.add_metric("shrinkage", round(slope_corr, 4))
    res.add_metric("n_valid_boot", len(detail))
    res.add_metric("n_skipped", int(skipped))

    summary = pd.DataFrame([
        {"指标": f"{metric_cn}（表观，原样本）", "数值": round(c_app, 4),
         "含义": "同一批数据建模又评价，必然偏高"},
        {"指标": f"{metric_cn} 乐观度", "数值": round(float(opt_c.mean()), 4),
         "含义": f"{len(detail)} 轮 bootstrap 的平均虚高，SE={opt_c.std(ddof=1)/np.sqrt(len(detail)):.4f}"},
        {"指标": f"{metric_cn}（校正后）", "数值": round(c_corr, 4),
         "含义": "内部验证可报告值 = 表观 − 乐观度"},
        {"指标": "校准斜率（表观）", "数值": 1.0,
         "含义": "原样本上再拟合斜率恒为 1，故以 1 为参照"},
        {"指标": "校准斜率乐观度", "数值": round(float(opt_s.mean()), 4),
         "含义": "bootstrap 模型在原样本上的收缩量"},
        {"指标": "校准斜率（校正后）", "数值": round(slope_corr, 4),
         "含义": "即收缩系数，外部样本上建议 lp × 该系数"},
    ])
    res.add_table("summary", summary)
    res.add_table("optimism", detail)

    # 最终模型系数 + 收缩后系数：外部样本上要用收缩后的预测值，这里必须给出可复现的 β
    coef_rows = []
    for nm, b in zip(names, beta0):
        if is_cox and nm == "(截距)":
            continue                     # Cox 无截距，这一行是构造设计矩阵时补的常数
        coef_rows.append({"变量": nm, "β（原样本）": round(float(b), 4),
                          "β 收缩后": round(float(b) * slope_corr, 4)})
    res.add_table("model", pd.DataFrame(coef_rows))

    epv = n_events / max(k, 1)
    if epv < 10:
        res.warn(f"EPV = {epv:.1f}（每个自变量对应的事件数 <10），乐观度会很大，"
                 "校正后仍偏乐观；建议减少变量或改用惩罚回归（岭/LASSO）")
    if slope_corr < 0.9:
        res.warn(f"校正后校准斜率 {slope_corr:.2f} < 0.9，提示明显过拟合，"
                 "外部样本上应使用收缩后的预测值")
    if len(detail) < n_boot * 0.9:
        res.warn(f"有 {skipped} 轮因分离/事件过少被跳过，有效轮次 {len(detail)}/{n_boot}")

    res.add_text(
        f"内部验证采用 Harrell 乐观度 Bootstrap（B={len(detail)}，有放回重抽样后**重新拟合**"
        f"模型）：{metric_cn} 表观 {c_app:.3f}，平均乐观度 {opt_c.mean():.3f}，"
        f"校正后 {c_corr:.3f}。校准斜率由 1 校正为 {slope_corr:.3f}。"
        f"单轮乐观度可以为负（抽样波动），以 {len(detail)} 轮的平均值为准。"
    )

    if plot:
        _plot(detail, c_app, c_corr, slope_corr, metric_cn, res)
    res.save()
    return res


def _plot(detail: pd.DataFrame, c_app: float, c_corr: float, slope_corr: float,
          metric_cn: str, res: Result) -> None:
    from matplotlib.ticker import MaxNLocator

    plt = style()
    fig, axes = plt.subplots(1, 2, figsize=(10.6, 4.0))

    ax = axes[0]
    opt = detail["乐观度"].to_numpy(float)
    ax.hist(opt, bins=min(30, max(8, len(opt) // 8)), color="#BFD3EA",
            edgecolor="white", linewidth=0.6)
    ax.axvline(float(np.mean(opt)), color="#C0392B", lw=1.6,
               label=f"平均乐观度 {np.mean(opt):.3f}")
    ax.set_xlabel(f"{metric_cn} 乐观度（bootstrap − 原样本）")
    ax.set_ylabel("轮数")
    ax.yaxis.set_major_locator(MaxNLocator(integer=True))   # 轮数没有 12.5 轮
    ax.set_title(f"{metric_cn}：表观 {c_app:.3f} → 校正 {c_corr:.3f}", fontsize=11)
    ax.legend(frameon=False, fontsize=9)

    ax = axes[1]
    sl = detail["校准斜率(在原样本)"].to_numpy(float)
    ax.hist(sl, bins=min(30, max(8, len(sl) // 8)), color="#CDE3D4",
            edgecolor="white", linewidth=0.6)
    ax.axvline(1.0, color="#7F8C8D", ls="--", lw=1.2, label="理想值 1")
    ax.axvline(slope_corr, color="#1E6E4E", lw=1.6,
               label=f"校正后 {slope_corr:.3f}")
    ax.set_xlabel("校准斜率（bootstrap 模型在原样本上）")
    ax.set_ylabel("轮数")
    ax.yaxis.set_major_locator(MaxNLocator(integer=True))
    ax.set_title("校准斜率分布：偏离 1 的部分即过拟合", fontsize=11)
    ax.legend(frameon=False, fontsize=9)

    fig.tight_layout()
    res.add_figure(fig, "optimism", save=True)
    plt.close(fig)
