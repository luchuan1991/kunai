"""KM 曲线绘制与中位生存时间（对应 Zstats「KM曲线的绘制」）。

界面上五个折叠面板，本模块逐一对应
--------------------------------
| 界面面板 | 参数 |
|----------|------|
| 生存曲线图设置 | ``conf_int``（置信带）、``censor``（删失标记）、``colors``、``lw`` |
| 坐标轴和标签设置 | ``xlabel`` / ``ylabel`` / ``title`` / ``xlim`` / ``ylim`` / ``breaks`` |
| P值设置 | ``p_value``（是否标 Log-rank P）、``p_xy``（位置） |
| 风险表设置 | ``risk_table``、``risk_breaks`` |
| KM曲线下载设置 | ``dpi`` / ``fmt`` |

中位生存时间的 CI 为什么有五种算法
--------------------------------
KM 曲线上的 S(t) 是偏态的（贴近 0 或 1 时更明显），直接在 S 上做 ±1.96SE 得到的区间
可能越界、覆盖也差。R ``survfit`` 用 ``conf.type`` 允许换尺度：

* ``plain``：不做变换，S±1.96SE（最容易越界，仅作对照）
* ``log``：在 log(S) 上算区间再变换回来（默认，最常用）
* ``log-log``：在 log(−log S) 上算，保证区间落在 (0,1) 且更对称（小样本推荐）
* ``logit``：在 logit(S) 上算
* ``arcsin``：在 arcsin(√S) 上算（方差稳定变换）

**中位数的 CI 不是"中位数±1.96SE"**：它是"CI 曲线与 0.5 的交点"——
上限为第一个使 CI 下限 ≤0.5 的时刻，下限为第一个使 CI 上限 ≤0.5 的时刻。
本模块按此定义实现，与 R 一致。样本量小或删失多时中位数可能"未达到"（NA），要如实写。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats as st

from ..core import theme  # 配图配色
from .common import avoid_legend_clash, nice_breaks, p_label, parse_exports
from ..core.config import RunContext
from ..core.io import fmt_p, style
from ..core.result import Result
from ..core.validate import coerce_binary, require_columns
from .survival import km_curve, logrank, median_survival

_CI_TYPES = {"log": "log（对数）", "log-log": "log-log（互补双对数）",
             "plain": "plain（不变换）", "logit": "logit（逻辑）",
             "arcsin": "arcsin（反正弦）"}

_PALETTE = theme.palette()
theme.register(globals(), "_PALETTE")


def _z(alpha: float) -> float:
    return float(st.norm.ppf(1 - alpha / 2))


def surv_ci(surv: float, se: float, method: str, z: float) -> tuple[float, float]:
    """按指定尺度变换给出 S(t) 的置信区间。``se`` 是 Greenwood 的 SE(S)。"""
    # S=1 且 SE=0 的时刻（t=0）区间就是 [1,1]。若照下面走变换，S 会被截到
    # 1-1e-9，区间变成无意义的 0.999999999 —— 落到表格里很难看，也会让人以为
    # 区间宽度不为 0。这里先短路。
    if se <= 0:
        return min(max(float(surv), 0.0), 1.0), min(max(float(surv), 0.0), 1.0)
    s = min(max(float(surv), 1e-9), 1 - 1e-9)
    se = max(float(se), 0.0)
    if method == "plain":
        return max(0.0, s - z * se), min(1.0, s + z * se)
    if method == "log":
        if s <= 0:
            return 0.0, 0.0
        lo = s * np.exp(-z * se / s)
        hi = s * np.exp(z * se / s)
        return float(max(0.0, lo)), float(min(1.0, hi))
    if method == "log-log":
        if s <= 0 or s >= 1:
            return s, s
        inner = se / (s * abs(np.log(s)))
        lo = s ** np.exp(z * inner)
        hi = s ** np.exp(-z * inner)
        return float(max(0.0, min(lo, hi))), float(min(1.0, max(lo, hi)))
    if method == "logit":
        lg = np.log(s / (1 - s))
        se_lg = se / (s * (1 - s))
        lo = 1 / (1 + np.exp(-(lg - z * se_lg)))
        hi = 1 / (1 + np.exp(-(lg + z * se_lg)))
        return float(lo), float(hi)
    # arcsin：δ 法，SE(arcsin√S) = SE(S) / (2√(S(1−S)))
    a = np.arcsin(np.sqrt(s))
    se_a = se / max(2 * np.sqrt(s * (1 - s)), 1e-12)
    lo = np.sin(max(a - z * se_a, 0.0)) ** 2
    hi = np.sin(min(a + z * se_a, np.pi / 2)) ** 2
    return float(lo), float(hi)


def curve_with_ci(time: np.ndarray, event: np.ndarray, method: str = "log",
                  alpha: float = 0.05) -> pd.DataFrame:
    """KM 曲线 + 指定尺度的置信区间。"""
    base = km_curve(time, event)
    z = _z(alpha)
    lo, hi = [], []
    for r in base.itertuples():
        a, b = surv_ci(float(r.surv), float(getattr(r, "se", 0.0)), method, z)
        lo.append(a)
        hi.append(b)
    out = base.copy()
    out["ci_low"] = lo
    out["ci_high"] = hi
    return out


def median_with_ci(curve: pd.DataFrame) -> tuple[float, float, float]:
    """中位数与它的置信区间：CI 曲线与 0.5 的交点（与 R survfit 一致）。

    返回 ``(median, lo, hi)``；未达到时返回 nan。
    """
    med = median_survival(curve)
    # 中位数 CI = 置信带覆盖 0.5 的那段时间：
    # 起点 = 置信下限首次 ≤0.5（此前可确信 S>0.5），
    # 终点 = 置信上限首次 ≤0.5（此后可确信 S<0.5）。
    starts = curve[curve["ci_low"] <= 0.5]
    ends = curve[curve["ci_high"] <= 0.5]
    lo = float(starts["time"].iloc[0]) if not starts.empty else float("nan")
    hi = float(ends["time"].iloc[0]) if not ends.empty else float("nan")
    if lo == lo and hi == hi and hi < lo:      # 数值异常时交换，避免出现"下限>上限"
        lo, hi = hi, lo
    return med, lo, hi


def _risk_counts(time: np.ndarray, group: np.ndarray | None, breaks: list[float],
                 levels: list[str] | None = None) -> pd.DataFrame:
    rows = []
    if group is None:
        for b in breaks:
            rows.append({"时间": b, "风险人数": int((time >= b).sum())})
        return pd.DataFrame(rows)
    for lv in levels or []:
        m = group == lv
        row = {"组别": lv}
        for b in breaks:
            row[f"{b:g}"] = int((time[m] >= b).sum())
        rows.append(row)
    return pd.DataFrame(rows)


def km_analysis(
    df: pd.DataFrame,
    time: str,
    event: str,
    group: str | None = None,
    run: RunContext | None = None,
    median_method: str = "log",
    alpha: float = 0.05,
    conf_int: bool = True,
    censor: bool = True,
    p_value: bool = True,
    p_xy: tuple[float, float] = (0.02, 0.06),
    risk_table: bool = True,
    risk_breaks: list[float] | None = None,
    colors: list[str] | None = None,
    lw: float = 1.8,
    xlabel: str | None = None,
    ylabel: str = "生存概率",
    title: str | None = None,
    xlim: tuple[float, float] | None = None,
    ylim: tuple[float, float] = (0, 1.02),
    breaks: int = 6,
    dpi: int = 300,
    fmt: str = "png",
    export: str | tuple[str, ...] | None = None,
    plot: bool = True,
) -> Result:
    """KM 曲线 + 中位生存时间表（界面「KM曲线的绘制」）。

    ``median_method``
        中位生存时间 CI 的变换：``log``（默认）/ ``log-log`` / ``plain`` /
        ``logit`` / ``arcsin``。中位数本身不受影响，只有 CI 变。

    输出
    ----
    ``median_survival``：每组 n、事件数、中位数（95%CI）、CI 方法；
    ``km_points``：曲线点（含 CI）；
    ``risk_table``：风险人数表（与图上风险表同源）。
    """
    if median_method not in _CI_TYPES:
        raise ValueError(f"median_method 只能是 {list(_CI_TYPES)}")
    require_columns(df, [time, event] + ([group] if group else []), "KM 曲线")
    data = df[[c for c in dict.fromkeys([time, event] + ([group] if group else []))]].copy()
    data[event] = coerce_binary(data[event], event)
    data[time] = pd.to_numeric(data[time], errors="coerce")
    data = data.dropna(subset=[time, event] + ([group] if group else []))
    data = data[data[time] >= 0]
    if len(data) < 10:
        raise ValueError(f"有效样本仅 {len(data)} 例")
    t = data[time].to_numpy(dtype=float)
    e = data[event].to_numpy(dtype=int)

    res = Result.create("KM 曲线", run, n=int(len(data)), events=int(e.sum()),
                        median_method=median_method, conf_type=_CI_TYPES[median_method])
    levels = sorted(data[group].dropna().astype("string").unique().tolist()) if group else []
    gt = data[group].astype("string").to_numpy() if group else None

    curves: dict[str, pd.DataFrame] = {}
    med_rows = []
    for lv in (levels or ["全部"]):
        m = (gt == lv) if group else np.ones(len(t), dtype=bool)
        curve = curve_with_ci(t[m], e[m], median_method, alpha)
        curves[lv] = curve
        med, lo, hi = median_with_ci(curve)
        med_rows.append({
            "组别": lv, "n": int(m.sum()), "事件数": int(e[m].sum()),
            "中位生存时间": "未达到" if med != med else round(med, 2),
            f"{int((1 - alpha) * 100)}%CI下限": "-" if lo != lo else round(lo, 2),
            f"{int((1 - alpha) * 100)}%CI上限": "-" if hi != hi else round(hi, 2),
            "CI变换方法": _CI_TYPES[median_method],
        })
        res.add_metric(f"median_{lv}" if group else "median_survival",
                       "未达到" if med != med else round(med, 2))

    med_tbl = pd.DataFrame(med_rows)
    res.add_table("median_survival", med_tbl)

    # 多组时各组的随访终点不同，曲线长度就不一样，横轴上会看到一条先断、另一条
    # 还在走。R survfit 默认把每条曲线都水平延长到全局最大观察时间，这里补齐，
    # 只加"当前 S 值保持不变"的点，不影响任何统计量。
    gmax = float(np.max(t))
    for k, c in list(curves.items()):
        if not c.empty and float(c["time"].iloc[-1]) < gmax:
            tail = c.iloc[[-1]].copy()
            tail.loc[tail.index[0], "time"] = gmax
            curves[k] = pd.concat([c, tail], ignore_index=True)

    res.add_table("km_points", pd.concat([c.assign(组别=k) for k, c in curves.items()],
                                         ignore_index=True))

    p_text = None
    if group and len(levels) >= 2:
        chi2, p, dof = logrank(t, e, gt)
        p_text = f"Log-rank {p_label(p)}"
        res.add_metric("logrank_chi2", round(float(chi2), 3))
        res.add_metric("logrank_p", fmt_p(p))
        res.add_text(f"{group} 各组生存曲线比较：Log-rank χ²={chi2:.2f}，df={dof}，{p_label(p)}。")
        if p == p and p < 0.05:
            res.add_text("组间差异有统计学意义；报告时仍需给各组中位数与事件数，不能只给 P。")

    if risk_breaks is None:
        risk_breaks = nice_breaks(float(np.max(t)))
    risk_tbl = _risk_counts(t, gt, risk_breaks, levels)
    res.add_table("risk_table", risk_tbl)

    if plot:
        plt = style()
        n_rows = 2 if risk_table else 1
        heights = [3.6, 1.0] if risk_table else [4.2]
        fig, axes = plt.subplots(n_rows, 1, figsize=(6.6, 4.6),
                                 gridspec_kw={"height_ratios": heights}, sharex=True)
        ax = axes[0] if risk_table else axes
        colors = colors or _PALETTE
        for i, lv in enumerate(levels or ["全部"]):
            c = curves[lv]
            col = colors[i % len(colors)]
            label = f"{lv}（n={int((gt == lv).sum())}）" if group else f"全部（n={len(t)}）"
            ax.step(c["time"], c["surv"], where="post", color=col, lw=lw, label=label)
            if conf_int:
                ax.fill_between(c["time"], c["ci_low"], c["ci_high"], step="post",
                                color=col, alpha=0.16, lw=0)
            if censor:
                cens = data if not group else data[data[group].astype("string") == lv]
                ct = cens.loc[cens[event] == 0, time].to_numpy(dtype=float)
                if ct.size:
                    cs = []
                    for x in ct:
                        prev = c[c["time"] <= x]
                        cs.append(float(prev["surv"].iloc[-1]) if not prev.empty else 1.0)
                    ax.plot(ct, cs, linestyle="none", marker="+", ms=5, color=col, mew=0.8)
        p_txt = None
        if p_value and p_text:
            p_txt = ax.text(p_xy[0], p_xy[1], p_text, transform=ax.transAxes, fontsize=9,
                            ha="left", va="bottom")
        ax.set_ylabel(ylabel)
        ax.set_ylim(*ylim)
        ax.set_title(title or ("Kaplan-Meier 生存曲线"))
        ax.grid(ls=":", color="#ededed")
        ax.set_axisbelow(True)
        leg = ax.legend(frameon=False, fontsize=9)
        if xlim:
            ax.set_xlim(*xlim)
        # 两侧留一点白：横轴从 0 开始时，"0" 那一列风险人数会紧贴 y 轴刻度标签，
        # 图上就成了 "AVF231" 连在一起。R 的 xaxs="r" 默认也留 4%。
        lo_, hi_ = ax.get_xlim()
        pad = 0.03 * (hi_ - lo_)
        ax.set_xlim(lo_ - pad, hi_ + pad)
        from matplotlib.ticker import MaxNLocator

        if risk_table:
            # 风险表的每个数字都落在对应刻度正下方。若让两个轴各自自动取刻度，
            # 表里的 "30" 很可能不在横轴的 "30" 上，审稿人一眼就看出来。
            ax.set_xticks(risk_breaks)
        else:
            ax.xaxis.set_major_locator(MaxNLocator(nbins=breaks))

        if risk_table:
            ax2 = axes[1]
            labels = levels or ["全部"]
            k = len(labels)
            ypos = np.arange(k)[::-1]
            ax2.set_ylim(-0.6, k - 0.4)
            ax2.set_xlim(*ax.get_xlim())
            ax2.set_yticks(ypos, labels, fontsize=8.5)
            ax2.tick_params(axis="y", length=0)
            for i in range(k):
                row = risk_tbl.iloc[i]
                for b in risk_breaks:
                    key = f"{b:g}"
                    if key in row.index:
                        ax2.text(b, ypos[i], str(row[key]), ha="center", va="center",
                                 fontsize=8.5)
            ax2.set_xlabel(xlabel or f"时间（{time}）")
            ax2.set_ylabel("风险人数", fontsize=8.5, rotation=0, labelpad=26, va="center")
            for spine in ("top", "right", "left"):
                ax2.spines[spine].set_visible(False)
        else:
            ax.set_xlabel(xlabel or f"时间（{time}）")
        if p_txt is not None:
            avoid_legend_clash(fig, ax, p_txt, leg)
        fig.tight_layout()
        key = "km_curve" if fmt == "png" else f"km_curve.{fmt}"
        res.add_figure(fig, key, dpi=dpi)
        plt.close(fig)

    res.add_text(
        "中位生存时间的 95%CI 由置信带与 0.5 的交点确定（不是中位数±1.96SE）；"
        f"本次用 {_CI_TYPES[median_method]} 变换。"
    )
    _export(res, export, median_method)
    res.save()
    return res


def _export(res: Result, export, median_method: str) -> None:
    exports = parse_exports(export)
    if not exports:
        return
    from ._docx_table import write_docx_table
    from ._xlsx_table import write_xlsx_table

    files: list[str] = []
    for key in ("median_survival", "risk_table"):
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
                                              title="表 中位生存时间")))
    if files:
        res.add_metric("files", files)
