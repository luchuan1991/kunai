"""论文检索、标签识别、每日推送。

三个关键决策
============
1. **对话标签识别用"关键词 + 词表"而不是纯模型**。
   模型会把"我今天很累"识别出"疲劳综合征"这种标签，然后推一堆不相干的论文。
   做法：先用规则从对话里抓领域词（命中用户画像关键词优先），再让模型在**给定候选**
   里挑，而不是自由发挥。自由生成标签 = 推送噪音。

2. **推送是"每天一次机会"，不是"实时刷"**。
   实时推送会把用户烦死，也不符合"每日使用智能体时推荐"的要求。
   但**对话触发的推送**是即时的——因为它有明确上下文，用户刚问过这个主题。

3. **推送必须有去重与上限**。同一篇论文对同一用户一天只推一次；
   超过 daily_cap 就排队到次日。这两条在 feed.push 里已经是硬约束。

数据来源：PubMed E-utilities（官方、免费、无需 key）。不抓网页。
"""

from __future__ import annotations

import json
import re
import time
import urllib.parse
import urllib.request
from typing import Any

from . import agent_llm, feed
from .repro.link_parser import _ssl_ctx

EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"


def _get(url: str, timeout: int = 20) -> bytes | None:
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (compatible; kunai-feed/1.0)"})
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_ssl_ctx()) as r:
            return r.read(4 * 1024 * 1024)
    except Exception:  # noqa: BLE001 —— 检索失败不阻断，返回 None 由上层降级
        return None


# ---------------------------------------------------------------------------
# 检索：正文关键词 → PubMed
# ---------------------------------------------------------------------------
def search_pubmed(query: str, retmax: int = 15, days_back: int = 90) -> list[dict]:
    """按检索式取论文。``days_back`` 限定"最新"，避免推 2010 年的经典文献。

    把日期过滤写进检索式（而不是取回来再筛）能显著减少无效条目。
    """
    if not (query or "").strip():
        return []
    term = query.strip()
    if days_back > 0:
        term = f"({term}) AND (\"last {days_back} days\"[dp])"
    q = urllib.parse.urlencode({"db": "pubmed", "term": term, "retmax": retmax,
                                "retmode": "json", "sort": "date"})
    raw = _get(EUTILS + "esearch.fcgi?" + q)
    if not raw:
        return []
    try:
        ids = json.loads(raw.decode("utf-8")).get("esearchresult", {}).get("idlist") or []
    except ValueError:
        return []
    if not ids:
        # 最近 90 天没有结果很常见（冷门方向），退回不限时间再试一次
        if days_back > 0:
            return search_pubmed(query, retmax, days_back=0)
        return []
    return fetch_details(ids)


def fetch_details(pmids: list[str]) -> list[dict]:
    if not pmids:
        return []
    q = urllib.parse.urlencode({"db": "pubmed", "id": ",".join(pmids[:30]),
                                "retmode": "json"})
    raw = _get(EUTILS + "esummary.fcgi?" + q)
    if not raw:
        return []
    try:
        data = json.loads(raw.decode("utf-8")).get("result") or {}
    except ValueError:
        return []
    out = []
    for pid in pmids:
        d = data.get(pid) or {}
        if not d.get("title"):
            continue
        out.append({
            "pmid": pid,
            "title": re.sub(r"<[^>]+>", "", d.get("title", "")).strip(),
            "journal": d.get("fulljournalname") or d.get("source", ""),
            "year": (d.get("pubdate") or "")[:4],
            "authors": ", ".join(a.get("name", "") for a in (d.get("authors") or [])[:6]),
            "doi": next((x.get("value") for x in (d.get("articleids") or [])
                         if x.get("idtype") == "doi"), ""),
            "abstract": "",
            "url": f"https://pubmed.ncbi.nlm.nih.gov/{pid}/",
            "source": "pubmed",
        })
    return out


def enrich_abstract(papers: list[dict], limit: int = 10) -> list[dict]:
    """补摘要（efetch 文本接口）。只给前 N 篇补，避免一次请求过大。"""
    if not papers:
        return papers
    ids = [p["pmid"] for p in papers[:limit] if p.get("pmid")]
    if not ids:
        return papers
    q = urllib.parse.urlencode({"db": "pubmed", "id": ",".join(ids),
                                "retmode": "text", "rettype": "abstract"})
    raw = _get(EUTILS + "efetch.fcgi?" + q, timeout=25)
    if not raw:
        return papers
    text = raw.decode("utf-8", "ignore")
    # 按 "PMID- " 切块，把摘要塞回对应条目
    blocks = re.split(r"\n\s*\n(?=\d+\.\s)", text)
    by_pmid: dict[str, str] = {}
    for b in blocks:
        m = re.search(r"PMID:\s*(\d+)", b)
        if not m:
            continue
        am = re.search(r"(?is)Author information:.*?(?=\n\w{2,4}\s*-)", b)
        ab = re.search(r"(?is)(?:Abstract|摘要)[:：]?\s*(.*?)(?=\n(?:PMID|DOI|Copyright|"
                       r"©|Conflict of interest|Keywords|MeSH)|\Z)", b)
        if ab:
            by_pmid[m.group(1)] = re.sub(r"\s+", " ", ab.group(1)).strip()[:3000]
    for p in papers:
        if not p.get("abstract") and p.get("pmid") in by_pmid:
            p["abstract"] = by_pmid[p["pmid"]]
    return papers


def tag_paper(p: dict, tags: list[str]) -> list[str]:
    """给论文打上命中的标签（用论文自身的题目/摘要反查）。"""
    hay = ((p.get("title") or "") + " " + (p.get("abstract") or "")).lower()
    return [t for t in tags if t and feed.normalize_kw(t) in hay or t.lower() in hay]


def ingest(papers: list[dict], tags: list[str]) -> list[int]:
    """入库并返回新论文 id（已存在的跳过）。"""
    ids = []
    for p in papers:
        if not p.get("tags"):
            p["tags"] = tag_paper(p, tags)
        pid, created = feed.upsert_paper(p)
        if created:
            ids.append(pid)
    return ids


# ---------------------------------------------------------------------------
# 对话标签识别
# ---------------------------------------------------------------------------
#: 领域词表。命中即候选；比纯模型可靠得多（模型会把"累"识别成"疲劳综合征"）。
DOMAIN_LEXICON = [
    "影像组学", "radiomics", "深度学习", "deep learning", "机器学习", "machine learning",
    "多模态", "multimodal", "生存分析", "survival", "cox", "预后", "prognosis",
    "预测模型", "prediction model", "列线图", "nomogram", "肾", "kidney", "renal",
    "透析", "dialysis", "血透", "hemodialysis", "糖尿病", "diabetes", "心血管",
    "cardiovascular", "肿瘤", "cancer", "tumor", "病理", "pathology", "基因组",
    "genomic", "转录组", "transcriptomic", "单细胞", "single-cell", "免疫",
    "immunotherapy", "脑", "brain", "stroke", "中风", "肺", "lung", "肝", "liver",
    "中医", "tcm", "证候", "syndrome", "舌诊", "tongue", "脉诊", "pulse",
]


def detect_tags(text: str, user_keywords: list[str] | None = None,
                use_llm: bool = True, user_id: int = 0) -> dict[str, Any]:
    """从对话里识别研究标签。

    返回 {tags, source, confidence}。
    ``source`` 标明是"用户画像命中""词表命中"还是"模型选择"——
    推送理由要给用户看，不能是黑箱。
    """
    body = (text or "")[:4000]
    low = body.lower()
    kws = [k for k in (user_keywords or []) if k]

    # 第一优先：用户自己填的关键词出现在对话里。这是最强的信号——
    # 他关心什么是他自己说的，不是我们猜的。
    hit_profile = [k for k in kws if k.lower() in low]
    if hit_profile:
        return {"tags": hit_profile[:3], "source": "profile", "confidence": "high"}

    hit_lex = []
    for w in DOMAIN_LEXICON:
        if w in low and w not in hit_lex:
            hit_lex.append(w)
    if hit_lex:
        # 词表命中后，再和画像做交集：如果用户画像里有相关词，优先用画像词
        merged = [k for k in kws if any(k.lower() in w or w in k.lower() for w in hit_lex)]
        return {"tags": (merged or hit_lex)[:3], "source": "lexicon",
                "confidence": "medium" if len(hit_lex) > 1 else "low"}

    if not use_llm or not agent_llm.status(user_id).get("ready"):
        return {"tags": [], "source": "none", "confidence": "none"}

    # 模型只在**候选集**里挑，不允许自由生成：自由生成 = 噪声推送
    cands = kws + [w for w in DOMAIN_LEXICON if w not in kws][:40]
    prompt = ("从候选标签中挑出与下面这段对话最相关的标签，最多 3 个，只输出 JSON 数组，"
              "没有相关就输出 []。不要输出候选以外的词。\n"
              f"候选：{json.dumps(cands, ensure_ascii=False)}\n\n对话：{body[:1200]}")
    try:
        out, _, _ = agent_llm.chat(prompt, max_tokens=200, user_id=user_id)
        s, e = out.find("["), out.rfind("]")
        picked = json.loads(out[s:e + 1]) if s >= 0 and e > s else []
        picked = [p for p in picked if p in cands][:3]
        return {"tags": picked, "source": "llm" if picked else "none",
                "confidence": "low" if picked else "none"}
    except (RuntimeError, ValueError):
        return {"tags": [], "source": "none", "confidence": "none"}


# ---------------------------------------------------------------------------
# 推送
# ---------------------------------------------------------------------------
def daily_push(user_id: int, force: bool = False) -> dict:
    """每日推荐：按画像关键词检索 → 去重入库 → 推给用户。

    ``force`` 用于测试与"用户主动刷新"，绕过免打扰与每日上限判断。
    """
    prof = feed.get_profile(user_id)
    if not prof or not prof.get("keywords"):
        return {"pushed": 0, "reason": "尚未设置研究领域关键词"}
    s = feed.get_settings(user_id)
    if not s["enabled"] and not force:
        return {"pushed": 0, "reason": "推送已关闭"}
    if not force and feed.in_quiet_hours(user_id):
        return {"pushed": 0, "reason": "处于免打扰时段"}

    pushed, skipped = [], []
    for kw in prof["keywords"]:
        papers = search_pubmed(kw, retmax=8, days_back=30)
        papers = enrich_abstract(papers, limit=6)
        ingest(papers, [kw])
        for p in papers:
            pid, _ = feed.upsert_paper(p)
            ok, why = feed.push(user_id, pid, kw, "inbox", force=force)
            if ok:
                pushed.append({"paper_id": pid, "title": p["title"], "tag": kw})
            else:
                skipped.append({"title": p["title"], "why": why})
        if len(pushed) >= s["daily_cap"]:
            break
    # 一条都没推成时必须给出原因：空手而归还不说为什么，用户只会以为坏了
    reason = ""
    if not pushed and skipped:
        reason = skipped[0]["why"]
    elif not pushed:
        reason = "本次检索没有新论文（可能都推过了或在时间窗外）"
    return {"pushed": len(pushed), "items": pushed,
            "skipped": skipped[:5], "reason": reason}


def push_for_tags(user_id: int, tags: list[str], source: str = "chat") -> list[dict]:
    """对话触发：按识别到的标签即时推一篇最相关的。

    只推 1 篇：对话中途刷出 5 条论文会打断用户思路。要更多让他去"推荐"页看。
    """
    if not tags:
        return []
    out = []
    for tag in tags[:2]:
        papers = search_pubmed(tag, retmax=5, days_back=90)
        papers = enrich_abstract(papers, limit=3)
        if papers:
            ingest(papers, [tag])
        for p in papers:
            pid, _ = feed.upsert_paper(p)
            ok, why = feed.push(user_id, pid, tag, "inbox")
            if ok:
                out.append({"paper_id": pid, "title": p["title"], "tag": tag,
                            "source": source, "url": p.get("url", "")})
                break
            if why == "今日已推送过该论文":
                continue
    return out[:1] if out else []
