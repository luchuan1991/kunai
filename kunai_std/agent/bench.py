"""智能体论文的评测三件套：任务集体检、轨迹评测、配对消融。

为什么单独成模块
----------------
``agent.loop.run_agent`` 只回答"这一条跑通了没有"。论文要回答的是另外三件事：

1. **任务集配不配得上结论**（``audit_tasks``）——评审最先看的是任务从哪来、
   成功判据谁定的、评测集有没有混进示例或训练数据；
2. **成功率是多少、区间多宽、代价多大**（``eval_traces``）——一个百分比没有
   置信区间就没法判断差异是真还是抽样噪声；
3. **去掉某个组件掉多少，这个差是不是噪声**（``ablate_test``）——消融必须在
   同一批任务上配对比较，两组各跑一批不同任务比出来的差值说明不了任何事。

三者共用同一个主键（``task_id``）与同一套成功判据，这也是它们必须放在一起的原因：
换了判据的比较不成立，换任务集的比较也不成立。

三个函数的输入都是"表"，不调用任何大模型
----------------------------------------
轨迹本来就该由 ``agent run`` 或外部框架（LangGraph/AutoGen）产出，这里只做统计。
好处是：换底座、换框架、甚至人工跑一遍，评测口径都不变；坏处是必须先有轨迹表，
所以模块里给了 ``trace_template`` 生成字段模板，先对齐字段再谈指标。
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..core.config import RunContext
from ..core.io import style
from ..core.result import Result
from ..core.validate import require_columns

__all__ = ["audit_tasks", "eval_traces", "ablate_test", "trace_template"]

#: 成功判据的文本映射。中文项目里最常见的三种写法都收进来，
#: 少一个就得让用户回去改表 —— 而改表的人往往不知道"成功"必须二值化。
_TRUE = {"1", "true", "t", "yes", "y", "成功", "是", "正确", "通过", "pass", "success", "ok", "达标"}
_FALSE = {"0", "false", "f", "no", "n", "失败", "否", "错误", "不通过", "fail", "failure", "error", "未达标"}

Z95 = 1.959963984540054


def _fmt_p(p: float) -> str:
    """P 值的报告写法：<0.001 而不是 0.000。

    「P=0.000」在期刊里是不允许的写法（概率不可能为 0），审稿人会直接圈出来。
    """
    if p < 0.001:
        return "<0.001"
    if p < 0.01:
        return f"{p:.3f}"
    return f"{p:.2f}"


def _as_binary(s: pd.Series, name: str) -> pd.Series:
    """把各种写法的"成功/失败"统一成 0/1，认不出来就报错而不是悄悄当失败。"""
    if s.dtype == bool:
        return s.astype(int)
    num = pd.to_numeric(s, errors="coerce")
    if num.notna().all() and set(num.unique()) <= {0, 1}:
        return num.astype(int)
    text = s.astype(str).str.strip().str.lower()
    out = text.map(lambda v: 1 if v in _TRUE else (0 if v in _FALSE else np.nan))
    if out.isna().any():
        bad = sorted(set(text[out.isna()]))[:5]
        raise ValueError(
            f"列「{name}」无法判定成功与否，出现：{bad}。"
            "请改成 1/0 或 成功/失败（判据必须二值，否则成功率没有定义）"
        )
    return out.astype(int)


def _wilson(k: int, n: int, z: float = Z95) -> tuple[float, float]:
    """Wilson 区间。

    不用 Wald 区间（p ± 1.96·SE）：成功率接近 0 或 1 时它会越界甚至给出负下限，
    而智能体论文里 90%+ 的成功率很常见，恰好是 Wald 最不靠谱的区间。
    """
    if n <= 0:
        return (float("nan"), float("nan"))
    p = k / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (max(0.0, centre - half), min(1.0, centre + half))


# ---------------------------------------------------------------------------
# 1) 任务集体检
# ---------------------------------------------------------------------------
def audit_tasks(
    df: pd.DataFrame,
    task_col: str = "task_id",
    category_col: str | None = "category",
    split_col: str | None = "split",
    reference_col: str | None = "reference",
    min_tasks: int = 50,
    run: RunContext | None = None,
) -> Result:
    """检查任务集能不能支撑一篇智能体论文。

    查的是评审最常挑的四件事：任务够不够多、有没有重复、参考答案是否齐全、
    评测集是否与示例/训练集共用同一个任务或同一个模板。
    """
    require_columns(df, [task_col], "任务集体检")
    data = df.copy()
    data[task_col] = data[task_col].astype(str).str.strip()
    res = Result.create("任务集体检", run, n=len(data))

    issues: list[dict] = []

    def add(level: str, item: str, detail: str) -> None:
        issues.append({"级别": level, "问题": item, "说明": detail})

    for label, col in (("类别", category_col), ("划分", split_col), ("参考答案", reference_col)):
        if col and col not in data.columns:
            res.warn(f"没有列「{col}」，{label}相关检查跳过")

    n = len(data)
    n_uniq = int(data[task_col].nunique())
    if n < min_tasks:
        add("高", "任务数不足",
            f"仅 {n} 个任务（建议 ≥{min_tasks}）。成功率 95%CI 在 n=20 时宽达 ±20 个点，"
            "任何组件差异都会被区间吞掉")
    if n_uniq < n:
        dup = data[data.duplicated(task_col, keep=False)][task_col].unique()[:5]
        add("高", "存在重复任务编号", f"重复 {n - n_uniq} 行，样例：{list(dup)}")

    if reference_col and reference_col in data.columns:
        blank = data[reference_col].isna() | (data[reference_col].astype(str).str.strip() == "")
        if blank.any():
            add("高", "参考答案缺失", f"{int(blank.sum())} 个任务没有参考答案，成功与否只能靠人判，需说明是谁判、几人、一致性多少")

    if category_col and category_col in data.columns:
        dist = data[category_col].astype(str).fillna("（空）").value_counts()
        top_share = float(dist.iloc[0] / n) if n else 0.0
        if top_share > 0.8 and len(dist) > 1:
            add("中", "任务类别失衡", f"「{dist.index[0]}」占 {top_share:.0%}，结论只对这类任务成立，讨论里要限定范围")
    else:
        dist = pd.Series(dtype=int)

    if split_col and split_col in data.columns:
        split = data[split_col].astype(str).str.strip().str.lower()
        known = {"train", "训练", "dev", "val", "valid", "验证", "test", "测试", "评估", "eval"}
        odd = sorted(set(split) - known)
        if odd:
            add("中", "划分取值不规范", f"出现未识别取值 {odd[:5]}，统一用 train/val/test 才能自动查泄漏")
        cross = data.assign(_s=split).groupby(task_col)["_s"].nunique()
        leak = int((cross > 1).sum())
        if leak:
            add("高", "同一任务跨多个划分", f"{leak} 个任务同时出现在训练与评测侧，这类任务上的成绩不能算泛化")
        if "test" in set(split) or "测试" in set(split) or "评估" in set(split):
            share = float((split.isin({"test", "测试", "评估", "eval"})).mean())
            if share < 0.2:
                add("中", "评测集偏小", f"评测集占 {share:.0%}，多数期刊希望 ≥20% 或独立外部集")
    else:
        split = pd.Series("未标注", index=data.index)
        add("中", "未标注数据划分", "没有 split 列，无法自动核查训练/评测是否重叠；至少要在方法里文字说明")

    res.add_table("问题清单", pd.DataFrame(issues) if issues else pd.DataFrame(
        [{"级别": "—", "问题": "未发现结构性问题", "说明": "仍需在方法里写清任务来源与判据"}]))

    overview = pd.DataFrame([
        {"项": "任务数", "值": n},
        {"项": "唯一任务编号", "值": n_uniq},
        {"项": "类别数", "值": int(dist.size) if len(dist) else 0},
        {"项": "问题数", "值": len(issues)},
    ])
    res.add_table("概览", overview)

    if len(dist):
        res.add_table("类别分布", pd.DataFrame({
            "类别": dist.index, "任务数": dist.values,
            "占比": np.round(dist.values / n, 3),
        }))

    # 图：类别 × 划分。评审看"每类任务在测试集里还剩几个"比看总数有用
    try:
        import matplotlib.pyplot as plt

        style()
        if len(dist):
            if split_col and split_col in data.columns:
                ct = pd.crosstab(data[category_col].astype(str), split)
                fig, ax = plt.subplots(figsize=(5.4, 3.2))
                ct.plot(kind="bar", stacked=True, ax=ax, width=.72)
                ax.set_ylabel("任务数")
                ax.set_xlabel("")
                ax.legend(title="划分", fontsize=8, title_fontsize=8, frameon=False)
                ax.tick_params(axis="x", labelrotation=0, labelsize=8.5)
            else:
                fig, ax = plt.subplots(figsize=(5.0, 3.0))
                ax.bar(dist.index.astype(str), dist.values, color="#4C72B0")
                ax.set_ylabel("任务数")
                ax.tick_params(axis="x", labelsize=8.5)
            ax.set_title("任务集构成")
            ax.spines[["top", "right"]].set_visible(False)
            fig.tight_layout()
            res.add_figure(fig, "task_mix")
        else:
            res.warn("没有类别列，未画任务构成图（建议至少给 category 一列）")
    except Exception as exc:  # noqa: BLE001
        res.warn(f"构成图未生成：{type(exc).__name__}")

    high = sum(1 for i in issues if i["级别"] == "高")
    res.add_metric("任务数", n)
    res.add_metric("高优先问题", high)
    res.add_text(
        f"共 {n} 个任务、{n_uniq} 个唯一编号；高优先问题 {high} 条。"
        + ("先把高优先问题解决再跑评测，否则跑出来的成功率不能进正文。" if high
           else "结构上未发现阻断性问题，可进入轨迹评测。")
    )
    res.save()
    return res


# ---------------------------------------------------------------------------
# 2) 轨迹评测
# ---------------------------------------------------------------------------
def eval_traces(
    df: pd.DataFrame,
    task_col: str = "task_id",
    success_col: str = "success",
    config_col: str = "config",
    steps_col: str = "steps",
    tool_ok_col: str = "tool_ok",
    cost_col: str = "cost",
    error_col: str = "error_type",
    min_n: int = 30,
    run: RunContext | None = None,
) -> Result:
    """按轨迹表算主结果：成功率 + Wilson CI、步数、工具调用、成本、失败类型。

    一条轨迹一行。若同一任务跑多次（多种子），请先聚合或把种子/批次放进
    ``config_col``，否则同一任务的重复会把区间算窄（观测不独立）。

    列名默认值对齐 ``trace_template`` 的字段：照模板填的表可以直接跑，
    换表则改这几个名字即可；给了列名但表里没有时只跳过该项并提示，不整条失败。
    """
    require_columns(df, [task_col, success_col], "轨迹评测")
    data = df.copy()
    data["_ok"] = _as_binary(data[success_col], success_col)
    res = Result.create("智能体轨迹评测", run, n=len(data))

    optional = {"steps": steps_col, "tool_ok": tool_ok_col, "cost": cost_col, "error": error_col}
    for label, col in optional.items():
        if col and col not in data.columns:
            res.warn(f"没有列「{col}」，该项指标跳过（不影响其他列）")

    if config_col and config_col in data.columns:
        data["_g"] = data[config_col].astype(str)
    else:
        data["_g"] = "全部"
        if config_col:
            res.warn(f"没有列「{config_col}」，按整体一组统计")

    rows = []
    for g, sub in data.groupby("_g", sort=False):
        n = len(sub)
        k = int(sub["_ok"].sum())
        lo, hi = _wilson(k, n)
        row = {
            "组": g, "任务数": n, "成功": k, "成功率": round(k / n, 4),
            "95%CI下限": round(lo, 4), "95%CI上限": round(hi, 4),
        }
        if steps_col and steps_col in sub.columns:
            st = pd.to_numeric(sub[steps_col], errors="coerce").dropna()
            if len(st):
                row["平均步数"] = round(float(st.mean()), 2)
                row["P95步数"] = round(float(st.quantile(.95)), 1)
        if tool_ok_col and tool_ok_col in sub.columns:
            row["工具调用有效率"] = round(float(_as_binary(sub[tool_ok_col], tool_ok_col).mean()), 4)
        if cost_col and cost_col in sub.columns:
            c = pd.to_numeric(sub[cost_col], errors="coerce").dropna()
            if len(c):
                row["平均成本"] = round(float(c.mean()), 3)
        rows.append(row)

    overall = {
        "组": "全部", "任务数": len(data), "成功": int(data["_ok"].sum()),
        "成功率": round(float(data["_ok"].mean()), 4),
    }
    lo, hi = _wilson(int(data["_ok"].sum()), len(data))
    overall["95%CI下限"], overall["95%CI上限"] = round(lo, 4), round(hi, 4)
    # 总体行也要给步数与成本：读者常先看总体再看分组，留空会显得"没算"
    if steps_col and steps_col in data.columns:
        st = pd.to_numeric(data[steps_col], errors="coerce").dropna()
        if len(st):
            overall["平均步数"] = round(float(st.mean()), 2)
            overall["P95步数"] = round(float(st.quantile(.95)), 1)
    if tool_ok_col and tool_ok_col in data.columns:
        overall["工具调用有效率"] = round(float(_as_binary(data[tool_ok_col], tool_ok_col).mean()), 4)
    if cost_col and cost_col in data.columns:
        c = pd.to_numeric(data[cost_col], errors="coerce").dropna()
        if len(c):
            overall["平均成本"] = round(float(c.mean()), 3)
    table = pd.DataFrame(rows + ([overall] if len(rows) > 1 else []))
    res.add_table("主结果", table)

    # 失败类型：只报成功率不报失败长什么样，是这类论文最常见的短板
    if error_col and error_col in data.columns:
        fail = data[data["_ok"] == 0].copy()
        if len(fail):
            vc = fail[error_col].astype(str).fillna("（空）").value_counts()
            fdf = pd.DataFrame({
                "失败类型": vc.index, "数量": vc.values,
                "占失败": np.round(vc.values / len(fail), 3),
                "占总任务": np.round(vc.values / len(data), 3),
            })
            res.add_table("失败类型", fdf)
            try:
                import matplotlib.pyplot as plt

                style()
                fig, ax = plt.subplots(figsize=(5.4, 3.0))
                ax.bar(fdf["失败类型"], fdf["数量"], color="#C44E52")
                for i, v in enumerate(fdf["数量"]):
                    ax.text(i, v, str(v), ha="center", va="bottom", fontsize=7.5)
                ax.set_ylabel("任务数")
                ax.set_title("失败类型分布")
                ax.tick_params(axis="x", labelrotation=0, labelsize=8)
                ax.spines[["top", "right"]].set_visible(False)
                fig.tight_layout()
                res.add_figure(fig, "failures")
            except Exception as exc:  # noqa: BLE001
                res.warn(f"失败类型图未生成：{type(exc).__name__}")
        else:
            res.warn("没有失败任务，无法给失败类型分布 —— 全员通过的评测集通常说明任务太简单")
    else:
        res.warn("没有提供失败类型列（如 error_type），失败案例只能人工整理")

    # 图：成功率 + CI。用点区间而不是柱状 —— 柱高只编码点估计，区间才是读者要的判断依据
    try:
        import matplotlib.pyplot as plt

        style()
        fig, ax = plt.subplots(figsize=(5.0, max(2.4, 0.42 * len(rows) + 1.1)))
        ys = np.arange(len(rows))
        for i, r in enumerate(rows):
            ax.plot([r["95%CI下限"], r["95%CI上限"]], [i, i], color="#4C72B0", lw=2.2, alpha=.45,
                    solid_capstyle="round")
            ax.scatter([r["成功率"]], [i], s=46, color="#4C72B0", zorder=3)
            ax.text(r["95%CI上限"] + .015, i, f'{r["成功率"]:.1%} (n={r["任务数"]})',
                    va="center", fontsize=7.8, color="#37414f")
        ax.set_yticks(ys, [r["组"] for r in rows], fontsize=8.5)
        ax.invert_yaxis()   # 第一行在最上，跟上面的表格顺序对齐
        ax.set_xlim(0, 1.12)
        ax.set_xlabel("任务成功率（95% Wilson CI）")
        ax.set_title("成功率与置信区间")
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(axis="x", color="#e8ebf2", linewidth=.7)
        ax.set_axisbelow(True)
        fig.tight_layout()
        res.add_figure(fig, "success_ci")
    except Exception as exc:  # noqa: BLE001
        res.warn(f"成功率图未生成：{type(exc).__name__}")

    # 图：步数分布。步数堆在步数上限说明模型在死循环，不是"效率高"
    if steps_col and steps_col in data.columns and data["_g"].nunique() <= 6:
        try:
            import matplotlib.pyplot as plt

            style()
            groups = [pd.to_numeric(s[steps_col], errors="coerce").dropna().to_numpy()
                      for _, s in data.groupby("_g", sort=False)]
            groups = [g for g in groups if len(g)]
            if groups:
                fig, ax = plt.subplots(figsize=(4.6, 2.9))
                ax.boxplot(groups, widths=.55, showfliers=True,
                           medianprops={"color": "#2F6BFF"})
                ax.set_xticks(np.arange(1, len(groups) + 1),
                              [g for g in data["_g"].unique()][:len(groups)], fontsize=8.5)
                ax.set_ylabel("执行步数")
                ax.set_title("步数分布")
                ax.spines[["top", "right"]].set_visible(False)
                fig.tight_layout()
                res.add_figure(fig, "steps")
        except Exception as exc:  # noqa: BLE001
            res.warn(f"步数图未生成：{type(exc).__name__}")

    small = [r["组"] for r in rows if r["任务数"] < min_n]
    if small:
        res.warn(f"以下组任务数 <{min_n}，区间会很宽：{small[:4]}；结论只宜作探索性描述")
    if len(rows) > 1:
        rates = [r["成功率"] for r in rows]
        if max(rates) - min(rates) < 0.03:
            res.warn("各组成功率几乎相同，先确认组间是否真的改了某个组件（改配置但结果一样，多为配置未生效）")
    if float(data["_ok"].mean()) in (0.0, 1.0):
        res.warn("成功率不是 0 就是 1，Wilson 区间在这里退化，任务难度需要拉开梯度")

    best = max(rows, key=lambda r: r["成功率"])
    worst = min(rows, key=lambda r: r["成功率"])
    res.add_metric("总体成功率", round(float(data["_ok"].mean()), 4))
    res.add_metric("任务数", len(data))
    res.add_text(
        f"共 {len(data)} 条轨迹，总体成功率 {data['_ok'].mean():.1%}"
        f"（95%CI {overall['95%CI下限']:.1%}–{overall['95%CI上限']:.1%}）。"
        + (f"最高组「{best['组']}」{best['成功率']:.1%}，最低组「{worst['组']}」{worst['成功率']:.1%}。"
           if len(rows) > 1 else "")
        + "组间差异是否成立，要到「配对消融」里用同一批任务做检验，不能直接比两个百分比。"
    )
    res.save()
    return res


# ---------------------------------------------------------------------------
# 3) 配对消融
# ---------------------------------------------------------------------------
def ablate_test(
    df: pd.DataFrame,
    task_col: str = "task_id",
    config_col: str = "config",
    success_col: str = "success",
    baseline: str = "",
    variant: str = "",
    n_boot: int = 2000,
    run: RunContext | None = None,
) -> Result:
    """同一批任务上比较两个配置：McNemar 精确检验 + 差值 Bootstrap CI。

    为什么不能直接比两个百分比：同一个任务上"去掉规划"往往只让少数任务翻车，
    这少数任务是不是稳定翻车，只有配对检验能回答。因此这里**只保留两侧都跑过的任务**，
    未配对的任务直接剔除并如实报数（否则等于拿两批不同难度的题比成绩）。
    """
    require_columns(df, [task_col, config_col, success_col], "配对消融")
    data = df.copy()
    data["_ok"] = _as_binary(data[success_col], success_col)
    data["_c"] = data[config_col].astype(str)
    res = Result.create("配对消融", run, n=len(data))

    wide = data.pivot_table(index=task_col, columns="_c", values="_ok", aggfunc="first")
    configs = list(wide.columns)
    if len(configs) < 2:
        raise ValueError(f"「{config_col}」只有 1 个取值，无法做消融；至少要有对照与实验两组")

    a = baseline.strip()
    b = variant.strip()
    if not a or not b:
        if len(configs) != 2:
            raise ValueError(
                f"检测到 {len(configs)} 个配置 {configs}，请指定 baseline 与 variant 两个名字"
            )
        a, b = configs[0], configs[1]
    for name in (a, b):
        if name not in wide.columns:
            raise ValueError(f"配置「{name}」不在数据里，可选：{configs}")

    paired = wide[[a, b]].dropna()
    n_total, n_paired = len(wide), len(paired)
    if n_paired < 5:
        raise ValueError(f"两侧都跑过的任务只有 {n_paired} 个，样本太少，无法做配对检验")

    only_a = int(((wide[a].notna()) & (wide[b].isna())).sum())
    only_b = int(((wide[a].isna()) & (wide[b].notna())).sum())

    va, vb = paired[a].to_numpy(int), paired[b].to_numpy(int)
    both_ok = int(((va == 1) & (vb == 1)).sum())
    a_only = int(((va == 1) & (vb == 0)).sum())   # 对照成功、实验失败
    b_only = int(((va == 0) & (vb == 1)).sum())   # 对照失败、实验成功
    both_bad = int(((va == 0) & (vb == 0)).sum())
    discordant = a_only + b_only

    # McNemar 精确检验：不一致对数少时卡方近似不可靠，直接算二项
    if discordant > 0:
        from scipy.stats import binomtest

        p_value = float(binomtest(min(a_only, b_only), discordant, 0.5, alternative="two-sided").pvalue)
    else:
        p_value = 1.0

    diff = vb - va
    delta = float(diff.mean())
    rng = np.random.default_rng(42)
    idx = rng.integers(0, n_paired, size=(int(n_boot), n_paired))
    boot = diff[idx].mean(axis=1)
    lo, hi = np.percentile(boot, [2.5, 97.5])

    ra, rb = float(va.mean()), float(vb.mean())
    a_lo, a_hi = _wilson(int(va.sum()), n_paired)
    b_lo, b_hi = _wilson(int(vb.sum()), n_paired)

    res.add_table("配对四格表", pd.DataFrame({
        "对照 ＼ 实验": [f"「{a}」成功", f"「{a}」失败", "合计"],
        f"「{b}」成功": [both_ok, b_only, both_ok + b_only],
        f"「{b}」失败": [a_only, both_bad, a_only + both_bad],
        "合计": [both_ok + a_only, b_only + both_bad, n_paired],
    }))

    res.add_table("消融结果", pd.DataFrame([
        {"指标": "配对任务数", "值": n_paired},
        {"指标": f"对照「{a}」成功率", "值": round(ra, 4)},
        {"指标": f"对照「{a}」95%CI", "值": f"{a_lo:.1%}–{a_hi:.1%}"},
        {"指标": f"实验「{b}」成功率", "值": round(rb, 4)},
        {"指标": f"实验「{b}」95%CI", "值": f"{b_lo:.1%}–{b_hi:.1%}"},
        {"指标": "差值（百分点）", "值": round(delta * 100, 2)},
        {"指标": "差值 95%CI（Bootstrap）", "值": f"{lo*100:+.1f} ~ {hi*100:+.1f} 个百分点"},
        {"指标": "不一致对（对照独有/实验独有）", "值": f"{a_only} / {b_only}"},
        {"指标": "McNemar 精确检验 P", "值": _fmt_p(p_value)},
    ]))

    try:
        import matplotlib.pyplot as plt

        style()
        fig, axes = plt.subplots(1, 2, figsize=(7.2, 2.9), gridspec_kw={"width_ratios": [1.15, 1]})
        ax = axes[0]
        ax.bar([a, b], [ra, rb], color=["#9aa4b5", "#4C72B0"], width=.55)
        ax.errorbar([a, b], [ra, rb],
                    yerr=[[ra - a_lo, rb - b_lo], [a_hi - ra, b_hi - rb]],
                    fmt="none", ecolor="#37414f", capsize=4, lw=1.2)
        # 标注放在区间上沿之上：贴着柱顶会压住误差线的帽
        for i, (v, hi_v) in enumerate([(ra, a_hi), (rb, b_hi)]):
            ax.text(i, min(1.06, hi_v + .03), f"{v:.1%}", ha="center", fontsize=8)
        ax.set_ylim(0, 1.12)
        ax.set_ylabel("成功率")
        ax.set_title("成功率（95%CI）")
        ax.tick_params(axis="x", labelsize=8.5)
        ax.spines[["top", "right"]].set_visible(False)

        ax = axes[1]
        ax.bar(["-1（掉）", "0（不变）", "+1（涨）"], [a_only, both_ok + both_bad, b_only],
               color=["#C44E52", "#c9d4e6", "#55A868"], width=.6)
        for i, v in enumerate([a_only, both_ok + both_bad, b_only]):
            ax.text(i, v, str(v), ha="center", va="bottom", fontsize=8)
        ax.set_ylabel("任务数")
        ax.set_title(f"逐任务变化（Δ={delta*100:+.1f} 点，P{_fmt_p(p_value)}）")
        ax.tick_params(axis="x", labelsize=8)
        ax.spines[["top", "right"]].set_visible(False)
        fig.tight_layout()
        res.add_figure(fig, "ablation")
    except Exception as exc:  # noqa: BLE001
        res.warn(f"消融图未生成：{type(exc).__name__}")

    if only_a or only_b:
        res.warn(f"两侧任务集不一致：仅「{a}」有 {only_a} 个、仅「{b}」有 {only_b} 个，已剔除后配对比较")
    if discordant < 10:
        res.warn(f"不一致对仅 {discordant} 个，检验功效不足；这个 P 值不宜作为主要证据")
    if p_value >= 0.05:
        res.warn("差异未达统计学显著：可以写「未见改善」，但不能写「等效」—— 未显著不等于没差别")

    verdict = ("显著提升" if (delta > 0 and p_value < 0.05)
               else "显著下降" if (delta < 0 and p_value < 0.05) else "未见显著差异")
    res.add_metric("差值百分点", round(delta * 100, 2))
    res.add_metric("P值", round(p_value, 4))
    res.add_text(
        f"在 {n_paired} 个配对任务上，对照「{a}」成功率 {ra:.1%}（95%CI {a_lo:.1%}–{a_hi:.1%}），"
        f"实验「{b}」{rb:.1%}（{b_lo:.1%}–{b_hi:.1%}），差值 {delta*100:+.1f} 个百分点"
        f"（Bootstrap 95%CI {lo*100:+.1f} ~ {hi*100:+.1f}），"
        f"McNemar 精确检验 P{_fmt_p(p_value)}（不一致对 {a_only}/{b_only}），结论：{verdict}。"
        "这句可直接进结果段，但要在方法里写清两个配置除该组件外完全相同。"
    )
    res.save()
    return res


# ---------------------------------------------------------------------------
# 4) 轨迹字段模板
# ---------------------------------------------------------------------------
def trace_template(run: RunContext | None = None) -> Result:
    """给出轨迹表的字段模板，并把示例 CSV 写进本次运行目录。

    字段是先决条件：字段没对齐，后面三条命令都跑不起来，而报错信息往往只提示"缺列"。
    这里一次性说清每列用来算什么指标。
    """
    res = Result.create("轨迹字段模板", run)
    spec = pd.DataFrame([
        {"字段": "task_id", "必填": "是", "用途": "配对与去重的主键；跨配置必须同名"},
        {"字段": "config", "必填": "建议", "用途": "配置名（full / w_o_planning / w_o_tools / 7B / 32B），消融的分组列"},
        {"字段": "success", "必填": "是", "用途": "是否达成任务目标，1/0 或 成功/失败；判据须事先定义"},
        {"字段": "steps", "必填": "建议", "用途": "执行步数；堆在上限说明在死循环"},
        {"字段": "tool_ok", "必填": "建议", "用途": "工具调用是否合法（参数可解析、工具存在），衡量编排可靠性"},
        {"字段": "cost", "必填": "建议", "用途": "token 数或金额，用于报每次任务的平均成本"},
        {"字段": "error_type", "必填": "建议", "用途": "失败类型（工具选择错/参数错/未收敛/事实错），做失败分布"},
        {"字段": "latency_s", "必填": "否", "用途": "端到端耗时，报实用性时用"},
        {"字段": "seed", "必填": "否", "用途": "随机种子；同任务多次运行要先聚合再用"},
        {"字段": "trace_path", "必填": "否", "用途": "完整轨迹文件路径，供附录与案例复盘"},
    ])
    res.add_table("字段说明", spec)

    demo = pd.DataFrame({
        "task_id": [f"T{i:03d}" for i in range(1, 9)],
        "config": ["full"] * 8,
        "success": [1, 1, 1, 0, 1, 1, 0, 1],
        "steps": [3, 2, 4, 6, 3, 2, 6, 3],
        "tool_ok": [1, 1, 1, 0, 1, 1, 1, 1],
        "cost": [820, 610, 1120, 2400, 760, 540, 2200, 690],
        "error_type": ["", "", "", "未收敛", "", "", "工具选择错", ""],
        "latency_s": [4.2, 3.1, 6.4, 12.8, 4.0, 2.9, 11.5, 3.4],
    })
    path = (run.table_path("trace_template") if run else None)
    if path:
        demo.to_csv(path, index=False, encoding="utf-8-sig")
        res.add_text(f"示例已写入 {path}，照这个结构填（每行一条轨迹），再运行「轨迹评测」。")
    res.add_text("成功判据要事先写死：规则判定（答案完全匹配/关键字段全部命中）还是人工双评，"
                 "两人评要给 Kappa。事后按结果改判据是最容易被质疑的地方。")
    res.save()
    return res
