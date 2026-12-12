"""PSM 全流程：匹配、均衡性诊断、匹配后回归与生存分析。

对应 Zstats 的四个界面
--------------------
| 界面 | 入口 |
|------|------|
| PSM匹配（六个页签） | :func:`psm_analysis` |
| PSM后回归分析（线性/常规logistic/条件logistic） | :func:`psm_regression` |
| PSM后生存分析（常规cox/分层cox/稳健cox/脆弱模型） | :func:`psm_survival` |
| PSM后生存曲线（数据集选 PSM前/PSM后） | :func:`km_analysis` + `psm_analysis` 的匹配后数据 |

为什么匹配后还要"再分析"
----------------------
匹配只是让两组基线可比，**不会自动给出效应**。匹配后数据是一个"配对样本"，
分析方法必须尊重配对结构：

* 1:1 配对、结局二分类 → **条件 logistic**（不是普通 logistic，后者忽略配对，SE 会偏大）
* 1:1 配对、生存结局 → **分层 Cox**（按对分层）或**稳健 Cox**（按对聚类算三明治方差）
* 连续结局 → 普通线性回归即可，但也可按对聚类

条件 logistic 的对数似然（每对 1 例 1 对照）::

    log L = Σ_pairs [ β·x_case − log( e^{β·x_case} + e^{β·x_control} ) ]

它等价于"每对内部比较"，配对变量（如性别、中心）自动被条件掉，不再进入模型——
这是配对设计特有的好处，也是它和"把配对 ID 当协变量"的根本区别。

脆弱模型（frailty）
------------------
分层 Cox 假设各对的基线风险完全不同（不估计），稳健 Cox 允许对内有相关但用三明治
方差吸收；脆弱模型则假设对间存在**随机效应**（Gamma 或 log-normal），
用边际似然估计。本模块实现 **Gamma 脆弱模型的 EM**（Klein 1992），
输出方差参数 θ 与校正后的 HR；θ→0 时退化为普通 Cox。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats as st

from .common import parse_exports
from ..core.config import RunContext
from ..core.io import fmt_p, p_stars, style
from ..core.result import Result
from ..core.validate import coerce_binary, require_columns
from .linear import design_matrix
from .logistic import logit_fit, predict_proba
from .psm import _smd_table, caliper_text
from .survival import cox_fit, cox_strata_fit

_MODELS_REG = {"linear": "线性回归", "logistic": "常规 logistic",
               "clogit": "条件 logistic"}
_MODELS_SURV = {"cox": "常规 Cox", "strata": "分层 Cox",
                "robust": "稳健估计 Cox", "frailty": "Cox 脆弱模型"}


# ---------------------------------------------------------------------------
# 匹配核心（供 psm / psm_analysis 共用）
# ---------------------------------------------------------------------------
def match_ps(
    df: pd.DataFrame,
    treat: str,
    covariates: list[str],
    caliper: float = 0.2,
    ratio: int = 1,
    seed: int = 42,
) -> dict:
    """估计 PS 并做卡钳最近邻匹配。返回数据、配对、PS 与卡钳。"""
    rng = np.random.default_rng(seed)
    require_columns(df, [treat, *covariates], "PSM")
    data = df.copy()
    data[treat] = coerce_binary(data[treat], treat).astype("Int64")
    # 协变量里的缺失会让 design_matrix 产出 NaN，logit 的 SVD 直接不收敛，
    # 报错却是 "SVD did not converge"——看不出是缺数据。这里显式按完整病例筛选，
    # 后面 table1 也比较的是同一批人。
    data = data.dropna(subset=[treat, *covariates])
    n0, n1 = int((data[treat] == 0).sum()), int((data[treat] == 1).sum())
    if min(n0, n1) < 10:
        raise ValueError(f"两组样本过少（{n0} vs {n1}），PSM 结果不可靠")

    X, names, refs = design_matrix(data, covariates)
    y = data[treat].astype(float).to_numpy()
    fit = logit_fit(X, y)
    ps = predict_proba(X, fit["beta"])
    lps = np.log(np.clip(ps, 1e-6, 1 - 1e-6) / (1 - np.clip(ps, 1e-6, 1 - 1e-6)))
    data = data.assign(_ps=ps, _lps=lps)

    cal = caliper * float(np.std(lps, ddof=1))
    treated = data[data[treat] == 1].sample(frac=1.0, random_state=seed).sort_values("_lps")
    control = data[data[treat] == 0]
    used: set = set()
    pairs: list[tuple] = []
    pair_id: dict = {}
    for idx, row in treated.iterrows():
        pool = control[~control.index.isin(used)]
        if pool.empty:
            break
        dist = (pool["_lps"] - row["_lps"]).abs()
        near = dist.nsmallest(ratio)
        picked = near[near <= cal]
        if picked.empty:
            continue
        pid = len(pairs) // max(ratio, 1)
        for cidx in picked.index:
            used.add(cidx)
            pairs.append((idx, cidx))
            pair_id[idx] = pid
            pair_id[cidx] = pid
    if not pairs:
        raise ValueError(f"卡钳 {cal:.3f} 内没有可匹配对，请放宽 caliper 或换协变量")

    matched_idx = [i for pair in pairs for i in pair]
    matched = data.loc[matched_idx].copy()
    matched["_pair"] = [pair_id[i] for i in matched_idx]
    return {"data": data, "matched": matched, "pairs": pairs, "caliper": cal,
            "ps_fit": fit, "n_treated": n1, "n_control": n0, "refs": refs,
            "names": names, "_rng": rng}


# ---------------------------------------------------------------------------
# 1) PSM 匹配（六个页签）
# ---------------------------------------------------------------------------
def psm_analysis(
    df: pd.DataFrame,
    treat: str,
    covariates: list[str],
    run: RunContext | None = None,
    normal: list[str] | None = None,
    skewed: list[str] | None = None,
    categorical: list[str] | None = None,
    digits: int = 2,
    caliper: float = 0.2,
    ratio: int = 1,
    seed: int = 42,
    export: str | tuple[str, ...] | None = None,
) -> Result:
    """PSM 匹配 + 匹配前后诊断（界面「PSM匹配」）。

    六个页签与本函数的产出
    --------------------
    | 界面页签 | 产出 |
    |----------|------|
    | 匹配前分组差异性分析 | ``table1_before`` |
    | 倾向得分匹配 | ``ps_summary``（PS 分布与匹配对） |
    | 匹配前后概率密度分析图 | 图 ``ps_density``（匹配前/后两幅） |
    | 匹配前后SMD分析图 | 图 ``love_plot`` |
    | 匹配前后统计分析合并表 | ``merged_table``（一行一个变量，前/后并列 + SMD） |
    | 下载数据 | ``matched_data.csv``（路径见 metrics.matched_file） |

    ``normal`` / ``skewed`` / ``categorical``
        指定哪些变量按正态/偏态/分类描述（对应界面三个多选框），
        未指定的按数据类型自动判定。
    """
    from .compare import batch_compare

    out = match_ps(df, treat, covariates, caliper=caliper, ratio=ratio, seed=seed)
    data, matched = out["data"], out["matched"]

    res = Result.create("PSM 匹配", run, n_before=int(len(data)),
                        n_matched=int(len(matched)), ratio=ratio,
                        caliper=caliper, n_pairs=len(out["pairs"]))
    res.add_metric("n_treated_before", out["n_treated"])
    res.add_metric("n_control_before", out["n_control"])
    res.add_metric("n_dropped", int(len(data) - len(matched)))

    # ---- 匹配前/后基线差异 ----
    before = batch_compare(data, by=treat, vars=covariates, normal=normal, skewed=skewed,
                           categorical=categorical, missing="exclude", digits=digits,
                           name="匹配前分组差异性分析")
    after = batch_compare(matched, by=treat, vars=covariates, normal=normal, skewed=skewed,
                          categorical=categorical, missing="exclude", digits=digits,
                          name="匹配后分组差异性分析")
    res.add_table("table1_before", before.tables["batch_compare"])
    res.add_table("table1_after", after.tables["batch_compare"])

    # ---- SMD 合并表 ----
    b = _smd_table(data, treat, covariates).rename(columns={"SMD": "SMD_匹配前"})
    a = _smd_table(matched, treat, covariates).rename(columns={"SMD": "SMD_匹配后"})
    balance = b.merge(a, on=["变量", "类型"], how="left")
    balance["改善"] = balance.apply(
        lambda r: "-" if pd.isna(r["SMD_匹配前"]) or pd.isna(r["SMD_匹配后"])
        else f"{float(r['SMD_匹配前']) - float(r['SMD_匹配后']):+.3f}", axis=1)
    balance["均衡(SMD<0.1)"] = balance["SMD_匹配后"].apply(
        lambda v: "是" if pd.notna(v) and float(v) < 0.1 else "否")
    res.add_table("balance", balance)
    res.add_metric("max_smd_before", round(float(balance["SMD_匹配前"].max()), 4))
    res.add_metric("max_smd_after", round(float(balance["SMD_匹配后"].max()), 4))
    bad = balance.loc[balance["均衡(SMD<0.1)"] == "否", "变量"].tolist()
    if bad:
        res.warn(f"匹配后仍有变量 SMD≥0.1：{bad}（可放宽卡钳、增补协变量或改用 IPTW）")

    # ---- 合并表：前/后并列 ----
    merged = _merged_baseline(before.tables["batch_compare"], after.tables["batch_compare"],
                              balance, digits)
    res.add_table("merged_table", merged)

    # ---- PS 汇总 ----
    ps_tbl = pd.DataFrame([
        {"组别": "处理组", "n": out["n_treated"],
         "PS均值": round(float(data.loc[data[treat] == 1, "_ps"].mean()), 4),
         "PS中位数": round(float(data.loc[data[treat] == 1, "_ps"].median()), 4),
         "PS范围": _range_text(data.loc[data[treat] == 1, "_ps"])},
        {"组别": "对照组", "n": out["n_control"],
         "PS均值": round(float(data.loc[data[treat] == 0, "_ps"].mean()), 4),
         "PS中位数": round(float(data.loc[data[treat] == 0, "_ps"].median()), 4),
         "PS范围": _range_text(data.loc[data[treat] == 0, "_ps"])},
    ])
    res.add_table("ps_summary", ps_tbl)
    res.add_metric("caliper_logit", round(out["caliper"], 4))

    # ---- 图：PS 密度 + Love 图 ----
    _plot_ps_density(data, matched, treat, res)
    _plot_love(balance, res)

    # ---- 下载匹配后数据 ----
    matched_path = res.run.dir / "matched_data.csv"
    matched.drop(columns=["_ps", "_lps"], errors="ignore").to_csv(
        matched_path, index=False, encoding="utf-8-sig")
    res.add_metric("matched_file", str(matched_path))
    res.add_table("matched_data",
                  matched.drop(columns=["_ps", "_lps"], errors="ignore"))

    res.add_text(
        f"匹配前 {len(data)} 例（处理 {out['n_treated']} / 对照 {out['n_control']}），"
        f"匹配后 {len(matched)} 例（{len(out['pairs'])} 对），卡钳={caliper_text(out['caliper'])}。"
    )
    res.add_text(
        f"最大 |SMD| 由 {balance['SMD_匹配前'].max():.3f} 降到 "
        f"{balance['SMD_匹配后'].max():.3f}；"
        "常用标准是匹配后所有协变量 |SMD|<0.1。"
    )
    if ratio > 1:
        res.add_text(f"匹配比 1:{ratio}：同一个处理组个体对应 {ratio} 个对照，"
                     "后续分析须用稳健/聚类方差或条件模型，不能当独立样本。")
    _export(res, export, matched_path)
    res.save()
    return res


def _range_text(s: pd.Series) -> str:
    return f"{float(s.min()):.3f}–{float(s.max()):.3f}"


def _merged_baseline(before: pd.DataFrame, after: pd.DataFrame,
                     balance: pd.DataFrame, digits: int) -> pd.DataFrame:
    """把"匹配前/匹配后"两张基线表合成一行一个变量的大表。

    变量行带 SMD；分类变量的水平行（以空格开头）保留在变量行之后，
    SMD 留空——它们本身不单独算 SMD，避免出现"每个水平都有自己的 SMD"的误读。
    """
    def prep(tbl: pd.DataFrame, prefix: str) -> pd.DataFrame:
        d = tbl.copy()
        d["变量"] = d["变量"].astype(str)
        keep = [c for c in d.columns if c not in {"检验方法", "统计量", "P(FDR)"}]
        d = d[keep].rename(columns={"0": "对照", "1": "处理"})
        d.columns = ["变量"] + [f"{prefix}-{c}" for c in d.columns[1:]]
        return d

    b, a = prep(before, "前"), prep(after, "后")
    order = list(dict.fromkeys(list(b["变量"]) + list(a["变量"])))
    out = b.merge(a, on="变量", how="outer", sort=False)
    # outer merge 会按 key 重排，这里强制回到"变量行 → 其水平行"的原始顺序
    out["变量"] = pd.Categorical(out["变量"], categories=order, ordered=True)
    out = out.sort_values("变量").reset_index(drop=True)
    out["变量"] = out["变量"].astype(str)
    smd = balance[["变量", "SMD_匹配前", "SMD_匹配后"]].copy()
    smd["变量"] = smd["变量"].astype(str)
    out = out.merge(smd, on="变量", how="left", sort=False)
    out["SMD_匹配前"] = out["SMD_匹配前"].round(3)
    out["SMD_匹配后"] = out["SMD_匹配后"].round(3)
    return out


def _plot_ps_density(data: pd.DataFrame, matched: pd.DataFrame, treat: str,
                     res: Result) -> None:
    """匹配前/后倾向得分密度图（界面「匹配前后概率密度分析图」）。"""
    plt = style()
    fig, axes = plt.subplots(1, 2, figsize=(9.6, 3.8), sharey=True)
    for ax, d, title in ((axes[0], data, "匹配前"), (axes[1], matched, "匹配后")):
        for lv, color, label in ((1, "#eb2f96", "处理组"), (0, "#2f54eb", "对照组")):
            vals = d.loc[d[treat] == lv, "_ps"].dropna()
            if len(vals) < 3:
                continue
            xs = np.linspace(0, 1, 200)
            kde = st.gaussian_kde(vals.to_numpy(dtype=float))
            ax.plot(xs, kde(xs), color=color, lw=1.6, label=f"{label}（n={len(vals)}）")
            ax.fill_between(xs, kde(xs), color=color, alpha=0.16)
        ax.set_xlim(0, 1)
        ax.set_xlabel("倾向性评分（PS）")
        ax.set_title(title)
        ax.legend(frameon=False, fontsize=9)
        ax.grid(ls=":", color="#ededed")
        ax.set_axisbelow(True)
    axes[0].set_ylabel("密度")
    fig.suptitle("倾向得分分布（匹配前 vs 匹配后）")
    fig.tight_layout()
    res.add_figure(fig, "ps_density")
    plt.close(fig)


def _plot_love(balance: pd.DataFrame, res: Result) -> None:
    """Love 图：每个协变量 SMD 的前后变化（界面「匹配前后SMD分析图」）。"""
    plt = style()
    df = balance.dropna(subset=["SMD_匹配前"]).copy()
    if df.empty:
        return
    df = df.sort_values("SMD_匹配前", ascending=True)
    y = np.arange(len(df))
    fig, ax = plt.subplots(figsize=(6.0, max(3.0, 0.34 * len(df) + 1.4)))
    ax.axvline(0.1, color="#fa8c16", ls="--", lw=1.0, label="0.1 阈值")
    ax.scatter(df["SMD_匹配前"], y, s=42, color="#8c8c8c", label="匹配前", zorder=3)
    ax.scatter(df["SMD_匹配后"], y, s=42, color="#2f54eb", label="匹配后", zorder=3)
    for i, (_, r) in enumerate(df.iterrows()):
        ax.plot([r["SMD_匹配前"], r["SMD_匹配后"]], [i, i], color="#d9d9d9", lw=1.0, zorder=2)
    ax.set_yticks(y, df["变量"])
    ax.set_xlabel("标准化均数差（SMD）")
    ax.set_title("匹配前后 SMD 比较")
    ax.legend(frameon=False, fontsize=9)
    ax.grid(axis="x", ls=":", color="#ededed")
    ax.set_axisbelow(True)
    fig.tight_layout()
    res.add_figure(fig, "love_plot")
    plt.close(fig)


# ---------------------------------------------------------------------------
# 2) 条件 logistic（配对设计的正确做法）
# ---------------------------------------------------------------------------
def cond_logit_fit(X: np.ndarray, y: np.ndarray, strata: np.ndarray,
                   max_iter: int = 100, tol: float = 1e-8) -> dict:
    """条件 logistic 回归（每层 1 例病例 + ≥1 对照）。

    对数似然 ``Σ_k [βx_case − log Σ_{j∈k} e^{βx_j}]``，层内协变量自动条件掉。
    多于 1 例病例的层需要枚举组合，本实现会跳过并计数（常规 PSM 1:1/1:n 不会遇到）。

    方差用**解析**观测信息阵求逆，不用数值差分：配对数据的信息阵常常很小，
    差分步长稍不合适就会把 SE 算成 0，进而被误判为"完全分离"。
    """
    X = np.asarray(X, dtype=float)
    yv = np.asarray(y, dtype=int)
    s = np.asarray(strata)
    beta = np.zeros(X.shape[1])
    skipped = 0
    groups: dict = {}
    for k in pd.unique(s):
        m = s == k
        if int(yv[m].sum()) != 1:
            skipped += 1
            continue
        groups[k] = np.where(m)[0]
    if not groups:
        raise ValueError("没有可用的匹配层（每层需恰好 1 例病例）")

    def terms(b: np.ndarray):
        ll, g = 0.0, np.zeros(X.shape[1])
        info = np.zeros((X.shape[1], X.shape[1]))
        for idx in groups.values():
            xi = X[idx]
            eta = xi @ b
            mx = float(eta.max())
            w = np.exp(eta - mx)
            sw = float(w.sum())
            ll += float(eta[yv[idx] == 1][0] - (mx + np.log(sw)))
            pj = w / sw
            xbar = pj @ xi
            g += xi[yv[idx] == 1][0] - xbar
            dev = xi - xbar
            info += (dev * pj[:, None]).T @ dev     # 观测信息阵（正定）
        return ll, g, info

    ll, gr, info = terms(beta)
    for _it in range(max_iter):
        try:
            step = np.linalg.solve(info, gr)
        except np.linalg.LinAlgError:
            step = np.linalg.pinv(info) @ gr
        scale = 1.0
        ok = False
        for _ in range(30):
            cand = beta + scale * step
            ll_c = terms(cand)[0]
            if np.isfinite(ll_c) and ll_c >= ll - 1e-10:
                beta, ll, ok = cand, ll_c, True
                break
            scale /= 2
        if not ok:
            break
        ll, gr, info = terms(beta)
        if np.max(np.abs(scale * step)) < tol:
            break

    try:
        cov = np.linalg.inv(info)
    except np.linalg.LinAlgError:
        cov = np.linalg.pinv(info)
    se = np.sqrt(np.maximum(np.diag(cov), 0))
    # 层内恒定的协变量（例如把处理组本身塞进模型）在条件似然里被条件掉，
    # 对应行列的信息阵为 0、SE≈0，这是"估不出"而不是小样本噪声。
    # 只把这些列置 NaN，其余变量照常报 SE（早先"全部置 NaN"会把有效变量一起废掉）。
    # 判据取三条并集：SE 塌成 0（信息阵奇异）、β 发散（完全分离，logOR>20 即 OR>5e8，
    # 临床上不可能）、或 β 非有限。只看 SE 会漏掉"β 发散但 SE 也随之变大"的分离情形。
    unidentified = (se <= 1e-8) | (~np.isfinite(beta)) | (np.abs(beta) > 20)
    out_se = se.astype(float).copy()
    out_se[unidentified] = np.nan
    return {"beta": beta, "se": out_se, "cov": cov, "loglik": float(ll),
            "n": int(sum(len(v) for v in groups.values())),
            "n_strata": len(groups), "n_events": len(groups),
            "skipped": skipped, "separated": bool(unidentified.any()),
            "unidentified": [int(i) for i in np.where(unidentified)[0]],
            "iter": _it + 1}


# ---------------------------------------------------------------------------
# 3) 分层 / 稳健 / 脆弱 Cox
# ---------------------------------------------------------------------------
def cox_cluster_robust(X: np.ndarray, time: np.ndarray, event: np.ndarray,
                       cluster: np.ndarray) -> dict:
    """Cox + 按簇（配对 ID）聚类稳健方差（三明治）。

    普通 Cox 假设个体独立；匹配后同一个人与配对对照不独立，SE 会被低估。
    这里用个体得分（score residual）按簇汇总后构造三明治方差：
    ``cov = bread · (Σ_c U_c U_cᵀ) · bread``，bread 为观测信息阵之逆。
    """
    fit = cox_fit(X, time, event)
    X = np.asarray(X, float)
    t = np.asarray(time, float)
    e = np.asarray(event, int)
    cl = np.asarray(cluster)
    beta = np.asarray(fit["beta"])
    n, p = X.shape
    score = np.zeros((n, p))
    for ut in np.unique(t[e == 1]):
        risk = t >= ut
        eta = X[risk] @ beta
        w = np.exp(eta - eta.max())
        sw = w.sum()
        xr = X[risk]
        xbar = (w @ xr) / sw
        em = (t[risk] == ut) & (e[risk] == 1)
        d = int(em.sum())
        idx = np.where(risk)[0]
        score[idx] -= (w / sw)[:, None] * d * (xr - xbar)
        score[idx[em]] += xr[em] - xbar
    clusters = pd.unique(cl)
    U = np.vstack([score[cl == c].sum(axis=0) for c in clusters])
    meat = U.T @ U
    bread = np.linalg.pinv(-_cox_info(X, t, e, beta))
    cov = bread @ meat @ bread
    se = np.sqrt(np.maximum(np.diag(cov), 0))
    out = dict(fit)
    out.update({"se": se, "cov": cov, "robust": True, "n_clusters": len(clusters),
                "cluster_se": se})
    return out


def logit_cluster_robust(X: np.ndarray, y: np.ndarray, cluster: np.ndarray) -> dict:
    """常规 logistic + 按簇聚类稳健方差（三明治）。

    条件 logistic 只利用「层内结局不一致」的对。结局罕见时（如 ICU 死亡、
    再入院），大部分配对两层内结局相同，会被整层丢掉，可用信息所剩无几。
    此时更稳的做法是普通 logistic 保留全部样本，再用聚类稳健方差吸收配对内相关：

    ``cov = bread · (Σ_c U_c U_cᵀ) · bread``，``U_c`` 为簇内得分之和。

    口径提醒：这里的 OR 是**边际（总体平均）OR**，不是条件 logistic 的
    条件 OR；两者数值接近但不能互换解释。
    """
    from .logistic import logit_fit

    X = np.asarray(X, float)
    yv = np.asarray(y, float).reshape(-1)
    cl = np.asarray(cluster)
    fit = logit_fit(X, yv)
    beta = np.asarray(fit["beta"], float)
    p = np.clip(fit["p_hat"], 1e-9, 1 - 1e-9)
    w = p * (1 - p)
    bread = np.linalg.pinv((X * w[:, None]).T @ X)
    score = X * (yv - p)[:, None]
    clusters = pd.unique(cl)
    U = np.vstack([score[cl == c].sum(axis=0) for c in clusters])
    cov = bread @ (U.T @ U) @ bread
    K = len(clusters)
    if K > 1:                      # 小样本校正 G/(G−1)
        cov *= K / (K - 1)
    se = np.sqrt(np.maximum(np.diag(cov), 0))
    out = dict(fit)
    out.update({"se": se, "cov": cov, "se_naive": np.asarray(fit["se"], float),
                "robust": True, "n_clusters": K})
    return out


def _cox_info(X: np.ndarray, t: np.ndarray, e: np.ndarray, beta: np.ndarray) -> np.ndarray:
    """Cox 观测信息阵（用于三明治的 bread）。"""
    p = X.shape[1]
    info = np.zeros((p, p))
    for ut in np.unique(t[e == 1]):
        risk = t >= ut
        eta = X[risk] @ beta
        w = np.exp(eta - eta.max())
        sw = w.sum()
        xr = X[risk]
        xbar = (w @ xr) / sw
        xc = xr - xbar
        info -= (xc * w[:, None]).T @ xc / sw
    return info


def cox_frailty_fit(X: np.ndarray, time: np.ndarray, event: np.ndarray,
                    cluster: np.ndarray, max_iter: int = 60,
                    tol: float = 1e-6) -> dict:
    """Gamma 脆弱模型（Klein 1992 EM）。

    第 k 个簇的脆弱项 z_k ~ Gamma(1/θ, θ)（均值 1、方差 θ）。
    E 步用后验期望 ``E[z_k] = (d_k + 1/θ) / (Λ_k + 1/θ)``，
    M 步把 z 当权重拟合加权 Cox，并用 ``θ = (1/K)Σ[(E z − 1)² ……]`` 的矩估计更新。
    θ→0 即普通 Cox；θ>0 说明簇内存在未观测异质性（配对数据常见）。
    """
    X = np.asarray(X, float)
    t = np.asarray(time, float)
    e = np.asarray(event, int)
    cl = np.asarray(cluster)
    clusters = pd.unique(cl)
    K = len(clusters)
    theta = 0.1
    beta = np.zeros(X.shape[1])
    z = np.ones(K)
    for _it in range(max_iter):
        # M 步：按 z 加权的 Cox（权重作用在风险集上：乘以 z_k）
        w_obs = z[np.searchsorted(clusters, cl)]
        beta, ll = _weighted_cox(X, t, e, cl, clusters, w_obs)
        # 累积风险 Λ_k 与事件数 d_k
        lam = np.zeros(K)
        d = np.zeros(K)
        for ut in np.unique(t[e == 1]):
            risk = t >= ut
            eta = X[risk] @ beta
            w = np.exp(eta - eta.max()) * w_obs[risk]
            base = 1.0 / w.sum()
            for ci, c in enumerate(clusters):
                m = (t == ut) & (e == 1) & (cl == c)
                if m.any():
                    d[ci] += m.sum()
                rm = risk & (cl == c)
                if rm.any():
                    lam[ci] += base * w_obs[np.where(rm)[0][0]]
        # E 步：后验期望
        z_new = (d + 1 / theta) / (lam + 1 / theta)
        theta_new = float(np.mean((z_new - 1) ** 2))
        theta_new = max(theta_new, 1e-4)
        if np.max(np.abs(z_new - z)) < tol:
            z, theta = z_new, theta_new
            break
        z, theta = z_new, theta_new
    # 用最终 z 作为权重的观测信息阵（忽略 θ 的估计不确定性，SE 略偏小）
    w_obs = z[np.searchsorted(clusters, cl)]
    info = _weighted_info(X, t, e, w_obs)
    cov = np.linalg.pinv(-info)
    se = np.sqrt(np.maximum(np.diag(cov), 0))
    return {"beta": beta, "se": se, "cov": cov, "loglik": ll, "theta": theta,
            "n": len(t), "events": int(e.sum()), "n_clusters": K, "iter": _it + 1}


def _weighted_info(X: np.ndarray, t: np.ndarray, e: np.ndarray,
                   w_obs: np.ndarray) -> np.ndarray:
    """按观测权重（脆弱项）计算的 Cox 观测信息阵。"""
    p = X.shape[1]
    info = np.zeros((p, p))
    beta = _weighted_cox(X, t, e, None, None, w_obs)[0]
    for ut in np.unique(t[e == 1]):
        risk = t >= ut
        eta = X[risk] @ beta
        w = np.exp(eta - eta.max()) * w_obs[risk]
        sw = w.sum()
        xr = X[risk]
        xbar = (w @ xr) / sw
        xc = xr - xbar
        info -= (xc * w[:, None]).T @ xc / sw
    return info


def _weighted_cox(X, t, e, cl, clusters, w_obs, max_iter: int = 60) -> tuple[np.ndarray, float]:
    """加权 Cox（风险集权重 = 簇脆弱项）。"""
    beta = np.zeros(X.shape[1])
    ll = 0.0
    for _it in range(max_iter):
        g = np.zeros_like(beta)
        H = np.zeros((len(beta), len(beta)))
        ll = 0.0
        for ut in np.unique(t[e == 1]):
            risk = t >= ut
            eta = X[risk] @ beta
            w = np.exp(eta - eta.max()) * w_obs[risk]
            sw = w.sum()
            xr = X[risk]
            em = (t[risk] == ut) & (e[risk] == 1)
            d = int(em.sum())
            ll += float((xr[em] @ beta).sum()) - d * np.log(sw)
            xbar = (w @ xr) / sw
            g += xr[em].sum(axis=0) - d * xbar
            xc = xr - xbar
            H -= (xc * w[:, None]).T @ xc / sw
        try:
            step = np.linalg.solve(H, -g)
        except np.linalg.LinAlgError:
            step = np.linalg.pinv(H) @ (-g)
        beta = beta + step
        if np.max(np.abs(step)) < 1e-7:
            break
    return beta, float(ll)


# ---------------------------------------------------------------------------
# 4) 匹配后回归 / 生存分析
# ---------------------------------------------------------------------------
def _screen_and_fit(
    data: pd.DataFrame,
    y: str,
    candidates: list[str],
    fit_one,
    categorical: list[str] | None,
    p_enter: float | None,
    digits: int,
    unit: str,
    res: Result,
    strata_col: str | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """统一的"单因素 → 多因素"流程；``fit_one(terms)`` 返回 (beta, se, idx, names)。"""
    X_all, names_all, _ = design_matrix(data, candidates, categorical)
    uni_rows, multi_rows = [], []
    uni_p: dict[str, float] = {}
    for t in candidates:
        try:
            beta, se, idx, names = fit_one([t])
            i = idx[0]
            uni_p[t] = float(2 * st.norm.sf(abs(beta[i] / se[i]))) if se[i] > 0 else float("nan")
            uni_rows.append(_row(t, beta[i], se[i], uni_p[t], unit, digits))
        except Exception as exc:
            res.warn(f"{t} 单因素模型失败：{type(exc).__name__}")
            uni_p[t] = float("nan")
    entered = [t for t in candidates
               if p_enter is None or (uni_p.get(t, np.nan) == uni_p.get(t, np.nan)
                                      and uni_p[t] < p_enter)]
    fit_last = None
    if entered:
        beta, se, idx, names = fit_one(entered)
        fit_last = {"beta": beta, "se": se, "idx": idx, "names": names}
        for t in entered:
            i = idx[0] if len(idx) == 1 else idx[candidates.index(t) if False else 0]
            hits = [j for j, nm in enumerate(names) if nm == t or nm.startswith(f"{t}=")]
            if not hits:
                continue
            j = hits[0]
            p = float(2 * st.norm.sf(abs(beta[j] / se[j]))) if se[j] > 0 else float("nan")
            multi_rows.append(_row(t, beta[j], se[j], p, unit, digits))
    uni = pd.DataFrame(uni_rows)
    multi = pd.DataFrame(multi_rows) if multi_rows else pd.DataFrame(columns=uni.columns)
    return uni, multi, (fit_last or {})


def _row(name: str, b: float, se: float, p: float, unit: str, digits: int) -> dict:
    est = b if unit == "β" else float(np.exp(b))
    if not np.isfinite(se) or se <= 0:
        return {"变量": name, f"{unit}(95%CI)": f"{est:.{digits}f} (-)", "P值": "-",
                "est": est, "lo": float("nan"), "hi": float("nan"), "p": float("nan")}
    lo = b - 1.96 * se if unit == "β" else float(np.exp(b - 1.96 * se))
    hi = b + 1.96 * se if unit == "β" else float(np.exp(b + 1.96 * se))
    return {"变量": name, f"{unit}(95%CI)": f"{est:.{digits}f} ({lo:.{digits}f}–{hi:.{digits}f})",
            "P值": fmt_p(p) + p_stars(p), "est": est, "lo": lo, "hi": hi, "p": p}


def psm_regression(
    matched: pd.DataFrame,
    y: str,
    xs: list[str],
    kind: str = "linear",
    run: RunContext | None = None,
    categorical: list[str] | None = None,
    pair: str | None = "_pair",
    p_enter: float | None = 0.1,
    digits: int = 3,
    plot: bool = True,
    export: str | tuple[str, ...] | None = None,
) -> Result:
    """PSM 后回归分析（界面「PSM后回归分析」）。

    ``kind``
        ``linear``（连续结局，β）/ ``logistic``（常规 logistic，OR）/
        ``clogit``（**条件 logistic**，1:1 配对的标准做法，OR）。

    条件 logistic 必须给 ``pair``（匹配对编号列，``psm_analysis`` 输出的
    ``matched_data`` 里已有 ``_pair``）。
    """
    if kind not in _MODELS_REG:
        raise ValueError(f"kind 只能是 {list(_MODELS_REG)}")
    require_columns(matched, [y, *xs], "PSM 后回归")
    data = matched[[c for c in dict.fromkeys([y, *xs] + ([pair] if kind == "clogit"
                                                          and pair else []))]].dropna().copy()
    res = Result.create(f"PSM 后回归（{_MODELS_REG[kind]}）", run,
                        n=int(len(data)), kind=kind, n_candidates=len(xs))

    if kind == "linear":
        from .uni import uni_multivar

        return uni_multivar(data, y, xs, run=run, family="linear", p_enter=p_enter,
                            categorical=categorical, digits=digits, plot=plot,
                            export=export, r_code=False, name="PSM 后回归（线性回归）")

    if kind == "logistic":
        from .uni import uni_multivar

        return uni_multivar(data, y, xs, run=run, family="logistic", p_enter=p_enter,
                            categorical=categorical, digits=digits, plot=plot,
                            export=export, r_code=False, name="PSM 后回归（常规 logistic）")

    # ---- 条件 logistic ----
    if not pair or pair not in data.columns:
        raise ValueError("条件 logistic 需要匹配对编号列（psm_analysis 输出中的 _pair）")
    yv = coerce_binary(data[y], y).astype(int).to_numpy()
    strata = data[pair].to_numpy()

    def fit_one(terms: list[str]):
        X, names, _ = design_matrix(data, terms, categorical)
        fit = cond_logit_fit(X[:, 1:], yv, strata)
        return np.asarray(fit["beta"]), np.asarray(fit["se"]), \
            list(range(len(fit["beta"]))), names[1:]

    uni, multi, last = _screen_and_fit(data, y, xs, fit_one, categorical, p_enter,
                                       digits, "OR", res, strata_col=pair)
    res.add_table("uni_single", uni[["变量", "OR(95%CI)", "P值"]])
    res.add_table("uni_multivar", uni)
    res.add_table("multi_only", multi[["变量", "OR(95%CI)", "P值"]] if not multi.empty else multi)
    if fit_one is not None and not multi.empty:
        res.add_text(
            f"条件 logistic 使用 {int(data[pair].nunique())} 个匹配层；"
            "配对变量（性别、中心等）在层内被条件掉，不会出现在模型里。"
        )
    fit_info = cond_logit_fit(
        design_matrix(data, xs, categorical)[0][:, 1:], yv, strata)
    n_pairs = int(data[pair].nunique())
    used = int(fit_info["n_strata"])
    skipped = int(fit_info["skipped"])
    res.add_metric("n_strata", used)
    res.add_metric("n_strata_skipped", skipped)
    res.add_text(
        f"共 {n_pairs} 个匹配层，其中 {used} 层可用、{skipped} 层因层内事件数不为 1 被跳过。"
        "条件 logistic 只利用「层内结局不一致」的对，两层结局相同的对不提供任何信息。"
    )
    if skipped:
        pct = skipped / max(n_pairs, 1)
        if pct >= 0.3:
            res.warn(
                f"{skipped}/{n_pairs}（{pct:.0%}）的配对层被跳过，条件 logistic 仅基于 "
                f"{used} 对，OR 的 95%CI 会明显偏宽。结局罕见时这是常态，"
                "建议改用常规 logistic + 聚类稳健方差（见 alt_logit_cluster 表）"
            )
        else:
            res.add_text(
                f"被跳过的 {skipped} 层（{pct:.0%}）不影响主结论，但样本利用率下降，"
                "可参考 alt_logit_cluster 表的稳健方差结果作敏感性分析。"
            )
        # 备用口径：常规 logistic 保留全部样本 + 按对聚类
        try:
            Xc, names_c, _ = design_matrix(data, xs, categorical)
            rob = logit_cluster_robust(Xc[:, 1:], yv, strata)
            alt = []
            for i, nmv in enumerate(names_c[1:]):
                b = float(rob["beta"][i])
                s_ = float(rob["se"][i])
                alt.append({
                    "变量": nmv,
                    "OR": round(float(np.exp(b)), digits),
                    "OR 95%CI": (f"{np.exp(b - 1.96 * s_):.{digits}f}–"
                                 f"{np.exp(b + 1.96 * s_):.{digits}f}"),
                    "稳健 SE(logOR)": round(s_, digits),
                    "普通 SE(logOR)": round(float(rob["se_naive"][i]), digits),
                    "P值": fmt_p(float(2 * st.norm.sf(abs(b / max(s_, 1e-12))))),
                })
            res.add_table("alt_logit_cluster", pd.DataFrame(alt))
            res.add_metric("alt_clusters", int(rob["n_clusters"]))
            res.add_text(
                "alt_logit_cluster：常规 logistic + 按匹配对聚类稳健方差，"
                f"用全部 {int(len(data))} 例、{int(rob['n_clusters'])} 个簇。"
                "OR 为边际 OR（与条件 OR 数值接近，但解释口径不同），"
                "稳健 SE 通常比普通 logistic 的 SE 大。"
            )
        except Exception as exc:      # pragma: no cover
            res.warn(f"备选（聚类稳健 logistic）拟合失败：{type(exc).__name__}")
    if fit_info.get("separated"):
        res.warn("存在完全分离（SE 估不出），条件 logistic 的 OR 不可解释")
    if plot and not uni.empty:
        _forest(uni, multi, "OR", res, digits)
    _export_tables(res, export, ["uni_multivar", "multi_only"])
    res.save()
    return res


def psm_survival(
    matched: pd.DataFrame,
    time: str,
    event: str,
    xs: list[str],
    kind: str = "cox",
    run: RunContext | None = None,
    categorical: list[str] | None = None,
    pair: str | None = "_pair",
    p_enter: float | None = 0.1,
    digits: int = 3,
    plot: bool = True,
    export: str | tuple[str, ...] | None = None,
) -> Result:
    """PSM 后生存分析（界面「PSM后生存分析」）。

    ``kind``
        ``cox``（常规）/ ``strata``（按匹配对分层）/ ``robust``（按匹配对聚类稳健）/
        ``frailty``（Gamma 脆弱模型）。后三种都必须给 ``pair``。
    """
    if kind not in _MODELS_SURV:
        raise ValueError(f"kind 只能是 {list(_MODELS_SURV)}")
    need = [c for c in dict.fromkeys([time, event, *xs] + ([pair] if pair else [])) if c]
    require_columns(matched, need, "PSM 后生存分析")
    data = matched[need].dropna().copy()
    data[event] = coerce_binary(data[event], event).astype(int)
    data[time] = pd.to_numeric(data[time], errors="coerce")
    data = data[np.isfinite(data[time])]
    tv = data[time].to_numpy(dtype=float)
    ev = data[event].to_numpy(dtype=int)
    cl = data[pair].to_numpy() if pair and pair in data.columns else None
    if kind != "cox" and cl is None:
        raise ValueError(f"{_MODELS_SURV[kind]} 需要匹配对编号列")

    res = Result.create(f"PSM 后生存分析（{_MODELS_SURV[kind]}）", run,
                        n=int(len(data)), events=int(ev.sum()), kind=kind)

    def fit_one(terms: list[str]):
        X, names, _ = design_matrix(data, terms, categorical)
        Xc = X[:, 1:]
        if kind == "cox":
            fit = cox_fit(Xc, tv, ev)
        elif kind == "strata":
            fit = cox_strata_fit(Xc, tv, ev, cl)
        elif kind == "robust":
            fit = cox_cluster_robust(Xc, tv, ev, cl)
        else:
            fit = cox_frailty_fit(Xc, tv, ev, cl)
        return np.asarray(fit["beta"]), np.asarray(fit["se"]), \
            list(range(len(fit["beta"]))), names[1:]

    uni, multi, _ = _screen_and_fit(data, time, xs, fit_one, categorical, p_enter,
                                    digits, "HR", res, strata_col=pair)
    res.add_table("uni_single", uni[["变量", "HR(95%CI)", "P值"]])
    res.add_table("uni_multivar", uni)
    res.add_table("multi_only",
                  multi[["变量", "HR(95%CI)", "P值"]] if not multi.empty else multi)

    if kind == "strata":
        res.add_text(f"分层 Cox：按 {int(data[pair].nunique())} 个匹配对分层，各对基线风险独立。")
    elif kind == "robust":
        res.add_text("稳健 Cox：系数同普通 Cox，方差按匹配对聚类（三明治），"
                     "SE 通常比普通 Cox 大——普通 Cox 会低估配对数据的标准误。")
    elif kind == "frailty":
        try:
            X, names, _ = design_matrix(data, xs, categorical)
            Xc = X[:, 1:]
            f = cox_frailty_fit(Xc, tv, ev, cl)
            plain = cox_fit(Xc, tv, ev)
            rob = cox_cluster_robust(Xc, tv, ev, cl)
            res.add_metric("frailty_theta", round(float(f["theta"]), 4))
            res.add_text(
                f"Gamma 脆弱模型：方差参数 θ={f['theta']:.3f}"
                "（θ→0 退化为普通 Cox；θ 明显>0 说明对间存在未观测异质性）。"
            )
            cmp_rows = []
            for nm_model, fm in (("普通 Cox", plain), ("聚类稳健 Cox", rob),
                                 ("Gamma 脆弱模型", f)):
                for i, nmv in enumerate(names[1:]):
                    b = float(fm["beta"][i])
                    s_ = float(fm["se"][i])
                    cmp_rows.append({
                        "变量": nmv, "模型": nm_model,
                        "HR": round(float(np.exp(b)), digits),
                        "HR 95%CI": (f"{np.exp(b - 1.96 * s_):.{digits}f}–"
                                     f"{np.exp(b + 1.96 * s_):.{digits}f}"),
                        "SE(logHR)": round(s_, digits),
                        "P值": fmt_p(float(2 * st.norm.sf(abs(b / max(s_, 1e-12))))),
                    })
            res.add_table("frailty_vs_cox", pd.DataFrame(cmp_rows))
            res.add_text(
                "frailty_vs_cox 把三种模型并排放：普通 Cox 忽略配对（SE 最小、常被低估），"
                "聚类稳健 Cox 用三明治方差吸收配对相关，脆弱模型另外估计 θ。"
            )
            res.warn(
                "脆弱模型的 θ 由 EM 的矩估计更新，β 的 SE 是在 θ 取点估计时算的，"
                "未把 θ 的抽样不确定性传播进去，SE 会略偏小；正式投稿请用 R "
                "coxph(..., frailty()) 复核（已写出 frailty_check.R）"
            )
            try:
                csvp = res.run.path("frailty_check.csv")
                data.to_csv(csvp, index=False, encoding="utf-8-sig")
                form = " + ".join(f"`{v}`" for v in xs)
                r_txt = (
                    "# Gamma 脆弱模型复核（R survival）\n"
                    'library(survival)\n'
                    f'd <- read.csv("{csvp.as_posix()}", fileEncoding = "UTF-8-BOM")\n'
                    f'fit <- coxph(Surv(`{time}`, `{event}`) ~ {form} + '
                    f'frailty(`{pair}`, distribution = "gamma"), data = d)\n'
                    "summary(fit)\n"
                )
                rp = res.run.path("frailty_check.R")
                rp.write_text(r_txt, encoding="utf-8")
                res.add_text(f"R 复核脚本：{rp.name}（配套数据 frailty_check.csv），"
                             "两者的 HR 应接近，重点看 SE 与 θ 的差异。")
            except Exception as exc:   # pragma: no cover
                res.warn(f"R 复核脚本写出失败：{type(exc).__name__}")
        except Exception as exc:      # pragma: no cover
            res.warn(f"脆弱模型方差参数估计失败：{type(exc).__name__}")
    res.add_metric("n_strata", int(data[pair].nunique()) if pair and pair in data.columns else 0)

    if plot and not uni.empty:
        _forest(uni, multi, "HR", res, digits)
    _export_tables(res, export, ["uni_multivar", "multi_only"])
    res.save()
    return res


def _forest(uni: pd.DataFrame, multi: pd.DataFrame, unit: str, res: Result,
            digits: int) -> None:
    from .forest import forest_plot

    rows = [{"label": f"{r['变量']}（未校正）", "est": r["est"], "lo": r["lo"],
             "hi": r["hi"], "p": r["p"]} for _, r in uni.iterrows()]
    if not multi.empty:
        rows += [{"label": f"{r['变量']}（校正）", "est": r["est"], "lo": r["lo"],
                  "hi": r["hi"], "p": r["p"]} for _, r in multi.iterrows()]
    forest_plot(rows, unit=unit, title=f"PSM 后{unit}森林图",
                label="forest_psm", res=res, digits=digits)


def _export(res: Result, export, matched_path) -> None:
    exports = parse_exports(export)
    if not exports:
        return
    from ._docx_table import write_docx_table
    from ._xlsx_table import write_xlsx_table

    files: list[str] = []
    for key in ("merged_table", "balance", "table1_before", "table1_after"):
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
                                              title=f"表 {key}")))
    files.append(str(matched_path))
    res.add_metric("files", files)


def _export_tables(res: Result, export, keys: list[str]) -> None:
    exports = parse_exports(export)
    if not exports:
        return
    from ._docx_table import write_docx_table
    from ._xlsx_table import write_xlsx_table

    files: list[str] = []
    for key in keys:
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
                                              title="表 PSM 后分析")))
    if files:
        res.add_metric("files", files)


def psm_km(
    df: pd.DataFrame,
    time: str,
    event: str,
    treat: str,
    covariates: list[str],
    run: RunContext | None = None,
    dataset: str = "both",
    caliper: float = 0.2,
    ratio: int = 1,
    seed: int = 42,
    median_method: str = "log",
    plot: bool = True,
    dpi: int = 300,
    fmt: str = "png",
) -> Result:
    """PSM 前后生存曲线（界面「PSM后生存曲线」，数据集选 PSM前 / PSM后）。

    ``dataset``：``before`` / ``after`` / ``both``。选 ``both`` 时画两幅并排，
    并给出两种数据集的中位生存时间——这是审稿人最想看的"匹配前后结论是否一致"。
    """
    from .km import curve_with_ci, median_with_ci
    from .survival import logrank

    if dataset not in {"before", "after", "both"}:
        raise ValueError("dataset 只能是 before / after / both")
    require_columns(df, [time, event, treat, *covariates], "PSM 后生存曲线")
    out = match_ps(df, treat, covariates, caliper=caliper, ratio=ratio, seed=seed)
    frames = []
    if dataset in {"before", "both"}:
        frames.append(("PSM前", out["data"]))
    if dataset in {"after", "both"}:
        frames.append(("PSM后", out["matched"]))

    res = Result.create("PSM 前后生存曲线", run, n_before=int(len(out["data"])),
                        n_matched=int(len(out["matched"])), dataset=dataset,
                        median_method=median_method)

    # 匹配前后均衡性：PSM 论文必报 SMD，只给"匹配了多少例"审稿人不认；
    # 而且匹配后若仍有 SMD≥0.1 的变量，后面的 KM 差异就不能说是"处理效应"
    try:
        b = _smd_table(out["data"], treat, covariates).rename(columns={"SMD": "SMD_匹配前"})
        a = _smd_table(out["matched"], treat, covariates).rename(columns={"SMD": "SMD_匹配后"})
        balance = b.merge(a, on=["变量", "类型"], how="left")
        balance["改善"] = balance.apply(
            lambda r: "-" if pd.isna(r["SMD_匹配前"]) or pd.isna(r["SMD_匹配后"])
            else f"{float(r['SMD_匹配前']) - float(r['SMD_匹配后']):+.3f}", axis=1)
        balance["均衡(SMD<0.1)"] = balance["SMD_匹配后"].apply(
            lambda v: "是" if pd.notna(v) and float(v) < 0.1 else "否")
        res.add_table("balance", balance)
        res.add_metric("max_smd_before", round(float(balance["SMD_匹配前"].max()), 4))
        res.add_metric("max_smd_after", round(float(balance["SMD_匹配后"].max()), 4))
        bad = balance.loc[balance["均衡(SMD<0.1)"] == "否", "变量"].astype(str).tolist()
        if bad:
            res.warn(f"匹配后仍有变量 SMD≥0.1：{bad}（可放宽卡钳、增补协变量或改用 IPTW）")
        else:
            res.add_text("匹配后全部协变量 SMD<0.1，基线可比，KM 差异可解释为处理效应。")
    except Exception as exc:                       # noqa: BLE001
        res.warn(f"均衡性（SMD）未计算：{type(exc).__name__}")
    med_rows = []
    curves = {}
    pmap: dict[str, float] = {}
    for label, d in frames:
        d = d.copy()
        d[event] = coerce_binary(d[event], event).astype(int)
        d[time] = pd.to_numeric(d[time], errors="coerce")
        d = d.dropna(subset=[time, event, treat])
        t = d[time].to_numpy(dtype=float)
        e = d[event].to_numpy(dtype=int)
        g = d[treat].astype("string").to_numpy()
        chi2, p, dof = logrank(t, e, g)
        pmap[label] = float(p)
        res.add_metric(f"logrank_p_{'before' if label == 'PSM前' else 'after'}", fmt_p(p))
        for lv in pd.unique(g):
            m = g == lv
            cur = curve_with_ci(t[m], e[m], median_method)
            curves[(label, lv)] = cur
            med, lo, hi = median_with_ci(cur)
            med_rows.append({
                "数据集": label, "组别": "处理" if str(lv) in {"1", "1.0", "True"} else "对照",
                "n": int(m.sum()), "事件数": int(e[m].sum()),
                "中位生存时间": "未达到" if med != med else round(med, 2),
                "95%CI": "-" if lo != lo or hi != hi else f"{lo:.2f}–{hi:.2f}",
                "Log-rank P": fmt_p(p) + p_stars(p),
            })
    res.add_table("median_survival", pd.DataFrame(med_rows))

    if plot:
        plt = style()
        n_panel = len(frames)
        fig, axes = plt.subplots(1, n_panel, figsize=(5.4 * n_panel, 4.4), squeeze=False)
        for ax, (label, dd) in zip(axes[0], frames, strict=False):
            dd = dd.copy()
            dd[treat] = dd[treat].astype("string")
            for lv in sorted(pd.unique(dd[treat])):
                cur = curves.get((label, lv))
                if cur is None:
                    continue
                # 颜色按"处理/对照"固定，不按出现顺序——否则两幅图的图例会互换
                is_treat = str(lv) in {"1", "1.0", "True"}
                col = "#eb2f96" if is_treat else "#2f54eb"
                name = "处理组" if is_treat else "对照组"
                ax.step(cur["time"], cur["surv"], where="post", color=col, lw=1.8,
                        label=f"{name}（n={int((dd[treat] == lv).sum())}）")
                ax.fill_between(cur["time"], cur["ci_low"], cur["ci_high"], step="post",
                                color=col, alpha=0.14, lw=0)
            ax.set_ylim(0, 1.02)
            # P 值写进子图标题：图内任意角落都会被曲线压住，标题位置最稳且是期刊惯例
            pv = pmap.get(label, float("nan"))
            if pv == pv:
                ptxt = fmt_p(pv)
                ptxt = f"P{ptxt}" if ptxt[:1] in "<>" else f"P={ptxt}"
                ax.set_title(f"{label}（Log-rank {ptxt}）")
            else:
                ax.set_title(label)
            ax.set_xlabel(f"时间（{time}）")
            ax.set_ylabel("生存概率")
            ax.grid(ls=":", color="#ededed")
            ax.set_axisbelow(True)
            ax.legend(frameon=False, fontsize=9, loc="upper right")
        fig.suptitle("PSM 前后 Kaplan-Meier 曲线")
        fig.tight_layout()
        key = "km_psm" if fmt == "png" else f"km_psm.{fmt}"
        res.add_figure(fig, key, dpi=dpi)
        plt.close(fig)

    res.add_text("PSM 前后的 KM 曲线应给读者看两条：匹配前可能有差异、匹配后若差异消失，"
                 "说明原差异部分来自基线不可比；若仍存在，则效应更可信。")
    res.save()
    return res
