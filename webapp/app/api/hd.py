"""血液透析知识增强 API（图谱 / 证据问答 / 论文链路 / 入库）。

与既有模块的分工
----------------
* ``/api/knowledge``   —— 方法学资产库（102 章文档），回答「这个分析怎么做」；
* ``/api/tcm``         —— 中医药八域能力注册表，回答「平台能做什么」；
* ``/api/workbench``   —— 数据到论文的流程（路线/缺口/骨架/回填/配图）；
* **``/api/hd``**      —— 血液透析领域的**事实层**，回答「这个结论凭什么」。

四者不重叠：这里只输出「有出处的三元组」，不做统计、不碰患者数据。

权限模型（刻意保守）
--------------------
读写分离，但只有**写**需要凭据：

* 读接口（overview/search/graph/ask/topics/outline/evidence/draft/cypher）默认开放
  —— 本机单人平台的既有约定，且返回内容全部来自只读知识库。
* 写接口（ingest）在下列任一条件下放行：
  1) 配置了 ``KUNAI_HD_WRITE_KEY``，请求头 ``X-Kunai-API-Key`` 与之相等；
  2) 未配置密钥且请求来自回环地址（127.0.0.1 / ::1）。

  这样「本机自己用」零配置，「把端口开到局域网」必须先配密钥——不假装有 RBAC。
  角色不由客户端头决定，这条沿用 ``clinical.py`` 的判断。

异常约定
--------
* 知识库文件缺失/损坏 → **503** + 修复指引（不是 500，用户能看懂该做什么）；
* 参数不合法 → **400**；PHI 命中 → **403**；未知选题 → **404**；
* 模型不可用 → **200** 且 ``mode="evidence_only"``：降级不是错误。
"""

from __future__ import annotations

import os
from typing import Any

from ..auth_dep import public_user
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel, Field

from .. import hd_kg
from ..hd_kg import KGError

router = APIRouter(prefix="/api/hd", tags=["hd"])


# ---------------------------------------------------------------------------
# 请求模型
# ---------------------------------------------------------------------------
class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    hops: int = Field(default=1, ge=1, le=3)
    use_llm: bool = True


class OutlineRequest(BaseModel):
    topic_title: str | None = None
    kind: str | None = Field(default=None, pattern="^(external_validation|therapy_comparison|population_heterogeneity)$")


class DraftRequest(BaseModel):
    topic_title: str | None = None


class VerifyRequest(BaseModel):
    """结论级核对：必须贴原文引文 + 条目定位。

    只允许「贴证据」，不允许「打个勾」——布尔值无法在投稿时证明你核对过哪一条。
    """
    source_id: str
    quote: str = Field(min_length=0, max_length=2000)
    locator: str = Field(default="", max_length=200)
    revoke: bool = False


class EdgeVerifyRequest(BaseModel):
    """逐条核对：指定一条关系，贴能支撑它的原文。

    为什么必须逐条：S1 挂 46 条关系，来源级贴一句引文就给 46 条全盖章，
    等于替作者宣布他没读过的条目也核实了。这里要求点名到关系。
    实体可以写 id 也可以写库里的名字（后端会做归一化匹配）。
    """
    head: str = Field(min_length=1, max_length=120)
    rel: str = Field(min_length=1, max_length=60)
    tail: str = Field(min_length=1, max_length=120)
    quote: str = Field(min_length=0, max_length=2000)
    locator: str = Field(default="", max_length=200)
    revoke: bool = False


class IngestRequest(BaseModel):
    """入库请求。

    ``source`` 必填且必须有标题——没有出处的知识不入库，这是本模块的底线。
    ``triples`` 与 ``text`` 二选一；只给 text 时走规则抽取（保守：需同句出现两个库内实体）。
    """
    source: dict = Field(default_factory=dict)
    triples: list | None = None
    text: str | None = Field(default=None, max_length=200_000)


# ---------------------------------------------------------------------------
# 依赖：写权限
# ---------------------------------------------------------------------------
def _loopback(request: Request) -> bool:
    host = (request.client.host if request.client else "") or ""
    return host in ("127.0.0.1", "::1", "localhost")


def require_write(request: Request, x_kunai_api_key: str | None = Header(default=None)) -> str:
    """写操作鉴权。返回 actor 名（写进用户层，便于追溯）。"""
    key = (os.getenv("KUNAI_HD_WRITE_KEY") or "").strip()
    if key:
        if x_kunai_api_key != key:
            raise HTTPException(403, "写入知识库需要有效密钥（请求头 X-Kunai-API-Key）。"
                                     "本机使用可不配置 KUNAI_HD_WRITE_KEY。")
        return "api-key"
    if not _loopback(request):
        raise HTTPException(403, "未配置 KUNAI_HD_WRITE_KEY 时只允许本机写入。"
                                 "远程写入请先在 .env 配置密钥。")
    return "local"


# ---------------------------------------------------------------------------
# 工具：统一异常映射
# ---------------------------------------------------------------------------
def _wrap(fn, *args, **kwargs) -> Any:
    try:
        return fn(*args, **kwargs)
    except KGError as exc:
        raise HTTPException(503, f"{exc}｜修复：确认 webapp/content/kg/ 下 "
                                 f"hd_ontology.json 与 hd_seed.json 存在且为合法 JSON，"
                                 f"或删除 var/kg/hd_user.json 后重试。") from exc
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc


# ---------------------------------------------------------------------------
# 读：知识库状态与检索
# ---------------------------------------------------------------------------
@router.get("/overview")
def overview():
    """本体 + 规模 + 证据分布 + 未核对出处数。首屏用它。"""
    return _wrap(hd_kg.overview)


@router.get("/search")
def search(q: str = Query(..., min_length=1, max_length=100),
           limit: int = Query(default=20, ge=1, le=100)):
    """实体检索（名字/别名/英文/定义）。不调模型，结果可复现。"""
    return _wrap(hd_kg.search, q, limit)


@router.get("/graph")
def graph(seed: str | None = Query(default=None, max_length=60),
          hops: int = Query(default=1, ge=1, le=3)):
    """可视化子图。不给 seed 时取度数最高的实体作入口。"""
    return _wrap(hd_kg.graph_view, seed, hops)


@router.post("/ask")
def ask(req: AskRequest, user: dict = Depends(public_user)):
    """证据溯源问答。

    返回 ``triples``（每条带 source）与 ``citations``；``mode`` 三态：
    ``llm`` / ``evidence_only``（模型不可用，降级为结构化证据）/ ``no_evidence``。
    """
    return _wrap(hd_kg.ask, req.question, req.hops, req.use_llm, int(user.get("id") or 0))


# ---------------------------------------------------------------------------
# 论文链路
# ---------------------------------------------------------------------------
@router.get("/topics")
def topics(limit: int = Query(default=6, ge=1, le=20)):
    """从证据缺口推选题。每个候选带可行性、新颖度、数据要求与缺口清单。"""
    return _wrap(hd_kg.topics, limit)


@router.post("/outline")
def outline(req: OutlineRequest):
    """IMRaD 大纲：每节写什么 + 用哪些证据锚点。"""
    return _wrap(hd_kg.outline, req.topic_title, req.kind)


@router.get("/evidence")
def evidence(names: str | None = Query(default=None, max_length=300)):
    """证据汇总表。``names`` 逗号分隔；不给则返回全库（按证据等级排序）。"""
    name_list = [n.strip() for n in (names or "").split(",") if n.strip()] or None
    return _wrap(hd_kg.evidence_table, name_list)


@router.post("/draft")
def draft(req: DraftRequest):
    """投稿初稿骨架（Markdown）。结果位全为【待填】，不含任何结果数值。"""
    return _wrap(hd_kg.draft, req.topic_title)


# ---------------------------------------------------------------------------
# 写：导入与维护
# ---------------------------------------------------------------------------
@router.post("/ingest")
def ingest(req: IngestRequest, request: Request,
           x_kunai_api_key: str | None = Header(default=None)):
    """导入来源与三元组。写入 ``var/kg/hd_user.json``，不动种子库。

    种子库随代码走（可 diff、可回滚）；用户导入层单独一份，出问题删掉即可复原。
    """
    actor = require_write(request, x_kunai_api_key)
    payload = {"source": req.source, "text": req.text}
    if req.triples:
        payload["triples"] = req.triples
    return _wrap(hd_kg.ingest, payload, actor)


@router.post("/reload")
def reload_graph(request: Request, x_kunai_api_key: str | None = Header(default=None)):
    """手改 JSON 后强制重载（写权限同上）。"""
    require_write(request, x_kunai_api_key)
    g = _wrap(hd_kg.reload_graph, True)
    return {"ok": True, "nodes": len(g.nodes), "edges": len(g.edges),
            "warnings": g.warnings[:20]}


@router.post("/verify")
def verify(req: VerifyRequest, request: Request,
           x_kunai_api_key: str | None = Header(default=None)):
    """登记/撤销某来源的「结论级」核对（写权限同上）。

    书目核对（PMID/DOI）与结论核对是两件事：前者证明「这篇文章存在」，
    后者证明「这条结论确实写在这一条里」。前者不能替代后者。
    """
    actor = require_write(request, x_kunai_api_key)
    return _wrap(hd_kg.verify_source, req.source_id, quote=req.quote,
                 locator=req.locator, by=actor, revoke=req.revoke)


@router.get("/review-sheet")
def review_sheet():
    """离线核对清单（Markdown）：按来源分组列出全部关系，引文列留空。

    界面一次只列 8 条待核，适合「先核哪几条」；真要核完 73 条得有一张能打印、
    能带进图书馆的表。**不含任何引文**——那一列只能由读原文的人填。
    """
    return _wrap(hd_kg.review_sheet)


@router.post("/edge-verify")
def edge_verify(req: EdgeVerifyRequest, request: Request,
                x_kunai_api_key: str | None = Header(default=None)):
    """登记/撤销**单条关系**的核对（写权限同上）。

    前置条件：该关系的来源必须先做过来源级核对（否则无从确认这句话出自哪篇文章）。
    返回里带 ``verification``，界面据此显示「来源已核 4 个 / 关系已核 0 条」。
    """
    actor = require_write(request, x_kunai_api_key)
    return _wrap(hd_kg.verify_edge, req.head, req.rel, req.tail, quote=req.quote,
                 locator=req.locator, by=actor, revoke=req.revoke)


@router.get("/cypher")
def cypher():
    """导出 Neo4j Cypher（只读）。需要图数据库时用，不是运行前提。"""
    return {"ok": True, "cypher": _wrap(hd_kg.to_cypher)}
