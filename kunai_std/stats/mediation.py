"""中介分析：暴露 → 中介变量 → 结局，拆解"直接效应"与"间接效应"。

要回答的问题
------------
"CRP 升高导致预后变差，是因为它通过肾功能恶化起作用，还是本身就有独立作用？"
中介分析把总效应拆成：

* **ACME（间接效应）** = a × b：暴露 → 中介 → 结局这一段
* **ADE（直接效应）** = c′：控制中介后暴露仍保留的效应
* **总效应** c = ACME + ADE（线性模型严格成立）
* **中介比例** = ACME / c

三套检验，缺一不可
------------------
1. **逐步法（Baron-Kenny）**：a、b、c′ 三个系数是否显著——直观但功效低
2. **Sobel 检验**：``z = ab / √(a²se_b² + b²se_a²)``——假设 ab 正态，偏保守
3. **Bootstrap 百分位 CI**：目前公认首选（Preacher & Hayes），不依赖正态假设

实现边界
--------
* 连续中介 + 连续结局：标准线性中介，效应可加，结果最可靠
* 连续中介 + 二分类结局（logistic）：ACME 在对数优势尺度上，**不能**直接解释为比例；
  结局发生率较高（>10%）时比例中介会失真，本模块会明确告警
* 暂不支持"分类中介"（需 counterfactual 框架，容易给出错误结论，宁可不做）
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats as st

from ..core.config import RunContext
from ..core.io import fmt_p, p_stars, style
from ..core.result import Result
from ..core.validate import coerce_binary, require_columns
from .linear import design_matrix
from .logistic import logit_fit


def _ols(y: np.ndarray, X: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    resid = y - X @ beta
    dof = max(len(y) - X.shape[1], 1)
    sigma2 = float(resid @ resid) / dof
    se = np.sqrt(np.maximum(np.diag(np.linalg.pinv(X.T @ X)) * sigma2, 0))
    return beta, se


def _paths(data: pd.DataFrame, exposure: str, mediator: str, outcome: str,
           cov: list[str], family: str) -> dict:
    """估计 a、b、c、c′ 四条路径。"""
    Xa, na, _ = design_matrix(data, [exposure] + cov)
    Xb, nb, _ = design_matrix(data, [exposure, mediator] + cov)
    ya = data[mediator].to_numpy(dtype=float)
    a_beta, a_se = _ols(ya, Xa)
    ia, ib = na.index(exposure), nb.index(mediator)
    ie = nb.index(exposure)

    if family == "linear":
        yv = data[outcome].to_numpy(dtype=float)
        b_beta, b_se = _ols(yv, Xb)
        c_beta, c_se = _ols(yv, Xa)
    else:
        yv = coerce_binary(data[outcome], outcome).astype(float).to_numpy()
        fit_b = logit_fit(Xb, yv)
        fit_c = logit_fit(Xa, yv)
        b_beta, b_se = fit_b["beta"], fit_b["se"]
        c_beta, c_se = fit_c["beta"], fit_c["se"]

    return {
        "a": float(a_beta[ia]), "se_a": float(a_se[ia]),
        "b": float(b_beta[ib]), "se_b": float(b_se[ib]),
        "c_prime": float(b_beta[ie]), "se_c_prime": float(b_se[ie]),
        "c": float(c_beta[ia]), "se_c": float(c_se[ia]),
        # 完整系数，供界面的三张回归结果表使用
        "names_a": na, "beta_a": a_beta, "se_all_a": a_se,
        "names_b": nb, "beta_b": b_beta, "se_all_b": b_se,
        "beta_c": c_beta, "se_all_c": c_se,
    }


def mediation_analysis(
    df: pd.DataFrame,
    exposure: str,
    mediator: str,
    outcome: str,
    covariates: list[str] | None = None,
    run: RunContext | None = None,
    family: str = "linear",
    n_boot: int = 1000,
    seed: int = 42,
    exposure_level: str | None = None,
    digits: int = 4,
    plot: bool = True,
    title: str | None = None,
    dpi: int = 300,
    fmt: str = "png",
    export=None,
) -> Result:
    """中介分析主入口。

    参数
    ----
    exposure
        暴露变量（二分类或连续）。二分类须为 0/1 或 是/否。
    mediator
        中介变量（连续）。
    outcome
        结局（``family="linear"`` 连续；``"logistic"`` 二分类）。
    exposure_level
        二分类暴露的参照水平；默认按 0/1 编码，暴露项即"1 vs 0"。
    n_boot
        Bootstrap 次数（建议 ≥1000；设为 0 只做 Sobel）。
    """
    cov = list(dict.fromkeys(covariates or []))
    require_columns(df, [exposure, mediator, outcome, *cov], "中介分析")
    data = df[[exposure, mediator, outcome, *cov]].copy()
    data[mediator] = pd.to_numeric(data[mediator], errors="coerce")
    if pd.api.types.is_numeric_dtype(data[exposure]) and set(
            pd.unique(data[exposure].dropna())) <= {0, 1}:
        data[exposure] = data[exposure].astype(float)
    elif not pd.api.types.is_numeric_dtype(data[exposure]):
        data[exposure] = coerce_binary(data[exposure], exposure).astype(float)
    if family == "linear":
        data[outcome] = pd.to_numeric(data[outcome], errors="coerce")
    else:
        data[outcome] = coerce_binary(data[outcome], outcome).astype(float)
    data = data.dropna()
    if len(data) < 30:
        raise ValueError(f"完整样本仅 {len(data)} 例，中介分析至少需要 30 例")

    p0 = _paths(data, exposure, mediator, outcome, cov, family)
    acme = p0["a"] * p0["b"]
    ade = p0["c_prime"]
    total = p0["c"]
    prop = acme / total if total not in (0, np.nan) and abs(total) > 1e-12 else float("nan")
    sobel_se = float(np.sqrt(p0["a"] ** 2 * p0["se_b"] ** 2 + p0["b"] ** 2 * p0["se_a"] ** 2))
    sobel_z = acme / sobel_se if sobel_se > 0 else float("nan")
    sobel_p = float(2 * st.norm.sf(abs(sobel_z)))

    res = Result.create("中介分析", run, n=int(len(data)), family=family, n_boot=int(n_boot))
    def eff_table(p: dict) -> pd.DataFrame:
        rows = [
            ("a：暴露→中介", p["a"], p["se_a"]),
            ("b：中介→结局（控制暴露）", p["b"], p["se_b"]),
            ("c′：直接效应（控制中介）", p["c_prime"], p["se_c_prime"]),
            ("c：总效应（不控制中介）", p["c"], p["se_c"]),
        ]
        return pd.DataFrame([{
            "路径": n, "系数": round(v, 4), "SE": round(se, 4),
            "95%CI": f"{v - 1.96 * se:.4f}–{v + 1.96 * se:.4f}",
            "P值": fmt_p(float(2 * st.norm.sf(abs(v / se)))) if se > 0 else "-",
        } for n, v, se in rows])

    res.add_table("paths", eff_table(p0))

    # 界面三个页签：① 暴露→中介 ② 暴露→结局 ③ 暴露+中介→结局
    def _reg_table(names: list[str], beta: np.ndarray, se: np.ndarray,
                   label: str) -> pd.DataFrame:
        rows = []
        for i, nm in enumerate(names):
            if i == 0:
                continue
            b, s_ = float(beta[i]), float(se[i])
            z = b / s_ if s_ > 0 else float("nan")
            pv = float(2 * st.norm.sf(abs(z))) if np.isfinite(z) else float("nan")
            rows.append({
                "变量": nm,
                ("β" if family == "linear" else "log OR"): round(b, digits),
                "SE": round(s_, digits),
                "P值": fmt_p(pv) + p_stars(pv) if np.isfinite(pv) else "-",
            })
        return pd.DataFrame(rows)

    res.add_table("reg_a", _reg_table(p0["names_a"], p0["beta_a"], p0["se_all_a"], "a"))
    res.add_table("reg_c", _reg_table(p0["names_a"], p0["beta_c"], p0["se_all_c"], "c"))
    res.add_table("reg_bc", _reg_table(p0["names_b"], p0["beta_b"], p0["se_all_b"], "bc"))
    res.add_text(
        "三张回归表对应界面的三个页签：reg_a（暴露→中介）、reg_c（暴露→结局，不含中介）、"
        "reg_bc（暴露+中介→结局）。中介比例 = a×b / c，仅在线性模型下可加；"
        "二分类结局的 logOR 不能直接相减，比例只作参考。"
    )

    boot_acme, boot_ade, boot_prop = [], [], []
    if n_boot and n_boot > 0:
        rng = np.random.default_rng(seed)
        for _ in range(int(n_boot)):
            idx = rng.integers(0, len(data), len(data))
            d = data.iloc[idx]
            try:
                pb = _paths(d, exposure, mediator, outcome, cov, family)
            except Exception:  # pragma: no cover
                continue
            boot_acme.append(pb["a"] * pb["b"])
            boot_ade.append(pb["c_prime"])
            if abs(pb["c"]) > 1e-12:
                boot_prop.append(pb["a"] * pb["b"] / pb["c"])

    def ci(vals: list[float]) -> tuple[float, float]:
        if len(vals) < 20:
            return float("nan"), float("nan")
        return float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))

    lo_a, hi_a = ci(boot_acme)
    lo_d, hi_d = ci(boot_ade)
    lo_p, hi_p = ci(boot_prop)
    effects = pd.DataFrame([
        {"效应": "ACME（间接效应 a×b）", "估计值": round(acme, 4),
         "Bootstrap 95%CI": ("-" if not np.isfinite(lo_a) else f"{lo_a:.4f}–{hi_a:.4f}"),
         "Sobel P": fmt_p(sobel_p) + p_stars(sobel_p)},
        {"效应": "ADE（直接效应 c′）", "估计值": round(ade, 4),
         "Bootstrap 95%CI": ("-" if not np.isfinite(lo_d) else f"{lo_d:.4f}–{hi_d:.4f}"),
         "Sobel P": "-"},
        {"效应": "总效应 c", "估计值": round(total, 4), "Bootstrap 95%CI": "-", "Sobel P": "-"},
        {"效应": "中介比例 ACME/c", "估计值": (f"{prop:.1%}" if prop == prop else "-"),
         "Bootstrap 95%CI": ("-" if not np.isfinite(lo_p) else f"{lo_p:.1%}–{hi_p:.1%}"),
         "Sobel P": "-"},
    ])
    res.add_table("effects", effects)
    res.add_metric("acme", round(acme, 4))
    res.add_metric("ade", round(ade, 4))
    res.add_metric("proportion_mediated", None if prop != prop else round(float(prop), 4))
    res.add_metric("sobel_p", fmt_p(sobel_p))

    res.add_text(
        f"间接效应 a×b={acme:.4f}（Bootstrap 95%CI "
        + ("无法估计" if not np.isfinite(lo_a) else f"{lo_a:.4f}–{hi_a:.4f}")
        + f"），直接效应 c′={ade:.4f}，总效应 c={total:.4f}，"
        f"中介比例 {prop:.1%}；Sobel P={fmt_p(sobel_p)}。"
        if prop == prop else
        f"间接效应 a×b={acme:.4f}，直接效应 c′={ade:.4f}，总效应 c={total:.4f}，Sobel P={fmt_p(sobel_p)}。"
    )
    res.add_text(
        "以 Bootstrap 百分位 CI 是否跨 0 作为间接效应是否显著的判据（首选）；"
        "Sobel 检验仅作参考。"
    )
    if family == "logistic":
        prev = float(coerce_binary(data[outcome], outcome).mean())
        res.warn(
            f"二分类结局（发生率 {prev:.1%}）：ACME 在对数优势尺度，"
            "不能直接读作'中介了 x%'；发生率>10% 时比例中介会偏离，建议改用连续结局或报告 OR 分解"
        )
    if p0["a"] * p0["b"] * p0["c"] < 0:
        res.warn("间接效应与总效应方向相反（抑制效应），中介比例无实际意义，不要报百分比")

    if plot:
        plt = style()
        _plot_path_diagram(plt, (exposure, mediator, outcome), p0, prop,
                           title=title, dpi=dpi, fmt=fmt, res=res)
    if plot and np.isfinite(lo_a) and np.isfinite(hi_a):
        plt = style()
        fig, ax = plt.subplots(figsize=(5.4, 4.0))
        ax.bar(["间接效应\nACME", "直接效应\nADE"], [acme, ade],
               color=["#eb2f96", "#2f54eb"], width=0.55)
        ax.errorbar([0, 1], [acme, ade],
                    yerr=[[acme - lo_a, ade - lo_d], [hi_a - acme, hi_d - ade]],
                    fmt="none", ecolor="black", capsize=6, lw=1.2)
        ax.axhline(0, color="black", lw=0.8)
        ax.set_ylabel("效应（原尺度）")
        ax.set_title(f"中介效应分解（中介比例 {prop:.0%}）" if prop == prop else "中介效应分解")
        key = "mediation" if fmt == "png" else f"mediation.{fmt}"
        res.add_figure(fig, key, dpi=dpi)
        plt.close(fig)

    _export_mediation(res, export)
    res.save()
    return res


def _plot_path_diagram(plt, names, p, prop, title=None, dpi=300, fmt="png", res=None) -> None:
    """中介路径图（X→M→Y + 直接/总效应），论文里最常见的那张图。

    版式要点：方框里只放变量名，角色（暴露/中介/结局）用上方小灰字，否则列名本身
    就叫"暴露"时会出现"暴露 / 暴露"两行重复；直接效应与总效应两条水平箭头分层放，
    标签各在自己那一侧，互不压线。
    """
    from matplotlib.patches import FancyArrowPatch, Rectangle

    fig, ax = plt.subplots(figsize=(7.2, 4.2))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 6.8)
    ax.axis("off")

    def box(x, y, name, role, color="#2f54eb"):
        ax.add_patch(Rectangle((x - 1.15, y - 0.5), 2.3, 1.0, facecolor="white",
                               edgecolor=color, lw=1.4, zorder=2))
        ax.text(x, y, name, ha="center", va="center", fontsize=10, zorder=3)
        ax.text(x, y + 0.62, role, ha="center", va="bottom", fontsize=7.5, color="#8c8c8c")

    def arrow(x1, y1, x2, y2, color="#262626", ls="-"):
        ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>",
                                     mutation_scale=13, lw=1.4, color=color,
                                     linestyle=ls, shrinkA=2, shrinkB=2, zorder=1))

    box(1.35, 2.4, names[0], "暴露")
    box(5.0, 5.0, names[1], "中介", color="#722ed1")
    box(8.65, 2.4, names[2], "结局")

    arrow(2.35, 2.75, 4.15, 4.65)
    ax.text(3.25, 3.95, f"a = {p['a']:.3f}", ha="right", va="center", fontsize=9)
    arrow(5.85, 4.65, 7.65, 2.75)
    ax.text(6.75, 3.95, f"b = {p['b']:.3f}", ha="left", va="center", fontsize=9)

    arrow(2.55, 1.35, 7.45, 1.35, color="#eb2f96")
    ax.text(5.0, 1.55, f"直接效应 c′ = {p['c_prime']:.3f}", ha="center", va="bottom",
            fontsize=9, color="#eb2f96")
    arrow(1.35, 0.55, 8.65, 0.55, color="#8c8c8c", ls=":")
    ax.text(5.0, 0.25, f"总效应 c = {p['c']:.3f}", ha="center", va="top",
            fontsize=9, color="#8c8c8c")

    ax.set_title(title or
                 ("中介路径图（中介比例 {:.0%}）".format(prop) if prop == prop else "中介路径图"),
                 fontsize=11)
    key = "path_diagram" if fmt == "png" else f"path_diagram.{fmt}"
    if res is not None:
        res.add_figure(fig, key, dpi=dpi)
    plt.close(fig)


def _export_mediation(res: Result, export) -> None:
    from .common import parse_exports

    exports = parse_exports(export)
    if not exports:
        return
    from ._docx_table import write_docx_table
    from ._xlsx_table import write_xlsx_table

    plans = [("paths", "表 中介分析各路径系数"),
             ("effects", "表 效应分解（ACME / ADE / 总效应 / 中介比例）")]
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
