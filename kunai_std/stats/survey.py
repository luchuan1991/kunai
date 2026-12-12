"""复杂抽样设计（survey 加权）：权重、分层、整群（PSU）。

为什么普通回归不能直接用于调查数据
--------------------------------
NHANES、CHARLS、CHNS 这类调查都是**多阶段分层整群抽样**：

* 每个人被抽中的概率不同 → 必须加权，否则样本对总体有偏
* 同一 PSU（县/社区）内的人彼此相似 → 有效样本量小于名义 n，SE 被低估
* 分层设计 → 方差要用层内 PSU 间变异估计

普通 ``mean()`` 或 Logistic 回归给的是"样本内的答案"，不是"总体的答案"，
P 值会偏小（假阳性增多）。本模块用 **Taylor 线性化**（with-replacement 近似）
给出设计校正后的 SE 与 95%CI，并报告设计效应（deff）与有效样本量。

支持
----
* 加权描述：均值、率、分组比较（连续/二分类）
* 加权回归：线性、Logistic（伪似然 + 三明治方差，PSU 层聚合）
* 分层（strata）+ 整群（psu）可单独或同时使用；未给 psu 时按"每行一个 PSU"（保守）

边界
----
* 采用 with-replacement 方差（不要求 fpc）；总体远大于样本时与精确式几乎一致
* 不支持多阶段抽样的中间层权重校准（raking/post-stratification 需先自行算好权重）
* 复杂分位数（加权中位数 CI）未实现，中位数只给点估计
"""
from __future__ import annotations

import re

import numpy as np
import pandas as pd
from scipy import stats as st

from ..core.config import RunContext
from ..core.io import fmt_p, p_stars
from ..core.result import Result
from ..core.validate import require_columns
from .linear import design_matrix
from .logistic import _sigmoid


def _design_arrays(
    df: pd.DataFrame, weight: str, strata: str | None, psu: str | None
) -> dict:
    """整理权重/层/PSU，返回数组与设计自由度。"""
    require_columns(df, [weight] + ([strata] if strata else []) + ([psu] if psu else []),
                    "复杂抽样")
    w = pd.to_numeric(df[weight], errors="coerce").to_numpy(dtype=float)
    if np.any(w < 0) or not np.isfinite(w).all():
        raise ValueError("权重必须为非负有限数")
    if w.sum() <= 0:
        raise ValueError("权重之和为 0")
    s = (df[strata].astype("string").to_numpy() if strata else np.full(len(df), "_all"))
    p = (df[psu].astype("string").to_numpy() if psu
         else np.array([f"r{i}" for i in range(len(df))]))
    n_psu = len(pd.unique(p))
    n_strata = len(pd.unique(s))
    df_design = max(n_psu - n_strata, 1)
    return {"w": w, "strata": s, "psu": p, "df": df_design,
            "n_psu": n_psu, "n_strata": n_strata}


def _taylor_total_var(z: np.ndarray, strata: np.ndarray, psu: np.ndarray) -> float:
    """PSU 汇总后的 Taylor 方差（层内 PSU 间离差平方和）。"""
    frame = pd.DataFrame({"z": z, "h": strata, "p": psu})
    total = 0.0
    for _, g in frame.groupby("h", sort=False):
        psu_tot = g.groupby("p", sort=False)["z"].sum().to_numpy()
        n_h = len(psu_tot)
        if n_h > 1:
            total += n_h / (n_h - 1) * float(((psu_tot - psu_tot.mean()) ** 2).sum())
    return total


def _weighted_mean(y: np.ndarray, d: dict) -> tuple[float, float, float]:
    """加权均值 + 设计 SE + 设计效应。"""
    w = d["w"]
    sw = w.sum()
    mean = float((w * y).sum() / sw)
    z = w * (y - mean) / sw
    var = _taylor_total_var(z, d["strata"], d["psu"])
    se = float(np.sqrt(max(var, 0)))
    # SRS 对照（用于 deff）
    n = len(y)
    var_srs = float(np.var(y, ddof=1) / n) if n > 1 else float("nan")
    deff = var / var_srs if var_srs and var_srs > 0 else float("nan")
    return mean, se, float(deff)


def _ci(est: float, se: float, df: int, alpha: float = 0.05) -> tuple[float, float]:
    if not np.isfinite(se) or se <= 0:
        return est, est
    crit = float(st.t.ppf(1 - alpha / 2, df)) if df < 200 else 1.959964
    return est - crit * se, est + crit * se


def survey_describe(
    df: pd.DataFrame,
    vars: list[str],
    weight: str,
    strata: str | None = None,
    psu: str | None = None,
    by: str | None = None,
    run: RunContext | None = None,
    digits: int = 3,
) -> Result:
    """加权描述：连续变量给加权均值，分类变量给加权率（含设计校正 CI）。"""
    require_columns(df, [weight, *vars] + ([by] if by else []), "加权描述")
    d = _design_arrays(df, weight, strata, psu)
    res = Result.create("复杂抽样加权描述", run, n=int(len(df)), n_psu=d["n_psu"],
                        n_strata=d["n_strata"], design_df=d["df"])

    rows = []
    for v in vars:
        s = df[v]
        if pd.api.types.is_numeric_dtype(s) and s.nunique(dropna=True) > 2:
            mask = s.notna().to_numpy()
            y = pd.to_numeric(s, errors="coerce").to_numpy(dtype=float)[mask]
            ww = d["w"][mask]
            sub = {"w": ww, "strata": d["strata"][mask], "psu": d["psu"][mask], "df": d["df"]}
            mean, se, deff = _weighted_mean(y, sub)
            lo, hi = _ci(mean, se, d["df"])
            rows.append({
                "变量": v, "类型": "连续", "加权均值": round(mean, digits),
                "SE": round(se, digits), "95%CI": f"{lo:.{digits}f}–{hi:.{digits}f}",
                "未加权均值": round(float(np.mean(y)), digits),
                "设计效应": round(deff, 2), "有效样本量": round(len(y) / deff, 0) if deff == deff and deff > 0 else None,
                "n": int(mask.sum()),
            })
        else:
            vc = s.astype("string")
            levels = sorted(vc.dropna().unique().tolist())
            if len(levels) > 6:
                levels = levels[:6]
            for lv in levels:
                ind = (vc == lv).to_numpy().astype(float)
                mask = vc.notna().to_numpy()
                sub = {"w": d["w"][mask], "strata": d["strata"][mask],
                       "psu": d["psu"][mask], "df": d["df"]}
                rate, se, deff = _weighted_mean(ind[mask], sub)
                lo, hi = _ci(rate, se, d["df"])
                rows.append({
                    "变量": f"{v}={lv}", "类型": "分类", "加权均值": round(rate, digits),
                    "SE": round(se, digits),
                    "95%CI": f"{lo:.{digits}f}–{hi:.{digits}f}",
                    "未加权均值": round(float(ind[mask].mean()), digits),
                    "设计效应": round(deff, 2),
                    "有效样本量": round(mask.sum() / deff, 0) if deff == deff and deff > 0 else None,
                    "n": int(mask.sum()),
                })

    table = pd.DataFrame(rows)
    res.add_table("weighted_describe", table)
    res.add_metric("n_psu", d["n_psu"])
    res.add_metric("design_df", d["df"])
    res.add_text(
        f"设计：{d['n_psu']} 个 PSU、{d['n_strata']} 层，设计自由度 {d['df']}；"
        "SE 用 Taylor 线性化（with-replacement 近似）。"
    )
    res.add_text("设计效应>2 说明聚类/加权影响较大，普通分析会明显低估 SE。")

    if by:
        levels = sorted(df[by].dropna().astype("string").unique().tolist())
        brows = []
        for v in vars:
            if not pd.api.types.is_numeric_dtype(df[v]) or df[v].nunique(dropna=True) <= 2:
                continue
            for lv in levels:
                m = (df[by].astype("string") == lv).to_numpy() & df[v].notna().to_numpy()
                if m.sum() < 2:
                    continue
                sub = {"w": d["w"][m], "strata": d["strata"][m], "psu": d["psu"][m],
                       "df": d["df"]}
                mean, se, _ = _weighted_mean(pd.to_numeric(df[v], errors="coerce").to_numpy()[m], sub)
                lo, hi = _ci(mean, se, d["df"])
                brows.append({"变量": v, "组别": lv, "加权均值": round(mean, digits),
                              "SE": round(se, digits),
                              "95%CI": f"{lo:.{digits}f}–{hi:.{digits}f}", "n": int(m.sum())})
        if brows:
            res.add_table("weighted_by_group", pd.DataFrame(brows))

    res.save()
    return res


def _wls(X: np.ndarray, y: np.ndarray, w: np.ndarray) -> np.ndarray:
    xtwx = X.T @ (w[:, None] * X)
    return np.linalg.pinv(xtwx) @ (X.T @ (w * y))


def _weighted_logit(X: np.ndarray, y: np.ndarray, w: np.ndarray,
                    max_iter: int = 100) -> np.ndarray:
    """加权 Logistic（伪似然）IRLS。"""
    beta = np.zeros(X.shape[1])
    for _ in range(max_iter):
        mu = _sigmoid(X @ beta)
        W = w * np.clip(mu * (1 - mu), 1e-8, None)
        z = X @ beta + (y - mu) / np.clip(mu * (1 - mu), 1e-8, None)
        new = _wls(X, z, W)
        if np.max(np.abs(new - beta)) < 1e-8:
            beta = new
            break
        beta = new
    return beta


def _survey_regression_r(
    df: pd.DataFrame, y: str, xs: list[str], weight: str,
    strata: str | None, psu: str | None, family: str,
    run: RunContext | None, digits: int, detail: str,
) -> Result:
    """``survey::svyglm`` 分支：设计对象 + 设计自由度，结果与 R 输出逐位一致。

    列名先换成 y/w/x1..xk 再交给 R：中文列名与 ``-``/空格 在公式里要反引号转义，
    一旦漏转义整条命令就报 parse error，而报错信息指不到"是哪一列"。
    """
    import tempfile
    from pathlib import Path

    from ..rbridge import read_outputs, run_r, write_input

    cols = list(dict.fromkeys([y, weight, *xs,
                               *([strata] if strata else []),
                               *([psu] if psu else [])]))
    data = df[cols].copy().dropna()
    if family == "logistic":
        yv = pd.to_numeric(data[y], errors="coerce")
        if not set(np.unique(yv.dropna())) <= {0.0, 1.0}:
            raise ValueError("Logistic 结局必须是 0/1")
        data[y] = yv
    if len(data) < 10:
        raise ValueError(f"完整样本仅 {len(data)} 例，无法做加权回归")

    safe = pd.DataFrame({"y": data[y], "w": pd.to_numeric(data[weight], errors="coerce")})
    for i, x in enumerate(xs, 1):
        safe[f"x{i}"] = data[x]
    if strata:
        safe["strata"] = data[strata].astype(str)
    if psu:
        safe["psu"] = data[psu].astype(str)
    safe = safe.dropna()
    if psu and safe["psu"].nunique() < 3:
        raise ValueError("PSU 少于 3 个，无法估计设计方差")

    rhs = " + ".join(f"x{i}" for i in range(1, len(xs) + 1))
    formula = f"y ~ {rhs}"
    fam = "quasibinomial()" if family == "logistic" else "gaussian()"
    design = ("svydesign(ids = ~psu, strata = ~strata, weights = ~w, data = d, nest = TRUE)"
              if strata and psu else
              "svydesign(ids = ~psu, weights = ~w, data = d)" if psu else
              "svydesign(ids = ~1, strata = ~strata, weights = ~w, data = d)" if strata else
              "svydesign(ids = ~1, weights = ~w, data = d)")
    code = f"""
suppressPackageStartupMessages(library(survey))
d <- read.csv("input.csv", check.names = FALSE, fileEncoding = "UTF-8")
des <- {design}
fit <- svyglm({formula}, design = des, family = {fam})
dfr <- degf(des)
co <- as.data.frame(summary(fit)$coefficients)
# svyglm 的系数表固定 4 列（Estimate / Std. Error / t value / Pr(>|t|)）；
# 按位置改名而不是按 5 列硬套，否则 names() 长度不匹配直接报错
names(co)[1:4] <- c("est", "se", "t", "p")
co$term <- rownames(co)
crit <- qt(0.975, dfr)
co$lo <- co$est - crit * co$se
co$hi <- co$est + crit * co$se
write.csv(co[, c("term", "est", "se", "t", "p", "lo", "hi")],
          "out_coef.csv", row.names = FALSE, fileEncoding = "UTF-8")
u <- glm({formula}, data = d, family = {fam})
write.csv(data.frame(term = names(coef(u)), est = as.numeric(coef(u))),
          "out_unw.csv", row.names = FALSE, fileEncoding = "UTF-8")
write.csv(data.frame(n = nrow(d), n_psu = length(unique(d$psu)),
                     n_strata = if ("strata" %in% names(d)) length(unique(d$strata)) else 1,
                     design_df = dfr),
          "out_design.csv", row.names = FALSE, fileEncoding = "UTF-8")
"""
    with tempfile.TemporaryDirectory(prefix="kunai_survey_") as tmp:
        write_input(safe, tmp, "input.csv")
        run_r(code, tmp, packages=["survey"])
        tables = read_outputs(tmp)[0]

    co = tables.get("coef")
    if co is None or co.empty:
        raise RuntimeError("svyglm 未返回系数表")

    def _cn_term(term: str) -> str:
        """把 R 的系数名换回中文列名。

        R 对因子会写成 ``x2女``（列名 + 水平），只做整串匹配会把性别那一行
        显示成 ``x2女``，医生看不出是哪个变量。这里按 ``x<序号><水平>`` 拆开，
        还原成 ``性别：女``。
        """
        t = str(term)
        if t == "(Intercept)":
            return "截距"
        m = re.match(r"x(\d+)(.*)", t)
        if m:
            idx = int(m.group(1)) - 1
            if 0 <= idx < len(xs):
                lvl = m.group(2).strip()
                return f"{xs[idx]}：{lvl}" if lvl else xs[idx]
        return t

    names_cn = [_cn_term(t) for t in co["term"]]
    if family == "linear":
        est, lo, hi = co["est"], co["lo"], co["hi"]
        unit = "β"
    else:
        est, lo, hi = np.exp(co["est"]), np.exp(co["lo"]), np.exp(co["hi"])
        unit = "OR"
    table = pd.DataFrame({
        "变量": names_cn, unit: np.round(est, digits),
        "SE(log尺度)" if family == "logistic" else "SE": np.round(co["se"], digits),
        f"{unit} 95%CI下限": np.round(lo, digits),
        f"{unit} 95%CI上限": np.round(hi, digits),
        "t": np.round(co["t"], 3),
        "P值": [fmt_p(float(v)) + p_stars(float(v)) for v in co["p"]],
    })
    unw = tables.get("unw")
    if unw is not None and not unw.empty:
        umap = {_cn_term(str(t)): v for t, v in zip(unw["term"], unw["est"])}
        uvals = np.array([umap.get(n, np.nan) for n in names_cn], dtype=float)
        table["未加权估计"] = np.round(uvals if family == "linear" else np.exp(uvals), digits)

    des = tables.get("design")
    n_psu = int(des["n_psu"].iloc[0]) if des is not None else int(safe["psu"].nunique())
    n_strata = int(des["n_strata"].iloc[0]) if des is not None else 1
    dfr = int(des["design_df"].iloc[0]) if des is not None else max(n_psu - n_strata, 1)

    res = Result.create("复杂抽样加权回归（R survey）", run, n=int(len(safe)),
                        n_psu=n_psu, design_df=dfr, family=family, engine="r:survey")
    res.add_table("weighted_model", table)
    res.add_metric("n_psu", n_psu)
    res.add_metric("n_strata", n_strata)
    res.add_metric("design_df", dfr)
    res.add_metric("engine", "r:survey")
    res.add_text(f"引擎：survey::svyglm（{detail}）；设计自由度 degf = {dfr}。"
                 "方差为 Taylor 线性化（with-replacement 近似），与 R 输出一致。")
    res.add_text("「未加权估计」列为普通 glm 的结果，用来看设计（权重+分层+整群）"
                 "把结论改变了多少；论文应报告加权结果。")
    res.save()
    return res


def survey_regression(
    df: pd.DataFrame,
    y: str,
    xs: list[str],
    weight: str,
    strata: str | None = None,
    psu: str | None = None,
    family: str = "linear",
    run: RunContext | None = None,
    digits: int = 3,
    engine: str = "auto",
) -> Result:
    """加权回归（线性 / Logistic），设计校正方差。

    ``engine``
        ``auto``（默认）装了 R + survey 就走 ``survey::svyglm``（Taylor 线性化、
        ``degf()`` 自由度，与文献口径一致）；没装则回退本模块的 Python 三明治实现。
        ``r`` 强制 R（缺包直接报错），``python`` 强制 Python。实际引擎写进
        ``metrics.engine``，方法学部分据此如实交代。

    参数
    ----
    weight
        抽样权重列（设计权重，不是频数权重；不要求整数）。
    strata / psu
        分层与整群变量。只给 psu 不给 strata 时视为单层整群抽样。
    family
        ``linear`` 或 ``logistic``。

    说明
    ----
    Python 分支：伪似然估计（权重归一化到均值 1，避免数值溢出）；
    SE 用线性化三明治 ``V = A⁻¹ [Σ_h n_h/(n_h−1) Σ_j (u_hj−ū_h)(…)'] A⁻¹``。
    """
    if family not in {"linear", "logistic"}:
        raise ValueError("family 只能是 linear 或 logistic")
    require_columns(df, [y, weight, *xs], "加权回归")

    from .r_backend import resolve_engine

    eng, detail = resolve_engine(engine, ("survey",))
    if eng == "r":
        return _survey_regression_r(df, y, xs, weight, strata, psu, family,
                                    run, digits, detail)
    cols = list(dict.fromkeys([y, weight, *xs,
                               *([strata] if strata else []),
                               *([psu] if psu else [])]))
    data = df[cols].copy()
    data[y] = pd.to_numeric(data[y], errors="coerce") if family == "linear" else data[y]
    data = data.dropna()
    d = _design_arrays(data, weight, strata, psu)
    if d["n_psu"] < 3:
        raise ValueError("PSU 少于 3 个，无法估计设计方差")

    X, names, refs = design_matrix(data, xs)
    if family == "linear":
        yv = pd.to_numeric(data[y], errors="coerce").to_numpy(dtype=float)
    else:
        yv = pd.to_numeric(data[y], errors="coerce").to_numpy(dtype=float)
        if not set(np.unique(yv)) <= {0.0, 1.0}:
            raise ValueError("Logistic 结局必须是 0/1")
    w = d["w"] / d["w"].mean()   # 归一化，改善数值条件

    if family == "linear":
        beta = _wls(X, yv, w)
        mu = X @ beta
        resid = yv - mu
        A = X.T @ (w[:, None] * X)
        score = X * (w * resid)[:, None]
    else:
        beta = _weighted_logit(X, yv, w)
        mu = _sigmoid(X @ beta)
        s = np.clip(mu * (1 - mu), 1e-8, None)
        A = (X * (w * s)[:, None]).T @ X
        score = X * (w * (yv - mu))[:, None]

    # 线性化 meat：PSU 内求 score 和
    frame = pd.DataFrame(score)
    frame["_h"] = d["strata"]
    frame["_p"] = d["psu"]
    meat = np.zeros((X.shape[1], X.shape[1]))
    for _, g in frame.groupby("_h", sort=False):
        psu_tot = g.groupby("_p", sort=False).sum(numeric_only=True).to_numpy()
        n_h = len(psu_tot)
        if n_h < 2:
            continue
        dev = psu_tot - psu_tot.mean(axis=0)
        meat += n_h / (n_h - 1) * (dev.T @ dev)
    Ainv = np.linalg.pinv(A)
    cov = Ainv @ meat @ Ainv
    se = np.sqrt(np.maximum(np.diag(cov), 0))
    df_res = d["df"]
    crit = float(st.t.ppf(0.975, df_res)) if df_res < 200 else 1.959964
    tval = np.divide(beta, se, out=np.full_like(beta, np.nan), where=se > 0)
    pval = 2 * st.t.sf(np.abs(tval), df_res)

    if family == "linear":
        est, lo, hi = beta, beta - crit * se, beta + crit * se
        unit = "β"
    else:
        est = np.exp(beta)
        lo, hi = np.exp(beta - crit * se), np.exp(beta + crit * se)
        unit = "OR"

    table = pd.DataFrame({
        "变量": names, unit: np.round(est, digits),
        "SE(log尺度)" if family == "logistic" else "SE": np.round(se, digits),
        f"{unit} 95%CI下限": np.round(lo, digits),
        f"{unit} 95%CI上限": np.round(hi, digits),
        "t": np.round(tval, 3),
        "P值": [fmt_p(float(v)) + p_stars(float(v)) for v in pval],
    })
    # 未加权估计作对照（展示设计带来的差别）
    unw = (_wls(X, yv, np.ones_like(w)) if family == "linear"
           else _weighted_logit(X, yv, np.ones_like(w)))
    unw_est = unw if family == "linear" else np.exp(unw)
    table["未加权估计"] = np.round(unw_est, digits)

    res = Result.create("复杂抽样加权回归", run, n=int(len(data)), n_psu=d["n_psu"],
                        design_df=df_res, family=family)
    res.add_table("weighted_model", table)
    res.add_metric("n_psu", d["n_psu"])
    res.add_metric("design_df", df_res)
    if refs:
        res.add_metric("reference_levels", refs)
        res.add_text("分类变量参考水平：" + "；".join(f"{k}={v}" for k, v in refs.items()))
    res.add_text(
        f"伪似然估计 + Taylor 线性化三明治方差；{d['n_psu']} 个 PSU、"
        f"{d['n_strata']} 层，设计自由度 {df_res}。"
    )
    res.add_text(
        "「未加权估计」列用于对照：若与加权结果差异明显，说明抽样设计不可忽略。"
    )
    if family == "logistic":
        res.add_text("注意：加权 Logistic 的 OR 解释为总体平均效应（条件于协变量）。")
    res.save()
    return res
