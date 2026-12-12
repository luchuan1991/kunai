"""建图：从三元组 CSV 或自由文本构建知识图谱。

两条路径
--------
1. **结构化**：已有 ``head,relation,tail`` 三列（人工标注、文献抽取、数据库导出），
   直接 :func:`build_graph` —— 这是最可靠的方式。
2. **半结构化**：只有文本 + 一份术语词典（如中医证候/方剂/药物名），
   用 :func:`extract_triples` 做"共现 + 规则"抽取。**必须人工复核**，
   不要把它当成自动抽取的终点。
"""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from ..core.config import RunContext
from ..core.result import Result
from .store import Graph

#: 常见的关系同义写法 → 标准关系名
RELATION_ALIASES = {
    "治疗": "主治", "用于": "主治", "适应症": "主治", "主治证候": "主治",
    "包含": "组成", "含有": "组成", "药物组成": "组成",
    "功效是": "功效", "作用": "功效",
    "表现是": "表现", "症状": "表现",
    "治法为": "治法", "治则": "治法",
}


def _norm_relation(r: str) -> str:
    r = str(r).strip()
    return RELATION_ALIASES.get(r, r)


def build_graph(
    source: str | Path | pd.DataFrame,
    head: str = "head",
    relation: str = "relation",
    tail: str = "tail",
    run: RunContext | None = None,
    normalize: bool = True,
) -> Result:
    """从 CSV/DataFrame 建图，返回 Result（``tables["triples"]`` 为入图三元组）。"""
    if isinstance(source, pd.DataFrame):
        df = source.copy()
    else:
        df = pd.read_csv(source, encoding="utf-8-sig")
    for col in (head, relation, tail):
        if col not in df.columns:
            raise KeyError(f"缺少列 {col}，现有列：{list(df.columns)}")

    df = df[[head, relation, tail]].dropna()
    df.columns = ["head", "relation", "tail"]
    if normalize:
        df["relation"] = df["relation"].map(_norm_relation)
    df = df.apply(lambda s: s.astype(str).str.strip()).drop_duplicates()
    df = df[(df != "").all(axis=1)]

    g = Graph()
    added = g.add_many(df.itertuples(index=False, name=None))
    stats = g.stats()

    res = Result.create("知识图谱构建", run, triples=len(g), entities=stats["实体"],
                        relation_types=stats["关系类型"])
    res.add_table("triples", g.to_frame())
    res.add_table("stats", pd.DataFrame(
        [{"指标": k, "值": v} for k, v in stats.items() if k != "关系分布"]
    ))
    if len(df) != added:
        res.warn(f"去重后新增 {added} 条（输入 {len(df)} 条，重复或空值已跳过）")
    res.add_text(
        f"入图 {len(g)} 条三元组，{stats['实体']} 个实体，{stats['关系类型']} 类关系。"
    )
    # 图对象落盘，供后续查询复用（用 res.run，而不是入参 run，后者可能为 None）
    graph_path = g.save(res.run.dir / "graph.jsonl")
    res.add_metric("graph_path", str(graph_path))
    res.save()
    return res


def extract_triples(
    text: str,
    dictionary: dict[str, list[str]],
    window: int = 60,
    relation: str = "共现",
) -> list[tuple[str, str, str]]:
    """基于词典的规则抽取：同一句内实体共现即建边。

    ``dictionary`` 形如 ``{"方剂": ["四君子汤", ...], "药物": ["人参", ...]}``。
    返回 ``(实体A, 关系, 实体B)`` 列表，**需人工复核**后再入图。
    """
    flat: list[tuple[str, str]] = []
    for typ, names in dictionary.items():
        for n in names:
            flat.append((n, typ))
    flat.sort(key=lambda x: len(x[0]), reverse=True)  # 长词优先，避免"人参"吃掉"人参养荣汤"

    triples: list[tuple[str, str, str]] = []
    sentences = re.split(r"[。；;\n]", text or "")
    for sent in sentences:
        hits = []
        used_spans: list[tuple[int, int]] = []
        for name, typ in flat:
            for m in re.finditer(re.escape(name), sent):
                span = (m.start(), m.end())
                if any(not (span[1] <= a or span[0] >= b) for a, b in used_spans):
                    continue
                used_spans.append(span)
                hits.append((m.start(), name, typ))
        hits.sort()
        for i in range(len(hits)):
            for j in range(i + 1, len(hits)):
                if hits[j][0] - hits[i][0] > window:
                    break
                a, b = hits[i][1], hits[j][1]
                if a != b:
                    triples.append((a, relation, b))
    return triples


def dictionary_from_csv(path: str | Path, name_col: str, type_col: str) -> dict[str, list[str]]:
    """从"名称,类型"两列的 CSV 构造词典。"""
    df = pd.read_csv(path, encoding="utf-8-sig")
    for c in (name_col, type_col):
        if c not in df.columns:
            raise KeyError(f"缺少列 {c}，现有列：{list(df.columns)}")
    out: dict[str, list[str]] = {}
    for name, typ in zip(df[name_col].astype(str), df[type_col].astype(str)):
        out.setdefault(typ, []).append(name.strip())
    return out


def export_cypher(
    graph_path: str | Path, out_path: str | Path, label: str = "Entity"
) -> Path:
    """把 graph.jsonl 转成 Cypher 脚本（给 Neo4j 导入）。"""
    g = Graph.load(graph_path)
    stmts = g.to_cypher(label)
    p = Path(out_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(stmts), encoding="utf-8")
    return p
