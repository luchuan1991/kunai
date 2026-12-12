"""kunai 授权服务（Licensing Server）。

定位
----
年费订阅制的最小可用后端：签发 / 续签 / 解绑 / 吊销，全部围绕「一个授权码
绑一台机器」展开。刻意保持轻量——SQLite + FastAPI + Ed25519，一台 1C1G
的云主机就能跑，不需要 Redis、不需要 K8s。

安全模型
--------
1. 服务端持有 Ed25519 私钥，签发 token；客户端只内置公钥，只能验签不能伪造。
2. token 有效期默认 7 天（``TOKEN_TTL_DAYS``），客户端每日续，断网靠本地
   缓存 + 宽限期撑住（见 client.py）。
3. 机器码绑定：授权码首次激活时写入 machine_id，之后机器码不符即拒绝。
   换机需管理端 ``/admin/unbind`` 解绑，防止一个码装遍全院。
4. 吊销即时生效：下一次心跳就失效，不依赖 token 自然过期。

启动
----
    pip install fastapi uvicorn cryptography
    python server.py --init-db --issue "广东省中医院肾内科" --days 365
    uvicorn server:app --host 0.0.0.0 --port 8443 --ssl-keyfile key.pem --ssl-certfile cert.pem

生产务必上 HTTPS，否则 token 在传输途中可被替换。
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import secrets
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

BASE = Path(__file__).resolve().parent
DB_PATH = BASE / "licenses.db"
PRIV_PATH = BASE / "signing_ed25519.pem"
PUB_PATH = BASE / "signing_ed25519.pub"
ADMIN_TOKEN = os.getenv("KUNAI_ADMIN_TOKEN", "")   # 管理接口口令，必设

TOKEN_TTL_DAYS = 7          # 客户端 token 有效期
GRACE_DAYS = 7              # 离线宽限（客户端侧兜底，服务端不参与）

app = FastAPI(title="kunai license server", version="1.0")


# ---------------------------------------------------------------------------
# 密钥与数据库
# ---------------------------------------------------------------------------
def load_private_key() -> Ed25519PrivateKey:
    if not PRIV_PATH.exists():
        raise SystemExit(
            f"缺少私钥 {PRIV_PATH}，先执行： python server.py --genkey\n"
            "私钥务必离线备份，泄露等于所有人的授权都能被伪造。"
        )
    return serialization.load_pem_private_key(PRIV_PATH.read_bytes(), password=None)  # type: ignore[return-value]


def genkey() -> None:
    """生成签名密钥对。只做一次，私钥不要提交到任何仓库。"""
    if PRIV_PATH.exists():
        raise SystemExit(f"私钥已存在：{PRIV_PATH}（如需重置请先手动备份并删除）")
    sk = Ed25519PrivateKey.generate()
    PRIV_PATH.write_bytes(
        sk.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )
    )
    PUB_PATH.write_bytes(
        sk.public_key().public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )
    )
    print(f"私钥：{PRIV_PATH}\n公钥：{PUB_PATH}\n"
          "把公钥内容写进客户端 client.py 的 PUBLIC_KEY_PEM，随安装包一起分发。")


def db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with db() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS licenses (
                key         TEXT PRIMARY KEY,
                customer    TEXT NOT NULL,
                plan        TEXT NOT NULL DEFAULT 'annual',
                seats       INTEGER NOT NULL DEFAULT 1,
                features    TEXT NOT NULL DEFAULT 'medstat,medml,meddl',
                machine_id  TEXT,
                issued_at   TEXT NOT NULL,
                expires_at  TEXT NOT NULL,
                status      TEXT NOT NULL DEFAULT 'active',
                note        TEXT
            );
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts TEXT NOT NULL, key TEXT, action TEXT, detail TEXT
            );
            """
        )
    print(f"数据库就绪：{DB_PATH}")


def log_event(action: str, key: str = "", detail: str = "") -> None:
    with db() as conn:
        conn.execute(
            "INSERT INTO events(ts,key,action,detail) VALUES(?,?,?,?)",
            (datetime.now(timezone.utc).isoformat(timespec="seconds"), key, action, detail),
        )


# ---------------------------------------------------------------------------
# token 编解码
# ---------------------------------------------------------------------------
def sign_payload(payload: dict) -> str:
    """返回 ``<b64(payload)>.<b64(ed25519_sig)>``，客户端用公钥验签。"""
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode()
    sig = load_private_key().sign(raw)
    b64 = lambda b: base64.urlsafe_b64encode(b).decode().rstrip("=")
    return f"{b64(raw)}.{b64(sig)}"


def verify_token(token: str, pub_pem: bytes) -> dict:
    """客户端侧实现（此处提供一份便于自测）。"""
    pub = serialization.load_pem_public_key(pub_pem)
    assert isinstance(pub, Ed25519PublicKey)
    body, sig = token.split(".")
    pad = lambda s: s + "=" * (-len(s) % 4)
    raw = base64.urlsafe_b64decode(pad(body))
    pub.verify(base64.urlsafe_b64decode(pad(sig)), raw)
    return json.loads(raw)


def issue_token(row: sqlite3.Row, machine_id: str) -> str:
    now = datetime.now(timezone.utc)
    return sign_payload(
        {
            "cid": row["key"],
            "sub": row["customer"],
            "mid": machine_id,
            "feat": row["features"].split(","),
            "exp": row["expires_at"],
            "iat": now.isoformat(timespec="seconds"),
            "ttl": int((now + timedelta(days=TOKEN_TTL_DAYS)).timestamp()),
        }
    )


# ---------------------------------------------------------------------------
# 请求模型
# ---------------------------------------------------------------------------
class LicenseReq(BaseModel):
    key: str = Field(..., description="授权码，形如 KUNAI-2026-XXXX")
    machine_id: str = Field(..., min_length=8, description="客户端机器码哈希")


class AdminIssue(BaseModel):
    customer: str
    days: int = 365
    seats: int = 1
    features: str = "medstat,medml,meddl"
    note: str = ""


def require_admin(x_admin_token: str = Header(default="")) -> None:
    if not ADMIN_TOKEN:
        raise HTTPException(500, "服务端未设置 KUNAI_ADMIN_TOKEN，管理接口已禁用")
    if not secrets.compare_digest(x_admin_token, ADMIN_TOKEN):
        raise HTTPException(401, "管理口令错误")


# ---------------------------------------------------------------------------
# 客户端接口
# ---------------------------------------------------------------------------
@app.post("/license")
def get_license(req: LicenseReq):
    """激活或续期。首次调用把 machine_id 写死，之后必须一致。"""
    with db() as conn:
        row = conn.execute("SELECT * FROM licenses WHERE key=?", (req.key,)).fetchone()
        if not row:
            raise HTTPException(404, "授权码不存在")

        if row["status"] == "revoked":
            log_event("denied", req.key, "revoked")
            raise HTTPException(403, "授权已被吊销，请联系服务商")

        exp = datetime.fromisoformat(row["expires_at"]).replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc) > exp:
            log_event("denied", req.key, "expired")
            raise HTTPException(403, f"授权已于 {row['expires_at'][:10]} 到期，请续费")

        if not row["machine_id"]:
            conn.execute(
                "UPDATE licenses SET machine_id=? WHERE key=?", (req.machine_id, req.key)
            )
            log_event("bind", req.key, req.machine_id)
        elif row["machine_id"] != req.machine_id:
            log_event("denied", req.key, f"machine mismatch {req.machine_id}")
            raise HTTPException(
                403, "该授权码已绑定其他机器。换机请联系服务商解绑，或购买新授权"
            )

        row = conn.execute("SELECT * FROM licenses WHERE key=?", (req.key,)).fetchone()

    return {
        "token": issue_token(row, req.machine_id),
        "expires_at": row["expires_at"],
        "customer": row["customer"],
        "features": row["features"].split(","),
        "server_time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


@app.get("/manifest")
def get_manifest():
    """返回最新版本清单（由 pack.py 生成，放在同目录）。"""
    p = BASE / "manifest.json"
    if not p.exists():
        raise HTTPException(404, "尚未发布任何版本")
    return json.loads(p.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# 管理接口
# ---------------------------------------------------------------------------
@app.post("/admin/issue", dependencies=[Depends(require_admin)])
def admin_issue(req: AdminIssue):
    key = f"KUNAI-{datetime.now().year}-{secrets.token_hex(3).upper()}"
    now = datetime.now(timezone.utc)
    with db() as conn:
        conn.execute(
            "INSERT INTO licenses(key,customer,plan,seats,features,issued_at,expires_at,note)"
            " VALUES(?,?,?,?,?,?,?,?)",
            (key, req.customer, "annual", req.seats, req.features,
             now.date().isoformat(), (now + timedelta(days=req.days)).date().isoformat(),
             req.note),
        )
    log_event("issue", key, req.customer)
    return {"key": key, "expires_at": (now + timedelta(days=req.days)).date().isoformat()}


@app.post("/admin/unbind", dependencies=[Depends(require_admin)])
def admin_unbind(key: str):
    with db() as conn:
        cur = conn.execute("UPDATE licenses SET machine_id=NULL WHERE key=?", (key,))
        if not cur.rowcount:
            raise HTTPException(404, "授权码不存在")
    log_event("unbind", key)
    return {"ok": True, "msg": "已解绑，客户下次启动会重新绑定当前机器"}


@app.post("/admin/revoke", dependencies=[Depends(require_admin)])
def admin_revoke(key: str, reason: str = ""):
    with db() as conn:
        cur = conn.execute("UPDATE licenses SET status='revoked' WHERE key=?", (key,))
        if not cur.rowcount:
            raise HTTPException(404, "授权码不存在")
    log_event("revoke", key, reason)
    return {"ok": True, "msg": "已吊销，客户端下次心跳即失效"}


@app.get("/admin/list", dependencies=[Depends(require_admin)])
def admin_list():
    with db() as conn:
        rows = conn.execute(
            "SELECT key,customer,status,machine_id,expires_at FROM licenses ORDER BY issued_at DESC"
        ).fetchall()
    return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main() -> None:
    ap = argparse.ArgumentParser(description="kunai 授权服务管理")
    ap.add_argument("--genkey", action="store_true", help="生成签名密钥对")
    ap.add_argument("--init-db", action="store_true", help="初始化数据库")
    ap.add_argument("--issue", metavar="客户名", help="签发一个授权码并打印")
    ap.add_argument("--days", type=int, default=365)
    args = ap.parse_args()

    if args.genkey:
        genkey()
    elif args.init_db:
        init_db()
    elif args.issue:
        init_db()
        now = datetime.now(timezone.utc)
        key = f"KUNAI-{now.year}-{secrets.token_hex(3).upper()}"
        with db() as conn:
            conn.execute(
                "INSERT INTO licenses(key,customer,issued_at,expires_at)"
                " VALUES(?,?,?,?)",
                (key, args.issue, now.date().isoformat(),
                 (now + timedelta(days=args.days)).date().isoformat()),
            )
        print(f"授权码：{key}\n客户：{args.issue}\n到期："
              f"{(now + timedelta(days=args.days)).date().isoformat()}")
    else:
        ap.print_help()


if __name__ == "__main__":
    main()
