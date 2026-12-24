"""诊断试验评价：ROC/AUC（DeLong）、最佳切点、敏感度/特异度与一致性。

临床问题
--------
"这个指标 cutoff 取多少？""敏感度和特异度能不能同时接受？""两个指标哪个更好？"
这不是简单的 ROC 画图，规范报告至少需要：

* **AUC + DeLong 95%CI**（不要用 Hanley 近似，现代审稿人认 DeLong）
* **切点的选择规则**（约登指数 / 最近似左上角 / 预设敏感度），并说明是探索性
* **2×2 表的全套指标**：敏感度、特异度、PPV、NPV、似然比、准确率、Kappa
* **两个指标比较**：配对 DeLong 检验（同一批人做两个检查）

PPV/NPV 会随患病率变化，横断面病例对照设计里不能直接外推，这一点必须写进限制。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats as st

from ..core.config import RunContext
from ..core.io import fmt_p, style
from ..core.result import Result
from ..core.validate import coerce_binary, require_columns, binary_array
from .common import parse_exports, wilson_ci


def _midrank(x: np.ndarray) -> np.ndarray:
    """DeLong 用的中位秩（并列取平均）。"""
    return st.rankdata(x)


def _delong_components(y: np.ndarray, p: np.ndarray) -> dict:
    pos, neg = p[y == 1], p[y == 0]
    m, n = len(pos), len(neg)
    if m == 0 or n == 0:
        raise ValueError("阳性或阴性例数为 0，无法计算 AUC")
    tx, ty = _midrank(pos), _midrank(neg)
    tz = _midrank(np.concatenate([pos, neg]))
    v10 = (tz[:m] - tx) / n
    v01 = 1 - (tz[m:] - ty) / m
    auc = float(v10.mean())
    s10 = float(np.var(v10, ddof=1)) if m > 1 else 0.0
    s01 = float(np.var(v01, ddof=1)) if n > 1 else 0.0
    var = s10 / m + s01 / n
    return {"auc": auc, "se": float(np.sqrt(max(var, 1e-12))), "v10": v10, "v01": v01,
            "m": m, "n": n}


def roc_delong(y, p) -> dict:
    """AUC 与 DeLong 95%CI。"""
    yv = binary_array(pd.Series(y))
    pv = np.asarray(p, float)
    c = _delong_components(yv, pv)
    z = 1.959963984540054
    return {"auc": c["auc"], "se": c["se"],
            "ci_low": max(0.0, c["auc"] - z * c["se"]),
            "ci_high": min(1.0, c["auc"] + z * c["se"]),
            "n_pos": c["m"], "n_neg": c["n"]}


def compare_auc_paired(y, p1, p2) -> dict:
    """两个指标在同一批样本上的 AUC 差异（配对 DeLong 检验）。"""
    yv = binary_array(pd.Series(y))
    a = _delong_components(yv, np.asarray(p1, float))
    b = _delong_components(yv, np.asarray(p2, float))
    if a["m"] != b["m"] or a["n"] != b["n"]:
        raise ValueError("配对比较要求两个指标来自同一批样本")
    m, n = a["m"], a["n"]
    d10 = a["v10"] - b["v10"]
    d01 = a["v01"] - b["v01"]
    var = float(np.var(d10, ddof=1) / m + np.var(d01, ddof=1) / n) if m > 1 and n > 1 else 1e-12
    diff = a["auc"] - b["auc"]
    z = diff / np.sqrt(max(var, 1e-12))
    return {"auc1": a["auc"], "auc2": b["auc"], "diff": diff,
            "se": float(np.sqrt(max(var, 1e-12))), "z": float(z),
            "p": float(2 * st.norm.sf(abs(z)))}


def _wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Wilson 区间（实现在 common，KM/校准/诊断共用一份）。"""
    return wilson_ci(k, n, z)


def _roc_table(y: np.ndarray, p: np.ndarray) -> pd.DataFrame:
    """逐切点的 ROC 表。切点语义统一为「≥ 该值判阳性」。

    两个容易错的地方：
    * 同一数值有多例时必须**整块一起**判阳（x≥cut 一次判完），所以每个并列块
      只保留最后一行；保留第一行会让该切点的敏感度偏低，与 2×2 表算出来的
      敏感度对不上，图上的切点也会偏离曲线拐角。
    * 曲线要从原点 (0,0) 起步，否则最高切点那一段是悬空的。
    """
    order = np.argsort(-p)
    y, p = y[order], p[order]
    tp = np.cumsum(y)
    fp = np.cumsum(1 - y)
    tpr = tp / max(tp[-1], 1)
    fpr = fp / max(fp[-1], 1)
    keep = np.r_[np.diff(p) != 0, True]        # 并列块的最后一行
    return pd.DataFrame({"cutoff": p[keep], "sensitivity": tpr[keep],
                         "specificity": 1 - fpr[keep],
                         "youden": (tpr - fpr)[keep]})


def diagnostic_test(
    df: pd.DataFrame, gold: str, test: str, run: RunContext | None = None,
    cutoff: float | None = None, rule: str = "youden", direction: str = "greater",
    title: str | None = None, dpi: int = 300, fmt: str = "png",
    export: str | tuple[str, ...] | None = None, plot: bool = True,
) -> Result:
    """诊断试验主入口（连续指标；二分类指标也支持）。

    ``rule``：``youden``（约登最大）、``closest``（最近似左上角）、``fixed``（用给定 cutoff）。
    ``direction``：``greater`` 表示指标越大越像有病；``less`` 表示越小越像有病
    （如白蛋白、补体）。选 less 时内部会把指标取负来算，但报告的切点仍是原始单位。
    """
    require_columns(df, [gold, test], "诊断试验")
    if rule not in {"youden", "closest", "fixed"}:
        raise ValueError("切点规则必须是 youden、closest 或 fixed")
    if direction not in {"greater", "less"}:
        raise ValueError("指标方向必须是 greater 或 less")
    if rule == "fixed" and cutoff is None:
        raise ValueError("fixed 切点规则需要提供 cutoff")
    if cutoff is not None and not np.isfinite(float(cutoff)):
        raise ValueError("cutoff 必须是有限数值")
    data = df[[gold, test]].dropna().copy()
    if len(data) < 20:
        raise ValueError("有效样本不足 20 例")
    y = binary_array(data[gold], gold)
    x = pd.to_numeric(data[test], errors="coerce").to_numpy(float)
    # 方向为 less 时把指标取负再走"越大越阳性"的算法；对外报告的切点要乘回
    # 这个 sign 还原到原始单位，否则白蛋白这种指标会报出一个负的切点
    sign = -1.0 if direction == "less" else 1.0
    if direction == "less":
        x = -x
    ok = np.isfinite(x)
    y, x = y[ok], x[ok]
    binary_test = len(np.unique(x)) == 2

    roc = roc_delong(y, x)
    tab = _roc_table(y, x) if not binary_test else pd.DataFrame(
        [{"cutoff": np.unique(x)[0], "sensitivity": np.nan, "specificity": np.nan, "youden": np.nan}])

    if cutoff is not None:
        cut = float(cutoff) * sign          # 用户填的是原始单位，先换算到内部尺度
    elif binary_test:
        cut = float(np.unique(x)[-1])
    elif rule == "closest":
        d = np.sqrt((1 - tab["sensitivity"]) ** 2 + (1 - tab["specificity"]) ** 2)
        cut = float(tab.loc[d.idxmin(), "cutoff"])
    else:
        cut = float(tab.loc[tab["youden"].idxmax(), "cutoff"])
    cut_out = cut * sign                    # 还原到原始单位，下面全部用这个数
    if direction == "less" and not tab.empty:
        tab = tab.assign(cutoff=tab["cutoff"] * sign).sort_values("cutoff", ascending=False)

    pred = (x >= cut).astype(int)
    tp = int(((pred == 1) & (y == 1)).sum())
    fp = int(((pred == 1) & (y == 0)).sum())
    fn = int(((pred == 0) & (y == 1)).sum())
    tn = int(((pred == 0) & (y == 0)).sum())
    sens, spec = tp / max(tp + fn, 1), tn / max(tn + fp, 1)
    ppv, npv = tp / max(tp + fp, 1), tn / max(tn + fn, 1)
    lr_pos = sens / max(1 - spec, 1e-9)
    lr_neg = max(1 - sens, 1e-9) / max(spec, 1e-9)
    acc = (tp + tn) / len(y)
    prev = (tp + fn) / len(y)
    po = acc
    pe = ((tp + fp) * (tp + fn) + (tn + fn) * (tn + fp)) / len(y) ** 2
    kappa = (po - pe) / (1 - pe) if pe < 1 else float("nan")

    rows = []
    for name, k, n in (("敏感度", tp, tp + fn), ("特异度", tn, tn + fp),
                       ("阳性预测值", tp, tp + fp), ("阴性预测值", tn, tn + fn),
                       ("准确率", tp + tn, len(y))):
        lo, hi = _wilson(k, n)
        rows.append({"指标": name, "值": round(k / max(n, 1), 4),
                     "95%CI下限": round(lo, 4), "95%CI上限": round(hi, 4)})
    rows += [
        {"指标": "阳性似然比", "值": round(lr_pos, 3), "95%CI下限": np.nan, "95%CI上限": np.nan},
        {"指标": "阴性似然比", "值": round(lr_neg, 3), "95%CI下限": np.nan, "95%CI上限": np.nan},
        {"指标": "约登指数", "值": round(sens + spec - 1, 4), "95%CI下限": np.nan, "95%CI上限": np.nan},
        {"指标": "Kappa", "值": round(kappa, 4), "95%CI下限": np.nan, "95%CI上限": np.nan},
        {"指标": "AUC", "值": round(roc["auc"], 4),
         "95%CI下限": round(roc["ci_low"], 4), "95%CI上限": round(roc["ci_high"], 4)},
    ]
    metrics_df = pd.DataFrame(rows)
    cm = pd.DataFrame([[tp, fp], [fn, tn]], index=["实际阳性", "实际阴性"],
                      columns=["检验阳性", "检验阴性"]).reset_index(names="2×2")

    res = Result.create("诊断试验评价", run, n=int(len(y)), prevalence=round(prev, 4),
                        cutoff=round(cut_out, 4), rule=rule, direction=direction,
                        n_pos=int((y == 1).sum()), n_neg=int((y == 0).sum()))
    res.add_table("metrics", metrics_df)
    res.add_table("confusion", cm)
    if not binary_test:
        res.add_table("roc_points", tab.round(4))
    res.add_metric("auc", roc["auc"])
    res.add_metric("auc_ci", [round(roc["ci_low"], 4), round(roc["ci_high"], 4)])
    res.add_metric("cutoff", round(cut_out, 4))
    res.add_metric("sensitivity", sens)
    res.add_metric("specificity", spec)
    res.add_metric("ppv", ppv)
    res.add_metric("npv", npv)
    res.add_metric("lr_positive", lr_pos)
    res.add_metric("lr_negative", lr_neg)
    res.add_metric("accuracy", acc)
    res.add_metric("kappa", kappa)
    res.add_metric("youden", float(sens + spec - 1))

    if prev > 0.5 and ppv < 0.5:
        res.warn("患病率高但 PPV 低，检查切点是否过严")
    if sens < 0.7 or spec < 0.7:
        res.warn(f"切点下敏感度 {sens:.1%}、特异度 {spec:.1%}，单独用于诊断可能不足")
    if roc["auc"] < 0.5:
        # 方向填反时曲线整体跑到参考线下方，约登指数处处 ≤0，切点会被推到极值，
        # 出来就是 Se=100%、Sp=0% 这种"能动但没意义"的结果
        res.warn(f"AUC={roc['auc']:.3f} 低于 0.5：指标方向与结局相反。"
                 f"若临床上「越低越像有病」（如白蛋白、补体），请把方向改成 less 再跑")
    if not binary_test and float(tab["youden"].max()) <= 0:
        res.warn("最大约登指数不超过 0：该指标在本样本中基本没有判别力，切点无实际意义")
    if rule != "fixed" and cutoff is not None:
        res.warn("填了 cutoff 但切点规则不是 fixed：仍按你填的数值切，"
                 "若要自动找约登切点请把 cutoff 清空")
    res.add_text(
        f"切点 {cut_out:.4g}（{rule}）：敏感度 {sens:.1%}、特异度 {spec:.1%}，"
        f"PPV {ppv:.1%}、NPV {npv:.1%}，AUC={roc['auc']:.3f}"
        f"（DeLong 95%CI {roc['ci_low']:.3f}–{roc['ci_high']:.3f}）。"
    )
    res.add_text(
        "切点由本数据搜索得到，属探索性；外推前需在独立队列验证。"
        "PPV/NPV 依赖患病率，病例对照设计不能直接外推。"
    )

    if plot:
        plt = style()
        # ROC 必须是正方形：只有两轴等长，45° 对角线才真的是"无判别"，
        # 拉成宽扁图形会让 AUC 看起来比实际高或低
        fig, ax = plt.subplots(figsize=(4.9, 4.9))
        if not binary_test:
            fpr = np.r_[0.0, 1 - tab["specificity"].to_numpy(float)]
            tpr = np.r_[0.0, tab["sensitivity"].to_numpy(float)]
            ax.plot(fpr, tpr, color="#2f54eb", lw=1.8,
                    label=f"AUC={roc['auc']:.3f}（95%CI {roc['ci_low']:.3f}–{roc['ci_high']:.3f}）")
        else:
            # 二分类指标只有 (1−Sp, Se) 一个点，没有"曲线"。给空 handle 会让图例
            # 出现一行没有符号的文字，直接把 AUC 写在图上更干净
            ax.text(0.03, 0.97,
                    f"AUC={roc['auc']:.3f}（95%CI {roc['ci_low']:.3f}–{roc['ci_high']:.3f}）\n"
                    f"二分类指标：仅 1 个切点",
                    transform=ax.transAxes, va="top", fontsize=8.5)
        ax.plot([0, 1], [0, 1], "--", color="#bfbfbf", lw=1, label="无判别（AUC=0.5）")
        ax.plot(1 - spec, sens, "o", color="#eb2f96", ms=7,
                label=f"切点 {cut_out:.3g}")
        ax.annotate(f"Se {sens:.1%}\nSp {spec:.1%}", xy=(1 - spec, sens),
                    xytext=(9, -20), textcoords="offset points", fontsize=8,
                    color="#c41d7f")
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1.02)
        ax.set_aspect("equal")
        ax.set_xlabel("1 − 特异度（假阳性率）")
        ax.set_ylabel("敏感度（真阳性率）")
        ax.set_title(title or "ROC 曲线", fontsize=11)
        ax.grid(ls=":", color="#ededed")
        ax.set_axisbelow(True)
        ax.legend(frameon=False, loc="lower right", fontsize=8.5)
        res.add_figure(fig, "roc", dpi=dpi)
        plt.close(fig)

    _export_diagnostic(res, export, cut_out)
    res.save()
    return res


def _export_auc(res: Result, export) -> None:
    """导出 AUC 汇总、两两比较、NRI/IDI 三张表。"""
    exports = parse_exports(export)
    if not exports:
        return
    from ._docx_table import write_docx_table
    from ._xlsx_table import write_xlsx_table

    plans = [("auc_summary", "表 各指标 AUC（DeLong 95%CI）"),
             ("pairwise", "表 指标间 AUC 的两两比较（配对 DeLong）"),
             ("nri_idi", "表 相对参考模型的 NRI 与 IDI")]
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


def _export_diagnostic(res: Result, export, cutoff: float) -> None:
    """导出 2×2 表与指标表（切点写在表题里，免得表格离开参数就说不清）。"""
    exports = parse_exports(export)
    if not exports:
        return
    from ._docx_table import write_docx_table
    from ._xlsx_table import write_xlsx_table

    plans = [("metrics", f"表 诊断效能指标（切点 {cutoff:.4g}）"),
             ("confusion", f"表 2×2 列联表（切点 {cutoff:.4g}）")]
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


def agreement(test1: np.ndarray | pd.Series, test2: np.ndarray | pd.Series,
              run: RunContext | None = None) -> Result:
    """两种检验方法的一致性：Kappa、PABAK、McNemar 检验。"""
    a = binary_array(pd.Series(test1), "test1")
    b = binary_array(pd.Series(test2), "test2")
    n = len(a)
    both1 = int(((a == 1) & (b == 1)).sum())
    both0 = int(((a == 0) & (b == 0)).sum())
    only1 = int(((a == 1) & (b == 0)).sum())
    only2 = int(((a == 0) & (b == 1)).sum())
    po = (both1 + both0) / n
    pa, pb = (both1 + only1) / n, (both1 + only2) / n
    pe = pa * pb + (1 - pa) * (1 - pb)
    kappa = (po - pe) / (1 - pe) if pe < 1 else float("nan")
    pabak = 2 * po - 1
    p_mcn = float(st.binomtest(only1, only1 + only2, 0.5).pvalue) if only1 + only2 > 0 else 1.0

    tab = pd.DataFrame([[both1, only1], [only2, both0]],
                       index=["方法1 阳性", "方法1 阴性"],
                       columns=["方法2 阳性", "方法2 阴性"]).reset_index(names="2×2")
    res = Result.create("一致性分析", run, n=n, kappa=round(kappa, 4))
    res.add_table("table", tab)
    res.add_metric("agreement", po)
    res.add_metric("kappa", kappa)
    res.add_metric("pabak", pabak)
    res.add_metric("mcnemar_p", fmt_p(p_mcn))
    res.add_metric("discordant_pairs", only1 + only2)
    if kappa < 0.4:
        res.warn(f"Kappa={kappa:.2f}<0.4，两方法一致性差")
    if p_mcn < 0.05:
        res.warn("McNemar P<0.05：两方法的阳性率存在系统差异（不只是随机不一致）")
    res.add_text(
        f"一致率 {po:.1%}，Kappa={kappa:.3f}（>0.8 优、0.6–0.8 良、0.4–0.6 中），"
        f"PABAK={pabak:.3f}，McNemar P={fmt_p(p_mcn)}。"
    )
    res.add_text("Kappa 受患病率影响（偏倚 Paradox）；患病率极端时应同时报告 PABAK。")
    res.save()
    return res


def auc_compare_table(y, models: dict, correct: str = "fdr") -> pd.DataFrame:
    """多个模型的 AUC 两两配对 DeLong 检验表（含 BH 校正 q）。

    三模型两两比较共 3 次检验，不校正时假阳性率约 14%。表里同时给 P 与 q，
    论文里应报告 q；只报 P 会在审稿意见里被点出来。

    ``models`` 形如 ``{"临床": p1, "组学": p2, "融合": p3}``，概率必须来自同一批样本。
    """
    import numpy as np
    import pandas as pd

    from .common import fdr_bh

    yv = binary_array(pd.Series(y), "outcome")
    names = list(models)
    if len(names) < 2:
        raise ValueError("至少需要两个模型")

    rows = []
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            a, b = names[i], names[j]
            r = compare_auc_paired(yv, models[a], models[b])
            rows.append({"模型A": a, "模型B": b, "AUC_A": round(r["auc1"], 4),
                         "AUC_B": round(r["auc2"], 4),
                         "ΔAUC": round(r["diff"], 4),
                         "Z": round(r["z"], 3), "P": round(r["p"], 4)})
    table = pd.DataFrame(rows)
    if correct == "fdr":
        table["q"] = np.round(fdr_bh(table["P"].tolist()), 4)
    elif correct == "bonferroni":
        table["q"] = np.minimum(1.0, table["P"] * len(table)).round(4)
    else:
        # 不校正时 q 就是 P。少了这一列，下面的"显著"会直接 KeyError
        table["q"] = table["P"]
    table["显著"] = np.where(table["q"] < 0.05, "是", "否")
    return table


def auc_compare(
    df: pd.DataFrame,
    outcome: str,
    models: list[str] | None = None,
    run: RunContext | None = None,
    reference: str | None = None,
    correct: str = "fdr",
    nri: bool = True,
    cuts: list[float] | None = None,
    n_boot: int = 500,
    plot: bool = True,
    title: str | None = None,
    dpi: int = 300,
    fmt: str = "png",
    export=None,
) -> Result:
    """多个指标/模型在同一批样本上的 AUC 比较（配对 DeLong）+ NRI/IDI。

    为什么不能只比 AUC 的大小
    ------------------------
    两个 AUC 的 95%CI 大幅重叠时，直接说"新指标更好"没有依据 —— 同一批病人做两次
    测量，两条 ROC 是相关的，必须用**配对** DeLong 检验（``compare_auc_paired``）。

    AUC 不变也不等于没用：新增指标常把中间风险的人重新分层，这部分收益体现在
    NRI/IDI 上。所以只要指定 ``reference``，就同时给 NRI（分类+连续）与 IDI。

    ``models`` 里的列应当是**预测概率**（0–1）才能算 NRI/IDI；若是原始指标值
    （如 NGAL 138 ng/mL），只做 AUC 比较，NRI 部分会跳过并给出提示。
    """
    if not models or len(models) < 2:
        raise ValueError("至少选两列指标/模型来比较")
    require_columns(df, [outcome] + list(models), "AUC 比较")
    data = df[[outcome] + list(models)].dropna().copy()
    if len(data) < 30:
        raise ValueError(f"有效样本仅 {len(data)} 例")
    y = binary_array(data[outcome], outcome)
    if len(np.unique(y)) < 2:
        raise ValueError("结局只有一类，无法比较 AUC")

    cols = {}
    for m in models:
        v = pd.to_numeric(data[m], errors="coerce").to_numpy(float)
        ok = np.isfinite(v)
        if ok.sum() < len(v):
            raise ValueError(f"「{m}」含无法转为数值的内容（{len(v) - ok.sum()} 个）")
        cols[m] = v
    # 指标方向统一成"越大越阳性"：AUC<0.5 的列自动翻向。否则一个方向填反的指标
    # 会被当成"更差的那个"来比较，ΔAUC 的正负号也全反
    flipped = {}
    for m in models:
        r = roc_delong(y, cols[m])
        flipped[m] = bool(r["auc"] < 0.5)
        if flipped[m]:
            cols[m] = -cols[m]

    summary = []
    for m in models:
        r = roc_delong(y, cols[m])
        summary.append({"指标/模型": m, "AUC": round(r["auc"], 4),
                        "95%CI下限": round(r["ci_low"], 4),
                        "95%CI上限": round(r["ci_high"], 4),
                        "方向已翻转": "是" if flipped[m] else "否"})

    res = Result.create("AUC 比较", run, n=int(len(y)), n_models=len(models),
                        correct=correct, reference=reference or "-",
                        n_pos=int((y == 1).sum()), n_neg=int((y == 0).sum()))
    res.add_table("auc_summary", pd.DataFrame(summary))
    if any(flipped.values()):
        res.warn("以下列原始 AUC<0.5，已自动翻转方向后再比较："
                 + "、".join(m for m in models if flipped[m])
                 + "。若这是有临床含义的指标（如白蛋白越低越差），翻向是正确的；"
                   "若是模型输出的概率，请检查标签编码是否反了")

    pair = auc_compare_table(y, cols, correct=correct)
    # 表里给人看的是 "<0.001" 而不是 0.0；内部仍用数值版判断显著性
    show_pair = pair.copy()
    show_pair["P"] = [fmt_p(float(v)) for v in pair["P"]]
    show_pair["q"] = [fmt_p(float(v)) for v in pair["q"]]
    res.add_table("pairwise", show_pair)
    sig = pair[pair["显著"] == "是"]
    res.add_metric("n_pairs", int(len(pair)))
    res.add_metric("n_significant", int(len(sig)))

    # ---- NRI / IDI（只在给了参考模型时）----
    if reference:
        if reference not in cols:
            raise ValueError(f"参考模型「{reference}」不在待比较的列里")
        all_p = all(np.nanmin(v) >= 0 and np.nanmax(v) <= 1 for v in cols.values())
        if not all_p:
            res.warn("待比较的列存在 0–1 之外的取值，看起来是原始指标值而不是预测概率："
                     "NRI/IDI 需要概率，已跳过。要算 NRI 请先用模型输出概率列。")
        elif nri:
            from .nri_idi import nri_binary

            rows = []
            for m in models:
                if m == reference:
                    continue
                r = nri_binary(y, cols[reference], cols[m], cuts=cuts, n_boot=n_boot)
                rows.append({
                    "模型": m, "参考": reference,
                    "NRI(分类)": round(float(r["nri"]), 4),
                    "NRI 95%CI": f"{r['nri_ci'][0]:.3f} – {r['nri_ci'][1]:.3f}",
                    "NRI P": fmt_p(float(r["nri_p"])),
                    "事件 NRI": round(float(r["nri_events"]), 4),
                    "非事件 NRI": round(float(r["nri_nonevents"]), 4),
                    "NRI(连续)": round(float(r["nri_continuous"]), 4),
                    "IDI": round(float(r["idi"]), 4),
                    "IDI 95%CI": f"{r['idi_ci'][0]:.3f} – {r['idi_ci'][1]:.3f}",
                    "IDI P": fmt_p(float(r["idi_p"])),
                    "相对 IDI": round(float(r["relative_idi"]), 4),
                })
            res.add_table("nri_idi", pd.DataFrame(rows))
            res.add_metric("nri_n_boot", int(n_boot))
            res.add_text(
                f"以「{reference}」为参考：分类 NRI 按 {r['cuts']} 分层，"
                f"连续 NRI 不设分层；Bootstrap {n_boot} 次给 95%CI。"
            )

    if not sig.empty:
        first = sig.iloc[0]
        res.add_text(
            f"{len(sig)}/{len(pair)} 对比较在多重校正后仍有统计学意义，"
            f"如 {first['模型A']} vs {first['模型B']}：ΔAUC={first['ΔAUC']:.3f}，"
            f"P={fmt_p(float(first['P']))}，q={fmt_p(float(first['q']))}。"
        )
    else:
        res.add_text("校正后没有一对差异达到统计学意义：只能说现有数据不足以区分这几个指标，"
                     "不能说它们等效。")
    res.add_text(
        "两条 ROC 来自同一批病人，必须用配对 DeLong；分别算两个 AUC 的 CI 看是否重叠"
        "不是正确的比较方法（会明显偏保守）。"
    )

    if plot:
        plt = style()
        palette = ["#2f54eb", "#eb2f96", "#52c41a", "#fa8c16", "#722ed1", "#13c2c2"]
        fig, ax = plt.subplots(figsize=(4.9, 4.9))
        for i, m in enumerate(models):
            c = roc_delong(y, cols[m])
            t = _roc_table(y, cols[m])
            fpr = np.r_[0.0, 1 - t["specificity"].to_numpy(float)]
            tpr = np.r_[0.0, t["sensitivity"].to_numpy(float)]
            ax.plot(fpr, tpr, color=palette[i % len(palette)], lw=1.7,
                    label=f"{m}：AUC {c['auc']:.3f}（{c['ci_low']:.3f}–{c['ci_high']:.3f}）")
        ax.plot([0, 1], [0, 1], "--", color="#bfbfbf", lw=1)
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1.02)
        ax.set_aspect("equal")
        ax.set_xlabel("1 − 特异度（假阳性率）")
        ax.set_ylabel("敏感度（真阳性率）")
        ax.set_title(title or "多个指标的 ROC 曲线", fontsize=11)
        ax.grid(ls=":", color="#ededed")
        ax.set_axisbelow(True)
        ax.legend(frameon=False, loc="lower right", fontsize=8)
        key = "roc_compare" if fmt == "png" else f"roc_compare.{fmt}"
        res.add_figure(fig, key, dpi=dpi)
        plt.close(fig)

    _export_auc(res, export)
    res.save()
    return res
