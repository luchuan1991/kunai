"""账号相关 API：登录 / 注册 / 会话 / 邀请 / 计划申请 / 工单 / 管理员审核。

本地版把「多用户」做全，是为了让明天上云时**前端一行不改**：
数据访问全部经 ``accounts.py``，云端只需把那一个模块的后端换成 Postgres + RLS。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field

from .. import accounts, registration, wechat_login
from ..auth_dep import admin_guard, current_user, public_user

router = APIRouter(prefix="/api/account", tags=["account"])

COOKIE = "kunai_session"


def _set_cookie(resp: Response, token: str, *, secure: bool = False) -> None:
    resp.set_cookie(COOKIE, token, max_age=accounts.SESSION_TTL, httponly=True,
                    samesite="lax", path="/", secure=secure)


# ---------------------------------------------------------------------------
# 一次性登录链接
# ---------------------------------------------------------------------------
# 用途只有一个：**在不能让用户在页面里手动敲密码的场合，把浏览器带进登录态**。
# 典型场景是本机运维——服务刚重启、用户只想要"打开就能进"，而不是再输一遍口令。
#
# 设计约束（都不满足就别加这个口子）：
#   * 票据由命令行生成（``python launch_server.py --login``），不是接口签发，
#     所以拿不到它的人无法凭空换出会话；
#   * 单次有效，用过立刻从文件里删掉；
#   * 默认 300 秒过期，过期即失效；
#   * 票据本身不是会话 token，泄露一个票据只能登录一次。
# 这不是通用 SSO，别拿它当"免密入口"长期挂在外网。
_SSO_TTL = 300


def _sso_path():
    from ..config import VAR_DIR
    return VAR_DIR / "sso_tickets.json"


def _sso_load() -> dict:
    import json
    p = _sso_path()
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8")) or {}
    except (OSError, ValueError):
        return {}


def _sso_save(d: dict) -> None:
    import json
    p = _sso_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d), encoding="utf-8")


@router.get("/sso", include_in_schema=False)
def sso_login(code: str, next: str = "/", resp: Response = None, request: Request = None):
    """用一次性票据登录。GET /api/account/sso?code=xxx&next=/portal.html"""
    import time

    d = _sso_load()
    rec = d.pop(code, None)
    expired = {k: v for k, v in d.items() if float(v.get("exp", 0)) > time.time()}
    _sso_save(expired)          # 顺手清掉过期的，不留垃圾
    if not rec or float(rec.get("exp", 0)) <= time.time():
        raise HTTPException(status_code=400, detail="登录票据无效或已过期")
    uid = int(rec.get("uid") or 0)
    user = accounts.get_user(uid)
    if not user:
        raise HTTPException(status_code=400, detail="账号不存在")
    if user.get("status") != "active":
        raise HTTPException(status_code=403, detail="账号已停用")
    # next 只允许站内相对路径，防止被当成开放重定向跳去外部
    dest = next if next.startswith("/") and not next.startswith("//") else "/"
    out = RedirectResponse(dest, status_code=302)
    ip = (request.client.host if request and request.client else "")
    ua = request.headers.get("user-agent", "") if request else ""
    _set_cookie(out, accounts.issue_session(uid, "sso", ip, ua))
    return out


class RegisterReq(BaseModel):
    code: str = Field("", max_length=12)
    accepted: bool = False
    phone: str = ""
    email: str = ""
    password: str = Field(max_length=256)
    nickname: str = Field("", max_length=40)
    invite: str = Field("", max_length=64)


class LoginReq(BaseModel):
    phone: str = ""          # 手机号或邮箱，二者填一
    email: str = ""
    password: str
    device: str = ""


class PasswordReq(BaseModel):
    old: str
    new: str


class NicknameReq(BaseModel):
    nickname: str = Field(min_length=1, max_length=40)


class PhoneReq(BaseModel):
    phone: str = Field(min_length=5, max_length=24)
    password: str = Field(min_length=1, max_length=200)


class EmailReq(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(min_length=1, max_length=200)


@router.post("/profile/nickname")
def change_nickname(req: NicknameReq, user: dict = Depends(current_user)):
    """修改昵称。"""
    if not user.get("id"):
        raise HTTPException(status_code=401, detail="请先登录")
    try:
        u = accounts.update_nickname(int(user["id"]), req.nickname)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "user": u}


@router.post("/profile/phone")
def change_phone(req: PhoneReq, user: dict = Depends(current_user)):
    """更换手机号：原账号与全部权益延续，需验证当前密码。"""
    if not user.get("id"):
        raise HTTPException(status_code=401, detail="请先登录")
    try:
        u = accounts.update_phone(int(user["id"]), req.phone, req.password)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "user": u}


@router.post("/profile/email")
def bind_email(req: EmailReq, user: dict = Depends(current_user)):
    """绑定或更换邮箱，需验证当前密码。"""
    if not user.get("id"):
        raise HTTPException(status_code=401, detail="请先登录")
    try:
        u = accounts.update_email(int(user["id"]), req.email, req.password)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "user": u}


class InviteReq(BaseModel):
    source_tag: str = ""


class ApplyReq(BaseModel):
    kind: str = Field(description="pilot=领航者计划, academic=学术计划")
    form: dict = Field(default_factory=dict)


class TicketReq(BaseModel):
    title: str
    body: str = ""


class ReviewReq(BaseModel):
    decision: str
    comment: str = ""
    grant: int = 0


@router.get("/signup-policy")
def signup_policy(request: Request):
    """密码注册策略与微信网站应用授权分别配置。"""
    plans = [{k: p.get(k) for k in ("code", "name", "tagline", "compute_monthly",
                                    "gpu_hours", "model_calls", "parallel")}
             for p in accounts.PLANS]
    return {"ok": True, **registration.policy(_network(request)), "plans": plans,
            "wechat_signup": bool(wechat_login.website(str(request.base_url).rstrip("/"))),
            "free_tier": {k: accounts.FREE_TIER.get(k)
                          for k in ("code", "name", "compute_monthly", "gpu_hours")}}


def _wx_redirect(location: str) -> RedirectResponse:
    return RedirectResponse(location, status_code=303,
                            headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})


@router.post("/wechat/start")
def wechat_start(request: Request, bind: bool = False):
    site = wechat_login.website(str(request.base_url).rstrip("/"))
    if not site:
        return _wx_redirect("/portal.html?wechat_error=unavailable#login")
    if request.headers.get("origin") != site.origin:
        raise HTTPException(status_code=403, detail="请从本站发起微信授权")
    token = request.cookies.get(COOKIE, "")
    current = accounts.resolve_session(token)
    if bind and not current:
        return _wx_redirect("/portal.html?wechat_error=expired#login")
    if not bind and current:
        return _wx_redirect("/")
    url, nonce = wechat_login.start(site, token if bind else "")
    out = _wx_redirect(url)
    out.set_cookie(wechat_login.COOKIE, nonce, max_age=wechat_login.STATE_TTL,
                   secure=True, httponly=True, samesite="lax", path="/")
    return out


@router.get("/wechat/callback", include_in_schema=False)
def wechat_callback(request: Request, state: str = "", code: str = ""):
    site = wechat_login.website(str(request.base_url).rstrip("/"))
    if not site:
        return _wx_redirect("/portal.html?wechat_error=unavailable#login")
    nonce = request.cookies.get(wechat_login.COOKIE, "")
    try:
        bind_session = wechat_login.consume(site, state, nonce)
    except wechat_login.LoginError:
        return _wx_redirect("/portal.html?wechat_error=expired#login")
    try:
        current = request.cookies.get(COOKIE, "")
        if bind_session and accounts._token_hash(current) != bind_session:
            raise wechat_login.LoginError("expired")
        if not bind_session and accounts.resolve_session(current):
            return _wx_redirect("/")
        ident = wechat_login.exchange(site, code)
        ip = request.client.host if request.client else "unknown"
        token = wechat_login.finish(ident, ip, bind_session, request.headers.get("user-agent", ""))
        out = _wx_redirect("/#/my/profile?wechat=bound" if bind_session else "/")
        if token:
            _set_cookie(out, token, secure=True)
    except wechat_login.LoginError as exc:
        if bind_session and accounts.resolve_session(request.cookies.get(COOKIE)):
            out = _wx_redirect(f"/#/my/profile?wechat={exc}")
        else:
            out = _wx_redirect(f"/portal.html?wechat_error={exc}#login")
    out.delete_cookie(wechat_login.COOKIE, secure=True, httponly=True, path="/")
    return out


def _network(request: Request) -> str:
    return request.client.host if request.client else "unknown"


class MailRequest(BaseModel):
    email: str = Field(max_length=254)
    challenge: str = Field(max_length=64)
    answer: str = Field(max_length=12)
    purpose: str = Field(pattern="^(register|reset)$")
    invite: str = Field("", max_length=64)


class SmsRequest(BaseModel):
    phone: str = Field(max_length=24)
    challenge: str = Field(max_length=64)
    answer: str = Field(max_length=12)
    purpose: str = Field(pattern="^(register|reset)$")
    invite: str = Field("", max_length=64)


@router.get("/captcha")
def captcha(request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return registration.captcha(_network(request))


@router.post("/email-code")
def send_code(req: MailRequest, request: Request):
    registration.send(_network(request), **req.model_dump())
    return {"ok": True}


@router.post("/sms-code")
def send_sms_code(req: SmsRequest, request: Request):
    registration.send_phone(_network(request), **req.model_dump())
    return {"ok": True}


@router.post("/register")
def register(req: RegisterReq, resp: Response, request: Request):
    network = _network(request)
    policy = registration.policy(network)
    if req.phone and req.email:
        raise HTTPException(400, "请只选择一种注册方式")
    if req.phone:
        if not policy["phone_signup"]:
            raise HTTPException(403, "当前未开放手机号注册，请联系管理员")
    elif not policy["allow_self_signup"]:
        raise HTTPException(403, "当前未开放自助注册，请联系管理员")
    if not req.accepted:
        raise HTTPException(400, "请先阅读并同意用户协议与隐私政策")
    complete = registration.complete_phone if req.phone else registration.complete
    result = complete(network, req.phone or req.email, req.code, req.password, "register",
                      req.invite, req.nickname, request.headers.get("user-agent", ""))
    _set_cookie(resp, result["token"], secure=request.url.scheme == "https")
    return result


@router.post("/reset-password")
def reset_by_email(req: RegisterReq, request: Request):
    network = _network(request)
    if req.phone and not req.email:
        if not registration.policy(network)["phone_reset"]:
            raise HTTPException(403, "手机号找回密码暂未开放")
        return registration.complete_phone(network, req.phone, req.code, req.password, "reset")
    if req.phone and req.email:
        raise HTTPException(400, "请只选择一种找回方式")
    return registration.complete(network, req.email, req.code, req.password, "reset")


@router.post("/login")
def login(req: LoginReq, resp: Response, request: Request):
    # 一个输入框两种身份：含 @ 按邮箱查，否则按手机号查。
    # 这样前端不必让用户先选"用手机还是邮箱登录"——那一步纯属多余。
    ident = (req.email or req.phone or "").strip()
    if "@" in ident:
        user = accounts.find_by_identity("email", ident)
    else:
        user = accounts.find_by_phone(ident) or accounts.find_by_identity("phone", ident)
    if not user:
        raise HTTPException(status_code=400, detail="账号或密码不正确")
    from .. import accounts as A

    with A._conn() as conn:  # noqa: SLF001 —— 同模块内的窄接口，避免再开一个查询函数
        row = conn.execute("SELECT password_hash, salt, status FROM users WHERE id=?",
                           (user["id"],)).fetchone()
    if not row or not A.verify_password(req.password, row["salt"], row["password_hash"]):
        raise HTTPException(status_code=400, detail="账号或密码不正确")
    if row["status"] != "active":
        raise HTTPException(status_code=403, detail="账号已停用，请联系管理员")
    token = accounts.issue_session(user["id"], req.device or "web", _network(request),
                                   request.headers.get("user-agent", ""))
    _set_cookie(resp, token, secure=request.url.scheme == "https")
    return {"ok": True, "token": token, "user": accounts.get_user(user["id"])}


def _request_token(request: Request | None) -> str:
    """当前请求携带的会话 token（与鉴权中间件同一口径：Bearer 优先，其次 cookie）。"""
    if request is None:
        return ""
    auth = request.headers.get("authorization") or ""
    if auth.lower().startswith("bearer "):
        return auth.split(None, 1)[1].strip()
    return request.cookies.get(COOKIE, "")


@router.get("/sessions")
def my_sessions(request: Request, user: dict = Depends(current_user)):
    """当前账号的登录设备（最多 3 台）：IP、设备类型、登录/最近活跃时间。"""
    uid = int(user.get("id") or 0)
    if not uid:
        raise HTTPException(status_code=401, detail="请先登录")
    cur = accounts.session_id(_request_token(request))
    rows = accounts.list_sessions(uid)
    for r in rows:
        r["current"] = bool(cur and r["id"] == cur)
    return {"ok": True, "sessions": rows, "max": accounts.MAX_SESSIONS}


@router.post("/sessions/{sid}/revoke")
def revoke_device(sid: str, user: dict = Depends(current_user)):
    """让指定设备下线（强制退出）。只能操作自己账号的设备。"""
    uid = int(user.get("id") or 0)
    if not uid:
        raise HTTPException(status_code=401, detail="请先登录")
    if not accounts.revoke_session_by_id(uid, sid):
        raise HTTPException(status_code=404, detail="没有这个登录设备")
    return {"ok": True}


@router.post("/logout")
def logout(request: Request, resp: Response, token: str = "", user: dict = Depends(current_user)):
    accounts.revoke_session(token or request.cookies.get(COOKIE))
    resp.delete_cookie(COOKIE, path="/")
    resp.delete_cookie(wechat_login.COOKIE, secure=True, httponly=True, path="/")
    return {"ok": True}


@router.post("/logout-all")
def logout_all(resp: Response, user: dict = Depends(current_user)):
    if not user["id"]:
        raise HTTPException(status_code=401, detail="请先登录")
    n = accounts.revoke_all(user["id"])
    resp.delete_cookie(COOKIE, path="/")
    return {"ok": True, "revoked": n}


@router.get("/me")
def me(request: Request, user: dict = Depends(public_user)):
    """登录态查询：**未登录也必须 200**，否则门户拿不到方案卡（见 auth_dep.public_user）。"""
    logged = bool(user.get("id"))
    plan = accounts.plan_by_code(user.get("plan") or "free") or accounts.FREE_TIER
    if logged:
        from .. import avatars
        with accounts._conn() as conn:
            linked = conn.execute("SELECT 1 FROM identities WHERE provider='wechat' AND user_id=?",
                                  (user["id"],)).fetchone()
        user = {**user, "avatar": avatars.url(int(user["id"])),
                "wechat_bound": bool(linked),
                "wechat_available": bool(wechat_login.website(str(request.base_url).rstrip("/")))}
    return {"ok": True, "logged_in": logged, "user": user, "plan": plan,
            "plans": accounts.PLANS,
            "ledger": accounts.ledger(user["id"], 20) if logged else [],
            "invites": accounts.list_invites(user["id"]) if logged else [],
            "applications": (accounts.list_applications() if user.get("is_admin")
                             else []) if logged else []}


@router.post("/password")
def change_password(req: PasswordReq, user: dict = Depends(current_user)):
    if not user["id"]:
        raise HTTPException(status_code=401, detail="请先登录")
    from .. import accounts as A

    with A._conn() as conn:  # noqa: SLF001
        row = conn.execute("SELECT password_hash, salt FROM users WHERE id=?",
                           (user["id"],)).fetchone()
    if not row or not A.verify_password(req.old, row["salt"], row["password_hash"]):
        raise HTTPException(status_code=400, detail="原密码不正确")
    if len(req.new or "") < 6:
        raise HTTPException(status_code=400, detail="新密码至少 6 位")
    salt, pw = A.hash_password(req.new)
    with A._conn() as conn:  # noqa: SLF001
        conn.execute("UPDATE users SET password_hash=?, salt=? WHERE id=?",
                     (pw, salt, user["id"]))
        conn.commit()
    return {"ok": True}


@router.post("/invite")
def create_invite(req: InviteReq, user: dict = Depends(current_user)):
    if not user["id"]:
        raise HTTPException(status_code=401, detail="请先登录")
    inv = accounts.create_invite(user["id"], req.source_tag)
    inv["link"] = f"/portal.html?invite={inv['code']}"
    return {"ok": True, "invite": inv}


@router.post("/apply")
def apply_plan(req: ApplyReq, user: dict = Depends(current_user)):
    """学术计划 / 领航者计划申请——**已下线**。

    门户不再展示该入口，这里同时关掉后端，避免有人直接打接口提交申请，
    让后台堆着一批前台根本没法查看的单子。

    需要恢复时把下面两行注释去掉即可（``accounts.submit_application`` 与
    数据表都还在，老数据不受影响）。
    """
    raise HTTPException(status_code=410,
                        detail="学术计划申请已关闭，如需账号请联系管理员开通。")
    # if not user["id"]:
    #     raise HTTPException(status_code=401, detail="请先登录")
    # try:
    #     return {"ok": True, "application": accounts.submit_application(
    #         user["id"], req.kind, req.form)}
    # except ValueError as exc:
    #     raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/ticket")
def new_ticket(req: TicketReq, user: dict = Depends(current_user)):
    if not user["id"]:
        raise HTTPException(status_code=401, detail="请先登录")
    return {"ok": True, "ticket": accounts.create_ticket(user["id"], req.title, req.body)}


@router.get("/tickets")
def my_tickets(user: dict = Depends(current_user)):
    if not user["id"]:
        raise HTTPException(status_code=401, detail="请先登录")
    return {"ok": True, "tickets": accounts.list_tickets(user["id"])}


# ---------------------------------------------------------------------------
# 管理员
# ---------------------------------------------------------------------------
admin = APIRouter(prefix="/api/admin", tags=["admin"])


@admin.get("/users")
def admin_users(user: dict = Depends(admin_guard)):
    return {"ok": True, "users": accounts.list_users()}


@admin.post("/users/{user_id}/role")
def admin_set_role(user_id: int, role: str, user: dict = Depends(admin_guard)):
    if role not in ("user", "admin", "disabled"):
        raise HTTPException(status_code=400, detail="role 只能是 user / admin / disabled")
    return {"ok": True, "user": accounts.set_role(user_id, role)}


@admin.get("/applications")
def admin_applications(status: str | None = None, user: dict = Depends(admin_guard)):
    return {"ok": True, "applications": accounts.list_applications(status)}


@admin.post("/applications/{app_id}/review")
def admin_review(app_id: int, req: ReviewReq, user: dict = Depends(admin_guard)):
    try:
        return {"ok": True, "result": accounts.review_application(
            app_id, req.decision, user["id"], req.comment, req.grant)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@admin.post("/users/{user_id}/compute")
def admin_grant(user_id: int, amount: int, note: str = "管理员发放",
                user: dict = Depends(admin_guard)):
    bal = accounts.add_compute(user_id, amount, "grant", note, f"admin:{user['id']}")
    return {"ok": True, "compute": bal}


class ResetPwdReq(BaseModel):
    password: str = ""
    generate: bool = False       # 为真时由服务端生成强口令并回传明文一次


@admin.post("/users/{user_id}/password")
def admin_reset_password(user_id: int, req: ResetPwdReq,
                         user: dict = Depends(admin_guard)):
    """管理员重置用户密码。

    为什么要 ``generate`` 这个开关：给别人开账号时，管理员往往不想自己想密码。
    服务端生成 12 位随机串、**在本次响应里回传一次明文**，管理员复制给对方即可。
    库里只存 PBKDF2 哈希，明文不落盘、也不写日志——下次想再看只能再重置。
    """
    if req.generate or not (req.password or "").strip():
        # 去掉容易看错的 0/O/1/l/I，手工抄写不出错
        alphabet = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKMNPQRSTUVWXYZ23456789"
        import secrets as _secrets
        pwd = "".join(_secrets.choice(alphabet) for _ in range(12))
    else:
        pwd = req.password.strip()
    try:
        rec = accounts.reset_password(user_id, pwd)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "user": rec, "password": pwd,
            "last_login": accounts.last_login_hint(user_id),
            "note": "该账号的已有登录会话已全部失效，需用新密码重新登录。"}


class SignupSettings(BaseModel):
    config: registration.Settings
    password: str = Field("", max_length=512)
    sms_password: str = Field("", max_length=512)


class TestMail(BaseModel):
    email: str = Field(max_length=254)


class TestSms(BaseModel):
    phone: str = Field(max_length=24)


@admin.get("/signup")
def registration_stats(user: dict = Depends(admin_guard)):
    return registration.dashboard()


@admin.post("/signup")
def save_registration(req: SignupSettings, user: dict = Depends(admin_guard)):
    registration.save(req.config, req.password, user["id"], req.sms_password)
    return {"ok": True}


@admin.post("/signup/test")
def test_mail(req: TestMail, request: Request, user: dict = Depends(admin_guard)):
    registration.send(_network(request), req.email, "test")
    return {"ok": True}


@admin.post("/signup/test-sms")
def test_sms(req: TestSms, request: Request, user: dict = Depends(admin_guard)):
    registration.send_phone(_network(request), req.phone, "test")
    return {"ok": True}
