"""Logistic 回归基本方法：二元 / 多分类 / 有序，三种回归类型共用一套筛选与报告。

对应 Zstats「Logistic回归基本方法」界面
-----------------------------------
界面上的「请选择回归类型」不只是摆设：结局是二分类、无序多分类（病理类型）、
有序多分类（分级 I/II/III）时，模型与解释都不一样，混用会直接写错结论。

| 回归类型 | 模型 | 效应指标 | 什么时候用 |
|----------|------|----------|-----------|
| 二元 logistic | ``logit P(Y=1)=β₀+βx`` | **OR** | 结局只有两个水平 |
| 多分类 logistic | ``log P(Y=k)/P(Y=ref)=β₀ₖ+βₖx`` | **RRR**（相对风险比） | 结局 ≥3 类且**无序**（腺癌/鳞癌/其他） |
| 有序 logistic | ``logit P(Y≤j)=θⱼ−βx`` | **OR**（比例优势） | 结局 ≥3 类且**有序**（I/II/III 级） |

多分类里 ``exp(β)`` **不是 OR**，是相对参考类别的 RRR，论文里不能写 OR；
有序 logistic 假定各切点斜率相同（比例优势假设），不成立时只能用多分类模型。

界面其余选项与二元一致：自变量多选、分类变量、单因素 P 纳入标准（不限制/0.2/0.1/0.05）、
逐步回归（双向/向前/向后/按P<0.05）、小数位数、下载三线表、单因素与多因素森林图、R 复现代码。

有序结局的水平顺序
----------------
``level_order`` 不填时按「数值大小 → 常见有序词表 → 字符编码序」自动判断，
并在结果里写明顺序来源与参考水平；判断不出时会提示显式指定。
有序 logistic 的 OR 方向完全依赖这一顺序，不能靠猜。

为什么单因素与多因素必须同一样本
------------------------------
见 :mod:`kunai_std.stats.uni`：样本一变，效应变化就分不清是校正还是换人。
本模块沿用同一规则，并在结果里直接给 ``n``。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats as st

from .common import parse_exports
from ..core.config import RunContext
from ..core.io import fmt_p, p_stars
from ..core.result import Result
from ..core.validate import require_columns
from .linear import design_matrix
from .multinom import multinom_fit

#: 常见有序水平词表。有序结局的水平顺序直接决定 OR 的方向：
#: 按字符编码排序会把「轻度 / 中度 / 重度」排成「中度 / 轻度 / 重度」
#: （中 U+4E2D < 轻 U+8F7B < 重 U+91CD），参照水平换成"中度"，
#: 整段 OR 的解释随之反转，而输出看起来一切正常。所以先认这些词表。
_KNOWN_ORDERS: tuple[tuple[str, ...], ...] = (
    ("正常", "轻度", "中度", "重度"),
    ("正常", "轻度异常", "中度异常", "重度异常"),
    ("无", "轻度", "中度", "重度"),
    ("轻度", "中度", "重度"),
    ("无", "轻", "中", "重"),
    ("轻", "中", "重"),
    ("阴性", "弱阳性", "阳性", "强阳性"),
    ("阴性", "阳性"),
    ("低", "中", "高", "极高"),
    ("低", "中", "高"),
    ("I", "II", "III", "IV"),
    ("I期", "II期", "III期", "IV期"),
    ("A", "B", "C", "D"),
    ("none", "mild", "moderate", "severe"),
    ("mild", "moderate", "severe"),
    ("low", "medium", "high"),
    ("negative", "positive"),
)


def _order_levels(values: list[str], level_order: str | None) -> tuple[list[str], str]:
    """决定结局水平的顺序，返回 (水平列表, 顺序来源说明)。

    优先级：手动指定 → 数值大小 → 常见有序词表 → 字符编码序（不可靠，会提示核对）。
    """
    uniq = list(dict.fromkeys(values))
    if level_order:
        want = [x.strip() for x in str(level_order).replace("，", ",").split(",") if x.strip()]
        missing = [x for x in want if x not in uniq]
        if missing:
            raise ValueError(f"level_order 里的 {missing} 不在结局列中，可选：{uniq}")
        rest = [x for x in uniq if x not in want]
        return want + rest, "手动指定"
    try:
        nums = [float(x) for x in uniq]
        return [x for _, x in sorted(zip(nums, uniq))], "数值大小"
    except (TypeError, ValueError):
        pass
    for order in _KNOWN_ORDERS:
        if set(uniq) <= set(order):
            return [x for x in order if x in uniq], "常见有序词表"
    return sorted(uniq), "字符编码序（请核对）"


_TYPES = {"binary": ("logistic", "OR"), "multinomial": ("multinomial", "RRR"),
          "ordinal": ("ordinal", "OR")}


# ---------------------------------------------------------------------------
# 有序 logistic（比例优势模型）：自实现，不依赖 statsmodels
# ---------------------------------------------------------------------------
def _sigmoid(x: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-np.clip(x, -35, 35)))


def _ordinal_ll(params: np.ndarray, X: np.ndarray, y: np.ndarray, k: int) -> float:
    """比例优势模型的对数似然。``X`` 不含截距（截距由切点 θ 承担）。"""
    theta = params[: k - 1]
    beta = params[k - 1:]
    eta = X @ beta
    S = _sigmoid(theta[None, :] - eta[:, None])          # (n, k-1)
    ll = 0.0
    for c in range(k):
        idx = y == c
        if not idx.any():
            continue
        if c == 0:
            p = S[idx, 0]
        elif c == k - 1:
            p = 1.0 - S[idx, k - 2]
        else:
            p = S[idx, c] - S[idx, c - 1]
        ll += float(np.log(np.clip(p, 1e-15, None)).sum())
    return ll


def _ordinal_grad(params: np.ndarray, X: np.ndarray, y: np.ndarray, k: int) -> np.ndarray:
    theta = params[: k - 1]
    beta = params[k - 1:]
    eta = X @ beta
    S = _sigmoid(theta[None, :] - eta[:, None])
    D = S * (1 - S)                                      # ds/dγ
    g_theta = np.zeros(k - 1)
    g_beta = np.zeros(X.shape[1])
    for c in range(k):
        idx = np.where(y == c)[0]
        if idx.size == 0:
            continue
        if c == 0:
            w = np.zeros((idx.size, k - 1))
            w[:, 0] = 1 - S[idx, 0]
        elif c == k - 1:
            w = np.zeros((idx.size, k - 1))
            w[:, k - 2] = -S[idx, k - 2]
        else:
            denom = np.clip(S[idx, c] - S[idx, c - 1], 1e-15, None)
            w = np.zeros((idx.size, k - 1))
            w[:, c] = D[idx, c] / denom
            w[:, c - 1] = -D[idx, c - 1] / denom
        g_theta += w.sum(axis=0)
        g_beta += -(w.sum(axis=1) @ X[idx])
    return np.concatenate([g_theta, g_beta])


def ordinal_fit(X: np.ndarray, y: np.ndarray, n_class: int, max_iter: int = 100,
                tol: float = 1e-8) -> dict:
    """比例优势（累积 logit）模型拟合，Newton-Raphson + 步长减半。

    ``X`` 不含截距列；切点 θ 与斜率 β 一并估计，θ 强制升序用参数化保证
    （θ₁ = c₁，θⱼ = θⱼ₋₁ + exp(cⱼ)），避免迭代中出现交叉导致似然无定义。
    """
    X = np.asarray(X, dtype=float)
    y = np.asarray(y, dtype=int)
    n, p = X.shape
    k = n_class

    # 自由参数：c₁（θ₁）与 log 间隔 (k-2 个) + β (p 个)
    def unpack(q):
        theta = np.empty(k - 1)
        theta[0] = q[0]
        if k > 2:
            theta[1:] = theta[0] + np.cumsum(np.exp(q[1:k - 1]))
        return np.concatenate([theta, q[k - 1:]])

    # 初值：按累积频率定切点，β=0
    cum = np.cumsum(np.bincount(y, minlength=k)[: k - 1]) / n
    theta0 = np.log(np.clip(cum, 1e-4, 1 - 1e-4) / (1 - np.clip(cum, 1e-4, 1 - 1e-4)))
    q = np.zeros(k - 1 + p)
    q[0] = theta0[0]
    for j in range(1, k - 1):
        q[j] = np.log(max(theta0[j] - theta0[j - 1], 1e-3))

    params = unpack(q)
    ll = _ordinal_ll(params, X, y, k)

    for _it in range(max_iter):
        g = _ordinal_grad(params, X, y, k)
        # 数值 Hessian（参数不多，稳字优先）
        H = np.zeros((len(params), len(params)))
        h = 1e-5
        for i in range(len(params)):
            e = np.zeros(len(params))
            e[i] = h
            gp = _ordinal_grad(params + e, X, y, k)
            gm = _ordinal_grad(params - e, X, y, k)
            H[:, i] = (gp - gm) / (2 * h)
        # H 是 loglik 的 Hessian（负定），最大化要沿 −H⁻¹g 走
        try:
            step = np.linalg.solve(H, -g)
        except np.linalg.LinAlgError:
            step = np.linalg.pinv(H) @ (-g)
        scale = 1.0
        improved = False
        for _ in range(30):
            cand = params + scale * step
            ll_new = _ordinal_ll(cand, X, y, k)
            if np.isfinite(ll_new) and ll_new >= ll - 1e-10:
                params, ll, improved = cand, ll_new, True
                break
            scale /= 2
        if not improved:
            break
        if np.max(np.abs(scale * step)) < tol:
            break

    try:
        cov = np.linalg.pinv(-H)
    except (NameError, np.linalg.LinAlgError):
        cov = np.full((len(params), len(params)), np.nan)
    se = np.sqrt(np.maximum(np.diag(cov), 0))
    return {"theta": params[: k - 1], "beta": params[k - 1:], "se": se[k - 1:],
            "theta_se": se[: k - 1], "cov": cov, "loglik": float(ll),
            "n": n, "n_class": k, "iter": _it + 1}


# ---------------------------------------------------------------------------
# 统一拟合接口
# ---------------------------------------------------------------------------
def _fit(X: np.ndarray, yv: np.ndarray, k: int, kind: str) -> dict:
    if kind == "multinomial":
        return multinom_fit(X, yv, k)
    return ordinal_fit(X[:, 1:], yv, k)


def _effects(fit: dict, names: list[str], kind: str) -> pd.DataFrame:
    """把系数整理成逐项（变量水平）效应表。"""
    rows = []
    if kind == "multinomial":
        beta, se = np.asarray(fit["beta"]), np.asarray(fit["se"])   # (k-1, p)
        for i, nm in enumerate(names):
            if i == 0:
                continue
            b_all = beta[:, i]
            s_all = se[:, i]
            est = np.exp(b_all)
            lo = np.exp(b_all - 1.96 * s_all)
            hi = np.exp(b_all + 1.96 * s_all)
            z = b_all / np.where(s_all > 0, s_all, np.nan)
            p = 2 * st.norm.sf(np.abs(z))
            rows.append({"项": nm, "est": float(est[0]), "lo": float(lo[0]),
                         "hi": float(hi[0]), "p": float(p[0]),
                         "all": list(zip(est, lo, hi, p, strict=False))})
    else:
        beta, se = np.asarray(fit["beta"]), np.asarray(fit["se"])
        for i, nm in enumerate(names):
            if i == 0:
                continue
            b, s = float(beta[i - 1]), float(se[i - 1])
            est, lo, hi = float(np.exp(b)), float(np.exp(b - 1.96 * s)), float(np.exp(b + 1.96 * s))
            z = b / s if s > 0 else float("nan")
            rows.append({"项": nm, "est": est, "lo": lo, "hi": hi,
                         "p": float(2 * st.norm.sf(abs(z))) if np.isfinite(z) else float("nan"),
                         "all": [(est, lo, hi, float(2 * st.norm.sf(abs(z))))]})
    return pd.DataFrame(rows)


def _lrt(df_y: np.ndarray, X_full: np.ndarray, X_red: np.ndarray, k: int,
         kind: str) -> tuple[float, int]:
    """整体似然比检验：多分类变量不能只看某一个哑变量。"""
    full = _fit(X_full, df_y, k, kind)
    red = _fit(X_red, df_y, k, kind)
    # 多分类模型每个对比各有一套系数：去掉一列参数少 (k-1) 个，
    # 自由度只按列数差算会把 df=2 报成 1，P 偏小（有序模型不受影响）
    dof = X_full.shape[1] - X_red.shape[1]
    if kind == "multinomial":
        dof *= max(k - 1, 1)
    stat = 2 * (full["loglik"] - red["loglik"])
    p = float(st.chi2.sf(max(stat, 0), dof)) if dof > 0 else float("nan")
    return p, dof


def logistic_regression(
    df: pd.DataFrame,
    y: str,
    candidates: list[str],
    regression_type: str = "binary",
    level_order: str | None = None,
    categorical: list[str] | None = None,
    p_enter: float | None = None,
    stepwise: str = "none",
    p_step: float = 0.05,
    digits: int = 3,
    plot: bool = True,
    export: str | tuple[str, ...] | None = None,
    r_code: bool = True,
    run: RunContext | None = None,
) -> Result:
    """Logistic 回归基本方法（界面「Logistic回归基本方法」）。

    参数
    ----
    ``regression_type``
        ``binary``（默认）/ ``multinomial``（无序多分类，效应为 RRR）/
        ``ordinal``（有序多分类，比例优势模型，效应为 OR）。
    ``p_enter``
        单因素 P 进入标准；``None`` 表示不限制（界面"不限制"）。
    ``stepwise``
        ``none`` / ``forward`` / ``backward`` / ``both`` / ``p``（按 P<p_step 双向）。
    ``categorical`` / ``digits`` / ``plot`` / ``export`` / ``r_code``
        分类变量、小数位、森林图、Excel/Word、R 复现代码。

    二元结局直接复用 :func:`kunai_std.stats.uni.uni_multivar`；
    多分类与有序结局在本模块内实现同一套"单因素筛选 → 多因素"流程。
    """
    if regression_type not in _TYPES:
        raise ValueError(f"regression_type 只能是 {list(_TYPES)}")
    if regression_type == "binary":
        from .uni import uni_multivar

        return uni_multivar(
            df, y=y, candidates=candidates, family="logistic", p_enter=p_enter,
            categorical=categorical, stepwise=stepwise, p_step=p_step,
            digits=digits, plot=plot, export=export, r_code=r_code, run=run,
            name="Logistic 回归（二元）",
        )

    _, unit = _TYPES[regression_type]
    cols = list(dict.fromkeys([y, *candidates]))
    require_columns(df, cols, "Logistic 回归")
    data = df[cols].dropna().copy()
    data[y] = data[y].astype("string")
    levels, level_src = _order_levels(data[y].unique().tolist(), level_order)
    k = len(levels)
    if k < 3:
        raise ValueError(f"结局只有 {k} 个水平，请用 regression_type=\"binary\"")
    if len(data) < 30:
        raise ValueError(f"完整样本仅 {len(data)} 例，模型不稳定")
    yv = data[y].map({lv: i for i, lv in enumerate(levels)}).to_numpy(dtype=int)

    res = Result.create(
        "Logistic 回归（多分类）" if regression_type == "multinomial" else "Logistic 回归（有序）",
        run, n=int(len(data)), regression_type=regression_type,
        n_levels=k, reference=levels[0],
    )
    res.add_metric("level_order", levels)
    res.add_metric("level_order_source", level_src)
    res.add_text(f"结局 {y} 共 {k} 个水平，顺序为：{' < '.join(levels)}（来源：{level_src}）；"
                 f"参考/最低水平为 {levels[0]}。")
    if regression_type == "ordinal" and level_src.startswith("字符编码序"):
        res.warn("未能识别有序结局的水平顺序，已按字符编码排序。有序 logistic 的方向取决于该顺序，"
                 "请在「结局水平顺序」里显式填写，如：轻度,中度,重度")
    if regression_type == "multinomial":
        res.add_text("多分类 logistic 的 exp(β) 是相对参考类别的 RRR，不是 OR，报告时不可写 OR。")
    else:
        res.add_text("有序 logistic 假定各切点斜率相同（比例优势）；该假设不成立时应改用多分类模型。")

    all_terms = [c for c in dict.fromkeys(candidates) if c != y]
    X_full, names_full, refs = design_matrix(data, all_terms, categorical)
    # 各变量独立设计矩阵（单因素模型用）
    term_X: dict[str, np.ndarray] = {}
    term_names: dict[str, list[str]] = {}
    for t in all_terms:
        Xt, nt, _ = design_matrix(data, [t], categorical)
        term_X[t] = Xt
        term_names[t] = nt

    # ---- 单因素 ----
    uni: dict[str, dict] = {}
    for t in all_terms:
        try:
            fit = _fit(term_X[t], yv, k, regression_type)
            eff = _effects(fit, term_names[t], regression_type)
            p_joint, dof = _lrt(yv, term_X[t], np.ones((len(yv), 1)), k, regression_type)
            uni[t] = {"p": p_joint, "dof": dof, "eff": eff, "loglik": fit["loglik"]}
        except Exception as exc:
            uni[t] = {"p": float("nan"), "dof": 0, "eff": pd.DataFrame(), "loglik": float("nan")}
            res.warn(f"{t} 单因素模型失败：{type(exc).__name__}")

    # ---- 进入标准 ----
    entered = [t for t in all_terms if p_enter is None or
               (uni[t]["p"] == uni[t]["p"] and uni[t]["p"] < p_enter)]
    if p_enter is None:
        res.add_text("单因素 P 不设进入标准（界面「不限制」），全部候选变量进入多因素。")

    # ---- 逐步回归 ----
    step_path: list[str] = []
    if stepwise != "none" and len(entered) > 1:
        direction = "both" if stepwise == "p" else stepwise
        crit = p_step if stepwise == "p" else 0.05
        current = [] if direction != "backward" else list(entered)
        pool = [t for t in entered if t not in current]

        def _X(terms: list[str]) -> np.ndarray:
            if not terms:
                return np.ones((len(yv), 1))
            return design_matrix(data, terms, categorical)[0]

        for _round in range(len(entered) + 5):
            changed = False
            if direction in {"forward", "both"} and pool:
                best, best_p = None, float("inf")
                for t in pool:
                    p_t, _ = _lrt(yv, _X([*current, t]), _X(current), k, regression_type)
                    if p_t == p_t and p_t < best_p:
                        best, best_p = t, p_t
                if best is not None and best_p < crit:
                    current.append(best)
                    pool.remove(best)
                    changed = True
                    step_path.append(f"+{best}（P={best_p:.3f}）")
            if direction in {"backward", "both"} and len(current) > 1:
                worst, worst_p = None, -1.0
                for t in current:
                    rest = [x for x in current if x != t]
                    p_t, _ = _lrt(yv, _X(current), _X(rest), k, regression_type)
                    if p_t == p_t and p_t > worst_p:
                        worst, worst_p = t, p_t
                if worst is not None and worst_p > crit:
                    current.remove(worst)
                    changed = True
                    step_path.append(f"−{worst}（P={worst_p:.3f}）")
            if not changed:
                break
        if step_path:
            res.add_text("逐步回归过程：" + "；".join(step_path))
        entered = [t for t in all_terms if t in current]

    # ---- 多因素 ----
    multi: dict[str, dict] = {}
    if entered:
        Xm = design_matrix(data, entered, categorical)[0]
        fit_m = _fit(Xm, yv, k, regression_type)
        eff_m = _effects(fit_m, design_matrix(data, entered, categorical)[1], regression_type)
        for t in entered:
            rows = eff_m[eff_m["项"].str.startswith(t)] if not eff_m.empty else eff_m
            multi[t] = {
                "eff": rows,
                "p": _lrt(yv, Xm, design_matrix(data, [x for x in entered if x != t], categorical)[0],
                          k, regression_type)[0] if len(entered) > 1 else
                     _lrt(yv, Xm, np.ones((len(yv), 1)), k, regression_type)[0],
            }
        res.add_table("multi_model_levels",
                      eff_m.drop(columns=["all"], errors="ignore"))
        res.add_metric("aic", round(-2 * fit_m["loglik"] + 2 * (Xm.shape[1] * (k - 1)), 1))

    # ---- 汇总表 ----
    def _cell(rows: pd.DataFrame) -> str:
        if rows is None or rows.empty:
            return "-"
        # 多分类下每个变量有 k-1 个对比，而 est/lo/hi 只存了第一个对比。
        # 直接填数字会造成「P<0.001 但 95%CI 跨 1」的外观矛盾
        # （P 是整体似然比、CI 是单个对比），这里指向展开后的对比表。
        if regression_type == "multinomial":
            n_cmp = len(rows.iloc[0]["all"]) if "all" in rows.columns else 0
            return f"见对比表（{n_cmp} 个对比）"
        if len(rows) > 1:
            return "多水平（见分层表）"
        r = rows.iloc[0]
        return f"{r['est']:.{digits}f} ({r['lo']:.{digits}f}–{r['hi']:.{digits}f})"

    multi_cat = regression_type == "multinomial"
    cell_col = f"{unit}（各对比）" if multi_cat else f"{unit}(95%CI)"
    # 这里只是 P 后面的补充说明，不能自带"整体P"，否则列名会拼成
    # 「单因素P整体P（df=2）」这种读不通的串
    p_suffix = f"（整体，df={k - 1}）" if multi_cat else ""
    table_rows = []
    for t in all_terms:
        ur = uni[t]["eff"]
        mr = multi.get(t, {}).get("eff")
        table_rows.append({
            "变量": t,
            f"单因素{cell_col}": _cell(ur),
            f"单因素P{p_suffix}": fmt_p(uni[t]["p"]) + p_stars(uni[t]["p"]),
            f"多因素{cell_col}": _cell(mr),
            f"多因素P{p_suffix}": (fmt_p(multi[t]["p"]) + p_stars(multi[t]["p"])) if t in multi else "-",
            "纳入多因素": "是" if t in entered else "",
        })
    table = pd.DataFrame(table_rows)
    res.add_table("uni_multivar", table)

    if multi_cat:
        ref = levels[0]
        crows: list[dict] = []
        for t in all_terms:
            ur = uni[t]["eff"]
            mr = multi.get(t, {}).get("eff")
            if ur is None or ur.empty:
                continue
            alls = ur.iloc[0]["all"]
            for j, lv in enumerate(levels[1:]):
                row = {"变量": t, "对比": f"{lv} vs {ref}"}
                for tag, rows_ in (("单因素", ur), ("多因素", mr)):
                    if rows_ is None or rows_.empty or j >= len(alls):
                        row[f"{tag}{unit}(95%CI)"] = "-"
                        row[f"{tag}P"] = "-"
                    else:
                        est, lo, hi, pv = rows_.iloc[0]["all"][j]
                        row[f"{tag}{unit}(95%CI)"] = (
                            f"{est:.{digits}f} ({lo:.{digits}f}–{hi:.{digits}f})")
                        row[f"{tag}P"] = fmt_p(pv) + p_stars(pv)
                crows.append(row)
        if crows:
            res.add_table("contrasts", pd.DataFrame(crows))
            res.add_text(
                f"每个变量有 {k - 1} 个对比（均相对参考类别「{ref}」）；"
                f"汇总表里的 P 是整体似然比检验（df={k - 1}），"
                f"判断某个具体对比是否显著请看「各对比 {unit}」表。")
    res.add_table("uni_single", table[["变量", f"单因素{cell_col}", f"单因素P{p_suffix}"]])
    if entered:
        res.add_table("multi_only", table[table["纳入多因素"] == "是"][
            ["变量", f"多因素{cell_col}", f"多因素P{p_suffix}"]])

    # ---- 分层表（多水平变量的逐水平效应）----
    level_rows = []
    for t in all_terms:
        ur, mr = uni[t]["eff"], multi.get(t, {}).get("eff")
        if ur.empty or not ur["项"].str.contains("=").any():
            continue
        for _, r in ur[ur["项"].str.contains("=")].iterrows():
            lev = r["项"].split("=", 1)[1]
            m_est = "-"
            if mr is not None and not mr.empty:
                hit = mr[mr["项"] == r["项"]]
                if not hit.empty:
                    h = hit.iloc[0]
                    m_est = f"{h['est']:.{digits}f} ({h['lo']:.{digits}f}–{h['hi']:.{digits}f})"
            level_rows.append({
                "变量": t, "水平": lev, "参照": refs.get(t, ""),
                f"单因素{unit}(95%CI)": f"{r['est']:.{digits}f} "
                                        f"({r['lo']:.{digits}f}–{r['hi']:.{digits}f})",
                "单因素P": fmt_p(r["p"]) + p_stars(r["p"]),
                f"多因素{unit}(95%CI)": m_est,
            })
    if level_rows:
        res.add_table("multi_level", pd.DataFrame(level_rows))
    if refs:
        res.add_text("分类变量参考水平：" + "；".join(f"{k_}={v}" for k_, v in refs.items()))

    res.add_metric("n_entered", len(entered))
    res.add_metric("entered", entered)
    crit_text = "不限制" if p_enter is None else f"P<{p_enter:g}"
    res.add_text(f"单因素筛选标准：{crit_text}，最终纳入 {len(entered)} 个变量；"
                 f"所有模型使用同一完整样本 n={len(data)}。")
    res.add_text("单因素 P 仅用于筛选，结论以多因素校正后为准。")

    # ---- 森林图 ----
    if plot:
        from .forest import forest_plot

        uni_rows, multi_rows = [], []
        for t in all_terms:
            e = uni[t]["eff"]
            if e is not None and not e.empty:
                r = e.iloc[0]
                uni_rows.append({"label": t, "est": r["est"], "lo": r["lo"],
                                 "hi": r["hi"], "p": r["p"]})
            m = multi.get(t, {}).get("eff")
            if m is not None and not m.empty:
                r = m.iloc[0]
                multi_rows.append({"label": t, "est": r["est"], "lo": r["lo"],
                                   "hi": r["hi"], "p": r["p"]})
        tag = (f"（对比 {levels[1]} vs {levels[0]}）" if multi_cat else "")
        if uni_rows:
            forest_plot(uni_rows, unit=unit, title=f"单因素{unit}森林图{tag}",
                        label="forest_uni", res=res, digits=digits)
        if multi_rows:
            forest_plot(multi_rows, unit=unit, title=f"多因素{unit}森林图{tag}",
                        label="forest_multi", res=res, digits=digits)
        if multi_cat:
            res.add_text(f"森林图只画第一个对比（{levels[1]} vs {levels[0]}），"
                         f"其余 {k - 2} 个对比见「各对比 {unit}」表。")

    if r_code:
        _write_r(res, data, y, entered, all_terms, regression_type, levels)

    if export:
        _export(res, export)
    res.save()
    return res


def _write_r(res: Result, data: pd.DataFrame, y: str, entered: list[str],
             all_terms: list[str], regression_type: str, levels: list[str]) -> None:
    """写 R 复现代码：多分类用 nnet::multinom，有序用 MASS::polr。"""
    q = lambda s: f"`{s}`"  # noqa: E731
    keep = [c for c in dict.fromkeys([y, *all_terms]) if c in data.columns]
    path_data = res.run.dir / f"{res.run.run_id}_data.csv"
    data[keep].to_csv(path_data, index=False, encoding="utf-8-sig")

    rhs = " + ".join(q(t) for t in entered) if entered else "1"
    if regression_type == "multinomial":
        lines = ["# 多分类 logistic：系数为相对参考类别的 log RRR，exp() 后是 RRR（不是 OR）",
                 "library(nnet)",
                 f'd <- read.csv("{path_data.name}", check.names = FALSE, fileEncoding = "UTF-8-BOM")',
                 f'd[["{y}"]] <- relevel(factor(d[["{y}"]]), ref = "{levels[0]}")',
                 f"m <- multinom({q(y)} ~ {rhs}, data = d)",
                 "exp(coef(m)); exp(confint(m))"]
    else:
        lines = ["# 有序 logistic（比例优势）：exp(β) 为累积 OR",
                 "library(MASS)",
                 f'd <- read.csv("{path_data.name}", check.names = FALSE, fileEncoding = "UTF-8-BOM")',
                 f'd[["{y}"]] <- factor(d[["{y}"]], levels = c('
                 + ", ".join(f'"{lv}"' for lv in levels) + '), ordered = TRUE)',
                 f"m <- polr({q(y)} ~ {rhs}, data = d, Hess = TRUE)",
                 "exp(cbind(OR = coef(m), confint(m)))"]
    path = res.run.dir / "analysis.R"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    res.add_metric("r_code", str(path))
    res.add_text(f"R 复现代码：{path.name}（配套数据 {path_data.name}）。")


def _export(res: Result, export) -> None:
    exports = parse_exports(export)
    if not exports:
        return
    from ._docx_table import write_docx_table
    from ._xlsx_table import write_xlsx_table

    files: list[str] = []
    # contrasts 是多分类的唯一结论载体：只导汇总表的话，
    # 编辑拿到 Word 看不到"哪个对比显著"
    for key in ("uni_multivar", "contrasts", "multi_level", "multi_model_levels"):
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
                                              title="表 Logistic 回归")))
    if files:
        res.add_metric("files", files)
