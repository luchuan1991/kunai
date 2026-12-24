"""邮箱注册策略、验证码及发信配额。所有进程共用账号库的写事务。"""
from __future__ import annotations

import base64
import hashlib
import hmac
import io
import json
import re
import secrets
import smtplib
import ssl
import time
from contextlib import closing
from datetime import datetime, timezone
from email.message import EmailMessage
from typing import Literal
from urllib.parse import quote

import requests
from fastapi import HTTPException
from PIL import Image, ImageDraw, ImageFont
from pydantic import BaseModel, Field

from . import accounts, rewards, secretbox, signup_guard

SCHEMA = """
CREATE TABLE IF NOT EXISTS signup_settings (
    id INTEGER PRIMARY KEY CHECK (id=1), config TEXT NOT NULL, credential TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sms_credentials (
    id INTEGER PRIMARY KEY CHECK (id=1), credential TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS signup_challenges (
    id TEXT PRIMARY KEY, digest TEXT NOT NULL, network TEXT NOT NULL, expires REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS challenge_expiry ON signup_challenges(expires);
CREATE TABLE IF NOT EXISTS signup_codes (
    ident TEXT NOT NULL, purpose TEXT NOT NULL, digest TEXT NOT NULL,
    expires REAL NOT NULL, attempts INTEGER NOT NULL, delivery TEXT NOT NULL,
    PRIMARY KEY(ident,purpose)
);
CREATE TABLE IF NOT EXISTS signup_events (
    at REAL NOT NULL, kind TEXT NOT NULL, network TEXT NOT NULL,
    ident TEXT NOT NULL, detail TEXT NOT NULL, uid INTEGER, cost REAL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS signup_event_time ON signup_events(at);
CREATE INDEX IF NOT EXISTS signup_event_mail ON signup_events(ident,at);
CREATE INDEX IF NOT EXISTS signup_event_ip ON signup_events(network,at);
CREATE TABLE IF NOT EXISTS signup_trials (
    user_id INTEGER PRIMARY KEY, remaining INTEGER NOT NULL, expires REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS referral_rewards (
    invitee INTEGER PRIMARY KEY, inviter INTEGER NOT NULL, order_no TEXT UNIQUE
);
CREATE TABLE IF NOT EXISTS trial_calls (usage_id INTEGER PRIMARY KEY);
"""

SMTP_HOSTS = ("smtpdm.aliyun.com", "smtp.qcloudmail.com", "smtp.qq.com", "smtp.163.com")
BLOCKED = "mailinator.com guerrillamail.com yopmail.com temp-mail.org 10minutemail.com maildrop.cc"
ALIYUN_SMS_ENDPOINT = "https://dysmsapi.aliyuncs.com/"
_SMS_ERRORS = (OSError, ValueError, requests.RequestException)


class Settings(BaseModel):
    mode: Literal["closed", "invite", "open"] = "closed"
    transport: Literal["local", "smtp"] = "local"
    host: Literal["smtpdm.aliyun.com", "smtp.qcloudmail.com", "smtp.qq.com", "smtp.163.com"] = SMTP_HOSTS[0]
    sender: str = Field("", max_length=254)
    blocked: str = Field(BLOCKED, max_length=4000)
    per_hour: int = Field(3, ge=1, le=1000)
    per_day: int = Field(6, ge=1, le=5000)
    daily_mail: int = Field(1000, ge=0, le=100000)
    unit_price: float = Field(0.002, ge=0, le=1, allow_inf_nan=False)
    credit: int = Field(300, ge=0, le=100000)
    daily_yuan: float = Field(20, ge=0, le=100000, allow_inf_nan=False)
    model_calls: int = Field(3, ge=0, le=100)
    # 手机号注册走短信验证码：local 仅本机测试（写入 test-sms 目录），aliyun 调阿里云短信服务
    sms_transport: Literal["local", "aliyun"] = "local"
    # 手机号注册总开关。默认关闭：功能代码保留，但门户不显示、接口不接受手机号注册/找回
    sms_signup: bool = False
    sms_sign_name: str = Field("", max_length=64)
    sms_template_code: str = Field("", max_length=64)
    sms_access_key_id: str = Field("", max_length=128)
    daily_sms: int = Field(500, ge=0, le=100000)
    sms_unit_price: float = Field(0.045, ge=0, le=10, allow_inf_nan=False)


def settings(conn) -> Settings:
    row = conn.execute("SELECT config FROM signup_settings").fetchone()
    if row:
        return Settings.model_validate_json(row[0])
    mode = "closed" if signup_guard.ADMIN_ONLY_SIGNUP else ("open" if signup_guard.OPEN_SIGNUP else "invite")
    return Settings(mode=mode, per_hour=min(1000, signup_guard.MAX_SIGNUP_PER_IP_HOUR),
                    per_day=min(5000, signup_guard.MAX_SIGNUP_PER_IP_DAY), credit=accounts.SIGNUP_CREDIT)


def day_start(now: float) -> float:
    return datetime.fromtimestamp(now, rewards.TZ_CN).replace(
        hour=0, minute=0, second=0, microsecond=0).timestamp()


def _digest(text: str) -> str:
    return hmac.new(accounts._phone_salt(), text.encode(), hashlib.sha256).hexdigest()


def _event(conn, kind, network, ident="", detail="", uid=None, cost=0):
    conn.execute("INSERT INTO signup_events VALUES(?,?,?,?,?,?,?)",
                 (time.time(), kind, network, ident, detail, uid, cost))


def reject(conn, reason, network, ident="", status=400):
    _event(conn, "拒绝", network, ident, reason)
    conn.commit()  # 保留失败次数和一次性挑战的消费记录
    raise HTTPException(status, reason)


def _count(conn, network, kind, since):
    return conn.execute("SELECT COUNT(*) FROM signup_events WHERE network=? AND kind=? AND at>=?",
                        (network, kind, since)).fetchone()[0]


def check_limit(conn, cfg, network, now):
    if (_count(conn, network, "注册", now - 3600) >= cfg.per_hour
            or _count(conn, network, "注册", now - 86400) >= cfg.per_day):
        reject(conn, "当前网络注册次数已达上限，请稍后重试或联系管理员", network, status=429)


def policy(network):
    with closing(accounts._conn()) as conn:
        cfg = settings(conn)
    local = cfg.transport == "local"
    ready = not local or network in ("127.0.0.1", "::1")
    sms_local = cfg.sms_transport == "local"
    sms_ready = not sms_local or network in ("127.0.0.1", "::1")
    return dict(open_signup=ready and cfg.mode == "open", admin_only=cfg.mode == "closed",
                allow_self_signup=ready and cfg.mode != "closed", invite_required=cfg.mode == "invite",
                phone_signup=sms_ready and cfg.sms_signup and cfg.mode != "closed",
                phone_reset=sms_ready and cfg.sms_signup,
                per_ip_hour=cfg.per_hour, per_ip_day=cfg.per_day, local_mail=local,
                local_sms=sms_local, email_reset=ready, signup_credit=cfg.credit)


def validate_email(email):
    email = accounts.normalize_email(email)
    local = email.partition("@")[0]
    if (len(email) > 254 or local.startswith(".") or local.endswith(".") or ".." in local
            or not re.fullmatch(r"[a-z0-9._%+'-]{1,64}@(?:[a-z0-9][a-z0-9-]{0,62}(?<!-)\.)+[a-z]{2,63}", email)):
        raise HTTPException(400, "请输入有效邮箱")
    return email


def validate_phone(phone):
    normalized = accounts.normalize_phone(phone)
    if not re.fullmatch(r"\+861[3-9]\d{9}", normalized):
        raise HTTPException(400, "请输入有效的 11 位中国大陆手机号")
    return normalized


def check_address(conn, cfg, network, email, purpose):
    domain = email.split("@")[1]
    if cfg.transport == "local":
        if network not in ("127.0.0.1", "::1") or domain != "example.test":
            reject(conn, "本机测试请使用 @example.test 邮箱", network)
    elif domain.endswith(".test"):
        reject(conn, "请填写可收信的真实邮箱", network)
    if purpose == "register":
        if cfg.mode == "closed":
            reject(conn, "自助注册已关闭", network, status=403)
        if any(domain == d or domain.endswith("." + d) for d in cfg.blocked.split()):
            reject(conn, "请使用常用邮箱或机构邮箱", network)
        check_limit(conn, cfg, network, time.time())


def check_phone_address(conn, cfg, network, phone, purpose):
    if purpose in ("register", "reset") and not cfg.sms_signup:
        reject(conn, "手机号注册暂未开放，请使用邮箱", network, status=403)
    if cfg.sms_transport == "local":
        if network not in ("127.0.0.1", "::1"):
            reject(conn, "短信服务尚未配置，请联系管理员", network)
    elif not (cfg.sms_sign_name.strip() and cfg.sms_template_code.strip()
              and cfg.sms_access_key_id.strip()):
        reject(conn, "短信服务尚未配置，请联系管理员", network)
    if purpose == "register":
        if cfg.mode == "closed":
            reject(conn, "自助注册已关闭", network, status=403)
        check_limit(conn, cfg, network, time.time())


def captcha(network):
    now = time.time()
    challenge = secrets.token_hex(16)
    answer = "".join(secrets.choice("23456789ABCDEFGHJKLMNPQRSTUVWXYZ") for _ in range(5))
    with closing(accounts._conn()) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("DELETE FROM signup_challenges WHERE expires<=?", (now,))
        conn.execute("DELETE FROM signup_codes WHERE expires<=?", (now,))
        conn.execute("DELETE FROM signup_events WHERE at<?", (now - 30 * 86400,))
        if _count(conn, network, "图形", now - 60) >= 30:
            raise HTTPException(429, "刷新过于频繁，请稍后再试")
        conn.execute("INSERT INTO signup_challenges VALUES(?,?,?,?)",
                     (challenge, _digest(challenge + answer), network, now + 180))
        _event(conn, "图形", network)
    image = Image.new("RGB", (260, 80), "#eaf5fa")
    draw = ImageDraw.Draw(image)
    for _ in range(9):
        draw.line([(secrets.randbelow(260), secrets.randbelow(80)) for _ in range(3)],
                  fill="#aacdda", width=2)
    font = ImageFont.load_default(size=47)
    for i, char in enumerate(answer):
        draw.text((10 + i * 49, 6 + secrets.randbelow(14)), char, font=font,
                  fill=secrets.choice(("#12406a", "#066556", "#46488e")))
    stream = io.BytesIO()
    image.save(stream, "PNG")
    return {"challenge": challenge, "image": "data:image/png;base64," +
            base64.b64encode(stream.getvalue()).decode()}


def _secret():
    return secretbox.load_key(accounts.ACCOUNTS_DIR / "smtp.key")


def _sms_secret():
    return secretbox.load_key(accounts.ACCOUNTS_DIR / "sms.key")


def save(cfg: Settings, password: str, admin_id: int, sms_password: str = ""):
    cfg.blocked = " ".join(sorted(set(re.split(r"[,，\s]+", cfg.blocked.lower().strip()))))
    if any(not re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}", d) for d in cfg.blocked.split()):
        raise HTTPException(400, "黑名单每行填写一个域名")
    if cfg.per_day < cfg.per_hour:
        raise HTTPException(400, "每日注册上限应大于或等于每小时上限")
    if cfg.sender or cfg.transport == "smtp":
        cfg.sender = validate_email(cfg.sender)
    if cfg.sms_transport == "aliyun" and not (
            cfg.sms_sign_name.strip() and cfg.sms_template_code.strip()
            and cfg.sms_access_key_id.strip()):
        raise HTTPException(400, "请填写短信签名、模板编号和 AccessKey ID")
    with closing(accounts._conn()) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        old = settings(conn)
        row = conn.execute("SELECT credential FROM signup_settings").fetchone()
        same = (old.host, old.sender) == (cfg.host, cfg.sender)
        credential = row[0] if row and same else ""
        if password:
            credential = secretbox.encrypt(_secret(), 0, password)
        if cfg.transport == "smtp" and not credential:
            raise HTTPException(400, "请填写发信账号的 SMTP 密码")
        sms_row = conn.execute("SELECT credential FROM sms_credentials").fetchone()
        sms_same = (old.sms_transport, old.sms_access_key_id) == (cfg.sms_transport, cfg.sms_access_key_id)
        sms_credential = sms_row[0] if sms_row and sms_same else ""
        if sms_password:
            sms_credential = secretbox.encrypt(_sms_secret(), 0, sms_password)
        if cfg.sms_transport == "aliyun" and not sms_credential:
            raise HTTPException(400, "请填写短信 AccessKey Secret")
        if (not same or not sms_same or old.transport != cfg.transport
                or old.mode != cfg.mode):
            conn.execute("DELETE FROM signup_codes")
        conn.execute("INSERT OR REPLACE INTO signup_settings VALUES(1,?,?)",
                     (cfg.model_dump_json(), credential))
        conn.execute("INSERT OR REPLACE INTO sms_credentials VALUES(1,?)", (sms_credential,))
        _event(conn, "设置", "", detail=f"{cfg.mode} / {cfg.transport} / {cfg.sms_transport}", uid=admin_id)


def _deliver(cfg, credential, email, text):
    if cfg.transport == "local":
        folder = accounts.ACCOUNTS_DIR / "test-mail"
        folder.mkdir(exist_ok=True, mode=0o700)
        for path in folder.glob("*.txt"):
            try:
                if path.stat().st_mtime < time.time() - 300:
                    path.unlink(missing_ok=True)
            except FileNotFoundError:
                continue
        path = folder / f"{time.time_ns()}.txt"
        with path.open("x", encoding="utf-8") as f:
            f.write(f"Kunai 本地测试邮件\n收件人 {email}\n{text}\n")
        return
    message = EmailMessage()
    message["Subject"] = "Kunai 邮箱验证"
    message["From"] = cfg.sender
    message["To"] = email
    message.set_content(text)
    with smtplib.SMTP_SSL(cfg.host, 465, timeout=10, context=ssl.create_default_context()) as smtp:
        smtp.login(cfg.sender, secretbox.decrypt(_secret(), 0, credential))
        smtp.send_message(message)


def _percent(text) -> str:
    return quote(str(text), safe="-_.~")


def _aliyun_signature(params: dict, secret: str) -> str:
    """阿里云短信 RPC 签名（HMAC-SHA1，POST）。"""
    canonical = "&".join(f"{_percent(k)}={_percent(params[k])}" for k in sorted(params))
    to_sign = "POST&" + _percent("/") + "&" + _percent(canonical)
    digest = hmac.new((secret + "&").encode("utf-8"), to_sign.encode("utf-8"), hashlib.sha1).digest()
    return base64.b64encode(digest).decode()


def _aliyun_sms(cfg, credential, phone, code):
    """调用阿里云短信 SendSms。模板须含变量 ${code}。"""
    params = {
        "AccessKeyId": cfg.sms_access_key_id,
        "Action": "SendSms",
        "Format": "JSON",
        "PhoneNumbers": phone.removeprefix("+86"),
        "RegionId": "cn-hangzhou",
        "SignName": cfg.sms_sign_name,
        "SignatureMethod": "HMAC-SHA1",
        "SignatureNonce": secrets.token_hex(16),
        "SignatureVersion": "1.0",
        "TemplateCode": cfg.sms_template_code,
        "TemplateParam": json.dumps({"code": code}, separators=(",", ":")),
        "Timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "Version": "2017-05-25",
    }
    params["Signature"] = _aliyun_signature(
        params, secretbox.decrypt(_sms_secret(), 0, credential))
    response = requests.post(ALIYUN_SMS_ENDPOINT, data=params, timeout=(4, 8))
    if response.status_code != 200:
        raise ValueError("短信服务返回异常状态")
    data = response.json() if response.content else None
    if not isinstance(data, dict) or data.get("Code") != "OK":
        raise ValueError("短信服务拒绝发送")


def _deliver_sms(cfg, credential, phone, text, code):
    if cfg.sms_transport == "local":
        folder = accounts.ACCOUNTS_DIR / "test-sms"
        folder.mkdir(exist_ok=True, mode=0o700)
        for path in folder.glob("*.txt"):
            try:
                if path.stat().st_mtime < time.time() - 300:
                    path.unlink(missing_ok=True)
            except FileNotFoundError:
                continue
        path = folder / f"{time.time_ns()}.txt"
        with path.open("x", encoding="utf-8") as f:
            f.write(f"Kunai 本地测试短信\n收件人 {phone}\n{text}\n")
        return
    _aliyun_sms(cfg, credential, phone, code)


def _consume_challenge(conn, network, challenge, answer, now, ident=""):
    row = conn.execute("DELETE FROM signup_challenges WHERE id=? AND network=? RETURNING *",
                       (challenge, network)).fetchone()
    if not row or row["expires"] <= now or not hmac.compare_digest(
            row["digest"], _digest(challenge + answer.strip().upper())):
        reject(conn, "图形验证码错误或已过期，请重新输入", network, ident)


def send(network, email, purpose, challenge="", answer="", invite=""):
    email = validate_email(email)
    ident = accounts.email_hash(email)
    now = time.time()
    day = day_start(now)
    code = f"{secrets.randbelow(1000000):06}"
    delivery = secrets.token_hex(16)
    with closing(accounts._conn()) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        cfg = settings(conn)
        if purpose != "test":
            _consume_challenge(conn, network, challenge, answer, now, ident)
        check_address(conn, cfg, network, email, purpose)
        if purpose == "register" and (invite.strip() or cfg.mode == "invite") and not valid_invite(conn, invite):
            reject(conn, "请填写有效邀请码", network, ident)
        counts = conn.execute(
            "SELECT COUNT(*), MAX(at) FROM signup_events WHERE kind='请求' AND ident=? AND at>=?",
            (ident, now - 86400)).fetchone()
        if counts[0] >= 5 or (counts[1] and now - counts[1] < 60):
            reject(conn, "同一邮箱间隔 60 秒，24 小时最多 5 次", network, ident, 429)
        if _count(conn, network, "请求", now - 3600) >= max(20, cfg.per_hour * 3):
            reject(conn, "当前网络发送过于频繁", network, ident, 429)
        total = conn.execute("SELECT COUNT(*) FROM signup_events WHERE kind='请求' AND at>=?",
                             (day,)).fetchone()[0]
        if total >= cfg.daily_mail:
            reject(conn, "今日发信额度已用完，请明天再试", network, ident, 429)
        _event(conn, "请求", network, ident)
        existing = conn.execute(
            "SELECT u.status,u.role,t.user_id FROM identities i JOIN users u ON u.id=i.user_id "
            "LEFT JOIN signup_trials t ON t.user_id=u.id WHERE i.provider='email' AND i.ident=?",
            (ident,)).fetchone()
        if purpose == "reset" and (not existing or existing["status"] != "active" or
                (cfg.transport == "local" and (not existing["user_id"] or existing["role"] == "admin"))):
            return
        if purpose == "register" and existing:
            return
        credential = conn.execute("SELECT credential FROM signup_settings").fetchone()
        if purpose != "test":
            conn.execute("INSERT OR REPLACE INTO signup_codes VALUES(?,?,?,?,0,?)",
                         (ident, purpose, _digest(delivery + code), now + 300, delivery))
    label = "注册账号" if purpose == "register" else "重设密码"
    message = ("Kunai 发信测试成功。" if purpose == "test" else
               f"你正在{label}，验证码为 {code}，5 分钟内有效。请勿向他人提供验证码。")
    try:
        _deliver(cfg, credential[0] if credential else "", email, message)
    except (OSError, ValueError, smtplib.SMTPException):
        with closing(accounts._conn()) as conn, conn:
            conn.execute("DELETE FROM signup_codes WHERE delivery=?", (delivery,))
            reject(conn, "邮件发送失败，请联系管理员检查发信配置", network, ident, 503)
    with closing(accounts._conn()) as conn, conn:
        _event(conn, "已发", network, ident, cfg.transport,
               cost=cfg.unit_price if cfg.transport == "smtp" else 0)


def _phone_identity(conn, ident):
    return conn.execute(
        "SELECT u.id,u.role,u.status FROM identities i JOIN users u ON u.id=i.user_id "
        "WHERE i.provider='phone' AND i.ident=?", (ident,)).fetchone()


def send_phone(network, phone, purpose, challenge="", answer="", invite=""):
    phone = validate_phone(phone)
    ident = accounts.phone_hash(phone)
    now = time.time()
    day = day_start(now)
    code = f"{secrets.randbelow(1000000):06}"
    delivery = secrets.token_hex(16)
    with closing(accounts._conn()) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        cfg = settings(conn)
        if purpose != "test":
            _consume_challenge(conn, network, challenge, answer, now, ident)
        check_phone_address(conn, cfg, network, phone, purpose)
        if purpose == "register" and (invite.strip() or cfg.mode == "invite") and not valid_invite(conn, invite):
            reject(conn, "请填写有效邀请码", network, ident)
        counts = conn.execute(
            "SELECT COUNT(*), MAX(at) FROM signup_events WHERE kind='短信请求' AND ident=? AND at>=?",
            (ident, now - 86400)).fetchone()
        if counts[0] >= 5 or (counts[1] and now - counts[1] < 60):
            reject(conn, "同一手机号间隔 60 秒，24 小时最多 5 次", network, ident, 429)
        if _count(conn, network, "短信请求", now - 3600) >= max(20, cfg.per_hour * 3):
            reject(conn, "当前网络发送过于频繁", network, ident, 429)
        total = conn.execute("SELECT COUNT(*) FROM signup_events WHERE kind='短信请求' AND at>=?",
                             (day,)).fetchone()[0]
        if total >= cfg.daily_sms:
            reject(conn, "今日短信额度已用完，请明天再试", network, ident, 429)
        _event(conn, "短信请求", network, ident)
        existing = conn.execute(
            "SELECT u.status,u.role,t.user_id FROM identities i JOIN users u ON u.id=i.user_id "
            "LEFT JOIN signup_trials t ON t.user_id=u.id WHERE i.provider='phone' AND i.ident=?",
            (ident,)).fetchone()
        if purpose == "reset" and (not existing or existing["status"] != "active" or
                (cfg.sms_transport == "local" and (not existing["user_id"] or existing["role"] == "admin"))):
            return
        if purpose == "register" and existing:
            return
        credential = conn.execute("SELECT credential FROM sms_credentials").fetchone()
        if purpose != "test":
            conn.execute("INSERT OR REPLACE INTO signup_codes VALUES(?,?,?,?,0,?)",
                         (ident, purpose, _digest(delivery + code), now + 300, delivery))
    label = "注册账号" if purpose == "register" else "重设密码"
    message = ("Kunai 短信测试成功。" if purpose == "test" else
               f"你正在{label}，验证码为 {code}，5 分钟内有效。请勿向他人提供验证码。")
    try:
        _deliver_sms(cfg, credential[0] if credential else "", phone, message, code)
    except _SMS_ERRORS:
        with closing(accounts._conn()) as conn, conn:
            conn.execute("DELETE FROM signup_codes WHERE delivery=?", (delivery,))
            reject(conn, "短信发送失败，请联系管理员检查短信配置", network, ident, 503)
    with closing(accounts._conn()) as conn, conn:
        _event(conn, "短信已发", network, ident, cfg.sms_transport,
               cost=cfg.sms_unit_price if cfg.sms_transport == "aliyun" else 0)


def valid_invite(conn, invite):
    if not invite.strip():
        return None
    for table in ("invites_v2", "invites"):
        row = conn.execute(f"SELECT * FROM {table} WHERE code=? AND used_by IS NULL",
                           (invite.strip().upper(),)).fetchone()
        if row and ("role" not in row.keys() or row["role"] == "user"):
            return table, row
    return None


def verify(conn, ident, purpose, code, network, label="邮箱"):
    row = conn.execute("SELECT * FROM signup_codes WHERE ident=? AND purpose=?",
                       (ident, purpose)).fetchone()
    if not row or row["expires"] <= time.time() or row["attempts"] >= 5:
        reject(conn, f"请重新获取{label}验证码", network, ident)
    if not hmac.compare_digest(_digest(row["delivery"] + code.strip()), row["digest"]):
        conn.execute("UPDATE signup_codes SET attempts=attempts+1 WHERE delivery=?", (row["delivery"],))
        reject(conn, f"{label}验证码错误，连续 5 次错误后失效", network, ident)
    conn.execute("DELETE FROM signup_codes WHERE delivery=?", (row["delivery"],))


def _finish_signup(conn, cfg, network, ident, uid, invitation, now):
    """邮箱与手机号注册共用：体验额度、注册赠送、邀请码核销与注册事件。"""
    until = now + 7 * 86400
    conn.execute("INSERT INTO signup_trials VALUES(?,?,?)", (uid, cfg.credit, until))
    if cfg.model_calls:
        rewards.insert_grant(conn, uid, "model", cfg.model_calls, now, until,
                             "注册体验 · 7 天", 0, "signup:trial")
    if invitation:
        table, row = invitation
        conn.execute(f"UPDATE {table} SET used_by=?,used_at=? WHERE code=?",
                     (uid, now, row["code"]))
        if table == "invites_v2":
            rewards.grant_invite_bundle(conn, row, uid, now)
        conn.execute("INSERT INTO referral_rewards(invitee,inviter) VALUES(?,?)",
                     (uid, row["created_by"]))
    _event(conn, "注册", network, ident, uid=uid)


def complete(network, email, code, password, purpose, invite="", nickname="", user_agent=""):
    email = validate_email(email)
    ident = accounts.email_hash(email)
    if len(password) < 8 or password.strip() != password:
        raise HTTPException(400, "密码至少 8 位，首尾请勿使用空格")
    now = time.time()
    with closing(accounts._conn()) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        cfg = settings(conn)
        check_address(conn, cfg, network, email, purpose)
        verify(conn, ident, purpose, code, network)
        identity = conn.execute(
            "SELECT u.id,u.role,u.status FROM identities i JOIN users u ON u.id=i.user_id "
            "WHERE i.provider='email' AND i.ident=?", (ident,)).fetchone()
        if purpose == "reset":
            if not identity or identity["status"] != "active":
                reject(conn, "账号不可用，请联系管理员", network, ident)
            uid = identity["id"]
            if cfg.transport == "local" and (identity["role"] == "admin" or not conn.execute(
                    "SELECT 1 FROM signup_trials WHERE user_id=?", (uid,)).fetchone()):
                reject(conn, "本机仅可重置测试邮箱", network, ident)
            salt, digest = accounts.hash_password(password)
            conn.execute("UPDATE users SET salt=?,password_hash=? WHERE id=?", (salt, digest, uid))
            conn.execute("UPDATE sessions SET revoked=1 WHERE user_id=?", (uid,))
            _event(conn, "找回", network, ident, uid=uid)
            return {"ok": True}

        if identity:
            reject(conn, "该邮箱已注册，请直接登录", network, ident)
        invitation = valid_invite(conn, invite)
        if (invite.strip() or cfg.mode == "invite") and not invitation:
            raise HTTPException(400, "邀请码无效或已使用")
        uid = accounts._insert_user(conn, nickname.strip() or "科研用户" + ident[:6], "user",
                                    now, password=password, credit=cfg.credit)
        conn.execute("INSERT INTO identities(provider,ident,tail,user_id,verified,created_at)"
                     " VALUES('email',?,?,?,1,?)", (ident, accounts.email_tail(email), uid, now))
        _finish_signup(conn, cfg, network, ident, uid, invitation, now)
        token = accounts._insert_session(conn, uid, "register", network, user_agent)
    return {"ok": True, "user": accounts.get_user(uid), "token": token}


def complete_phone(network, phone, code, password, purpose, invite="", nickname="", user_agent=""):
    phone = validate_phone(phone)
    ident = accounts.phone_hash(phone)
    if len(password) < 8 or password.strip() != password:
        raise HTTPException(400, "密码至少 8 位，首尾请勿使用空格")
    now = time.time()
    with closing(accounts._conn()) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        cfg = settings(conn)
        check_phone_address(conn, cfg, network, phone, purpose)
        verify(conn, ident, purpose, code, network, label="短信")
        identity = _phone_identity(conn, ident)
        if purpose == "reset":
            if not identity or identity["status"] != "active":
                reject(conn, "账号不可用，请联系管理员", network, ident)
            uid = identity["id"]
            if cfg.sms_transport == "local" and (identity["role"] == "admin" or not conn.execute(
                    "SELECT 1 FROM signup_trials WHERE user_id=?", (uid,)).fetchone()):
                reject(conn, "本机仅可重置测试手机号", network, ident)
            salt, digest = accounts.hash_password(password)
            conn.execute("UPDATE users SET salt=?,password_hash=? WHERE id=?", (salt, digest, uid))
            conn.execute("UPDATE sessions SET revoked=1 WHERE user_id=?", (uid,))
            _event(conn, "找回", network, ident, uid=uid)
            return {"ok": True}

        if identity:
            reject(conn, "该手机号已注册，请直接登录", network, ident)
        invitation = valid_invite(conn, invite)
        if (invite.strip() or cfg.mode == "invite") and not invitation:
            raise HTTPException(400, "邀请码无效或已使用")
        tail = accounts.phone_tail(phone)
        uid = accounts._insert_user(conn, nickname.strip() or "用户" + tail, "user",
                                    now, phone=phone, password=password, credit=cfg.credit)
        conn.execute("INSERT INTO identities(provider,ident,tail,user_id,verified,created_at)"
                     " VALUES('phone',?,?,?,1,?)", (ident, tail, uid, now))
        _finish_signup(conn, cfg, network, ident, uid, invitation, now)
        token = accounts._insert_session(conn, uid, "register", network, user_agent)
    return {"ok": True, "user": accounts.get_user(uid), "token": token}


def trial_cost(conn, now):
    if not conn.execute("SELECT 1 FROM trial_calls LIMIT 1").fetchone():
        return 0
    return conn.execute(
        "SELECT COALESCE(SUM(CASE WHEN status='reserved' THEN reserved_yuan ELSE charged_yuan END),0)"
        " FROM llm_usage JOIN trial_calls ON trial_calls.usage_id=llm_usage.id "
        "WHERE created_at>=? AND status IN ('reserved','settled','estimated')",
        (day_start(now),)).fetchone()[0]


def dashboard():
    now = time.time()
    with closing(accounts._conn()) as conn:
        cfg = settings(conn)
        count = conn.execute(
            "SELECT COUNT(*) FILTER (WHERE kind='注册'), COUNT(*) FILTER (WHERE kind='已发'),"
            "COUNT(*) FILTER (WHERE kind='请求'),"
            "COALESCE(SUM(CASE WHEN kind='已发' THEN cost ELSE 0 END),0),"
            "COUNT(*) FILTER (WHERE kind='拒绝'),"
            "COUNT(*) FILTER (WHERE kind='短信请求'), COUNT(*) FILTER (WHERE kind='短信已发'),"
            "COALESCE(SUM(CASE WHEN kind='短信已发' THEN cost ELSE 0 END),0)"
            " FROM signup_events WHERE at>=?", (day_start(now),)).fetchone()
        events = conn.execute(
            "SELECT at,kind,network,detail,uid FROM signup_events WHERE kind IN ('拒绝','注册','找回','设置')"
            " ORDER BY at DESC LIMIT 40").fetchall()
        return {"config": cfg.model_dump(), "hosts": SMTP_HOSTS,
                "password_saved": bool(conn.execute(
                    "SELECT 1 FROM signup_settings WHERE credential!=''").fetchone()),
                "sms_password_saved": bool(conn.execute(
                    "SELECT 1 FROM sms_credentials WHERE credential!=''").fetchone()),
                "registrations": count[0], "sent": count[1], "requests": count[2],
                "mail_cost": round(count[3], 4), "rejected": count[4],
                "sms_requests": count[5], "sms_sent": count[6], "sms_cost": round(count[7], 4),
                "trial_cost": round(trial_cost(conn, now), 6), "events": [dict(e) for e in events]}
