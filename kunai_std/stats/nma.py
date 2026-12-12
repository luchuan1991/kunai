"""网状 Meta 分析（频率学派）：GLS 估计、一致性检验、节点拆分、SUCRA。

为什么单独一块
--------------
成对 Meta 只回答"A 比 B"，网状 Meta 要回答"在 A/B/C/D 里谁最好"，多出来的三件事
成对方法给不了：

1. **间接比较**：没有 A vs C 的原始研究时，用 A vs B 与 B vs C 推出来；
2. **一致性检验**：直接证据与间接证据是否打架。打架时合并出的排序不可信；
3. **排序概率**：SUCRA 把"谁最可能最好"量化，但必须与一致性结论一起看。

模型
----
以某一处理为参考（``reference``），其余处理相对它的效应记为 ``d_k``（log 尺度）。
每个研究的对比写成 ``y_i = B_i θ + ε_i``，``V_i`` 已知，用广义最小二乘::

    θ̂ = (Bᵀ V⁻¹ B)⁻¹ Bᵀ V⁻¹ y

多臂研究里各对比共享同一个对照臂，彼此相关。本模块按常用的复合对称近似
（对角为各对比方差，非对角取 ``var/2``）构造块对角 ``V``；忽略这一点会把
置信区间算窄，排序的确定性被高估。

两种一致性检验
--------------
* **设计分解**（design-by-treatment，Jackson 2014）：把研究按"涉及的处理组合"
  分成若干设计，检验"各设计自己的估计"与"全局一致性估计"的偏离。
  这是目前网状 Meta 报告里最常被要求的一项。
* **节点拆分**（node-splitting，Dias 2010）：对每个有直接证据的比较，
  分别用直接证据、间接证据估计，做 z 检验。它告诉你**哪一条边**不一致，
  设计分解只告诉你"整体是否不一致"。两者互补，都报。

读结论的顺序
------------
1. 先看设计分解的 P：<0.05 说明网络整体不一致，此时排序只能作探索；
2. 再看节点拆分：定位到具体比较，讨论其临床异质性（人群、剂量、对照选择）；
3. 最后看 SUCRA，并写清"基于当前网络与一致性假设"。

不要只报 SUCRA。审稿人问的第一句通常是"一致性检验做了吗"。
"""
from __future__ import annotations

import itertools

import numpy as np
import pandas as pd
from scipy import stats as st

from ..core.config import RunContext
from ..core.io import fmt_p, p_stars, style
from ..core.result import Result
from ..core.validate import require_columns
from .meta import RATIO_MEASURES, _se_from_ci

__all__ = ["network_meta", "nma_from_arms"]


def nma_from_arms(
    df: pd.DataFrame,
    study: str = "study",
    treat: str = "treat",
    n: str = "n",
    events: str = "events",
    measure: str = "OR",
    cc: float = 0.5,
) -> pd.DataFrame:
    """把"每行一个臂"的二分类数据转成对比格式（logOR/logRR + SE）。

    零事件臂按 ``cc`` 做连续性校正（默认 0.5），这是 RevMan 的老做法；
    事件极罕见时更好的选择是 Peto OR 或 Mantel-Haenszel，本函数只做转换。
    """
    require_columns(df, [study, treat, n, events], "网状 Meta")
    d = df.copy()
    for c in (n, events):
        d[c] = pd.to_numeric(d[c], errors="coerce")
    d = d.dropna(subset=[n, events])
    rows = []
    for s, g in d.groupby(study, sort=False):
        g = g.reset_index(drop=True)
        if len(g) < 2:
            continue
        base = g.iloc[0]
        for i in range(1, len(g)):
            cur = g.iloc[i]
            a1, n1 = float(base[events]), float(base[n])
            a2, n2 = float(cur[events]), float(cur[n])
            if min(a1, a2) == 0 or min(n1 - a1, n2 - a2) == 0:
                a1, a2 = a1 + cc, a2 + cc
                n1, n2 = n1 + 2 * cc, n2 + 2 * cc
            if measure.upper() in ("OR", "RR"):
                if measure.upper() == "OR":
                    est = np.log((a1 / (n1 - a1)) / (a2 / (n2 - a2)))
                    var = 1 / a1 + 1 / (n1 - a1) + 1 / a2 + 1 / (n2 - a2)
                else:
                    est = np.log((a1 / n1) / (a2 / n2))
                    var = 1 / a1 - 1 / n1 + 1 / a2 - 1 / n2
            else:
                raise ValueError("nma_from_arms 只支持 OR / RR")
            rows.append({"study": s, "treat1": str(base[treat]), "treat2": str(cur[treat]),
                         "effect": float(est), "se": float(np.sqrt(var))})
    return pd.DataFrame(rows)


def _prepare(
    df: pd.DataFrame, study: str, treat1: str, treat2: str,
    effect: str, se: str, ci_low: str | None, ci_high: str | None,
    measure: str,
) -> tuple[pd.DataFrame, bool]:
    require_columns(df, [study, treat1, treat2], "网状 Meta")
    log_scale = measure.upper() in RATIO_MEASURES
    d = df.copy()
    if se in d.columns and pd.to_numeric(d[se], errors="coerce").notna().all():
        d["_se"] = pd.to_numeric(d[se], errors="coerce")
    elif ci_low and ci_high and {ci_low, ci_high} <= set(d.columns):
        d["_se"] = [
            _se_from_ci(float(lo), float(hi), log_scale)
            for lo, hi in zip(d[ci_low], d[ci_high], strict=False)
        ]
    else:
        raise ValueError(f"需要 {se} 列，或 {ci_low}/{ci_high} 两列")
    y = pd.to_numeric(d[effect], errors="coerce")
    d["_y"] = np.log(y) if log_scale else y
    d = d[np.isfinite(d["_y"]) & np.isfinite(d["_se"]) & (d["_se"] > 0)].copy()
    # 下游 _build/_tau2 里按字面量 "study" 分组；不在这里归一化列名，
    # 用户的研究列只要不叫 study 就 KeyError（网页上必然踩到）
    d["study"] = d[study].astype("string")
    d["treat1"] = d[treat1].astype("string")
    d["treat2"] = d[treat2].astype("string")
    d = d[d["treat1"] != d["treat2"]]
    if d.empty:
        raise ValueError("没有有效对比（检查 treat1/treat2 是否相同、效应与 SE 是否缺失）")
    return d, log_scale


def _build(
    d: pd.DataFrame, ref: str, treats: list[str]
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """构建设计矩阵 B（对比 × (T-1)）、效应向量 y、块对角方差 V。"""
    others = [t for t in treats if t != ref]
    idx = {t: i for i, t in enumerate(others)}   # 重新编号，保证 0..T-2 连续
    rows, y = [], []
    for _, r in d.iterrows():
        v = np.zeros(len(others))
        a, b = str(r["treat1"]), str(r["treat2"])
        if a != ref:
            v[idx[a]] -= 1.0
        if b != ref:
            v[idx[b]] += 1.0
        # 统一方向：效应方向按 treat2 相对 treat1，若缺一列则跳过
        rows.append(v)
        y.append(float(r["_y"]))
    B = np.vstack(rows) if rows else np.zeros((0, len(others)))
    y = np.asarray(y, float)

    # 块对角 V：同一研究的多个对比共享对照臂，非对角取两方差均值的 1/2
    n = len(d)
    V = np.zeros((n, n))
    pos = {i: k for k, i in enumerate(d.index)}
    for _, g in d.groupby("study", sort=False):
        ii = [pos[i] for i in g.index]
        vs = d.loc[g.index, "_se"].to_numpy(float) ** 2
        for a_i, i in enumerate(ii):
            V[i, i] = vs[a_i]
            for b_i, j in enumerate(ii):
                if a_i != b_i:
                    V[i, j] = 0.5 * np.sqrt(vs[a_i] * vs[b_i])
    return B, y, V


def _gls(B: np.ndarray, y: np.ndarray, V: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    W = np.linalg.pinv(V)
    A = B.T @ W @ B
    theta = np.linalg.pinv(A) @ (B.T @ W @ y)
    cov = np.linalg.pinv(A)
    return theta, cov


def _tau2(B: np.ndarray, y: np.ndarray, V: np.ndarray, p: int) -> float:
    """DerSimonian–Laird 型 τ²（对比层面，作为多元随机效应的近似）。"""
    theta, _ = _gls(B, y, V)
    resid = y - B @ theta
    w = 1.0 / np.diag(V)
    Q = float(np.sum(w * resid ** 2))
    df = max(len(y) - p, 1)
    c = float(np.sum(w) - np.sum(w ** 2 * np.diag(V)) / np.sum(w))
    return max(0.0, (Q - df) / c) if c > 0 else 0.0


def _design_split(d: pd.DataFrame, B: np.ndarray, y: np.ndarray, V: np.ndarray,
                  treats: list[str], ref: str) -> tuple[float, int, int]:
    """设计分解一致性检验，返回 (Q_inc, df, 设计数)。

    设计 = 一项研究里出现的处理组合（如 "A + B" 与 "A + B + C" 是两种设计）。
    对每种设计单独估计其内部相对效应，再与全局一致性估计比较；
    自由度 = 各设计内可估参数之和 − 全局参数个数。
    """
    key = {}
    for s_, g in d.groupby("study", sort=False):
        key[s_] = " + ".join(sorted(set(g["treat1"].astype(str)) | set(g["treat2"].astype(str))))
    dsn_of = pd.Series(key)
    designs = sorted(set(key.values()))
    p_tot = len(treats) - 1

    theta_g, cov_g = _gls(B, y, V)
    pos = {ix: k for k, ix in enumerate(d.index)}
    Q = 0.0
    p_sum = 0
    for dsn in designs:
        studies = [k_ for k_, v_ in key.items() if v_ == dsn]
        rows = [pos[ix] for ix in d.index if d.loc[ix, "study"] in studies and ix in pos]
        if not rows:
            continue
        tt = set()
        for ix in d.index:
            if d.loc[ix, "study"] in studies:
                tt |= {str(d.loc[ix, "treat1"]), str(d.loc[ix, "treat2"])}
        p_d = max(len(tt) - 1, 0)
        p_sum += p_d
        if p_d == 0:
            continue
        Bs, ys = B[rows], y[rows]
        Vs = V[np.ix_(rows, rows)]
        try:
            th_d, cov_d = _gls(Bs, ys, Vs)
        except np.linalg.LinAlgError:
            continue
        # 比的是「拟合值」而不是参数：设计内参数个数可能少于全局参数，
        # 直接拿 θ_d 减 θ_g 会因长度不同而无意义。
        yhat_d = Bs @ th_d
        yhat_g = Bs @ theta_g
        diff = yhat_d - yhat_g
        # 设计内估计与全局估计相关（全局用到了该设计的数据），差值的方差要扣掉这部分
        Vd = Bs @ (cov_d - cov_g) @ Bs.T
        Vd = (Vd + Vd.T) / 2
        try:
            q = float(diff @ np.linalg.pinv(Vd) @ diff)
        except Exception:
            continue
        if np.isfinite(q) and q > 0:
            Q += q
    df_tot = max(int(p_sum - p_tot), 0)
    return Q, df_tot, len(designs)


def network_meta(
    df: pd.DataFrame,
    study: str = "study",
    treat1: str = "treat1",
    treat2: str = "treat2",
    effect: str = "effect",
    se: str = "se",
    ci_low: str | None = None,
    ci_high: str | None = None,
    measure: str = "OR",
    reference: str | None = None,
    model: str = "random",
    node_split: bool = True,
    plot: bool = True,
    seed: int = 42,
    run: RunContext | None = None,
) -> Result:
    """网状 Meta 分析（频率学派 GLS）。

    参数
    ----
    ``treat1`` / ``treat2``
        对比的两端（``treat2`` 相对 ``treat1``）。方向要与 ``effect`` 的符号一致。
    ``measure``
        ``OR``/``RR``/``HR``（对数尺度）或 ``MD``/``SMD``（原尺度）。
    ``reference``
        参考处理，缺省取出现研究数最多的那个，它的效应固定为 0。
    ``model``
        ``fixed`` 或 ``random``（默认；τ² 用 DL 型估计）。
    ``node_split``
        是否做节点拆分（处理数多、比较多时计算量大，可关掉）。

    输出
    ----
    ``network``：处理、涉及研究数、样本对比数；
    ``league``：所有处理的相对效应（行 vs 列，含 95%CI）；
    ``consistency_design``：设计分解的 Q 与 P；
    ``node_split``：逐比较的直接/间接估计与差异检验；
    ``sucra``：排序概率与 SUCRA；
    ``network_plot`` / ``forest_vs_ref``：网络图与相对参考的森林图。
    """
    measure = measure.upper()
    if measure not in RATIO_MEASURES | {"MD", "SMD", "RD"}:
        raise ValueError(f"measure 只支持 {sorted(RATIO_MEASURES | {'MD', 'SMD', 'RD'})}")
    d, log_scale = _prepare(df, study, treat1, treat2, effect, se, ci_low, ci_high, measure)
    counts = pd.concat([d["treat1"], d["treat2"]]).value_counts()
    treats = sorted(counts.index.tolist())
    if len(treats) < 3:
        raise ValueError(f"只有 {len(treats)} 个处理，网状 Meta 至少需要 3 个；两两比较请用 meta_analysis")
    ref = reference or str(counts.index[0])
    if ref not in treats:
        raise ValueError(f"参考处理 {ref} 不在网络里：{treats}")
    if len(d) < len(treats):
        raise ValueError(f"有效对比仅 {len(d)} 条，少于处理数 {len(treats)}，网络不连通")

    B, y, V = _build(d, ref, treats)
    p = len(treats) - 1
    tau2 = _tau2(B, y, V, p) if model == "random" else 0.0
    Vr = V + tau2 * np.eye(len(V))
    theta, cov = _gls(B, y, Vr)
    se = np.sqrt(np.maximum(np.diag(cov), 0))

    res = Result.create(
        "网状 Meta 分析", run, n_studies=int(d["study"].nunique()), n_comparisons=int(len(d)),
        n_treatments=len(treats), reference=ref, measure=measure, model=model,
        tau2=round(float(tau2), 4),
    )

    net = []
    for t in treats:
        m = (d["treat1"] == t) | (d["treat2"] == t)
        net.append({"处理": t, "涉及研究数": int(d.loc[m, "study"].nunique()),
                    "对比数": int(m.sum())})
    res.add_table("network", pd.DataFrame(net))

    # ---- 联赛表 ----
    eff = {ref: 0.0}
    for j, t in enumerate([u for u in treats if u != ref]):
        eff[t] = float(theta[j])
    cov_full = np.zeros((len(treats), len(treats)))
    order = [ref] + [u for u in treats if u != ref]
    for a in range(len(order)):
        for b in range(len(order)):
            if a and b:                 # 与参考处理相关的协方差恒为 0
                cov_full[a, b] = cov[a - 1, b - 1]
    league_rows = []
    for a, ta in enumerate(order):
        row = {"处理": ta}
        for b, tb in enumerate(order):
            if a == b:
                row[tb] = "—"
                continue
            diff = eff[ta] - eff[tb]
            v = cov_full[a, a] + cov_full[b, b] - 2 * cov_full[a, b]
            s = np.sqrt(max(v, 0))
            if log_scale:
                row[tb] = f"{np.exp(diff):.2f} ({np.exp(diff - 1.96 * s):.2f}–{np.exp(diff + 1.96 * s):.2f})"
            else:
                row[tb] = f"{diff:.2f} ({diff - 1.96 * s:.2f}–{diff + 1.96 * s:.2f})"
        league_rows.append(row)
    league = pd.DataFrame(league_rows)
    res.add_table("league", league)

    # ---- 设计分解一致性 ----
    Q, df_q, n_design = _design_split(d, B, y, Vr, treats, ref)
    p_q = float(st.chi2.sf(Q, df_q)) if df_q > 0 else float("nan")
    res.add_table("consistency_design", pd.DataFrame([{
        "检验": "设计分解（design-by-treatment）", "设计数": n_design,
        "Q": round(Q, 3), "df": df_q,
        "P值": fmt_p(p_q) + p_stars(p_q) if np.isfinite(p_q) else "-",
        "结论": "存在不一致" if np.isfinite(p_q) and p_q < 0.05 else "未见不一致",
    }]))
    res.add_metric("design_q", round(Q, 3))
    res.add_metric("design_p", round(p_q, 4) if np.isfinite(p_q) else "-")

    # ---- 节点拆分 ----
    if node_split:
        rows = []
        pairs = sorted({tuple(sorted((str(r["treat1"]), str(r["treat2"])))) for _, r in d.iterrows()})
        for a, b in pairs:
            only = d[((d["treat1"] == a) & (d["treat2"] == b)) |
                     ((d["treat1"] == b) & (d["treat2"] == a))]
            rest = d.drop(index=only.index)
            if only.empty or rest.empty:
                continue
            try:
                Bd, yd, Vd = _build(only, a, [a, b])
                th_d, cv_d = _gls(Bd, yd, Vd + tau2 * np.eye(len(Vd)))
                dir_est, dir_se = float(th_d[0]), float(np.sqrt(cv_d[0, 0]))
            except Exception:
                continue
            sub_treats = sorted(set(rest["treat1"]) | set(rest["treat2"]))
            if not {a, b}.issubset(set(sub_treats)):
                continue
            try:
                Bi, yi, Vi = _build(rest, a, sub_treats)
                th_i, cv_i = _gls(Bi, yi, Vi + tau2 * np.eye(len(Vi)))
                pos = [u for u in sub_treats if u != a].index(b)
                ind_est, ind_se = float(th_i[pos]), float(np.sqrt(cv_i[pos, pos]))
            except Exception:
                continue
            diff = dir_est - ind_est
            s = np.sqrt(dir_se ** 2 + ind_se ** 2)
            z = diff / max(s, 1e-9)
            pv = float(2 * st.norm.sf(abs(z)))
            f = (lambda x: f"{np.exp(x):.2f}") if log_scale else (lambda x: f"{x:.2f}")
            rows.append({
                "比较": f"{b} vs {a}",
                "直接估计": f"{f(dir_est)} ({f(dir_est - 1.96 * dir_se)}–{f(dir_est + 1.96 * dir_se)})",
                "间接估计": f"{f(ind_est)} ({f(ind_est - 1.96 * ind_se)}–{f(ind_est + 1.96 * ind_se)})",
                "z": round(float(z), 3), "P值": fmt_p(pv) + p_stars(pv),
                "结论": "不一致" if pv < 0.05 else "一致",
            })
        if rows:
            res.add_table("node_split", pd.DataFrame(rows))
            bad = [r_["比较"] for r_ in rows if r_["结论"] == "不一致"]
            if bad:
                res.warn(f"节点拆分提示直接与间接证据不一致：{bad}；排序结论只能作探索")
        else:
            res.add_text("网络中没有同时具备直接与间接证据的比较，节点拆分无结果。")

    # ---- SUCRA ----
    rng = np.random.default_rng(seed)
    draws = rng.multivariate_normal(theta, cov, size=4000) if p > 0 else np.zeros((4000, 0))
    full = np.column_stack([np.zeros(len(draws)), draws])   # 第一列是参考
    ranks = (-full).argsort(axis=1).argsort(axis=1) + 1
    prob_best = (ranks == 1).mean(axis=0)
    cum = np.array([[float((ranks[:, j] <= r).mean()) for r in range(1, len(treats))] for j in range(len(treats))])
    sucra = cum.mean(axis=1) if len(treats) > 1 else np.ones(len(treats))
    sucra_tbl = pd.DataFrame({
        "处理": order,
        "SUCRA": np.round(sucra, 3),
        "P(最佳)": np.round(prob_best, 3),
        "平均排名": np.round(ranks.mean(axis=0), 2),
    }).sort_values("SUCRA", ascending=False).reset_index(drop=True)
    res.add_table("sucra", sucra_tbl)
    res.add_metric("best_treatment", str(sucra_tbl.iloc[0]["处理"]))
    res.add_metric("best_sucra", float(sucra_tbl.iloc[0]["SUCRA"]))

    # ---- 图 ----
    if plot:
        plt = style()
        # 网络图：圆环布局，边宽按研究数
        ang = np.linspace(0, 2 * np.pi, len(treats), endpoint=False)
        xy = {t: (np.cos(a), np.sin(a)) for t, a in zip(treats, ang)}
        fig, ax = plt.subplots(figsize=(6.4, 6.0))
        edge_n = d.groupby([d["treat1"], d["treat2"]]).size()
        for (a, b), k in edge_n.items():
            ax.plot([xy[a][0], xy[b][0]], [xy[a][1], xy[b][1]],
                    color="#8c8c8c", lw=0.8 + 0.9 * k, alpha=0.55, zorder=1)
        for t in treats:
            style_ = "#eb2f96" if t == ref else "#2f54eb"
            ax.scatter(*xy[t], s=1400, color=style_, zorder=2, edgecolors="white")
            ax.text(*xy[t], t, ha="center", va="center", color="white",
                    fontsize=9, zorder=3)
        ax.set_xlim(-1.35, 1.35)
        ax.set_ylim(-1.35, 1.35)
        ax.axis("off")
        ax.set_title(f"证据网络（{len(treats)} 个处理，{d['study'].nunique()} 项研究）")
        res.add_figure(fig, "network_plot")
        plt.close(fig)

        # 相对参考的森林图
        from .forest import forest_plot

        frows = []
        for t in treats:
            if t == ref:
                continue
            j = [u for u in treats if u != ref].index(t)
            e, s_ = float(theta[j]), float(se[j])
            frows.append({"label": f"{t} vs {ref}",
                          "est": float(np.exp(e)) if log_scale else e,
                          "lo": float(np.exp(e - 1.96 * s_)) if log_scale else e - 1.96 * s_,
                          "hi": float(np.exp(e + 1.96 * s_)) if log_scale else e + 1.96 * s_,
                          "p": float(2 * st.norm.sf(abs(e / max(s_, 1e-12))))})
        if frows:
            forest_plot(frows, unit=measure, title=f"各处理 vs {ref}（网状估计）",
                        label="forest_vs_ref", res=res,
                        log_scale=log_scale, ref=1.0 if log_scale else 0.0, digits=2)

    # ---- 结论 ----
    res.add_text(
        f"{len(treats)} 个处理、{d['study'].nunique()} 项研究、{len(d)} 条对比；"
        f"参考处理为 {ref}，模型 {model}（τ²={tau2:.3f}）。"
    )
    res.add_text(
        f"设计分解检验 Q={Q:.2f}（df={df_q}），P={fmt_p(p_q) if np.isfinite(p_q) else '-'}"
        + ("；**网络存在不一致**，以下排序只能作探索性结论，需在讨论中说明可能来源（人群、剂量、对照选择）。"
           if np.isfinite(p_q) and p_q < 0.05 else "；未见明显不一致。")
    )
    res.add_text(
        f"SUCRA 最高为 {sucra_tbl.iloc[0]['处理']}（{sucra_tbl.iloc[0]['SUCRA']:.3f}）。"
        "SUCRA 依赖一致性假设与网络结构，不能单独作为推荐依据；"
        "还要看效应量与置信区间是否跨越无效线。"
    )
    if len(d) < 10:
        res.warn(f"仅 {len(d)} 条对比，网络较稀疏，间接估计的置信区间会很宽")
    res.add_text(
        "本实现为频率学派 GLS + DL 型 τ²；与 R netmeta（随机效应、多元方法）在点估计上接近，"
        "τ² 与置信区间可能有小数位差异。投稿前建议用 netmeta 复核。"
    )
    res.save()
    return res
