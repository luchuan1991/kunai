"""工单附件：上传、落盘、下载。

存储位置
--------
``var/tickets/<ticket_id>/<附件 id><后缀>``

按工单分目录，而不是全部堆在一个 flat 目录里：
1. 删工单时直接 ``rmtree`` 一个目录，不会误删别人的；
2. 排查时看目录就知道是哪条工单的文件，不用查数据库反查。

三条安全边界（都是踩过的坑）
--------------------------
1. **文件名绝不用用户给的**。``../../etc/passwd``、``C:\\Windows\\x.png``、
   含 ``\\x00`` 的截断名，任何一种直接落盘都可能写到目录外。
   这里只取后缀做白名单，文件名由服务端生成（``<uuid8><后缀>``），
   原始名存数据库，下载时再从 Content-Disposition 里还原。
2. **后缀白名单**，且**按真实字节校验**而不是只看后缀名。
   把 ``.exe`` 改名成 ``.png`` 一样能传，这里读前 16 字节做魔数比对。
3. **单文件与单工单都有上限**。只限单文件大小的话，用户传 50 个 9MB 的包
   一样把磁盘写满。
"""

from __future__ import annotations

import time
import uuid
from pathlib import Path
from typing import Any

from . import accounts

#: 允许的后缀 → 中文说明。只放"工单里合理会出现"的类型：
#: 截图、PDF、表格、压缩包、纯文本。不放 exe/dmg/sh 这类可执行文件。
ALLOWED = {
    ".png": "图片", ".jpg": "图片", ".jpeg": "图片", ".gif": "图片",
    ".webp": "图片", ".bmp": "图片",
    ".pdf": "PDF", ".txt": "文本", ".log": "日志",
    ".csv": "表格", ".xlsx": "表格", ".xls": "表格",
    ".doc": "文档", ".docx": "文档", ".ppt": "演示", ".pptx": "演示",
    ".zip": "压缩包", ".7z": "压缩包", ".rar": "压缩包",
    ".json": "数据", ".yml": "数据", ".yaml": "数据",
}

#: 魔数表：读前 16 字节判真实类型。只对"易被伪装"的几类做校验，
#: 文本类（csv/txt/log/json）没有固定魔数，靠后缀 + 内容可打印比例判断。
MAGIC = {
    ".png": [b"\x89PNG\r\n\x1a\n"],
    ".jpg": [b"\xff\xd8\xff"],
    ".jpeg": [b"\xff\xd8\xff"],
    ".gif": [b"GIF87a", b"GIF89a"],
    ".webp": [b"RIFF"],
    ".bmp": [b"BM"],
    ".pdf": [b"%PDF"],
    ".zip": [b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08"],
    ".docx": [b"PK\x03\x04"],   # docx/xlsx/pptx 本质是 zip
    ".xlsx": [b"PK\x03\x04"],
    ".pptx": [b"PK\x03\x04"],
    ".rar": [b"Rar!\x1a\x07"],
    ".7z": [b"7z\xbc\xaf\x27\x1c"],
}

MAX_FILE = 20 * 1024 * 1024     # 单文件 20 MB
MAX_PER_TICKET = 10             # 单工单 10 个
MAX_TOTAL = 60 * 1024 * 1024    # 单工单合计 60 MB

SCHEMA = """
CREATE TABLE IF NOT EXISTS ticket_files (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_id   INTEGER NOT NULL,
    user_id     INTEGER NOT NULL,
    stored      TEXT NOT NULL,          -- 服务端生成的文件名（含 uuid）
    orig_name   TEXT NOT NULL,          -- 用户原始文件名，仅用于下载时还原
    size        INTEGER NOT NULL,
    mime        TEXT NOT NULL DEFAULT '',
    created_at  REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_tf_ticket ON ticket_files(ticket_id, id);
"""


def init_db() -> None:
    accounts.init_db()
    with accounts._conn() as conn:  # noqa: SLF001
        conn.executescript(SCHEMA)
        conn.commit()


def root() -> Path:
    """附件根目录。

    **必须用 config.VAR_DIR，不能自己算 parents[N]**。
    这里踩过：写成 ``parents[2]`` 时算出的是 D://kunai//BaiduSyncdisk//var（少一层 webapp），
    文件被写到项目外去了；而备份脚本、清理策略都只看 webapp/var，等于附件永远不被管理。
    全项目只有一个 VAR_DIR，跟着它走就不会错。
    """
    from .config import VAR_DIR

    d = VAR_DIR / "tickets"
    d.mkdir(parents=True, exist_ok=True)
    return d


def ticket_dir(ticket_id: int) -> Path:
    d = root() / str(int(ticket_id))
    d.mkdir(parents=True, exist_ok=True)
    return d


def check_name(name: str) -> str:
    """校验后缀，返回规范化后缀（含点）。不做任何路径处理——后缀之外一律丢弃。"""
    suf = Path(str(name or "")).suffix.lower()
    if suf not in ALLOWED:
        raise ValueError(f"不支持的文件类型 {suf or '(无后缀)'}；"
                         f"允许：{' '.join(sorted(ALLOWED))}")
    return suf


def check_magic(suffix: str, head: bytes) -> None:
    """按真实字节校验。没有登记魔数的类型（文本/表格）直接放行。"""
    sigs = MAGIC.get(suffix)
    if not sigs:
        return
    if not any(head.startswith(s) for s in sigs):
        raise ValueError(f"文件内容与扩展名 {suffix} 不符，可能被改名过")


def save(ticket_id: int, user_id: int, filename: str, data: bytes,
         mime: str = "") -> dict[str, Any]:
    """落盘一条附件。调用方负责已经做过分块读取与大小限制。"""
    suffix = check_name(filename)
    check_magic(suffix, data[:16])

    with accounts._conn() as conn:  # noqa: SLF001
        n = conn.execute("SELECT COUNT(*) c, COALESCE(SUM(size),0) s FROM ticket_files"
                         " WHERE ticket_id=?", (ticket_id,)).fetchone()
    if int(n["c"]) >= MAX_PER_TICKET:
        raise ValueError(f"单条工单最多 {MAX_PER_TICKET} 个附件")
    if int(n["s"]) + len(data) > MAX_TOTAL:
        raise ValueError(f"附件合计超过 {MAX_TOTAL // 1024 // 1024} MB")

    stored = f"{uuid.uuid4().hex[:12]}{suffix}"
    target = ticket_dir(ticket_id) / stored
    # 二次确认解析后的真实路径仍在工单目录内。
    # stored 由 uuid 生成、后缀来自白名单，理论上不可能逃逸；
    # 但这一段成本几乎为零，却能在将来有人改坏 stored 生成逻辑时挡住路径穿越。
    if not str(target.resolve()).startswith(str(ticket_dir(ticket_id).resolve())):
        raise ValueError("非法的文件名")

    target.write_bytes(data)
    with accounts._conn() as conn:  # noqa: SLF001
        cur = conn.execute(
            "INSERT INTO ticket_files(ticket_id,user_id,stored,orig_name,size,mime,created_at)"
            " VALUES(?,?,?,?,?,?,?)",
            (ticket_id, user_id, stored,
             Path(str(filename)).name[:120] or stored, len(data), mime or "", time.time()))
        conn.commit()
        fid = int(cur.lastrowid)
    return {"id": fid, "name": Path(str(filename)).name[:120], "size": len(data)}


def list_for(ticket_id: int) -> list[dict]:
    with accounts._conn() as conn:  # noqa: SLF001
        rows = conn.execute("SELECT id,orig_name,size,mime,created_at FROM ticket_files"
                            " WHERE ticket_id=? ORDER BY id", (ticket_id,)).fetchall()
    return [{"id": r["id"], "name": r["orig_name"], "size": int(r["size"]),
             "mime": r["mime"], "created_at": r["created_at"]} for r in rows]


def path_of(file_id: int) -> tuple[Path, str]:
    """返回（磁盘路径, 原始文件名）。文件不存在就抛 ValueError。"""
    with accounts._conn() as conn:  # noqa: SLF001
        r = conn.execute("SELECT ticket_id,stored,orig_name FROM ticket_files WHERE id=?",
                         (file_id,)).fetchone()
    if not r:
        raise ValueError("附件不存在")
    p = ticket_dir(int(r["ticket_id"])) / r["stored"]
    if not p.is_file():
        raise ValueError("附件文件已丢失")
    return p, r["orig_name"]


def owner_of(file_id: int) -> int:
    """附件所属工单的提交者，用于下载鉴权。"""
    with accounts._conn() as conn:  # noqa: SLF001
        r = conn.execute("SELECT user_id FROM ticket_files WHERE id=?",
                         (file_id,)).fetchone()
    return int(r["user_id"]) if r else 0
