"""多用户文件隔离：把上传与产物按 user_id 分目录，并校验磁盘配额。

为什么需要这一层
----------------
原来所有上传都落在 ``var/uploads/`` 一个平铺目录里，文件名是 `uuid.ext`。
看着"猜不到"，但有两个实际问题：

1. **越权下载**：``_resolve_upload(file_id)`` 只按 file_id 找文件，不校验归属。
   只要拿到（或猜到）别人的 12 位 hex，就能下载别人的原始临床表。
   12 位 hex 确实难猜，但"靠不可猜性做权限"是脆弱设计——链接一旦被转发
   （微信、邮件、工单截图）就失效了。
2. **配额无法执行**：套餐里有 ``disk_gb``（Free 10 / Plus 20 / Pro 50 …），
   但没有地方统计"某个用户用了多少"，限额形同虚设。一个人传满系统盘，
   所有人都挂。

目录布局
--------
::

    var/uploads/u<uid>/<file_id>.<ext>
    var/analysis/u<uid>/<run_id>/...

``u0`` 是匿名单用户期（本地自用）的数据，与之前兼容：老文件仍在
``var/uploads/`` 根下，读取时先查用户目录再回落根目录。

配额状态
--------
不建单独的表，每次按目录实际字节数统计（``du`` 级别的 os.walk）。
用户量在几十这个量级时，一次统计几十毫秒，比维护计数器的
"并发更新一致性"问题划算得多。
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path

from .config import UPLOADS_DIR

#: 匿名/历史数据目录。本地单用户期上传的文件都在这里。
LEGACY_UID = 0


def user_upload_dir(uid: int) -> Path:
    """该用户的上传目录（不保证已存在）。"""
    return UPLOADS_DIR / f"u{int(uid or 0)}"


def ensure_user_upload_dir(uid: int) -> Path:
    d = user_upload_dir(uid)
    d.mkdir(parents=True, exist_ok=True)
    return d


def cloud_dir(uid: int) -> Path:
    """用户主动保存的资料独立于临时上传区，按账号持久化。"""
    return UPLOADS_DIR.parent / "cloud" / f"u{int(uid)}"


def _dir_bytes(path: Path) -> int:
    total = 0
    if not path.exists():
        return 0
    for root, _dirs, files in os.walk(path):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
    return total


def usage_bytes(uid: int) -> int:
    """该用户已用字节数（上传 + 分析产物）。"""
    from .config import ANALYSIS_DIR

    return (_dir_bytes(user_upload_dir(uid)) + _dir_bytes(cloud_dir(uid))
            + _dir_bytes(ANALYSIS_DIR / f"u{int(uid or 0)}"))


def quota_bytes(uid: int) -> int:
    """该用户的套餐磁盘配额（字节）。取不到套餐时给 10 GB 兜底。"""
    try:
        from . import accounts

        user = accounts.get_user(int(uid or 0)) or {}
        plan = accounts.plan_by_code(user.get("plan") or "free") or {}
        gb = float(plan.get("disk_gb") or 10)
    except Exception:      # noqa: BLE001 账号库异常不该挡住上传
        gb = 10.0
    return int(gb * 1024 * 1024 * 1024)


def check_quota(uid: int, extra: int) -> None:
    """写入前校验配额。超了抛 ValueError（调用方转 413）。"""
    used = usage_bytes(uid)
    cap = quota_bytes(uid)
    if used + int(extra) > cap:
        raise ValueError(
            f"磁盘配额不足：已用 {used / 1048576:.1f} MB / "
            f"上限 {cap / 1048576:.0f} MB。请清理旧文件或升级套餐。")


def save_path(uid: int, file_id: str, suffix: str) -> Path:
    """上传文件的最终落盘路径（自动建目录）。"""
    return ensure_user_upload_dir(uid) / f"{file_id}{suffix}"


def find_upload(uid: int, file_id: str) -> Path | None:
    """按 file_id 在**该用户目录**内查找；找不到再回落历史平铺目录。

    回落顺序很关键：先查自己的，再查 legacy（uid=0 的本地历史数据）。
    legacy 数据只对 uid=0（本地匿名）和迁移后的管理员可见——
    普通用户查别人上传的文件会落到"不存在"，不会越权。
    """
    if len(file_id) == 12 and all(c in "0123456789abcdef" for c in file_id):
        folder = cloud_dir(uid) / file_id
        for suffix in (".csv", ".xlsx", ".xls"):
            table = folder / ("data" + suffix)
            if table.is_file():
                return table
    own = user_upload_dir(uid)
    if own.is_dir():
        hits = sorted(own.glob(f"{file_id}.*"))
        if hits:
            return hits[0]
    if int(uid or 0) == LEGACY_UID:
        hits = sorted(UPLOADS_DIR.glob(f"{file_id}.*"))
        if hits and hits[0].is_file():
            return hits[0]
    return None


def migrate_legacy(uid: int = LEGACY_UID) -> dict:
    """把 var/uploads 根下的平铺文件挪进 u<uid>/（一次性）。

    幂等：已经挪过的文件不在根下，重复调用什么都不做。
    """
    if not UPLOADS_DIR.is_dir():
        return {"moved": 0}
    target = ensure_user_upload_dir(uid)
    moved = 0
    for p in UPLOADS_DIR.iterdir():
        if not p.is_file():
            continue
        if p.name.startswith("."):
            continue
        try:
            shutil.move(str(p), str(target / p.name))
            moved += 1
        except OSError:
            pass
    return {"moved": moved}
