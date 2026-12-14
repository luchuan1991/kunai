"""GPU 节点：用户/管理员自己登记的 SSH 机器（AutoDL 实例）。

为什么要这一层
--------------
平台级的 AutoDL Token 只有部署者能配；而用户手里本来就有一台租好的实例
（``ssh -p 41139 root@connect.bjb1.seetacloud.com``）。那台机器就是现成算力，
不应该因为"没走平台代租"就闲着。

职责边界
--------
* 这里只管「登记 → 探活 → 选默认」，以及凭据的加密落库；
* 真正执行仍是 ``medcompute.ssh_runner``（传脚本、收产物、bash -lc 找 conda）；
* **任何接口都不回传密码或私钥**，只回末四位，读写都在本模块收口。

权限
----
* 普通用户：看/改自己登记的 + 平台共享（``owner_id=0``）的，共享节点只读；
* 管理员：看全部，能建/改/删共享节点，也能替用户处理。
"""
from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Any

from . import accounts, secretbox

SCHEMA = """
CREATE TABLE IF NOT EXISTS gpu_nodes (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_id      INTEGER NOT NULL DEFAULT 0,     -- 0 = 平台共享
    name          TEXT NOT NULL DEFAULT '',
    host          TEXT NOT NULL,
    port          INTEGER NOT NULL DEFAULT 22,
    username      TEXT NOT NULL DEFAULT 'root',
    auth          TEXT NOT NULL DEFAULT 'password', -- password | key
    secret_enc    TEXT NOT NULL DEFAULT '',
    secret_tail   TEXT NOT NULL DEFAULT '',
    -- 私钥口令：SSH 不止"一个密码"——密码登录是一段，加密私钥还有一段口令
    passphrase_enc TEXT NOT NULL DEFAULT '',
    passphrase_tail TEXT NOT NULL DEFAULT '',
    workdir       TEXT NOT NULL DEFAULT '',
    is_default    INTEGER NOT NULL DEFAULT 0,
    status        TEXT NOT NULL DEFAULT 'unknown',  -- unknown | ok | fail
    message       TEXT NOT NULL DEFAULT '',
    last_check_at REAL NOT NULL DEFAULT 0,
    created_at    REAL NOT NULL,
    updated_at    REAL NOT NULL,
    UNIQUE(owner_id, host, port, username)
);
"""

_SECRET: bytes | None = None
_HOST_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._\-]{0,190}$")
_WORKDIR_RE = re.compile(r"^[A-Za-z0-9._~/\-]{0,200}$")
AUTH_KINDS = ("password", "key")


class NodeError(ValueError):
    """输入不合法或越权。消息面向用户，直接可展示。

    ``status`` 让接口层能区分「填错了」（400）与「不是你的」（403），
    而不是把所有失败都压成 400。
    """

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def _secret() -> bytes:
    global _SECRET
    if _SECRET is None:
        _SECRET = secretbox.load_key(accounts.ACCOUNTS_DIR / "gpu.key")
    return _SECRET


def init_db() -> None:
    with accounts._conn() as conn:  # noqa: SLF001
        conn.executescript(SCHEMA)
        # 旧库补列：passphrase 是后加的，不能靠删库重建
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(gpu_nodes)")}
        for col in ("passphrase_enc", "passphrase_tail"):
            if col not in cols:
                conn.execute(f"ALTER TABLE gpu_nodes ADD COLUMN {col} TEXT NOT NULL DEFAULT ''")
        conn.commit()


# ---------------------------------------------------------------------------
# 输入归一：用户多半是整行粘贴 AutoDL 给的 ssh 命令
# ---------------------------------------------------------------------------
def parse_ssh_command(text: str) -> tuple[str, int, str]:
    """从 ``ssh -p 41139 root@connect.bjb1.seetacloud.com`` 里取 (host, port, user)。

    也接受 ``root@host``、``host:41139``、纯 host。取不到的字段返回空/0，
    由调用方决定用表单里的值补。
    """
    s = (text or "").strip().strip("'\"")
    if not s:
        return "", 0, ""
    port = 0
    m = re.search(r"(?:^|\s)-p\s*(\d{1,5})(?:\s|$)", s)
    if m:
        port = int(m.group(1))
    m2 = re.search(r"([A-Za-z0-9._\-]+)@([A-Za-z0-9._\-]+)", s)
    user, host = (m2.group(1), m2.group(2)) if m2 else ("", "")
    if not host:
        token = s.split()[-1]
        if "@" in token:
            user, _, token = token.partition("@")
        if token.count(":") == 1:
            h, p = token.split(":", 1)
            if p.isdigit():
                host, port = h, int(p) or port
            else:
                host = token
        else:
            host = token
    return host, port, user


def _clean(data: dict[str, Any], uid: int, is_admin: bool, existing: dict | None) -> dict:
    """把表单字段归一成可落库的值；出错抛 NodeError（消息直接给用户看）。"""
    out: dict[str, Any] = {}
    base = existing or {}
    host, port, user = parse_ssh_command(str(data.get("ssh_command") or ""))
    host = str(data.get("host") or "").strip() or host or str(base.get("host") or "")
    port = int(data.get("port") or 0) or port or int(base.get("port") or 0) or 22
    user = (str(data.get("username") or "").strip() or user
            or str(base.get("username") or "") or "root")
    host = host.strip().lower()
    host = re.sub(r"^ssh://", "", host).rstrip("/")
    if "@" in host:                      # 有人把 user@host 填进了 host
        u2, _, h2 = host.partition("@")
        user = user or u2
        host = h2
    if not host:
        raise NodeError("需要 SSH 主机地址（AutoDL 实例详情里的 ssh_command 末尾那段）")
    if not _HOST_RE.match(host):
        raise NodeError("主机地址含不允许的字符，只填域名或 IP，不要带 ssh:// 或路径")
    if not (0 < port < 65536):
        raise NodeError("端口要在 1–65535 之间")
    if not re.match(r"^[A-Za-z0-9._\-]{1,64}$", user):
        raise NodeError("用户名不合法（AutoDL 一般是 root）")
    auth = str(data.get("auth") or (existing or {}).get("auth") or "password").strip().lower()
    if auth not in AUTH_KINDS:
        raise NodeError("认证方式只能是 password 或 key")
    workdir = str(data.get("workdir", base.get("workdir")) or "").strip()
    if workdir and not _WORKDIR_RE.match(workdir):
        raise NodeError("远端工作目录只能含字母、数字、._-~/（不能有空格）")
    name = str(data.get("name") or "").strip()[:60] or str(base.get("name") or "")
    if not name:
        name = host + (f":{port}" if port != 22 else "")
    shared = bool(data.get("shared", base.get("owner_id") == 0))
    if shared and not is_admin:
        raise NodeError("只有管理员能登记平台共享节点", status=403)
    # 管理员维护他人的节点时，凭据和默认设置仍属于原账号。
    owner_id = 0 if shared else (base.get("owner_id") or uid)
    out.update(host=host, port=port, username=user, auth=auth, workdir=workdir,
               name=name, owner_id=owner_id)

    secret = str(data.get("secret") or "").strip()
    if secret:
        out["secret_enc"] = secretbox.encrypt(_secret(), int(out["owner_id"]), secret)
        out["secret_tail"] = secret[-4:] if len(secret) >= 4 else "****"
    elif existing is None:
        raise NodeError("需要填 SSH 密码或私钥内容（AutoDL 实例详情里能看到）")
    elif auth != base["auth"] or owner_id != base["owner_id"]:
        raise NodeError("变更认证方式或共享范围时请重新输入登录凭据")
    # 私钥口令是可选的第二段凭据：只有加密私钥才需要
    passphrase = str(data.get("passphrase") or "").strip()
    if auth == "key" and passphrase:
        out["passphrase_enc"] = secretbox.encrypt(_secret(), int(out["owner_id"]), passphrase)
        out["passphrase_tail"] = passphrase[-4:] if len(passphrase) >= 4 else "****"
    elif existing and (auth != "key" or owner_id != base["owner_id"]):
        out.update(passphrase_enc="", passphrase_tail="")
    if data.get("is_default") is not None:
        out["is_default"] = 1 if data.get("is_default") else 0
    return out


# ---------------------------------------------------------------------------
# 读写
# ---------------------------------------------------------------------------
def _row(row) -> dict[str, Any]:
    return dict(row)


def _owner_name(conn, owner_id: int) -> str:
    if not owner_id:
        return "平台共享"
    r = conn.execute("SELECT nickname, phone_tail FROM users WHERE id=?", (owner_id,)).fetchone()
    if not r:
        return f"用户 {owner_id}"
    return (r["nickname"] or "") or ("用户 " + str(owner_id))


def _mask(row: dict[str, Any]) -> dict[str, Any]:
    row = dict(row)
    row.pop("secret_enc", None)
    row.pop("passphrase_enc", None)
    row.pop("enabled_flag", None)
    row["has_secret"] = bool(row.get("secret_tail"))
    row["secret_hint"] = ("****" + row["secret_tail"]) if row.get("secret_tail") else ""
    row["has_passphrase"] = bool(row.get("passphrase_tail"))
    row["passphrase_hint"] = ("****" + row["passphrase_tail"]) if row.get("passphrase_tail") else ""
    row["shared"] = int(row.get("owner_id") or 0) == 0
    row["is_default"] = bool(row.get("is_default"))
    return row


def list_nodes(uid: int, is_admin: bool = False, scope: str = "mine") -> list[dict[str, Any]]:
    """``scope=all`` 只对管理员生效；普通用户一律「自己的 + 共享」的组合。"""
    with accounts._conn() as conn:  # noqa: SLF001
        if is_admin and scope == "all":
            rows = conn.execute(
                "SELECT * FROM gpu_nodes ORDER BY owner_id=0 DESC, is_default DESC, id").fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM gpu_nodes WHERE owner_id IN (?, 0) "
                "ORDER BY owner_id=0, is_default DESC, id", (int(uid),)).fetchall()
        out = []
        for r in rows:
            d = _mask(_row(r))
            d["owner_name"] = _owner_name(conn, int(r["owner_id"]))
            # 前端按这个字段决定给不给「编辑 / 删除」：让它来自服务端，
            # 而不是前端拿 owner_id 与当前用户 id 比（那需要多传一份 uid）
            d["mine"] = int(r["owner_id"]) == int(uid)
            out.append(d)
        return out


def get(nid: int) -> dict[str, Any] | None:
    with accounts._conn() as conn:  # noqa: SLF001
        r = conn.execute("SELECT * FROM gpu_nodes WHERE id=?", (int(nid),)).fetchone()
    return _row(r) if r else None


def can_view(row: dict, uid: int, is_admin: bool) -> bool:
    return is_admin or int(row["owner_id"]) == 0 or int(row["owner_id"]) == int(uid)


def _assert_write(row: dict, uid: int, is_admin: bool) -> None:
    if is_admin:
        return
    if int(row["owner_id"]) == 0:
        raise NodeError("平台共享节点只有管理员能修改", status=403)
    if int(row["owner_id"]) != int(uid):
        raise NodeError("只能修改自己登记的节点", status=403)


def create(uid: int, is_admin: bool, data: dict[str, Any]) -> dict[str, Any]:
    """同一 owner 下 host:port:user 不重复——重复登记只会让人分不清该用哪台。"""
    clean = _clean(data, uid, is_admin, None)
    now = time.time()
    try:
        with accounts._conn() as conn:  # noqa: SLF001
            if clean.get("is_default"):
                conn.execute("UPDATE gpu_nodes SET is_default=0 WHERE owner_id=?", (clean["owner_id"],))
            cur = conn.execute(
                "INSERT INTO gpu_nodes(owner_id,name,host,port,username,auth,secret_enc,"
                "secret_tail,passphrase_enc,passphrase_tail,workdir,is_default,status,message,"
                "created_at,updated_at) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?, 'unknown','',?,?)",
                (clean["owner_id"], clean["name"], clean["host"], clean["port"],
                 clean["username"], clean["auth"], clean["secret_enc"],
                 clean["secret_tail"], clean.get("passphrase_enc", ""),
                 clean.get("passphrase_tail", ""), clean["workdir"],
                 clean.get("is_default", 0), now, now))
            nid = int(cur.lastrowid)
            conn.commit()
    except Exception as exc:  # sqlite3.IntegrityError 不该以 500 漏出去
        if "UNIQUE" in str(exc).upper():
            raise NodeError("这台机器已经登记过了（同一用户下 host+端口+用户名唯一）") from exc
        raise
    return _mask(get(nid) or {})


def update(nid: int, uid: int, is_admin: bool, data: dict[str, Any]) -> dict[str, Any]:
    row = get(nid)
    if not row:
        raise NodeError("没有这个节点")
    _assert_write(row, uid, is_admin)
    clean = _clean(data, uid, is_admin, row)
    if any(clean.get(k, row[k]) != row[k] for k in (
        "host", "port", "username", "auth", "secret_enc", "passphrase_enc", "workdir"
    )):
        clean.update(status="unknown", message="", last_check_at=0)
    if clean["owner_id"] != row["owner_id"]:
        clean.setdefault("is_default", 0)
    clean["updated_at"] = time.time()
    # 字段名均由 _clean 和上面的状态逻辑定义。
    sets = ", ".join(f"{key}=?" for key in clean)
    try:
        with accounts._conn() as conn:  # noqa: SLF001
            if clean.get("is_default"):
                conn.execute("UPDATE gpu_nodes SET is_default=0 WHERE owner_id=?", (clean["owner_id"],))
            conn.execute(f"UPDATE gpu_nodes SET {sets} WHERE id=?", (*clean.values(), nid))
            conn.commit()
    except Exception as exc:
        if "UNIQUE" in str(exc).upper():
            raise NodeError("这台机器已经登记过了（同一用户下 host+端口+用户名唯一）") from exc
        raise
    return _mask(get(nid) or {})


def delete(nid: int, uid: int, is_admin: bool) -> None:
    row = get(nid)
    if not row:
        raise NodeError("没有这个节点")
    _assert_write(row, uid, is_admin)
    with accounts._conn() as conn:  # noqa: SLF001
        conn.execute("DELETE FROM gpu_nodes WHERE id=?", (nid,))
        conn.commit()
    keyfile = accounts.ACCOUNTS_DIR / "gpu_keys" / f"{nid}.key"
    if keyfile.exists():
        try:
            keyfile.unlink()
        except OSError:
            pass


def set_default(nid: int, uid: int, is_admin: bool) -> dict[str, Any]:
    """默认节点按 owner 单独记：共享节点与个人节点各有一个默认，不互相顶掉。"""
    row = get(nid)
    if not row:
        raise NodeError("没有这个节点")
    if not can_view(row, uid, is_admin):
        raise NodeError("无权设置这个节点", status=403)
    owner = int(row["owner_id"])
    if owner == 0 and not is_admin:
        raise NodeError("平台共享节点只有管理员能设默认", status=403)
    with accounts._conn() as conn:  # noqa: SLF001
        conn.execute("UPDATE gpu_nodes SET is_default=0 WHERE owner_id=?", (owner,))
        conn.execute("UPDATE gpu_nodes SET is_default=1, updated_at=? WHERE id=?",
                     (time.time(), nid))
        conn.commit()
    return _mask(get(nid) or {})


def default_for(uid: int, is_admin: bool = False) -> dict[str, Any] | None:
    """优先用户自己的默认，其次平台共享的默认。"""
    with accounts._conn() as conn:  # noqa: SLF001
        r = conn.execute(
            "SELECT * FROM gpu_nodes WHERE is_default=1 AND owner_id IN (?, 0) "
            "ORDER BY owner_id=0, id LIMIT 1", (int(uid),)).fetchone()
    return _row(r) if r else None


# ---------------------------------------------------------------------------
# SSH：构造 runner、探活
# ---------------------------------------------------------------------------
def _write_key(nid: int, text: str) -> Path:
    p = accounts.ACCOUNTS_DIR / "gpu_keys" / f"{int(nid)}.key"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text if text.endswith("\n") else text + "\n", encoding="utf-8")
    try:
        import os

        os.chmod(p, 0o600)
    except OSError:
        pass
    return p


def runner_for(row: dict[str, Any]):
    """构造 SshRunner。凭据解不开时抛 NodeError（提示重新填写），不静默降级。"""
    if not row:
        raise NodeError("没有这个节点")
    from . import compute_service

    compute_service._ensure_paths()
    try:
        from medcompute import ssh_runner
    except ImportError as exc:  # pragma: no cover
        raise NodeError(f"SSH 执行模块不可用：{exc}") from exc

    secret = ""
    if row.get("secret_enc"):
        try:
            secret = secretbox.decrypt(_secret(), int(row["owner_id"]), row["secret_enc"])
        except ValueError as exc:
            raise NodeError("保存的凭据无法解密，请重新填写密码或私钥") from exc
    passphrase = ""
    if row.get("passphrase_enc"):
        try:
            passphrase = secretbox.decrypt(_secret(), int(row["owner_id"]), row["passphrase_enc"])
        except ValueError as exc:
            raise NodeError("保存的私钥口令无法解密，请重新填写") from exc
    keyfile = ""
    if row.get("auth") == "key":
        keyfile = str(_write_key(int(row["id"]), secret))
    # 私钥 + 口令：SshRunner 的 password 参数在带 keyfile 时就是口令
    # （plink 的 -pw 与 OpenSSH 的 sshpass 都吃这一路）
    return ssh_runner.SshRunner(
        host=row["host"], port=int(row["port"]), user=row["username"],
        password=passphrase if keyfile else secret, keyfile=keyfile)


def reveal(nid: int) -> dict[str, Any]:
    """管理员按需取明文凭据。只给「显示」按钮用，列表接口永远不带这段。"""
    row = get(nid)
    if not row:
        raise NodeError("没有这个节点")
    secret = ""
    if row.get("secret_enc"):
        try:
            secret = secretbox.decrypt(_secret(), int(row["owner_id"]), row["secret_enc"])
        except ValueError as exc:
            raise NodeError("保存的凭据无法解密，请让所有者重新填写") from exc
    passphrase = ""
    if row.get("passphrase_enc"):
        try:
            passphrase = secretbox.decrypt(_secret(), int(row["owner_id"]), row["passphrase_enc"])
        except ValueError:
            passphrase = ""
    return {"id": int(row["id"]), "name": row.get("name") or "",
            "auth": row.get("auth") or "password", "secret": secret,
            "passphrase": passphrase}


def check(nid: int) -> dict[str, Any]:
    """真连一次（``ssh ... echo``）。结果写回库——列表上直接能看到红/绿。"""
    row = get(nid)
    if not row:
        raise NodeError("没有这个节点")
    ok, msg = False, ""
    try:
        ok, msg = runner_for(row).ready()
    except NodeError as exc:
        msg = str(exc)
    except Exception as exc:  # noqa: BLE001 —— 探活失败不能 500
        msg = f"{type(exc).__name__}: {exc}"
    with accounts._conn() as conn:  # noqa: SLF001
        now = time.time()
        written = conn.execute("UPDATE gpu_nodes SET status=?, message=?, last_check_at=?, updated_at=? "
                               "WHERE id=? AND updated_at=?",
                               ("ok" if ok else "fail", (msg or "")[:400], now, now, nid, row["updated_at"]))
        if not written.rowcount:
            raise NodeError("测试期间节点已变化，请刷新后重新测试", status=409)
        conn.commit()
    return {"ok": bool(ok), "message": msg, "node": _mask(get(nid) or {})}


def ssh_client_available() -> bool:
    try:
        from . import compute_service

        compute_service._ensure_paths()
        from medcompute import ssh_runner

        return bool(ssh_runner.available())
    except Exception:  # noqa: BLE001
        return False


def adopt_open(row: dict) -> dict:
    """执行层用：把节点转成 place_* 字段，避免把密文带进任务记录。"""
    return {"node_id": int(row["id"]), "node_name": row.get("name") or row["host"],
            "node_host": row["host"], "node_port": int(row["port"])}
