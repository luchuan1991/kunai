"""微信接入：服务号消息 webhook + 异步复现。

三个必须处理的现实约束
======================
1. **微信要求 5 秒内响应**，否则重试 3 次并把消息标记为失败。
   所以 webhook 只做"校验 + 回执 + 丢队列"，实际执行在后台线程。
2. **微信会重试**（同一 MsgId 最多 3 次）。必须按 MsgId 去重，
   否则用户发一条链接会跑三遍、扣三次算力。
3. **被动回复只能回一次**，长任务不可能同步返回结果。
   所以回复"已开始 + 轨迹链接"，完成后用模板消息补推（需公众号资质）。
   没有模板消息权限时，用户在 H5 里看结果——这一点必须在回复里说清楚。

签名校验
========
微信用 sha1(sort(token, timestamp, nonce)) 校验来源。**必须实现**，
否则任何人都能伪造消息让平台跑任务（等于开放免费算力）。
"""

from __future__ import annotations

import hashlib
import os
import re
import threading
import time
import urllib.parse
import xml.etree.ElementTree as ET

from .. import agent_store, accounts

#: 公众号后台配置的 Token（不是 access_token）
WX_TOKEN = os.getenv("KUNAI_WX_TOKEN", "")
#: 已处理消息去重表（内存足够：只保留最近 1 小时）
_SEEN: dict[str, float] = {}
_SEEN_TTL = 3600


def configured() -> bool:
    return bool(WX_TOKEN)


def verify_signature(signature: str, timestamp: str, nonce: str) -> bool:
    """微信服务器签名校验。未配置 Token 时一律拒绝——
    "没配置就放行"是最容易留下的后门。"""
    if not WX_TOKEN:
        return False
    raw = "".join(sorted([WX_TOKEN, timestamp or "", nonce or ""]))
    return hashlib.sha1(raw.encode()).hexdigest() == (signature or "")


def parse_message(body: bytes) -> dict:
    """解析 XML 消息。只取需要的字段，忽略其余。"""
    try:
        root = ET.fromstring(body)
    except ET.ParseError:
        return {}
    return {child.tag: (child.text or "") for child in root}


def extract_url(text: str) -> str:
    """从消息里抠出第一个 URL。

    用户常常只发一段话（"帮我复现这个 https://... 谢谢"），
    所以不能假设整条消息就是链接。
    """
    m = re.search(r"https?://[^\s<>\"']+", text or "")
    return m.group(0).rstrip("。，、；）)") if m else ""


def dedupe(msg_id: str) -> bool:
    """返回 True 表示是重复消息，应忽略。"""
    now = time.time()
    for k, ts in list(_SEEN.items()):
        if now - ts > _SEEN_TTL:
            _SEEN.pop(k, None)
    if msg_id and msg_id in _SEEN:
        return True
    if msg_id:
        _SEEN[msg_id] = now
    return False


def reply_text(to_user: str, from_user: str, content: str) -> str:
    """构造被动回复 XML。Content 必须 CDATA 包裹，且不能含未转义的 ]]>。"""
    safe = (content or "").replace("]]>", "]] >")
    return ("<xml>"
            f"<ToUserName><![CDATA[{to_user}]]></ToUserName>"
            f"<FromUserName><![CDATA[{from_user}]]></FromUserName>"
            f"<CreateTime>{int(time.time())}</CreateTime>"
            "<MsgType><![CDATA[text]]></MsgType>"
            f"<Content><![CDATA[{safe}]]></Content>"
            "</xml>")


def start_repro(openid: str, url: str, base_url: str = "") -> tuple[str, str]:
    """建任务并丢到后台。返回 (task_id, 给用户的一句话)。

    这里**不等待执行**：微信 5 秒的时间窗等不起解析 + 建模 + 画图。
    """
    from .. import accounts
    from . import link_parser, runner

    # 微信 openid 映射到平台账号：没绑定时用一个匿名占位账号，保证任务有归属
    uid = _user_for_openid(openid)
    task = agent_store.create_task(
        uid, f"复现论文：{url}", title=f"论文复现 · {link_parser.classify(url)[0]}",
        mode="loop")
    if uid <= 0:
        raise RuntimeError("微信用户未绑定平台账号（请先在 H5 里登录一次）")

    def _work():
        try:
            report = runner.run(task["id"], url)
            _notify_done(openid, task["id"], report, base_url)
        except Exception as exc:  # noqa: BLE001 —— 后台线程必须自己兜住
            agent_store.set_status(task["id"], "failed", f"{type(exc).__name__}: {exc}")

    threading.Thread(target=_work, daemon=True, name=f"wx-repro-{task['id']}").start()
    tip = (f"已开始复现，约 1–3 分钟。\n"
           f"看进度：{base_url}/#/studio\n"
           f"任务号：{task['id']}")
    return task["id"], tip


def _user_for_openid(openid: str) -> int:
    """微信用户 → 平台账号。

    产品决定：**不做静默建号**。用户必须先在 H5 里用手机号登录并完成绑定，
    否则微信侧无法追溯、也无法扣费。未绑定时返回 0，由上层提示去绑定。
    """
    if not openid:
        return 0
    with accounts._conn() as conn:  # noqa: SLF001
        row = conn.execute("SELECT user_id FROM wx_bindings WHERE openid=?",
                           (openid,)).fetchone()
    return int(row["user_id"]) if row else 0


BINDING_SCHEMA = """
CREATE TABLE IF NOT EXISTS wx_bindings (
    openid     TEXT PRIMARY KEY,
    user_id    INTEGER NOT NULL,
    bound_at   REAL NOT NULL
);
"""


def init_db() -> None:
    with accounts._conn() as conn:  # noqa: SLF001
        conn.executescript(BINDING_SCHEMA)
        conn.commit()


def bind(openid: str, user_id: int) -> None:
    with accounts._conn() as conn:  # noqa: SLF001
        conn.execute("INSERT INTO wx_bindings(openid,user_id,bound_at) VALUES(?,?,?)"
                     " ON CONFLICT(openid) DO UPDATE SET user_id=excluded.user_id",
                     (openid, user_id, time.time()))
        conn.commit()


def _notify_done(openid: str, task_id: str, report: dict, base_url: str) -> None:
    """完成后补推一条。没有模板消息权限时，这条会落空——
    所以它只是"锦上添花"，结果始终以 H5 为准。"""
    token = os.getenv("KUNAI_WX_APPID", ""), os.getenv("KUNAI_WX_SECRET", "")
    if not all(token):
        return
    try:
        _send_custom(openid, f"复现完成：{report.get('conclusion_cn', '')}\n"
                             f"看报告：{base_url}/#/studio")
    except Exception:  # noqa: BLE001 —— 推送失败不影响任务结果
        pass


def _send_custom(openid: str, text: str) -> None:
    """客服消息接口（需 access_token）。留作接入点，不在本地版启用。"""
    raise NotImplementedError(
        "客服消息需公众号 access_token 与 IP 白名单；本地版不启用，"
        "结果以 H5 任务页为准")


def health() -> dict:
    return {"provider": "wechat-mp", "ready": configured(),
            "detail": "ok" if configured() else "未配置 KUNAI_WX_TOKEN"}
