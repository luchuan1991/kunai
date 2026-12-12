"""代码浏览 API：前端「代码口」用它看 kunai_std 的目录与源码。

为什么只读且只开放 kunai_std
--------------------------
* 只读：页面上不允许改代码（改代码走编辑器 + git，避免线上热改导致不可复现）；
* 只开放 ``kunai_std/``：这是方法目录，路径白名单杜绝 ``../`` 读到病历或密钥。
"""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException, Query

from .. import gap_service

router = APIRouter(prefix="/api/code", tags=["code"])

ROOT = (Path(gap_service.REPO_ROOT) / "kunai_std").resolve()
ALLOWED = {".py", ".md", ".toml", ".yaml", ".yml", ".json", ".txt"}
MAX_CHARS = 200_000


def _safe(rel: str) -> Path:
    target = (ROOT / rel).resolve()
    if not str(target).startswith(str(ROOT)):
        raise HTTPException(403, "越界路径")
    return target


@router.get("/tree")
def tree(depth: int = Query(2, ge=1, le=4)):
    """两级目录树：目录带 py 文件数，前端按需展开。"""
    if not ROOT.exists():
        raise HTTPException(404, "kunai_std 目录不存在")

    def walk(d: Path, level: int):
        items = []
        try:
            entries = sorted(d.iterdir(), key=lambda p: (p.is_file(), p.name.lower()))
        except OSError:
            return items
        for p in entries:
            if p.name.startswith((".", "__pycache__")):
                continue
            if p.is_dir():
                node = {"type": "dir", "name": p.name, "path": str(p.relative_to(ROOT))}
                if level < depth:
                    node["children"] = walk(p, level + 1)
                node["py"] = sum(1 for _ in p.rglob("*.py"))
                items.append(node)
            elif p.suffix in ALLOWED:
                items.append({"type": "file", "name": p.name,
                              "path": str(p.relative_to(ROOT)),
                              "size": p.stat().st_size})
        return items

    return {"ok": True, "root": str(ROOT), "children": walk(ROOT, 1)}


@router.get("/file")
def file(path: str):
    p = _safe(path)
    if not p.exists() or not p.is_file():
        raise HTTPException(404, f"文件不存在：{path}")
    if p.suffix not in ALLOWED:
        raise HTTPException(403, f"不允许的文件类型：{p.suffix}")
    text = p.read_text(encoding="utf-8", errors="replace")
    truncated = len(text) > MAX_CHARS
    return {"ok": True, "path": str(p.relative_to(ROOT)), "size": p.stat().st_size,
            "text": text[:MAX_CHARS], "truncated": truncated,
            "lines": text.count("\n") + 1}
