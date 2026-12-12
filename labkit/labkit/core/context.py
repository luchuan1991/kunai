"""产物目录与运行上下文.

约定每个 run 一个独立目录:
  work/<run_id>/
    ├─ logs/            每个节点的 stdout/stderr
    ├─ artifacts/       正式产物 (图/表/稿)
    ├─ scratch/         中间文件, 可随时清理
    └─ manifest.json    产物清单 (可脱离数据库阅读)
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


def sha256_file(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


@dataclass
class RunContext:
    """传给每个任务函数的上下文.

    任务函数签名统一为 fn(ctx: RunContext) -> dict, 返回值会被序列化进数据库.
    这样任何任务都不需要自己去拼路径, 也不需要关心 run_id.
    """

    run_id: str
    node_id: str
    workdir: Path
    scratch: Path
    artifacts: Path
    logs: Path
    params: dict[str, Any] = field(default_factory=dict)

    # 记录由本节点产生的产物, 用于 manifest 与数据库双写
    _produced: list[dict[str, Any]] = field(default_factory=list, repr=False)

    @classmethod
    def create(cls, run_id: str, node_id: str, root: Path,
               params: dict[str, Any] | None = None) -> "RunContext":
        workdir = root / run_id
        for sub in ("logs", "artifacts", "scratch"):
            (workdir / sub).mkdir(parents=True, exist_ok=True)
        return cls(
            run_id=run_id,
            node_id=node_id,
            workdir=workdir,
            scratch=workdir / "scratch",
            artifacts=workdir / "artifacts",
            logs=workdir / "logs",
            params=params or {},
        )

    # ---------- 产物登记 ----------

    def produce(self, name: str, content: str | bytes | None = None,
                kind: str = "") -> Path:
        """在 artifacts/ 下创建产物文件.

        传 content 则写入; 不传则只登记已有文件 (例如绘图库自己写盘).
        """
        path = self.artifacts / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if content is not None:
            mode = "wb" if isinstance(content, bytes) else "w"
            kwargs = {} if isinstance(content, bytes) else {"encoding": "utf-8"}
            with open(path, mode, **kwargs) as f:  # type: ignore[arg-type]
                f.write(content)  # type: ignore[arg-type]
        self._produced.append(self._describe(path, kind))
        return path

    def adopt(self, path: str | Path, kind: str = "") -> Path:
        """登记一个已存在的文件作为产物."""
        p = Path(path)
        self._produced.append(self._describe(p, kind))
        return p

    def _describe(self, path: Path, kind: str) -> dict[str, Any]:
        return {
            "path": str(path),
            "name": path.name,
            "kind": kind,
            "bytes": path.stat().st_size if path.exists() else 0,
            "sha256": sha256_file(path) if path.exists() else "",
        }

    @property
    def produced(self) -> list[dict[str, Any]]:
        return list(self._produced)

    def write_manifest(self, extra: dict[str, Any] | None = None) -> Path:
        """把本节点产物写进 run 级 manifest, 供脱离数据库查阅."""
        mf_path = self.workdir / "manifest.json"
        data: dict[str, Any] = {"run_id": self.run_id, "nodes": {}}
        if mf_path.exists():
            try:
                data = json.loads(mf_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                pass
        data.setdefault("nodes", {})[self.node_id] = {
            "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "artifacts": self.produced,
            **(extra or {}),
        }
        mf_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        return mf_path


def atomic_write(path: Path, content: str) -> None:
    """先写临时文件再 rename, 避免长任务中断时留下半个文件."""
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_text(content, encoding="utf-8")
    os.replace(tmp, path)
