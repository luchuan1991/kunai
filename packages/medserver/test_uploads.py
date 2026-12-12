"""分片上传自测：断点、校验、边界。

跑法::

    cd packages && python medserver/test_uploads.py
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from medserver.uploads import UploadError, UploadManager  # noqa: E402

PASSED = 0
FAILED: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    global PASSED
    if cond:
        PASSED += 1
        print(f"✓ {name}" + (f"（{detail}）" if detail else ""))
    else:
        FAILED.append(name)
        print(f"✗ {name} {detail}")


def raises(fn) -> str:
    try:
        fn()
    except UploadError as exc:
        return str(exc)
    return ""


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="kunai-upload-"))
    mgr = UploadManager(root=tmp)
    data = os.urandom(3000)
    digest = hashlib.sha256(data).hexdigest()
    chunk = 1024

    session = mgr.create("slide.svs", len(data), digest, chunk_size=chunk)
    check("建会话", session.total_chunks == 3, f"{session.total_chunks} 片")
    check("初始未完成", not session.done and session.received == [])

    view = mgr.put_chunk(session.id, 0, data[:chunk]).public_view()
    check("传第一片", view["received"] == [0] and not view["done"])

    msg = raises(lambda: mgr.complete(session.id))
    check("缺片时报出还差几片", "还差 2 片" in msg, msg)

    msg = raises(lambda: mgr.put_chunk(session.id, 0, data[:100]))
    check("中间片短了被拒", "长度不符" in msg, msg)

    msg = raises(lambda: mgr.put_chunk(session.id, 9, data[:chunk]))
    check("序号越界被拒", "越界" in msg, msg)

    msg = raises(lambda: mgr.put_chunk(session.id, 1, b""))
    check("空片被拒", "为空" in msg)

    mgr.put_chunk(session.id, 1, data[chunk:2 * chunk])
    mgr.put_chunk(session.id, 2, data[2 * chunk:])
    path, done = mgr.complete(session.id)
    check("合并成功", path.is_file() and path.stat().st_size == len(data),
          f"{path.stat().st_size} 字节")
    check("内容一致", hashlib.sha256(path.read_bytes()).hexdigest() == digest)
    check("会话标记完成", done.done)

    # 续传：重新打开会话应知道哪些片已到
    again = mgr.status(session.id)
    check("状态可恢复", len(again.received) == 3)

    # 校验不一致
    bad = mgr.create("bad.csv", 10, "0" * 64, chunk_size=1024)
    mgr.put_chunk(bad.id, 0, b"0123456789")
    msg = raises(lambda: mgr.complete(bad.id))
    check("校验不符被拒", "校验不一致" in msg, msg)
    check("校验失败不留半成品",
          not (tmp / bad.id / "final" / "bad.csv").exists())

    # 路径安全
    msg = raises(lambda: mgr.status("../etc"))
    check("非法会话 ID 被拒", "非法" in msg or "不存在" in msg, msg)
    hostile = mgr.create("../../evil.txt", 4, "", chunk_size=1024)
    check("文件名只取 basename", hostile.name == "evil.txt", hostile.name)

    # 超限
    msg = raises(lambda: mgr.create("huge.svs", 30 * 1024 ** 3))
    check("超上限被拒", "超出上限" in msg, msg)

    # 过期清理
    old = mgr.create("old.csv", 4, "", chunk_size=4)
    meta = tmp / old.id / "meta.json"
    raw = json.loads(meta.read_text(encoding="utf-8"))
    raw["created_at"] = time.time() - 48 * 3600
    meta.write_text(json.dumps(raw), encoding="utf-8")
    removed = mgr.sweep()
    check("过期会话被清理", removed >= 1 and not (tmp / old.id).exists(), f"清 {removed} 个")
    check("未过期会话保留", (tmp / session.id).exists())

    print(f"\n{PASSED} 通过，{len(FAILED)} 失败")
    if FAILED:
        print("失败项：" + "、".join(FAILED))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
