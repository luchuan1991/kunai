"""线性混合效应模型（LMM）：重复测量 / 多中心数据的正确做法。

什么时候必须用混合模型
--------------------
* 同一患者多个时间点（纵向数据）→ 观察不独立，普通回归的 SE 偏小、P 偏乐观
* 多中心数据 → 中心内患者更相似，需要随机截距
* 同一操作者多次测量 → 需要随机效应吸收个体差异

模型
----
``y = Xβ + Zb + ε``，``b ~ N(0, G)``，``ε ~ N(0, σ²I)``

* 固定效应 X：处理/时间/协变量（与普通回归同样解释）
* 随机效应 Z：随机截距（每个中心/患者一个基线偏移），可选随机斜率
* **ICC** = τ²/(τ²+σ²)：个体/中心间变异占总变异的比例；ICC 高说明普通回归严重低估 SE

实现说明
--------
* ML / REML 均可；REML 的方差成分估计更无偏（默认）
* 按组块对角计算 ``V``（不构造 n×n 大矩阵），几百个中心也能跑
* 随机斜率用 2×2 无结构 G（方差 + 相关），梯度用数值优化
* 固定效应检验用 t 分布：有 R 时走 ``lmerTest`` 的 Kenward-Roger 自由度，
  没有 R 才退回 n−p−q+1（保守近似，P 值偏大）
* 随机效应显著性用 LRT 时注意：原假设在边界上，**P 值应取 0.5×χ²(1)**
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import linalg as sla
from scipy import stats as st
from scipy.optimize import minimize

from ..core.config import RunContext
from ..core.io import fmt_p, p_stars
from ..core.result import Result
from ..core.validate import require_columns
from .linear import design_matrix


def _build_blocks(data: pd.DataFrame, group: str, slope: str | None):
    """按组切块，返回 (组标签列表, 每块的 Z, 排序后的数据)。"""
    keys = data[group].astype("string").to_numpy()
    uniq = pd.unique(keys)
    index = {g: np.where(keys == g)[0] for g in uniq}
    blocks = []
    for g in uniq:
        idx = index[g]
        cols = [np.ones(len(idx))]
        if slope:
            cols.append(data[slope].to_numpy(dtype=float)[idx])
        blocks.append((g, idx, np.column_stack(cols)))
    return blocks


def _variance_parts(theta: np.ndarray, q: int, reml: bool) -> tuple[np.ndarray, float]:
    """从无约束参数还原 (G, sigma2)。q=1 只有截距；q=2 截距+斜率。"""
    sigma2 = float(np.exp(theta[0]))
    if q == 1:
        tau0 = float(np.exp(theta[1]))
        return np.array([[tau0]]), sigma2
    tau0 = float(np.exp(theta[1]))
    tau1 = float(np.exp(theta[2]))
    rho = float(np.tanh(theta[3]))
    G = np.array([[tau0, rho * np.sqrt(tau0 * tau1)],
                  [rho * np.sqrt(tau0 * tau1), tau1]])
    return G, sigma2


def _profile(
    blocks, X: np.ndarray, y: np.ndarray, G: np.ndarray, sigma2: float
) -> dict:
    """给定方差成分，块对角 GLS 求 β、log|V|、RSS 与 X'V⁻¹X。"""
    n, p = X.shape
    xtvx = np.zeros((p, p))
    xtvy = np.zeros(p)
    logdet = 0.0
    rss_parts = []
    for _, idx, Z in blocks:
        Vi = sigma2 * np.eye(len(idx)) + Z @ G @ Z.T
        try:
            c = sla.cho_factor(Vi, lower=True)
        except np.linalg.LinAlgError:  # pragma: no cover
            return {"ok": False}
        logdet += 2 * float(np.sum(np.log(np.diag(c[0]))))
        Xi = X[idx]
        xv = sla.cho_solve(c, Xi)
        xtvx += Xi.T @ xv
        xtvy += Xi.T @ sla.cho_solve(c, y[idx])
        rss_parts.append(c)
    try:
        beta = np.linalg.solve(xtvx, xtvy)
    except np.linalg.LinAlgError:
        beta = np.linalg.pinv(xtvx) @ xtvy
    rss = 0.0
    for (_, idx, _), c in zip(blocks, rss_parts, strict=False):
        r = y[idx] - X[idx] @ beta
        rss += float(r @ sla.cho_solve(c, r))
    return {"ok": True, "beta": beta, "xtvx": xtvx, "logdet": logdet, "rss": rss,
            "n": n, "p": p}


def _neg_loglik(theta, blocks, X, y, q, reml):
    G, sigma2 = _variance_parts(theta, q, reml)
    fit = _profile(blocks, X, y, G, sigma2)
    if not fit["ok"]:
        return 1e12
    n = fit["n"]
    if reml:
        sign, logdet_xtvx = np.linalg.slogdet(fit["xtvx"])
        if sign <= 0:
            return 1e12
        ll = -0.5 * (fit["logdet"] + logdet_xtvx + fit["rss"])
    else:
        ll = -0.5 * (fit["logdet"] + fit["rss"] + n * np.log(2 * np.pi))
    return -ll if np.isfinite(ll) else 1e12


def _ols_loglik(X: np.ndarray, y: np.ndarray) -> float:
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    r = y - X @ beta
    n = len(y)
    sigma2 = float(r @ r) / max(n - X.shape[1], 1)
    if sigma2 <= 0:
        return float("nan")
    return float(-0.5 * n * (np.log(2 * np.pi * sigma2) + 1))



def _mixed_via_r(data: pd.DataFrame, y: str, fixed: list[str], group: str,
                 slope: str | None, reml: bool, digits: int,
                 run: RunContext | None) -> Result:
    """R ``lmerTest`` 分支：固定效应用 Kenward-Roger 自由度，方差成分同表结构。"""
    from ..core.io import fmt_p, p_stars
    from .r_backend import _run

    # R 公式里中文列名要反引号，干脆整表改成 v1..vn，跑完再映射回原名
    names = [y, group, *fixed] + ([slope] if slope else [])
    ren = {n: f"v{i + 1}" for i, n in enumerate(names)}
    d = data.rename(columns=ren)
    cats = [ren[c] for c in fixed if not pd.api.types.is_numeric_dtype(data[c])]
    fx = [ren[c] for c in fixed]
    re = f"(1 + {ren[slope]} | {ren[group]})" if slope else f"(1 | {ren[group]})"
    formula = f"{ren[y]} ~ " + " + ".join(fx) + f" + {re}"
    lm_formula = f"{ren[y]} ~ " + " + ".join(fx)
    cat_lines = "".join(f'd[["{c}"]] <- factor(d[["{c}"]])\n' for c in cats)
    code = f"""suppressPackageStartupMessages({{library(lme4); library(lmerTest)}})
d <- read.csv("input.csv", check.names = FALSE)
{cat_lines}fit <- lmer({formula}, data = d, REML = {"TRUE" if reml else "FALSE"})
s <- as.data.frame(summary(fit, ddf = "Kenward-Roger")$coefficients)
s$term <- rownames(s)
names(s)[1:5] <- c("est", "se", "df", "t", "p")
write.csv(s[, c("term", "est", "se", "df", "t", "p")], "out_fixed.csv", row.names = FALSE)
vc <- as.data.frame(VarCorr(fit))
write.csv(vc, "out_var.csv", row.names = FALSE)
X <- model.matrix(fit); b <- fixef(fit); vf <- var(as.numeric(X %*% b))
rv <- vc$vcov[vc$grp != "Residual"]; tau0 <- rv[1]
tau1 <- if (length(rv) > 1) rv[2] else NA_real_
rho <- if (length(rv) > 1) vc$sdcor[vc$grp != "Residual"][2] else NA_real_
s2 <- vc$vcov[vc$grp == "Residual"][1]
icc <- tau0 / (tau0 + s2)
r2m <- vf / (vf + tau0 + s2); r2c <- (vf + tau0) / (vf + tau0 + s2)
fit_ml <- lmer({formula}, data = d, REML = FALSE)
lm_fit <- lm({lm_formula}, data = d)
lr <- max(2 * (as.numeric(logLik(fit_ml)) - as.numeric(logLik(lm_fit))), 0)
pl <- 0.5 * pchisq(lr, 1, lower.tail = FALSE)
msgs <- fit@optinfo$conv$lme4$messages
write.csv(data.frame(n = nrow(d), n_groups = length(unique(d[["{ren[group]}"]] )),
                     var_fixed = vf, tau0 = tau0, tau1 = tau1, rho = rho, sigma2 = s2,
                     icc = icc, r2m = r2m, r2c = r2c, lr = lr, p_lrt = pl,
                     converged = is.null(msgs)), "out_metrics.csv", row.names = FALSE)
"""
    tabs = _run(d, code, ("lme4", "lmerTest"))
    fx_tab = tabs["fixed"]
    mt = tabs["metrics"].iloc[0]

    def back(term: str) -> str:
        if term in ("(Intercept)", "(拦截)"):
            return "(截距)"
        for i, n in enumerate(names):
            key = f"v{i + 1}"
            if term == key:
                return n
            if term.startswith(key) and len(term) > len(key):
                return f"{n}={term[len(key):]}"
        return term

    rows = []
    for _, r in fx_tab.iterrows():
        term = back(str(r["term"]))
        df_i = float(r["df"]) if np.isfinite(float(r["df"])) else np.nan
        tcrit = float(st.t.ppf(0.975, df_i)) if np.isfinite(df_i) and df_i > 0 else 1.96
        pv = float(r["p"])
        rows.append({"变量": term, "β": round(float(r["est"]), digits),
                     "SE": round(float(r["se"]), digits),
                     "t": round(float(r["t"]), 3),
                     "95%CI下限": round(float(r["est"]) - tcrit * float(r["se"]), digits),
                     "95%CI上限": round(float(r["est"]) + tcrit * float(r["se"]), digits),
                     "P值": fmt_p(pv) + p_stars(pv)})
    fixed_tbl = pd.DataFrame(rows)

    tau0, tau1 = float(mt["tau0"]), float(mt["tau1"])
    sigma2, icc = float(mt["sigma2"]), float(mt["icc"])
    r2m, r2c = float(mt["r2m"]), float(mt["r2c"])
    var_rows = [{"成分": f"随机截距方差 τ₀²（{group}）", "估计值": round(tau0, 4)},
                {"成分": "残差方差 σ²", "估计值": round(sigma2, 4)}]
    if slope and np.isfinite(tau1):
        var_rows.insert(1, {"成分": f"随机斜率方差 τ₁²（{slope}）", "估计值": round(tau1, 4)})
        if np.isfinite(float(mt["rho"])):
            var_rows.append({"成分": "截距-斜率相关 ρ", "估计值": round(float(mt["rho"]), 3)})
    var_rows += [{"成分": "ICC（组内相关）", "估计值": round(icc, 3)},
                 {"成分": "边际 R²（固定效应）", "估计值": round(r2m, 3)},
                 {"成分": "条件 R²（固定+随机）", "估计值": round(r2c, 3)}]

    refs = {c: str(sorted(data[c].dropna().astype(str).unique())[0])
            for c in fixed if not pd.api.types.is_numeric_dtype(data[c])}
    res = Result.create("线性混合效应模型", run, n=int(mt["n"]),
                        n_groups=int(mt["n_groups"]), n_fixed=len(fixed),
                        slope=slope or "无", reml=bool(reml), engine="r:lmerTest")
    res.add_table("fixed_effects", fixed_tbl)
    res.add_table("variance_components", pd.DataFrame(var_rows))
    res.add_metric("icc", round(icc, 3))
    res.add_metric("r2_marginal", round(r2m, 3))
    res.add_metric("r2_conditional", round(r2c, 3))
    res.add_metric("sigma2", round(sigma2, 4))
    res.add_metric("tau0", round(tau0, 4))
    res.add_metric("converged", bool(mt["converged"]))
    res.add_metric("lrt_random_p", fmt_p(float(mt["p_lrt"])))
    res.add_metric("engine_detail", "lme4::lmer + lmerTest（Kenward-Roger）")
    if refs:
        res.add_metric("reference_levels", refs)
        res.add_text("分类变量参考水平：" + "；".join(f"{k}={v}" for k, v in refs.items()))
    res.add_text(f"固定效应 P 值与 95%CI 用 Kenward-Roger 自由度（lmerTest）；"
                 f"τ₀²={tau0:.3f}，σ²={sigma2:.3f}，ICC={icc:.3f}。")
    res.add_text(f"随机效应 LRT：χ²={float(mt['lr']):.2f}，边界校正后 P="
                 f"{fmt_p(float(mt['p_lrt']))}（取 0.5×χ²(1)）。")
    if not bool(mt["converged"]):
        res.warn("lmer 收敛信息非空：检查随机斜率是否过度参数化、组内样本是否过少")
    res.save()
    return res


def mixed_model(
    df: pd.DataFrame,
    y: str,
    fixed: list[str],
    group: str,
    run: RunContext | None = None,
    slope: str | None = None,
    reml: bool = True,
    digits: int = 3,
    engine: str = "auto",
) -> Result:
    """线性混合效应模型（随机截距，可选随机斜率）。

    参数
    ----
    y
        连续结局。
    fixed
        固定效应（处理、时间、协变量），分类变量自动哑变量。
    group
        随机效应分组（患者 ID / 中心 / 操作者）。
    slope
        可选：随机斜率变量（如时间），需为数值列；模型变为随机截距+随机斜率。
    reml
        ``True``（默认）用 REML 估计方差成分；``False`` 用 ML（便于 LRT 比较固定效应）。
    engine
        ``auto``（默认）有 R + lme4/lmerTest 就用 R，固定效应 P/CI 用
        Kenward-Roger 自由度；``python`` 强制本地实现；``r`` 缺 R 直接报错。
    """
    require_columns(df, [y, group, *fixed] + ([slope] if slope else []), "混合效应模型")
    cols = list(dict.fromkeys([y, group, *fixed] + ([slope] if slope else [])))
    data = df[cols].copy()
    data[y] = pd.to_numeric(data[y], errors="coerce")
    if slope:
        data[slope] = pd.to_numeric(data[slope], errors="coerce")
    data = data.dropna()
    if len(data) < 20:
        raise ValueError(f"完整样本仅 {len(data)} 例，不足以拟合混合模型")

    n_group = data[group].nunique()
    if n_group < 3:
        raise ValueError(f"分组只有 {n_group} 个水平，随机效应无法估计")
    if slope:
        # 随机斜率先中心化：截距才代表「平均斜率处」的基线，也降低
        # 截距与斜率的相关系数，优化更稳。R 分支必须用同一份中心化数据，
        # 否则两条路径的截距会差 mean(slope)×β_slope。
        data[slope] = data[slope] - data[slope].mean()

    from .r_backend import resolve_engine

    # Kenward-Roger 自由度由 pbkrtest 计算：lmerTest 能加载不代表 KR 能用，
    # 缺它时 summary(ddf="Kenward-Roger") 会在运行期报错，所以检测口径要包含它。
    eng, _detail = resolve_engine(engine, ("lme4", "lmerTest", "pbkrtest"))
    if eng == "r":
        return _mixed_via_r(data, y, fixed, group, slope, reml, digits, run)

    X, names, refs = design_matrix(data, fixed)
    yv = data[y].to_numpy(dtype=float)
    blocks = _build_blocks(data, group, slope)
    q = 2 if slope else 1

    # 初始值：OLS 残差方差一半给随机、一半给残差
    resid = yv - X @ np.linalg.lstsq(X, yv, rcond=None)[0]
    s2 = max(float(np.var(resid, ddof=1)), 1e-6)
    theta0 = np.r_[np.log(s2 / 2), np.log(s2 / 2)]
    if q == 2:
        theta0 = np.r_[theta0, np.log(s2 / 4), np.arctanh(0.1)]

    opt = minimize(_neg_loglik, theta0, args=(blocks, X, yv, q, reml),
                   method="L-BFGS-B", options={"maxiter": 2000, "ftol": 1e-12})
    G, sigma2 = _variance_parts(opt.x, q, reml)
    fit = _profile(blocks, X, yv, G, sigma2)

    beta = fit["beta"]
    cov_beta = np.linalg.pinv(fit["xtvx"])   # V 已含 sigma2，无需再乘
    se = np.sqrt(np.maximum(np.diag(cov_beta), 0))
    n, p = fit["n"], fit["p"]
    df_res = max(n - p - (q + 1) + 1, 1)
    tval = np.divide(beta, se, out=np.full_like(beta, np.nan), where=se > 0)
    pval = 2 * st.t.sf(np.abs(tval), df_res)
    tcrit = float(st.t.ppf(0.975, df_res))

    fixed_tbl = pd.DataFrame({
        "变量": names, "β": np.round(beta, digits), "SE": np.round(se, digits),
        "t": np.round(tval, 3),
        "95%CI下限": np.round(beta - tcrit * se, digits),
        "95%CI上限": np.round(beta + tcrit * se, digits),
        "P值": [fmt_p(float(v)) + p_stars(float(v)) for v in pval],
    })

    # 方差成分与 ICC
    tau0 = float(G[0, 0])
    tau1 = float(G[1, 1]) if q == 2 else float("nan")
    rho = float(G[0, 1] / np.sqrt(tau0 * tau1)) if q == 2 and tau1 > 0 else float("nan")
    icc = tau0 / (tau0 + sigma2) if (tau0 + sigma2) > 0 else float("nan")
    var_fixed = float(np.var(X @ beta, ddof=1))
    r2_marg = var_fixed / (var_fixed + tau0 + sigma2) if (var_fixed + tau0 + sigma2) > 0 else float("nan")
    r2_cond = (var_fixed + tau0) / (var_fixed + tau0 + sigma2) if (var_fixed + tau0 + sigma2) > 0 else float("nan")

    var_rows = [
        {"成分": f"随机截距方差 τ₀²（{group}）", "估计值": round(tau0, 4)},
        {"成分": "残差方差 σ²", "估计值": round(sigma2, 4)},
    ]
    if q == 2:
        var_rows.insert(1, {"成分": f"随机斜率方差 τ₁²（{slope}）", "估计值": round(tau1, 4)})
        var_rows.append({"成分": "截距-斜率相关 ρ", "估计值": round(rho, 3)})
    var_rows.append({"成分": "ICC（组内相关）", "估计值": round(float(icc), 3)})
    var_rows.append({"成分": "边际 R²（固定效应）", "估计值": round(float(r2_marg), 3)})
    var_rows.append({"成分": "条件 R²（固定+随机）", "估计值": round(float(r2_cond), 3)})

    res = Result.create("线性混合效应模型", run, n=int(n), n_groups=int(n_group),
                        n_fixed=len(fixed), slope=slope or "无", reml=bool(reml),
                        engine="python")
    res.add_table("fixed_effects", fixed_tbl)
    res.add_table("variance_components", pd.DataFrame(var_rows))
    res.add_metric("icc", round(float(icc), 3))
    res.add_metric("r2_marginal", round(float(r2_marg), 3))
    res.add_metric("r2_conditional", round(float(r2_cond), 3))
    res.add_metric("sigma2", round(sigma2, 4))
    res.add_metric("tau0", round(tau0, 4))
    res.add_metric("converged", bool(opt.success))
    if refs:
        res.add_metric("reference_levels", refs)
        res.add_text("分类变量参考水平：" + "；".join(f"{k}={v}" for k, v in refs.items()))

    # 随机效应 LRT（边界检验：P 取一半）
    ll_lmm = -_neg_loglik(opt.x, blocks, X, yv, q, reml=False)
    ll_ols = _ols_loglik(X, yv)
    lr = max(2 * (ll_lmm - ll_ols), 0)
    p_lr = 0.5 * float(st.chi2.sf(lr, 1)) if np.isfinite(lr) else float("nan")
    res.add_metric("lrt_random_p", fmt_p(p_lr))
    res.add_text(
        f"随机截距方差 τ₀²={tau0:.3f}，残差 σ²={sigma2:.3f}，ICC={icc:.3f}；"
        f"边际 R²={r2_marg:.3f}，条件 R²={r2_cond:.3f}。"
    )
    res.add_text(
        f"随机效应 LRT：χ²={lr:.2f}，边界校正后 P={fmt_p(p_lr)}"
        "（原假设在参数空间边界，P 取 0.5×χ²(1)）。"
    )
    if icc > 0.2:
        res.add_text("ICC>0.2 说明组内相关不可忽略，普通回归会低估标准误，应使用混合模型。")
    if not opt.success:
        res.warn("优化未正常收敛：检查随机斜率是否过度参数化、组内样本是否过少")

    res.save()
    return res
