"""血液透析知识增强引擎（图谱 + 证据溯源 + 论文链路）。

迁移来源
--------
本模块把「植物病害知识问答系统（GraphRAG + LLM）」的能力迁到血液透析领域，
**不沿用其 Flask / Neo4j / FAISS 运行时**，只保留它的核心机制：

1. 关键词 → 实体链接 → k 跳邻居扩展 → 结构化上下文（原 ``graph_retriever``）；
2. 上下文约束 LLM 生成、禁止编造（原 ``routes/qa.py`` 的 system prompt）；
3. 三元组入库前的类型校验（原 ``triplet_extractor`` + ``config.NODE_TYPES``）。

为什么弃用 Neo4j
----------------
原系统要求 bolt 服务 + 口令 + 建约束脚本。临床科室的机器上多一个常驻服务，
就多一个「换台电脑就跑不起来」的理由。本模块用内存属性图 + JSON 版本库：
种子库随代码走、用户导入层单独落在 ``var/kg/``，两份都可 diff、可回滚。
需要 Neo4j 时再导出 Cypher（``to_cypher``），而不是把它设成前提。

四条不可让步的约束
------------------
* **每条三元组必须有出处**（``source_id``）。没有出处就不入库——这是本库与
  「大模型凭记忆回答」的唯一区别，也是能不能把结论写进论文的分水岭。
* **答不出来就说答不出来**。检索到的证据为空时返回 ``mode="no_evidence"``，
  不做「根据一般知识推测」。临床上，一个笃定的错误答案比「我没查到」危险得多。
* **数字必须能在证据里找到**。LLM 写出的答案逐个提取数字，凡在证据文本中
  找不到的，标 ``unverified_numbers`` 并在界面显眼提示。
* **草稿不含结果数值**。草稿只给结构与占位，具体数字必须由作者从自己的
  分析结果填入；平台不替作者「估」一个 AUC。

对外入口只有 :func:`overview` / :func:`search` / :func:`subgraph` / :func:`ask`
/ :func:`topics` / :func:`outline` / :func:`evidence_table` / :func:`draft`
/ :func:`ingest`，由 ``app/api/hd.py`` 暴露为 HTTP 接口。
"""

from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

from .config import BASE_DIR, VAR_DIR

# ---------------------------------------------------------------------------
# 路径与缓存
# ---------------------------------------------------------------------------
KG_DIR = BASE_DIR / "content" / "kg"
ONTOLOGY_FILE = KG_DIR / "hd_ontology.json"
SEED_FILE = KG_DIR / "hd_seed.json"
RESOURCING_FILE = KG_DIR / "hd_resourcing.json"
USER_FILE = VAR_DIR / "kg" / "hd_user.json"

#: 单次检索的规模上限。不设上限时，一个「透析」就能把整张图拉进来，
#: 上下文塞满、LLM 反而更容易跑偏。
MAX_NODES = 60
MAX_EDGES = 160

_cache: dict[str, Any] = {"stamp": None, "graph": None}

#: 关系 → 中文谓词。用于确定性答案的句子生成，不用 LLM 也能读。
REL_CN: dict[str, str] = {}

#: 关系 → 句子模板（head 在前）。中文的语序与英文主谓宾不同：
#: 「A CAUSED_BY B」读作「A 由 B 引起」，直接拼「A 由…引起 B」是病句。
#: 这些模板是证据原文之外唯一的「加工」，所以逐条写死，不做自动生成。
REL_TEMPLATE: dict[str, str] = {
    "HAS_RISK_FACTOR": "{h}的危险因素包括{t}",
    "MEASURED_BY": "{h}可通过{t}监测",
    "OCCURS_AT": "{h}好发于{t}",
    "CAUSED_BY": "{h}主要由{t}引起",
    "TREATED_BY": "{h}可采用{t}治疗",
    "PREVENTED_BY": "{h}可通过{t}预防",
    "LEADS_TO": "{h}可导致{t}",
    "AFFECTS": "{h}影响{t}",
    "PREDICTS": "{h}可预测{t}",
    "RECOMMENDS": "{h}推荐{t}",
    "REPORTED_IN": "{h}记载于{t}",
    "ASSOCIATED_WITH": "{h}与{t}相关",
    "CONTRAINDICATED_IN": "{h}不推荐常规用于{t}",
    "APPLIES_TO": "{h}适用于{t}",
}

#: 从尾部往回读时的说法（问题是关于 tail 实体时用）。
REL_TEMPLATE_REV: dict[str, str] = {
    "HAS_RISK_FACTOR": "{x}是{y}的危险因素",
    "MEASURED_BY": "{x}可用于监测{y}的变化",
    "OCCURS_AT": "{x}是{y}的常见部位",
    "CAUSED_BY": "{x}是{y}的主要机制或病因",
    "TREATED_BY": "{x}是{y}的治疗方式之一",
    "PREVENTED_BY": "{x}可用于预防{y}",
    "LEADS_TO": "{x}常继发于{y}",
    "AFFECTS": "{x}是受{y}影响的结局",
    "PREDICTS": "{x}可由{y}预测",
    "RECOMMENDS": "{x}被{y}推荐",
    "REPORTED_IN": "{y}记载于{x}",
    "ASSOCIATED_WITH": "{x}与{y}相关",
    "CONTRAINDICATED_IN": "{y}在{x}中不作为常规推荐",
    "APPLIES_TO": "{y}适用于{x}",
}


class KGError(RuntimeError):
    """知识库不可用（文件缺失/格式错误）。由 API 层转成 503 并给出修复指引。"""


# ---------------------------------------------------------------------------
# 载入与校验
# ---------------------------------------------------------------------------
def _read_json(path: Path) -> dict:
    if not path.is_file():
        raise KGError(f"知识库文件缺失：{path.name}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise KGError(f"{path.name} 不是合法 JSON（第 {exc.lineno} 行）：{exc.msg}") from exc


def _stamp() -> tuple:
    """三个文件的 (mtime, size) —— 任一被改动就重建缓存。"""
    out = []
    for p in (ONTOLOGY_FILE, SEED_FILE, USER_FILE):
        try:
            st = p.stat()
            out.append((st.st_mtime, st.st_size))
        except OSError:
            out.append(None)
    return tuple(out)


def _norm(text: str) -> str:
    """实体名归一化：去空白/标点、统一小写。用于链接时的宽容匹配。"""
    return re.sub(r"[\s　,，。；;：:、（）()\[\]【】\"'“”‘’?？!！/\\\-_·.]", "", str(text)).lower()


def _edge_key(head: str, rel: str, tail: str) -> str:
    """一条关系的稳定键。实体 id 与关系名都不含 ``|``，用它做分隔不会歧义。"""
    return f"{head}|{rel}|{tail}"


class Graph:
    """只读属性图：节点表 + 双向邻接表。"""

    def __init__(self, onto: dict, seed: dict, user: dict | None = None) -> None:
        self.onto = onto
        self.node_types: dict[str, dict] = {t["key"]: t for t in onto["node_types"]}
        self.rel_types: dict[str, dict] = {r["key"]: r for r in onto["relation_types"]}
        for key, spec in self.rel_types.items():
            REL_CN[key] = spec["cn"]

        self.sources: dict[str, dict] = {s["id"]: s for s in seed.get("sources", [])}
        self.nodes: dict[str, dict] = {}
        self.alias: dict[str, str] = {}
        self.out: dict[str, list[tuple[str, str, str]]] = {}
        self.inc: dict[str, list[tuple[str, str, str]]] = {}
        self.edges: list[dict] = []
        self.warnings: list[str] = []
        self.origin: dict[str, str] = {}          # 节点 id → seed/user

        self._add_entities(seed.get("entities", []), "seed")
        if user:
            self._add_entities(user.get("entities", []), "user")
            for sid, src in (user.get("sources") or {}).items() if isinstance(user.get("sources"), dict) else []:
                self.sources.setdefault(sid, src)
            for src in (user.get("sources") or []) if isinstance(user.get("sources"), list) else []:
                self.sources.setdefault(src["id"], src)
        self._add_triples(seed.get("triples", []), "seed")
        if user:
            self._add_triples(user.get("triples", []), "user")
            # 人工核对记录（引文 + 定位）合进来源：这是把 content_checked 从 false 变 true 的唯一途径
            for sid, rec in (user.get("verifications") or {}).items():
                if sid in self.sources and isinstance(rec, dict) and rec.get("quote"):
                    self.sources[sid] = {**self.sources[sid],
                                         "content_checked": True,
                                         "content_locator": rec.get("locator", ""),
                                         "content_quote": rec.get("quote", ""),
                                         "content_checked_by": rec.get("by", ""),
                                         "content_checked_at": rec.get("at", "")}
            # 逐条核对记录：只给**被点到的那一条边**打勾。
            #
            # 为什么必须逐条：一个来源往往挂着几十条关系（S1 有 46 条）。若按来源整体盖章，
            # 那么「对过 KDOQI 里的一句话」就等于宣布「46 条关系都核实过」——
            # 这正是本模块开头警告的那种「把 PMID 查对就说证据已核实」，只是下沉了一层。
            checks = user.get("edge_checks") or {}
            if isinstance(checks, dict):
                for edge in self.edges:
                    rec = checks.get(_edge_key(edge["head"], edge["rel"], edge["tail"]))
                    if isinstance(rec, dict) and rec.get("quote"):
                        edge.update({
                            "content_checked": True,
                            "content_locator": rec.get("locator", ""),
                            "content_quote": rec.get("quote", ""),
                            "content_checked_by": rec.get("by", ""),
                            "content_checked_at": rec.get("at", ""),
                        })

    # -- 构建 ---------------------------------------------------------------
    def _add_entities(self, items: Iterable[dict], layer: str) -> None:
        for e in items:
            eid = str(e.get("id") or "").strip()
            if not eid:
                self.warnings.append(f"[{layer}] 有实体缺 id，已跳过")
                continue
            if eid in self.nodes:
                self.warnings.append(f"[{layer}] 实体 id 重复：{eid}（保留先出现的）")
                continue
            ntype = str(e.get("type") or "")
            if ntype not in self.node_types:
                self.warnings.append(f"[{layer}] 实体 {eid} 的类型「{ntype}」不在本体里，已跳过")
                continue
            node = {
                "id": eid,
                "type": ntype,
                "name": str(e.get("name") or eid),
                "en": str(e.get("en") or ""),
                "aliases": [str(a) for a in (e.get("aliases") or []) if str(a).strip()],
                "definition": str(e.get("definition") or ""),
                "attrs": dict(e.get("attrs") or {}),
                "layer": layer,
            }
            self.nodes[eid] = node
            self.origin[eid] = layer
            for key in [node["name"], *node["aliases"]]:
                nk = _norm(key)
                if nk and nk not in self.alias:
                    self.alias[nk] = eid
                # 英文名单独走小写索引，允许 "avf" 这类缩写命中
                if node["en"]:
                    ek = _norm(node["en"])
                    if ek and ek not in self.alias:
                        self.alias[ek] = eid
            self.out.setdefault(eid, [])
            self.inc.setdefault(eid, [])

    def _resolve(self, token: str) -> str | None:
        t = str(token or "").strip()
        if not t:
            return None
        if t in self.nodes:
            return t
        return self.alias.get(_norm(t))

    def _add_triples(self, items: Iterable, layer: str) -> None:
        for raw in items:
            if isinstance(raw, dict):
                head, rel, tail = raw.get("head"), raw.get("relation"), raw.get("tail")
                sid, level = raw.get("source_id"), raw.get("evidence_level")
            elif isinstance(raw, (list, tuple)) and len(raw) >= 4:
                head, rel, tail, sid = raw[0], raw[1], raw[2], raw[3]
                level = raw[4] if len(raw) > 4 else None
            else:
                self.warnings.append(f"[{layer}] 三元组格式不对，已跳过：{raw!r}")
                continue
            h, r, t = self._resolve(head), str(rel or "").strip(), self._resolve(tail)
            if not h or not t:
                miss = str(head) if not h else str(tail)
                self.warnings.append(f"[{layer}] 三元组的实体「{miss}」不存在，已跳过")
                continue
            if r not in self.rel_types:
                self.warnings.append(f"[{layer}] 关系「{r}」不在本体里，已跳过")
                continue
            if not sid or str(sid) not in self.sources:
                self.warnings.append(f"[{layer}] {h}-[{r}]->{t} 缺有效出处（{sid}），已跳过：无出处不得入库")
                continue
            src = self.sources[str(sid)]
            lvl = str(level or src.get("evidence_level") or "expert")
            if lvl not in (self.onto.get("evidence_levels") or {}):
                self.warnings.append(f"[{layer}] 证据等级「{lvl}」未定义，按 expert 处理")
                lvl = "expert"
            edge = {"head": h, "rel": r, "tail": t, "source": str(sid),
                    "level": lvl, "layer": layer,
                    "verified": bool(src.get("verified")),
                    # 逐条核对位。默认 False，只有贴了对应引文的那一条才会被翻成 True
                    # （见 :func:`verify_edge`）。不要在这里读来源级的 content_checked——
                    # 那会让「来源里对过一句」变成「46 条关系全部核实」。
                    "content_checked": False}
            self.edges.append(edge)
            self.out.setdefault(h, []).append((r, t, str(sid)))
            self.inc.setdefault(t, []).append((r, h, str(sid)))

    # -- 查询 ---------------------------------------------------------------
    def neighbors(self, node: str) -> list[dict]:
        """一跳邻域，出边在前、入边在后，带上方向与出处。"""
        out = []
        for rel, other, sid in self.out.get(node, []):
            out.append({"dir": "out", "rel": rel, "other": other, "source": sid})
        for rel, other, sid in self.inc.get(node, []):
            out.append({"dir": "in", "rel": rel, "other": other, "source": sid})
        return out

    def degree(self, node: str) -> int:
        return len(self.out.get(node, [])) + len(self.inc.get(node, []))

    def level_rank(self, edge: dict) -> int:
        lv = (self.onto.get("evidence_levels") or {}).get(edge["level"]) or {}
        return int(lv.get("rank") or 0)


def load(force: bool = False) -> Graph:
    """载入（带 mtime 缓存）。任何结构问题都抛 :class:`KGError`。"""
    stamp = _stamp()
    if not force and _cache["graph"] is not None and _cache["stamp"] == stamp:
        return _cache["graph"]
    onto = _read_json(ONTOLOGY_FILE)
    seed = _read_json(SEED_FILE)
    user = None
    if USER_FILE.is_file():
        try:
            user = json.loads(USER_FILE.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise KGError(f"用户知识层 hd_user.json 损坏（第 {exc.lineno} 行）：{exc.msg}") from exc
    g = Graph(onto, seed, user)
    _cache.update({"stamp": stamp, "graph": g})
    return g


# ---------------------------------------------------------------------------
# 实体链接：问题 → 图谱中的实体
# ---------------------------------------------------------------------------
def link(g: Graph, text: str, limit: int = 8) -> list[dict]:
    """在问题里找实体。长名优先，避免「内瘘狭窄」被「内瘘」抢先命中。

    纯字典匹配，不调模型：链接错一个实体，后面的证据全错，这一步必须可复现。
    """
    norm_text = _norm(text)
    if not norm_text:
        return []
    hits: list[tuple[int, int, str]] = []       # (匹配长度, 位置, 实体 id)
    for key, eid in g.alias.items():
        if len(key) < 2:
            continue
        pos = norm_text.find(key)
        if pos < 0:
            continue
        hits.append((len(key), pos, eid))
    hits.sort(key=lambda x: (-x[0], x[1]))
    picked: list[dict] = []
    taken: set[int] = set()                    # 已占用的字符区间，防重叠重复计数
    seen: set[str] = set()
    for length, pos, eid in hits:
        span = set(range(pos, pos + length))
        if span & taken:
            continue
        taken |= span
        if eid in seen:
            continue
        seen.add(eid)
        node = g.nodes[eid]
        picked.append({"id": eid, "name": node["name"], "type": node["type"],
                       "matched": norm_text[pos:pos + length]})
        if len(picked) >= limit:
            break
    return picked


def subgraph(g: Graph, seeds: list[str], hops: int = 1) -> dict:
    """从种子实体扩 k 跳。返回节点、边与统计（供图视图与上下文两用）。"""
    hops = max(1, min(int(hops or 1), 3))
    nodes: dict[str, int] = {s: 0 for s in seeds if s in g.nodes}
    frontier = list(nodes)
    for depth in range(1, hops + 1):
        nxt: list[str] = []
        for cur in frontier:
            for nb in g.neighbors(cur):
                other = nb["other"]
                if other in nodes:
                    continue
                nodes[other] = depth
                nxt.append(other)
                if len(nodes) >= MAX_NODES:
                    break
            if len(nodes) >= MAX_NODES:
                break
        frontier = nxt
        if not frontier or len(nodes) >= MAX_NODES:
            break

    node_list = [{"id": n, "type": g.nodes[n]["type"], "name": g.nodes[n]["name"],
                  "name_en": g.nodes[n]["en"], "depth": d,
                  "definition": g.nodes[n]["definition"],
                  "attrs": g.nodes[n]["attrs"], "layer": g.nodes[n]["layer"],
                  "degree": g.degree(n)}
                 for n, d in nodes.items()]
    edges = [e for e in g.edges if e["head"] in nodes and e["tail"] in nodes][:MAX_EDGES]
    return {"nodes": node_list, "edges": edges, "stats": {"nodes": len(node_list),
                                                          "edges": len(edges),
                                                          "hops": hops}}


# ---------------------------------------------------------------------------
# 证据与引用
# ---------------------------------------------------------------------------
def _citation(g: Graph, sid: str) -> dict:
    s = g.sources.get(sid) or {"id": sid, "title": "（出处缺失）", "verified": False}
    return {
        "id": sid,
        "title": s.get("title", ""),
        "authors": s.get("authors", ""),
        "org": s.get("org", ""),
        "year": s.get("year"),
        "locator": s.get("locator", ""),
        "doi": s.get("doi", ""),
        "pmid": s.get("pmid", ""),
        "type": s.get("type", ""),
        "evidence_level": s.get("evidence_level", ""),
        # 两个层次必须分开：书目可核 ≠ 结论已核
        "verified": bool(s.get("verified")),
        "content_checked": bool(s.get("content_checked")),
        "content_locator": s.get("content_locator", ""),
        "note": s.get("note", ""),
        "verified_note": s.get("verified_note", ""),
    }


def _sentence(g: Graph, e: dict) -> str:
    """一条三元组 → 一句中文。用模板而不是拼谓词，避免「A 由…引起 B」这种病句。"""
    h, t = g.nodes[e["head"]]["name"], g.nodes[e["tail"]]["name"]
    tpl = REL_TEMPLATE.get(e["rel"])
    if tpl:
        return tpl.format(h=h, t=t)
    return f"{h}{REL_CN.get(e['rel'], e['rel'])}{t}"


def evidence_table(names: Iterable[str] | None = None) -> dict:
    """证据表：每条三元组一行，带出处、证据等级、可信状态与可用途。

    ``usable_for`` 是为了让「证据汇总」能直接给到论文写作——审稿人问的是
    「这句话凭什么」，所以每行必须能映射到 Intro 的背景句、Methods 的依据或
    Discussion 的机制解释。
    """
    g = load()
    wanted: set[str] | None = None
    if names:
        wanted = set()
        for n in names:
            eid = g.alias.get(_norm(n)) or (n if n in g.nodes else None)
            if eid:
                wanted.add(eid)
                wanted |= {nb["other"] for nb in g.neighbors(eid)}
    rows = []
    for e in g.edges:
        if wanted is not None and not ({e["head"], e["tail"]} & wanted):
            continue
        cn = REL_CN.get(e["rel"], e["rel"])
        rows.append({
            "head": g.nodes[e["head"]]["name"],
            "head_id": e["head"],
            "relation": e["rel"],
            "relation_cn": cn,
            "tail": g.nodes[e["tail"]]["name"],
            "tail_id": e["tail"],
            "sentence": _sentence(g, e),
            "source": _citation(g, e["source"]),
            "evidence_level": e["level"],
            "evidence_rank": g.level_rank(e),
            "verified": e["verified"],
            "usable_for": _usable_for(e),
            "layer": e["layer"],
        })
    rows.sort(key=lambda r: (-r["evidence_rank"], r["head"]))
    lv_count: dict[str, int] = {}
    for r in rows:
        lv_count[r["evidence_level"]] = lv_count.get(r["evidence_level"], 0) + 1
    return {"rows": rows,
            "stats": {"rows": len(rows), "by_level": lv_count,
                      "unverified": sum(1 for r in rows if not r["verified"])},
            "columns": ["结论（三元组）", "证据等级", "出处", "可信状态", "可用于"]}


def _usable_for(e: dict) -> str:
    rel, lvl = e["rel"], e["level"]
    if rel == "RECOMMENDS" or lvl == "guideline":
        return "Intro 背景句 / Methods 依据"
    if rel in ("PREDICTS", "ASSOCIATED_WITH", "HAS_RISK_FACTOR"):
        return "Results 假设 / Discussion 关联解释"
    if rel in ("TREATED_BY", "PREVENTED_BY"):
        return "Methods 干预定义 / Discussion 对比"
    if rel in ("CAUSED_BY", "LEADS_TO"):
        return "Discussion 机制链"
    if rel in ("MEASURED_BY",):
        return "Methods 变量定义"
    return "Discussion"


# ---------------------------------------------------------------------------
# 问答：证据优先，LLM 可选
# ---------------------------------------------------------------------------
_NUM_RE = re.compile(r"\d+(?:\.\d+)?")


def _evidence_text(g: Graph, edges: list[dict]) -> str:
    lines = []
    for e in edges:
        s = g.sources.get(e["source"]) or {}
        lines.append(f"[{e['source']}] {_sentence(g, e)}")
        if s.get("title"):
            lines.append(f"    出处：{s['title']}（{s.get('year', '')}）")
    return "\n".join(lines)


def _template_answer(g: Graph, seeds: list[dict], edges: list[dict]) -> str:
    """无 LLM 时的确定性答案：按实体分组，逐句给三元组并附出处。"""
    if not seeds:
        return ""
    by_head: dict[str, list[dict]] = {}
    for e in edges:
        by_head.setdefault(e["head"], []).append(e)
    out: list[str] = []
    for s in seeds:
        eid = s["id"]
        node = g.nodes[eid]
        block = [f"**{node['name']}**（{g.node_types[node['type']]['cn']}）"
                 + (f"：{node['definition']}" if node["definition"] else "")]
        mine = by_head.get(eid, []) + [e for e in edges if e["tail"] == eid]
        for e in mine[:8]:
            if e["head"] == eid:
                sent = f"- {_sentence(g, e)}〔{e['source']}〕"
            else:
                # 从尾部读：x 是 tail（正是被问的实体），y 是 head
                tpl = REL_TEMPLATE_REV.get(e["rel"])
                x = g.nodes[e["tail"]]["name"]
                y = g.nodes[e["head"]]["name"]
                sent = "- " + (tpl.format(x=x, y=y) if tpl else _sentence(g, e)) + f"〔{e['source']}〕"
            if sent not in block:
                block.append(sent)
        out.append("\n".join(block))
    return "\n\n".join(out)


def _llm_messages(question: str, evidence: str, cites: list[dict]) -> list[dict]:
    cite_lines = "\n".join(
        f"[{c['id']}] {c['title']}（{c.get('org', '')} {c.get('year', '')}）"
        + ("" if c["verified"] else "｜出处待核对")
        for c in cites)
    system = (
        "你是血液透析（血管通路方向）的循证助手。只能使用下面给出的证据作答，"
        "不得引入证据之外的机制、数值或文献。\n"
        "规则：\n"
        "1. 每个结论句末尾标注来源编号，如〔S1〕；多来源写作〔S1,S2〕。\n"
        "2. 证据不足时直说「现有证据未覆盖」，不要用常识补齐。\n"
        "3. 不写具体数值，除非该数值出现在证据文本里。\n"
        "4. 中文作答，3–6 句，先结论后依据；不要复述题目。\n\n"
        f"证据：\n{evidence}\n\n可用来源：\n{cite_lines}"
    )
    return [{"role": "system", "content": system},
            {"role": "user", "content": question}]


def _llm(messages: list[dict], timeout: int = 45, user_id: int = 0) -> tuple[str | None, str]:
    """调用平台已配置的 OpenAI 兼容端点。失败返回 ``(None, 原因)``，不抛。"""
    try:
        from . import llm_config

        base = (llm_config.effective("base_url") or "").rstrip("/")
        model = llm_config.effective("model")
        key = llm_config.effective("api_key") or "EMPTY"
    except Exception as exc:                                    # noqa: BLE001
        return None, f"读取模型配置失败：{exc}"
    if not base or not model:
        return None, "未配置大模型（设置 → 模型服务），已改用证据原文作答"
    body = json.dumps({"model": model, "messages": messages, "temperature": 0.2,
                       "stream": False, "max_tokens": 1200}, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        f"{base}/chat/completions", data=body, method="POST",
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"})
    try:
        from . import llm_costing
        data = llm_costing.request_json(req, user_id=user_id, model=model,
                                        max_tokens=1200, timeout=timeout)
    except urllib.error.HTTPError as exc:
        return None, f"模型返回 HTTP {exc.code}"
    except (urllib.error.URLError, TimeoutError) as exc:
        return None, f"连不上模型端点：{exc}"
    except Exception as exc:                                    # noqa: BLE001
        return None, f"模型调用异常：{exc}"
    try:
        return (data["choices"][0]["message"]["content"] or "").strip(), ""
    except (KeyError, IndexError, TypeError):
        return None, "模型返回结构不认识（缺 choices[0].message.content）"


def _unsupported_numbers(answer: str, evidence: str) -> list[str]:
    """答案里出现、但证据里没有的数字。这是「看起来专业」最常见的失真方式。"""
    ev = set(_NUM_RE.findall(evidence))
    out = []
    for num in _NUM_RE.findall(answer):
        if num in ev:
            continue
        # 条目编号（S1、G4.1）与年份不算结论数字
        if re.fullmatch(r"(19|20)\d{2}", num):
            continue
        out.append(num)
    return sorted(set(out))


def ask(question: str, hops: int = 1, use_llm: bool = True, user_id: int = 0) -> dict:
    """证据溯源问答。返回的每个结论都能追到三元组与出处。"""
    q = (question or "").strip()
    if not q:
        raise ValueError("问题不能为空")
    g = load()
    seeds = link(g, q)
    if not seeds:
        return {
            "mode": "no_evidence",
            "question": q,
            "answer": "知识库里没有匹配到与这个问题相关的实体。"
                      "可以换用库内的说法（例如「内瘘狭窄」「通路血流量」「PTA」），"
                      "或先把相关指南/文献导入知识库。",
            "entities": [], "triples": [], "citations": [],
            "stats": {"entities": 0, "edges": 0, "sources": 0, "unverified_source": 0},
        }

    sub = subgraph(g, [s["id"] for s in seeds], hops)
    seed_ids = {s["id"] for s in seeds}
    # 只把「与种子直接相关或与种子实体共现」的边送进证据，避免 k 跳后的噪声
    edges = [e for e in sub["edges"] if e["head"] in seed_ids or e["tail"] in seed_ids]
    sources = sorted({e["source"] for e in edges})
    cites = [_citation(g, s) for s in sources]

    mode = "evidence_only"
    warning = ""
    answer = ""
    if edges:
        evidence = _evidence_text(g, edges)
        if use_llm:
            text, why = _llm(_llm_messages(q, evidence, cites), user_id=user_id)
            if text:
                answer, mode = text, "llm"
            else:
                warning = why
        if not answer:
            answer = _template_answer(g, seeds, edges)
            mode = "evidence_only"
    else:
        answer = ("命中了实体，但这些实体之间还没有登记任何有出处的关系。"
                  "这属于知识缺口，不是「没有关系」——可先在知识库里补录文献证据。")
        mode = "no_evidence"

    bad = _unsupported_numbers(answer, _evidence_text(g, edges)) if edges else []
    return {
        "mode": mode,
        "question": q,
        "answer": answer,
        "entities": [{"id": s["id"], "name": s["name"], "type": s["type"],
                      "type_cn": g.node_types[s["type"]]["cn"], "matched": s["matched"]}
                     for s in seeds],
        "triples": [{"head": g.nodes[e["head"]]["name"], "relation": e["rel"],
                     "relation_cn": REL_CN.get(e["rel"], e["rel"]),
                     "tail": g.nodes[e["tail"]]["name"], "source": e["source"],
                     "evidence_level": e["level"], "verified": e["verified"],
                     "sentence": _sentence(g, e)} for e in edges],
        "citations": cites,
        "unverified_numbers": bad,
        "warning": warning,
        "stats": {"entities": len(seeds), "edges": len(edges),
                  "sources": len(cites),
                  "unverified_source": sum(1 for c in cites if not c["verified"])},
        "disclaimer": _DISCLAIMER,
    }


_DISCLAIMER = (
    "答案仅基于本库已登记、且带出处的三元组；标注「出处待核对」的条目，"
    "投稿引用前必须按原文核对条目号与页码。本库不替代临床判断。"
)


# ---------------------------------------------------------------------------
# 论文链路：选题 → 大纲 → 证据 → 初稿
# ---------------------------------------------------------------------------
#: 选题只从「证据缺口」与「结构位置」推，不做「这个方向很热」式的臆测。
_TOPIC_RULES = (
    {
        "kind": "external_validation",
        "why": "指标已与结局建立关联，但证据只到队列层，缺外部验证与指南背书",
        "design": "多中心回顾性队列 + 外部验证（TRIPOD+AI 2b）",
        "journals": ["Clinical Kidney Journal", "Renal Failure", "Journal of Vascular Access"],
        "data": ["指标基线值与随访值", "通路失功/血栓的判定标准与判定人", "至少 2 家中心或时间切分"],
    },
    {
        "kind": "therapy_comparison",
        "why": "病变已有治疗手段，但指南未给出推荐，疗效比较仍属空白",
        "design": "倾向评分匹配的回顾性队列（或目标试验模拟）",
        "journals": ["Journal of Vascular Access", "Kidney and Blood Pressure Research",
                     "Journal of Clinical Medicine"],
        "data": ["干预方式与时间", "再狭窄/再干预时间", "混杂变量（年龄、糖尿病、通路类型）"],
    },
    {
        "kind": "population_heterogeneity",
        "why": "结论的人群边界未验证：该人群合并症谱不同，直接外推会被审稿人质疑",
        "design": "亚组队列 / 交互检验 + 效应修饰分析",
        "journals": ["BMC Nephrology", "International Urology and Nephrology",
                     "Therapeutic Apheresis and Dialysis"],
        "data": ["人群纳排标准与来源", "亚组变量", "交互项预设与多重比较校正说明"],
    },
)


def topics(limit: int = 6) -> dict:
    """从图谱结构推选题候选。每个候选都给「凭什么」与「缺什么数据」。"""
    g = load()
    cands: list[dict] = []

    # 1) 指标 → 结局：有边但无指南级支撑
    for e in g.edges:
        if e["rel"] not in ("PREDICTS", "ASSOCIATED_WITH"):
            continue
        hn, tn = g.nodes[e["head"]], g.nodes[e["tail"]]
        if hn["type"] not in ("Biomarker", "RiskFactor") or tn["type"] != "Outcome":
            continue
        guideline_backed = any(
            x["rel"] in ("RECOMMENDS",) and x["level"] == "guideline"
            and ({x["head"], x["tail"]} & {e["head"], e["tail"]})
            for x in g.edges)
        if guideline_backed:
            continue
        cands.append(_mk_topic(g, "external_validation",
                               f"{hn['name']}预测{tn['name']}：单中心证据的外部验证",
                               f"{hn['name']}与{tn['name']}的关联已有报道，但证据止于单中心/队列层。",
                               [e], extra={"predictor": hn["name"], "outcome": tn["name"]}))

    # 2) 病变 → 治疗：指南未推荐
    for e in g.edges:
        if e["rel"] != "TREATED_BY":
            continue
        ln, iv = g.nodes[e["head"]], g.nodes[e["tail"]]
        backed = any(x["rel"] == "RECOMMENDS" and x["level"] == "guideline"
                     and x["tail"] == e["tail"] for x in g.edges)
        if backed:
            continue
        cands.append(_mk_topic(g, "therapy_comparison",
                               f"{iv['name']}治疗{ln['name']}的疗效与再干预风险",
                               f"{ln['name']}可用{iv['name']}处理，但指南未将其列为推荐，疗效比较证据不足。",
                               [e], extra={"lesion": ln["name"], "intervention": iv["name"]}))

    # 3) 人群 × 结局：无直接边
    pops = [n for n in g.nodes.values() if n["type"] == "Population"]
    outs = [n for n in g.nodes.values() if n["type"] == "Outcome"]
    for p in pops:
        for o in outs:
            direct = any({x["head"], x["tail"]} == {p["id"], o["id"]} for x in g.edges)
            if direct:
                continue
            if o["id"] != "access_failure":
                continue
            base = [e for e in g.edges if e["tail"] == o["id"]][:2]
            cands.append(_mk_topic(g, "population_heterogeneity",
                                   f"{p['name']}的通路失功风险特征与预测",
                                   f"库内尚无{p['name']}与{o['name']}的直接证据，属人群特异性的证据空白。",
                                   base, extra={"population": p["name"], "outcome": o["name"]}))

    # 去重 + 打分：证据条数越多、越接近指南层，可行性越高
    seen, uniq = set(), []
    for c in cands:
        if c["title"] in seen:
            continue
        seen.add(c["title"])
        uniq.append(c)
    uniq.sort(key=lambda c: (-(c["feasibility"] + c["novelty"]), c["title"]))
    # 同一模板最多占两条：12 个候选里 9 个都是「某治疗治某病变」，全列出来等于没筛
    picked, per_kind = [], {}
    for c in uniq:
        if per_kind.get(c["kind"], 0) >= 2:
            continue
        per_kind[c["kind"]] = per_kind.get(c["kind"], 0) + 1
        picked.append(c)
        if len(picked) >= limit:
            break
    for c in uniq:
        if len(picked) >= limit:
            break
        if c not in picked:
            picked.append(c)
    return {"topics": picked, "stats": {"candidates": len(uniq), "returned": len(picked)},
            "note": "选题由证据缺口推出，不是「热门方向」清单。可行性分只反映库内证据支撑度。"}


def _mk_topic(g: Graph, kind: str, title: str, why: str,
              anchors: list[dict], extra: dict | None = None) -> dict:
    rule = next(r for r in _TOPIC_RULES if r["kind"] == kind)
    ranks = [g.level_rank(a) for a in anchors] or [0]
    # 可行性按设计类型给底数：外部验证最轻、人群异质性最重（要亚组数据）。
    # 新颖度反过来：证据越薄，novelty 越高。两者分开报，别用一个数糊住取舍。
    base = {"external_validation": 55, "therapy_comparison": 50,
            "population_heterogeneity": 42}[kind]
    feasibility = min(95, base + 4 * len(anchors) + 5 * max(ranks))
    novelty = min(95, 50 + 8 * (3 - min(3, len(anchors))) + (10 if max(ranks) <= 2 else 0))
    return {
        "id": f"{kind}:{abs(hash(title)) % 100000}",
        "kind": kind,
        "kind_cn": {"external_validation": "外部验证", "therapy_comparison": "疗效比较",
                    "population_heterogeneity": "人群异质性"}[kind],
        "title": title,
        "why": why,
        "design": rule["design"],
        "journals": rule["journals"],
        "data_needed": rule["data"],
        "feasibility": feasibility,
        "novelty": novelty,
        "anchors": [{"sentence": _sentence(g, a), "source": a["source"],
                     "evidence_level": a["level"], "verified": a["verified"]} for a in anchors],
        "gaps": _topic_gaps(g, kind, anchors, extra or {}),
    }


def _topic_gaps(g: Graph, kind: str, anchors: list[dict], extra: dict) -> list[str]:
    gaps = []
    if not any(a["level"] in ("rct", "systematic") for a in anchors):
        gaps.append("缺随机对照或系统评价；现有证据最高只到队列/机制层")
    if not any(g.sources.get(a["source"], {}).get("verified") for a in anchors):
        gaps.append("锚点出处尚未核对原文条目，动笔前必须先补齐")
    if kind == "external_validation":
        gaps.append("需外部验证队列（不同中心或时间切分），只做内部验证不能声称可推广")
        gaps.append("需报告指标检测的批间差与判定一致性（ICC/Kappa）")
    if kind == "therapy_comparison":
        gaps.append("非随机分配，需 PSM/IPTW 并报告匹配前后标准化差异")
        gaps.append("需预设再干预指征，否则「疗效」会被指为指征驱动")
    if kind == "population_heterogeneity":
        gaps.append("亚组分析须声明为探索性，并给交互检验 P 与多重比较校正")
    return gaps


def outline(topic_title: str | None = None, kind: str | None = None) -> dict:
    """IMRaD 大纲。每节给「写什么 + 用哪些证据锚点」，不给成品句子。"""
    g = load()
    t = None
    if topic_title:
        t = next((x for x in topics(limit=50)["topics"] if x["title"] == topic_title), None)
    if t is None and kind:
        t = next((x for x in topics(limit=50)["topics"] if x["kind"] == kind), None)
    anchors = t["anchors"] if t else []
    cite_ids = sorted({a["source"] for a in anchors})

    def sec(name: str, words: str, asks: list[str], uses: list[str]) -> dict:
        return {"name": name, "words": words, "asks": asks, "evidence": uses}

    sections = [
        sec("Title", "≤ 20 词",
            ["含人群、暴露/指标、结局三要素", "避免「首次」「首创」等无法证实的措辞"],
            []),
        sec("Abstract（四段式）", "250–300 词",
            ["Background 一句现状 + 一句缺口", "Methods 设计/人群/终点/统计",
             "Results 主效应 + 95%CI + 事件数（【待填】）", "Conclusions 限定在证据内"],
            cite_ids[:2]),
        sec("Introduction（三段漏斗）", "500–700 词",
            ["第一段：临床负担（通路失功的后果）", "第二段：现有证据做到哪、局限在哪",
             "第三段：本研究要回答什么（一句）"],
            cite_ids),
        sec("Methods", "800–1200 词",
            ["设计类型与报告规范（TRIPOD+AI / STROBE）", "人群纳排与中心来源",
             "变量定义：指标检测方法、单位、判定一致性", "终点定义（初级/次级通畅率的口径）",
             "统计：样本量依据、缺失处理、混杂控制、验证方式"],
            cite_ids),
        sec("Results", "800–1200 词",
            ["基线表（表 1）", "主分析（表 2）", "验证/敏感性分析", "不良反应或干预并发症"],
            []),
        sec("Discussion（三角论证）", "900–1200 词",
            ["主要发现一句话复述（不重复数字）", "与既有文献一致/不一致及原因",
             "机制解释（引机制类证据）", "临床含义与局限（含外推边界）"],
            cite_ids),
        sec("Declarations", "—",
            ["伦理批号与知情（回顾性需豁免说明）", "数据可得性", "利益冲突", "作者贡献"],
            []),
    ]
    return {
        "topic": t,
        "sections": sections,
        "placeholders": "【待填】",
        "stats": {"sections": len(sections), "anchors": len(anchors), "sources": len(cite_ids)},
        "note": "大纲只给结构与证据位置。任何具体数值都必须来自你自己的分析结果，本平台不代填。",
    }


def draft(topic_title: str | None = None) -> dict:
    """投稿初稿骨架：Markdown，全部结果位为占位，引用位是可核对的来源编号。"""
    g = load()
    out = outline(topic_title)
    t = out["topic"]
    title = t["title"] if t else "（先在选题列表里选一个方向）"
    L: list[str] = [f"# {title}", ""]
    if t:
        L += [f"> 研究设计：{t['design']}　|　可行性（库内证据支撑度）：{t['feasibility']}/100",
              f"> 选题依据：{t['why']}", ""]
    L += ["## Abstract", "", "**Background** 【待填：一句现状 + 一句缺口】", "",
          "**Methods** 【待填：设计、人群、终点、统计方法】", "",
          "**Results** 【待填：主效应与 95%CI、事件数】", "",
          "**Conclusions** 【待填：限定在证据内的结论】", ""]
    L += ["## Introduction", "",
          "【第一段：通路失功的临床负担】", "",
          "【第二段：现有证据与局限】可用锚点：", ""]
    for a in (t["anchors"] if t else [])[:6]:
        L.append(f"- {a['sentence']}〔{a['source']}〕")
    L += ["", "【第三段：本研究要回答的问题（一句）】", "",
          "## Methods", "",
          "### 设计与报告规范", "【待填：回顾性队列 / 目标试验模拟；按 TRIPOD+AI 或 STROBE 报告】", "",
          "### 研究对象", "【待填：中心、时间窗、纳排标准、样本量及其依据】", "",
          "### 变量与终点定义", "【待填：指标检测方法/单位/批间差；通畅率口径须与引用文献一致】", "",
          "### 统计分析与验证", "【待填：缺失处理、混杂控制、内部/外部验证、敏感性分析】", "",
          "## Results", "",
          "### 基线特征", "【待填：表 1】", "",
          "### 主分析", "【待填：表 2；效应量 + 95%CI + P，均由你的分析产出填入】", "",
          "### 验证与敏感性分析", "【待填】", "",
          "## Discussion", "",
          "【主要发现（一句话，不重复具体数字）】", "",
          "【与既有证据的一致/不一致及解释】", "",
          "【机制解释】可引用的机制链：",
          ]
    mech = [e for e in g.edges if e["rel"] in ("CAUSED_BY", "LEADS_TO")
            and e["level"] in ("mechanism", "guideline")][:4]
    for e in mech:
        L.append(f"- {_sentence(g, e)}〔{e['source']}〕")
    L += ["", "【临床含义与局限：外推边界、单中心、未测混杂】", "",
          "## Declarations", "【待填：伦理批号、数据可得性、利益冲突、作者贡献】", ""]

    if t:
        L += ["## 投稿前自查（本平台只列项，不代勾）", ""]
        for gap in t["gaps"]:
            L.append(f"- [ ] {gap}")
        L += ["- [ ] 摘要与表中的数字逐一对照（同一指标不得两处不一致）",
              "- [ ] 每个引用编号在参考文献表中存在，且条目号已按原文核对",
              "- [ ] 图注包含 n、误差线口径、统计方法与 P 值来源", ""]
    L += ["> 本稿为结构骨架：结果数值与文献条目均需作者补齐。"
          "平台不生成结果数值，也不生成未经核对的参考文献。", ""]

    md = "\n".join(L)
    return {"topic": t, "markdown": md, "sections": out["sections"],
            "stats": {"chars": len(md), "placeholders": md.count("【待填"),
                      "citations": len({f"S{i}" for i in range(1, 10) if f"〔S{i}" in md})},
            "disclaimer": "草稿不含任何结果数值；引用编号对应本库来源，须逐条核对后替换为期刊格式。"}


# ---------------------------------------------------------------------------
# 导入：文档/三元组入库（含 PHI 闸门）
# ---------------------------------------------------------------------------
#: 明确拒收的标识符形态。宁可误拒，也不让 PHI 进知识库——
#: 知识库会被导出、共享、进入论文附录，一旦进去就收不回来。
_PHI_PATTERNS = (
    (re.compile(r"\b\d{17}[\dXx]\b"), "身份证号"),
    (re.compile(r"\b1[3-9]\d{9}\b"), "手机号"),
    (re.compile(r"(住院号|门诊号|病历号|床号)\s*[:：]?\s*[A-Za-z0-9\-]{4,}"), "住院/门诊号"),
    (re.compile(r"(姓名|患者)\s*[:：]\s*[\u4e00-\u9fa5]{2,4}\s*[，,、]?\s*\d{1,3}\s*岁"), "姓名+年龄"),
)


def phi_scan(text: str) -> list[dict]:
    hits = []
    for pat, label in _PHI_PATTERNS:
        for m in pat.finditer(text or ""):
            hits.append({"kind": label, "sample": m.group(0)[:12] + "…"})
    return hits


def _rule_extract(text: str, g: Graph) -> list[list]:
    """无 LLM 时的保守抽取：句中同时出现两个已知实体 + 一个关系触发词。"""
    cues = {
        "HAS_RISK_FACTOR": ("危险因素", "相关因素", "影响因素"),
        "MEASURED_BY": ("监测", "检测", "评估"),
        "OCCURS_AT": ("发生于", "位于", "部位"),
        "CAUSED_BY": ("引起", "导致其", "机制"),
        "TREATED_BY": ("治疗", "处理", "干预"),
        "PREVENTED_BY": ("预防", "降低发生"),
        "LEADS_TO": ("导致", "引起", "进展为"),
        "PREDICTS": ("预测", "提示"),
        "RECOMMENDS": ("推荐", "建议"),
        "ASSOCIATED_WITH": ("相关", "关联"),
        "APPLIES_TO": ("适用", "用于"),
    }
    found = []
    for sentence in re.split(r"[。；;\n]", text or ""):
        s = sentence.strip()
        if len(s) < 6:
            continue
        ents = link(g, s, limit=5)
        if len(ents) < 2:
            continue
        rel = next((r for r, words in cues.items() if any(w in s for w in words)), None)
        if not rel:
            continue
        found.append([ents[0]["id"], rel, ents[1]["id"]])
    return found


def ingest(payload: dict, actor: str = "unknown") -> dict:
    """导入来源 + 三元组（或自由文本）。写入用户层，不动种子库。

    ``payload``::

        {"source": {"id": "S9", "title": "...", "org": "...", "year": 2024,
                    "locator": "...", "type": "cohort", "verified": false},
         "triples": [["内瘘狭窄", "TREATED_BY", "药物涂层球囊"]]}
        # 或 {"source": {...}, "text": "……原文……"} 走规则抽取
    """
    g = load()
    src = dict(payload.get("source") or {})
    sid = str(src.get("id") or "").strip()
    if not sid:
        raise ValueError("缺少 source.id：没有出处的知识不得入库")
    if not src.get("title"):
        raise ValueError("缺少 source.title：出处的标题是引用时的必需字段")

    raw_text = str(payload.get("text") or "")
    hits = phi_scan(raw_text) + phi_scan(json.dumps(payload.get("triples") or [], ensure_ascii=False))
    if hits:
        raise PermissionError("检测到可能的患者身份信息（" + "、".join(sorted({h['kind'] for h in hits}))
                              + "），已拒绝入库。请先脱敏：删除姓名/住院号/身份证/手机号后再导入。")

    triples = payload.get("triples")
    if not triples:
        triples = _rule_extract(raw_text, g)
        if not triples:
            raise ValueError("文本里没有抽取到可入库的三元组。"
                             "规则抽取要求句中同时出现两个库内实体和一个关系词；"
                             "建议改用结构化 triples 直接提交。")

    clean = []
    for item in triples:
        if isinstance(item, (list, tuple)) and len(item) >= 3:
            h, r, t = item[0], str(item[1]), item[2]
        elif isinstance(item, dict):
            h, r, t = item.get("head"), item.get("relation"), item.get("tail")
        else:
            raise ValueError(f"三元组格式不对：{item!r}")
        hid = g.alias.get(_norm(str(h))) or (str(h) if str(h) in g.nodes else None)
        tid = g.alias.get(_norm(str(t))) or (str(t) if str(t) in g.nodes else None)
        if not hid or not tid:
            miss = str(h) if not hid else str(t)
            raise ValueError(f"实体「{miss}」不在本体实体表里。"
                             "先把该实体补进用户层 entities 再导入关系。")
        if r not in g.rel_types:
            raise ValueError(f"关系「{r}」不在本体里（可选：{', '.join(list(g.rel_types)[:6])}…）")
        clean.append([hid, r, tid, sid,
                      src.get("evidence_level") or src.get("type") or "cohort"])

    USER_FILE.parent.mkdir(parents=True, exist_ok=True)
    layer = {"sources": [], "entities": [], "triples": []}
    if USER_FILE.is_file():
        try:
            layer = json.loads(USER_FILE.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            layer = {"sources": [], "entities": [], "triples": []}
    layer.setdefault("sources", [])
    layer.setdefault("entities", [])
    layer.setdefault("triples", [])

    if not any(s.get("id") == sid for s in layer["sources"]):
        layer["sources"].append({**src, "id": sid})
    added = 0
    # 去重键含出处：同一结论被两部指南同时支持是「证据叠加」（问诊时更有说服力），
    # 只有「同头同尾同关系同出处」才是真重复。
    existing = {json.dumps(t[:4], ensure_ascii=False) for t in layer["triples"] if isinstance(t, list) and len(t) >= 4}
    for t in clean:
        key = json.dumps(t[:4], ensure_ascii=False)
        if key in existing:
            continue
        layer["triples"].append(t)
        existing.add(key)
        added += 1
    layer["_meta"] = {"updated_at": datetime.now().isoformat(timespec="seconds"),
                      "last_actor": actor}
    USER_FILE.write_text(json.dumps(layer, ensure_ascii=False, indent=1), encoding="utf-8")
    reload_graph(force=True)
    return {"ok": True, "source": sid, "added_triples": added,
            "skipped_duplicates": len(clean) - added,
            "total_user_triples": len(layer["triples"]),
            "path": _display_path(USER_FILE)}


def _display_path(p: Path) -> str:
    """尽量给仓库相对路径；路径在仓库外时退回绝对路径（不回抛异常）。"""
    try:
        return p.relative_to(BASE_DIR).as_posix()
    except ValueError:
        return str(p)


def reload_graph(force: bool = True) -> Graph:
    return load(force=force)


# ---------------------------------------------------------------------------
# 概览与检索
# ---------------------------------------------------------------------------
def overview() -> dict:
    g = load()
    by_type: dict[str, int] = {}
    for n in g.nodes.values():
        by_type[n["type"]] = by_type.get(n["type"], 0) + 1
    by_level: dict[str, int] = {}
    for e in g.edges:
        by_level[e["level"]] = by_level.get(e["level"], 0) + 1
    return {
        "ok": True,
        "meta": g.onto.get("_meta", {}),
        "version": (g.onto.get("_meta") or {}).get("version"),
        "stats": {
            "nodes": len(g.nodes), "edges": len(g.edges),
            "node_types": len(g.node_types), "relation_types": len(g.rel_types),
            "sources": len(g.sources),
            "unverified_sources": sum(1 for s in g.sources.values()
                                      if not s.get("verified") and s.get("type") != "expert"),
            "user_edges": sum(1 for e in g.edges if e["layer"] == "user"),
        },
        "verification": verification_report(g),
        "by_node_type": [{"key": k, "cn": g.node_types[k]["cn"], "count": by_type.get(k, 0)}
                         for k in g.node_types],
        "by_evidence": [{"level": k, "cn": (g.onto["evidence_levels"][k]["cn"]),
                         "count": by_level.get(k, 0)} for k in g.onto["evidence_levels"]
                        if by_level.get(k)],
        "node_types": [{"key": k, **{kk: vv for kk, vv in t.items() if kk != "key"}}
                       for k, t in g.node_types.items()],
        "relation_types": [{"key": k, **{kk: vv for kk, vv in r.items() if kk != "key"}}
                           for k, r in g.rel_types.items()],
        "warnings": g.warnings[:20],
        "disclaimer": _DISCLAIMER,
    }


def source_level_mismatch(g: Graph) -> list[dict[str, Any]]:
    """找出「边自称的证据等级」与「来源本身的类型」不符的边。

    为什么单列：这类边**没法靠核对通过**。库里 7 条机制结论、7 条队列结论挂在
    KDOQI 指南下面——指南不会报告「PLR 预测通路失功」这种队列指标，也不会做
    剪切力实验。拿指南原文去对，永远对不上；对不上不是因为它错，而是因为**出处写错了**。

    于是「逐条核对」在这些边上会卡死：人会花一小时翻 164 页 PDF，最后发现要找的根本
    不是这本。先修出处（补原始研究做来源，或把话降级成「指南提及」），再谈核对。

    判定很笨：``edge["level"] != source["evidence_level"]``。宁可机械，也不做语义推断——
    推断会让「看起来合理」的错留下来，而这层检查的价值恰恰在于它不讲情面。
    """
    out: list[dict[str, Any]] = []
    for e in g.edges:
        src = g.sources.get(e["source"]) or {}
        lv, slv = e.get("level"), src.get("evidence_level")
        if not lv or not slv or lv == slv:
            continue
        out.append({
            "head": e["head"], "head_name": g.nodes[e["head"]]["name"],
            "rel": e["rel"], "rel_cn": REL_CN.get(e["rel"], e["rel"]),
            "tail": e["tail"], "tail_name": g.nodes[e["tail"]]["name"],
            "source": e["source"], "source_title": src.get("title", ""),
            "source_level": slv, "edge_level": lv,
            "why": f"这条边标为「{(g.onto.get('evidence_levels') or {}).get(lv, {}).get('cn', lv)}」，"
                   f"但出处 {e['source']} 是「{(g.onto.get('evidence_levels') or {}).get(slv, {}).get('cn', slv)}」"
                   f"——原文不会写这条结论，贴它的引文对不上",
        })
    return out


def _resourcing() -> dict[str, dict[str, Any]]:
    """读「出处与等级不符」的整改建议（随内容包走的可选文件）。缺了不影响图谱可用。

    为什么单独一个文件：这些是**领域判断**（补文献 / 降级 / 删），不是图谱结构。
    写进 seed 会让下一次改 seed 时必须顺带改判断；写进用户层又会跟人工核对记录混在一起。
    """
    if not RESOURCING_FILE.is_file():
        return {}
    try:
        data = json.loads(RESOURCING_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    out: dict[str, dict[str, Any]] = {}
    for item in data.get("items") or []:
        if isinstance(item, dict) and str(item.get("key") or "").strip():
            out[str(item["key"]).strip()] = item
    return out


#: 整改处置的三种去向。写成白名单：多一个自由字符串，统计就没法做。
DECISIONS = {
    "adopt_primary": "补原始研究",
    "degrade": "降级",
    "drop": "删除或改关系",
}


def resourcing_plan(g: Graph | None = None) -> dict[str, Any]:
    """把整改建议与当前不符清单对齐，报出「已定 / 未定」与三类计数。

    未定项不允许默认成任何一种处置——默认降级会让「不知道该查哪篇」悄悄变成结论。
    接受外部传入的 ``g``：调用方已经持有图时不要重载，否则两份图的边数可能对不上。
    """
    g = g or load()
    mm = [m for m in source_level_mismatch(g)
          if g.sources[m["source"]].get("type") != "expert"]
    plan = _resourcing()
    items = []
    for m in mm:
        key = _edge_key(m["head"], m["rel"], m["tail"])
        rec = plan.get(key) or {}
        dec = str(rec.get("decision") or "unplanned")
        items.append({
            **m, "key": key,
            "decision": dec,
            "decision_label": DECISIONS.get(dec, "待定"),
            "fix_why": rec.get("why", ""),
            "query": rec.get("query", ""),
            "candidates": list(rec.get("candidates") or []),
        })
    by: dict[str, int] = {}
    for it in items:
        by[it["decision"]] = by.get(it["decision"], 0) + 1
    return {
        "ok": True,
        "items": items,
        "counts": by,
        "with_candidates": sum(1 for it in items if it["candidates"]),
        "candidate_total": sum(len(it["candidates"]) for it in items),
        "unplanned": [it["key"] for it in items if it["decision"] not in DECISIONS],
        "note": ("处置是建议，需作者确认；本清单不改图谱。"
                 "candidates 只是「可能支撑」，PMID 与卷期已核到记录页，但全文未读——"
                 "补文献后把边的 source 改到新来源，再走来源级与逐条核对。"),
    }


def verification_report(g: Graph) -> dict[str, Any]:
    """把「书目可核」「来源已核」「逐条已核」三件事分开计数。

    三者混在一起是这套库最容易被误解的地方：把 PMID 查对就宣布「58 条证据已核实」，
    是学术不端的前一步。这里明确给三个数：

    * ``bib_verified``：刊名/年/卷期/页/DOI/PMID 已与权威记录一致；
    * ``content_checked``（来源级）：该文献里至少有一句原文被贴进来对过
      —— 它证明「这篇文献里有相关内容」，**不证明任何一条关系**；
    * ``checked_edges``：真的逐条对过的关系数（:func:`verify_edge`）。

    第三个数曾经写成「来源已核 ⇒ 该来源的全部边都算核过」。那等于一个来源贴一条引文，
    就替作者宣布它下面 46 条关系全部核实——把 PMID 那层谎下沉了一层而已。现在拆开。

    另外单列 ``level_mismatch``：这些边连「该翻哪本书」都还没定，不能混进待核清单
    让人白翻一遍 PDF（见 :func:`source_level_mismatch`）；每条附上
    :func:`resourcing_plan` 给的处置建议（补原始研究 / 降级 / 删除），**未定就标未定**。
    """
    lit = [s for s in g.sources.values()
           if s.get("type") != "expert" and s.get("countable", True)]
    expert = [s for s in g.sources.values()
              if s.get("type") == "expert" or s.get("countable") is False]
    countable = [e for e in g.edges if g.sources[e["source"]].get("type") != "expert"]
    checked = [e for e in countable if e.get("content_checked")]
    unchecked = [e for e in countable if not e.get("content_checked")]
    mismatch = resourcing_plan(g)["items"]     # 已带处置建议（未定则标「待定」）
    bad_keys = {(m["head"], m["rel"], m["tail"]) for m in mismatch}
    verify_first = [e for e in unchecked
                    if (e["head"], e["rel"], e["tail"]) not in bad_keys]
    return {
        "literature_sources": len(lit),
        "bib_verified": sum(1 for s in lit if s.get("verified")),
        "content_checked": sum(1 for s in lit if s.get("content_checked")),
        "pending_bib": [s["id"] for s in lit if not s.get("verified")],
        "pending_content": [s["id"] for s in lit if not s.get("content_checked")],
        "expert_sources": [s["id"] for s in expert],
        "edges_total": len(countable),
        "checked_edges": len(checked),
        "unchecked_edges": len(unchecked),
        # 出处与等级不符：先修出处，别拿去核对（核也核不出来）
        "level_mismatch": mismatch,
        "level_mismatch_count": len(mismatch),
        "level_mismatch_by_decision": {
            **{k: sum(1 for m in mismatch if m["decision"] == k) for k in DECISIONS},
            "unplanned": sum(1 for m in mismatch if m["decision"] not in DECISIONS),
        },
        # 给界面用的样本：先核哪几条最值。按度数（这条关系连了多少邻居）排序，
        # 核一条覆盖的面最大；只给前 8 条，列全了没人看得下去。
        # **排除出处存疑的边**——否则第一步就让人扑空。
        "pending_edge_sample": [
            {"head": e["head"], "head_name": g.nodes[e["head"]]["name"],
             "rel": e["rel"], "rel_cn": REL_CN.get(e["rel"], e["rel"]),
             "tail": e["tail"], "tail_name": g.nodes[e["tail"]]["name"],
             "source": e["source"], "level": e["level"]}
            for e in sorted(verify_first,
                            key=lambda x: -(g.degree(x["head"]) + g.degree(x["tail"])))[:8]
        ],
        "how_to": ("书目核对只需 PMID/DOI；来源核对要贴一条原文引文（≥20 字）+ 条目定位，"
                   "POST /api/hd/verify；关系核对要对该条关系单独贴引文，POST /api/hd/edge-verify。"
                   "三者不可互相替代：来源已核不代表它下面任何一条关系已核。"
                   "另：level_mismatch 里的边先改出处，不对的来源贴什么引文都对不上。"),
    }


def _cell(text: Any) -> str:
    """表格单元格转义。

    「依据」列会写到边的 key（``albumin|ASSOCIATED_WITH|access_failure``）这种含竖线的文本，
    不转义会把一行撑成两列，渲染出来整张表错位——而错位比缺内容更难发现。
    """
    return str(text if text is not None else "").replace("|", "\\|").replace("\n", " ")


def _text(value: Any) -> str:
    """非表格位置（列表、行内）用：只压掉换行，不动竖线。

    ``_cell`` 是给表格用的（转义 ``|``）；在列表里沿用它会把 ``\\|`` 原样显示出来，
    看起来像手滑打错字符。两种上下文，两把尺子。
    """
    return str(value if value is not None else "").replace("\n", " ").strip()


def review_sheet(plan: dict[str, Any] | None = None) -> dict[str, Any]:
    """导出一份离线核对清单（Markdown），供打印或在另一台机器上读原文时填。

    为什么单独导出：界面一次只列 8 条待核（按影响面排序），适合「先核哪几条」；
    真要逐条核完 73 条，人需要一张能打印、能批注、能带进图书馆的表。
    **引文列一律留空**——这一列必须是人读原文时写下的，任何预填都会让核对失去意义。

    ``plan`` 传 ``verification_report`` 的结果可省一次计算。
    """
    g = load()
    rep = plan or verification_report(g)
    mm = rep["level_mismatch"]
    bad = {(m["head"], m["rel"], m["tail"]) for m in mm}
    applied = [(k, v) for k, v in _resourcing().items() if v.get("applied")]

    L: list[str] = []
    L.append(f"# 逐条核对清单 · {len(g.sources)} 个来源")
    L.append("")
    L.append("> 这份表是给**人**用的：读原文时在「引文」列粘原句（≥20 字），"
             "在「定位」列写条目号（如 Guideline 4.1），再按表尾的命令提交。")
    L.append("> 引文列为空是**故意的**：这一列只能由读原文的人填，任何预填都会让核对变成走过场。")
    L.append("")
    L.append(f"当前进度：书目 {rep['bib_verified']}/{rep['literature_sources']} · "
             f"来源引文 {rep['content_checked']}/{rep['literature_sources']} · "
             f"关系 {rep['checked_edges']}/{rep['edges_total']}")
    L.append("")

    if applied:
        # 删除也要留档：半年后看到库里少了三条边，得有地方查为什么。
        def _nm(eid: str) -> str:
            n = g.nodes.get(eid)
            return n["name"] if n else f"{eid}（实体已移除）"

        L.append(f"## 〇·补记：已执行的处置（{len(applied)} 条，已从种子库移除）")
        L.append("")
        for key, rec in applied:
            parts = key.split("|")
            rel_cn = REL_CN.get(parts[1], parts[1]) if len(parts) > 1 else ""
            # 实体已被移除时图上查不到名字，用执行记录里存下的名字——那正是记它的用处
            head = rec.get("head_name") or _nm(parts[0])
            tail = rec.get("tail_name") or (_nm(parts[2]) if len(parts) > 2 else "—")
            L.append(f"- **{head} —{rel_cn}→ {tail}**："
                     f"{rec.get('decision_label') or '删除'}（{rec.get('applied')}）"
                     f"—— {_text(rec.get('why'))}")
        L.append("")

    if mm:
        L.append(f"## 〇、先修出处（{len(mm)} 条，先别核）")
        L.append("")
        L.append("> 这些边自称的证据等级与来源类型不符：指南不报告队列指标，也不做机制实验。")
        L.append("> 拿指南原文去对，永远对不上。下表给出**建议处置**（需作者确认），不是结论。")
        L.append("")
        L.append("| # | 关系 | 该边 | 来源 | 建议处置 | 依据 |")
        L.append("|---|---|---|---|---|---|")
        for i, m in enumerate(mm, 1):
            L.append(f"| {i} | {_cell(m['head_name'])} —{_cell(m['rel_cn'])}→ {_cell(m['tail_name'])} "
                     f"| {_lv_cn(g, m['edge_level'])} | {m['source']} "
                     f"（{_lv_cn(g, m['source_level'])}） | {m.get('decision_label', '待定')} "
                     f"| {_cell(m.get('fix_why', ''))} |")
        L.append("")
        queries = [m for m in mm if m.get("query")]
        if queries:
            L.append("### 补文献检索式（PubMed）")
            L.append("")
            L.append("> 命中后按 S6、S7… 入库，再把这条边的 source 改过去；"
                     "**别直接把检索式结果当已核证据**，入库后仍要走核对。")
            L.append("")
            for m in queries:
                L.append(f"- **{m['head_name']} —{m['rel_cn']}→ {m['tail_name']}**："
                         f"`{m['query']}`")
                cands = m.get("candidates") or []
                if not cands:
                    L.append("  - 候选：暂无（按上式自找；找到后填 PMID 再入库）")
                for c in cands:
                    bits = [f"PMID {_text(c.get('pmid')) or '—'}", _text(c.get("journal")),
                            str(c.get("year") or ""), _text(c.get("locator"))]
                    head = " · ".join(b for b in bits if b)
                    warn = "" if c.get("bib") == "pubmed-page" else "（书目来自他文参考文献表，未见记录页）"
                    L.append(f"  - 候选：{head}{warn} —— {_text(c.get('fits'))}；"
                             f"全文未读，条目待核")
            L.append("")

    unverified = [s for s in g.sources.values()
                  if not s.get("verified") and s.get("type") != "expert"]
    if unverified:
        # 补进来的来源也得核：书目（卷期/DOI/PMID）与条目内容都还是空的。
        # 清单里不给这一节，读者会以为「换了个来源就完事了」。
        L.append(f"## 〇·补录：新增来源（{len(unverified)} 个，书目与条目均待核）")
        L.append("")
        L.append("> 这些来源是为「指南不报告的数据」补的（队列指标、机制实验）。"
                 "书目只经一次检索，**未多源核对**；条目内容未读。核法与指南相同。")
        L.append("")
        L.append("| 来源 | 题名 | 卷期页 / 年 | PMID | 书目 | 条目 |")
        L.append("|---|---|---|---|---|---|")
        for s in sorted(unverified, key=lambda x: x["id"]):
            L.append(f"| {s['id']} | {_cell(s.get('title', ''))} "
                     f"| {_cell(s.get('locator') or '—')} {s.get('year') or ''} "
                     f"| {s.get('pmid') or '—'} | 待核 | 未读 |")
        L.append("")

    for sid in sorted(g.sources):
        src = g.sources[sid]
        if src.get("type") == "expert" or src.get("countable") is False:
            continue
        rows = [e for e in g.edges if e["source"] == sid]
        if not rows:
            continue
        done = sum(1 for e in rows if e.get("content_checked"))
        L.append(f"## {sid} {src.get('title', '')}（{len(rows)} 条，已核 {done}）")
        L.append("")
        if src.get("verified"):
            L.append(f"> 书目已核：{src.get('locator', '')}；PMID {src.get('pmid') or '—'}；"
                     f"DOI {src.get('doi') or '—'}")
        else:
            L.append("> **书目尚未核对**：卷期页 / DOI / PMID 待补，补完再核内容。")
        L.append("")
        L.append("| # | 头实体 | 关系 | 尾实体 | 等级 | 状态 | 引文（读原文时贴） | 定位 |")
        L.append("|---|---|---|---|---|---|---|---|")
        for i, e in enumerate(sorted(rows, key=lambda x: (x["head"], x["rel"])), 1):
            state = "已核" if e.get("content_checked") else (
                "出处存疑" if (e["head"], e["rel"], e["tail"]) in bad else "待核")
            L.append(f"| {i} | {_cell(g.nodes[e['head']]['name'])} "
                     f"| {_cell(REL_CN.get(e['rel'], e['rel']))} "
                     f"| {_cell(g.nodes[e['tail']]['name'])} | {_lv_cn(g, e['level'])} "
                     f"| {state} |  |  |")
        L.append("")

    L.append("## 提交方式")
    L.append("")
    L.append("```bash")
    L.append("curl -X POST http://127.0.0.1:8000/api/hd/edge-verify \\")
    L.append('  -H "Content-Type: application/json" \\')
    L.append("  -d '{\"head\":\"<头实体 id 或名字>\",\"rel\":\"<关系 KEY>\","
             "\"tail\":\"<尾实体>\",\"locator\":\"<条目定位>\",\"quote\":\"<原句>\"}'")
    L.append("```")
    L.append("")
    L.append("> 判据：引文 ≥20 字、定位非空、来源已做过来源级核对。三条缺一即 400。")
    L.append("")
    L.append("---")
    L.append("")
    L.append("> 本清单由 kunai 依据库内三元组生成，**不含任何引文**；"
             "核对结论只能来自读原文的人。")
    return {
        "ok": True,
        "markdown": "\n".join(L),
        "filename": "逐条核对清单_" + datetime.now().strftime("%Y%m%d") + ".md",
        "stats": {"sources": rep["literature_sources"], "edges": rep["edges_total"],
                  "mismatch": len(mm), "checked": rep["checked_edges"]},
    }


def _lv_cn(g: Graph, key: str) -> str:
    return str(((g.onto.get("evidence_levels") or {}).get(key) or {}).get("cn") or key)


def verify_source(source_id: str, *, quote: str, locator: str = "",
                  by: str = "unknown", revoke: bool = False) -> dict[str, Any]:
    """登记/撤销「结论级」核对。

    为什么必须贴引文：只勾一个「已核对」的复选框，等于把责任推给一个布尔值。
    引文 ≥20 字才收——短到「推荐 AVF」这种片段，无法证明它对应哪一条推荐。
    """
    g = load()
    sid = str(source_id or "").strip()
    if sid not in g.sources:
        raise KeyError(f"没有这个来源：{sid}")
    q = (quote or "").strip()
    if not revoke:
        if len(q) < 20:
            raise ValueError("引文太短（<20 字）：请贴该条目原文句子，否则无法证明核对的是哪一条")
        if not locator.strip():
            raise ValueError("缺条目定位（如 Guideline 4.1 或 第3章第2节）")

    USER_FILE.parent.mkdir(parents=True, exist_ok=True)
    layer: dict = {"sources": [], "entities": [], "triples": [], "verifications": {}}
    if USER_FILE.is_file():
        try:
            layer = json.loads(USER_FILE.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    layer.setdefault("verifications", {})
    if revoke:
        layer["verifications"].pop(sid, None)
    else:
        layer["verifications"][sid] = {
            "quote": q, "locator": locator.strip(), "by": by,
            "at": datetime.now().isoformat(timespec="seconds"),
        }
    layer.setdefault("_meta", {})
    layer["_meta"].update({"updated_at": datetime.now().isoformat(timespec="seconds")})
    USER_FILE.write_text(json.dumps(layer, ensure_ascii=False, indent=1), encoding="utf-8")
    reload_graph(force=True)
    g2 = load()
    return {"ok": True, "source": sid, "revoked": revoke,
            "verification": verification_report(g2)}


def verify_edge(head: str, rel: str, tail: str, *, quote: str, locator: str = "",
                by: str = "unknown", revoke: bool = False) -> dict[str, Any]:
    """登记/撤销**单条关系**的核对。

    与 :func:`verify_source` 的分工：来源级核对回答「这篇文章里确实有这么一句话」；
    逐条核对回答「这条关系就是这句话说的」。前者不能替代后者——

    * S1 挂着 46 条关系，贴一句 KDOQI 原文就把 46 条都标成已核，
      等于替作者宣布他没读过的条目也核实了；
    * 反过来，逐条核对必须先有来源级核对（否则无从知道这句话出自哪篇文章），
      所以这里会检查该边的来源是否已 ``content_checked``，没有就拒绝。

    引文同样要 ≥20 字 + 条目定位：短片段无法定位到具体条目。
    """
    g = load()
    h = g._resolve(head) or str(head or "").strip()
    t = g._resolve(tail) or str(tail or "").strip()
    r = str(rel or "").strip()
    edge = next((e for e in g.edges if e["head"] == h and e["rel"] == r and e["tail"] == t),
                None)
    if edge is None:
        raise KeyError(f"图谱里没有这条关系：{h}-[{r}]->{t}")

    sid = edge["source"]
    if not revoke:
        q = (quote or "").strip()
        if len(q) < 20:
            raise ValueError("引文太短（<20 字）：请贴该条目原文句子，否则无法证明核对的是哪一条")
        if not locator.strip():
            raise ValueError("缺条目定位（如 Guideline 4.1 或 第3章第2节）")
        if not g.sources.get(sid, {}).get("content_checked"):
            raise ValueError(
                f"来源 {sid} 还没做来源级核对。先用 /verify 贴一条引文确认这篇文献里"
                f"确实有相关内容，再来逐条核这条关系——否则等于跳过原文直接盖章")

    USER_FILE.parent.mkdir(parents=True, exist_ok=True)
    layer: dict = {"sources": [], "entities": [], "triples": [],
                   "verifications": {}, "edge_checks": {}}
    if USER_FILE.is_file():
        try:
            layer = json.loads(USER_FILE.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    checks = layer.setdefault("edge_checks", {})
    if not isinstance(checks, dict):
        checks = layer["edge_checks"] = {}
    key = _edge_key(h, r, t)
    if revoke:
        checks.pop(key, None)
    else:
        checks[key] = {"quote": quote.strip(), "locator": locator.strip(), "by": by,
                       "at": datetime.now().isoformat(timespec="seconds"),
                       "source_id": sid}
    layer.setdefault("_meta", {})
    layer["_meta"].update({"updated_at": datetime.now().isoformat(timespec="seconds")})
    USER_FILE.write_text(json.dumps(layer, ensure_ascii=False, indent=1), encoding="utf-8")
    reload_graph(force=True)
    g2 = load()
    done = next((e for e in g2.edges
                 if e["head"] == h and e["rel"] == r and e["tail"] == t), edge)
    return {"ok": True, "edge": {k: done.get(k) for k in
                                 ("head", "rel", "tail", "source", "content_checked",
                                  "content_locator", "content_checked_by")},
            "revoked": revoke, "verification": verification_report(g2)}


def search(q: str, limit: int = 20) -> dict:
    """实体检索：名字/别名/定义子串。给界面用，不调模型。"""
    g = load()
    needle = _norm(q)
    if not needle:
        return {"hits": [], "stats": {"total": 0}}
    hits = []
    for n in g.nodes.values():
        keys = [n["name"], n["en"], *n["aliases"]]
        score = 0
        if any(_norm(k) == needle for k in keys):
            score = 3
        elif any(needle in _norm(k) for k in keys):
            score = 2
        elif needle in _norm(n["definition"]):
            score = 1
        if score:
            hits.append({"id": n["id"], "name": n["name"], "type": n["type"],
                         "type_cn": g.node_types[n["type"]]["cn"], "score": score,
                         "definition": n["definition"], "degree": g.degree(n["id"])})
    hits.sort(key=lambda h: (-h["score"], -h["degree"]))
    return {"hits": hits[:limit], "stats": {"total": len(hits)}}


def graph_view(seed: str | None = None, hops: int = 1, limit: int = 120) -> dict:
    """可视化用子图。没给种子时取度数最高的实体作入口。"""
    g = load()
    if seed:
        sid = g.alias.get(_norm(seed)) or (seed if seed in g.nodes else None)
        if not sid:
            return {"nodes": [], "edges": [], "stats": {"nodes": 0, "edges": 0}}
        sub = subgraph(g, [sid], hops)
    else:
        top = sorted(g.nodes, key=lambda n: -g.degree(n))[:8]
        sub = subgraph(g, top, 1)
    node_map = {n["id"]: n for n in sub["nodes"]}
    nodes = []
    for n in sub["nodes"][:limit]:
        nodes.append({
            "id": n["id"], "name": n["name"], "type": n["type"],
            "type_cn": g.node_types[n["type"]]["cn"],
            "color": g.node_types[n["type"]]["color"],
            "size": 12 + min(24, n["degree"] * 2), "depth": n["depth"],
            "definition": n["definition"],
        })
    links = []
    for e in sub["edges"][:limit * 2]:
        if e["head"] not in node_map or e["tail"] not in node_map:
            continue
        links.append({"source": e["head"], "target": e["tail"],
                      "rel": e["rel"], "rel_cn": REL_CN.get(e["rel"], e["rel"]),
                      "level": e["level"], "source_doc": e["source"],
                      "verified": e["verified"],
                      "color": "#c0392b" if e["level"] == "guideline" else "#94a3b8"})
    return {"nodes": nodes, "links": links,
            "stats": {"nodes": len(nodes), "links": len(links)}}


def to_cypher() -> str:
    """导出 Cypher。需要接 Neo4j 时用，不是运行前提。"""
    g = load()
    lines = ["// 由 kunai 血液透析知识库导出；节点按类型打标签，关系名已校验", ""]
    for n in g.nodes.values():
        name = n["name"].replace("'", "\\'")
        lines.append(f"MERGE (x:{n['type']} {{id:'{n['id']}'}}) SET x.name='{name}', "
                     f"x.definition='{n['definition'].replace(chr(39), chr(92) + chr(39))[:200]}';")
    for e in g.edges:
        pat = re.fullmatch(r"[A-Z_]+", e["rel"])
        rel = e["rel"] if pat else "RELATED_TO"
        lines.append(f"MATCH (a {{id:'{e['head']}'}}), (b {{id:'{e['tail']}'}}) "
                     f"MERGE (a)-[:{rel} {{source:'{e['source']}', level:'{e['level']}'}}]->(b);")
    return "\n".join(lines)
