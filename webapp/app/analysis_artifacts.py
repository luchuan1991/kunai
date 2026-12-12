"""分析工作台产物管理：清单构建 / 单文件解析 / zip 打包 / 14 天惰性清理。

产物目录约定：每次运行一个独立目录 ``var/analysis/<run_id>/``，``manifest.json``
是唯一产物清单源；下载路径解析在此统一拦截目录穿越。
"""

from __future__ import annotations

import json
import os
import shutil
import time
import zipfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Optional

from .config import ANALYSIS_DIR, RETENTION_DAYS, UPLOADS_DIR

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".svg", ".gif", ".webp"}
TABLE_EXTS = {".xlsx", ".xls", ".csv", ".tsv"}
REPORT_EXTS = {".docx", ".html", ".htm", ".pdf"}

# 不参与产物扫描/打包的元数据文件（spec.json 内含上传文件绝对路径，不得打包外泄；
# provenance.json 为去标识化溯源快照，仅供 API 读取，同样不参与 zip/下载）。
_META_NAMES = {"manifest.json", "spec.json", "provenance.json"}


@dataclass
class Artifact:
    """单个分析产物。path 为绝对路径；kind ∈ table|image|report。"""

    name: str
    kind: str
    path: str
    size: int = 0


def artifact_dict(a: Artifact, task_id: Optional[str] = None) -> dict[str, Any]:
    """把 Artifact 转成对外产物条目；只暴露相对 url，不暴露本机绝对路径。"""
    url = f"/api/workbench/artifact/{task_id}/{a.name}" if task_id else None
    return {"name": a.name, "kind": a.kind, "url": url, "size": a.size}


def infer_kind(name: str) -> str:
    ext = Path(name).suffix.lower()
    if ext in IMAGE_EXTS:
        return "image"
    if ext in TABLE_EXTS:
        return "table"
    if ext in REPORT_EXTS:
        return "report"
    return "report"


def _safe_run_dir(task_id: str) -> Path:
    """把 run id 解析为产物目录，拒绝目录穿越。

    多用户后产物布局是 ``ANALYSIS_DIR/u<uid>/<run_id>``。这里按「先找新布局、
    再回落老布局」的顺序解析：老数据（单用户期）直接放在 ANALYSIS_DIR 根下，
    迁移期两种都要能读，否则升级后历史结果全部打不开。

    run id 只有 12 位 hex，跨用户撞上的概率可忽略；即便如此，
    上层调用仍应用 :func:`owned_run_dir` 校验归属后再返回内容。
    """
    if not task_id or any(ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-" for ch in task_id):
        raise ValueError(f"非法任务 ID: {task_id!r}")
    direct = ANALYSIS_DIR / task_id
    if direct.is_dir():
        return direct
    # 新布局：在 u*/ 下找
    if ANALYSIS_DIR.is_dir():
        for sub in ANALYSIS_DIR.iterdir():
            if sub.is_dir() and sub.name.startswith("u"):
                cand = sub / task_id
                if cand.is_dir():
                    return cand
    return direct        # 不存在时返回预期路径，由调用方判断 is_dir()


def owned_run_dir(task_id: str, uid: int = 0) -> Path:
    """带归属校验的产物目录。

    找不到或不属于该用户时抛 ValueError —— 调用方统一转 404，
    不暴露"这个 run 存在但不属于你"。
    """
    path = _safe_run_dir(task_id)
    if not path.is_dir():
        raise ValueError(f"结果不存在或已被清理: {task_id}")
    parent = path.parent
    if parent.name.startswith("u") and parent.name[1:].isdigit():
        if int(parent.name[1:]) != int(uid or 0):
            raise ValueError(f"结果不存在或已被清理: {task_id}")
    elif int(uid or 0) != 0:
        # 老布局（根目录下）只属于匿名单用户期，普通账号无权读
        raise ValueError(f"结果不存在或已被清理: {task_id}")
    return path


def write_manifest(
    out_dir: str | Path,
    artifacts: list[Artifact],
    params: Optional[dict[str, Any]] = None,
    status: str = "completed",
    elapsed: float = 0.0,
    stdout: Optional[list[str]] = None,
    stderr: Optional[list[str]] = None,
    message: str = "",
) -> dict[str, Any]:
    """把一次运行的结果写入 ``out_dir/manifest.json`` 并返回该结构。"""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    payload: dict[str, Any] = {
        "ok": status == "completed",
        "task_id": out_dir.name,
        "status": status,
        "elapsed": round(float(elapsed), 3),
        "artifacts": [artifact_dict(a, out_dir.name) if isinstance(a, Artifact) else a for a in artifacts],
        "stdout": list(stdout or []),
        "stderr": list(stderr or []),
        "message": message,
        "params": dict(params or {}),
        "created_at": time.time(),
    }
    (out_dir / "manifest.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return payload


def read_manifest(out_dir: str | Path) -> Optional[dict[str, Any]]:
    path = Path(out_dir) / "manifest.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None


def scan_artifacts(out_dir: str | Path, task_id: Optional[str] = None) -> list[dict[str, Any]]:
    """扫描产物目录（manifest.json 回退方案），返回产物清单（只暴露相对 url）。"""
    out_dir = Path(out_dir)
    if not out_dir.is_dir():
        return []
    result: list[dict[str, Any]] = []
    for p in sorted(out_dir.iterdir()):
        if not p.is_file() or p.name in _META_NAMES:
            continue
        result.append({
            "name": p.name,
            "kind": infer_kind(p.name),
            "url": f"/api/workbench/artifact/{task_id}/{p.name}" if task_id else None,
            "size": p.stat().st_size,
        })
    return result


def build_manifest(task_id: str, uid: int | None = None) -> Optional[dict[str, Any]]:
    """优先读 manifest.json；缺失时按目录扫描补一份清单。

    ``uid`` 传 None 表示不校验归属（内部调用）；传数字时，
    产物目录必须属于该用户，否则按"不存在"处理。
    """
    try:
        out_dir = _safe_run_dir(task_id)
        if uid is not None:
            out_dir = owned_run_dir(task_id, uid)
    except ValueError:
        return None
    if not out_dir.is_dir():
        return None
    manifest = read_manifest(out_dir)
    if manifest is not None:
        return manifest
    return {
        "ok": True,
        "task_id": task_id,
        "status": "completed",
        "elapsed": 0.0,
        "artifacts": scan_artifacts(out_dir, task_id),
        "stdout": [],
        "stderr": [],
        "message": "",
        "params": {},
    }


def resolve_artifact(task_id: str, name: str, uid: int | None = None) -> Optional[Path]:
    """把 ``task_id/name`` 解析为产物文件路径，拦截 ``..`` 目录穿越。

    多用户下必须带 uid：产物文件名（volcano.csv、forest.png）是固定的，
    没有归属校验就等于"知道 run id 就能下别人的图"。
    """
    try:
        out_dir = _safe_run_dir(task_id)
        if uid is not None:
            out_dir = owned_run_dir(task_id, uid)
    except ValueError:
        return None
    root = out_dir.resolve()
    if name in _META_NAMES:
        return None
    target = (out_dir / name).resolve()
    if target.parent != root and root not in target.parents:
        return None
    if not target.is_file():
        return None
    return target


def zip_artifacts(task_id: str, uid: int | None = None) -> Optional[Path]:
    """把某次运行的全部产物打包为 zip，返回 zip 路径。"""
    try:
        out_dir = _safe_run_dir(task_id)
        if uid is not None:
            out_dir = owned_run_dir(task_id, uid)
    except ValueError:
        return None
    if not out_dir.is_dir():
        return None
    files = [p for p in sorted(out_dir.iterdir()) if p.is_file() and p.name not in _META_NAMES]
    if not files:
        return None
    # zip 放在该产物目录的同级（u<uid>/<run_id>.zip），不堆在根目录：
    # 否则一个用户下载 zip 时，另一个用户的同名文件会互相覆盖。
    zip_path = out_dir.parent / f"{task_id}.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in files:
            zf.write(p, arcname=p.name)
    return zip_path


def cleanup_expired() -> int:
    """惰性清理：超期上传与产物**移入回收站**，并顺带清掉过期的回收站批次。

    为什么不再直接删
    ----------------
    本模块原来在这里 ``rmtree``/``unlink``。而 ``cleanup.py`` 的文档一直写着
    「原来的函数改为调用 move_into_trash，于是『惰性清理』也有了回收站保护」——
    文档与代码不一致，等于给了用户一个并不存在的安全网：手滑删了 14 天前的数据，
    没有任何地方能捞回来。

    现在两条清理路径（惰性 / 定时）走同一个出口。代价是磁盘不立即回收：
    上传在 uploads 留到 ``RETENTION_DAYS``（默认 14 天），再在回收站留
    ``trash_keep_days``（默认 15 天），最坏约 29 天后才真正释放。这个换法值得：
    数据被删掉是找不回的，磁盘可以再买。

    回收站批次也要在这里过期：定时清理默认只在上传目标关闭时才跑，
    留着过期批次不删，磁盘就成了只进不出。
    """
    if os.getenv("KUNAI_CLEANUP_DISABLE") == "1":
        return 0        # 与定时清理同一个开关：测试或演示环境可以整体关掉

    removed = _purge_expired_trash()

    cutoff = time.time() - RETENTION_DAYS * 86400
    stale_uploads: list[Path] = []
    stale_runs: list[Path] = []
    for base, bucket in ((UPLOADS_DIR, stale_uploads), (ANALYSIS_DIR, stale_runs)):
        if not base.is_dir():
            continue
        for entry in base.iterdir():
            try:
                if entry.stat().st_mtime < cutoff:
                    bucket.append(entry)
            except OSError:
                continue

    # 分流：还带未处理准标识的文件**不进回收站**，直接销毁。
    # 「能恢复」是给可回退的数据用的；精确日期、自由文本这类残留 PHI，
    # 在回收站多留 15 天等于把风险又延长一倍，恢复需求远小于泄露代价。
    destroy, keep = _split_by_residual_phi(stale_uploads, stale_runs)

    if destroy:
        removed += _destroy(destroy, reason="含未处理的准标识（warn/未知）：不保留可恢复副本")
    if keep:
        # 延迟导入：本模块被 analysis_service 在启动路径上导入，
        # 而 cleanup 会读配置、建目录，放在顶部会让「导入即副作用」。
        from . import cleanup as _cleanup
        _, moved = _cleanup.move_into_trash(keep, reason="惰性清理（超期上传/产物）")
        removed += moved
    return removed


def retention_policy(level: str) -> dict[str, Any]:
    """这份数据到期会发生什么：进回收站，还是直接销毁。

    界面要当场告诉用户，而不是等他去存储页发现。规则只有一条：
    **残留准标识（``warn``/``unknown``）不进回收站**——与 ``cleanup_expired``
    和 ``expiring_uploads`` 同一套判定，三处不能各说各话。
    """
    try:
        from . import cleanup as _cleanup
        keep = int(_cleanup.load_config().get("trash_keep_days", 15))
    except Exception:  # noqa: BLE001 - 读不到配置就用默认值，别让提示拖垮上传
        keep = 15
    purge = str(level or "") in ("warn", "unknown")
    return {
        "retention_days": RETENTION_DAYS,
        "trash_keep_days": keep,
        "purge_on_expiry": purge,
        "residual_level": str(level or "clean"),
        "note": (f"本文件留存 {RETENTION_DAYS} 天；到期后"
                 + ("**直接销毁**（残留准标识未处理，不进回收站）" if purge
                    else f"先进回收站，{keep} 天内可整批恢复")),
    }


def expiring_uploads(within_days: float = 3.0) -> dict[str, Any]:
    """列出即将超期的上传：还剩几天、到期是进回收站还是直接销毁。

    为什么要提前告知：留期只有 ``RETENTION_DAYS`` 天，而带未处理准标识的那批
    连回收站都不进。用户在上传那一刻并不知道这两件事，等到数据没了才问「我的表呢」。
    这个函数就是让「什么时候会没、以什么方式没」提前可见。
    """
    if not UPLOADS_DIR.is_dir():
        return {"ok": True, "retention_days": RETENTION_DAYS, "items": [],
                "counts": {"purge": 0, "trash": 0}}

    now = time.time()
    items: list[dict[str, Any]] = []
    for p in UPLOADS_DIR.iterdir():
        try:
            if not p.is_file():
                continue
            st = p.stat()
        except OSError:
            continue
        age = (now - st.st_mtime) / 86400.0
        left = RETENTION_DAYS - age
        if left > within_days:
            continue
        items.append({
            "file_id": p.stem, "filename": p.name,
            "size_mb": round(st.st_size / 1e6, 2),
            "age_days": round(age, 1),
            "left_days": round(max(left, 0.0), 1),
            "overdue": left <= 0,
        })

    levels = _residual_levels({i["file_id"] for i in items})
    for it in items:
        lv = levels.get(it["file_id"], "clean")
        it["level"] = lv
        # 与 cleanup_expired 的分流规则保持一致：这里若写错，预警就成了骗人
        it["action"] = "purge" if lv in ("warn", "unknown") else "trash"
    items.sort(key=lambda i: i["left_days"])
    counts = {"purge": sum(1 for i in items if i["action"] == "purge"),
              "trash": sum(1 for i in items if i["action"] == "trash")}
    return {"ok": True, "retention_days": RETENTION_DAYS, "items": items, "counts": counts}


def _residual_levels(file_ids: set[str]) -> dict[str, str]:
    """审计里的最高合规等级；拿不到就当没检出（清理仍会按 clean 处理）。"""
    try:
        from . import audit_log
        return audit_log.residual_level(file_ids)
    except Exception:  # noqa: BLE001 - 预警是读侧功能，读不到流水不该报错
        return {}


def _split_by_residual_phi(uploads: list[Path], runs: list[Path]) -> tuple[list[Path], list[Path]]:
    """按审计里的最高合规等级分流，返回 ``(直接销毁, 进回收站)``。

    等级来自上传时的 ``data_guard`` 扫描：``warn`` 表示检出准标识但**没有自动处理**
    （精确日期、自由文本、图像路径——改它们会改变分析口径，所以只报告）。
    ``unknown`` 表示扫描失败，按「可能有 PHI」处理。

    分析产物跟着它读的那份上传走：产物里的表格照样带自由文本列。
    """
    run_fid = {d: _run_input_file_id(d) for d in runs}
    ids = {p.stem for p in uploads} | {f for f in run_fid.values() if f}
    levels = _residual_levels(ids)

    destroy: list[Path] = []
    keep: list[Path] = []
    for p in uploads:
        (destroy if levels.get(p.stem) in ("warn", "unknown") else keep).append(p)
    for d in runs:
        (destroy if levels.get(run_fid[d]) in ("warn", "unknown") else keep).append(d)
    return destroy, keep


def _run_input_file_id(run_dir: Path) -> str:
    """从 ``provenance.json`` 取这次运行读的是哪个 file_id；读不到返回空串。"""
    try:
        data = json.loads((run_dir / "provenance.json").read_text(encoding="utf-8"))
        return str((data.get("input") or {}).get("file_id") or "")
    except (OSError, ValueError):
        return ""


def _destroy(paths: list[Path], *, reason: str) -> int:
    """真删并留一条 ``purge`` 流水。

    销毁必须留痕：数据保护里「谁在什么时候把什么永久删掉了」和「谁看过」同等重要。
    记录里只写 file_id / run_id / 条目数 / 原因，不写任何内容。
    """
    from . import audit_log

    n = 0
    for p in paths:
        fid = p.stem if p.is_file() else _run_input_file_id(p)
        run_id = "" if p.is_file() else p.name
        entries = 1 if p.is_file() else sum(1 for f in p.rglob("*") if f.is_file())
        try:
            if p.is_dir():
                shutil.rmtree(p)
            else:
                p.unlink(missing_ok=True)
        except OSError:
            continue
        n += 1
        try:
            audit_log.record("purge", fid or run_id, f"过期销毁：{p.name}",
                             detail={"reason": reason, "run_id": run_id,
                                     "n_entries": entries})
        except Exception:  # noqa: BLE001 - 留痕失败不能反过来阻断销毁
            pass
    return n


def _purge_expired_trash() -> int:
    """真删超过回收站保留期的批次。只碰 ``cleanup-*`` 批次目录，别的文件一概不动。"""
    try:
        from . import cleanup as _cleanup
        from . import audit_log
        cfg = _cleanup.load_config()
        keep_days = int(cfg.get("trash_keep_days", 15))
        trash = _cleanup.TRASH_DIR
    except Exception:  # noqa: BLE001 - 读不到配置就跳过，清理是旁路
        return 0
    if not trash.is_dir():
        return 0
    cutoff = time.time() - keep_days * 86400
    purged = 0
    for batch in trash.glob("cleanup-*"):
        try:
            if not (batch.is_dir() and batch.stat().st_mtime < cutoff):
                continue
            entries = sum(1 for f in batch.rglob("*") if f.is_file())
            shutil.rmtree(batch, ignore_errors=True)
            purged += 1
            try:
                audit_log.record("purge", "", f"回收站批次到期清除：{batch.name}",
                                 detail={"reason": f"回收站保留期 {keep_days} 天已到",
                                         "batch": batch.name, "n_entries": entries})
            except Exception:  # noqa: BLE001
                pass
        except OSError:
            continue
    return purged
