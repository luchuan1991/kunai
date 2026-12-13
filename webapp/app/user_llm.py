"""用户自己的大模型 Key（按用户存储）。

* 每个用户可保存多家服务商，同一时间只启用一家（``active=1``）。
* Key 加密落库，接口只回传末四位。加密用标准库：服务端密钥文件
  ``var/accounts/llm.key``（首次生成）经 HMAC-SHA256 派生按用户的密钥流，
  再与 Key 异或，附 HMAC 校验。venv 里没有 cryptography，不引入新依赖。
* 计费口径：用户启用了自己的 Key 时，平台智能体任务不扣会员额度与积分
  （费用用户已付给模型服务商）。
* 调用时的优先顺序：用户自己的 Key → 平台 Key（只有管理员能改）。
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
import urllib.error
import urllib.request

from . import accounts, llm_providers

SCHEMA = """
CREATE TABLE IF NOT EXISTS user_llm (
    user_id     INTEGER NOT NULL,
    provider    TEXT NOT NULL,
    base_url    TEXT NOT NULL DEFAULT '',
    model       TEXT NOT NULL DEFAULT '',
    key_enc     TEXT NOT NULL DEFAULT '',
    key_tail    TEXT NOT NULL DEFAULT '',
    active      INTEGER NOT NULL DEFAULT 0,
    updated_at  REAL NOT NULL,
    PRIMARY KEY (user_id, provider)
);
"""

_SECRET: bytes | None = None


def init_db() -> None:
    with accounts._conn() as conn:  # noqa: SLF001
        conn.executescript(SCHEMA)
        conn.commit()


# ---------------------------------------------------------------------------
# 加密
# ---------------------------------------------------------------------------
def _secret() -> bytes:
    global _SECRET
    if _SECRET is not None:
        return _SECRET
    p = accounts.ACCOUNTS_DIR / "llm.key"
    if p.exists():
        _SECRET = p.read_bytes()
    else:
        accounts.ACCOUNTS_DIR.mkdir(parents=True, exist_ok=True)
        _SECRET = secrets.token_bytes(32)
        p.write_bytes(_SECRET)
        try:
            os.chmod(p, 0o600)
        except OSError:
            pass
    return _SECRET


def _stream(uid: int, nonce: bytes, n: int) -> bytes:
    out, i = b"", 0
    while len(out) < n:
        out += hmac.new(_secret(), b"%d|" % uid + nonce + i.to_bytes(4, "big"),
                        hashlib.sha256).digest()
        i += 1
    return out[:n]


def _enc(uid: int, key: str) -> str:
    raw = key.encode("utf-8")
    nonce = secrets.token_bytes(16)
    ct = bytes(a ^ b for a, b in zip(raw, _stream(uid, nonce, len(raw))))
    tag = hmac.new(_secret(), nonce + ct, hashlib.sha256).digest()[:16]
    return base64.urlsafe_b64encode(nonce + tag + ct).decode()


def _dec(uid: int, blob: str) -> str:
    data = base64.urlsafe_b64decode(blob.encode())
    nonce, tag, ct = data[:16], data[16:32], data[32:]
    if not hmac.compare_digest(tag, hmac.new(_secret(), nonce + ct, hashlib.sha256).digest()[:16]):
        raise ValueError("密钥校验失败")
    return bytes(a ^ b for a, b in zip(ct, _stream(uid, nonce, len(ct)))).decode("utf-8")


# ---------------------------------------------------------------------------
# 读写
# ---------------------------------------------------------------------------
def has_own_key(user_id: int) -> bool:
    """该用户是否启用了自己的大模型 Key。表不存在或查询失败一律按 False 处理。"""
    if int(user_id or 0) <= 0:
        return False
    try:
        with accounts._conn() as conn:  # noqa: SLF001
            row = conn.execute(
                "SELECT 1 FROM user_llm WHERE user_id=? AND active=1 AND key_enc<>'' LIMIT 1",
                (int(user_id),)).fetchone()
        return bool(row)
    except Exception:  # noqa: BLE001
        return False


def _public_row(r) -> dict:
    p = llm_providers.get(r["provider"]) or {}
    return {"provider": r["provider"], "name": p.get("name", r["provider"]),
            "base_url": r["base_url"], "model": r["model"],
            "key_hint": ("****" + r["key_tail"]) if r["key_tail"] else "",
            "active": bool(r["active"]), "updated_at": r["updated_at"],
            "protocol": p.get("protocol", "openai")}


def list_configs(user_id: int) -> list[dict]:
    with accounts._conn() as conn:  # noqa: SLF001
        rows = conn.execute("SELECT * FROM user_llm WHERE user_id=? ORDER BY active DESC, updated_at DESC",
                            (int(user_id),)).fetchall()
    return [_public_row(r) for r in rows]


def save(user_id: int, provider: str, api_key: str = "", base_url: str = "",
         model: str = "", activate: bool = True) -> dict:
    """保存一家服务商。``api_key`` 为空时保留已存的 Key（只改模型或端点）。"""
    uid = int(user_id)
    if uid <= 0:
        raise ValueError("请先登录")
    p = llm_providers.get(provider)
    if not p:
        raise ValueError(f"未知服务商：{provider}")
    base = (base_url or p.get("base_url") or "").strip().rstrip("/")
    if not base.startswith(("http://", "https://")):
        raise ValueError("请填写以 http:// 或 https:// 开头的端点地址")
    key = (api_key or "").strip()
    now = time.time()
    with accounts._conn() as conn:  # noqa: SLF001
        old = conn.execute("SELECT key_enc, key_tail FROM user_llm WHERE user_id=? AND provider=?",
                           (uid, provider)).fetchone()
        if key:
            enc, tail = _enc(uid, key), key[-4:]
        elif old and old["key_enc"]:
            enc, tail = old["key_enc"], old["key_tail"]
        else:
            raise ValueError("请填写 API Key")
        if activate:
            conn.execute("UPDATE user_llm SET active=0 WHERE user_id=?", (uid,))
        conn.execute(
            "INSERT INTO user_llm(user_id,provider,base_url,model,key_enc,key_tail,active,updated_at)"
            " VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(user_id,provider) DO UPDATE SET"
            " base_url=excluded.base_url, model=excluded.model, key_enc=excluded.key_enc,"
            " key_tail=excluded.key_tail, active=CASE WHEN ? THEN 1 ELSE user_llm.active END,"
            " updated_at=excluded.updated_at",
            (uid, provider, base, model.strip(), enc, tail, 1 if activate else 0, now, 1 if activate else 0))
        conn.commit()
    return {"configs": list_configs(uid)}


def set_active(user_id: int, provider: str | None) -> dict:
    """启用某一家；``provider`` 为空表示停用自己的 Key、改用平台模型。"""
    uid = int(user_id)
    with accounts._conn() as conn:  # noqa: SLF001
        conn.execute("UPDATE user_llm SET active=0 WHERE user_id=?", (uid,))
        if provider:
            cur = conn.execute("UPDATE user_llm SET active=1 WHERE user_id=? AND provider=?",
                               (uid, provider))
            if not cur.rowcount:
                raise ValueError("还没有保存这家服务商")
        conn.commit()
    return {"configs": list_configs(uid)}


def delete(user_id: int, provider: str) -> dict:
    with accounts._conn() as conn:  # noqa: SLF001
        conn.execute("DELETE FROM user_llm WHERE user_id=? AND provider=?", (int(user_id), provider))
        conn.commit()
    return {"configs": list_configs(int(user_id))}


def active_config(user_id: int) -> dict | None:
    """当前启用的配置（含明文 Key，只在进程内使用，不出接口）。"""
    if int(user_id or 0) <= 0:
        return None
    try:
        with accounts._conn() as conn:  # noqa: SLF001
            r = conn.execute("SELECT * FROM user_llm WHERE user_id=? AND active=1 AND key_enc<>'' LIMIT 1",
                             (int(user_id),)).fetchone()
        if not r:
            return None
        p = llm_providers.get(r["provider"]) or {}
        return {"provider": r["provider"], "base_url": r["base_url"], "model": r["model"],
                "key": _dec(int(user_id), r["key_enc"]), "protocol": p.get("protocol", "openai")}
    except Exception:  # noqa: BLE001 解密失败按「没配」处理，回落到平台 Key
        return None


# ---------------------------------------------------------------------------
# 测试连接
# ---------------------------------------------------------------------------
def probe(base_url: str, key: str, protocol: str = "openai", timeout: int = 8) -> dict:
    """调服务商的 /models 列模型。不发生计费调用。"""
    base = (base_url or "").rstrip("/")
    if protocol == "anthropic":
        url = base + ("/models" if base.endswith("/v1") else "/v1/models")
        headers = {"x-api-key": key, "anthropic-version": "2023-06-01"}
    else:
        url = base + "/models"
        headers = {"Authorization": f"Bearer {key}"}
    try:
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 用户填的端点
            data = json.loads(r.read().decode("utf-8"))
        items = data.get("data") or data.get("models") or []
        names = [str(it.get("id") if isinstance(it, dict) else it) for it in items]
        names = [n for n in names if n and n != "None"]
        return {"ok": True, "models": names[:200], "error": "" if names else "连接成功，但没有返回模型列表"}
    except urllib.error.HTTPError as exc:
        hint = {401: "API Key 无效", 403: "没有权限", 404: "端点地址不对"}.get(exc.code, "")
        return {"ok": False, "models": [], "error": f"HTTP {exc.code}" + (f"（{hint}）" if hint else "")}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "models": [], "error": f"连不上：{type(exc).__name__}"}


def test_saved(user_id: int, provider: str) -> dict:
    with accounts._conn() as conn:  # noqa: SLF001
        r = conn.execute("SELECT * FROM user_llm WHERE user_id=? AND provider=?",
                         (int(user_id), provider)).fetchone()
    if not r:
        raise ValueError("还没有保存这家服务商")
    p = llm_providers.get(provider) or {}
    return probe(r["base_url"], _dec(int(user_id), r["key_enc"]), p.get("protocol", "openai"))
