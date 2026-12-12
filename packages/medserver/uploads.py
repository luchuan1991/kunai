"""大文件分片上传：把 GB 级切片从浏览器/桌面壳搬进本地后端。

为什么不直接 POST 一整个文件
----------------------------
1. 浏览器 `fetch` 传 2 GB 需要把整个文件读进内存，页面会先崩
2. 家宽上传 2 GB 要半小时，中途断一次全部重来，医生不会重试第二次
3. 单请求体太大时反代和本地服务都容易踩到大小限制

所以走 S3 那套：建会话 → 逐片上传 → 合并校验。断在哪片就补哪片。

安全边界
--------
- 文件名只取 basename，不信任客户端给的路径
- 合并前校验 sha256，不符即失败（网络截断、前端 bug 都能抓出来）
- 会话目录 24 小时过期自动清理，防止半截文件占满磁盘
"""
from __future__ import annotations

import hashlib
import json
import os
import secrets
import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path

#: 单片大小。8 MB 是浏览器与本地服务都舒服的量级，1 GB 约 128 次请求
CHUNK_SIZE = 8 * 1024 ** 2
#: 单文件上限。病理切片最大常见 4-8 GB，留一倍冗余
MAX_FILE_BYTES = 20 * 1024 ** 3
#: 会话寿命。够慢速网络传完，又不至于长期占盘
SESSION_TTL = 24 * 3600


class UploadError(RuntimeError):
    """上传失败。message 面向用户。"""


def uploads_root() -> Path:
    root = Path(os.getenv("KUNAI_UPLOADS_DIR") or (Path.home() / ".kunai" / "uploads"))
    root.mkdir(parents=True, exist_ok=True)
    return root


@dataclass
class UploadSession:
    id: str
    name: str
    size: int
    sha256: str
    chunk_size: int = CHUNK_SIZE
    created_at: float = field(default_factory=time.time)
    received: list[int] = field(default_factory=list)

    @property
    def total_chunks(self) -> int:
        if self.size <= 0:
            return 1
        return (self.size + self.chunk_size - 1) // self.chunk_size

    @property
    def done(self) -> bool:
        return len(self.received) >= self.total_chunks

    def public_view(self) -> dict:
        return {
            "upload_id": self.id,
            "name": self.name,
            "size": self.size,
            "chunk_size": self.chunk_size,
            "total_chunks": self.total_chunks,
            "received": sorted(set(self.received)),
            "done": self.done,
        }


class UploadManager:
    def __init__(self, root: Path | None = None) -> None:
        self.root = root or uploads_root()

    # -- 路径 --------------------------------------------------------------
    def _dir(self, upload_id: str) -> Path:
        # 只允许我们自己生成的 id，避免 ../ 穿越
        if not upload_id or not all(c.isalnum() or c in "-_" for c in upload_id):
            raise UploadError("上传会话 ID 非法")
        return self.root / upload_id

    def _meta_path(self, upload_id: str) -> Path:
        return self._dir(upload_id) / "meta.json"

    def _load(self, upload_id: str) -> UploadSession:
        path = self._meta_path(upload_id)
        if not path.exists():
            raise UploadError("上传会话不存在或已过期，请重新开始")
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except ValueError as exc:
            raise UploadError("上传会话文件损坏，请重新开始") from exc
        return UploadSession(**raw)

    def _save(self, session: UploadSession) -> None:
        path = self._meta_path(session.id)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(session.__dict__, ensure_ascii=False), encoding="utf-8")

    # -- 对外 --------------------------------------------------------------
    def create(self, name: str, size: int, sha256: str = "",
               chunk_size: int = CHUNK_SIZE) -> UploadSession:
        safe = Path(name).name or "unnamed"
        if size < 0 or size > MAX_FILE_BYTES:
            raise UploadError(
                f"文件大小 {size / 1e9:.1f} GB 超出上限 "
                f"{MAX_FILE_BYTES / 1e9:.0f} GB，请先裁切或抽样"
            )
        session = UploadSession(
            id="up_" + secrets.token_hex(6), name=safe, size=size,
            sha256=sha256.lower(), chunk_size=max(1, chunk_size),
        )
        (self._dir(session.id) / "parts").mkdir(parents=True, exist_ok=True)
        self._save(session)
        return session

    def status(self, upload_id: str) -> UploadSession:
        return self._load(upload_id)

    def put_chunk(self, upload_id: str, index: int, data: bytes) -> UploadSession:
        session = self._load(upload_id)
        if index < 0 or index >= session.total_chunks:
            raise UploadError(f"分片序号越界：{index}（共 {session.total_chunks} 片）")
        if len(data) == 0:
            raise UploadError("分片内容为空")
        if len(data) > session.chunk_size:
            raise UploadError(f"分片超过约定大小 {session.chunk_size} 字节")

        # 末片可以短，中间片必须满，否则合并后文件会错位
        if index < session.total_chunks - 1 and len(data) != session.chunk_size:
            raise UploadError("非末片长度不符，请检查前端切片逻辑")

        part = self._dir(upload_id) / "parts" / f"{index:06d}.part"
        part.write_bytes(data)
        if index not in session.received:
            session.received.append(index)
        self._save(session)
        return session

    def complete(self, upload_id: str) -> tuple[Path, UploadSession]:
        session = self._load(upload_id)
        missing = [i for i in range(session.total_chunks) if i not in session.received]
        if missing:
            raise UploadError(
                f"还差 {len(missing)} 片没传（第 {missing[0]} 片起），请继续上传"
            )

        base = self._dir(upload_id)
        target = base / "final" / session.name
        target.parent.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256()
        with target.open("wb") as out:
            for i in range(session.total_chunks):
                chunk = (base / "parts" / f"{i:06d}.part").read_bytes()
                digest.update(chunk)
                out.write(chunk)

        actual = digest.hexdigest()
        if session.sha256 and actual != session.sha256:
            target.unlink(missing_ok=True)
            raise UploadError(
                "合并后校验不一致，文件可能在传输中损坏。请重新上传"
            )
        session.sha256 = actual
        self._save(session)
        return target, session

    def cleanup(self, upload_id: str) -> None:
        shutil.rmtree(self._dir(upload_id), ignore_errors=True)

    def sweep(self, ttl: int = SESSION_TTL) -> int:
        """清理过期会话，返回清掉的数量。启动时跑一次即可。"""
        now = time.time()
        removed = 0
        for path in self.root.iterdir():
            if not path.is_dir():
                continue
            meta = path / "meta.json"
            try:
                created = json.loads(meta.read_text(encoding="utf-8")).get(
                    "created_at", 0)
            except (OSError, ValueError):
                created = 0
            if now - float(created or 0) > ttl:
                shutil.rmtree(path, ignore_errors=True)
                removed += 1
        return removed


MANAGER = UploadManager()
