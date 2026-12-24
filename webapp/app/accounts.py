"""账号与会话：本地版多用户登录的内核（无第三方依赖）。

为什么自己写而不用 passlib / python-jose
---------------------------------------
临床环境装包困难，而这里需要的东西极少：PBKDF2-HMAC-SHA256 加盐哈希、
HMAC-SHA256 签名的会话票据、常量时间比较。``hashlib`` / ``hmac`` / ``secrets``
是标准库，够了。少一个依赖 = 部署到内网云主机时少一次 pip 失败。

三条硬约束（云端部署时同样成立，只是存储换成 Postgres）
------------------------------------------------------
1. **手机号不以明文落库**。存 ``phone_hash``（用于登录查找，HMAC 带服务端盐）与
   ``phone_enc``（AES 不可用时退化为 base64 + 提示；仅用于回显末四位）。
   「能查到这个人」和「能读出这个号码」是两件事，前者必须、后者不必要。
2. **会话只认 token 里的 user_id**。任何接口都不接受请求体里的 user_id / actor。
   现有 ``RunRequest.actor = "local"`` 的写法在多人环境下就是一个提权口子。
3. **管理员不是角色字符串，是把 user_id 写进配置**。``KUNAI_ADMIN_USERS`` 环境
   变量或 var/accounts/admin.json；首次启动时若无人是管理员，把第一个注册的账号
   提升为管理员并在日志里明说（否则新部署无从管理）。
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from typing import Any

from .config import VAR_DIR

ACCOUNTS_DIR = VAR_DIR / "accounts"
DB_PATH = ACCOUNTS_DIR / "account.db"

#: 会话票据有效期（秒）。access 与 refresh 合一，本地版够用；
#: 云端版应拆成 15min access + 30d refresh 轮换（见 docs/arch/云端科研智能体_前后端方案.md）。
SESSION_TTL = int(os.getenv("KUNAI_SESSION_TTL", str(7 * 24 * 3600)))
PBKDF2_ROUNDS = 210_000

#: 新账号默认积分，邮箱自助注册按后台配置发放限时体验积分
SIGNUP_CREDIT = int(os.getenv("KUNAI_SIGNUP_CREDIT", "300"))

#: 订阅套餐。价格用**美元/月**表示，年付打 6 折（比 ClawsGO 的 5 折留了余地，
#: 后面做活动时还有空间）。字段含义：
#:   price_month  月付单价（$/月）
#:   year_discount 年付折扣（0.6 = 年付按 6 折计，即"年付省 40%"）
#:   compute_monthly 每月发放算力（未用完的转入永久算力）
#:   gpu_hours   每月 GPU 小时额度
#:   model_calls 每月大模型调用次数
#:   parallel    并行任务数
#: 旧的美元订阅档（Plus / Pro / Max / Ultra）已下线：现在只有月卡、季卡、年卡三张卡，
#: 权益见 membership.CARDS 与 MEMBER_PLANS。这里保留空列表，避免老代码引用时报错。
PLANS: list[dict] = []

#: 注册即送的体验额度（免费试用，不签订阅）。free 不是套餐，只是"还没订阅"的状态。
FREE_TIER = {"code": "free", "name": "Free", "price_month": 0.0, "year_discount": 1.0,
             "tagline": "注册即用，每天签到送算力",
             "compute_monthly": 0, "gpu_hours": 0, "model_calls": 0, "parallel": 2,
             "host_spec": "2 CPU · 4 GiB · 10 GB 云盘", "upload_mb": 50, "disk_gb": 10}


# ---------------------------------------------------------------------------
# 存储
# ---------------------------------------------------------------------------
def _conn() -> sqlite3.Connection:
    ACCOUNTS_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


_USER_COLUMNS = """
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    -- 兼容列：老数据与手机号注册用。邮箱注册时为空串（见 identities 表）。
    phone_hash    TEXT NOT NULL DEFAULT '',
    phone_tail    TEXT NOT NULL DEFAULT '',
    nickname      TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    salt          TEXT NOT NULL,
    role          TEXT NOT NULL DEFAULT 'user',     -- user | admin
    plan          TEXT NOT NULL DEFAULT 'free',
    compute       INTEGER NOT NULL DEFAULT 0,       -- 算力余额（整数，1 = 1 算力）
    status        TEXT NOT NULL DEFAULT 'active',   -- active | disabled
    created_at    REAL NOT NULL,
    last_seen     REAL NOT NULL DEFAULT 0
"""

SCHEMA = f"""
CREATE TABLE IF NOT EXISTS users ({_USER_COLUMNS});
CREATE TABLE IF NOT EXISTS admin_cloud_access (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    admin_id    INTEGER NOT NULL,
    owner_id    INTEGER NOT NULL,
    file_id     TEXT NOT NULL,
    created_at  REAL NOT NULL
);
-- 登录身份：一个账号可绑手机号、邮箱和网站微信。
-- 为什么不直接在 users 上加 email 列：加一个渠道加一列，每加一次都要改表、
-- 每个查询都要判空。identities 是"一对多"，加渠道不改 schema。
CREATE TABLE IF NOT EXISTS identities (
    provider  TEXT NOT NULL,          -- phone | email | wechat
    ident     TEXT NOT NULL,          -- HMAC 后的标识（明文不落库）
    tail      TEXT NOT NULL DEFAULT '',  -- 手机尾号 / 邮箱脱敏展示
    user_id   INTEGER NOT NULL,
    verified  INTEGER NOT NULL DEFAULT 1,
    created_at REAL NOT NULL,
    PRIMARY KEY (provider, ident)
);
CREATE INDEX IF NOT EXISTS idx_ident_user ON identities(user_id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_one_wechat ON identities(user_id) WHERE provider='wechat';
CREATE TABLE IF NOT EXISTS wechat_login_states (
    digest TEXT PRIMARY KEY,
    bind_session TEXT NOT NULL,
    expires_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_wechat_expiry ON wechat_login_states(expires_at);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at REAL NOT NULL,
    expires_at REAL NOT NULL,
    device     TEXT NOT NULL DEFAULT '',
    revoked    INTEGER NOT NULL DEFAULT 0,
    ip         TEXT NOT NULL DEFAULT '',
    user_agent TEXT NOT NULL DEFAULT '',
    last_seen  REAL NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS invites (
    code       TEXT PRIMARY KEY,
    created_by INTEGER NOT NULL,
    source_tag TEXT NOT NULL DEFAULT '',
    used_by    INTEGER,
    used_at    REAL,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS ledger (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL,
    kind       TEXT NOT NULL,          -- grant | spend
    delta      INTEGER NOT NULL,
    balance_after INTEGER NOT NULL,
    note       TEXT NOT NULL DEFAULT '',
    ref        TEXT NOT NULL DEFAULT '',
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS applications (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL,
    kind        TEXT NOT NULL,         -- pilot（领航者） | academic（学术）
    form_json   TEXT NOT NULL DEFAULT '{{}}',
    status      TEXT NOT NULL DEFAULT 'pending',   -- pending | approved | rejected
    reviewer    INTEGER,
    comment     TEXT NOT NULL DEFAULT '',
    created_at  REAL NOT NULL,
    reviewed_at REAL
);
CREATE TABLE IF NOT EXISTS tickets (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL,
    title      TEXT NOT NULL,
    body       TEXT NOT NULL DEFAULT '',
    status     TEXT NOT NULL DEFAULT 'open',
    created_at REAL NOT NULL
);
"""


def init_db() -> None:
    # 多个模块及后台线程都会调用。先获取写锁，再检查和更新表结构。
    # executescript 会隐式提交已有事务，BEGIN 必须放在脚本内部。
    with closing(_conn()) as conn, conn:
        from . import registration, rewards
        conn.executescript("PRAGMA foreign_keys=OFF; BEGIN IMMEDIATE;\n"
                           + SCHEMA + registration.SCHEMA + rewards.SCHEMA)
        _migrate_users(conn)
        _migrate_sessions(conn)
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_phone"
                     " ON users(phone_hash) WHERE phone_hash != ''")
        _backfill_identities(conn)
        # 首次并发扫码前，在同一把初始化写锁内生成身份哈希所需的盐。
        _phone_salt()


def _migrate_users(conn: sqlite3.Connection) -> None:
    """恢复旧版本中断的迁移，仅为存在全列唯一约束的旧库重建 users。"""
    columns = ("id, phone_hash, phone_tail, nickname, password_hash, salt, role, "
               "plan, compute, status, created_at, last_seen")
    pending = conn.execute("PRAGMA table_info(_users_new)").fetchall()
    if pending:
        if [col["name"] for col in pending] != columns.split(", "):
            raise sqlite3.DatabaseError("迁移表 _users_new 结构异常，已保留原表")
        if not conn.execute("SELECT 1 FROM users LIMIT 1").fetchone():
            conn.execute(f"INSERT INTO users ({columns}) SELECT {columns} FROM _users_new")
        elif conn.execute(f"SELECT {columns} FROM _users_new EXCEPT SELECT {columns} FROM users").fetchone():
            raise sqlite3.DatabaseError("账号表与迁移表数据冲突，已保留两张表")
        conn.execute("DROP TABLE _users_new")

    # 新旧两种表的 phone_hash 都是 NOT NULL。新版仅对非空号码建部分唯一索引。
    legacy = conn.execute("""
        SELECT 1 FROM pragma_index_list('users') AS idx
        JOIN pragma_index_info(idx.name) AS col
        WHERE idx."unique" = 1 AND idx.partial = 0
        GROUP BY idx.name HAVING count(*) = 1 AND max(col.name) = 'phone_hash'
    """).fetchone()
    if legacy:
        conn.execute(f"CREATE TABLE _users_new ({_USER_COLUMNS})")
        conn.execute(f"INSERT INTO _users_new ({columns}) SELECT {columns} FROM users")
        conn.execute("DROP TABLE users")
        conn.execute("ALTER TABLE _users_new RENAME TO users")
    if (pending or legacy) and conn.execute("PRAGMA foreign_key_check(sessions)").fetchone():
        raise sqlite3.IntegrityError("账号迁移后存在无法关联的会话")


def _migrate_sessions(conn: sqlite3.Connection) -> None:
    """旧库的 sessions 表没有 ip / user_agent / last_seen 列，补上（幂等）。"""
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(sessions)").fetchall()}
    if not cols:
        return
    for name, decl in (("ip", "TEXT NOT NULL DEFAULT ''"),
                       ("user_agent", "TEXT NOT NULL DEFAULT ''"),
                       ("last_seen", "REAL NOT NULL DEFAULT 0")):
        if name not in cols:
            conn.execute(f"ALTER TABLE sessions ADD COLUMN {name} {decl}")


def _backfill_identities(conn: sqlite3.Connection) -> None:
    """把已有手机号账号补进 identities（幂等）。"""
    rows = conn.execute("SELECT id, phone_hash, phone_tail FROM users"
                        " WHERE phone_hash != ''").fetchall()
    for r in rows:
        conn.execute("INSERT OR IGNORE INTO identities(provider,ident,tail,user_id,"
                     "verified,created_at) VALUES('phone',?,?,?,1,?)",
                     (r["phone_hash"], r["phone_tail"], r["id"], time.time()))


# ---------------------------------------------------------------------------
# 密码与手机号
# ---------------------------------------------------------------------------
def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _unb64(text: str) -> bytes:
    pad = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + pad)


def hash_password(password: str, salt: str | None = None) -> tuple[str, str]:
    """返回 (salt, hash)。盐由调用方持有，存进同一行（salt 是 hex 字符串，不是 base64）。"""
    if salt is None:
        salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"),
                                 salt.encode("utf-8"), PBKDF2_ROUNDS)
    return salt, digest.hex()


def verify_password(password: str, salt: str, expected: str) -> bool:
    try:
        _, got = hash_password(password, salt)
    except (ValueError, binascii.Error):
        return False
    return hmac.compare_digest(got, expected)


_PHONE_SALT = None


def _phone_salt() -> bytes:
    """手机号哈希用的服务端盐：首次运行生成并落到 var/accounts/phone.salt。"""
    global _PHONE_SALT
    if _PHONE_SALT is not None:
        return _PHONE_SALT
    path = ACCOUNTS_DIR / "phone.salt"
    if path.exists():
        _PHONE_SALT = path.read_bytes()
    else:
        ACCOUNTS_DIR.mkdir(parents=True, exist_ok=True)
        _PHONE_SALT = secrets.token_bytes(32)
        path.write_bytes(_PHONE_SALT)
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
    return _PHONE_SALT


def normalize_phone(phone: str) -> str:
    """只保留数字与开头 +。中国大陆 11 位手机号统一成 +86 前缀，避免 138… 与 +86138… 双账号。"""
    raw = "".join(ch for ch in str(phone or "") if ch.isdigit() or ch == "+")
    if raw.startswith("+"):
        return raw
    if len(raw) == 11 and raw.startswith("1"):
        return "+86" + raw
    return raw


def phone_hash(phone: str) -> str:
    return hmac.new(_phone_salt(), normalize_phone(phone).encode(), hashlib.sha256).hexdigest()


def wechat_hash(app_id: str, openid: str) -> str:
    """网站应用的 OpenID 只在对应 AppID 内唯一。"""
    raw = f"wechat:{app_id}:{openid}".encode()
    return hmac.new(_phone_salt(), raw, hashlib.sha256).hexdigest()


def phone_tail(phone: str) -> str:
    raw = normalize_phone(phone)
    return raw[-4:] if len(raw) >= 4 else ""


# ---------------------------------------------------------------------------
# 用户
# ---------------------------------------------------------------------------
def _row_to_user(row: sqlite3.Row) -> dict[str, Any]:
    with closing(_conn()) as conn, conn:
        expired = conn.execute("SELECT 1 FROM signup_trials WHERE user_id=? AND remaining>0"
                               " AND expires<=?", (row["id"], time.time())).fetchone()
        if expired:
            conn.execute("BEGIN IMMEDIATE")
            expire_trial(conn, row["id"])
            row = conn.execute("SELECT * FROM users WHERE id=?", (row["id"],)).fetchone()
    return {
        "id": row["id"],
        "nickname": row["nickname"],
        "phone_tail": row["phone_tail"],
        "email": _email_of(row["id"]),
        "role": row["role"],
        "plan": row["plan"],
        "compute": row["compute"],
        "status": row["status"],
        "created_at": row["created_at"],
        "last_seen": row["last_seen"],
        "is_admin": row["role"] == "admin",
    }


def _email_of(user_id: int) -> str:
    """取该账号绑定的邮箱脱敏串（没有则空）。"""
    try:
        with _conn() as conn:
            row = conn.execute("SELECT tail FROM identities WHERE user_id=? AND provider='email'"
                               " LIMIT 1", (user_id,)).fetchone()
        return row["tail"] if row else ""
    except sqlite3.Error:
        return ""


def get_user(user_id: int) -> dict | None:
    with _conn() as conn:
        row = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    return _row_to_user(row) if row else None


def _check_password_row(conn, user_id: int, password: str) -> None:
    row = conn.execute("SELECT password_hash, salt FROM users WHERE id=?", (user_id,)).fetchone()
    if not row:
        raise ValueError("账号不存在")
    if not row["password_hash"]:
        raise ValueError("该账号尚未设置密码，请联系管理员设置后再操作")
    if not verify_password(password or "", row["salt"], row["password_hash"]):
        raise ValueError("当前密码不正确")


def update_nickname(user_id: int, nickname: str) -> dict:
    """修改昵称：只改展示名，不影响账号标识、积分、会员或团队归属。"""
    nickname = (nickname or "").strip()
    if not nickname:
        raise ValueError("昵称不能为空")
    if len(nickname) > 40:
        raise ValueError("昵称最多 40 个字")
    with _conn() as conn:
        conn.execute("UPDATE users SET nickname=? WHERE id=?", (nickname, int(user_id)))
        conn.commit()
    return get_user(int(user_id)) or {}


def update_phone(user_id: int, new_phone: str, password: str) -> dict:
    """更换手机号：原账号原地更新，不新建账号，积分/会员/团队/会话全部延续。"""
    phone = normalize_phone(new_phone or "")
    if not phone or len(phone.lstrip("+")) < 6:
        raise ValueError("手机号格式不对")
    uid = int(user_id)
    h = phone_hash(phone)
    with _conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        _check_password_row(conn, uid, password)
        dup = conn.execute("SELECT id FROM users WHERE phone_hash=? AND id<>?", (h, uid)).fetchone()
        if dup:
            raise ValueError("该手机号已被其他账号使用")
        dup2 = conn.execute(
            "SELECT user_id FROM identities WHERE provider='phone' AND ident=? AND user_id<>?",
            (h, uid)).fetchone()
        if dup2:
            raise ValueError("该手机号已被其他账号使用")
        conn.execute("UPDATE users SET phone_hash=?, phone_tail=? WHERE id=?",
                     (h, phone_tail(phone), uid))
        conn.execute("DELETE FROM identities WHERE user_id=? AND provider='phone'", (uid,))
        conn.execute("INSERT OR REPLACE INTO identities(provider,ident,tail,user_id,verified,created_at)"
                     " VALUES('phone',?,?,?,1,?)", (h, phone_tail(phone), uid, time.time()))
        conn.commit()
    return get_user(uid) or {}


def update_email(user_id: int, new_email: str, password: str) -> dict:
    """绑定或更换邮箱：邮箱作为登录身份写入 identities，账号主体与权益不变。"""
    email = normalize_email(new_email or "")
    if not is_email(email):
        raise ValueError("邮箱格式不对")
    uid = int(user_id)
    h = email_hash(email)
    with _conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        _check_password_row(conn, uid, password)
        dup = conn.execute(
            "SELECT user_id FROM identities WHERE provider='email' AND ident=? AND user_id<>?",
            (h, uid)).fetchone()
        if dup:
            raise ValueError("该邮箱已被其他账号绑定")
        conn.execute("DELETE FROM identities WHERE user_id=? AND provider='email'", (uid,))
        conn.execute("INSERT INTO identities(provider,ident,tail,user_id,verified,created_at)"
                     " VALUES('email',?,?,?,1,?)", (h, email_tail(email), uid, time.time()))
        conn.commit()
    return get_user(uid) or {}


def find_by_phone(phone: str) -> dict | None:
    with _conn() as conn:
        row = conn.execute("SELECT * FROM users WHERE phone_hash=?",
                           (phone_hash(phone),)).fetchone()
    return _row_to_user(row) if row else None


def _admin_ids_from_env() -> set[int]:
    raw = os.getenv("KUNAI_ADMIN_USERS", "").strip()
    out: set[int] = set()
    for part in raw.replace(";", ",").split(","):
        part = part.strip()
        if part.isdigit():
            out.add(int(part))
    return out


def normalize_email(email: str) -> str:
    """邮箱规范化：去空格、转小写。

    不做更激进的改写（比如去掉 gmail 的点）：那会让"我明明用这个邮箱注册的"
    变成查不到，比撞库风险更麻烦。
    """
    return (email or "").strip().lower()


def is_email(text: str) -> bool:
    import re

    return bool(re.fullmatch(r"[^@\s]+@[^@\s]+\.[A-Za-z]{2,}", (text or "").strip()))


def email_hash(email: str) -> str:
    return hmac.new(_phone_salt(), normalize_email(email).encode(), hashlib.sha256).hexdigest()


def email_tail(email: str) -> str:
    """脱敏展示：a***@gmail.com。"""
    e = normalize_email(email)
    if "@" not in e:
        return ""
    name, domain = e.split("@", 1)
    return (name[:1] + "***@" + domain) if name else ("***@" + domain)


def find_by_identity(provider: str, ident_plain: str) -> dict | None:
    """按任一身份查账号。手机号走 users.phone_hash（兼容老数据），其余走 identities。"""
    with _conn() as conn:
        if provider == "phone":
            row = conn.execute("SELECT * FROM users WHERE phone_hash=?",
                               (phone_hash(ident_plain),)).fetchone()
        else:
            ident = email_hash(ident_plain) if provider == "email" else ident_plain
            row = conn.execute(
                "SELECT u.* FROM identities i JOIN users u ON u.id=i.user_id"
                " WHERE i.provider=? AND i.ident=?", (provider, ident)).fetchone()
    return _row_to_user(row) if row else None


def _insert_user(conn: sqlite3.Connection, nickname: str, role: str, now: float,
                 phone: str = "", password: str | None = None, credit: int | None = None) -> int:
    amount = SIGNUP_CREDIT if credit is None else credit
    note = "注册赠送" if credit is None else "注册体验积分 · 7 天有效"
    # 纯微信账号没有密码凭据，空摘要无法匹配任何 PBKDF2 输出。
    salt, digest = hash_password(password) if password is not None else ("", "")
    cur = conn.execute(
        "INSERT INTO users(phone_hash, phone_tail, nickname, password_hash, salt, role,"
        " plan, compute, created_at, last_seen) VALUES(?,?,?,?,?,?,?,?,?,?)",
        (phone_hash(phone) if phone else "", phone_tail(phone) if phone else "",
         nickname, digest, salt, role, "free", amount, now, now),
    )
    uid = int(cur.lastrowid)
    conn.execute("INSERT INTO ledger(user_id,kind,delta,balance_after,note,created_at)"
                 " VALUES(?,?,?,?,?,?)",
                 (uid, "grant", amount, amount, note, now))
    return uid


def create_user(phone: str, nickname: str, password: str, invite: str = "",
                role: str = "user", email: str = "") -> dict:
    """注册。``phone`` 与 ``email`` 至少给一个。

    第一步注册的人自动成为管理员；这条规则不能因为"多个渠道"而变。
    """
    phone = normalize_phone(phone or "")
    email = normalize_email(email or "")
    has_phone = bool(phone and len(phone.lstrip("+")) >= 6)
    has_email = bool(email and is_email(email))
    if not has_phone and not has_email:
        raise ValueError("请填写手机号或邮箱")
    if has_phone and len(phone.lstrip("+")) < 6:
        raise ValueError("手机号格式不对")
    if email and not has_email:
        raise ValueError("邮箱格式不对")
    if len(password or "") < 6:
        raise ValueError("密码至少 6 位")
    nickname = (nickname or "").strip() or (
        ("用户" + phone[-4:]) if has_phone else email.split("@")[0][:20])

    with _conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        if has_phone:
            exists = conn.execute("SELECT 1 FROM users WHERE phone_hash=?",
                                  (phone_hash(phone),)).fetchone()
            if exists:
                raise ValueError("该手机号已注册")
            if conn.execute("SELECT 1 FROM identities WHERE provider='phone' AND ident=?",
                            (phone_hash(phone),)).fetchone():
                raise ValueError("该手机号已注册")
        if has_email:
            if conn.execute("SELECT 1 FROM identities WHERE provider='email' AND ident=?",
                            (email_hash(email),)).fetchone():
                raise ValueError("该邮箱已注册")

        # 邀请码有两套表：老的 invites（只有 code/created_by）与
        # invites_v2（带角色与额度模板，用户自助邀请走这张）。注册时必须**两张都查**，
        # 否则用户在「邀请」页新建的码到这里一律报"邀请码无效"——实测踩到过。
        inv_row = None
        inv_v2 = None
        if invite:
            code_in = invite.strip()
            inv_v2 = conn.execute("SELECT * FROM invites_v2 WHERE code=?",
                                  (code_in,)).fetchone()
            if inv_v2:
                if inv_v2["used_by"]:
                    raise ValueError("邀请码已被使用")
            else:
                inv_row = conn.execute("SELECT * FROM invites WHERE code=?",
                                       (code_in,)).fetchone()
                if not inv_row:
                    raise ValueError("邀请码无效")
                if inv_row["used_by"]:
                    raise ValueError("邀请码已被使用")

        total = conn.execute("SELECT COUNT(*) c FROM users").fetchone()["c"]
        if total == 0 and role == "user":
            role = "admin"
        now = time.time()
        uid = _insert_user(conn, nickname, role, now, phone if has_phone else "", password)
        if has_phone:
            conn.execute("INSERT OR IGNORE INTO identities(provider,ident,tail,user_id,"
                         "verified,created_at) VALUES('phone',?,?,?,1,?)",
                         (phone_hash(phone), phone_tail(phone), uid, now))
        if has_email:
            conn.execute("INSERT OR IGNORE INTO identities(provider,ident,tail,user_id,"
                         "verified,created_at) VALUES('email',?,?,?,1,?)",
                         (email_hash(email), email_tail(email), uid, now))
        if inv_row:
            conn.execute("UPDATE invites SET used_by=?, used_at=? WHERE code=?",
                         (uid, now, inv_row["code"]))
        if inv_v2:
            conn.execute("UPDATE invites_v2 SET used_by=?, used_at=? WHERE code=?",
                         (uid, now, inv_v2["code"]))
        invitation = inv_v2 or inv_row
        if invitation:
            conn.execute("INSERT INTO referral_rewards(invitee,inviter) VALUES(?,?)",
                         (uid, invitation["created_by"]))
    return get_user(uid)  # type: ignore[return-value]



def set_role(user_id: int, role: str) -> dict | None:
    """改角色。``disabled`` 不是角色，是状态——把它当角色写会让用户既不是 admin
    也不是 user，之后所有权限判断都要多写一个分支。"""
    with _conn() as conn:
        if role == "disabled":
            conn.execute("UPDATE users SET status='disabled' WHERE id=?", (user_id,))
        else:
            conn.execute("UPDATE users SET role=?, status='active' WHERE id=?",
                         (role, user_id))
        conn.commit()
    return get_user(user_id)


def set_plan(user_id: int, plan_code: str, by_admin: int = 0, note: str = "") -> dict:
    """直接改套餐（管理员给用户开 VIP / 降级）。

    三条纪律
    --------
    1. **不自动发额度**。改套餐与发额度是两件事：补偿、试用、纠正误操作都需要
       "只改身份不给东西"。要发额度走 ``rewards.add_grant`` / ``admin_grant``。
       合在一起会导致"降级时顺手把额度扣了"这种谁都不敢用的行为。
    2. **必须留痕**。写一条 ledger 之外的审计行（ref 记 ``plan:<from>-><to>``），
       否则月底对不出"这个 Pro 是怎么来的"。
    3. **套餐代码必须真实存在**。写错一个字（po 而不是 pro）会让用户落到
       ``plan_by_code`` 返回 None 的状态，前端显示成「Free」但余额是 Pro 的，
       比直接报错难查得多。
    """
    if plan_code != "free" and not plan_by_code(plan_code):
        raise ValueError(f"未知套餐：{plan_code}（可选 free / " +
                         " / ".join(p["code"] for p in PLANS) + "）")
    with _conn() as conn:
        row = conn.execute("SELECT plan FROM users WHERE id=?", (user_id,)).fetchone()
        if not row:
            raise ValueError("用户不存在")
        before = row["plan"]
        bal = int(conn.execute("SELECT compute FROM users WHERE id=?",
                               (user_id,)).fetchone()["compute"])
        conn.execute("UPDATE users SET plan=? WHERE id=?", (plan_code, user_id))
        # 留痕写进 ledger：delta=0，但 note / ref 完整。改套餐不动余额，
        # 所以用一笔零变动流水把它钉在时间线上——事后查"这个人什么时候变成 Pro 的"
        # 才有据可依。balance_after 一并写，避免流水页出现空白的余额列。
        conn.execute(
            "INSERT INTO ledger(user_id,kind,delta,balance_after,note,ref,created_at)"
            " VALUES(?,?,?,?,?,?,?)",
            (user_id, "plan_change", 0, bal,
             f"套餐变更 {before}→{plan_code}"
             + (f"（{note}）" if note else "")
             + (f" · admin#{by_admin}" if by_admin else ""),
             f"plan:{before}->{plan_code}", time.time()))
        conn.commit()
    from . import notify

    try:
        notify.notify(user_id, "system", "plan_changed",
                      title="套餐已变更",
                      body=f"你的套餐已由 {before} 变更为 {plan_code}。"
                           + (f"说明：{note}" if note else ""),
                      payload={"from": before, "to": plan_code, "by": by_admin})
    except Exception:  # noqa: BLE001
        pass
    return {"user_id": user_id, "plan": plan_code, "before": before}


def list_users(limit: int = 200) -> list[dict]:
    with _conn() as conn:
        rows = conn.execute("SELECT * FROM users ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [_row_to_user(r) for r in rows]


def reset_password(user_id: int, password: str, revoke: bool = True) -> dict:
    """管理员重置某个账号的密码。返回该用户的最新记录。

    与 ``change_password`` 的区别：那条要求先验原密码，是自助流程；
    这条是管理员代操作，**不验原密码**，因此只在 ``admin_guard`` 之后调用。

    关于 ``revoke``：默认吊销该账号的全部会话——改密码的动机通常是"泄露了"
    或"账号被别人拿着"，旧 token 还活着等于没改。但**给自己改密码**时吊销
    就等于把自己踢下线，运维场景里这个副作用很容易被误解成"登录坏了"。
    所以运维脚本（launch_server.py）给自己改名时会显式传 revoke=False，
    改完直接用现有会话继续。
    """
    pw = (password or "").strip()
    if len(pw) < 8:
        raise ValueError("密码至少 8 位")
    with _conn() as conn:
        row = conn.execute("SELECT id FROM users WHERE id=?", (int(user_id),)).fetchone()
        if not row:
            raise ValueError("账号不存在")
        salt, digest = hash_password(pw)
        conn.execute("UPDATE users SET password_hash=?, salt=? WHERE id=?",
                     (digest, salt, int(user_id)))
        # 会话表可能还没建（极早期库），删失败不影响密码已改这一事实。
        # 标 revoked 而不是 DELETE：保留审计痕迹，能查到"什么时候被踢过"。
        if revoke:
            try:
                conn.execute("UPDATE sessions SET revoked=1 WHERE user_id=?",
                             (int(user_id),))
            except sqlite3.OperationalError:
                pass
        conn.commit()
        rec = conn.execute("SELECT * FROM users WHERE id=?", (int(user_id),)).fetchone()
    return _row_to_user(rec)


def last_login_hint(user_id: int) -> str:
    """给管理员看的"这人最近有没有登录过"，用于判断重置后要不要通知他。"""
    with _conn() as conn:
        row = conn.execute("SELECT last_seen FROM users WHERE id=?",
                           (int(user_id),)).fetchone()
    if not row or not row["last_seen"]:
        return "从未登录"
    import datetime as _dt
    t = _dt.datetime.fromtimestamp(float(row["last_seen"]))
    return t.strftime("%Y-%m-%d %H:%M")


def ensure_admin_seed() -> None:
    """把配置里的管理员提升，并保证至少有一个管理员。"""
    for uid in _admin_ids_from_env():
        set_role(uid, "admin")
    with _conn() as conn:
        n = conn.execute("SELECT COUNT(*) c FROM users WHERE role='admin'").fetchone()["c"]
        if n == 0:
            # 扫码公开注册的用户永远不能因服务重启被自动提升为管理员。
            first = conn.execute(
                "SELECT id FROM users WHERE NOT EXISTS "
                "(SELECT 1 FROM signup_trials WHERE user_id=users.id) AND (phone_hash != '' OR EXISTS "
                "(SELECT 1 FROM identities WHERE user_id=users.id AND provider='email'))"
                " ORDER BY id LIMIT 1"
            ).fetchone()
            if first:
                conn.execute("UPDATE users SET role='admin' WHERE id=?", (first["id"],))
                conn.commit()


# ---------------------------------------------------------------------------
# 会话
# ---------------------------------------------------------------------------
#: 每个账号最多同时保留的登录设备数（浏览器、桌面端都算一台设备）。
#: 新设备登录后按登录时间倒序保留最新的 MAX_SESSIONS 个，更早的会话自动吊销。
MAX_SESSIONS = 3


def device_label(user_agent: str) -> str:
    """把 User-Agent 归纳成「系统 · 应用」，给登录设备列表展示。"""
    ua = (user_agent or "").lower()
    if not ua:
        return "未知设备"
    if "micromessenger" in ua:
        app = "微信"
    elif "edg/" in ua or "edgios" in ua or "edga/" in ua:
        app = "Edge"
    elif "firefox/" in ua or "fxios" in ua:
        app = "Firefox"
    elif "chrome/" in ua or "crios" in ua:
        app = "Chrome"
    elif "safari/" in ua:
        app = "Safari"
    elif "curl/" in ua or "python" in ua:
        app = "程序调用"
    else:
        app = "浏览器"
    if "iphone" in ua:
        system = "iPhone"
    elif "ipad" in ua:
        system = "iPad"
    elif "android" in ua:
        system = "Android"
    elif "windows" in ua:
        system = "Windows"
    elif "macintosh" in ua or "mac os x" in ua:
        system = "macOS"
    elif "linux" in ua:
        system = "Linux"
    else:
        system = ""
    return " · ".join(x for x in (system, app) if x) or "未知设备"


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def issue_session(user_id: int, device: str = "", ip: str = "", user_agent: str = "") -> str:
    with _conn() as conn:
        return _insert_session(conn, user_id, device, ip, user_agent)


def _enforce_session_limit(conn: sqlite3.Connection, user_id: int, now: float) -> int:
    """只保留最新 MAX_SESSIONS 个有效会话，超出的旧会话标记吊销（强制退出）。"""
    rows = conn.execute(
        "SELECT token_hash FROM sessions WHERE user_id=? AND revoked=0 AND expires_at>?"
        " ORDER BY created_at DESC, rowid DESC", (int(user_id), now)).fetchall()
    extra = rows[MAX_SESSIONS:]
    for row in extra:
        conn.execute("UPDATE sessions SET revoked=1 WHERE token_hash=?", (row["token_hash"],))
    return len(extra)


def _insert_session(conn: sqlite3.Connection, user_id: int, device: str,
                    ip: str = "", user_agent: str = "") -> str:
    token = _b64(secrets.token_bytes(32))
    now = time.time()
    conn.execute(
        "INSERT INTO sessions(token_hash,user_id,created_at,expires_at,device,ip,user_agent,last_seen)"
        " VALUES(?,?,?,?,?,?,?,?)",
        (_token_hash(token), user_id, now, now + SESSION_TTL, device,
         (ip or "")[:64], (user_agent or "")[:300], now),
    )
    conn.execute("UPDATE users SET last_seen=? WHERE id=?", (now, user_id))
    _enforce_session_limit(conn, user_id, now)
    return token


def resolve_session(token: str | None) -> dict | None:
    """token → user。过期、被吊销、账号停用都返回 None（调用方统一当未登录处理）。"""
    if not token:
        return None
    now = time.time()
    with _conn() as conn:
        row = conn.execute("SELECT * FROM sessions WHERE token_hash=?",
                           (_token_hash(token),)).fetchone()
        if not row or row["revoked"] or row["expires_at"] < now:
            return None
        if now - float(row["last_seen"] or 0) > 120:
            # 最近活跃时间：节流写入，避免每个请求都写库
            conn.execute("UPDATE sessions SET last_seen=? WHERE token_hash=?", (now, row["token_hash"]))
            conn.commit()
        user = conn.execute("SELECT * FROM users WHERE id=?", (row["user_id"],)).fetchone()
    if not user or user["status"] != "active":
        return None
    return _row_to_user(user)


def revoke_session(token: str | None) -> None:
    if not token:
        return
    with _conn() as conn:
        conn.execute("UPDATE sessions SET revoked=1 WHERE token_hash=?", (_token_hash(token),))
        conn.commit()


def revoke_all(user_id: int) -> int:
    with _conn() as conn:
        cur = conn.execute("UPDATE sessions SET revoked=1 WHERE user_id=? AND revoked=0",
                           (user_id,))
        conn.commit()
        return cur.rowcount


def list_sessions(user_id: int) -> list[dict]:
    """该账号当前有效的登录设备（按最近活跃时间倒序）。id 是 token 哈希前 16 位，不能反推 token。"""
    now = time.time()
    with _conn() as conn:
        rows = conn.execute(
            "SELECT token_hash, created_at, expires_at, device, ip, user_agent, last_seen"
            " FROM sessions WHERE user_id=? AND revoked=0 AND expires_at>?"
            " ORDER BY COALESCE(NULLIF(last_seen,0), created_at) DESC, rowid DESC",
            (int(user_id), now)).fetchall()
    out = []
    for r in rows:
        out.append({
            "id": r["token_hash"][:16], "created_at": r["created_at"],
            "last_seen": float(r["last_seen"] or r["created_at"]),
            "device": r["device"], "ip": r["ip"] or "", "user_agent": r["user_agent"] or "",
            "label": device_label(r["user_agent"] or ""),
        })
    return out


def session_id(token: str | None) -> str:
    return _token_hash(token)[:16] if token else ""


def revoke_session_by_id(user_id: int, sid: str) -> bool:
    """按设备 id（token 哈希前缀）吊销自己账号的一台设备。"""
    sid = (sid or "").strip().lower()
    if not re.fullmatch(r"[0-9a-f]{16}", sid):
        return False
    with _conn() as conn:
        cur = conn.execute(
            "UPDATE sessions SET revoked=1 WHERE user_id=? AND revoked=0 AND token_hash LIKE ?",
            (int(user_id), sid + "%"))
        conn.commit()
        return cur.rowcount > 0


# ---------------------------------------------------------------------------
# 算力账
# ---------------------------------------------------------------------------
def add_compute(user_id: int, delta: int, kind: str, note: str, ref: str = "") -> int:
    """改余额并写流水。返回新余额。扣到负数由调用方先检查（见 spend_if_enough）。"""
    with _conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        return change_points(conn, user_id, delta, kind, note, ref)


def expire_trial(conn: sqlite3.Connection, user_id: int) -> None:
    """只清理未消费的体验积分。调用方已开启写事务。"""
    now = time.time()
    row = conn.execute("SELECT remaining FROM signup_trials WHERE user_id=? AND expires<=?"
                       " AND remaining>0", (user_id, now)).fetchone()
    if row:
        conn.execute("UPDATE signup_trials SET remaining=0 WHERE user_id=?", (user_id,))
        _post_points(conn, user_id, -row[0], "expire", "注册体验积分到期", "signup:trial")


def change_points(conn: sqlite3.Connection, user_id: int, delta: int,
                  kind: str, note: str, ref: str) -> int:
    expire_trial(conn, user_id)
    if delta < 0 and kind != "refund":
        conn.execute("UPDATE signup_trials SET remaining=MAX(0, remaining+?) WHERE user_id=?",
                     (delta, user_id))
    balance = _post_points(conn, user_id, delta, kind, note, ref)
    if delta < 0 and kind == "refund":
        conn.execute("UPDATE signup_trials SET remaining=MIN(remaining,?) WHERE user_id=?",
                     (balance, user_id))
    return balance


def _post_points(conn: sqlite3.Connection, user_id: int, delta: int,
                  kind: str, note: str, ref: str) -> int:
    """在调用方事务里同时更新余额和流水，记录实际变动。"""
    row = conn.execute("SELECT compute FROM users WHERE id=?", (user_id,)).fetchone()
    if not row:
        raise ValueError("用户不存在")
    bal = max(0, int(row["compute"]) + int(delta))
    conn.execute("UPDATE users SET compute=? WHERE id=?", (bal, user_id))
    conn.execute(
        "INSERT INTO ledger(user_id,kind,delta,balance_after,note,ref,created_at)"
        " VALUES(?,?,?,?,?,?,?)",
        (user_id, kind, bal - int(row["compute"]), bal, note, ref, time.time()),
    )
    return bal


def spend_if_enough(user_id: int, amount: int, note: str, ref: str = "") -> bool:
    amount = max(0, int(amount))
    with _conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        expire_trial(conn, user_id)
        row = conn.execute("SELECT compute FROM users WHERE id=?", (user_id,)).fetchone()
        if not row or int(row["compute"]) < amount:
            return False
        change_points(conn, user_id, -amount, "spend", note, ref)
    return True


def ledger(user_id: int, limit: int = 100) -> list[dict]:
    with _conn() as conn:
        rows = conn.execute("SELECT * FROM ledger WHERE user_id=? ORDER BY id DESC LIMIT ?",
                            (user_id, limit)).fetchall()
    return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# 邀请码 / 计划申请 / 工单
# ---------------------------------------------------------------------------
def create_invite(user_id: int, source_tag: str = "") -> dict:
    code = "".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(6))
    now = time.time()
    with _conn() as conn:
        conn.execute("INSERT INTO invites(code,created_by,source_tag,created_at) VALUES(?,?,?,?)",
                     (code, user_id, source_tag.strip()[:40], now))
        conn.commit()
    return {"code": code, "source_tag": source_tag}


def list_invites(user_id: int) -> list[dict]:
    with _conn() as conn:
        rows = conn.execute("SELECT * FROM invites WHERE created_by=? ORDER BY created_at DESC",
                            (user_id,)).fetchall()
    return [dict(r) for r in rows]


def submit_application(user_id: int, kind: str, form: dict) -> dict:
    if kind not in ("pilot", "academic"):
        raise ValueError("计划类型只能是 pilot 或 academic")
    now = time.time()
    with _conn() as conn:
        cur = conn.execute(
            "INSERT INTO applications(user_id,kind,form_json,created_at) VALUES(?,?,?,?)",
            (user_id, kind, json.dumps(form or {}, ensure_ascii=False), now),
        )
        conn.commit()
        aid = int(cur.lastrowid)
    return {"id": aid, "kind": kind, "status": "pending"}


def list_applications(status: str | None = None) -> list[dict]:
    sql = ("SELECT a.*, u.nickname FROM applications a JOIN users u ON u.id=a.user_id"
           + (" WHERE a.status=?" if status else "") + " ORDER BY a.id DESC")
    with _conn() as conn:
        rows = conn.execute(sql, ((status,) if status else ())).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        try:
            d["form"] = json.loads(d.pop("form_json") or "{}")
        except ValueError:
            d["form"] = {}
        out.append(d)
    return out


def review_application(app_id: int, decision: str, reviewer: int, comment: str = "",
                       grant: int = 0) -> dict:
    if decision not in ("approved", "rejected"):
        raise ValueError("decision 只能是 approved / rejected")
    now = time.time()
    with _conn() as conn:
        row = conn.execute("SELECT * FROM applications WHERE id=?", (app_id,)).fetchone()
        if not row:
            raise ValueError("申请不存在")
        conn.execute("UPDATE applications SET status=?, reviewer=?, comment=?, reviewed_at=?"
                     " WHERE id=?", (decision, reviewer, comment, now, app_id))
        conn.commit()
        user_id = row["user_id"]
    if decision == "approved" and grant > 0:
        add_compute(user_id, grant, "grant",
                    f"{'领航者' if row['kind'] == 'pilot' else '学术'}计划通过", f"app:{app_id}")
    return {"id": app_id, "status": decision, "grant": grant if decision == "approved" else 0}


def create_ticket(user_id: int, title: str, body: str = "") -> dict:
    with _conn() as conn:
        cur = conn.execute("INSERT INTO tickets(user_id,title,body,created_at) VALUES(?,?,?,?)",
                           (user_id, title.strip()[:120], body, time.time()))
        conn.commit()
        return {"id": int(cur.lastrowid), "status": "open"}


def list_tickets(user_id: int) -> list[dict]:
    with _conn() as conn:
        rows = conn.execute("SELECT * FROM tickets WHERE user_id=? ORDER BY id DESC",
                            (user_id,)).fetchall()
    return [dict(r) for r in rows]


def plan_by_code(code: str) -> dict | None:
    hit = next((p for p in PLANS if p["code"] == code), None)
    if hit:
        return hit
    # 会员卡套餐（月卡/季卡 = member，年卡 = member_y）定义在 membership.py
    from .membership import MEMBER_PLANS

    return next((p for p in MEMBER_PLANS if p["code"] == code), None)


def db_path() -> Path:
    return DB_PATH
