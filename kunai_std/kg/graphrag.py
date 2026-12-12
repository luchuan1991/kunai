"""GraphRAG：先在图里找证据，再让大模型基于证据作答。

与普通 RAG 的差别
----------------
普通 RAG 检索的是"文本片段"，GraphRAG 检索的是"关系路径"。对中医/机制类问题
（"四君子汤为什么能治脾胃气虚"）后者更可靠，因为答案是结构化的因果链，
而且每条边都能回溯到建图时的原始三元组。

流程：问句 → 匹配实体 → 取 k 跳子图 → 三元组文本化 → 模板约束作答 → 引用行号
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from ..core.config import RunContext
from ..core.result import Result
from ..llm.client import LLMClient, LLMError
from ..llm.prompts import render
from .query import as_graph
from .store import Graph


def graph_answer(
    graph: Graph | str | Path,
    question: str,
    client: LLMClient | None = None,
    hops: int = 2,
    run: RunContext | None = None,
    max_triples: int = 40,
) -> Result:
    """基于子图作答；没有大模型时退化为"给证据 + 让医生自己判断"。"""
    g = as_graph(graph)
    seeds = g.match_entities(question)
    if not seeds:
        res = Result.create("GraphRAG 问答", run, question=question, seeds=0)
        res.add_text("问句中没有匹配到图谱实体。请确认实体名（或先补图谱）。")
        res.save()
        return res

    edges: list[tuple[str, str, str]] = []
    seen = set()
    for s in seeds[:3]:
        for e in g.k_hop(s, hops):
            if e not in seen:
                seen.add(e)
                edges.append(e)
    edges = edges[:max_triples]

    lines = [f"({i}) {h} -{r}-> {t}" for i, (h, r, t) in enumerate(edges, 1)]
    res = Result.create("GraphRAG 问答", run, question=question,
                        seeds=len(seeds), triples=len(edges))
    res.add_table("evidence", pd.DataFrame(
        edges, columns=["头实体", "关系", "尾实体"]
    ))
    res.add_metric("seed_entities", seeds[:5])

    if client is None:
        try:
            client = LLMClient.from_env()
        except LLMError:
            client = None

    if client is None:
        res.add_text("未配置大模型，仅返回检索到的关系证据：\n" + "\n".join(lines))
        res.save()
        return res

    system, user = render("kg_answer", triples="\n".join(lines), question=question)
    answer = client.chat([
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ])
    res.add_text(answer)
    res.add_metric("answer_chars", len(answer))
    res.save()
    return res
