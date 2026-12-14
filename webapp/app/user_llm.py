"""用户自己的大模型 Key（按用户存储）。

* 每个用户可保存多家服务商，同一时间只启用一家（``active=1``）。
* 个人 Key 按用户、服务商和地址绑定加密。列表只回末四位，管理员查看单独审计。
* 计费口径：用户启用了自己的 Key 时，平台智能体任务不扣会员额度与积分
  （费用用户已付给模型服务商）。
* 调用时的优先顺序：用户自己的 Key → 平台 Key（只有管理员能改）。
"""
from __future__ import annotations

import json
import logging
import time
import urllib.error
import urllib.request

from . import accounts, llm_providers, secretbox
from kunai_std.llm import vault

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

def _bind(row) -> tuple:
    return "user", int(row["user_id"]), row["provider"], row["base_url"].rstrip("/")


def _tail(key: str) -> str:
    return key[-4:] if len(key) > 8 else ""


def init_db() -> None:
    with accounts._conn() as conn:
        conn.executescript(SCHEMA)
        conn.execute("BEGIN IMMEDIATE")
        rows = conn.execute("SELECT * FROM user_llm WHERE key_enc<>'' AND instr(key_enc, ':')=0").fetchall()
        if not rows:
            return
        # Seal the old master first. An interrupted SQL migration is safe to retry.
        path = accounts.ACCOUNTS_DIR / "llm.key"
        if not path.exists():
            logging.error("缺少旧模型密钥文件，请恢复原文件或重新填写个人密钥")
            return
        raw = path.read_bytes()
        if len(raw) == 32:
            wrapped = vault.seal(raw.hex(), "legacy-master")
            if vault.unseal(wrapped, "legacy-master") != raw.hex():
                raise vault.KeyProtectionError()
            vault.atomic_write(path, wrapped.encode("ascii"))
            master = raw
        else:
            master = bytes.fromhex(vault.unseal(raw.decode("ascii"), "legacy-master"))
        for row in rows:
            try:
                key = secretbox.decrypt(master, int(row["user_id"]), row["key_enc"])
            except ValueError:
                logging.error("旧个人模型密钥校验失败，请重新填写")
                continue
            enc = vault.seal(key, *_bind(row))
            if vault.unseal(enc, *_bind(row)) != key:
                raise vault.KeyProtectionError()
            conn.execute("UPDATE user_llm SET key_enc=?,key_tail=? WHERE user_id=? AND provider=?",
                         (enc, _tail(key), row["user_id"], row["provider"]))


# ---------------------------------------------------------------------------
# 读写
# ---------------------------------------------------------------------------
def reveal_key(user_id: int, provider: str) -> str | None:
    """管理员按需取明文 Key。只给「显示」按钮用，列表接口永远不带这段。"""
    with accounts._conn() as conn:  # noqa: SLF001
        row = conn.execute("SELECT * FROM user_llm WHERE user_id=? AND provider=?",
                           (int(user_id), str(provider))).fetchone()
    if not row or not row["key_enc"]:
        return None
    try:
        return vault.unseal(row["key_enc"], *_bind(row))
    except ValueError as exc:
        raise ValueError("保存的 Key 无法解密，请让用户重新填写") from exc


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
            "key_hint": ("****" + r["key_tail"]) if r["key_tail"] else "已设置",
            "active": bool(r["active"]), "updated_at": r["updated_at"],
            "protocol": p.get("protocol", "openai")}


def list_configs(user_id: int) -> list[dict]:
    with accounts._conn() as conn:  # noqa: SLF001
        rows = conn.execute("SELECT * FROM user_llm WHERE user_id=? ORDER BY active DESC, updated_at DESC",
                            (int(user_id),)).fetchall()
    return [_public_row(r) for r in rows]


def save(user_id: int, provider: str, api_key: str = "", base_url: str = "",
         model: str = "", activate: bool = True) -> dict:
    """保存一家服务商。``api_key`` 为空时保留已存的 Key（仅限地址不变）。"""
    uid = int(user_id)
    if uid <= 0:
        raise ValueError("请先登录")
    p = llm_providers.get(provider)
    if not p:
        raise ValueError(f"未知服务商：{provider}")
    base = (base_url or p.get("base_url") or "").strip().rstrip("/")
    base = vault.endpoint(base)
    key = (api_key or "").strip()
    now = time.time()
    with accounts._conn() as conn:  # noqa: SLF001
        conn.execute("BEGIN IMMEDIATE")
        old = conn.execute("SELECT key_enc, key_tail, base_url FROM user_llm WHERE user_id=? AND provider=?",
                           (uid, provider)).fetchone()
        if key:
            enc, tail = vault.seal(key, "user", uid, provider, base), _tail(key)
        elif old and old["key_enc"]:
            if old["base_url"].rstrip("/") != base:
                raise ValueError("更换模型地址时请重新填写 API Key")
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
                "key": vault.unseal(r["key_enc"], *_bind(r)), "protocol": p.get("protocol", "openai")}
    except vault.KeyProtectionError:
        raise
    except Exception:
        raise vault.KeyProtectionError() from None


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
        with vault.open_model(req, timeout=timeout) as r:
            data = json.loads(r.read().decode("utf-8"))
        items = data.get("data") or data.get("models") or []
        names = [str(it.get("id") if isinstance(it, dict) else it) for it in items]
        names = [n for n in names if n and n != "None" and not (key and key in n)]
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
    return probe(r["base_url"], vault.unseal(r["key_enc"], *_bind(r)), p.get("protocol", "openai"))
