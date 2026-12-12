"""线性回归：系数表（β、95%CI、P、标准化 β、VIF）+ 残差诊断。

为什么不用 statsmodels
--------------------
医院内网装机时 statsmodels 常因依赖链装不上（它拖 patsy）。这里用 numpy 的
最小二乘 + scipy 的 t 分布自己算，公式公开、结果可与 R 的 ``lm`` 对齐，
依赖只剩 numpy/scipy。

列线（categorical）自动独热编码，参考水平取排序后的第一个，并在表里注明。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats as st

from ..core.config import RunContext
from ..core.io import fmt_p
from ..core.result import Result
from ..core.validate import numeric_frame, require_columns


def design_matrix(
    df: pd.DataFrame, xs: list[str], categorical: list[str] | None = None
) -> tuple[np.ndarray, list[str], dict]:
    """构造带截距的设计矩阵，返回 (X, 列名, 参考水平说明)。"""
    # 显式声明的分类列 + 所有非数值列，统一按分类处理（避免字符串列被当数值转换）
    declared = [c for c in (categorical or []) if c in xs]
    auto = [
        c for c in xs
        if c not in declared and not pd.api.types.is_numeric_dtype(df[c])
    ]
    categorical = declared + auto
    numeric = [c for c in xs if c not in categorical]
    refs: dict[str, str] = {}

    parts: list[np.ndarray] = [np.ones((len(df), 1))]
    names: list[str] = ["(截距)"]

    if numeric:
        num = numeric_frame(df, numeric).to_numpy(dtype=float)
        parts.append(num)
        names += numeric

    for c in categorical:
        s = df[c].astype("string")
        levels = sorted(s.dropna().unique().tolist())
        refs[c] = str(levels[0])
        for lv in levels[1:]:
            parts.append((s == lv).astype(float).to_numpy().reshape(-1, 1))
            names.append(f"{c}={lv}")

    X = np.hstack(parts)
    return X, names, refs


def vif_table(X: np.ndarray, names: list[str]) -> list[dict]:
    """方差膨胀因子（只对数值自变量；含截距列会失真，故跳过第 0 列）。

    共线是"静默错误"里最坏的一种：完全共线时系数还能算出来（伪逆），
    两个变量都"显著"，读者无法察觉。VIF>10 就要提示。

    子回归必须带截距：不带时残差平方和可能大于总平方和，r2_j 变负数，
    VIF 会算出 0.67 这种数学上不可能的值（实测踩过）。
    """
    rows: list[dict] = []
    num_idx = [i for i, nm in enumerate(names) if i > 0 and "=" not in nm]
    if len(num_idx) < 2:
        return rows
    sub = X[:, num_idx]
    for j, i in enumerate(num_idx):
        other = np.delete(sub, j, axis=1)
        other = np.column_stack([np.ones(len(other)), other])
        b, *_ = np.linalg.lstsq(other, sub[:, j], rcond=None)
        r = sub[:, j] - other @ b
        ss_r = float(r @ r)
        ss_t = float(((sub[:, j] - sub[:, j].mean()) ** 2).sum())
        r2_j = 1 - ss_r / ss_t if ss_t > 0 else 0.0
        rows.append({
            "变量": names[i],
            "VIF": round(1 / (1 - r2_j), 2) if r2_j < 1 else float("inf"),
        })
    return rows



def ols(
    df: pd.DataFrame,
    y: str,
    xs: list[str],
    run: RunContext | None = None,
    categorical: list[str] | None = None,
    plot: bool = True,
) -> Result:
    """普通最小二乘回归。

    会自动剔除含缺失的行（并报告剔除数量），不做事先插补——插补策略应显式选择。
    """
    cols = list(dict.fromkeys([y, *xs]))
    require_columns(df, cols, "线性回归")
    data = df[cols].dropna()
    dropped = len(df) - len(data)
    if len(data) < len(xs) + 3:
        raise ValueError(f"有效样本 {len(data)} 例过少（自变量 {len(xs)} 个）")

    X, names, refs = design_matrix(data, xs, categorical)
    yv = pd.to_numeric(data[y], errors="coerce").to_numpy(dtype=float)
    mask = np.isfinite(yv) & np.isfinite(X).all(axis=1)
    X, yv = X[mask], yv[mask]
    n, k = X.shape

    xtx_inv = np.linalg.pinv(X.T @ X)
    beta = xtx_inv @ X.T @ yv
    resid = yv - X @ beta
    dof = max(n - k, 1)
    sigma2 = float(resid @ resid) / dof
    se = np.sqrt(np.maximum(np.diag(xtx_inv) * sigma2, 0))
    tval = np.divide(beta, se, out=np.full_like(beta, np.nan), where=se > 0)
    pval = 2 * st.t.sf(np.abs(tval), dof)
    tcrit = st.t.ppf(0.975, dof)

    # 标准化 β：仅对数值自变量有意义
    y_sd = yv.std(ddof=1)
    std_beta = []
    for i, name in enumerate(names):
        if name == "(截距)" or "=" in name:
            std_beta.append(np.nan)
        else:
            xcol = X[:, i]
            std_beta.append(float(beta[i] * xcol.std(ddof=1) / y_sd) if y_sd > 0 else np.nan)

    table = pd.DataFrame({
        "变量": names,
        "β": beta,
        "SE": se,
        "t": tval,
        "P值": [fmt_p(float(p)) for p in pval],
        "95%CI下限": beta - tcrit * se,
        "95%CI上限": beta + tcrit * se,
        "标准化β": std_beta,
    })

    # 模型整体
    ss_res = float(resid @ resid)
    ss_tot = float(((yv - yv.mean()) ** 2).sum())
    r2 = 1 - ss_res / ss_tot if ss_tot > 0 else float("nan")
    adj_r2 = 1 - (1 - r2) * (n - 1) / dof if np.isfinite(r2) else float("nan")
    f_stat = ((ss_tot - ss_res) / (k - 1)) / (ss_res / dof) if k > 1 and ss_res > 0 else np.nan
    f_p = float(st.f.sf(f_stat, k - 1, dof)) if np.isfinite(f_stat) else np.nan

    vif_rows = vif_table(X, names)

    res = Result.create("线性回归 OLS", run, n=int(n), n_predictors=k - 1)
    res.add_table("coef", table.round(4))
    if vif_rows:
        res.add_table("vif", pd.DataFrame(vif_rows))
        high = [v["变量"] for v in vif_rows if v["VIF"] > 10]
        if high:
            res.warn(f"存在共线性（VIF>10）：{high}，建议合并或剔除后再建模")
    res.add_metric("r2", float(r2))
    res.add_metric("adj_r2", float(adj_r2))
    res.add_metric("f", float(f_stat) if np.isfinite(f_stat) else None)
    res.add_metric("f_p", fmt_p(float(f_p)) if np.isfinite(f_p) else None)
    res.add_metric("n_dropped", int(dropped))
    if refs:
        res.add_metric("reference_levels", refs)
        res.add_text("分类变量参考水平：" + "；".join(f"{k}={v}" for k, v in refs.items()))
    if dropped:
        res.warn(f"因缺失剔除 {dropped} 行（{dropped/len(df):.1%}）")

    if plot:
        from .forest import forest_plot

        rows_f = []
        for i in range(len(table)):
            r = table.iloc[i]
            nm = str(r["变量"]).strip()
            if nm in ("(截距)", "Intercept", "截距", "常数项"):
                continue
            try:
                est_v = float(r["β"])
                lo_v, hi_v = float(r["95%CI下限"]), float(r["95%CI上限"])
            except (TypeError, ValueError):
                continue
            if not np.isfinite([est_v, lo_v, hi_v]).all():
                continue
            row_f = {"label": nm, "est": est_v, "lo": lo_v, "hi": hi_v}
            if i < len(pval) and np.isfinite(pval[i]):
                row_f["p"] = float(pval[i])
            rows_f.append(row_f)
        if len(rows_f) >= 2:
            forest_plot(rows_f, unit="β", title="线性回归（β 与 95%CI）",
                        label="forest_beta", res=res, digits=3)

        # 残差诊断：线性回归最常被审稿人追问的就是"线性、等方差、正态"三件事，
        # 只有森林图看不出这些假设是否成立
        try:
            from scipy import stats as _st

            from ..core.io import style

            plt = style()
            fitted = X @ beta
            fig, axs = plt.subplots(1, 2, figsize=(7.2, 3.2))
            axs[0].scatter(fitted, resid, s=9, alpha=0.7, color="#3B6FB6", lw=0)
            axs[0].axhline(0, ls="--", lw=0.9, color="#8C8C8C")
            axs[0].set_xlabel("拟合值")
            axs[0].set_ylabel("残差")
            axs[0].set_title("残差 vs 拟合值（看异方差与非线性）", fontsize=9)
            _st.probplot(resid, dist="norm", plot=axs[1])
            axs[1].set_title("残差 Q-Q（看正态性）", fontsize=9)
            axs[1].set_xlabel("理论分位数")
            axs[1].set_ylabel("样本分位数")
            fig.tight_layout()
            res.add_figure(fig, "diag_resid")
            try:
                fig.savefig(res.run.figure_path("diag_resid.pdf"), bbox_inches="tight")
            except Exception:  # noqa: BLE001
                pass
            plt.close(fig)
        except Exception as exc:  # noqa: BLE001
            res.warn(f"残差诊断图未生成：{type(exc).__name__}")

    res.save()
    return res
