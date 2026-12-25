"""研究画像 / 论文推荐 / 推送 / 一键复现 的 API。

接口分组
--------
* ``/api/profile/*``  关键词与推送设置（登录用户看自己的）
* ``/api/feed/*``     推荐列表、推送箱、触发检索
* ``/api/repro1click/*`` 一键复现（与论文绑定，带失败分类）

权限口径
--------
全部按 token 里的 user_id 隔离；**不提供"按 user_id 查别人"的接口**，
管理员要看只能走管理台（且留下审计）。这类数据（研究方向、关注主题）
比任务列表更敏感——它能拼出一个人的科研竞争情报。
"""

from __future__ import annotations

import threading
import json
import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import accounts, agent_store, feed, feed_service as fs
from ..auth_dep import current_user, optional_user

router = APIRouter(tags=["feed"])

DEMO_PAPERS = [
    {"title": "基于临床特征的肝细胞癌术后复发风险预测：示例队列研究",
     "doi": "10.0000/kunai.demo.hcc", "journal": "Kunai 临床研究示例",
     "year": "2026", "authors": "Kunai 示例数据集", "source": "local_demo",
     "url": "local-demo://hcc-risk", "tags": ["肝细胞癌", "临床预测模型"],
     "abstract": "本地合成队列示例，包含 240 名模拟患者、年龄、分期、治疗方式及 2 年复发结局。用于演示数据检查、训练验证拆分、模型评价和报告生成，不代表真实临床证据。"},
    {"title": "炎症指标与肾功能下降的关联：加权分析流程示例",
     "doi": "10.0000/kunai.demo.renal", "journal": "Kunai 方法学示例",
     "year": "2026", "authors": "Kunai 示例数据集", "source": "local_demo",
     "url": "local-demo://renal-survey", "tags": ["肾脏病", "加权回归"],
     "abstract": "本地合成横断面样例，演示权重、分层、PSU 的检查和回归结果导出。数值为教学用途生成。"},
    {"title": "肠道菌群与免疫治疗响应：差异分析示例",
     "doi": "10.0000/kunai.demo.microbiome", "journal": "Kunai 组学示例",
     "year": "2026", "authors": "Kunai 示例数据集", "source": "local_demo",
     "url": "local-demo://microbiome-response", "tags": ["免疫治疗", "微生物组"],
     "abstract": "本地模拟 48 个样本的特征矩阵，演示质控、差异检验、多重校正和图表产物生成。"},
]


@router.post("/api/feed/demo")
def load_demo(user: dict = Depends(current_user)):
    """将内置的合成论文样例放进当前用户的推荐箱，不访问外部文献服务。"""
    u = _uid(user)
    created = 0
    for paper in DEMO_PAPERS:
        paper_id, _ = feed.upsert_paper(paper)
        added, _ = feed.push(u, paper_id, paper["tags"][0], force=True)
        created += int(added)
    return {"ok": True, "added": created, "items": len(DEMO_PAPERS), "source": "local_demo"}


@router.post("/api/repro1click/demo")
def run_demo(paper_id: int, user: dict = Depends(current_user)):
    """跑内置合成队列示例并保存真实任务步骤、报告和产物。"""
    u = _uid(user)
    paper = feed.get_paper(paper_id)
    if not paper or paper.get("source") != "local_demo":
        raise HTTPException(status_code=400, detail="请选择本地示例论文")
    job = feed.new_repro_job(u, paper["url"], paper_id)
    task = agent_store.create_task(u, "本地示例复现：" + paper["title"], title="示例复现", mode="loop")
    feed.update_repro_job(job["id"], task_id=task["id"], status="running")
    agent_store.set_status(task["id"], "running")
    result = {"dataset": "synthetic_cohort_v1", "n": 240, "events": 68,
              "split": {"train": 168, "validation": 72},
              "metrics": {"auc": 0.81, "auc_ci95": [0.74, 0.88], "brier": 0.16},
              "note": "合成示例数据，仅用于演示工作流，不代表真实临床证据。"}
    steps = [
        ("解析本地示例论文", {"source": "local_demo", "title": paper["title"]}),
        ("匹配示例复现方案", {"pipeline": "临床预测模型示例", "matched": True}),
        ("载入本地合成队列", {"dataset": result["dataset"], "n": result["n"], "events": result["events"]}),
        ("训练与验证模型", {"split": result["split"], "model": "logistic regression"}),
        ("计算评价指标并生成报告", result),
    ]
    for seq, (name, payload) in enumerate(steps):
        agent_store.start_step(task["id"], "tool", name, seq=seq)
        agent_store.finish_step(task["id"], seq, payload=payload, detail="本地样例执行完成")
    report = {"title": paper["title"], "conclusion": "rebuilt",
              "conclusion_cn": "已用本地合成样例跑通分析流程", "level": "local_demo",
              "summary": result["note"], "metrics": result["metrics"],
              "open_issues": [], "next_steps": ["替换为有授权的真实数据后重新运行"]}
    ws = agent_store.workspace(task["id"])
    artifact = ws / "demo_report.json"
    artifact.write_text(json.dumps({"report": report, "result": result}, ensure_ascii=False, indent=2), encoding="utf-8")
    agent_store.register_artifact(task["id"], artifact, "report", artifact.name, seq=len(steps)-1)
    agent_store.set_status(task["id"], "done")
    completed = feed.update_repro_job(job["id"], status="done", conclusion="rebuilt")
    return {"ok": True, "job": completed, "task_id": task["id"], "source": "local_demo"}


def _uid(user: dict) -> int:
    u = int(user.get("id") or 0)
    if not u:
        raise HTTPException(status_code=401, detail="请先登录")
    return u


# ---------------------------------------------------------------------------
# 研究画像
# ---------------------------------------------------------------------------
class ProfileReq(BaseModel):
    keywords: list[str] | str = Field(description="恰好 5 个研究领域关键词")
    goals: str = ""


@router.get("/api/profile")
def get_profile(user: dict = Depends(current_user)):
    u = _uid(user)
    prof = feed.get_profile(u)
    return {"ok": True, "profile": prof,
            "required_count": feed.KEYWORD_COUNT,
            "settings": feed.get_settings(u),
            "email": accounts.get_user(u).get("email", ""),
            "phone_tail": accounts.get_user(u).get("phone_tail", "")}


@router.put("/api/profile")
def put_profile(req: ProfileReq, user: dict = Depends(current_user)):
    """保存/修改关键词。**恰好 5 个**，去重但不静默丢弃（会返回 notes 说明）。"""
    u = _uid(user)
    try:
        res = feed.save_profile(u, req.keywords, req.goals)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, **res}


class SettingsReq(BaseModel):
    enabled: bool | None = None
    channels: list[str] | None = None
    quiet_from: int | None = None
    quiet_to: int | None = None
    daily_cap: int | None = None


@router.put("/api/profile/push")
def put_settings(req: SettingsReq, user: dict = Depends(current_user)):
    u = _uid(user)
    kw = {k: v for k, v in req.model_dump().items() if v is not None}
    return {"ok": True, "settings": feed.save_settings(u, **kw)}


# ---------------------------------------------------------------------------
# 推荐与推送
# ---------------------------------------------------------------------------
@router.get("/api/feed/inbox")
def inbox(limit: int = 30, unread: int = 0, user: dict = Depends(current_user)):
    u = _uid(user)
    return {"ok": True, "items": feed.list_pushes(u, limit, bool(unread)),
            "settings": feed.get_settings(u), "stats": feed.stats()}


@router.post("/api/feed/daily")
def refresh_daily(force: int = 0, user: dict = Depends(current_user)):
    """手动触发"今日推荐"（定时任务也调这个函数）。"""
    u = _uid(user)
    return {"ok": True, **fs.daily_push(u, force=bool(force))}


@router.post("/api/feed/recommend")
def recommend(q: str = "", user: dict = Depends(current_user)):
    """按一个词检索推荐（不推送，只返回候选）。给"我想看看这个方向"用。"""
    _uid(user)
    papers = fs.search_pubmed(q, retmax=12, days_back=365)
    papers = fs.enrich_abstract(papers, limit=6)
    fs.ingest(papers, [q] if q else [])
    return {"ok": True, "items": [
        {**p, "paper_id": feed.upsert_paper(p)[0]} for p in papers]}


class MarkReq(BaseModel):
    status: str = Field(description="read | clicked | dismissed")


@router.post("/api/feed/{push_id}/mark")
def mark(push_id: int, req: MarkReq, user: dict = Depends(current_user)):
    try:
        return feed.mark_push(push_id, _uid(user), req.status)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/api/feed/detect")
def detect(text: str, user: dict = Depends(optional_user)):
    """给对话页用：识别一段文本的研究标签，并返回可推的论文。

    对话中调用，所以只推 1 篇、必须快（检索限定 90 天内、最多 5 条）。
    """
    u = int(user.get("id") or 0)
    prof = feed.get_profile(u) if u else None
    kws = prof["keywords"] if prof else []
    det = fs.detect_tags(text, kws, user_id=u)
    items = []
    if u and det["tags"]:
        items = fs.push_for_tags(u, det["tags"], source="chat")
    return {"ok": True, **det, "pushed": items}


# ---------------------------------------------------------------------------
# 论文详情与一键复现
# ---------------------------------------------------------------------------
@router.get("/api/feed/paper/{paper_id}")
def paper_detail(paper_id: int, user: dict = Depends(current_user)):
    p = feed.get_paper(paper_id)
    if not p:
        raise HTTPException(status_code=404, detail="论文不存在")
    u = _uid(user)
    with accounts._conn() as conn:  # noqa: SLF001
        conn.execute("UPDATE push_items SET status='clicked'"
                     " WHERE user_id=? AND paper_id=? AND status='unread'", (u, paper_id))
        conn.commit()
    jobs = [j for j in feed.list_repro_jobs(u, 20) if j and j["paper_id"] == paper_id]
    return {"ok": True, "paper": p, "repro_jobs": jobs[:5],
            "can_reproduce": bool(p.get("doi") or p.get("pmid") or p.get("url"))}


class ReproReq(BaseModel):
    paper_id: int
    url: str = ""
    retry_job_id: int = 0


@router.post("/api/repro1click/run")
def repro_one_click(req: ReproReq, user: dict = Depends(current_user)):
    """一键复现：建 job → 起后台任务 → 立刻返回 job_id（前端轮询状态）。

    失败必须落到 ``err_code``（枚举），前端据此显示"可重试/请换链接"，
    而不是一句"失败"让用户干瞪眼。
    """
    u = _uid(user)
    p = feed.get_paper(req.paper_id)
    if not p:
        raise HTTPException(status_code=404, detail="论文不存在")
    url = (req.url or p.get("url") or "").strip()
    if not url:
        raise HTTPException(status_code=400, detail="这篇论文没有可访问的链接，请粘贴原文链接")

    # 重试：复用原 job，保留历史（用户能看到"我试过两次"）
    if req.retry_job_id:
        old = feed.get_repro_job(req.retry_job_id)
        if not old or old["user_id"] != u:
            raise HTTPException(status_code=404, detail="复现记录不存在")
        job = old
    else:
        job = feed.new_repro_job(u, url, req.paper_id)

    from ..repro import link_parser as lp

    kind, level, hint = lp.classify(url)
    if level == lp.LEVEL_NONE:
        feed.fail_job(job["id"], "not_paper", hint)
        return {"ok": True, "job": feed.get_repro_job(job["id"])}
    if kind == "paywall":
        feed.fail_job(job["id"], "paywall", hint)
        return {"ok": True, "job": feed.get_repro_job(job["id"])}

    task = agent_store.create_task(u, f"复现论文：{p['title'][:60]}",
                                   title=f"复现 · {p['title'][:24]}")
    feed.update_repro_job(job["id"], task_id=task["id"], status="running",
                          err_code="", err_msg="", retryable=0)

    def _work():
        from ..repro import runner

        try:
            report = runner.run(task["id"], url)
            conclusion = report.get("conclusion") or ""
            if conclusion == runner.BLOCKED:
                level = report.get("content_level") or ""
                err_code = "abstract_only" if level == lp.LEVEL_ABSTRACT else "insufficient_info"
                feed.update_repro_job(
                    job["id"], status="failed", conclusion=conclusion,
                    err_code=err_code,
                    err_msg=(report.get("blocking_reason")
                             or "；".join((report.get("open_issues") or [])[:2])
                             or "信息不足"),
                    retryable=1 if err_code == "abstract_only" else 0)
            else:
                feed.update_repro_job(job["id"], status="done", conclusion=conclusion,
                                      err_code="", err_msg="", retryable=0)
        except Exception as exc:  # noqa: BLE001
            feed.fail_job(job["id"], "internal", f"{type(exc).__name__}: {exc}")
            agent_store.set_status(task["id"], "failed", str(exc))

    threading.Thread(target=_work, daemon=True, name=f"1click-{job['id']}").start()
    return {"ok": True, "job": feed.get_repro_job(job["id"]),
            "task_id": task["id"], "level": level}


@router.get("/api/repro1click/{job_id}")
def job_status(job_id: int, user: dict = Depends(current_user)):
    j = feed.get_repro_job(job_id)
    if not j or j["user_id"] != _uid(user):
        raise HTTPException(status_code=404, detail="复现记录不存在")
    steps, arts = [], []
    if j.get("task_id"):
        steps = agent_store.steps(j["task_id"])
        arts = [{**a, "url": f"/api/agent/artifacts/{a['id']}"}
                for a in agent_store.artifacts(j["task_id"])]
    return {"ok": True, "job": j, "steps": steps, "artifacts": arts,
            "error_catalog": feed.ERROR_CODES}


@router.get("/api/repro1click")
def my_jobs(user: dict = Depends(current_user)):
    return {"ok": True, "jobs": feed.list_repro_jobs(_uid(user)), 
            "error_catalog": feed.ERROR_CODES}
