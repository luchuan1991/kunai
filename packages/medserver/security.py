"""kunai 后端安全层：令牌、请求签名、防重放、本地密钥。

为什么不用 PyJWT / python-jose
------------------------------
kunai 的约定是零重依赖。HS256 就是 ``HMAC-SHA256(secret, header.payload)``，
二十行能写完；多装一个库反而多一个供应链风险点。真正需要非对称签名的场景
（授权 token）走 :mod:`licensing`，那层才引入 cryptography。

三个边界
--------
1. **access token 15 分钟**。泄露窗口小；刷新走 refresh token，refresh 可吊销。
2. **每个写请求必须带签名**。仅靠 Bearer token 不够——前端资源可被复制，
   token 也可能被同机进程抓走；签名绑定 method+path+body，改一个字节就失效。
3. **nonce 单独存**，窗口内重复即拒。签名无法防重放，密钥泄露后重放危害极大，
   这一步必须做，不能省。
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ACCESS_TTL = 15 * 60          # 15 分钟
REFRESH_TTL = 7 * 24 * 3600    # 7 天
CLOCK_SKEW = 300               # 签名时间窗 ±5 分钟
NONCE_TTL = 600                # nonce 记忆 10 分钟


class TokenError(Exception):
    """令牌或签名不通过。message 面向最终用户，不含内部细节。"""


# ---------------------------------------------------------------------------
# base64url
# ---------------------------------------------------------------------------
def _b64e(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _b64d(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


# ---------------------------------------------------------------------------
# 本地密钥
# ---------------------------------------------------------------------------
def secret_path() -> Path:
    """密钥落盘位置：``%LOCALAPPDATA%\\kunai\\server.key``。"""
    root = Path(os.getenv("LOCALAPPDATA") or Path.home())
    return root / "kunai" / "server.key"


def load_or_create_secret(path: Path | None = None) -> bytes:
    """读取本地密钥，不存在则生成 32 字节随机值。

    Windows 上 ``chmod 600`` 不生效，靠用户目录 ACL 隔离；文档里已注明这一点，
    不要用「我已经设了 0600」当安全依据。
    """
    p = path or secret_path()
    if p.exists():
        data = p.read_bytes().strip()
        if len(data) >= 32:
            return data
    p.parent.mkdir(parents=True, exist_ok=True)
    data = secrets.token_bytes(32)
    p.write_bytes(data)
    try:
        p.chmod(0o600)
    except OSError:
        pass
    return data


# ---------------------------------------------------------------------------
# JWT（HS256，手写）
# ---------------------------------------------------------------------------
def issue_token(secret: bytes, claims: dict[str, Any], ttl: int = ACCESS_TTL) -> str:
    """签发 HS256 token。``sub``/``exp``/``iat``/``jti`` 由本函数维护。"""
    now = int(time.time())
    body = {
        "sub": claims.get("sub", "user"),
        "iat": now,
        "exp": now + ttl,
        "jti": secrets.token_hex(8),
        "typ": claims.get("typ", "access"),
    }
    for key, value in claims.items():
        if key not in body:
            body[key] = value
    head = _b64e(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    payload = _b64e(json.dumps(body, separators=(",", ":"), sort_keys=True).encode())
    signing_input = f"{head}.{payload}".encode()
    sig = _b64e(hmac.new(secret, signing_input, hashlib.sha256).digest())
    return f"{head}.{payload}.{sig}"


def verify_token(secret: bytes, token: str, expect_typ: str | None = "access") -> dict[str, Any]:
    """校验签名、有效期与类型，返回 payload。"""
    try:
        head_b64, payload_b64, sig_b64 = token.split(".")
    except ValueError as exc:
        raise TokenError("令牌格式错误") from exc

    signing_input = f"{head_b64}.{payload_b64}".encode()
    expected = _b64e(hmac.new(secret, signing_input, hashlib.sha256).digest())
    if not hmac.compare_digest(expected, sig_b64):
        raise TokenError("令牌签名不通过")

    try:
        head = json.loads(_b64d(head_b64))
        payload = json.loads(_b64d(payload_b64))
    except (ValueError, json.JSONDecodeError) as exc:
        raise TokenError("令牌内容损坏") from exc

    if head.get("alg") != "HS256":
        raise TokenError("不支持的签名算法")
    if expect_typ and payload.get("typ") != expect_typ:
        raise TokenError("令牌类型不匹配")
    if int(payload.get("exp", 0)) < int(time.time()) - CLOCK_SKEW:
        raise TokenError("令牌已过期，请刷新")
    return payload


# ---------------------------------------------------------------------------
# 请求签名
# ---------------------------------------------------------------------------
def body_digest(body: bytes) -> str:
    return hashlib.sha256(body or b"").hexdigest()


def sign_request(
    secret: bytes,
    method: str,
    path: str,
    body: bytes,
    nonce: str | None = None,
    ts: int | None = None,
) -> dict[str, str]:
    """生成请求头。前端不持有 ``secret``，本函数供服务端自测与本地 CLI 使用。

    真正的桌面端流程是：服务端把 ``session_key`` 下发给已认证的本地进程，
    前端只转发该 key 对应的签名能力，长期主密钥永不出后端进程。
    """
    ts = ts or int(time.time())
    nonce = nonce or secrets.token_hex(8)
    canonical = "\n".join([method.upper(), path, str(ts), nonce, body_digest(body)])
    sig = hmac.new(secret, canonical.encode(), hashlib.sha256).hexdigest()
    return {"X-Kunai-Ts": str(ts), "X-Kunai-Nonce": nonce, "X-Kunai-Sign": sig}


@dataclass
class ReplayGuard:
    """nonce 记忆窗。进程内实现，单机够用；多副本部署要换 Redis。"""

    ttl: int = NONCE_TTL

    def __post_init__(self) -> None:
        self._seen: dict[str, float] = {}
        self._lock = threading.Lock()

    def check(self, nonce: str, now: float | None = None) -> None:
        now = time.time() if now is None else now
        with self._lock:
            expired = [k for k, t in self._seen.items() if now - t > self.ttl]
            for key in expired:
                self._seen.pop(key, None)
            if nonce in self._seen:
                raise TokenError("请求已失效（重复的 nonce）")
            self._seen[nonce] = now

    def reset(self) -> None:
        with self._lock:
            self._seen.clear()


def verify_request(
    secret: bytes,
    method: str,
    path: str,
    body: bytes,
    headers: dict[str, str],
    guard: ReplayGuard,
) -> None:
    """校验签名头。``headers`` 大小写不敏感（传入已 lowercase 的字典亦可）。"""
    low = {k.lower(): v for k, v in headers.items()}
    ts_raw = low.get("x-kunai-ts", "")
    nonce = low.get("x-kunai-nonce", "")
    sig = low.get("x-kunai-sign", "")
    if not (ts_raw and nonce and sig):
        raise TokenError("缺少请求签名头")

    try:
        ts = int(ts_raw)
    except ValueError as exc:
        raise TokenError("签名时间戳非法") from exc
    if abs(time.time() - ts) > CLOCK_SKEW:
        raise TokenError("请求时间偏差过大，请校准系统时间")

    canonical = "\n".join([method.upper(), path, str(ts), nonce, body_digest(body)])
    expected = hmac.new(secret, canonical.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, sig):
        raise TokenError("请求签名不通过")

    guard.check(nonce)


# ---------------------------------------------------------------------------
# 产物下载签名（不占用登录态，URL 可分享但有寿命）
# ---------------------------------------------------------------------------
def sign_artifact(secret: bytes, name: str, ttl: int = 600) -> str:
    exp = int(time.time()) + ttl
    raw = f"{name}|{exp}".encode()
    sig = _b64e(hmac.new(secret, raw, hashlib.sha256).digest())
    return f"{exp}.{sig}"


def verify_artifact(secret: bytes, name: str, token: str) -> None:
    try:
        exp_raw, sig = token.split(".", 1)
        exp = int(exp_raw)
    except (ValueError, AttributeError) as exc:
        raise TokenError("下载链接无效") from exc
    if exp < int(time.time()):
        raise TokenError("下载链接已过期，请重新生成")
    expected = _b64e(hmac.new(secret, f"{name}|{exp}".encode(), hashlib.sha256).digest())
    if not hmac.compare_digest(expected, sig):
        raise TokenError("下载链接签名不通过")
