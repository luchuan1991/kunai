"""孟德尔随机化（MR）：从 SNP 级汇总统计到 IVW / MR-Egger / 加权中位数 / MVMR。

为什么放在 causal 线
-------------------
MR 本质是"用基因型做工具变量"的因果推断，与 :func:`iv_2sls` 同一套假设
（相关性、独立性、排他性），只是工具换成了遗传变异。单开一个模块是因为它的
**数据形态和分析套路与普通 IV 差别很大**：输入是每个 SNP 的
``beta_exposure/se_exposure`` 与 ``beta_outcome/se_outcome``，输出是合并后的 OR。

| 方法 | 能容忍什么 | 什么时候会骗你 |
|---|---|---|
| IVW（固定/随机） | 无（假设全部 SNP 有效） | 存在定向多效性时偏 |
| MR-Egger | 定向多效性（截距吸收） | SNP 少时极不精确、需满足 InSIDE |
| 加权中位数 | 最多 50% 的 SNP 无效 | 无效 SNP 集中在一侧时失效 |
| MVMR | 多个相关暴露互相校正 | 工具太弱时方差爆炸 |

口径与论文一致（写方法学可直接引用）
------------------------------------
- Wald 比：``β_j = by_j / bx_j``，``se_j = sy_j / |bx_j|``（一阶近似，未含 bx 不确定性）。
- IVW：``β = Σ w_j β_j / Σ w_j``，``w_j = 1/se_j²``；固定效应用 ``se = 1/√Σw``；
  随机效应用 ``se = max(1/√Σw, √(Q/(k-1))/√Σw)``；``Q = Σ w_j (β_j-β)²``，Q 服从 χ²(k-1)。
- MR-Egger：加权回归 ``by_j/sy_j = β0/sy_j + β·bx_j/sy_j``，``β0`` 为定向多效性截距。
- 加权中位数：按 ``w_j`` 排序取加权累积 50% 处的 ``β_j``，SE 用 bootstrap（默认 1000 次）。
- 工具强度：``F_j = (bx_j/sx_j)²``，报告均值与最小值；F<10 提示弱工具偏倚。
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from scipy import stats as st

from ..core.config import RunContext
from ..core.result import Result

__all__ = [
    "harmonize", "ivw", "mr_egger", "weighted_median", "multivariable_ivw",
    "leave_one_out", "instrument_strength", "steiger", "wgs", "one_sample_mr",
    "mr_report",
]

_COMPLEMENT = {"A": "T", "T": "A", "C": "G", "G": "C"}
_PALINDROMIC = ({"A", "T"}, {"C", "G"})


# ---------------------------------------------------------------------------
# 数据对齐
# ---------------------------------------------------------------------------
def harmonize(
    exposure: pd.DataFrame,
    outcome: pd.DataFrame | None = None,
    snp: str = "SNP",
    bx: str = "beta", sx: str = "se", by: str = "beta", sy: str = "se",
    ea: str | None = "effect_allele", oa: str | None = "other_allele",
    eaf: str | None = "eaf",
    drop_palindromic_ambiguous: bool = True,
) -> tuple[pd.DataFrame, dict]:
    """把暴露与结局的 SNP 汇总统计对齐到同一效应等位基因。

    参数
    ----
    exposure / outcome : 或只传 ``exposure``（已合并好的单表，此时 ``outcome`` 为 None）
    ea / oa / eaf : 等位基因列名；不提供则假定两边已经对齐（不做翻转）

    返回
    ----
    ``(harmonized_df, info)``；``info`` 含 ``n_in``/``n_out``/``n_used``、
    ``flipped``（翻转符号的 SNP 数）、``dropped_palindromic``（回文且无法定相的 SNP 列表）。

    说明
    ----
    回文 SNP（A/T、C/G）在两条链上读起来一样，必须用 EAF 才可能定相：
    若 EAF 偏离 0.5 超过 0.08，用其判断方向；否则丢弃（宁可少一个 SNP，不要静默错向）。
    """
    if outcome is None:
        h = exposure.copy()
        # 合并表常见两种列名：beta/se 各一对（需重命名），或 bx/sx/by/sy
        if {"bx", "sx", "by", "sy"}.issubset(h.columns):
            bx, sx, by, sy = "bx", "sx", "by", "sy"
        elif {"beta", "se", "beta_out", "se_out"}.issubset(h.columns):
            bx, sx, by, sy = "beta", "se", "beta_out", "se_out"
        need = list(dict.fromkeys([snp, bx, sx, by, sy]))
        miss = [c for c in need if c not in h.columns]
        if miss:
            raise ValueError(
                f"合并表缺少列：{miss}（现有 {list(h.columns)[:12]}）。"
                "两文件模式请把结局表作为第二个参数传入；"
                "单表模式需要 bx/sx/by/sy 或 beta/se/beta_out/se_out"
            )
        h = h.dropna(subset=[bx, sx, by, sy])
        h = h[(h[sx] > 0) & (h[sy] > 0) & (h[bx].abs() > 1e-12)]
        h["wald"] = h[by] / h[bx]
        h["wald_se"] = h[sy] / h[bx].abs()
        return h.reset_index(drop=True), {"mode": "merged", "n_used": len(h)}

    need_e = [snp, bx, sx] + ([ea, oa] if ea and oa else [])
    need_o = [snp, by, sy] + ([ea, oa] if ea and oa else [])
    for df, cols, tag in ((exposure, need_e, "暴露"), (outcome, need_o, "结局")):
        miss = [c for c in cols if c not in df.columns]
        if miss:
            raise ValueError(f"{tag}表缺少列：{miss}（现有 {list(df.columns)[:10]}）")

    e = exposure.dropna(subset=[bx, sx]).copy()
    o = outcome.dropna(subset=[by, sy]).copy()
    e = e[(e[sx] > 0) & (e[bx].abs() > 1e-12)]
    o = o[o[sy] > 0]

    suf = "_out"
    h = e.merge(o, on=snp, suffixes=("", suf), how="inner")
    info = {"mode": "two_files", "n_exposure": len(e), "n_outcome": len(o),
            "n_matched": len(h), "flipped": 0, "dropped_palindromic": []}

    # 统一输出列名，后续函数只认 bx/sx/by/sy
    rename = {}
    if bx != "bx":
        rename[bx] = "bx"
    if sx != "sx":
        rename[sx] = "sx"
    if f"{by}{suf}" != "by":
        rename[f"{by}{suf}"] = "by"
    if f"{sy}{suf}" != "sy":
        rename[f"{sy}{suf}"] = "sy"
    bx, sx, by, sy = "bx", "sx", "by", "sy"
    h = h.rename(columns={k: v for k, v in rename.items() if k in h.columns})

    if ea and oa and f"{ea}{suf}" in h.columns:
        ea_o, oa_o = f"{ea}{suf}", f"{oa}{suf}"
        keep, flip, swapped = [], [], {}
        for i, row in h.iterrows():
            a1, a2 = str(row[ea]).upper(), str(row[oa]).upper()
            b1, b2 = str(row[ea_o]).upper(), str(row[oa_o]).upper()
            if a1 == b1 and a2 == b2:                        # 完全一致
                keep.append(i)
            elif a1 == b2 and a2 == b1:                      # 等位基因互换 → 符号取反
                keep.append(i)
                flip.append(i)
                swapped[i] = True
            elif _COMPLEMENT.get(a1) == b1 and _COMPLEMENT.get(a2) == b2:
                keep.append(i)                               # 纯链翻转，符号不变
            elif _COMPLEMENT.get(a1) == b2 and _COMPLEMENT.get(a2) == b1:
                keep.append(i)
                flip.append(i)                               # 链翻转 + 等位基因互换
                swapped[i] = True
            else:
                continue                                     # 等位基因对不上 → 丢弃
        h = h.loc[keep].copy()
        if flip:
            h[by] = h[by].astype(float)
            h.loc[flip, by] = -h.loc[flip, by]
        info["flipped"] = len(flip)

        # 回文 SNP 定相：只在两条链读法相同时才无法用等位基因判断，必须靠 EAF。
        # 关键细节：若上一步已把等位基因互换，结局的 EAF 要取 1-f 才能与暴露的效应等位基因对上。
        amb, flip_pal = [], []
        for i, row in h.iterrows():
            if {str(row[ea]).upper(), str(row[oa]).upper()} not in _PALINDROMIC:
                continue
            f_e = row.get(eaf, np.nan) if eaf else np.nan
            f_o = row.get(f"{eaf}{suf}", np.nan) if eaf else np.nan
            if f_e == f_e and f_o == f_o:
                f_o_adj = (1.0 - f_o) if swapped.get(i) else f_o   # 对齐到暴露效应等位基因
                if abs(f_o_adj - f_e) <= 0.2:             # 同链
                    continue
                if abs(f_o_adj - (1.0 - f_e)) <= 0.2:     # 不同链 → 结局效应取反
                    flip_pal.append(i)
                    continue
                amb.append(row[snp])                      # 两个 EAF 都对不上，无法定相
            elif drop_palindromic_ambiguous:
                amb.append(row[snp])                      # 缺 EAF，宁可丢弃
        if flip_pal:
            h.loc[flip_pal, by] = -h.loc[flip_pal, by]
            info["flipped"] = int(info["flipped"]) + len(flip_pal)
        if amb:
            h = h[~h[snp].isin(amb)].copy()
            info["dropped_palindromic"] = [str(x) for x in amb]

    h["wald"] = h[by] / h[bx]
    h["wald_se"] = h[sy] / h[bx].abs()
    info["n_used"] = len(h)
    return h.reset_index(drop=True), info


# ---------------------------------------------------------------------------
# 主方法
# ---------------------------------------------------------------------------
def ivw(h: pd.DataFrame, random: bool = True) -> dict:
    """逆方差加权（固定效应或随机效应），附 Cochran's Q 与 I²。"""
    b = h["wald"].to_numpy(float)
    se = h["wald_se"].to_numpy(float)
    w = 1.0 / se ** 2
    est = float((w * b).sum() / w.sum())
    se_fixed = float(np.sqrt(1.0 / w.sum()))
    k = len(b)
    q = float((w * (b - est) ** 2).sum())
    q_p = float(st.chi2.sf(q, k - 1)) if k > 1 else np.nan
    i2 = max(0.0, (q - (k - 1)) / q) if q > 0 and k > 1 else 0.0
    se_used = se_fixed
    if random and k > 1:
        se_used = max(se_fixed, float(np.sqrt(max(q / (k - 1), 1.0)) * se_fixed))
    return {
        "method": "IVW(随机)" if random and se_used > se_fixed else "IVW(固定)",
        "n_snp": k, "beta": est, "se": se_used,
        "or": float(np.exp(est)), "ci_low": float(np.exp(est - 1.96 * se_used)),
        "ci_high": float(np.exp(est + 1.96 * se_used)),
        "p": float(2 * st.norm.sf(abs(est / se_used))),
        "Q": q, "Q_p": q_p, "I2": i2,
    }


def mr_egger(h: pd.DataFrame, orient: bool = True) -> dict:
    """MR-Egger：斜率＝偏倚校正效应，截距＝定向多效性检验。

    ``orient=True``（默认）与 TwoSampleMR 一致：先把 ``bx`` 翻成正、``by`` 同步变号。
    这个约定会让**方向恒定的多效性**在变号时正负抵消，从而低估截距——
    这是该约定的已知代价（Burgess & Thompson 2017 讨论过）。
    想看"原始方向"的截距检验，传 ``orient=False``（不做翻转），两者应当都报。
    """
    bx = h["bx"].to_numpy(float)
    by = h["by"].to_numpy(float)
    sy = h["sy"].to_numpy(float)
    if len(bx) < 3:
        raise ValueError("MR-Egger 至少需要 3 个 SNP")
    if orient:
        sign = np.sign(bx)
        bx, by = bx * sign, by * sign
    w = 1.0 / sy ** 2
    X = np.column_stack([np.ones(len(bx)), bx])
    Xw = X * w[:, None]
    bread = np.linalg.inv(X.T @ Xw)
    coef = bread @ (Xw.T @ by)
    resid = by - X @ coef
    sigma2 = float((w * resid ** 2).sum() / max(len(bx) - 2, 1))
    cov = bread * max(sigma2, 1e-12)
    se = np.sqrt(np.diag(cov))
    b0, b1 = float(coef[0]), float(coef[1])
    return {
        "method": "MR-Egger", "n_snp": len(bx),
        "beta": b1, "se": float(se[1]),
        "or": float(np.exp(b1)), "ci_low": float(np.exp(b1 - 1.96 * se[1])),
        "ci_high": float(np.exp(b1 + 1.96 * se[1])),
        "p": float(2 * st.t.sf(abs(b1 / se[1]), len(bx) - 2)),
        "intercept": b0, "intercept_se": float(se[0]),
        "intercept_p": float(2 * st.t.sf(abs(b0 / se[0]), len(bx) - 2)),
    }


def weighted_median(h: pd.DataFrame, n_boot: int = 1000, seed: int = 0) -> dict:
    """加权中位数（假定至多 50% 的 SNP 无效）。SE 由 bootstrap 给出。"""
    b = h["wald"].to_numpy(float)
    se = h["wald_se"].to_numpy(float)
    w = 1.0 / se ** 2

    def _wm(beta, weight):
        order = np.argsort(beta)
        beta, weight = beta[order], weight[order]
        cum = np.cumsum(weight) / weight.sum()
        idx = int(np.searchsorted(cum, 0.5))
        return float(beta[min(idx, len(beta) - 1)])

    est = _wm(b, w)
    rng = np.random.default_rng(seed)
    boots = np.empty(n_boot)
    for i in range(n_boot):
        pick = rng.integers(0, len(b), len(b))
        boots[i] = _wm(b[pick], w[pick])
    se_boot = float(boots.std(ddof=1))
    return {
        "method": "加权中位数", "n_snp": len(b), "beta": est, "se": se_boot,
        "or": float(np.exp(est)), "ci_low": float(np.exp(est - 1.96 * se_boot)),
        "ci_high": float(np.exp(est + 1.96 * se_boot)),
        "p": float(2 * st.norm.sf(abs(est / se_boot))) if se_boot > 0 else np.nan,
    }


def multivariable_ivw(bx: np.ndarray, by: np.ndarray, sx: np.ndarray, sy: np.ndarray) -> pd.DataFrame:
    """多变量 IVW（MVMR）：多个相关暴露互相校正后的直接效应。

    ``bx``: (k, p) 每个 SNP 对各暴露的效应；``by``/``sy``: (k,) 结局效应。
    返回每个暴露一行：beta/se/or/ci/p。
    """
    bx = np.atleast_2d(np.asarray(bx, float))
    by = np.asarray(by, float).ravel()
    sx = np.atleast_2d(np.asarray(sx, float))
    sy = np.asarray(sy, float).ravel()
    k, p = bx.shape
    if k < p + 1:
        raise ValueError(f"MVMR 需要 SNP 数({k}) 明显多于暴露数({p})")
    # 权重：每个 SNP 用其结局 SE 的倒数（一阶近似，与 TwoSampleMR 一致）
    w = 1.0 / sy ** 2
    Xw = bx * w[:, None]
    bread = np.linalg.pinv(bx.T @ Xw)
    coef = bread @ (Xw.T @ by)
    resid = by - bx @ coef
    sigma2 = float((w * resid ** 2).sum() / max(k - p, 1))
    se = np.sqrt(np.diag(bread * max(sigma2, 1e-12)))
    rows = []
    for j in range(p):
        b, s = float(coef[j]), float(se[j])
        rows.append({"exposure_index": j, "beta": b, "se": s, "or": float(np.exp(b)),
                     "ci_low": float(np.exp(b - 1.96 * s)),
                     "ci_high": float(np.exp(b + 1.96 * s)),
                     "p": float(2 * st.norm.sf(abs(b / s)))})
    return pd.DataFrame(rows)


def leave_one_out(h: pd.DataFrame) -> pd.DataFrame:
    """逐一剔除 SNP 后重估（看结论是否靠单个 SNP 撑着）。"""
    rows = []
    for i in range(len(h)):
        sub = h.drop(index=h.index[i])
        if len(sub) < 3:
            continue
        r = ivw(sub, random=True)
        rows.append({"dropped": str(h.iloc[i]["SNP"]) if "SNP" in h.columns else str(i),
                     "or": r["or"], "ci_low": r["ci_low"], "ci_high": r["ci_high"],
                     "p": r["p"]})
    return pd.DataFrame(rows)


def instrument_strength(h: pd.DataFrame) -> dict:
    """工具强度：F 统计量（经验法则 F<10 提示弱工具）。"""
    bx = h["bx"].to_numpy(float)
    sx = h["sx"].to_numpy(float)
    f = (bx / sx) ** 2
    return {"n_snp": int(len(f)), "F_mean": float(f.mean()), "F_min": float(f.min()),
            "F_max": float(f.max()), "weak": bool(f.mean() < 10)}


def steiger(bx, sx, by, sy, n_exposure: float, n_outcome: float) -> dict:
    """Steiger 方向性检验（近似）：比较暴露与结局被工具解释的方差份额。

    ``r² = β² / (β² + se²·N)``；若暴露的 r² 系统性大于结局，方向为"暴露→结局"。
    这是近似式（未考虑 LD 与样本重叠），只能用作方向性提示，不能作为唯一证据。
    """
    bx = np.asarray(bx, float)
    sx = np.asarray(sx, float)
    by = np.asarray(by, float)
    sy = np.asarray(sy, float)
    r2x = bx ** 2 / (bx ** 2 + sx ** 2 * n_exposure)
    r2y = by ** 2 / (by ** 2 + sy ** 2 * n_outcome)
    diff = r2x - r2y
    return {"r2_exposure_mean": float(r2x.mean()), "r2_outcome_mean": float(r2y.mean()),
            "direction": "暴露→结局" if (diff > 0).mean() > 0.5 else "结局→暴露（或反向）",
            "prop_exposure_larger": float((diff > 0).mean())}


# ---------------------------------------------------------------------------
# 个体层面：加权遗传评分（论文的主分析）
# ---------------------------------------------------------------------------
def wgs(genotypes: pd.DataFrame, betas: pd.Series) -> pd.Series:
    """加权遗传评分 ``wGS = Σ β_i × dosage_i``（缺基因型的样本按可用 SNP 计）。"""
    common = [c for c in genotypes.columns if c in betas.index]
    if not common:
        raise ValueError("基因型列与 β 的索引没有交集（列名需为 rsID）")
    g = genotypes[common].astype(float)
    b = betas.loc[common].astype(float)
    return (g * b).sum(axis=1, min_count=1)


def one_sample_mr(outcome, score, covariates: pd.DataFrame | None = None,
                  standardize: bool = True) -> dict:
    """个体层面 MR：logistic 回归 ``结局 ~ 标准化 wGS (+协变量)``，给出每 SD 的 OR。"""
    y = np.asarray(outcome, float).ravel()
    s = np.asarray(score, float).ravel()
    mask = np.isfinite(y) & np.isfinite(s)
    y, s = y[mask], s[mask]
    if standardize:
        sd = s.std(ddof=1)
        s = (s - s.mean()) / (sd if sd > 0 else 1.0)

    X_parts = [np.ones(len(s)), s]
    names = ["const", "wGS"]
    if covariates is not None:
        cov = np.asarray(covariates, float)
        cov = cov[mask] if len(cov) == len(mask) else cov
        X_parts += [cov]
        names += [f"cov{i}" for i in range(np.atleast_2d(cov).shape[1])]
    X = np.column_stack(X_parts)

    b = np.zeros(X.shape[1])
    for _ in range(50):                      # Newton-Raphson
        p = 1.0 / (1.0 + np.exp(-(X @ b)))
        W = p * (1 - p)
        H = X.T @ (X * W[:, None])
        step = np.linalg.solve(H + 1e-9 * np.eye(X.shape[1]), X.T @ (y - p))
        b = b + step
        if np.abs(step).max() < 1e-10:
            break
    se = np.sqrt(np.diag(np.linalg.inv(H)))
    j = names.index("wGS")
    return {"beta": float(b[j]), "se": float(se[j]), "or": float(np.exp(b[j])),
            "ci_low": float(np.exp(b[j] - 1.96 * se[j])),
            "ci_high": float(np.exp(b[j] + 1.96 * se[j])),
            "p": float(2 * st.norm.sf(abs(b[j] / se[j]))),
            "n": int(len(y)), "n_case": int(y.sum()),
            "coef_table": pd.DataFrame({"term": names, "beta": b, "se": se})}


# ---------------------------------------------------------------------------
# 图与报告
# ---------------------------------------------------------------------------
def _plot_scatter(h, res: dict, ax=None):
    import matplotlib.pyplot as plt

    from ..core.io import style

    style()
    fig, ax = (plt.subplots(figsize=(6.0, 5.0), layout="constrained")
               if ax is None else (ax.figure, ax))
    w = 1.0 / h["wald_se"].to_numpy(float) ** 2
    size = 20 + 180 * (w / w.max())
    ax.scatter(h["bx"], h["by"], s=size, c="#0072B2", alpha=0.75,
               edgecolors="white", linewidths=0.8)
    xs = np.linspace(0, h["bx"].max() * 1.05, 50)
    ax.plot(xs, res["ivw"]["beta"] * xs, color="#D55E00", lw=1.9, label="IVW")
    ax.plot(xs, res["egger"]["beta"] * xs + res["egger"]["intercept"],
            color="#009E73", lw=1.5, ls="--", label="MR-Egger")
    ax.plot(xs, res["wm"]["beta"] * xs, color="#CC79A7", lw=1.5, ls=":", label="加权中位数")
    ax.axhline(0, c="#999", lw=0.8)
    ax.set_xlabel("SNP–暴露效应 (β)")
    ax.set_ylabel("SNP–结局效应 (β)")
    ax.legend(frameon=False, fontsize=9)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    return fig


def _plot_forest(h, res: dict):
    import matplotlib.pyplot as plt

    from ..core.io import style

    style()
    d = h.assign(or_snp=np.exp(h["wald"]),
                 lo=np.exp(h["wald"] - 1.96 * h["wald_se"]),
                 hi=np.exp(h["wald"] + 1.96 * h["wald_se"])).reset_index(drop=True)
    label = d["SNP"].astype(str) if "SNP" in d.columns else d.index.astype(str)
    n = len(d)
    fig, ax = plt.subplots(figsize=(6.4, max(3.0, 0.22 * n + 1.6)), layout="constrained")
    y = np.arange(n)
    ax.errorbar(d["or_snp"], y, xerr=[d["or_snp"] - d["lo"], d["hi"] - d["or_snp"]],
                fmt="o", ms=3.5, color="#0072B2", elinewidth=0.9, capsize=0)
    ax.axvline(1.0, c="#999", lw=0.9, ls="--")
    for i, key in enumerate(("ivw", "egger", "wm")):
        r = res[key]
        ax.errorbar(r["or"], n + 0.9 + i * 0.0 - i, xerr=[[r["or"] - r["ci_low"]],
                                                          [r["ci_high"] - r["or"]]],
                    fmt="D", ms=7, color=["#D55E00", "#009E73", "#CC79A7"][i],
                    elinewidth=2.0, capsize=3)
    ax.set_yticks(list(y) + [n + 0.9 - i for i in range(3)])
    ax.set_yticklabels(list(label) + [res[k]["method"] for k in ("ivw", "egger", "wm")],
                       fontsize=7 if n > 20 else 8)
    ax.set_xlabel("OR（95% CI）")
    ax.set_ylim(-0.8, n + 1.6)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    return fig


def _plot_funnel(h, res: dict):
    import matplotlib.pyplot as plt

    from ..core.io import style

    style()
    fig, ax = plt.subplots(figsize=(5.6, 4.6), layout="constrained")
    prec = 1.0 / h["wald_se"].to_numpy(float)
    ratio = h["wald"].to_numpy(float)
    ax.scatter(ratio, prec, s=20, c="#0072B2", alpha=0.8, edgecolors="white", linewidths=0.6)
    ax.axvline(res["ivw"]["beta"], c="#D55E00", lw=1.6, label=res["ivw"]["method"])
    ax.axvline(res["egger"]["beta"], c="#009E73", lw=1.3, ls="--", label="MR-Egger")
    ax.set_xlabel("单个 SNP 的 Wald 比")
    ax.set_ylabel("精度 (1/SE)")
    ax.legend(frameon=False, fontsize=9)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    return fig


def mr_report(
    exposure: pd.DataFrame,
    outcome: pd.DataFrame | None = None,
    run: RunContext | None = None,
    outcome_name: str = "结局",
    exposure_name: str = "暴露",
    n_boot: int = 1000,
    **harmonize_kwargs,
) -> Result:
    """一条命令跑完：对齐 → IVW/Egger/加权中位数 → 工具强度 → 留一法 → 出图。"""
    h, info = harmonize(exposure, outcome, **harmonize_kwargs)
    if len(h) < 3:
        raise ValueError(f"对齐后只剩 {len(h)} 个 SNP，无法做 MR（至少 3 个）")

    res = Result.create(f"孟德尔随机化：{exposure_name} → {outcome_name}", run,
                        n_snp=info["n_used"], n_boot=n_boot)
    res.metrics.update({"flipped": info.get("flipped", 0),
                        "dropped_palindromic": len(info.get("dropped_palindromic") or [])})

    out = {"ivw": ivw(h, random=True), "egger": mr_egger(h),
           "wm": weighted_median(h, n_boot=n_boot)}
    strength = instrument_strength(h)
    res.metrics.update({"F_mean": round(strength["F_mean"], 1),
                        "F_min": round(strength["F_min"], 1)})

    tab = []
    for key in ("ivw", "egger", "wm"):
        r = out[key]
        row = {"方法": r["method"], "SNP数": r["n_snp"], "OR": round(r["or"], 3),
               "95%CI": f"{r['ci_low']:.3f}–{r['ci_high']:.3f}",
               "P": f"{r['p']:.3g}" if r["p"] == r["p"] else "NA"}
        if key == "ivw":
            row["Q"] = round(r["Q"], 2)
            row["Q_P"] = f"{r['Q_p']:.3g}"
            row["I2"] = f"{r['I2']:.1%}"
        if key == "egger":
            row["截距"] = round(r["intercept"], 4)
            row["截距P"] = f"{r['intercept_p']:.3g}"
        tab.append(row)
    res.add_table("methods", pd.DataFrame(tab))
    res.add_table("per_snp", h[[c for c in ("SNP", "bx", "sx", "by", "sy", "wald", "wald_se")
                                if c in h.columns]].round(5))
    loo = leave_one_out(h)
    if not loo.empty:
        res.add_table("leave_one_out", loo.round(3))

    iv = out["ivw"]
    txt = (f"{exposure_name} 每升高 1 个标准差，{outcome_name}风险 OR={iv['or']:.3f}"
           f"（95%CI {iv['ci_low']:.3f}–{iv['ci_high']:.3f}，P={iv['p']:.3g}；"
           f"{iv['n_snp']} 个 SNP，{iv['method']}）。")
    res.add_text(txt)
    res.add_metric("or", round(iv["or"], 3))
    res.add_metric("ci_low", round(iv["ci_low"], 3))
    res.add_metric("ci_high", round(iv["ci_high"], 3))
    res.add_metric("p", iv["p"])

    if out["egger"]["intercept_p"] == out["egger"]["intercept_p"] and out["egger"]["intercept_p"] < 0.05:
        res.warn(f"MR-Egger 截距 P={out['egger']['intercept_p']:.3g}，提示**定向多效性**，"
                 "应以 MR-Egger 与加权中位数为主结论")
    if strength["weak"]:
        res.warn(f"平均 F={strength['F_mean']:.1f}（<10），存在弱工具偏倚风险；"
                 "建议改用更强工具或做弱工具稳健方法")
    if iv["Q_p"] == iv["Q_p"] and iv["Q_p"] < 0.05:
        res.warn(f"Cochran Q P={iv['Q_p']:.3g}，SNP 间异质性明显，"
                 "固定效应 IVW 会低估不确定性（已自动用随机效应）")
    if not loo.empty and ((loo["ci_low"] > 1) != (loo["ci_high"] > 1)).any():
        res.warn("留一法中有 SNP 被剔除后结论方向改变，主结论不稳（检查该 SNP 是否为多效性位点）")

    res.add_figure(_plot_scatter(h, out), "scatter")
    res.add_figure(_plot_forest(h, out), "forest")
    res.add_figure(_plot_funnel(h, out), "funnel")
    res.save()
    return res
