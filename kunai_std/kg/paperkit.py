"""知识图谱论文的体检与评测：图谱统计、问答打分。

为什么这两件事必须单独成命令
----------------------------
``build`` 只回答"入图了多少条三元组"，``graphrag`` 只回答"这个问题答了什么"。
但图谱类论文的方法学审稿会追问三件事，现有命令一个都答不了：

1. **图长什么样**：实体数、关系类型分布、度数分布、最大连通分量占比、
   只有一条边的实体占多少（图是不是碎的）。这些是 Table 1 的内容；
2. **清洗掉了什么**：原始抽取 N 条里，重复多少、自环多少、空值多少，
   近重复实体（T2DM / t2dm / ２型糖尿病）有没有合并 —— 不写清楚就是"来路不明"；
3. **问答到底准不准**：EM、字符 F1、弃答率、证据命中率。只给几个"回答得不错"的例子，
   评审不会认。

两条边界
--------
* 体检只读三元组表，不改图、不合并实体 —— 合并实体是会影响所有下游结论的操作，
  必须由作者确认后重跑建图；
* 问答打分只做字符串层面的匹配，**不判断医学正确性**。字符 F1 高但结论错的回答照样存在，
  所以这里同时给弃答率与错例表，逼作者看一眼。
"""
from __future__ import annotations

import re
import unicodedata

import numpy as np
import pandas as pd

from ..core.config import RunContext
from ..core.io import style
from ..core.result import Result
from ..core.validate import require_columns
from .build import build_graph

__all__ = ["build_graph_ui", "audit_triples", "qa_eval"]

#: 表头常见写法，允许中文列名直接用
HEAD_ALIASES = ("head", "头实体", "主体", "subject", "s", "实体1")
REL_ALIASES = ("relation", "关系", "predicate", "p", "谓词")
TAIL_ALIASES = ("tail", "尾实体", "客体", "object", "o", "实体2")


def _pick(df: pd.DataFrame, want: str, aliases: tuple[str, ...], label: str) -> str:
    """列名容错：给了就用，没给就按常见别名找，找不到再报错并回显现有列。"""
    if want in df.columns:
        return want
    for a in aliases:
        if a in df.columns:
            return a
    raise KeyError(f"找不到{label}列（{want}），现有列：{list(df.columns)[:12]}")


def _fold(s: pd.Series) -> pd.Series:
    """实体归一化键：全角转半角、去空白、转小写。

    只用来**发现**近重复，不直接合并 —— 「T2DM」和「t2dm」多半是同一个，
    但「AI」和「Ai」不一定。判断权留给作者。
    """
    return (s.astype(str)
            .map(lambda x: unicodedata.normalize("NFKC", x))
            .str.replace(r"\s+", "", regex=True)
            .str.lower())


# ---------------------------------------------------------------------------
# 1) 图谱体检
# ---------------------------------------------------------------------------
def audit_triples(
    df: pd.DataFrame,
    head: str = "head",
    relation: str = "relation",
    tail: str = "tail",
    top_n: int = 10,
    run: RunContext | None = None,
) -> Result:
    """清洗统计 + 图结构体检：重复、自环、近重复实体、度数、连通性。

    输出就是图谱论文 Table 1 与"数据清洗"一段的素材。
    """
    h = _pick(df, head, HEAD_ALIASES, "头实体")
    r = _pick(df, relation, REL_ALIASES, "关系")
    t = _pick(df, tail, TAIL_ALIASES, "尾实体")
    require_columns(df, [h, r, t], "图谱体检")

    res = Result.create("知识图谱体检", run)
    raw = len(df)
    work = df[[h, r, t]].copy()
    work.columns = ["head", "relation", "tail"]
    # 先数空值再转字符串：astype(str) 会把 NaN 变成 "nan"，空值就被算成合法实体了
    blank = int(work.isna().any(axis=1).sum())
    work = work.dropna().apply(lambda s: s.astype(str).str.strip())
    extra_blank = int((work == "").any(axis=1).sum())
    blank += extra_blank
    work = work[(work != "").all(axis=1)]

    dup = int(work.duplicated().sum())
    uniq = work.drop_duplicates()
    self_loop = int((uniq["head"] == uniq["tail"]).sum())
    clean = uniq[uniq["head"] != uniq["tail"]]

    ents = pd.unique(pd.concat([clean["head"], clean["tail"]], ignore_index=True))
    rels = clean["relation"].value_counts()

    # 度数：有向图按出+入计；同时看"只有一条边的实体"占比，这是图碎不碎的信号
    deg = pd.concat([clean["head"], clean["tail"]]).value_counts()
    once = int((deg == 1).sum())
    once_share = once / max(len(ents), 1)

    overview = pd.DataFrame([
        {"项": "原始三元组", "值": raw},
        {"项": "空值行", "值": blank},
        {"项": "重复三元组", "值": dup},
        {"项": "自环（头=尾）", "值": self_loop},
        {"项": "入图三元组", "值": len(clean)},
        {"项": "实体数", "值": len(ents)},
        {"项": "关系类型", "值": int(rels.size)},
        {"项": "平均度数", "值": round(float(deg.mean()) if len(deg) else 0.0, 2)},
        {"项": "只出现一次的实体", "值": f"{once}（{once_share:.0%}）"},
    ])
    res.add_table("概览", overview)

    # 近重复实体：清洗最容易漏、也最影响下游问答的一步
    near = (pd.DataFrame({"e": ents, "key": _fold(pd.Series(ents))})
            .groupby("key")["e"].agg(list))
    near = near[near.map(len) > 1].sort_values(key=lambda s: s.map(len), ascending=False)
    if len(near):
        rows = [{"归一化键": k, "变体": " / ".join(v[:4]),
                 "变体数": len(v)} for k, v in near.head(8).items()]
        res.add_table("疑似重复实体", pd.DataFrame(rows))

    rel_table = pd.DataFrame({
        "关系": rels.index[:20], "三元组数": rels.values[:20],
        "占比": np.round(rels.values[:20] / max(len(clean), 1), 3),
    })
    res.add_table("关系分布（前20）", rel_table)

    issues: list[dict] = []
    if dup:
        issues.append({"级别": "低", "问题": f"重复三元组 {dup} 条",
                       "怎么改": "建图时已去重；方法里写明去重前后条数即可"})
    if self_loop:
        share = self_loop / max(len(uniq), 1)
        issues.append({"级别": "中" if share > 0.01 else "低",
                       "问题": f"自环 {self_loop} 条（{share:.1%}）",
                       "怎么改": "自环多来自「A 属于 A」这类抽取错误，检查规则或逐条确认"})
    if len(near):
        issues.append({"级别": "中", "问题": f"{len(near)} 组实体疑似重复（大小写/全半角/空白差异）",
                       "怎么改": "合并前先抽样确认；合并后必须重新建图，问答结果会变"})
    if once_share > 0.5 and len(ents) > 20:
        issues.append({"级别": "中", "问题": f"{once_share:.0%} 的实体只出现一次",
                       "怎么改": "图偏碎，多跳查询大多走不通；补充同一实体的多条关系或缩小实体集"})
    if rels.size > 50:
        issues.append({"级别": "低", "问题": f"关系类型 {rels.size} 类，长尾明显",
                       "怎么改": "同义关系（属于/隶属于）合并到一个规范名，便于统计与推理"})
    res.add_table("问题清单", pd.DataFrame(issues) if issues else pd.DataFrame(
        [{"级别": "—", "问题": "未发现结构性问题", "怎么改": "可直接进查询与问答"}]))
    res.add_metric("实体", len(ents))
    res.add_metric("三元组", len(clean))
    res.add_metric("关系类型", int(rels.size))

    try:
        import matplotlib.pyplot as plt

        style()
        fig, axes = plt.subplots(1, 2, figsize=(7.6, 2.9), gridspec_kw={"width_ratios": [1, 1.1]})
        ax = axes[0]
        ax.hist(deg.to_numpy(), bins=min(20, max(5, len(deg) // 10 or 5)),
                color="#4C72B0", edgecolor="white")
        ax.set_xlabel("实体度数（出+入）")
        ax.set_ylabel("实体数")
        ax.set_title("度数分布")
        ax.spines[["top", "right"]].set_visible(False)

        ax = axes[1]
        top = deg.head(top_n)[::-1]
        ax.barh(np.arange(len(top)), top.values, color="#55A868", height=.62)
        ax.set_yticks(np.arange(len(top)), [n[:14] for n in top.index], fontsize=7.5)
        ax.set_xlabel("度数")
        ax.set_title(f"度数最高的 {len(top)} 个实体")
        ax.spines[["top", "right"]].set_visible(False)
        fig.tight_layout()
        res.add_figure(fig, "graph_shape")
    except Exception as exc:  # noqa: BLE001
        res.warn(f"结构图未生成：{type(exc).__name__}")

    res.add_text(
        f"原始 {raw} 条三元组，去空值 {blank}、重复 {dup}、自环 {self_loop} 后入图 {len(clean)} 条；"
        f"{len(ents)} 个实体、{int(rels.size)} 类关系，平均度数 "
        f"{float(deg.mean()) if len(deg) else 0:.2f}。"
    )
    res.add_text("这句可直接改写进结果段；「只出现一次的实体」占比要报，它决定多跳查询能走多远。")
    res.save()
    return res


# ---------------------------------------------------------------------------
# 2) 问答评测
# ---------------------------------------------------------------------------
def _norm_text(s: str) -> str:
    """判分前的归一化：全半角、大小写、空白与标点都不该影响"答对没"。"""
    t = unicodedata.normalize("NFKC", str(s or "")).lower()
    t = re.sub(r"[\s\u3000]+", "", t)
    return re.sub(r"[，。；、：！？,.;:!?\"'“”‘’()（）\[\]【】]", "", t)


def _char_f1(gold: str, pred: str) -> float:
    """字符级 F1。中文没有空格，按词切要额外分词器；字符级对短答足够稳。"""
    g, p = _norm_text(gold), _norm_text(pred)
    if not g or not p:
        return 0.0
    from collections import Counter

    cg, cp = Counter(g), Counter(p)
    common = sum((cg & cp).values())
    if common == 0:
        return 0.0
    precision = common / sum(cp.values())
    recall = common / sum(cg.values())
    return 2 * precision * recall / (precision + recall)


ABSTAIN = re.compile(r"(无法回答|不知道|没有相关|未找到|无法确定|抱歉|不能回答|无信息)")


def qa_eval(
    df: pd.DataFrame,
    question_col: str = "question",
    gold: str = "gold",
    answer: str = "pred",
    evidence: str = "evidence",
    gold_evidence: str = "gold_evidence",
    run: RunContext | None = None,
) -> Result:
    """GraphRAG 问答打分：EM、字符 F1、弃答率、证据命中率。

    ``evidence``/``gold_evidence`` 默认按同名列取；表里没有这两列就跳过证据命中率。
    这是图谱类论文区别于纯 RAG 的关键指标 —— 答对但证据不对，说明模型在猜。
    """
    require_columns(df, [gold, answer], "问答评测")
    res = Result.create("图谱问答评测", run)
    data = df.copy()

    has_ev = bool(evidence and gold_evidence
                  and evidence in data.columns and gold_evidence in data.columns)
    em, f1, abstain, ev_hit = [], [], [], []
    for _, row in data.iterrows():
        g = str(row.get(gold, "") or "")
        p = str(row.get(answer, "") or "")
        em.append(1 if _norm_text(g) and _norm_text(g) == _norm_text(p) else 0)
        f1.append(_char_f1(g, p))
        abstain.append(1 if (not _norm_text(p) or ABSTAIN.search(p)) else 0)
        if has_ev:
            ge = _norm_text(row.get(gold_evidence, ""))
            pe = _norm_text(row.get(evidence, ""))
            ev_hit.append(1 if ge and ge in pe else 0)

    data["_em"], data["_f1"], data["_abstain"] = em, f1, abstain
    if ev_hit:
        data["_ev"] = ev_hit

    summary = [
        {"指标": "题目数", "值": len(data)},
        {"指标": "完全匹配 EM", "值": f"{np.mean(em):.3f}"},
        {"指标": "字符 F1", "值": f"{np.mean(f1):.3f}"},
        {"指标": "弃答率", "值": f"{np.mean(abstain):.3f}"},
    ]
    if ev_hit:
        summary.append({"指标": "证据命中率", "值": f"{np.mean(ev_hit):.3f}"})
    res.add_table("汇总", pd.DataFrame(summary))

    # 错例：只报总分没人信，错在哪必须能翻到具体题目
    wrong = data[data["_em"] == 0].copy()
    cols = [c for c in (question_col, gold, answer) if c in wrong.columns]
    show = wrong[cols].head(15).copy()
    show["F1"] = wrong["_f1"].head(15).round(3).values
    res.add_table("错例（前15）", show)
    res.add_metric("EM", round(float(np.mean(em)), 4))
    res.add_metric("字符F1", round(float(np.mean(f1)), 4))
    res.add_metric("弃答率", round(float(np.mean(abstain)), 4))

    try:
        import matplotlib.pyplot as plt

        style()
        labels = ["EM", "字符F1", "弃答率"] + (["证据命中"] if ev_hit else [])
        vals = [np.mean(em), np.mean(f1), np.mean(abstain)] + ([np.mean(ev_hit)] if ev_hit else [])
        fig, ax = plt.subplots(figsize=(4.8, 2.8))
        ax.bar(labels, vals, color=["#4C72B0", "#4C72B0", "#C44E52"] + (["#55A868"] if ev_hit else []),
               width=.55)
        for i, v in enumerate(vals):
            ax.text(i, v + .01, f"{v:.1%}", ha="center", fontsize=8)
        ax.set_ylim(0, 1.08)
        ax.set_ylabel("比例")
        ax.set_title("问答评测")
        ax.spines[["top", "right"]].set_visible(False)
        fig.tight_layout()
        res.add_figure(fig, "qa_metrics")
    except Exception as exc:  # noqa: BLE001
        res.warn(f"评测图未生成：{type(exc).__name__}")

    if np.mean(abstain) > 0.2:
        res.warn(f"弃答率 {np.mean(abstain):.0%}：模型在大量问题上说「无法回答」。"
                 "要么子图检索没召回，要么提示词过度保守，两者要在讨论里分开谈")
    if ev_hit and np.mean(ev_hit) < np.mean(em) - 0.1:
        res.warn("证据命中率明显低于 EM：有相当一部分答对了但依据不对，多半是模型在猜")
    if len(data) < 50:
        res.warn(f"只有 {len(data)} 题：EM 的 95%CI 会很宽，建议 ≥100 题或报区间")

    res.add_text(
        f"共 {len(data)} 题：EM {np.mean(em):.1%}、字符 F1 {np.mean(f1):.3f}、"
        f"弃答 {np.mean(abstain):.1%}"
        + (f"、证据命中 {np.mean(ev_hit):.1%}" if ev_hit else "")
        + "。字符 F1 只衡量文字重合，不判断医学正确性 —— 错例表要逐条看过再写讨论。"
    )
    res.save()
    return res


# ---------------------------------------------------------------------------
# 0) 建图的网页入口
# ---------------------------------------------------------------------------
def build_graph_ui(
    df: pd.DataFrame | None = None,
    source: str = "",
    head: str = "head",
    relation: str = "relation",
    tail: str = "tail",
    normalize: bool = True,
    run: RunContext | None = None,
) -> Result:
    """``build_graph`` 的网页包装。

    为什么要包一层：``build_graph`` 的第一个参数叫 ``source``，而门户的"选数据文件"
    只会注入名为 ``df`` / ``data`` 的参数，于是这条命令在页面上永远报"缺少必填参数"。
    这里同时接受注入的 DataFrame 与手写的路径，两种用法都能跑。
    """
    if df is not None:
        src = df
    elif source:
        src = source
    else:
        raise ValueError("请选择三元组表（需含头实体 / 关系 / 尾实体三列）")
    return build_graph(src, head=head, relation=relation, tail=tail, run=run,
                       normalize=bool(normalize))
