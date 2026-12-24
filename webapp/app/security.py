"""鉴权中间件：默认拒绝，白名单显式放行。

## 为什么不逐个接口加 `Depends`

实测：200 个写接口里 153 个没有任何鉴权。逐个加的话，维护者要在 30 个文件里
改 153 处，做三遍也总会漏。而漏一处就是一个真实的越权口子。

中间件把这个关系反过来：**默认关闭，忘了加就是 401（用户看得见、能反馈）；
忘了保护就是泄露（没人知道）。** 宁可多拦一次，不能少拦一次。

## 三档模式（`KUNAI_SECURITY`）

| 值 | 行为 | 用在 |
|---|---|---|
| `off` | 完全不管，等同改造前 | 出了故障紧急回退 |
| `normal`（默认） | 写接口要求登录；读接口匿名可访问 | 本地单机版 |
| `strict` | 除白名单外**所有** `/api/*` 都要求登录 | 云端 |

默认用 `normal` 而不是 `strict`：本地版是单机工具，用户开机就要能用，
每次都弹登录会把人赶走。上云时把 `KUNAI_SECURITY=strict` 写进 systemd。

## 「没登录也能建任务」为什么在白名单里

本地版的设计是"匿名可用、登录后归属账号"（`agent_store` 的 `user_id=0`）。
云端要关掉这个口子，靠的是 `strict` 模式——它不看白名单里的
`local_only` 标记。所以同一条记录在两种模式下行为不同，这是刻意的。
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

from fastapi import Request
from fastapi.responses import JSONResponse

from . import accounts

#: 任何模式下都允许匿名。键是路径，值是理由（写清楚为什么，避免后人随手加）。
PUBLIC: dict[str, str] = {
    "/api/health": "健康检查，用来判断服务是否活着，不能要求会话",
    "/api/account/captcha": "注册与找回密码的图形验证",
    "/api/account/email-code": "邮箱收件验证",
    "/api/account/sms-code": "手机号短信验证",
    "/api/account/reset-password": "校验找回验证码并重设密码",
    "/api/account/register": "注册入口，必然匿名：注册时还没有账号",
    "/api/account/login": "登录入口，必然匿名：登录时还没有会话",
    "/api/account/wechat/start": "匿名用户从同源门户发起微信授权，绑定另验登录会话",
    "/api/account/wechat/callback": "用一次性状态和浏览器凭证验证微信扫码回调",
    "/api/account/me": "登录态查询必须能匿名调用，否则门户拿不到「未登录」状态",
    "/api/account/sso": "一次性登录票据换会话：持票人还没会话，要求先登录是死循环",
    "/api/account/signup-policy": "注册页要能匿名判断是否需要邀请码，否则用户填完才被拒",
    "/api/membership/offer": "邀请页在登录前展示套餐，由接口核验会员卡邀请码",
    "/api/membership/points-pricing": "积分充值价目表是公开信息，邀请页要给未登录用户看",
    "/api/billing/plans": "价目表是公开信息，门户要给未登录用户看",
    "/api/billing/purchase-options": "购买页的会员卡与积分价目，公开信息",
    "/api/billing/wechat/notify": "微信支付异步回调，靠微信平台签名验真伪，无会话",
    "/api/billing/wechat/oauth/callback": "公众号网页授权回调：微信跳转回来时带一次性 state 换 openid，用户身份由 state 记录，无会话头",
    "/api/desktop/releases": "桌面端发布清单，门户下载区要能匿名读到",
    "/api/desktop/platform-stats": "门户首页的板块计数，纯数字、不含任何用户数据",
    "/api/wx/callback": "微信服务器回调，靠签名验真伪，没有会话",
    "/api/wx/token": "微信服务器取 access_token 的回调，靠签名验真伪，无会话",
    "/api/repro/preview": "链接预览：告诉用户这个链接能不能复现，注册前就该能看",
}

#: 任何模式下都允许匿名的**子路径**前缀。桌面端安装包是公开分发物，门户匿名可点下载；
#: 文件本身不含任何用户数据，下载计数只按平台累加。
PUBLIC_PREFIXES: dict[str, str] = {
    "/api/desktop/download/": "桌面端安装包下载：门户下载区匿名可见，安装包是公开分发物",
}

#: 只在 `normal`（本地）模式放行的路径。`strict` 模式下照样要登录。
LOCAL_ONLY: dict[str, str] = {
    "/api/agent/tasks": "本地版允许匿名建任务；云端由 strict 模式收口",
    "/api/agent/files": "本地单机任务可上传资料，云端按登录账号隔离",
    "/api/agent/files/inspect": "资料上传前只读检查，与本地单机上传使用相同权限",
    "/api/agent/memories": "本地版允许匿名管理自己的成功经验记忆",
    "/api/repro/run": "本地版允许匿名发起论文复现；云端 strict 模式要求登录",
    "/api/chat": "本地对话匿名可用：单机工具开机就用，不该先弹登录",
    "/api/chat/stream": "本地流式对话匿名可用，与 /api/chat 同一策略",
}

#: 本地允许匿名的**子路径**。任务详情/暂停/继续/反馈都在 /api/agent/tasks/<id>/... 下，
#: 只放行父路径不够，本地匿名任务会在“提交反馈”时突然 401。
#: 任务归属仍由路由内的 _assert_owner 判断，这里只解决“有没有会话”。
LOCAL_PREFIXES: dict[str, str] = {
    "/api/agent/tasks/": "本地匿名任务的详情、暂停、续跑与人在回路反馈",
    "/api/agent/memories/": "本地匿名删除自己的记忆",
}

#: 纯计算接口前缀：本地版允许匿名（单机工具，开机即用），`strict` 模式下照样要登录。
#:
#: 这条规则替代了「逐个列 109 条路径」——那 109 条全是统计/富集/绘图/组学算法，
#: 共同点是：**不写用户数据、不执行外部程序、不碰账号与算力**。
#: 已逐个核实过函数体（扫描 subprocess/os.system/exec/eval/unlink/open(w)），
#: 只有 caps.py 的 upload/uploads/run 含危险调用，那三个已单独加鉴权，不在此列。
CALC_PREFIXES: tuple[tuple[str, str], ...] = (
    ("/api/tools/", "科研工具箱：统计、富集、绘图、方剂检索等纯计算"),
    ("/api/draw/", "绘图渲染"),
    ("/api/charts/analysis/", "数据作图的本地表格计算，仅返回数值结果和图表，输入不落盘"),
    ("/api/hd/", "高维数据分析"),
    ("/api/solutions/", "方案库浏览与参数说明"),
    ("/api/syndrome/", "证候辨证推理"),
    ("/api/gaps/", "数据缺口分析"),
    # 实际路由是连写的（goenrich 不是 go_enrich），一开始按文件名猜错了，
    # 扫描器立刻把它们列成缺口——这就是"跑一遍就暴露"的价值。
    ("/api/goenrich/", "GO 富集"),
    ("/api/keggenrich/", "KEGG 富集"),
    ("/api/kegggene/", "KEGG 基因映射"),
    ("/api/gogene/", "GO 基因映射"),
    ("/api/go/", "GO 注释"),
    ("/api/kegg/", "KEGG 通路"),
    ("/api/do/enrich", "疾病本体富集"),
    ("/api/ksea/", "激酶活性推断"),
    ("/api/ppa/", "蛋白互作"),
    ("/api/ppi/", "蛋白互作网络"),
    ("/api/microbiome/", "微生物组分析"),
    ("/api/radiomics/", "影像组学特征"),
    ("/api/cibersort/", "免疫浸润"),
    ("/api/infercnv/", "拷贝数推断"),
    ("/api/rds/", "RDS 数据读取"),
    ("/api/cases/", "医案解析（纯解析，不落库）"),
    ("/api/disease/", "疾病实体解析"),
    ("/api/advisor/", "研究建议"),
    ("/api/qa/", "中医问答"),
    ("/api/engines/", "计算引擎元信息"),
    ("/api/localdb/", "本地库元信息"),
    ("/api/extern/", "外部数据元信息"),
)

#: 已知不能匿名的一次性放行（逐条写清理由，避免被 CALC_PREFIXES 误放行）
NEVER_ANONYMOUS = {
    "/api/caps/upload", "/api/caps/uploads", "/api/caps/run",
    "/api/caps/raw",
}

#: 读方法不受 `normal` 模式限制，但 `strict` 模式下仍要登录。
READ_METHODS = {"GET", "HEAD", "OPTIONS"}

#: 审计日志路径（JSONL，追加写；写失败不影响请求）
AUDIT = Path(__file__).resolve().parents[2] / "var" / "security_audit.jsonl"


def mode() -> str:
    """当前安全档位。``KUNAI_SECURITY`` 优先，其次看旧的 ``KUNAI_REQUIRE_LOGIN``。"""
    raw = (os.getenv("KUNAI_SECURITY") or "").strip().lower()
    if raw in ("off", "normal", "strict"):
        return raw
    # 兼容老配置：以前只有 KUNAI_REQUIRE_LOGIN=1/0
    if (os.getenv("KUNAI_REQUIRE_LOGIN", "0").strip() in ("1", "true", "yes")):
        return "strict"
    return "normal"


def _is_public(path: str, sec: str) -> bool:
    if path in PUBLIC:
        return True
    if any(path.startswith(pre) for pre in PUBLIC_PREFIXES):
        return True
    # 静态资源与门户：未登录也要能打开登录页
    if path.startswith("/portal.html") or path.startswith("/assets/"):
        return True
    if path.startswith("/static/"):
        return True
    # 法律条款页：门户页脚与注册页都链到它，要求登录才能看协议等于不让人看协议
    if path.startswith("/legal/"):
        return True
    if path in NEVER_ANONYMOUS:
        return False
    if sec == "strict":
        return False        # 云端：除 PUBLIC 与静态资源，一律要登录
    if path in LOCAL_ONLY:
        return True
    if any(path.startswith(pre) for pre in LOCAL_PREFIXES):
        return True
    # 纯计算接口：本地单机允许匿名
    return any(path.startswith(pre) for pre, _why in CALC_PREFIXES)


def _token(request: Request) -> str | None:
    auth = request.headers.get("authorization") or ""
    if auth.lower().startswith("bearer "):
        return auth.split(None, 1)[1].strip()
    return request.cookies.get("kunai_session")


def _audit(request: Request, user: dict | None, result: str, why: str = "") -> None:
    """记一条鉴权事件。**只记拒绝**，成功的不记——否则日志一天几十万行，
    真出事时翻不出来。"""
    try:
        AUDIT.parent.mkdir(parents=True, exist_ok=True)
        with open(AUDIT, "a", encoding="utf-8") as f:
            f.write(json.dumps({
                "at": round(time.time(), 3),
                "ip": (request.client.host if request.client else ""),
                "method": request.method,
                "path": request.url.path,
                "user": (user or {}).get("id") or 0,
                "result": result,
                "why": why,
            }, ensure_ascii=False) + "\n")
    except OSError:
        pass        # 审计写不进去不能挡住请求


async def guard(request: Request, call_next):
    """FastAPI 中间件入口。由 ``main.create_app`` 通过 ``app.middleware`` 挂载。"""
    sec = mode()
    path = request.url.path

    # 只保护 /api/*；静态资源、门户 HTML 不拦（未登录也要能打开门户）
    if not path.startswith("/api/") or sec == "off":
        return await call_next(request)

    if _is_public(path, sec):
        return await call_next(request)

    # `normal` 模式下读接口放行：本地单机版要能直接浏览数据
    if sec != "strict" and request.method in READ_METHODS:
        return await call_next(request)

    token = _token(request)
    user = accounts.resolve_session(token) if token else None
    if user:
        # 把身份挂到 request.state，供路由内部做更细的判断（避免重复查库）
        request.state.user = user
        return await call_next(request)

    _audit(request, None, "denied", "no_session")
    return JSONResponse(
        {"detail": {"message": "请先登录", "code": "login_required",
                    "advice": "登录后重试；若你是开发者，确认该接口是否应该公开。"}},
        status_code=401,
        headers={"WWW-Authenticate": "Bearer"},
    )
