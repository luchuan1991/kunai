"""论文复现 API + 微信 webhook。

接口分工
--------
* ``POST /api/repro/run``     网页/H5 发起复现（登录用户）
* ``GET  /api/repro/{id}``    报告 + 完整轨迹（steps 原样给出）
* ``GET/POST /api/wx/callback`` 微信服务器验证 / 收消息（无登录态，靠签名）
"""

from __future__ import annotations

import threading
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import PlainTextResponse, Response
from pydantic import BaseModel

from .. import agent_store, accounts, agent_llm
from ..auth_dep import current_user, optional_user
from ..repro import link_parser as lp
from ..repro import matcher, runner, wechat

router = APIRouter(tags=["repro"])


# ---------------------------------------------------------------------------
# 预览：不建任务，只告诉用户"这个链接能拿到什么"
# ---------------------------------------------------------------------------
class PreviewReq(BaseModel):
    url: str


@router.post("/api/repro/preview")
def preview(req: PreviewReq, user: dict = Depends(optional_user)):
    """提交前先给判断，避免用户等 2 分钟后才知道"这是知网，跑不了"。

    故意只做分类与元数据抓取（不下载全文），响应控制在 1 秒级。
    """
    kind, level, hint = lp.classify(req.url)
    out = {"ok": True, "kind": kind, "level": level, "hint": hint,
           "can_reproduce": level in (lp.LEVEL_FULL, lp.LEVEL_ABSTRACT)}
    if kind == "unknown" and level == lp.LEVEL_NONE:
        return out
    try:
        p = lp.parse(req.url)
        out.update({"title": p.title, "journal": p.journal, "year": p.year,
                    "doi": p.doi, "pmid": p.pmid, "level": p.level,
                    "error": p.error})
    except Exception as exc:  # noqa: BLE001 —— 预览失败不该 500
        out["error"] = f"{type(exc).__name__}: {exc}"
    return out


class RunReq(BaseModel):
    url: str
    solution_no: int = 0        # >0 表示用户手动指定方案，跳过自动匹配


@router.post("/api/repro/run")
def start(req: RunReq, user: dict = Depends(current_user)):
    uid = int(user.get("id") or 0)
    if not uid:
        raise HTTPException(status_code=401, detail="请先登录")
    if not (req.url or "").strip():
        raise HTTPException(status_code=400, detail="请提供论文链接")
    kind, level, hint = lp.classify(req.url)
    if level == lp.LEVEL_NONE:
        raise HTTPException(status_code=400, detail=hint)

    task = agent_store.create_task(uid, f"复现论文：{req.url}",
                                   title="论文复现", mode="loop")
    if req.solution_no:
        agent_store.save_plan(task["id"], {"forced_solution": req.solution_no})

    def _work():
        try:
            runner.run(task["id"], req.url.strip())
        except Exception as exc:  # noqa: BLE001
            agent_store.set_status(task["id"], "failed", f"{type(exc).__name__}: {exc}")

    threading.Thread(target=_work, daemon=True, name=f"repro-{task['id']}").start()
    return {"ok": True, "task_id": task["id"], "kind": kind, "level": level,
            "hint": hint, "trace": f"/#/studio"}


@router.post("/api/repro/upload")
async def upload_pdf(file: UploadFile = File(...), user: dict = Depends(current_user)):
    """上传论文 PDF 直接复现。

    为什么必须有这个入口：知网/万方/PMC 反爬、付费墙、机构登录这些情况
    占真实使用的相当一部分。没有上传入口，用户在这些场景下就彻底走不通——
    而"发个 PDF"是他唯一做得到的事。
    """
    uid = int(user.get("id") or 0)
    if not uid:
        raise HTTPException(status_code=401, detail="请先登录")
    raw = await file.read()
    if len(raw) > 30 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="PDF 不能超过 30MB")
    if raw[:4] != b"%PDF":
        raise HTTPException(status_code=400, detail="这不是 PDF 文件（或缺文件头）")
    task = agent_store.create_task(uid, "复现上传的论文 PDF", title="论文复现（PDF）")
    ws = agent_store.workspace(task["id"])
    src = ws / "source.pdf"
    src.write_bytes(raw)
    agent_store.register_artifact(task["id"], src, "report", "source.pdf")

    def _work():
        try:
            runner.run_pdf(task["id"], src, file.filename or "uploaded.pdf")
        except Exception as exc:  # noqa: BLE001
            agent_store.set_status(task["id"], "failed", f"{type(exc).__name__}: {exc}")

    threading.Thread(target=_work, daemon=True).start()
    return {"ok": True, "task_id": task["id"], "size": len(raw)}


@router.get("/api/repro/{task_id}")
def get_report(task_id: str, user: dict = Depends(optional_user)):
    task = agent_store.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    uid = int(user.get("id") or 0)
    if uid and task["user_id"] not in (0, uid) and user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="无权访问该任务")

    ws = agent_store.workspace(task_id)
    report = {}
    rp = ws / "repro_report.json"
    if rp.exists():
        import json

        try:
            report = json.loads(rp.read_text(encoding="utf-8"))
        except ValueError:
            report = {}
    arts = []
    for a in agent_store.artifacts(task_id):
        arts.append({**a, "url": f"/api/agent/artifacts/{a['id']}"})
    return {"ok": True, "task": task, "report": report,
            "steps": agent_store.steps(task_id), "artifacts": arts}


@router.get("/api/repro/{task_id}/text")
def wechat_text(task_id: str):
    """给微信侧拿纯文本摘要（用于客服消息或 H5 分享）。"""
    task = agent_store.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    rp = agent_store.workspace(task_id) / "repro_report.json"
    if not rp.exists():
        return PlainTextResponse("复现尚未完成", media_type="text/plain; charset=utf-8")
    import json

    report = json.loads(rp.read_text(encoding="utf-8"))
    return PlainTextResponse(runner.to_wechat_text(report),
                             media_type="text/plain; charset=utf-8")


# ---------------------------------------------------------------------------
# 微信
# ---------------------------------------------------------------------------
@router.get("/api/wx/callback")
def wx_verify(signature: str = "", timestamp: str = "", nonce: str = "",
              echostr: str = ""):
    """公众号后台配置服务器地址时的校验：原样回 echostr。"""
    if not wechat.verify_signature(signature, timestamp, nonce):
        raise HTTPException(status_code=403, detail="签名校验失败")
    return PlainTextResponse(echostr)


@router.post("/api/wx/callback")
async def wx_message(request: Request):
    """收消息。**必须 5 秒内返回**，所以只做解析 + 回执 + 丢后台。"""
    q = request.query_params
    if not wechat.verify_signature(q.get("signature", ""), q.get("timestamp", ""),
                                   q.get("nonce", "")):
        raise HTTPException(status_code=403, detail="签名校验失败")
    body = await request.body()
    msg = wechat.parse_message(body)
    openid = msg.get("FromUserName", "")
    to_user = msg.get("ToUserName", "")
    msg_id = msg.get("MsgId", "") or msg.get("CreateTime", "")

    if not openid:
        return Response(content="success", media_type="text/plain")

    # 重试去重：微信同一消息最多推 3 次，不去重会跑 3 遍任务、扣 3 次算力
    if wechat.dedupe(msg_id):
        return Response(content="success", media_type="text/plain")

    text = msg.get("Content", "") or msg.get("Recognition", "")
    url = wechat.extract_url(text)
    base = str(request.base_url).rstrip("/")

    if msg.get("MsgType") == "event" and msg.get("Event") == "subscribe":
        return PlainTextResponse(wechat.reply_text(
            openid, to_user,
            "把论文链接转发给我，我会解析并尝试复现。\n"
            "支持：arXiv / PMC / PDF 直链 / DOI。\n"
            "知网、万方等需登录的库请直接发 PDF。"), media_type="application/xml")

    if not url:
        return PlainTextResponse(wechat.reply_text(
            openid, to_user,
            "没识别到链接。请发送论文链接，或直接把 PDF 发给我。\n"
            "例：https://arxiv.org/abs/2301.12345"), media_type="application/xml")

    kind, level, hint = lp.classify(url)
    if level == lp.LEVEL_NONE:
        return PlainTextResponse(wechat.reply_text(openid, to_user, hint),
                                 media_type="application/xml")
    if kind in ("paywall", "secondary"):
        # 不建任务：建了也跑不出东西，只会浪费算力并让用户白等
        return PlainTextResponse(wechat.reply_text(openid, to_user, hint),
                                 media_type="application/xml")

    try:
        task_id, tip = wechat.start_repro(openid, url, base)
    except RuntimeError as exc:
        return PlainTextResponse(wechat.reply_text(
            openid, to_user,
            f"{exc}\n请先打开 {base}/portal.html 用手机号登录，再重新发送链接。"),
            media_type="application/xml")
    return PlainTextResponse(wechat.reply_text(openid, to_user, tip),
                             media_type="application/xml")


@router.get("/api/wx/health")
def wx_health():
    return {"ok": True, **wechat.health()}
