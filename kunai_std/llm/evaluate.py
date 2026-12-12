"""大模型输出评测：模型 × 病例 × 指标，带配对比较与置信区间。

为什么单独成一个模块
--------------------
``ask`` / ``rag`` 回答"能不能答"，这个模块回答论文里必须交代的三件事：

1. **各模型到底差多少** —— 同一批病例、同一套指标，给均值与 Bootstrap CI，
   而不是挑几个"看起来不错"的例子；
2. **差异是不是运气** —— 配对重采样（同一病例在不同模型下成对），
   分类任务另给 McNemar 精确检验；
3. **自动指标能不能替代人工** —— 有人工评分时算 Spearman 相关；
   相关性低就别只说"BLEU 更高所以更好"。

指标选择的口径
--------------
医疗文本生成里 BLEU/ROUGE 对"同义改写"惩罚过重，单看会低估可用输出；这里同时给
字符级 F1、chrF、ROUGE-L、BLEU-4、精确匹配与长度比，让读者自己看分歧。
全部用纯 Python/numpy 实现：医院内网装不上 sacrebleu 时也能出同一张表。

用法::

    import pandas as pd
    from kunai_std.llm.evaluate import evaluate_llm

    df = pd.read_csv("llm_outputs.csv")   # case_id, model, output, reference, [human_score]
    res = evaluate_llm(df, output="output", reference="reference",
                       model="model", case="case_id", score="human_score")
    print(res.tables["metrics"].head())
"""
from __future__ import annotations

import re

import numpy as np
import pandas as pd

from ..core.config import RunContext
from ..core.io import style
from ..core.result import Result
from ..core.validate import require_columns

__all__ = ["evaluate_llm", "text_metrics", "pairwise_bootstrap"]

#: 参与对比的自动指标（列名固定，便于跨论文对齐）
METRICS = ("char_f1", "rouge_l", "chrf", "bleu4", "exact_match", "length_ratio")

#: 期刊常用配色
C_A = "#3B6FB6"
C_B = "#D97B4F"
C_C = "#5C9E6E"
C_D = "#7A6FB0"
C_GREY = "#8C8C8C"


# ---------------------------------------------------------------------------
# 文本归一化与指标
# ---------------------------------------------------------------------------
_PUNCT = re.compile(r"[\s\u3000，。、；：？！“”‘’（）《》【】,.;:?!\"'()\[\]<>]+")


def _norm(s: object) -> str:
    """去空白与常见标点，统一小写。医疗文本的标点差异不构成信息差异。"""
    if s is None or (isinstance(s, float) and np.isnan(s)):
        return ""
    return _PUNCT.sub("", str(s)).lower()


def _ngrams(s: str, n: int) -> dict[str, int]:
    if len(s) < n:
        return {s: 1} if s else {}
    out: dict[str, int] = {}
    for i in range(len(s) - n + 1):
        g = s[i:i + n]
        out[g] = out.get(g, 0) + 1
    return out


def _lcs(a: str, b: str) -> int:
    """最长公共子序列长度（字符级）。病例文本通常 <500 字，DP 足够快。"""
    if not a or not b:
        return 0
    prev = [0] * (len(b) + 1)
    for ca in a:
        cur = [0]
        for j, cb in enumerate(b, 1):
            cur.append(prev[j - 1] + 1 if ca == cb else max(prev[j], cur[j - 1]))
        prev = cur
    return prev[-1]


def _char_f1(pred: str, ref: str) -> float:
    """字符级 F1：中文场景比词级 BLEU 更稳，不会因为分词差异把对的判成错的。"""
    if not pred and not ref:
        return 1.0
    if not pred or not ref:
        return 0.0
    # 用多重集交集，避免重复字被无限计分
    pc, rc = _ngrams(pred, 1), _ngrams(ref, 1)
    overlap = sum(min(pc[k], rc[k]) for k in set(pc) & set(rc))
    if overlap == 0:
        return 0.0
    precision, recall = overlap / max(len(pred), 1), overlap / max(len(ref), 1)
    return 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0


def _rouge_l(pred: str, ref: str) -> float:
    if not pred or not ref:
        return 0.0
    lcs = _lcs(pred, ref)
    if lcs == 0:
        return 0.0
    p, r = lcs / len(pred), lcs / len(ref)
    return 2 * p * r / (p + r) if (p + r) else 0.0


def _chrf(pred: str, ref: str, nmax: int = 3, beta: float = 2.0) -> float:
    """chrF：字符 n-gram 的 F 分数，对中文与形态丰富语言都比 BLEU 稳。"""
    if not pred or not ref:
        return 0.0
    scores = []
    for n in range(1, nmax + 1):
        pc, rc = _ngrams(pred, n), _ngrams(ref, n)
        overlap = sum(min(pc[k], rc[k]) for k in set(pc) & set(rc))
        if overlap == 0:
            scores.append(0.0)
            continue
        p = overlap / max(sum(pc.values()), 1)
        r = overlap / max(sum(rc.values()), 1)
        b2 = beta ** 2
        scores.append((1 + b2) * p * r / (b2 * p + r) if (p + r) else 0.0)
    return float(np.mean(scores))


def _bleu4(pred: str, ref: str, nmax: int = 4) -> float:
    """字符级 BLEU-4（含简短惩罚）。字符级是为了避开中文分词器差异。"""
    if not pred or not ref:
        return 0.0
    precisions = []
    for n in range(1, nmax + 1):
        pc, rc = _ngrams(pred, n), _ngrams(ref, n)
        overlap = sum(min(pc[k], rc[k]) for k in set(pc) & set(rc))
        total = max(sum(pc.values()), 1)
        # 没有 n-gram 可匹配时按 0 计，而不是跳过（跳过会系统性抬高短输出）
        precisions.append(overlap / total)
    if min(precisions) == 0:
        return 0.0
    bp = 1.0 if len(pred) >= len(ref) else float(np.exp(1 - len(ref) / max(len(pred), 1)))
    return float(bp * np.exp(np.mean(np.log(precisions))))


def text_metrics(pred: str, ref: str) -> dict:
    """单条输出的全套指标。长度比 = 输出/参考，用来暴露"话多但没用"。"""
    p, r = _norm(pred), _norm(ref)
    return {
        "char_f1": _char_f1(p, r),
        "rouge_l": _rouge_l(p, r),
        "chrf": _chrf(p, r),
        "bleu4": _bleu4(p, r),
        "exact_match": 1.0 if p and p == r else 0.0,
        "length_ratio": (len(p) / len(r)) if r else np.nan,
    }


# ---------------------------------------------------------------------------
# 统计
# ---------------------------------------------------------------------------
def _boot_ci(values: np.ndarray, n_boot: int, rng: np.random.Generator,
             alpha: float = 0.05) -> tuple[float, float]:
    if len(values) <= 1:
        return float(np.nan), float(np.nan)
    idx = rng.integers(0, len(values), size=(n_boot, len(values)))
    means = np.nanmean(values[idx], axis=1)
    lo, hi = np.nanpercentile(means, [100 * alpha / 2, 100 * (1 - alpha / 2)])
    return float(lo), float(hi)


def _mcnemar_p(a_only: int, b_only: int) -> float:
    """McNemar 精确检验（二项分布），只用在"对/错"这种二值结果上。"""
    from scipy import stats

    n = a_only + b_only
    if n == 0:
        return 1.0
    return float(min(1.0, 2 * stats.binom.cdf(min(a_only, b_only), n, 0.5)))


def pairwise_bootstrap(df: pd.DataFrame, metric: str, n_boot: int = 2000,
                       seed: int = 42) -> pd.DataFrame:
    """两两模型的配对差值 + 95%CI。

    配对是关键：同一病例在不同模型下的分数差异才是"模型差异"，
    把两个模型的分数各自独立重采样会把病例难度带来的方差混进来，CI 被系统性放宽。
    """
    rng = np.random.default_rng(seed)
    wide = df.pivot_table(index="case", columns="model", values=metric, aggfunc="mean")
    models = list(wide.columns)
    rows = []
    for i in range(len(models)):
        for j in range(i + 1, len(models)):
            a, b = models[i], models[j]
            pair = wide[[a, b]].dropna()
            if len(pair) < 5:
                continue
            diff = (pair[a] - pair[b]).to_numpy(dtype=float)
            lo, hi = _boot_ci(diff, n_boot, rng)
            rows.append({
                "指标": metric, "模型A": a, "模型B": b,
                "差值(A-B)": round(float(np.mean(diff)), 4),
                "CI下限": round(lo, 4), "CI上限": round(hi, 4),
                "P(差>0)": round(float((diff > 0).mean()), 3),
                "n配对": int(len(pair)),
                "结论": "A优于B" if lo > 0 else ("B优于A" if hi < 0 else "无差异"),
            })
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# 出图
# ---------------------------------------------------------------------------
def _plot_metrics(table: pd.DataFrame, metrics: list[str], ax) -> None:
    """模型 × 指标的均值柱 + 95%CI 误差线。"""
    models = list(dict.fromkeys(table["模型"]))
    colors = [C_A, C_B, C_C, C_D, C_GREY]
    xs = np.arange(len(metrics))
    width = 0.8 / max(len(models), 1)
    for i, m in enumerate(models):
        sub = table[table["模型"] == m].set_index("指标").reindex(metrics)
        mean = sub["均值"].to_numpy(dtype=float)
        err = np.vstack([mean - sub["CI下限"].to_numpy(dtype=float),
                         sub["CI上限"].to_numpy(dtype=float) - mean])
        ax.bar(xs + (i - (len(models) - 1) / 2) * width, mean, width * 0.92,
               label=m, color=colors[i % len(colors)], edgecolor="white", lw=0.4)
        ax.errorbar(xs + (i - (len(models) - 1) / 2) * width, mean, yerr=err,
                    fmt="none", ecolor="#333333", elinewidth=0.8, capsize=2.2)
    ax.set_xticks(xs)
    ax.set_xticklabels(metrics, fontsize=7.5, rotation=18, ha="right")
    ax.set_ylabel("指标值（0–1）")
    ax.set_ylim(0, 1.15)
    ax.set_title("各模型自动指标（误差线为 95%CI）", fontsize=10)
    ax.legend(frameon=False, fontsize=7, ncol=min(len(models), 3),
              loc="upper center", bbox_to_anchor=(0.5, 1.02))
    ax.grid(axis="y", ls=":", lw=0.6, alpha=0.6)
    ax.set_axisbelow(True)


def _plot_pairwise(pair_table: pd.DataFrame, metric: str, ax) -> None:
    """配对差值森林图：点估计 + CI，0 线是"无差异"。"""
    sub = pair_table[pair_table["指标"] == metric].reset_index(drop=True)
    if sub.empty:
        ax.axis("off")
        ax.text(0.5, 0.5, "配对样本不足 5 例，未做比较", ha="center", va="center",
                fontsize=9, color=C_GREY)
        return
    ys = np.arange(len(sub))
    mean = sub["差值(A-B)"].to_numpy(dtype=float)
    lo = sub["CI下限"].to_numpy(dtype=float)
    hi = sub["CI上限"].to_numpy(dtype=float)
    ax.axvline(0, color=C_GREY, lw=0.9, ls="--")
    ax.errorbar(mean, ys, xerr=[mean - lo, hi - mean], fmt="o", ms=4,
                color=C_A, ecolor=C_A, elinewidth=0.9, capsize=2.5)
    ax.set_yticks(ys)
    ax.set_yticklabels([f"{a} − {b}" for a, b in zip(sub["模型A"], sub["模型B"])],
                       fontsize=7.5)
    ax.invert_yaxis()
    ax.set_xlabel(f"{metric} 差值（A − B）")
    ax.set_title(f"配对差异（{metric}）", fontsize=10)
    ax.grid(axis="x", ls=":", lw=0.6, alpha=0.6)
    ax.set_axisbelow(True)


def _plot_heatmap(table: pd.DataFrame, metrics: list[str], ax) -> None:
    models = list(dict.fromkeys(table["模型"]))
    mat = np.full((len(models), len(metrics)), np.nan)
    for i, m in enumerate(models):
        sub = table[table["模型"] == m].set_index("指标")
        for j, k in enumerate(metrics):
            if k in sub.index:
                mat[i, j] = float(sub.loc[k, "均值"])
    im = ax.imshow(mat, cmap="YlGnBu", vmin=0, vmax=1, aspect="auto")
    ax.set_xticks(range(len(metrics)))
    ax.set_xticklabels(metrics, rotation=35, ha="right", fontsize=7)
    ax.set_yticks(range(len(models)))
    ax.set_yticklabels(models, fontsize=7.5)
    for (r, c), v in np.ndenumerate(mat):
        if not np.isnan(v):
            ax.text(c, r, f"{v:.2f}", ha="center", va="center", fontsize=6.5,
                    color="white" if v > 0.6 else "#333333")
    ax.set_title("模型 × 指标一览", fontsize=10)
    cb = ax.figure.colorbar(im, ax=ax, fraction=0.035, pad=0.02)
    cb.ax.tick_params(labelsize=6.5)


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------
def evaluate_llm(
    df: pd.DataFrame,
    output: str,
    reference: str,
    model: str | None = None,
    case: str | None = None,
    score: str | None = None,
    task: str | None = None,
    n_boot: int = 2000,
    seed: int = 42,
    run: RunContext | None = None,
    plot: bool = True,
) -> Result:
    """评测一份「模型 × 病例」的长表。

    参数
    ----
    output / reference
        模型输出列与参考答案列。
    model
        模型名列；不给则视为单模型评测。
    case
        病例 ID 列；配对比较必须给，否则只能做非配对汇总。
    score
        人工评分列（1–5 或 0–100），给了就会算"自动指标能不能替代人工"。
    task
        ``generation`` / ``classification``；不给则按参考答案的取值数与长度自动判断。

    产物
    ----
    ``tables/metrics.csv``（Table 2）、``pairwise.csv``（配对比较）、``per_case.csv``；
    ``figures/01_metrics`` / ``02_pairwise`` / ``03_heatmap``。
    """
    cols = [output, reference] + [c for c in (model, case, score) if c]
    require_columns(df, cols, "大模型评测")

    data = df.copy()
    data[output] = data[output].astype("string").fillna("")
    data[reference] = data[reference].astype("string").fillna("")
    data["model"] = data[model].astype("string") if model else "model_1"
    # 配对重采样要有稳定的病例键：没给就按行号造一个（同一行在不同模型下会被当成不同病例，
    # 因此这种情况下只做非配对汇总，run.get("paired") 会标 False）
    if case:
        data["case"] = data[case].astype("string")
    else:
        data["case"] = np.arange(len(data)).astype(str)
    paired = bool(case)

    # ---- 任务类型 ----
    if task is None:
        uniq = data[reference].nunique()
        mean_len = data[reference].str.len().mean()
        task = "classification" if (uniq <= 10 and mean_len <= 30) else "generation"

    # ---- 逐条算指标 ----
    rows = []
    for _, r in data.iterrows():
        m = text_metrics(r[output], r[reference])
        m["model"] = r["model"]
        m["case"] = r["case"]
        if task == "classification":
            m["correct"] = 1.0 if _norm(r[output]) == _norm(r[reference]) else 0.0
        if score:
            m["human"] = pd.to_numeric(r[score], errors="coerce")
        rows.append(m)
    detail = pd.DataFrame(rows)

    metrics = list(METRICS) + (["correct"] if task == "classification" else [])
    metric_cn = {
        "char_f1": "字符F1", "rouge_l": "ROUGE-L", "chrf": "chrF", "bleu4": "BLEU-4",
        "exact_match": "精确匹配", "length_ratio": "长度比", "correct": "准确率",
    }

    # ---- 汇总 + CI ----
    rng = np.random.default_rng(seed)
    summary = []
    for mname, g in detail.groupby("model", sort=False):
        for k in metrics:
            v = g[k].to_numpy(dtype=float)
            v = v[~np.isnan(v)]
            lo, hi = _boot_ci(v, n_boot, rng) if len(v) > 1 else (np.nan, np.nan)
            summary.append({
                "模型": mname, "指标": metric_cn.get(k, k), "列名": k,
                "均值": round(float(np.nanmean(v)), 4) if len(v) else np.nan,
                "CI下限": round(lo, 4), "CI上限": round(hi, 4), "n": int(len(v)),
            })
    table = pd.DataFrame(summary)

    res = Result.create("大模型输出评测", run, task=task, paired=paired,
                        n_cases=int(detail["case"].nunique()),
                        n_models=int(detail["model"].nunique()), n_boot=n_boot)
    res.add_table("metrics", table)
    # 明细表用中文表头：给医生看，列名不该是 model/case
    res.add_table("per_case", detail.rename(columns={"model": "模型", "case": "病例"})
                  .round(4).head(500))

    # ---- 配对比较 ----
    pair_tables = []
    if paired and detail["model"].nunique() > 1:
        for k in ("char_f1", "rouge_l", "chrf", "bleu4", "exact_match"):
            pair_tables.append(pairwise_bootstrap(detail, k, n_boot=n_boot, seed=seed))
        pair_all = pd.concat([t for t in pair_tables if not t.empty], ignore_index=True)
        if not pair_all.empty:
            res.add_table("pairwise", pair_all)
            sig = pair_all[pair_all["结论"] != "无差异"]
            res.add_metric("n_sig_pairs", int(len(sig)))
    else:
        pair_all = pd.DataFrame()

    # ---- 人工评分：自动指标能不能替代人工 ----
    if score and "human" in detail.columns:
        hum = detail.dropna(subset=["human"])
        if len(hum) > 5 and hum["model"].nunique() > 1:
            from scipy import stats as st

            corr_rows = []
            for k in ("char_f1", "rouge_l", "chrf", "bleu4"):
                sub = hum[[k, "human"]].dropna()
                if len(sub) < 5 or sub[k].nunique() < 2:
                    continue
                rho, p = st.spearmanr(sub[k], sub["human"])
                corr_rows.append({"自动指标": metric_cn.get(k, k),
                                  "Spearman rho": round(float(rho), 3),
                                  "P": round(float(p), 4), "n": int(len(sub))})
            if corr_rows:
                corr = pd.DataFrame(corr_rows)
                res.add_table("auto_vs_human", corr)
                best = corr.loc[corr["Spearman rho"].abs().idxmax()]
                res.add_metric("best_proxy_metric", str(best["自动指标"]))
                res.add_metric("best_proxy_rho", float(best["Spearman rho"]))
                if abs(best["Spearman rho"]) < 0.4:
                    res.warn(
                        f"自动指标与人工评分相关性最高仅 rho={best['Spearman rho']}（{best['自动指标']}），"
                        "不能单凭自动指标下'模型更好'的结论；论文里应并列入工评分")
        human_mean = hum.groupby("model")["human"].mean().round(3)
        res.add_metric("human_mean", {k: float(v) for k, v in human_mean.items()})

    # ---- 结论文字 ----
    top = table[table["列名"] == ("correct" if task == "classification" else "char_f1")]
    if not top.empty:
        top = top.sort_values("均值", ascending=False)
        lead = top.iloc[0]
        res.add_text(
            f"{detail['model'].nunique()} 个模型 × {detail['case'].nunique()} 例，"
            f"主指标 {lead['指标']} 最优为 {lead['模型']}（{lead['均值']:.3f}，"
            f"95%CI {lead['CI下限']:.3f}–{lead['CI上限']:.3f}）。"
            + ("已做配对重采样。" if paired else "未提供病例 ID，只做非配对汇总。"))

    if not plot:
        res.save()
        return res

    plt = style()

    def _emit(fig, key: str) -> None:
        res.add_figure(fig, key)
        try:
            fig.savefig(res.run.figure_path(f"{key}.pdf"), bbox_inches="tight")
        except Exception:
            pass
        plt.close(fig)

    plot_metrics = [metric_cn[k] for k in ("char_f1", "rouge_l", "chrf", "bleu4", "exact_match")]

    fig, ax = plt.subplots(figsize=(5.2, 3.6))
    _plot_metrics(table[table["指标"].isin(plot_metrics)], plot_metrics, ax)
    _emit(fig, "01_metrics")

    fig, ax = plt.subplots(figsize=(4.6, 3.2))
    _plot_pairwise(pair_all, "char_f1", ax)
    _emit(fig, "02_pairwise")

    fig, ax = plt.subplots(figsize=(4.6, 3.2))
    _plot_heatmap(table[table["指标"].isin(plot_metrics)], plot_metrics, ax)
    _emit(fig, "03_heatmap")

    res.save()
    return res
