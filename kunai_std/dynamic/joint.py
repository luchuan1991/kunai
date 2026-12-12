"""纵向指标与生存结局的联合建模（联合模型 / 两步法）。

要回答的问题
------------
"每次透析的 spKt/V（或透前血压）与心血管事件的关系"——这里纵向指标是**随时间变化**
的，生存结局是"到事件的时间"。直接拿基线值做 Cox 会丢掉轨迹信息；把每次测量当独立
协变量又会违反独立性假设。

两种做法
--------
1. **两步法**（本模块默认）：先对每个人拟合纵向轨迹，取个体截距/斜率，再放进 Cox。
   实现简单、可解释（"斜率每下降 1 单位，HR=1.32"），但个体估计有测量误差，
   系数会被**衰减**（attenuation bias），且忽略纵向与生存的相互依赖。
2. **联合模型**（R ``JM`` / ``joineRML``）：纵向与生存共享随机效应，用联合似然估计，
   无衰减偏倚，还能做"当前值/斜率"的动态预测。需 R，本机没装时只生成复核脚本。

因此本模块的定位是：**先给出可解释的两步法结果，同时把 R 复核脚本写好**。
投稿时如果审稿人要求联合模型，直接跑脚本，不必重做分析。

关键提醒
--------
* 纵向测量次数 <3 的人无法估斜率，只能给截距，需在方法里说明如何处理；
* 事件数决定能放几个参数（EPV≥10），别把整条轨迹都塞进模型；
* 两步法的 HR 与联合模型的 HR 不能混着比，报告时要写清用的是哪种。
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..core.config import RunContext
from ..core.io import fmt_p, p_stars
from ..core.result import Result
from ..core.validate import coerce_binary, require_columns, binary_array
from ..stats.survival import cox_fit


def _subject_slopes(
    long_df: pd.DataFrame, id: str, time: str, marker: str, min_points: int = 3
) -> pd.DataFrame:
    """逐人 OLS 拟合 marker ~ time，返回截距与斜率。"""
    rows = []
    for pid, g in long_df.groupby(id, sort=False):
        x = pd.to_numeric(g[time], errors="coerce").to_numpy(dtype=float)
        y = pd.to_numeric(g[marker], errors="coerce").to_numpy(dtype=float)
        ok = np.isfinite(x) & np.isfinite(y)
        x, y = x[ok], y[ok]
        if len(x) < min_points:
            rows.append({"ID": pid, "测量次数": len(x),
                         "平均测量值": float(y.mean()) if len(y) else np.nan,
                         "斜率": np.nan})
            continue
        xm = x.mean()
        denom = float(((x - xm) ** 2).sum())
        slope = float(((x - xm) * (y - y.mean())).sum() / denom) if denom > 0 else np.nan
        # 用「平均测量值」而不是外推到 t=0 的截距：后者与斜率强相关，
        # 一起放进 Cox 会把标准误放大到不可解释（本项目踩过）
        rows.append({"ID": pid, "测量次数": len(x),
                     "平均测量值": float(y.mean()), "斜率": slope})
    return pd.DataFrame(rows)


def joint_model(
    long_df: pd.DataFrame,
    surv_df: pd.DataFrame,
    id: str,
    time_long: str,
    marker: str,
    time_surv: str,
    event: str,
    covariates: list[str] | None = None,
    min_points: int = 3,
    digits: int = 3,
    run: RunContext | None = None,
) -> Result:
    """两步法：纵向指标 → 个体截距/斜率 → Cox。

    ``long_df``
        一行一次测量（id, time_long, marker）。
    ``surv_df``
        一行一个患者（id, time_surv, event, covariates）。
    ``covariates``
        进入 Cox 的基线协变量（age、sex 等）。
    """
    require_columns(long_df, [id, time_long, marker], "纵向数据")
    require_columns(surv_df, [id, time_surv, event], "生存数据")
    sl = _subject_slopes(long_df, id, time_long, marker, min_points=min_points)
    n_short = int(sl["斜率"].isna().sum())

    d = surv_df.copy()
    d[event] = binary_array(d[event], event)
    d[time_surv] = pd.to_numeric(d[time_surv], errors="coerce")
    d = d.merge(sl.rename(columns={"ID": id}), on=id, how="left")
    d = d[np.isfinite(d[time_surv]) & (d[time_surv] > 0)]
    complete = d.dropna(subset=["平均测量值", "斜率",
                                *([c for c in (covariates or []) if c in d.columns])])
    if len(complete) < 30 or int(complete[event].sum()) < 10:
        raise ValueError(
            f"可用样本 {len(complete)} 例、事件 {int(complete[event].sum())} 例，"
            "联合建模至少需要 30 例与 10 个事件"
        )

    terms = ["平均测量值", "斜率", *[c for c in (covariates or []) if c in complete.columns]]
    from ..stats.linear import design_matrix

    X, names, _ = design_matrix(complete, terms)
    fit = cox_fit(X[:, 1:], complete[time_surv].to_numpy(dtype=float),
                  complete[event].to_numpy(dtype=int))

    res = Result.create("纵向与生存联合建模（两步法）", run,
                        n=int(len(complete)), events=int(complete[event].sum()),
                        n_terms=len(names) - 1)
    rows = []
    for i, nm in enumerate(names[1:]):
        b, s_ = float(fit["beta"][i]), float(fit["se"][i])
        p = float(2 * st_norm_sf(abs(b / s_))) if s_ > 0 else float("nan")
        rows.append({
            "变量": nm, "β": round(b, digits), "SE": round(s_, digits),
            "HR": round(float(np.exp(b)), digits),
            "HR 95%CI": f"{np.exp(b - 1.96 * s_):.{digits}f}–{np.exp(b + 1.96 * s_):.{digits}f}",
            "P值": fmt_p(p) + p_stars(p) if np.isfinite(p) else "-",
        })
    res.add_table("cox", pd.DataFrame(rows))
    res.add_table("trajectories", sl.head(50), save=False)
    res.add_metric("n_short_trajectory", n_short)

    if n_short:
        res.warn(f"{n_short} 人测量次数 <{min_points}，无法估计斜率（只用截距或排除），"
                 "需在方法中说明处理方式")
    res.add_text(
        "两步法：先对每人拟合纵向轨迹取截距/斜率，再放入 Cox。"
        "HR 的解释是「个体斜率每增加 1 单位」的风险比。"
    )
    res.add_text(
        "两点局限：①个体轨迹有测量误差，回归系数会向 0 衰减（attenuation）；"
        "②纵向指标与生存时间可能相互依赖，两步法忽略这一点。"
        "正式投稿若审稿人要求联合模型，请用已生成的 R 脚本复核。"
    )

    # R 复核脚本（JM 包）
    try:
        covs = " + ".join([c for c in (covariates or []) if c in complete.columns])
        r_txt = (
            "# 联合模型复核（R JM 包）\n"
            "# install.packages(c('JM','survival'))\n"
            "library(JM)\n"
            f"long <- read.csv('{res.run.path('joint_long.csv').as_posix()}')\n"
            f"surv <- read.csv('{res.run.path('joint_surv.csv').as_posix()}')\n"
            f"lmeFit <- lme({marker} ~ {time_long}, random = ~ {time_long} | {id}, data = long)\n"
            f"coxFit <- coxph(Surv({time_surv}, {event}) ~ {covs or '1'}, data = surv, x = TRUE)\n"
            "jointFit <- jointModel(lmeFit, coxFit, timeVar = '" + time_long + "')\n"
            "summary(jointFit)\n"
        )
        long_df.to_csv(res.run.path("joint_long.csv"), index=False, encoding="utf-8-sig")
        surv_df.to_csv(res.run.path("joint_surv.csv"), index=False, encoding="utf-8-sig")
        rp = res.run.path("joint_check.R")
        rp.write_text(r_txt, encoding="utf-8")
        res.add_text(f"R 复核脚本：{rp.name}（配套 joint_long.csv / joint_surv.csv）。"
                     "两步法与联合模型的 HR 方向应一致，数值可能差 10%–30%。")
    except Exception as exc:      # pragma: no cover
        res.warn(f"R 脚本写出失败：{type(exc).__name__}")

    res.save()
    return res


def st_norm_sf(x: float) -> float:
    from scipy import stats as st

    return float(st.norm.sf(x))
