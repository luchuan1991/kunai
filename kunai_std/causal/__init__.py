"""因果推断：E-value、工具变量、IPTW、双重差分、中介效应、孟德尔随机化。

为什么单独一条线
--------------
"相关性 ≠ 因果"在临床论文里是最常被审稿人打回的点。本模块把四种最常用的
因果工具做成"给数据就能出数"的函数，全部只依赖 numpy/scipy：

| 方法 | 解决的问题 | 关键假设 |
|------|-----------|---------|
| **E-value** | 需要多强的未测混杂才能推翻结论 | 无（敏感性分析，不依赖模型） |
| **工具变量 2SLS** | 有未测混杂但有外生工具（如基因、政策） | 相关性、排他性、单调性 |
| **IPTW** | 观察性数据里控制已测混杂 | 无未测混杂、正性假设 |
| **DiD** | 政策/干预前后对比，控制不随时间变的混杂 | 平行趋势 |
| **中介分析** | X 通过 M 影响 Y 的比例 | 无未测的 M-Y 混杂（强假设） |
| **孟德尔随机化** | 用遗传变异做工具，估计暴露→结局 | 三条 MR 假设（见 `causal.mr`） |

每个结论都附带"假设是否可能成立"的提示，而不是只给一个 P 值。
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd
from scipy import stats as st

from ..core.config import RunContext
from ..core.io import fmt_p
from ..core.result import Result
from . import mr  # noqa: E402  （MR 单开子模块，避免本文件过长）


def _as_num(series: pd.Series, name: str = "") -> tuple[pd.Series, str | None]:
    """数值化一列：数字原样；两水平文字按 0/1 编码并返回参照水平。

    原来各处直接 ``pd.to_numeric(errors="coerce")``，遇到性别（男/女）、糖尿病
    （有/无）会整列变 NaN，下游 dropna 之后报"有效样本 0 例"、或者静默算出
    NaN 系数 —— 提示指向"数据不够"，其实是编码没做，方向完全错了。
    """
    num = pd.to_numeric(series, errors="coerce")
    if series.isna().all() or num.notna().sum() >= series.notna().sum():
        return num, None
    vals = [str(v) for v in series.dropna().unique()]
    if len(vals) == 2:
        ref = sorted(vals)[0]
        code = (series.astype(str) != ref).astype(float)
        code[series.isna()] = np.nan
        return code, ref
    raise ValueError(
        f"「{name or '该列'}」不是数值列，且水平数为 {len(vals)}（{vals[:5]}）；"
        "请先用『数据处理 → 重编码』把它做成 0/1，或改用数值列")


# ---------------------------------------------------------------------------
# E-value
# ---------------------------------------------------------------------------
def _rr_from(measure: str, est: float) -> float:
    """把 OR/HR 近似转换为 RR（VanderWeele 推荐的做法）。"""
    m = measure.upper()
    if est <= 0:
        raise ValueError("效应值必须为正")
    if m == "RR":
        return est
    if m == "OR":
        # 常见结局用 sqrt 近似（保守方向），罕见结局 OR≈RR
        return math.sqrt(est)
    if m == "HR":
        # HR → RR：VanderWeele 的指数近似，对 <1 的 HR 取倒数后同式
        e = est if est >= 1 else 1 / est
        rr = (1 - 0.5 ** math.sqrt(e)) / (1 - 0.5 ** math.sqrt(1 / e))
        return rr if est >= 1 else 1 / rr
    raise ValueError("measure 只能是 RR / OR / HR")


def e_value(estimate: float, ci_low: float | None = None, ci_high: float | None = None,
            measure: str = "RR") -> dict:
    """E-value：推翻该关联所需的未测混杂强度（风险比尺度）。

    返回点估计与置信区间下限各自的 E-value。**E-value 越小，结论越脆弱**；
    超过 2 一般认为是较稳健的关联（经验判断，不是硬阈值）。
    """
    rr = _rr_from(measure, float(estimate))

    def _ev(r: float) -> float:
        return r + math.sqrt(r * (r - 1)) if r >= 1 else 1 / (1 / r + math.sqrt(1 / r * (1 / r - 1)))

    out = {"measure": measure.upper(), "estimate": float(estimate), "rr_approx": round(rr, 4),
           "e_value_point": round(_ev(rr if rr >= 1 else 1 / rr), 4)}
    if ci_low is not None and ci_high is not None:
        bound = ci_low if (ci_low > 1 or ci_high < 1) and abs(ci_low - 1) < abs(ci_high - 1) else ci_high
        if (ci_low <= 1 <= ci_high):
            out["e_value_ci"] = 1.0
            out["note"] = "置信区间已跨过无效值，无需 E-value 讨论"
        else:
            r_b = _rr_from(measure, float(bound))
            out["e_value_ci"] = round(_ev(r_b if r_b >= 1 else 1 / r_b), 4)
    return out


# ---------------------------------------------------------------------------
# 工具变量（2SLS）
# ---------------------------------------------------------------------------
def iv_2sls(y, d, z, covariates=None) -> dict:
    """两阶段最小二乘。``d`` 为内生处理，``z`` 为工具变量（可多个）。

    返回处理效应、稳健标准误、95%CI、第一阶段 F（弱工具判断：F>10 尚可）。
    """
    y = np.asarray(y, dtype=float).reshape(-1)
    d = np.asarray(d, dtype=float).reshape(-1)
    Z = np.asarray(z, dtype=float)
    if Z.ndim == 1:
        Z = Z.reshape(-1, 1)
    n = len(y)
    X = np.ones((n, 1)) if covariates is None else np.column_stack(
        [np.ones(n), np.asarray(covariates, dtype=float).reshape(n, -1)]
    )
    W = np.column_stack([Z, X])
    D = np.column_stack([d, X])

    # 第一阶段：D ~ W，得拟合值
    b1 = np.linalg.pinv(W.T @ W) @ W.T @ d
    d_hat = W @ b1
    D_hat = np.column_stack([d_hat, X])

    # 第二阶段
    b2 = np.linalg.pinv(D_hat.T @ D_hat) @ D_hat.T @ y
    u = y - D @ b2

    # 稳健（HC1）夹心方差
    meat = (D_hat * (u**2)[:, None]).T @ D_hat
    bread = np.linalg.pinv(D_hat.T @ D_hat)
    cov = bread @ meat @ bread * (n / max(n - D.shape[1], 1))
    se = float(np.sqrt(max(cov[0, 0], 0)))
    beta = float(b2[0])
    tcrit = float(st.t.ppf(0.975, max(n - D.shape[1], 1)))

    # 弱工具：第一阶段的 F（单工具时 t²）
    resid1 = d - d_hat
    df1 = Z.shape[1]
    df2 = n - W.shape[1]
    ssr_full = float(resid1 @ resid1)
    b_red = np.linalg.pinv(X.T @ X) @ X.T @ d
    ssr_red = float(((d - X @ b_red) ** 2).sum())
    f_stat = ((ssr_red - ssr_full) / df1) / (ssr_full / max(df2, 1)) if ssr_full > 0 else float("inf")

    return {
        "beta": beta, "se": se,
        "ci_low": beta - tcrit * se, "ci_high": beta + tcrit * se,
        "p": float(2 * st.t.sf(abs(beta / se), max(n - D.shape[1], 1))) if se > 0 else float("nan"),
        "first_stage_F": float(f_stat), "n": n,
        "weak_instrument": bool(f_stat < 10),
    }


# ---------------------------------------------------------------------------
# IPTW
# ---------------------------------------------------------------------------
def iptw(df: pd.DataFrame, treat: str, outcome: str, covariates: list[str],
         estimand: str = "ATE") -> dict:
    """逆概率加权。返回加权效应、稳健 SE、加权前后 SMD、有效样本量。"""
    from ..stats.common import is_continuous, smd_binary, smd_continuous
    from ..stats.linear import design_matrix
    from ..stats.logistic import logit_fit, predict_proba

    data = df[[treat, outcome, *covariates]].dropna().copy()
    T = _as_num(data[treat], treat)[0].astype(float).to_numpy()
    Y = _as_num(data[outcome], outcome)[0].astype(float).to_numpy()
    X, names, _ = design_matrix(data, covariates)
    ps = predict_proba(X, logit_fit(X, T)["beta"])
    ps = np.clip(ps, 1e-6, 1 - 1e-6)

    if estimand.upper() == "ATT":
        w = T + (1 - T) * ps / (1 - ps)
    else:
        w = T / ps + (1 - T) / (1 - ps)
    w = w * len(w) / w.sum()

    # 加权最小二乘求效应 + 稳健 SE
    # 加权最小二乘（避免 n×n 对角矩阵，10 万样本也不炸内存）
    Xd = np.column_stack([np.ones(len(T)), T])
    Xw = Xd * w[:, None]
    bread = np.linalg.pinv(Xd.T @ Xw)
    beta = bread @ (Xw.T @ Y)
    resid = Y - Xd @ beta
    meat = (Xd * (w * resid)[:, None] ** 2).T @ Xd
    cov = bread @ meat @ bread
    se = float(np.sqrt(max(cov[1, 1], 0)))
    tcrit = 1.96

    def _balance(weights=None):
        rows = []
        for c in covariates:
            if is_continuous(data[c]):
                a, b = data.loc[T == 1, c], data.loc[T == 0, c]
                if weights is None:
                    rows.append(smd_continuous(a, b))
                else:
                    xa = pd.to_numeric(a, errors="coerce").fillna(0).to_numpy(float)
                    xb = pd.to_numeric(b, errors="coerce").fillna(0).to_numpy(float)
                    w1, w0 = w[T == 1], w[T == 0]
                    m1, m0 = np.average(xa, weights=w1), np.average(xb, weights=w0)
                    # 方差也要用加权均值来算，否则加权后的 SMD 会被系统性地算偏
                    v1 = np.average((xa - m1) ** 2, weights=w1)
                    v0 = np.average((xb - m0) ** 2, weights=w0)
                    pooled = math.sqrt((v1 + v0) / 2) or 1e-9
                    rows.append(abs(m1 - m0) / pooled)
            else:
                s = data[c].astype("string")
                p1 = s[T == 1].mode().iloc[0]
                if weights is None:
                    q1 = float((s[T == 1] == p1).mean())
                    q0 = float((s[T == 0] == p1).mean())
                else:
                    # 分类协变量也必须按权重算占比：否则加权前后 SMD 一模一样，
                    # 用户会以为"加权没起作用"（实际是这里漏乘了权重）
                    q1 = float(np.average((s[T == 1] == p1).to_numpy(float), weights=w[T == 1]))
                    q0 = float(np.average((s[T == 0] == p1).to_numpy(float), weights=w[T == 0]))
                rows.append(smd_binary(q1, q0))
        return rows

    before = _balance(None)
    after = _balance(w)
    return {
        "estimand": estimand.upper(),
        "effect": float(beta[1]), "se": se,
        "ci_low": float(beta[1] - tcrit * se), "ci_high": float(beta[1] + tcrit * se),
        "p": float(2 * st.norm.sf(abs(beta[1] / se))) if se > 0 else float("nan"),
        "max_smd_before": round(float(np.nanmax(before)), 4) if before else None,
        "max_smd_after": round(float(np.nanmax(after)), 4) if after else None,
        "ess": round(float(w.sum() ** 2 / (w**2).sum()), 1),
        "n": len(data),
    }


# ---------------------------------------------------------------------------
# 双重差分
# ---------------------------------------------------------------------------
def did(df: pd.DataFrame, outcome: str, treat: str, post: str,
        covariates: list[str] | None = None, cluster: str | None = None) -> dict:
    """2×2 双重差分（可加协变量、可聚类稳健 SE）。"""
    data = df[[outcome, treat, post, *(covariates or []), *([cluster] if cluster else [])]].dropna()
    Y = _as_num(data[outcome], outcome)[0].to_numpy(float)
    T, t_ref = _as_num(data[treat], treat)
    Tm = T.to_numpy(float)
    P, p_ref = _as_num(data[post], post)
    Pm = P.to_numpy(float)
    X = np.column_stack([np.ones(len(data)), Tm, Pm, Tm * Pm] +
                        [_as_num(data[c], c)[0].to_numpy(float) for c in (covariates or [])])
    beta = np.linalg.pinv(X.T @ X) @ X.T @ Y
    resid = Y - X @ beta

    if cluster:
        groups = data[cluster].astype(str).to_numpy()
        meat = np.zeros((X.shape[1], X.shape[1]))
        for g in np.unique(groups):
            m = groups == g
            s = X[m].T @ resid[m]
            meat += np.outer(s, s)
        bread = np.linalg.pinv(X.T @ X)
        cov = bread @ meat @ bread
    else:
        sigma2 = float(resid @ resid) / max(len(Y) - X.shape[1], 1)
        cov = np.linalg.pinv(X.T @ X) * sigma2

    se = float(np.sqrt(max(cov[3, 3], 0)))
    est = float(beta[3])
    return {
        "did": est, "se": se, "ci_low": est - 1.96 * se, "ci_high": est + 1.96 * se,
        "p": float(2 * st.norm.sf(abs(est / se))) if se > 0 else float("nan"),
        "n": len(Y), "clustered": bool(cluster),
        # 文字处理/时期被自动编码时，必须告诉读者 0 代表哪一组，否则 DID 符号无从解释
        "coding": {k: v for k, v in ((treat, t_ref), (post, p_ref)) if v is not None},
    }


# ---------------------------------------------------------------------------
# 中介分析
# ---------------------------------------------------------------------------
def mediation(df: pd.DataFrame, x: str, m: str, y: str,
              covariates: list[str] | None = None, n_boot: int = 500, seed: int = 42) -> dict:
    """中介效应（a·b 乘积法 + Bootstrap 百分位 CI）。

    a：X→M；b：M→Y（控制 X）；c'：X→Y（控制 M）。
    总效应 c ≈ c' + a·b，中介比例 = a·b / c。
    """
    cols = [x, m, y, *(covariates or [])]
    data = df[cols].copy()
    coded: dict[str, str] = {}
    for c in cols:
        data[c], ref = _as_num(data[c], c)
        if ref is not None:
            coded[c] = ref            # 参照水平：0 代表它，1 代表另一个水平
    data = data.dropna()
    if len(data) < 30:
        hint = f"；已按 0/1 编码：{coded}" if coded else ""
        raise ValueError(f"有效样本 {len(data)} 例过少（建议 ≥100 做中介分析）{hint}")

    def _fit(sub: pd.DataFrame):
        Xc = np.column_stack([np.ones(len(sub))] +
                             [sub[c].to_numpy(float) for c in (covariates or [])] +
                             [sub[x].to_numpy(float)])
        a = np.linalg.lstsq(Xc, sub[m].to_numpy(float), rcond=None)[0][-1]
        Xb = np.column_stack([np.ones(len(sub))] +
                             [sub[c].to_numpy(float) for c in (covariates or [])] +
                             [sub[x].to_numpy(float), sub[m].to_numpy(float)])
        coef = np.linalg.lstsq(Xb, sub[y].to_numpy(float), rcond=None)[0]
        b, c_prime = coef[-1], coef[-2]
        Xt = np.column_stack([np.ones(len(sub))] +
                             [sub[c].to_numpy(float) for c in (covariates or [])] +
                             [sub[x].to_numpy(float)])
        c_total = np.linalg.lstsq(Xt, sub[y].to_numpy(float), rcond=None)[0][-1]
        return float(a), float(b), float(c_prime), float(c_total)

    a, b, c_prime, c_total = _fit(data)
    indirect = a * b
    rng = np.random.default_rng(seed)
    boots = []
    for _ in range(n_boot):
        idx = rng.integers(0, len(data), len(data))
        try:
            ai, bi, _, _ = _fit(data.iloc[idx])
            boots.append(ai * bi)
        except Exception:
            continue
    boots = np.asarray(boots)
    lo, hi = (float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))) if boots.size else (
        float("nan"), float("nan"))
    return {
        "a": a, "b": b, "c_prime": c_prime, "c_total": c_total,
        "indirect": indirect, "ci_low": lo, "ci_high": hi,
        "p_boot": float(2 * min((boots <= 0).mean(), (boots >= 0).mean())) if boots.size else float("nan"),
        "proportion_mediated": indirect / c_total if abs(c_total) > 1e-12 else float("nan"),
        "n": len(data), "n_boot": int(boots.size),
        "coding": coded,
    }


# ---------------------------------------------------------------------------
# 统一入口
# ---------------------------------------------------------------------------
def estimate(kind: str, data: pd.DataFrame | None = None, run: RunContext | None = None, **kwargs) -> Result:
    """统一入口：``kind`` ∈ {evalue, iv, iptw, did, mediation}。"""
    if kind == "evalue":
        out = e_value(**kwargs)
    elif kind == "iv":
        out = iv_2sls(**kwargs)
    elif kind == "iptw":
        out = iptw(data, **kwargs)
    elif kind == "did":
        out = did(data, **kwargs)
    elif kind == "mediation":
        out = mediation(data, **kwargs)
    else:
        raise ValueError(f"未知因果方法 {kind}（evalue/iv/iptw/did/mediation）")

    res = Result.create(f"因果估计（{kind}）", run, kind=kind)
    res.add_table("estimate", pd.DataFrame([
        {"指标": k, "值": round(v, 4) if isinstance(v, float) else v} for k, v in out.items()
    ]))
    for k, v in out.items():
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            res.add_metric(k, round(float(v), 4))
    res.add_text(_interpret(kind, out))
    res.save()
    return res


def _interpret(kind: str, out: dict) -> str:
    if kind == "evalue":
        ev = out.get("e_value_point")
        return (f"E-value={ev}：需要未测混杂与暴露/结局的关联强度均达到 RR≈{ev}，才能把观察到的关联"
                "解释为零效应。E-value 越大结论越稳健。")
    if kind == "iv":
        weak = "（注意：第一阶段 F<10，弱工具，估计不稳）" if out.get("weak_instrument") else ""
        return f"2SLS 估计的处理效应为 {out['beta']:.3f}（95%CI {out['ci_low']:.3f}–{out['ci_high']:.3f}）{weak}。"
    if kind == "iptw":
        return (f"{out['estimand']} 加权效应 {out['effect']:.3f}"
                f"（95%CI {out['ci_low']:.3f}–{out['ci_high']:.3f}）；"
                f"最大 SMD 由 {out['max_smd_before']} 降到 {out['max_smd_after']}，"
                f"有效样本量 {out['ess']}。")
    if kind == "did":
        return (f"DiD 效应 {out['did']:.3f}（95%CI {out['ci_low']:.3f}–{out['ci_high']:.3f}）。"
                "平行趋势假设无法由数据检验，需结合事件研究图判断。")
    if kind == "mediation":
        return (f"间接效应 a·b={out['indirect']:.3f}"
                f"（Bootstrap 95%CI {out['ci_low']:.3f}–{out['ci_high']:.3f}），"
                f"中介比例 {out['proportion_mediated']:.1%}。注意中介分析假设无未测的 M-Y 混杂。")
    return ""


# ---------------------------------------------------------------------------
# IPTW 的完整版：加权效应 + 加权前后逐变量 SMD + ESS + 正性诊断 + 图
# ---------------------------------------------------------------------------
def _smd_weighted(df: pd.DataFrame, treat: str, covariates: list[str],
                  w: np.ndarray | None = None) -> list[dict]:
    """加权（或不加权）的标准化均数差，分类变量按**每个水平**算。

    只比众数占比会漏掉分布差异；加权后尤其明显：两组众数相同但比例变了，
    按众数算出来是 0，实际仍有偏。
    """
    from ..stats.common import is_continuous

    T = pd.to_numeric(df[treat], errors="coerce").to_numpy(float)
    one, zero = T == 1, T == 0
    w1 = w[one] if w is not None else np.ones(int(one.sum()))
    w0 = w[zero] if w is not None else np.ones(int(zero.sum()))
    rows = []
    for c in covariates:
        if is_continuous(df[c]):
            a = pd.to_numeric(df.loc[one, c], errors="coerce").fillna(0).to_numpy(float)
            b = pd.to_numeric(df.loc[zero, c], errors="coerce").fillna(0).to_numpy(float)
            m1 = np.average(a, weights=w1)
            m0 = np.average(b, weights=w0)
            v1 = np.average((a - m1) ** 2, weights=w1)
            v0 = np.average((b - m0) ** 2, weights=w0)
            pooled = math.sqrt((v1 + v0) / 2) or 1e-9
            rows.append({"变量": c, "类型": "连续", "SMD": round(abs(m1 - m0) / pooled, 4)})
        else:
            lv_all = sorted(df[c].astype("string").dropna().unique().tolist())
            use = lv_all[1:] if len(lv_all) == 2 else lv_all
            for lv in use:
                p1 = float(np.average((df.loc[one, c].astype("string") == lv).to_numpy(float),
                                      weights=w1))
                p0 = float(np.average((df.loc[zero, c].astype("string") == lv).to_numpy(float),
                                      weights=w0))
                den = math.sqrt((p1 * (1 - p1) + p0 * (1 - p0)) / 2) or 1e-9
                rows.append({"变量": f"{c}={lv}", "类型": "分类",
                             "SMD": round(abs(p1 - p0) / den, 4)})
    return rows


def iptw_result(
    df: pd.DataFrame,
    treat: str,
    outcome: str,
    covariates: list[str],
    run: RunContext | None = None,
    estimand: str = "ATE",
    trim: float = 0.99,
    plot: bool = True,
    title: str | None = None,
    dpi: int = 300,
    fmt: str = "png",
    export=None,
    engine: str = "auto",
) -> Result:
    """逆概率加权（IPTW）完整报告：效应 + 平衡性 + 有效样本量 + 正性诊断。

    ``engine``
        ``auto`` 有 R 就用 ``WeightIt`` + ``survey::svyglm``（审稿人熟悉的口径），
        没有才回退 Python 的 MLE 倾向评分 + 加权最小二乘。
        ``r`` / ``python`` 强制指定，缺 R 时 ``r`` 会直接报错而不是偷偷换实现。

    ``estimand``
        ``ATE``（1/ps 与 1/(1−ps)，回答"如果所有人都用药"）、
        ``ATT``（对照用 ps/(1−ps)，回答"对实际用药的人"）、
        ``ATO``（重叠权重 ps 与 1−ps，正性假设最弱、极端权重最少）。
    ``trim``
        权重截尾分位数，默认 0.99（把最大的 1% 权重压到该分位数）。填 0 或 1 关闭。
        不截尾时少数极端权重会主导结果，ESS 会掉得很难看。
    """
    from ..core.io import style
    from ..core.validate import coerce_binary, require_columns
    from ..stats.common import parse_exports
    from ..stats.linear import design_matrix
    from ..stats.logistic import logit_fit, predict_proba

    require_columns(df, [treat, outcome, *covariates], "逆概率加权")
    data = df[[treat, outcome, *covariates]].dropna().copy()
    if len(data) < 30:
        raise ValueError(f"有效样本仅 {len(data)} 例")
    raw_treat = data[treat].astype("string")
    data["_t"] = coerce_binary(data[treat], treat).astype(int)
    data["_y"] = pd.to_numeric(data[outcome], errors="coerce")
    data = data.dropna(subset=["_y"])
    T = data["_t"].to_numpy(float)
    Y = data["_y"].to_numpy(float)
    if len(np.unique(T)) < 2:
        raise ValueError("处理组只有一类，无法做加权")
    pos = data["_t"] == 1
    lab1 = str(raw_treat[pos].dropna().unique()[0]) if pos.any() else "1"
    lab0 = str(raw_treat[~pos].dropna().unique()[0]) if (~pos).any() else "0"

    X, names, _ = design_matrix(data, covariates)
    est = str(estimand).upper()
    if est not in ("ATT", "ATO"):
        est = "ATE"

    # 引擎：有 R + WeightIt 就用 WeightIt 估权重、survey::svyglm 估效应；
    # 没有才回退到本文件的 MLE 倾向评分 + 加权最小二乘（两者都是边际效应，
    # 但权重估计与方差口径不同，结果里会写明用的哪一个）。
    from ..stats.r_backend import resolve_engine

    eng, eng_detail = resolve_engine(engine, ("WeightIt", "survey"))
    if eng == "r":
        Xr = X[:, 1:]
        cols = [f"x{i + 1}" for i in range(Xr.shape[1])]
        df_r = pd.DataFrame(Xr, columns=cols)
        df_r.insert(0, "outcome", Y)
        df_r.insert(0, "treat01", T)
        from ..stats.r_backend import _run

        code = f"""suppressPackageStartupMessages({{library(WeightIt); library(survey)}})
d <- read.csv("input.csv", check.names = FALSE)
xs <- c({", ".join(repr(c) for c in cols)})
w <- weightit(treat01 ~ ., data = d[, c("treat01", xs)], method = "glm",
              estimand = "{est}")
d$w <- w$weights
des <- svydesign(ids = ~1, weights = ~w, data = d)
fit <- svyglm(outcome ~ treat01, design = des)
s <- coef(summary(fit))
write.csv(data.frame(term = rownames(s), est = s[, 1], se = s[, 2], p = s[, 4]),
          "out_effect.csv", row.names = FALSE)
write.csv(data.frame(w = d$w, ps = w$ps), "out_weights.csv", row.names = FALSE)
"""
        tabs = _run(df_r, code, ("WeightIt", "survey"))
        eff = tabs["effect"]
        row = eff.loc[eff["term"] == "treat01"]
        effect = float(row["est"].iloc[0])
        se = float(row["se"].iloc[0])
        wdf = tabs["weights"]
        w = wdf["w"].to_numpy(float)
        ps = np.clip(wdf["ps"].to_numpy(float), 1e-6, 1 - 1e-6)
        w_raw_max = float(w.max())
        n_trimmed = 0
        if 0 < trim < 1:
            cap = float(np.quantile(w, trim))
            n_trimmed = int((w > cap).sum())
            w = np.minimum(w, cap)
        w = w * len(w) / w.sum()
    else:
        ps = np.clip(predict_proba(X, logit_fit(X, T)["beta"]), 1e-6, 1 - 1e-6)
        if est == "ATT":
            w = np.where(T == 1, 1.0, ps / (1 - ps))
        elif est == "ATO":
            w = np.where(T == 1, 1 - ps, ps)
        else:
            w = np.where(T == 1, 1 / ps, 1 / (1 - ps))

        w_raw_max = float(w.max())
        n_trimmed = 0
        if 0 < trim < 1:
            cap = float(np.quantile(w, trim))
            n_trimmed = int((w > cap).sum())
            w = np.minimum(w, cap)
        w = w * len(w) / w.sum()          # 归一到总和 = n，便于读"平均权重 = 1"

        # 加权最小二乘 + 稳健（sandwich）SE
        Xd = np.column_stack([np.ones(len(T)), T])
        Xw = Xd * w[:, None]
        bread = np.linalg.pinv(Xd.T @ Xw)
        beta = bread @ (Xw.T @ Y)
        resid = Y - Xd @ beta
        meat = (Xd * (w * resid)[:, None] ** 2).T @ Xd
        cov = bread @ meat @ bread
        se = float(np.sqrt(max(cov[1, 1], 0)))
        effect = float(beta[1])

    naive = float(Y[T == 1].mean() - Y[T == 0].mean())
    ess = float(w.sum() ** 2 / (w ** 2).sum())

    before = _smd_weighted(data, "_t", covariates)
    after = _smd_weighted(data, "_t", covariates, w)
    balance = pd.DataFrame(before).rename(columns={"SMD": "SMD_加权前"})
    balance["SMD_加权后"] = [r["SMD"] for r in after]
    balance["均衡"] = np.where(balance["SMD_加权后"] < 0.1, "是", "否")

    res = Result.create("逆概率加权 IPTW", run, n=int(len(data)), estimand=est,
                        max_smd_before=float(balance["SMD_加权前"].max()),
                        max_smd_after=float(balance["SMD_加权后"].max()),
                        ess=round(ess, 1),
                        engine="r:WeightIt" if eng == "r" else "python",
                        engine_detail=eng_detail)
    res.add_table("balance", balance)
    res.add_table("effect", pd.DataFrame([{
        "估计目标": est, "加权效应": round(effect, 4),
        "稳健SE": round(se, 4),
        "95%CI下限": round(effect - 1.96 * se, 4),
        "95%CI上限": round(effect + 1.96 * se, 4),
        "P值": fmt_p(float(2 * st.norm.sf(abs(effect / se)))) if se > 0 else "-",
        "未校正效应": round(naive, 4),
    }]))
    res.add_table("weights_summary", pd.DataFrame([
        {"组别": f"处理组（{lab1}）", "n": int((T == 1).sum()),
         "平均权重": round(float(w[T == 1].mean()), 4),
         "最大权重": round(float(w[T == 1].max()), 4),
         "最小权重": round(float(w[T == 1].min()), 4),
         "ESS": round(float(w[T == 1].sum() ** 2 / (w[T == 1] ** 2).sum()), 1)},
        {"组别": f"对照组（{lab0}）", "n": int((T == 0).sum()),
         "平均权重": round(float(w[T == 0].mean()), 4),
         "最大权重": round(float(w[T == 0].max()), 4),
         "最小权重": round(float(w[T == 0].min()), 4),
         "ESS": round(float(w[T == 0].sum() ** 2 / (w[T == 0] ** 2).sum()), 1)},
    ]))

    res.add_metric("effect", round(effect, 4))
    res.add_metric("se_robust", round(se, 4))
    res.add_metric("ci_low", round(effect - 1.96 * se, 4))
    res.add_metric("ci_high", round(effect + 1.96 * se, 4))
    res.add_metric("effect_naive", round(naive, 4))
    res.add_metric("ess", round(ess, 1))
    res.add_metric("ess_pct", round(100 * ess / len(data), 1))
    res.add_metric("max_weight_before_trim", round(w_raw_max, 4))
    res.add_metric("n_trimmed", n_trimmed)
    res.add_metric("ps_min", round(float(ps.min()), 4))
    res.add_metric("ps_max", round(float(ps.max()), 4))
    res.add_metric("frac_ps_extreme", round(float(((ps < 0.01) | (ps > 0.99)).mean()), 4))
    res.add_metric("n_imbalanced_after", int((balance["均衡"] == "否").sum()))
    res.add_metric("treat_positive_label", lab1)

    if (balance["均衡"] == "否").any():
        bad = balance.loc[balance["均衡"] == "否", "变量"].tolist()
        res.warn(f"加权后仍有变量 SMD≥0.1：{bad}。检查倾向评分模型是否漏掉关键变量或函数形式不对")
    if ess < 0.5 * len(data):
        res.warn(f"有效样本量仅 {ess:.0f}（原始的 {100 * ess / len(data):.0f}%）："
                 f"权重集中度高，估计不稳定。可改用 ATO（重叠权重）或加大截尾")
    if float(((ps < 0.01) | (ps > 0.99)).mean()) > 0.05:
        res.warn("超过 5% 的样本倾向评分接近 0 或 1（正性假设紧张），"
                 "这类人几乎没有可比对象，结论外推要谨慎")

    res.add_text(
        f"{est} 估计：加权效应 {effect:.3f}（95%CI {effect - 1.96 * se:.3f}–"
        f"{effect + 1.96 * se:.3f}），未校正为 {naive:.3f}。"
        f"有效样本量 ESS={ess:.0f}（占 {100 * ess / len(data):.0f}%）；"
        f"最大 SMD 由 {balance['SMD_加权前'].max():.3f} 降到 {balance['SMD_加权后'].max():.3f}。"
    )
    res.add_text(("权重由 R WeightIt 估计、效应由 survey::svyglm 给出；"
                  if eng == "r" else
                  "本机无 R（或缺 WeightIt/survey），权重与效应均为 Python 实现；")
                 + "IPTW 只校正**测到并放进模型**的混杂；未测混杂靠 E-value 做敏感性分析，"
                 "不能因为加权后 SMD 都小于 0.1 就写成「已控制全部混杂」。"
                 "另外加权估计的是边际效应，与条件（多因素回归）效应不是同一个量。")

    if plot:
        plt = style()
        _plot_love_iptw(plt, balance, title, dpi, fmt, res)
        _plot_weight_dist(plt, w, T, lab1, lab0, dpi, fmt, res)

    _export_iptw(res, export)
    res.save()
    return res


def _plot_love_iptw(plt, balance: pd.DataFrame, title, dpi, fmt, res) -> None:
    names = balance["变量"].tolist()
    before = pd.to_numeric(balance["SMD_加权前"], errors="coerce").to_numpy(float)
    after = pd.to_numeric(balance["SMD_加权后"], errors="coerce").to_numpy(float)
    y = np.arange(len(names))[::-1]
    fig, ax = plt.subplots(figsize=(5.4, max(2.6, 0.34 * len(names) + 1.5)))
    for i in range(len(names)):
        if np.isfinite(before[i]) and np.isfinite(after[i]):
            ax.plot([before[i], after[i]], [y[i], y[i]], color="#d9d9d9", lw=1, zorder=2)
    ax.scatter(before, y, s=30, color="#bfbfbf", label="加权前", zorder=3)
    ax.scatter(after, y, s=30, color="#2f54eb", label="加权后", zorder=4)
    ax.axvline(0.1, ls="--", color="#eb2f96", lw=1.1)
    ax.set_ylim(-0.8, len(names) - 0.2)
    ax.text(0.1, -0.75, "0.1", color="#eb2f96", fontsize=8, ha="left", va="bottom")
    ax.set_yticks(y, names, fontsize=8.5)
    ax.set_xlabel("标准化均数差（SMD）")
    ax.set_title(title or "加权前后协变量均衡性（Love 图）", fontsize=10.5)
    ax.grid(ls=":", color="#ededed", axis="x")
    ax.set_axisbelow(True)
    ax.legend(frameon=False, fontsize=8.5, loc="lower right")
    key = "love_plot" if fmt == "png" else f"love_plot.{fmt}"
    res.add_figure(fig, key, dpi=dpi)
    plt.close(fig)


def _plot_weight_dist(plt, w, T, lab1, lab0, dpi, fmt, res) -> None:
    fig, ax = plt.subplots(figsize=(5.6, 2.9))
    for val, col, lab in ((1, "#eb2f96", f"处理组（{lab1}）"), (0, "#2f54eb", f"对照组（{lab0}）")):
        v = w[T == val]
        if v.size:
            ax.hist(v, bins=30, alpha=0.55, color=col, label=lab, density=True)
    ax.set_xlabel("权重")
    ax.set_ylabel("密度")
    ax.set_title("IPTW 权重分布（看是否有个别样本权重过大）", fontsize=10.5)
    ax.grid(ls=":", color="#ededed")
    ax.set_axisbelow(True)
    ax.legend(frameon=False, fontsize=8.5)
    key = "weight_distribution" if fmt == "png" else f"weight_distribution.{fmt}"
    res.add_figure(fig, key, dpi=dpi)
    plt.close(fig)


def _export_iptw(res: Result, export) -> None:
    from ..stats.common import parse_exports

    exports = parse_exports(export)
    if not exports:
        return
    from ..stats._docx_table import write_docx_table
    from ..stats._xlsx_table import write_xlsx_table

    plans = [("balance", "表 加权前后协变量均衡性（SMD）"),
             ("effect", "表 逆概率加权的效应估计"),
             ("weights_summary", "表 权重分布与有效样本量")]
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


# ---------------------------------------------------------------------------
# E-value 的完整版：数值 + 偏倚因子等高线图 + 论文口径的表述
# ---------------------------------------------------------------------------
def evalue_result(
    estimate: float,
    ci_low: float | None = None,
    ci_high: float | None = None,
    measure: str = "RR",
    run: RunContext | None = None,
    label: str | None = None,
    plot: bool = True,
    title: str | None = None,
    dpi: int = 300,
    fmt: str = "png",
    export=None,
) -> Result:
    """E-value：需要多强的未测混杂才能把观察到的关联"解释掉"。

    为什么不能只报一个 P 值
    ----------------------
    观察性研究里"已校正 8 个变量"不等于"没有混杂"。E-value 回答的是：一个未测量
    的混杂因素必须**同时**与暴露和结局都有多强的关联（风险比尺度），才能把观察到的
    关联完全解释为混杂。E-value 越小，结论越脆弱。

    口径：VanderWeele & Ding (2017)。OR/HR 先按经验公式近似到 RR 再算，
    罕见结局时 OR≈RR、HR 用 0.5 次幂近似；这一步是近似，方法学段要写明。
    """
    from ..core.io import style
    from ..core.validate import require_columns  # noqa: F401  （本函数不需要数据表）

    if estimate is None or not np.isfinite(float(estimate)) or float(estimate) <= 0:
        raise ValueError("效应值必须为正数（OR/HR/RR 都大于 0）")
    measure = str(measure).upper()
    if measure not in ("RR", "OR", "HR"):
        raise ValueError("measure 只能是 RR / OR / HR")

    core = e_value(float(estimate), ci_low, ci_high, measure)
    ev = float(core["e_value_point"])
    ev_ci = core.get("e_value_ci")
    rr = float(core["rr_approx"])

    res = Result.create("E-value 敏感性分析", run, measure=measure,
                        estimate=float(estimate), e_value=ev,
                        e_value_ci=ev_ci if ev_ci is not None else "-")
    rows = [{"指标": f"报告效应（{measure}）", "值": round(float(estimate), 4)}]
    if measure != "RR":
        rows.append({"指标": "近似 RR", "值": round(rr, 4)})
    rows.append({"指标": "点估计 E-value", "值": round(ev, 4)})
    if ev_ci is not None:
        rows.append({"指标": "置信区间界限 E-value", "值": round(float(ev_ci), 4)})
    if ci_low is not None and ci_high is not None:
        rows.append({"指标": "95%CI", "值": f"{ci_low:g} – {ci_high:g}"})
    res.add_table("evalue", pd.DataFrame(rows))

    # 论文里直接能用的表述
    res.add_text(
        f"要把观察到的 {measure}={estimate:g} 完全解释为未测混杂，该混杂必须与暴露"
        f"**和**结局同时达到 RR≥{ev:.2f} 的关联强度（且独立于已测混杂）。"
    )
    if ev_ci is not None and float(ev_ci) > 1:
        res.add_text(
            f"对置信区间界限而言，这一强度只需 RR≥{float(ev_ci):.2f} 即可使结果失去"
            f"统计学意义 —— 即「把 CI 推到跨 1」。"
        )
    elif ev_ci == 1.0:
        res.add_text("置信区间已跨过无效值（1），本身就不支持存在关联，E-value 的讨论意义有限。")

    if ev < 1.5:
        res.warn(f"E-value={ev:.2f} 偏小：一个与暴露、结局关联都只有 1.5 倍左右的未测混杂"
                 f"就能推翻结论，稳健性弱，讨论里应主动说明")
    elif ev < 2:
        res.warn(f"E-value={ev:.2f}：中等偏弱，需说明可能存在的未测混杂")
    res.add_text("E-value 只针对**混杂**，不适用于选择偏倚、测量误差或模型设定错误；"
                 "它也不说明关联是否因果，只说明「有多容易被混杂解释掉」。")

    if plot:
        plt = style()
        top = float(max(3.0, ev * 1.8, (float(ev_ci) if ev_ci and ev_ci != 1 else 1) * 1.8))
        grid = np.linspace(1.0, top, 160)
        EU, UD = np.meshgrid(grid, grid)
        bf = (UD * EU) / np.maximum(UD + EU - 1, 1e-9)
        adj = rr / bf
        fig, ax = plt.subplots(figsize=(5.2, 4.4))
        ax.contourf(EU, UD, adj, levels=[-1e9, 1.0], colors=["#fff1f0"])
        ax.contour(EU, UD, adj, levels=[1.0], colors=["#eb2f96"], linewidths=1.4)
        # 衰减等值线按"关联强度还剩多少"取，写死 1.5/2.0/3.0 在本例会全部落空
        # （调整后 RR 的最大值就是原始 RR=1.45，超过它的等值线根本不存在）
        lv = sorted({round(rr * f, 3) for f in (0.9, 0.75, 0.5, 0.25) if rr * f > 1e-3})
        cs = ax.contour(EU, UD, adj, levels=lv, colors=["#bfbfbf"], linewidths=0.7)
        ax.clabel(cs, inline=True, fontsize=7, fmt="%.2f")
        ax.plot([ev], [ev], "o", color="#2f54eb", ms=7)
        ax.annotate(f"E-value = {ev:.2f}", xy=(ev, ev), xytext=(8, 8),
                    textcoords="offset points", fontsize=8.5, color="#2f54eb")
        ax.set_xlim(1, top)
        ax.set_ylim(1, top)
        ax.set_xlabel("未测混杂与暴露的关联（RR_EU）")
        ax.set_ylabel("未测混杂与结局的关联（RR_UD）")
        ax.set_title(title or "E-value 偏倚因子图（粉色区域=关联被解释掉）", fontsize=10)
        # 说明放在整张图的底部而不是坐标区里：图上全是等值线和标签，
        # 放进去必然压掉某条线
        fig.text(0.02, 0.015, "灰线：校正未测混杂后的 RR；粉区＝关联被完全解释掉",
                 fontsize=7.5, color="#8c8c8c")
        fig.tight_layout(rect=(0, 0.04, 1, 1))
        key = "evalue_contour" if fmt == "png" else f"evalue_contour.{fmt}"
        res.add_figure(fig, key, dpi=dpi)
        plt.close(fig)

    _export_evalue(res, export)
    res.save()
    return res


def _export_evalue(res: Result, export) -> None:
    from ..stats.common import parse_exports

    exports = parse_exports(export)
    if not exports:
        return
    from ..stats._docx_table import write_docx_table
    from ..stats._xlsx_table import write_xlsx_table

    if "evalue" not in res.tables:
        return
    t = res.tables["evalue"]
    files: list[str] = []
    if "excel" in exports:
        files.append(str(write_xlsx_table(res.run.tables_dir / "evalue.xlsx",
                                          t.astype(str).values.tolist(), sheet_name="evalue")))
    if "word" in exports:
        files.append(str(write_docx_table(res.run.tables_dir / "evalue.docx",
                                          [list(t.columns)] + t.astype(str).values.tolist(),
                                          title="表 E-value 敏感性分析")))
    if files:
        res.add_metric("files", files)


# ---------------------------------------------------------------------------
# 工具变量 2SLS 的完整版：效应 + 第一阶段 F + 过度识别 + 内生性检验
# ---------------------------------------------------------------------------
def iv_result(
    df: pd.DataFrame,
    outcome: str,
    treat: str,
    instruments: list[str],
    covariates: list[str] | None = None,
    run: RunContext | None = None,
    plot: bool = True,
    title: str | None = None,
    dpi: int = 300,
    fmt: str = "png",
    export=None,
) -> Result:
    """两阶段最小二乘（2SLS）的完整报告。

    三个必查的诊断
    --------------
    * **弱工具**：第一阶段 F（经验阈值 10）与偏 R²。F 太小，2SLS 的点估计会被
      放大到荒谬，置信区间极宽。
    * **过度识别（Sargan J）**：工具数多于内生变量时才能检验"工具是否外生"。
      只有 1 个工具时这项做不了，要如实写"无法检验排他性"。
    * **内生性（Durbin-Wu-Hausman）**：OLS 与 2SLS 的差异是否显著。不显著说明
      没有证据支持内生性，此时 OLS 更有效（不是"证明没有内生"）。
    """
    from ..core.io import style
    from ..core.validate import require_columns
    from ..stats.linear import design_matrix

    covs = list(covariates or [])
    require_columns(df, [outcome, treat, *instruments, *covs], "工具变量 2SLS")
    data = df[[outcome, treat, *instruments, *covs]].dropna().copy()
    if len(data) < 30:
        raise ValueError(f"有效样本仅 {len(data)} 例")
    y = pd.to_numeric(data[outcome], errors="coerce").to_numpy(float)
    d = pd.to_numeric(data[treat], errors="coerce").to_numpy(float)
    if not np.all(np.isfinite(y)) or not np.all(np.isfinite(d)):
        raise ValueError("结局或处理变量含非数值内容")

    Zm = []
    for z in instruments:
        v = pd.to_numeric(data[z], errors="coerce")
        if v.isna().any():
            raise ValueError(f"工具变量「{z}」含非数值内容：工具通常是年龄、距离、政策等连续或 0/1 变量")
        Zm.append(v.to_numpy(float))
    Z = np.column_stack(Zm)
    L = Z.shape[1]

    if covs:
        Xc, cov_names, _ = design_matrix(data, covs)
    else:
        Xc = np.ones((len(y), 1))
        cov_names = ["(截距)"]

    # ---- 第一阶段 ----
    W = np.column_stack([Z, Xc])
    b1 = np.linalg.pinv(W.T @ W) @ (W.T @ d)
    d_hat = W @ b1
    resid1 = d - d_hat
    ssr_full = float(resid1 @ resid1)
    b0 = np.linalg.pinv(Xc.T @ Xc) @ (Xc.T @ d)
    ssr_red = float(((d - Xc @ b0) ** 2).sum())
    df1 = L
    df2 = len(y) - W.shape[1]
    f_stat = ((ssr_red - ssr_full) / df1) / (ssr_full / max(df2, 1)) if ssr_full > 0 else float("inf")
    partial_r2 = (ssr_red - ssr_full) / ssr_red if ssr_red > 0 else float("nan")

    # ---- 第二阶段 ----
    D = np.column_stack([d, Xc])
    D_hat = np.column_stack([d_hat, Xc])
    b_iv = np.linalg.pinv(D_hat.T @ D_hat) @ (D_hat.T @ y)
    u = y - D @ b_iv
    meat = (D_hat * (u ** 2)[:, None]).T @ D_hat
    bread = np.linalg.pinv(D_hat.T @ D_hat)
    cov_iv = bread @ meat @ bread * (len(y) / max(len(y) - D.shape[1], 1))
    se_iv = float(np.sqrt(max(cov_iv[0, 0], 0)))
    beta_iv = float(b_iv[0])

    # ---- OLS 对照 ----
    b_ols = np.linalg.pinv(D.T @ D) @ (D.T @ y)
    u_ols = y - D @ b_ols
    cov_ols = np.linalg.pinv(D.T @ D) * float(u_ols @ u_ols) / max(len(y) - D.shape[1], 1)
    se_ols = float(np.sqrt(max(cov_ols[0, 0], 0)))
    beta_ols = float(b_ols[0])

    # ---- 过度识别（Sargan J）----
    j_stat = j_p = None
    if L > 1:
        Wu = np.column_stack([Z, Xc])
        bu = np.linalg.pinv(Wu.T @ Wu) @ (Wu.T @ u)
        u_hat = Wu @ bu
        ssr_u = float(u @ u)
        r2 = 1 - float(((u - u_hat) ** 2).sum()) / ssr_u if ssr_u > 0 else 0.0
        j_stat = len(y) * r2
        j_p = float(st.chi2.sf(j_stat, L - 1))

    # ---- 内生性（Durbin-Wu-Hausman）----
    diff = beta_iv - beta_ols
    var_diff = float(cov_iv[0, 0] - cov_ols[0, 0])
    if var_diff > 0:
        h_stat = diff ** 2 / var_diff
        h_p = float(st.chi2.sf(h_stat, 1))
    else:
        h_stat = h_p = None

    tcrit = float(st.t.ppf(0.975, max(len(y) - D.shape[1], 1)))
    res = Result.create("工具变量 2SLS", run, n=int(len(y)), n_instruments=L,
                        n_endogenous=1,
                        weak_instrument=bool(f_stat < 10))
    res.add_table("iv_estimate", pd.DataFrame([
        {"方法": "2SLS（工具变量）", "系数": round(beta_iv, 4), "SE": round(se_iv, 4),
         "SE类型": "稳健 HC1",
         "95%CI下限": round(beta_iv - 1.96 * se_iv, 4),
         "95%CI上限": round(beta_iv + 1.96 * se_iv, 4),
         "P值": fmt_p(float(2 * st.norm.sf(abs(beta_iv / se_iv)))) if se_iv > 0 else "-"},
        {"方法": "OLS（未校正内生性）", "系数": round(beta_ols, 4), "SE": round(se_ols, 4),
         "SE类型": "经典",
         "95%CI下限": round(beta_ols - tcrit * se_ols, 4),
         "95%CI上限": round(beta_ols + tcrit * se_ols, 4),
         "P值": fmt_p(float(2 * st.t.sf(abs(beta_ols / se_ols), max(len(y) - D.shape[1], 1))))
         if se_ols > 0 else "-"},
    ]))
    diag = pd.DataFrame([
        {"诊断": "第一阶段 F", "值": round(f_stat, 3),
         "结论": "弱工具（F<10）" if f_stat < 10 else "尚可（F≥10）"},
        {"诊断": "第一阶段偏 R²", "值": round(partial_r2, 4),
         "结论": "工具解释力" if partial_r2 >= 0.1 else "解释力弱"},
        {"诊断": f"过度识别 Sargan J（df={L - 1}）" if L > 1 else "过度识别检验",
         "值": round(j_stat, 3) if j_stat is not None else "-",
         "结论": ("无法检验：工具数与内生变量数相同，排他性只能靠论证" if L == 1 else
                  ("不拒绝工具外生" if (j_p if j_p is not None else 1) >= 0.05 else "拒绝：工具可能不外生"))},
        {"诊断": "内生性 DWH 检验", "值": round(h_stat, 3) if h_stat is not None else "-",
         "结论": ("无法计算（方差差为负，常见于弱工具）" if h_stat is None else
                  ("存在内生性，应用 2SLS" if (h_p or 1) < 0.05 else "未检出内生性，OLS 更有效"))},
    ])
    res.add_table("iv_diagnostics", diag)

    res.add_metric("beta_iv", round(beta_iv, 4))
    res.add_metric("se_iv", round(se_iv, 4))
    res.add_metric("ci_low", round(beta_iv - 1.96 * se_iv, 4))
    res.add_metric("ci_high", round(beta_iv + 1.96 * se_iv, 4))
    res.add_metric("beta_ols", round(beta_ols, 4))
    res.add_metric("first_stage_F", round(f_stat, 3))
    res.add_metric("partial_r2", round(partial_r2, 4))
    res.add_metric("sargan_p", fmt_p(j_p) if j_p is not None else "-")
    res.add_metric("dwh_p", fmt_p(h_p) if h_p is not None else "-")

    if f_stat < 10:
        res.warn(f"第一阶段 F={f_stat:.2f} < 10：弱工具。2SLS 的系数会被放大且 CI 很宽，"
                 f"结论不可靠；应换更强的工具或改用弱工具稳健推断（如 Anderson–Rubin）")
    if L == 1:
        res.add_text("只有 1 个工具变量：过度识别检验做不了，排他性限制（工具只能通过暴露"
                     "影响结局）只能靠专业论证，方法学段必须写清楚这个假设为什么成立。")

    res.add_text(
        f"2SLS 估计 {beta_iv:.3f}（95%CI {beta_iv - 1.96 * se_iv:.3f}–"
        f"{beta_iv + 1.96 * se_iv:.3f}），OLS 为 {beta_ols:.3f}；"
        f"第一阶段 F={f_stat:.2f}、偏 R²={partial_r2:.3f}。"
    )
    res.add_text("2SLS 估计的是**服从者**（complier）的平均因果效应（LATE），"
                 "不是全人群的 ATE；工具越弱，LATE 越偏向少数极端个体。")

    if plot:
        plt = style()
        fig, axes = plt.subplots(1, 2, figsize=(8.4, 3.4))
        ax = axes[0]
        ax.scatter(d, d_hat, s=8, alpha=0.45, color="#2f54eb")
        lim = [min(d.min(), d_hat.min()), max(d.max(), d_hat.max())]
        ax.plot(lim, lim, "--", color="#bfbfbf", lw=1)
        ax.set_xlabel("实际处理取值")
        ax.set_ylabel("第一阶段拟合值")
        ax.set_title(f"第一阶段（F={f_stat:.1f}，偏R²={partial_r2:.2f}）", fontsize=10)
        ax.grid(ls=":", color="#ededed")
        ax.set_axisbelow(True)

        ax2 = axes[1]
        ests = [beta_ols, beta_iv]
        ses = [tcrit * se_ols, 1.96 * se_iv]
        labs = ["OLS", "2SLS"]
        cols = ["#8c8c8c", "#eb2f96"]
        for i, (e, s, lab, col) in enumerate(zip(ests, ses, labs, cols)):
            ax2.errorbar(e, i, xerr=s, fmt="o", color=col, ms=7, capsize=4, lw=1.8)
            ax2.text(e, i + 0.22, f"{e:.3f}（{e - s:.3f}, {e + s:.3f}）",
                     ha="center", fontsize=8, color=col)
        ax2.axvline(0, ls="--", color="#8c8c8c", lw=1)
        ax2.set_yticks([0, 1], labs)
        ax2.set_ylim(-0.6, 1.6)
        ax2.set_xlabel("处理效应估计")
        ax2.set_title("OLS 与 2SLS 对比", fontsize=10)
        ax2.grid(ls=":", color="#ededed", axis="x")
        ax2.set_axisbelow(True)
        fig.suptitle(title or "工具变量 2SLS 诊断", fontsize=11)
        fig.tight_layout()
        key = "iv_diagnostics" if fmt == "png" else f"iv_diagnostics.{fmt}"
        res.add_figure(fig, key, dpi=dpi)
        plt.close(fig)

    _export_iv(res, export)
    res.save()
    return res


def _export_iv(res: Result, export) -> None:
    from ..stats.common import parse_exports

    exports = parse_exports(export)
    if not exports:
        return
    from ..stats._docx_table import write_docx_table
    from ..stats._xlsx_table import write_xlsx_table

    plans = [("iv_estimate", "表 工具变量估计与 OLS 对照"),
             ("iv_diagnostics", "表 工具变量诊断检验")]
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
