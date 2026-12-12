"""倾向性评分匹配（PSM）：观察性研究里控制混杂的常规手段。

流程与判定标准
--------------
1. 用 logistic 回归估计倾向性评分（PS）
2. 在 logit(PS) 尺度上做 1:1 最近邻匹配，卡钳 = 0.2 × SD(logit PS)（Rosenbaum 惯例）
3. 用 **SMD**（标准化均数差）判断均衡性：**<0.1 视为均衡**，不用 P 值
   —— 匹配后的 P 值受样本量影响，样本少时"P>0.05"不代表均衡

输出：匹配后数据 + 匹配前后均衡性表 + 被丢弃例数（必须写进论文流程图）。
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..core.config import RunContext
from ..core.io import style
from ..core.result import Result
from ..core.validate import coerce_binary, require_columns
from .common import is_continuous, parse_exports, smd_binary, smd_continuous
from .linear import design_matrix
from .logistic import logit_fit, predict_proba


def _smd_table(df: pd.DataFrame, treat: str, covariates: list[str]) -> pd.DataFrame:
    """逐变量的标准化均数差（分类变量按**每个水平**算）。

    只比"众数占比"是不够的：某三水平变量在两组分别占 (1/3,1/3,1/3) 与 (2/3,1/3,0)，
    众数都是第一水平、占比差为 1/3 看着还好，但第三水平整整差了 1/3 却被漏掉。
    逐水平算 SMD（并保留水平名）才能直接画 Love 图。
    """
    g1 = df[df[treat] == 1]
    g0 = df[df[treat] == 0]
    rows = []
    for c in covariates:
        if is_continuous(df[c]):
            smd = smd_continuous(g1[c], g0[c])
            rows.append({"变量": c, "类型": "连续", "SMD": round(smd, 4) if smd == smd else None})
            continue
        levels = sorted(df[c].astype("string").dropna().unique().tolist())
        # 二分类只报非参照那一水平：两个水平的 |SMD| 完全相等，都列出来是重复，
        # Love 图上还会出现两个重叠点。三水平以上才逐水平全报（否则会漏掉分布差异）
        use = levels[1:] if len(levels) == 2 else levels
        for lv in use:
            p1 = float((g1[c].astype("string") == lv).mean())
            p0 = float((g0[c].astype("string") == lv).mean())
            rows.append({"变量": f"{c}={lv}", "类型": "分类",
                         "SMD": round(smd_binary(p1, p0), 4)})
    return pd.DataFrame(rows)


def psm(
    df: pd.DataFrame,
    treat: str,
    covariates: list[str],
    run: RunContext | None = None,
    caliper: float = 0.2,
    ratio: int = 1,
    seed: int = 42,
    title: str | None = None,
    dpi: int = 300,
    fmt: str = "png",
    export=None,
    plot: bool = True,
) -> Result:
    """执行 PSM 并输出均衡性诊断。

    参数
    ----
    treat
        处理/暴露变量（0/1）。例如"是否接受某术式"。
    covariates
        用于计算倾向性评分的混杂因素。分类变量会自动独热编码。
    caliper
        卡钳宽度（以 logit PS 的标准差为单位），0.2 为通用惯例。
    ratio
        匹配比（1 = 1:1）。>1 时按最近邻依次取。
    """
    require_columns(df, [treat, *covariates], "PSM")
    data = df.copy()
    raw_treat = data[treat].astype("string")
    data[treat] = coerce_binary(data[treat], treat).astype("Int64")
    # 协变量也要一起剔缺失：只剔处理组的话，X 里残留 NaN，
    # logit_fit 会报 "SVD did not converge"，用户完全看不出是缺失值导致。
    data = data.dropna(subset=[treat, *covariates])
    # dropna 之后 index 变短，raw_treat 必须跟着对齐 —— 否则后面
    # raw_treat[pos] 会报 "Unalignable boolean Series"（只在协变量有缺失时触发，
    # 没有缺失的示例数据永远发现不了）
    raw_treat = raw_treat.loc[data.index]
    n0, n1 = int((data[treat] == 0).sum()), int((data[treat] == 1).sum())
    if min(n0, n1) < 10:
        raise ValueError(f"两组样本过少（{n0} vs {n1}），PSM 结果不可靠")

    X, names, refs = design_matrix(data, covariates)
    y = data[treat].astype(float).to_numpy()
    fit = logit_fit(X, y)
    ps = predict_proba(X, fit["beta"])
    data = data.assign(_ps=ps, _lps=np.log(np.clip(ps, 1e-6, 1 - 1e-6) / (1 - np.clip(ps, 1e-6, 1 - 1e-6))))

    cal = caliper * float(np.std(data["_lps"].to_numpy(), ddof=1))
    treated = data[data[treat] == 1].sort_values("_lps")
    control = data[data[treat] == 0].copy()
    used: set = set()
    pairs = []
    for idx, row in treated.iterrows():
        pool = control[~control.index.isin(used)]
        if pool.empty:
            break
        dist = (pool["_lps"] - row["_lps"]).abs()
        near = dist.nsmallest(ratio)
        picked = near[near <= cal]
        if picked.empty:
            continue
        for cidx in picked.index:
            used.add(cidx)
            pairs.append((idx, cidx))

    if not pairs:
        raise ValueError(f"卡钳 {cal:.3f} 内没有可匹配对，请放宽 caliper 或换协变量")

    matched_idx = [i for pair in pairs for i in pair]
    matched = data.loc[matched_idx].copy()

    before = _smd_table(data, treat, covariates).rename(columns={"SMD": "SMD_匹配前"})
    after = _smd_table(matched, treat, covariates).rename(columns={"SMD": "SMD_匹配后"})
    balance = before.merge(after, on=["变量", "类型"], how="left")
    balance["均衡"] = balance["SMD_匹配后"].apply(
        lambda v: "是" if v is not None and v == v and v < 0.1 else "否"
    )

    # 暴露列常写成 AVF/CVC、男/女这种中文标签；coerce_binary 会按出现顺序编码，
    # 报告里只写"处理组"读者不知道是哪一组，这里把原始标签找回来
    pos = data[treat] == 1
    lab1 = str(raw_treat[pos].dropna().unique()[0]) if pos.any() else "1"
    lab0 = str(raw_treat[~pos].dropna().unique()[0]) if (~pos).any() else "0"
    name1 = f"处理组（{lab1}）" if lab1 not in ("1", "1.0") else "处理组"
    name0 = f"对照组（{lab0}）" if lab0 not in ("0", "0.0") else "对照组"

    res = Result.create("倾向性评分匹配 PSM", run,
                        n_before=int(len(data)), n_matched=int(len(matched)),
                        ratio=ratio, caliper=caliper)
    res.add_table("balance", balance)
    res.add_table("matched_data", matched.drop(columns=["_ps", "_lps"], errors="ignore"))
    m1 = int((matched[treat] == 1).sum())
    m0 = int((matched[treat] == 0).sum())
    res.add_metric("treat_positive_label", lab1)
    res.add_metric("treat_reference_label", lab0)
    res.add_metric("n_treated_before", n1)
    res.add_metric("n_control_before", n0)
    res.add_metric("n_treated_matched", m1)
    res.add_metric("n_control_matched", m0)
    # 流程图要分别写"处理组剔除 n、对照组剔除 n"，只给合计是不够的
    res.add_metric("n_treated_dropped", n1 - m1)
    res.add_metric("n_control_dropped", n0 - m0)
    res.add_metric("n_dropped", int(len(data) - len(matched)))
    res.add_metric("caliper_logit", round(cal, 4))
    smd_b = pd.to_numeric(balance["SMD_匹配前"], errors="coerce")
    smd_a = pd.to_numeric(balance["SMD_匹配后"], errors="coerce")
    ratio_actual = round(m1 / max(m0, 1), 3)
    res.add_metric("ratio_actual", ratio_actual)
    if ratio > 1 and ratio_actual < ratio - 0.01:
        res.warn(f"要求 {ratio}:1，实际只匹配到 {ratio_actual:g}:1 —— 卡钳内可用的对照不够。"
                 f"要么放宽 caliper，要么接受 1:1；提高匹配比会让匹配质量下降，需同时看 SMD")
    res.add_metric("max_smd_before", round(float(smd_b.max()), 4))
    res.add_metric("max_smd_after", round(float(smd_a.max()), 4))
    res.add_metric("mean_smd_before", round(float(smd_b.mean()), 4))
    res.add_metric("mean_smd_after", round(float(smd_a.mean()), 4))
    bad = balance.loc[balance["均衡"] == "否", "变量"].tolist()
    res.add_metric("n_imbalanced_after", len(bad))
    if bad:
        res.warn(f"匹配后仍有变量 SMD≥0.1：{bad}（可考虑放宽卡钳、加协变量或改用加权）")
    res.add_text(
        f"匹配前 {len(data)} 例（{name1} {n1} 例、{name0} {n0} 例），"
        f"匹配后 {len(matched)} 例（{m1} vs {m0}），"
        f"处理组剔除 {n1 - m1} 例、对照组剔除 {n0 - m0} 例；"
        f"卡钳={caliper_text(cal)}。均衡性以 SMD<0.1 判定，不看 P 值。"
    )
    res.add_text(
        "匹配后仍应报告全部协变量的 SMD（Love 图），而不是只报原来不平衡的那几个；"
        "只挑改善的变量报，等于事后选择。"
    )

    if plot:
        plt = style()
        _plot_love(plt, balance, title=title, dpi=dpi, fmt=fmt, res=res)
        _plot_ps_dist(plt, data, matched, treat, dpi=dpi, fmt=fmt, res=res)

    _export_balance(res, export)
    res.save()
    return res


def _plot_love(plt, balance: pd.DataFrame, title, dpi, fmt, res) -> None:
    """Love 图：匹配前后 SMD 对比，0.1 处虚线为均衡阈值。"""
    names = balance["变量"].tolist()
    before = pd.to_numeric(balance["SMD_匹配前"], errors="coerce").to_numpy(float)
    after = pd.to_numeric(balance["SMD_匹配后"], errors="coerce").to_numpy(float)
    y = np.arange(len(names))[::-1]
    fig, ax = plt.subplots(figsize=(5.4, max(2.6, 0.34 * len(names) + 1.5)))
    for i in range(len(names)):
        if np.isfinite(before[i]) and np.isfinite(after[i]):
            ax.plot([before[i], after[i]], [y[i], y[i]], color="#d9d9d9", lw=1, zorder=2)
    ax.scatter(before, y, s=30, color="#bfbfbf", label="匹配前", zorder=3)
    ax.scatter(after, y, s=30, color="#2f54eb", label="匹配后", zorder=4)
    ax.axvline(0.1, ls="--", color="#eb2f96", lw=1.1)
    # 阈值标注放在底部轴内侧，放顶部会顶到标题
    ax.set_ylim(-0.8, len(names) - 0.2)
    ax.text(0.1, -0.75, "0.1", color="#eb2f96", fontsize=8, ha="left", va="bottom")
    ax.set_yticks(y, names, fontsize=8.5)
    ax.set_xlabel("标准化均数差（SMD）")
    ax.set_title(title or "匹配前后协变量均衡性（Love 图）", fontsize=10.5)
    ax.grid(ls=":", color="#ededed", axis="x")
    ax.set_axisbelow(True)
    ax.legend(frameon=False, fontsize=8.5, loc="lower right")
    key = "love_plot" if fmt == "png" else f"love_plot.{fmt}"
    res.add_figure(fig, key, dpi=dpi)
    plt.close(fig)


def _plot_ps_dist(plt, data, matched, treat: str, dpi, fmt, res) -> None:
    """倾向评分的分布（匹配前/后），用来看共同支持区间。"""
    fig, axes = plt.subplots(1, 2, figsize=(7.6, 2.9), sharex=True, sharey=True)
    for ax, d, tag in ((axes[0], data, "匹配前"), (axes[1], matched, "匹配后")):
        for val, col, lab in ((1, "#eb2f96", "处理组"), (0, "#2f54eb", "对照组")):
            v = d.loc[d[treat] == val, "_ps"].to_numpy(float)
            if v.size:
                ax.hist(v, bins=20, range=(0, 1), alpha=0.55, color=col, label=lab,
                        density=True)
        ax.set_title(tag, fontsize=10)
        ax.set_xlabel("倾向性评分")
        ax.grid(ls=":", color="#ededed")
        ax.set_axisbelow(True)
    axes[0].set_ylabel("密度")
    axes[0].legend(frameon=False, fontsize=8.5)
    fig.suptitle("倾向评分分布（共同支持区间）", fontsize=10.5)
    fig.tight_layout()
    key = "ps_distribution" if fmt == "png" else f"ps_distribution.{fmt}"
    res.add_figure(fig, key, dpi=dpi)
    plt.close(fig)


def _export_balance(res: Result, export) -> None:
    exports = parse_exports(export)
    if not exports:
        return
    from ._docx_table import write_docx_table
    from ._xlsx_table import write_xlsx_table

    if "balance" not in res.tables:
        return
    t = res.tables["balance"]
    files: list[str] = []
    if "excel" in exports:
        files.append(str(write_xlsx_table(res.run.tables_dir / "balance.xlsx",
                                          t.astype(str).values.tolist(), sheet_name="balance")))
    if "word" in exports:
        files.append(str(write_docx_table(res.run.tables_dir / "balance.docx",
                                          [list(t.columns)] + t.astype(str).values.tolist(),
                                          title="表 匹配前后协变量均衡性（SMD）")))
    if files:
        res.add_metric("files", files)


def caliper_text(cal: float) -> str:
    return f"0.2×SD(logit PS)={cal:.3f}"
