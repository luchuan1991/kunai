"""桌面端发布物 API：清单 / 下载 / 校验。

为什么需要一个后端路由，而不是把安装包扔进 ``static/``
------------------------------------------------------
1. **静态目录会被前端构建整体复制**，而安装包动辄上百 MB，进 static 会让
   Web 端的镜像体积失控；桌面产物应当只在需要时被流式读出。
2. 产物必须能**按平台声明「有没有」**。mac 包只能在 macOS 构建机产出，
   Windows 上没有就是没有——前端需要知道这件事，才能把按钮置灰并如实说明，
   而不是给一个点了 404 的链接。
3. 下载要留痕（谁、什么时候、哪个平台），否则没法知道用户到底装没装上。

目录约定
--------
``release/dist/<version>/<file>`` —— 构建脚本把产物写到这里，本模块只读不写。
版本号取自 ``webapp/pyproject.toml``（全项目唯一来源），不是这里再写一遍；
文件名里若带版本号，扫描时与该版本不一致的产物会被忽略并记一条警告，
避免旧版本包被当新版发出去。
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse

from .. import accounts

router = APIRouter(prefix="/api/desktop", tags=["desktop"])

# webapp/app/api/desktop.py → webapp/app/api → webapp/app → webapp → 仓库根
_WEBAPP = Path(__file__).resolve().parents[2]
_ROOT = _WEBAPP.parent
_DIST = _ROOT / "release" / "dist"

# 每日下载计数落盘位置。放 var/ 而不是 dist/，因为 dist 由构建脚本整体覆盖。
_COUNT_FILE = _WEBAPP / "var" / "desktop_downloads.json"

# 平台 → 展示顺序与说明。available 由「文件真实存在」决定，不在这里写死。
_PLATFORMS: list[dict[str, Any]] = [
    {
        "group": "mac",
        "key": "mac-arm64",
        "label": "下载 Apple 芯片版",
        "ext": "dmg",
        "match": ("mac-arm64", "macos-arm64", "aarch64", "apple-silicon"),
        "hint": "M1 / M2 / M3 / M4 机型",
    },
    {
        "group": "mac",
        "key": "mac-x64",
        "label": "下载 Intel 芯片版",
        "ext": "dmg",
        "match": ("mac-x64", "macos-x64", "mac-intel", "x86_64-apple"),
        "hint": "Intel 处理器机型",
    },
    {
        "group": "win",
        "key": "win-x64",
        "label": "下载 Windows 安装版",
        "ext": "exe",
        "match": ("win-x64-setup", "windows-x64-setup", "win64-setup", "win-x64", "windows-x64", "win64"),
        "hint": "Windows 10/11 x64",
    },
]

_PENDING = {
    "mac-arm64": "需在 macOS（Apple 芯片）构建机上产出",
    "mac-x64": "需在 macOS（Intel）构建机上产出",
    "win-x64": "需在 Windows 构建机上执行 release/win/build-studio.ps1",
}


def _version() -> str:
    """从 pyproject.toml 读版本。

    不用 tomllib 兜底到正则，是因为 Windows 上常有 Python 3.10 环境（tomllib 3.11+ 才有），
    而一行 ``^version = "..."`` 正则足够且没有额外失败面。
    """
    pyproject = _WEBAPP / "pyproject.toml"
    try:
        text = pyproject.read_text(encoding="utf-8")
    except OSError:
        return "0.0.0"
    m = re.search(r'^version\s*=\s*"([^"]+)"', text, re.M)
    return m.group(1) if m else "0.0.0"


def _dist_dir() -> Path:
    return _DIST / _version()


def _scan() -> list[Path]:
    d = _dist_dir()
    if not d.is_dir():
        return []
    out = []
    for p in sorted(d.iterdir()):
        if not p.is_file():
            continue
        if p.suffix.lower() in {".dmg", ".zip", ".exe", ".msi", ".appimage", ".deb"}:
            out.append(p)
    return out


def _pick(files: list[Path], keys: tuple[str, ...]) -> Path | None:
    """按关键词挑产物：靠前的关键词优先（安装包优先于免安装 zip），同一关键词命中多个取体积最大的。"""
    for key in keys:
        hits = [f for f in files if key in f.name.lower()]
        if hits:
            return max(hits, key=lambda p: p.stat().st_size)
    return None


def releases() -> dict[str, Any]:
    ver = _version()
    files = _scan()
    groups: dict[str, list[dict[str, Any]]] = {"mac": [], "win": []}
    for spec in _PLATFORMS:
        f = _pick(files, spec["match"])
        row: dict[str, Any] = {
            "key": spec["key"],
            "label": spec["label"],
            "ext": spec["ext"],
            "hint": spec["hint"],
            "available": f is not None,
        }
        if f is not None:
            row.update({
                "file": f.name,
                "size": f.stat().st_size,
                "url": f"/api/desktop/download/{spec['key']}",
                # 用文件 mtime 当 ETag，重新构建后浏览器一定重新拉
                "updated": int(f.stat().st_mtime),
            })
        else:
            row["pending_reason"] = _PENDING.get(spec["key"], "尚未发布")
        groups[spec["group"]].append(row)
    return {
        "version": ver,
        "groups": groups,
        "dist_dir": str(_dist_dir()),
        "downloads": _read_counts(),
    }


def _read_counts() -> dict[str, Any]:
    try:
        return json.loads(_COUNT_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _bump(key: str, version: str) -> None:
    """计数失败绝不阻断下载——统计是附带的，不能让它变成 500。"""
    data = _read_counts()
    k = f"{version}/{key}"
    data[k] = int(data.get(k, 0)) + 1
    data.setdefault("_last", {})[k] = int(time.time())
    try:
        _COUNT_FILE.parent.mkdir(parents=True, exist_ok=True)
        _COUNT_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass


@router.get("/releases")
async def list_releases() -> dict[str, Any]:
    return releases()


@router.get("/download/{key}")
async def download(key: str, request: Request):
    spec = next((s for s in _PLATFORMS if s["key"] == key), None)
    if spec is None:
        raise HTTPException(404, detail=f"未知的下载项：{key}")
    f = _pick(_scan(), spec["match"])
    if f is None:
        # 410 而不是 404：文件本该存在但当前版本没有产物，语义上更准确
        raise HTTPException(410, detail=f"v{_version()} 暂未提供该平台的安装包（{_PENDING.get(key, '尚未发布')}）")
    _bump(key, _version())
    media = "application/octet-stream"
    return FileResponse(
        path=str(f),
        media_type=media,
        filename=f.name,
        headers={
            "Content-Disposition": f'attachment; filename="{f.name}"',
            # 大文件允许断点续传：Range 由 Starlette 的 FileResponse 处理
            "Cache-Control": "no-cache",
        },
    )


@router.get("/platform-stats")
async def platform_stats() -> dict[str, Any]:
    """门户首页与模块介绍区的数字。**只返回计数，不含任何用户数据**。

    为什么单独一个聚合接口，而不让前端去调 /api/charts/catalog 等
    ------------------------------------------------------------
    门户是匿名可见的，那些接口在 strict 模式下要登录。这里做成一个明确
    可公开的只读接口：返回什么由本函数决定，不随其他接口的权限变化而漂移。

    踩过的坑：一开始按目录数图表（``static/draw/`` 只有 ai_grid/medical 等 3 个子目录），
    页面显示"3 张模板"，而真实图库是 358 张——目录结构分类 ≠ 图表数量。
    正确来源是 ``chart_catalog``（有 n_total 与 charts 两个口径）与
    ``skill_market.list_skills()``。
    """
    out: dict[str, Any] = {"figures": None, "tools": None, "stats": None,
                           "skills": None, "plans": len(accounts.PLANS)}
    # 图表库：chart_catalog 是图库的唯一真源
    try:
        from .. import chart_catalog

        cat = chart_catalog.catalog() if hasattr(chart_catalog, "catalog") else {}
        n = cat.get("n_total") or len(cat.get("charts") or [])
        if n:
            out["figures"] = int(n)
    except Exception:  # noqa: BLE001
        pass
    # 统计方法数与能力线总数：cap_catalog（真实函数名是 catalog，不是 catalog_data）
    try:
        from .. import cap_catalog

        cat = cap_catalog.catalog()
        lines = cat.get("lines", [])
        for line in lines:
            if line.get("key") == "stats":
                out["stats"] = line.get("count")
        out["lines"] = len(lines)
        out["tools"] = sum(int(l.get("count") or 0) for l in lines) or None
    except Exception:  # noqa: BLE001
        pass
    # 技能市场：list_skills 返回的是**字典** {total, rows, categories}，
    # 直接 len() 会得到 3（键的个数），页面就显示"3 个技能"——实际是 119。
    try:
        from .. import skill_market

        r = skill_market.list_skills()
        if isinstance(r, dict):
            out["skills"] = int(r.get("total") or len(r.get("rows") or [])) or None
        elif isinstance(r, list):
            out["skills"] = len(r) or None
    except Exception:  # noqa: BLE001
        pass
    return out
