"""量表信效度分析：反向计分 + α系数 + 条目分析 + 相关性热图 + EFA + CFA。

对齐 Zstats「量表信效度分析」界面
--------------------------------
* 量表条目（必选）/ 反向计分条目（可选）
* 探索性因子分析：因子数（平行分析自动推荐 / 手动指定）、旋转（oblimin 斜交 / varimax 正交）
* 验证性因子分析：潜变量数量 + 理论结构（哪些条目属于哪个维度）
* 结果：α 系数、条目-总分相关与删除后 α、条目间相关热图、因子载荷、拟合指标
* 可导出可复现的分析代码

方法学说明
----------
* **α** 只衡量内部一致性；分量表 α 要在因子归属确定后按维度分别算
* **EFA** 用主轴因子法（PAF）+ 平行分析（Horn）定因子数；斜交旋转实现 quartimin
  （oblimin 的 γ=0 情形，psych 默认），正交旋转实现 Kaiser varimax
* **CFA** 用 ML 估计协方差结构 ``Σ = ΛΦΛ' + Θ``，标记变量法识别（每因子首个载荷固定 1）；
  报告 χ²/df、CFI、TLI、RMSEA、SRMR、标准化载荷、CR、AVE、Fornell-Larcker 区分效度
* 样本量：EFA 建议 n≥5×条目数且≥100；CFA 建议 n≥200（不足会告警，不阻断）
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..core.config import RunContext
from ..core.io import fmt_p, style
from ..core.result import Result
from ..core.validate import require_columns


# ---------------------------------------------------------------------------
# 1. 反向计分
# ---------------------------------------------------------------------------
def reverse_score(
    df: pd.DataFrame,
    items: list[str],
    reverse: list[str] | None = None,
    scale_min: float | None = None,
    scale_max: float | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """把反向条目转成正向：``x' = min + max − x``。

    Likert 5 点（1–5）与 4 点（0–3）都能处理：给了 ``scale_min/max`` 就用给定范围，
    否则用该条目实测最小/最大值。返回 (转换后数据, 转换说明表)。
    """
    out = df.copy()
    rows = []
    for c in reverse or []:
        if c not in out.columns:
            raise KeyError(f"反向计分条目 {c} 不在数据中")
        v = pd.to_numeric(out[c], errors="coerce")
        lo = float(scale_min) if scale_min is not None else float(v.min())
        hi = float(scale_max) if scale_max is not None else float(v.max())
        before = v.mean()
        out[c] = lo + hi - v
        rows.append({"条目": c, "计分范围": f"{lo:g}–{hi:g}",
                     "转换前均值": round(float(before), 3),
                     "转换后均值": round(float(out[c].mean()), 3)})
    return out, pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# 2. 平行分析
# ---------------------------------------------------------------------------
def parallel_analysis(
    X: np.ndarray,
    n_iter: int = 500,
    seed: int = 42,
    quantile: float = 95,
) -> tuple[int, pd.DataFrame]:
    """Horn 平行分析：保留"实际特征值 > 随机数据同阶特征值 95 分位"的因子。

    比 Kaiser 准则（特征值>1）稳得多——后者在条目多时严重高估因子数。
    """
    X = np.asarray(X, dtype=float)
    n, p = X.shape
    R = np.corrcoef(X, rowvar=False)
    obs = np.sort(np.linalg.eigvalsh(R))[::-1]

    rng = np.random.default_rng(seed)
    sims = np.empty((n_iter, p))
    for i in range(n_iter):
        Z = rng.normal(size=(n, p))
        sims[i] = np.sort(np.linalg.eigvalsh(np.corrcoef(Z, rowvar=False)))[::-1]
    q = np.percentile(sims, quantile, axis=0)

    keep = int(np.sum(obs > q))
    keep = max(1, min(keep, p - 1))
    table = pd.DataFrame({
        "因子": np.arange(1, p + 1),
        "实际特征值": np.round(obs, 4),
        f"随机数据{quantile:.0f}分位": np.round(q, 4),
        "保留": ["是" if i < keep else "" for i in range(p)],
    })
    return keep, table


# ---------------------------------------------------------------------------
# 3. 旋转
# ---------------------------------------------------------------------------
def _varimax(L: np.ndarray, max_iter: int = 500, tol: float = 1e-8) -> tuple[np.ndarray, np.ndarray]:
    """Kaiser 正交 varimax 旋转。返回 (旋转后载荷, 旋转矩阵)。"""
    p, k = L.shape
    if k < 2:
        return L.copy(), np.eye(k)
    h = np.sqrt((L**2).sum(axis=1, keepdims=True))
    h[h == 0] = 1.0
    Ln = L / h
    R = np.eye(k)
    crit_old = 0.0
    for _ in range(max_iter):
        Lam = Ln @ R
        grad = Ln.T @ (Lam**3 - Lam @ np.diag((Lam**2).sum(axis=0)) / p)
        U, s, Vt = np.linalg.svd(grad)
        R = U @ Vt
        crit = s.sum()
        if crit < crit_old * (1 + tol):
            break
        crit_old = crit
    return Ln @ R * h, R


def _quartimin(L: np.ndarray, max_iter: int = 2000) -> tuple[np.ndarray, np.ndarray]:
    """斜交 quartimin 旋转（oblimin γ=0），直接最小化准则。

    与 GPArotation::oblimin(gamma=0) / psych::fa(rotate="oblimin") 同口径；
    返回 (模式矩阵, 因子相关矩阵)。
    """
    from scipy.optimize import minimize

    p, k = L.shape
    if k < 2:
        return L.copy(), np.eye(k)
    h = np.sqrt((L**2).sum(axis=1, keepdims=True))
    h[h == 0] = 1.0
    Ln = L / h

    # T 对角固定为 1，其余 k(k-1) 个元素自由（含列缩放冗余，但准则对列缩放不变，
    # 需要双向剪切才能把"一般因子+对比因子"转成简单结构）
    idx = [(i, j) for i in range(k) for j in range(k) if i != j]

    def build(theta: np.ndarray) -> np.ndarray:
        T = np.eye(k)
        for v, (i, j) in zip(theta, idx, strict=False):
            T[i, j] = v
        return T

    def crit(theta: np.ndarray) -> float:
        Lam = Ln @ build(theta)
        sq = Lam**2
        return float(np.sum(np.tril(sq.T @ sq, -1)))

    res = minimize(crit, np.zeros(len(idx)), method="L-BFGS-B",
                   bounds=[(-6.0, 6.0)] * len(idx),
                   options={"maxiter": max_iter, "ftol": 1e-14})
    T = build(res.x)
    phi = np.linalg.inv(T.T @ T)
    d = np.sqrt(np.diag(phi))
    phi = phi / np.outer(d, d)
    # 反归一化：保持共同度不变（ΛΦΛ' 对角 = 旋转前 h²），否则斜交模式下载荷会 >1
    Lam_r = Ln @ T
    comm = np.einsum("ij,jk,ik->i", Lam_r, phi, Lam_r)
    scale = np.sqrt(np.clip(h[:, 0] ** 2 / np.clip(comm, 1e-12, None), 0, None))
    Lam_r = Lam_r * scale[:, None]
    return Lam_r, phi


def rotate_loadings(L: np.ndarray, rotation: str = "oblimin") -> tuple[np.ndarray, np.ndarray]:
    """统一旋转入口：``oblimin``（quartimin）或 ``varimax``。"""
    rotation = rotation.lower()
    if rotation in {"oblimin", "promax", "quartimin"}:
        return _quartimin(L)
    if rotation in {"varimax", "orthogonal", "none"}:
        if rotation == "none":
            return L.copy(), np.eye(L.shape[1])
        Lr, _ = _varimax(L)
        return Lr, np.eye(L.shape[1])   # 正交旋转因子相关为单位阵
    raise ValueError("rotation 只能是 oblimin 或 varimax")


# ---------------------------------------------------------------------------
# 4. 探索性因子分析
# ---------------------------------------------------------------------------
def efa(
    X: np.ndarray,
    n_factors: int | None = None,
    rotation: str = "oblimin",
    max_iter: int = 300,
    seed: int = 42,
) -> dict:
    """主轴因子法 EFA + 旋转。``n_factors=None`` 时用平行分析自动推荐。"""
    X = np.asarray(X, dtype=float)
    n, p = X.shape
    R = np.corrcoef(X, rowvar=False)
    if n_factors is None:
        n_factors, pa_table = parallel_analysis(X, seed=seed)
    else:
        pa_table = None
    k = int(max(1, min(n_factors, p - 1)))

    # 主轴迭代：用 SMC 作初始共同度
    try:
        h2 = 1 - 1 / np.diag(np.linalg.inv(R))
    except np.linalg.LinAlgError:
        h2 = np.full(p, 0.5)
    h2 = np.clip(h2, 0.05, 0.995)
    L = np.zeros((p, k))
    for _ in range(max_iter):
        Rr = R.copy()
        np.fill_diagonal(Rr, h2)
        vals, vecs = np.linalg.eigh(Rr)
        order = np.argsort(vals)[::-1][:k]
        vals, vecs = np.clip(vals[order], 0, None), vecs[:, order]
        L = vecs * np.sqrt(vals)
        new_h2 = (L**2).sum(axis=1)
        if np.max(np.abs(new_h2 - h2)) < 1e-7:
            h2 = new_h2
            break
        h2 = new_h2
    # 符号统一：每列载荷之和为正，便于阅读
    for j in range(k):
        if L[:, j].sum() < 0:
            L[:, j] *= -1

    Lr, phi = rotate_loadings(L, rotation)
    comm = (Lr * (Lr @ phi)).sum(axis=1) if rotation.startswith("oblim") else (Lr**2).sum(axis=1)
    ss = (Lr**2).sum(axis=0)
    var_pct = ss / p * 100
    order = np.argsort(-ss)
    Lr = Lr[:, order]
    phi = phi[np.ix_(order, order)]
    var_pct = var_pct[order]

    return {
        "n_factors": k, "rotation": rotation,
        "loadings": Lr, "factor_corr": phi, "communalities": comm,
        "variance_pct": var_pct, "cumulative_pct": np.cumsum(var_pct),
        "unrotated": L, "parallel_table": pa_table,
        "eigenvalues": np.sort(np.linalg.eigvalsh(R))[::-1],
    }


# ---------------------------------------------------------------------------
# 5. 验证性因子分析
# ---------------------------------------------------------------------------
def _default_structure(items: list[str], loadings: pd.DataFrame, k: int) -> dict[str, list[str]]:
    """没有理论结构时，按 EFA 最大载荷归属（仅作演示，正式分析须用理论结构）。

    只取 ``F1…Fk`` 列（不能把"共同度"列算进去，否则会归到不存在的因子）。
    """
    fcols = [c for c in loadings.columns if str(c).startswith("F")][:k]
    if not fcols:
        raise ValueError("没有可用的因子载荷列")
    L = loadings[fcols].to_numpy(dtype=float)
    assign: dict[int, list[str]] = {j + 1: [] for j in range(len(fcols))}
    for i, it in enumerate(items):
        assign[int(np.argmax(np.abs(L[i]))) + 1].append(it)
    # 保证每个因子至少一个条目：从条目最多的因子借一个该因子载荷最高的
    for f, its in assign.items():
        if its:
            continue
        best, best_room = None, -1.0
        for g, pool in assign.items():
            if len(pool) <= 1:
                continue
            for it in pool:
                i = items.index(it)
                gain = abs(L[i, f - 1])
                if gain > best_room:
                    best, best_room = (g, it), gain
        if best:
            assign[best[0]].remove(best[1])
            assign[f].append(best[1])
    return {f"F{j}": its for j, its in sorted(assign.items()) if its}


def cfa(X: np.ndarray, structure: dict[str, list[str]], items: list[str] | None = None) -> dict:
    """单层验证性因子分析（ML）。

    参数
    ----
    X
        n×p 数据矩阵（列顺序与 ``items`` 一致）。
    structure
        ``{"维度1": ["Q1","Q2"], "维度2": ["Q3","Q4"]}``；每个条目只归属一个维度。
    items
        列名，默认 Q1…Qp。

    返回拟合指标、标准化载荷、CR/AVE、因子相关。
    """
    from scipy.optimize import minimize

    X = np.asarray(X, dtype=float)
    n, p = X.shape
    items = items or [f"Q{i + 1}" for i in range(p)]
    pos = {it: i for i, it in enumerate(items)}
    factors = list(structure)
    k = len(factors)
    if k < 1:
        raise ValueError("CFA 至少需要 1 个潜变量")
    assigned = [it for f in factors for it in structure[f]]
    missing = set(assigned) - set(items)
    if missing:
        raise KeyError(f"结构中包含数据里没有的条目：{sorted(missing)}")
    unused = [it for it in items if it not in assigned]
    if unused:
        raise ValueError(f"以下条目未分配到任何维度：{unused}")

    load_pos: list[tuple[int, int]] = []      # 自由载荷 (item, factor)
    fixed: list[tuple[int, int]] = []          # 固定为 1 的标记变量
    for j, f in enumerate(factors):
        idx = [pos[it] for it in structure[f]]
        if not idx:
            raise ValueError(f"维度 {f} 没有任何条目：每个潜变量至少需要 1 个条目")
        if len(idx) < 2:
            raise ValueError(f"维度 {f} 只有 1 个条目，模型不可识别（至少 2 个）")
        fixed.append((idx[0], j))
        for i in idx[1:]:
            load_pos.append((i, j))
    n_load = len(load_pos)
    pairs = [(a, b) for a in range(k) for b in range(a + 1, k)]
    n_par = n_load + p + len(pairs)

    S = np.cov(X, rowvar=False, ddof=1)
    sign_s, logdet_S = np.linalg.slogdet(S)

    def unpack(theta: np.ndarray):
        L = np.zeros((p, k))
        for i, j in fixed:
            L[i, j] = 1.0
        for t, (i, j) in enumerate(load_pos):
            L[i, j] = theta[t]
        theta_res = np.exp(theta[n_load:n_load + p])
        z = theta[n_load + p:]
        Phi = np.eye(k)
        for t, (a, b) in enumerate(pairs):
            rho = np.tanh(z[t])
            Phi[a, b] = Phi[b, a] = rho
        return L, Phi, theta_res

    def obj(theta: np.ndarray) -> float:
        L, Phi, res = unpack(theta)
        Sig = L @ Phi @ L.T + np.diag(res)
        sign, logdet = np.linalg.slogdet(Sig)
        if sign <= 0 or not np.isfinite(logdet):
            return 1e10
        try:
            inv = np.linalg.inv(Sig)
        except np.linalg.LinAlgError:  # pragma: no cover
            return 1e10
        f = logdet + float(np.trace(S @ inv)) - logdet_S - p
        return f if np.isfinite(f) else 1e10

    x0 = np.r_[np.full(n_load, 0.7),
               np.log(np.clip(np.diag(S) * 0.4, 1e-3, None)),
               np.full(len(pairs), np.arctanh(0.3))]
    res = minimize(obj, x0, method="L-BFGS-B",
                   options={"maxiter": 5000, "ftol": 1e-12})
    L, Phi, theta_res = unpack(res.x)
    Sig = L @ Phi @ L.T + np.diag(theta_res)
    F = float(res.fun)

    chi2 = (n - 1) * F
    df = p * (p + 1) / 2 - n_par
    F0 = -logdet_S + float(np.log(np.diag(S)).sum())
    chi2_0 = (n - 1) * F0
    df0 = p * (p - 1) / 2
    cfi = 1 - max(chi2 - df, 0) / max(chi2_0 - df0, 1e-12)
    tli = ((chi2_0 / df0) - (chi2 / df)) / ((chi2_0 / df0) - 1) if df > 0 else float("nan")
    rmsea = float(np.sqrt(max(chi2 - df, 0) / (df * (n - 1)))) if df > 0 else float("nan")

    sd = np.sqrt(np.diag(S))
    lam_std = L * sd[:, None] / np.sqrt(np.diag(Sig))[:, None]
    # 因子间相关对载荷标准化的影响：用因子方差归一
    lam_std = L * np.sqrt(np.diag(Phi))[None, :] / np.sqrt(np.diag(Sig))[:, None]
    Rhat = Sig / np.outer(np.sqrt(np.diag(Sig)), np.sqrt(np.diag(Sig)))
    Robs = S / np.outer(sd, sd)
    off = ~np.eye(p, dtype=bool)
    srmr = float(np.sqrt(np.mean((Robs[off] - Rhat[off]) ** 2)))

    rows, cr, ave = [], {}, {}
    for j, f in enumerate(factors):
        idx = [pos[it] for it in structure[f]]
        ls = lam_std[idx, j]
        s2 = float(ls.sum() ** 2)          # CR 用 (Σλ)²，不是 Σλ²
        e = float((1 - ls**2).sum())
        cr[f] = s2 / (s2 + e) if s2 + e > 0 else float("nan")
        ave[f] = float(np.mean(ls**2))
        for it, i in zip(structure[f], idx, strict=False):
            rows.append({
                "维度": f, "条目": it,
                "标准化载荷": round(float(lam_std[i, j]), 3),
                "残差方差": round(float(theta_res[i]), 3),
            })
    load_tbl = pd.DataFrame(rows)
    phi_tbl = pd.DataFrame(np.round(Phi, 3), index=factors, columns=factors).reset_index(
        names="维度")

    fit_tbl = pd.DataFrame([{
        "潜变量数": k, "n": int(n), "参数数": int(n_par),
        "χ²": round(float(chi2), 2), "df": int(df),
        "χ²/df": round(float(chi2 / df), 2) if df > 0 else None,
        "CFI": round(float(cfi), 3), "TLI": round(float(tli), 3) if tli == tli else None,
        "RMSEA": round(rmsea, 3) if rmsea == rmsea else None,
        "SRMR": round(srmr, 3), "收敛": "是" if res.success else "否（结果谨慎）",
    }])
    rel_tbl = pd.DataFrame([{"维度": f, "条目数": len(structure[f]),
                             "CR": round(cr[f], 3), "AVE": round(ave[f], 3),
                             "sqrt(AVE)": round(float(np.sqrt(ave[f])), 3)} for f in factors])

    return {
        "fit": fit_tbl, "loadings": load_tbl, "factor_corr": phi_tbl,
        "reliability": rel_tbl, "cr": cr, "ave": ave, "phi": Phi,
        "chi2": float(chi2), "df": int(df), "cfi": float(cfi), "tli": float(tli),
        "rmsea": rmsea, "srmr": srmr, "converged": bool(res.success),
    }


# ---------------------------------------------------------------------------
# 6. 一站式入口
# ---------------------------------------------------------------------------
def scale_analysis(
    df: pd.DataFrame,
    items: list[str],
    run: RunContext | None = None,
    reverse: list[str] | None = None,
    scale_min: float | None = None,
    scale_max: float | None = None,
    n_factors: int | None = None,
    rotation: str = "oblimin",
    cfa_factors: int | None = None,
    cfa_structure: dict[str, list[str]] | None = None,
    plot: bool = True,
    export_code: bool = True,
    digits: int = 3,
) -> Result:
    """量表信效度一站式：反向计分 → α/条目分析 → 相关热图 → EFA → CFA。

    参数对应 Zstats 界面
    -------------------
    ``items`` 量表条目；``reverse`` 反向计分条目；``n_factors`` 因子数
    （``None`` = 平行分析自动推荐）；``rotation`` ``oblimin``/``varimax``；
    ``cfa_factors`` 潜变量数量；``cfa_structure`` 理论结构（推荐显式给出）。
    """
    if len(items) < 2:
        raise ValueError("量表条目至少需要 2 个")
    require_columns(df, items, "量表信效度分析")
    data = df[items].apply(pd.to_numeric, errors="coerce")
    dropped = int(data.isna().any(axis=1).sum())
    data = data.dropna()
    if len(data) < 30:
        raise ValueError(f"完整作答仅 {len(data)} 例，信效度分析至少需要 30 例")

    res = Result.create("量表信效度分析", run, n=int(len(data)), n_items=len(items))
    if dropped:
        res.warn(f"有 {dropped} 例存在缺失作答，已按条目完整作答者分析（n={len(data)}）")

    # ---- 反向计分 ----
    if reverse:
        data, rev_tbl = reverse_score(data, items, reverse, scale_min, scale_max)
        res.add_table("reverse_scoring", rev_tbl)
        res.add_text(f"已对 {len(reverse)} 个条目反向计分（min+max−x）：{'、'.join(reverse)}。")

    arr = data.to_numpy(dtype=float)
    p = len(items)

    # ---- α 与条目分析 ----
    from .reliability import cronbach_alpha, kmo_bartlett

    alpha = cronbach_alpha(data)
    res.add_table("cronbach_items", alpha["items"])
    res.add_metric("cronbach_alpha", round(alpha["alpha"], 3))
    level = ("良好" if alpha["alpha"] >= 0.8 else "可接受" if alpha["alpha"] >= 0.7
             else "偏低（检查条目或增加条目数）")
    res.add_text(f"总量表 Cronbach's α={alpha['alpha']:.3f}（{level}），条目数 {p}。")

    # ---- 条目间相关 ----
    R = np.corrcoef(arr, rowvar=False)
    corr_tbl = pd.DataFrame(np.round(R, digits), index=items, columns=items).reset_index(
        names="条目")
    res.add_table("inter_item_corr", corr_tbl)

    # ---- KMO / Bartlett ----
    kb = kmo_bartlett(data)
    res.add_metric("kmo", round(kb["kmo"], 3))
    res.add_metric("bartlett_p", fmt_p(kb["bartlett_p"]))
    res.add_text(f"KMO={kb['kmo']:.3f}；Bartlett χ²={kb['bartlett_chi2']:.1f}，P={fmt_p(kb['bartlett_p'])}。")
    if kb["kmo"] < 0.6:
        res.warn(f"KMO={kb['kmo']:.2f}<0.6，不太适合做因子分析")

    # ---- EFA ----
    e = efa(arr, n_factors=n_factors, rotation=rotation)
    k = e["n_factors"]
    load = pd.DataFrame(np.round(e["loadings"], digits), index=items,
                        columns=[f"F{j + 1}" for j in range(k)])
    load.insert(0, "条目", items)
    load["共同度"] = np.round(e["communalities"], digits)
    res.add_table("efa_loadings", load)
    res.add_table("efa_variance", pd.DataFrame({
        "因子": [f"F{j + 1}" for j in range(k)],
        "旋转后载荷平方和": np.round((e["loadings"] ** 2).sum(axis=0), 3),
        "解释方差%": np.round(e["variance_pct"], 2),
        "累计%": np.round(e["cumulative_pct"], 2),
    }))
    if e["rotation"].startswith("oblim") and k >= 2:
        res.add_table("factor_corr", pd.DataFrame(
            np.round(e["factor_corr"], digits),
            index=[f"F{j + 1}" for j in range(k)],
            columns=[f"F{j + 1}" for j in range(k)]).reset_index(names="因子"))
    if e["parallel_table"] is not None:
        res.add_table("parallel_analysis", e["parallel_table"])
    res.add_metric("n_factors_efa", k)
    res.add_text(
        f"EFA（主轴因子法 + {'斜交 quartimin' if e['rotation'].startswith('oblim') else '正交 varimax'}）："
        f"保留 {k} 个因子，累计解释 {e['cumulative_pct'][-1]:.1f}% 方差。"
    )

    # ---- 维度归属与分量表 α ----
    assign = cfa_structure or _default_structure(items, load.set_index("条目"), k)
    sub_rows = []
    for f, its in assign.items():
        its = [x for x in its if x in items]
        if len(its) >= 2:
            a = cronbach_alpha(data[its])
            sub_rows.append({"维度": f, "条目数": len(its), "条目": "、".join(its),
                             "Cronbach α": round(a["alpha"], 3)})
    if sub_rows:
        res.add_table("subscale_alpha", pd.DataFrame(sub_rows))
        res.add_text("分量表 α 按 EFA 归属分别计算；α 只在同维度内才有意义。")

    # ---- CFA ----
    k_cfa = len(cfa_structure) if cfa_structure else (cfa_factors or 0)
    if k_cfa and not cfa_structure and k_cfa > k:
        res.warn(f"指定 CFA 潜变量数 {k_cfa} 多于 EFA 保留因子数 {k}，"
                 "按载荷强行归类未必符合理论，建议显式给出 cfa_structure")
    if k_cfa > len(items) // 2:
        res.warn(f"潜变量数 {k_cfa} 相对条目数 {len(items)} 过多，模型可能不可识别")
    if k_cfa and k_cfa >= 1:
        structure = cfa_structure or _default_structure(items, load.set_index("条目"), k_cfa)
        if len(structure) != k_cfa and cfa_structure:
            res.warn(f"理论结构包含 {len(structure)} 个维度，与设定 {k_cfa} 不一致，按结构为准")
        if len(data) < 200:
            res.warn(f"CFA 样本量 {len(data)}<200，拟合指标不稳定（建议 ≥200 或按 10×条目）")
        c = cfa(arr, structure, items=items)
        res.add_table("cfa_fit", c["fit"])
        res.add_table("cfa_loadings", c["loadings"])
        res.add_table("cfa_reliability", c["reliability"])
        res.add_table("cfa_factor_corr", c["factor_corr"])
        res.add_metric("cfa_cfi", round(c["cfi"], 3))
        res.add_metric("cfa_rmsea", round(c["rmsea"], 3) if c["rmsea"] == c["rmsea"] else None)
        res.add_text(
            f"CFA：χ²/df={c['chi2'] / max(c['df'], 1):.2f}，CFI={c['cfi']:.3f}，"
            f"TLI={c['tli']:.3f}，RMSEA={c['rmsea']:.3f}，SRMR={c['srmr']:.3f}。"
        )
        if c["cfi"] < 0.9:
            res.warn("CFI<0.90，模型拟合欠佳：检查维度归属或允许条目残差相关")
        if not c["converged"]:
            res.warn("CFA 未收敛，结果不可用：减少维度、检查条目或增大样本")
        # Fornell-Larcker
        fl_rows = []
        for f in structure:
            fl_rows.append({
                "维度": f, "sqrt(AVE)": round(float(np.sqrt(c["ave"][f])), 3),
                "与其他维度最大相关": round(float(max(
                    [abs(c["phi"][list(structure).index(f), j])
                     for j in range(len(structure)) if j != list(structure).index(f)] or [0])), 3),
            })
        fl = pd.DataFrame(fl_rows)
        fl["区分效度"] = np.where(fl["sqrt(AVE)"] > fl["与其他维度最大相关"], "通过", "不通过")
        res.add_table("fornell_larcker", fl)
        res.add_text("区分效度按 Fornell-Larcker：sqrt(AVE) 应大于该维度与其他维度的最大相关。")

    # ---- 图 ----
    if plot:
        _plot_all(R, items, e, res)

    # ---- 导出代码 ----
    if export_code:
        code_path = _export_code(res, items, reverse, n_factors, rotation,
                                 cfa_factors, cfa_structure, scale_min, scale_max)
        res.add_metric("analysis_code", str(code_path))
        res.add_text(f"可复现代码已导出：{code_path.name}")

    res.add_text(
        "信度与效度是两件事：α 说明内部一致性，EFA/CFA 说明结构效度；"
        "总量表 α 高但各维度 α 低，仍不能声称量表可靠。"
    )
    res.save()
    return res


def _plot_all(R: np.ndarray, items: list[str], e: dict, res: Result) -> None:
    plt = style()

    # 条目间相关热图
    n = len(items)
    fig, ax = plt.subplots(figsize=(max(5.0, 0.42 * n + 2.2),) * 2)
    im = ax.imshow(R, vmin=-1, vmax=1, cmap="RdBu_r")
    ax.set_xticks(range(n), items, rotation=90)
    ax.set_yticks(range(n), items)
    for i in range(n):
        for j in range(n):
            ax.text(j, i, f"{R[i, j]:.2f}", ha="center", va="center", fontsize=7)
    fig.colorbar(im, ax=ax, shrink=0.8, label="r")
    ax.set_title("条目间相关矩阵")
    res.add_figure(fig, "item_corr")
    plt.close(fig)

    # 碎石图 + 平行分析
    ev = e["eigenvalues"]
    fig, ax = plt.subplots(figsize=(6.0, 4.2))
    ax.plot(np.arange(1, len(ev) + 1), ev, "o-", color="#2f54eb", label="实际特征值")
    if e["parallel_table"] is not None:
        q = e["parallel_table"].iloc[:, 2].to_numpy(dtype=float)
        ax.plot(np.arange(1, len(q) + 1), q, "s--", color="#eb2f96", label="随机数据 95 分位")
    ax.axvline(e["n_factors"], color="grey", ls=":", lw=1)
    ax.set_xlabel("因子序号")
    ax.set_ylabel("特征值")
    ax.set_title("碎石图与平行分析")
    ax.legend(frameon=False)
    res.add_figure(fig, "scree")
    plt.close(fig)

    # 载荷热图
    L = e["loadings"]
    fig, ax = plt.subplots(figsize=(max(4.2, 0.7 * L.shape[1] + 2.4), max(4.0, 0.32 * n + 1.8)))
    im = ax.imshow(L, cmap="RdBu_r", vmin=-1, vmax=1, aspect="auto")
    ax.set_xticks(range(L.shape[1]), [f"F{j + 1}" for j in range(L.shape[1])])
    ax.set_yticks(range(n), items)
    for i in range(n):
        for j in range(L.shape[1]):
            ax.text(j, i, f"{L[i, j]:.2f}", ha="center", va="center", fontsize=7.5)
    fig.colorbar(im, ax=ax, shrink=0.85, label="载荷")
    ax.set_title("旋转后因子载荷")
    res.add_figure(fig, "loadings")
    plt.close(fig)


def _export_code(res: Result, items, reverse, n_factors, rotation,
                 cfa_factors, cfa_structure, scale_min, scale_max):
    """生成可直接运行的复现代码（数据路径需用户替换）。"""
    path = res.run.tables_dir / "analysis_code.py"
    rev = "None" if not reverse else repr(list(reverse))
    struct = "None" if not cfa_structure else repr(cfa_structure)
    code = f'''"""量表信效度分析复现代码（由 kunai_std 自动生成）。

对应运行：{res.run.run_id}
把 DATA 换成你的数据文件即可复现（同一份数据、同一组参数）。
"""
import kunai_std as ks

DATA = "your_data.csv"        # ← 改成实际文件
ITEMS = {items!r}
REVERSE = {rev}               # 反向计分条目
SCALE_MIN = {scale_min!r}     # Likert 最低分，None 表示按实测最小值
SCALE_MAX = {scale_max!r}

df = ks.read_table(DATA)
res = ks.stats.scale_analysis(
    df, items=ITEMS,
    reverse=REVERSE, scale_min=SCALE_MIN, scale_max=SCALE_MAX,
    n_factors={n_factors!r},          # None = 平行分析自动推荐
    rotation={rotation!r},           # oblimin / varimax
    cfa_factors={cfa_factors!r},
    cfa_structure={struct},
    export_code=False,
)
print(res)
print(res.run.dir)
'''
    path.write_text(code, encoding="utf-8")
    return path
