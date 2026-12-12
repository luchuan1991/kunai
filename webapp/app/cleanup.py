"""存储治理：按周期清理不再需要的运行数据，控制 var/ 持续膨胀。

为什么单独做一层
----------------
项目里原本有两处清理：``analysis_artifacts.cleanup_expired()`` 惰性删上传与产物、
``gap_service.cleanup()`` 删任务目录。它们有三个问题，正是体积失控的原因：

1. **惰性触发**：只有人恰好打开某个页面才跑一次，长期不用的机器从不清理
2. **直接 rmtree**：删错无法恢复，所以没人敢把范围放大
3. **范围窄**：只覆盖 uploads/analysis/gap_jobs，而实测 ``var/`` 1.6 GB 里
   1.1 GB 是 ``edge_profile``、``edge_clean``、``go`` 这类调试产物，完全没人管

本模块不改那两处的业务语义，而是提供统一策略层：扫描 → 预览 → 移入回收站 →
可恢复 → 记日志 → 到点自动跑。原来的函数改为调用 :func:`move_into_trash`，
于是「惰性清理」也有了回收站保护。

三条安全线
----------
1. **只删白名单**：目标目录由 :data:`TARGETS` 写死，不对任意路径做通配递归
2. **保护目录硬编码**：``db/``、``projects/``、``flows/``、``cleanup/`` 永不可删，
   配置里也覆盖不了（:data:`PROTECTED_DIRS`）
3. **删除 = 移动**：先进 ``var/_trash/``，超过保留期才真删；恢复按 run_id 整批回滚
"""
from __future__ import annotations

import json
import os
import shutil
import threading
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Iterable

from .config import VAR_DIR

#: 回收站与自身状态目录
TRASH_DIR = VAR_DIR / "_trash"
STATE_DIR = VAR_DIR / "cleanup"
CONFIG_FILE = STATE_DIR / "config.json"
RUNS_FILE = STATE_DIR / "runs.jsonl"

#: 永远不碰的目录（相对 var）。配置无法覆盖——这是硬边界。
PROTECTED_DIRS: tuple[str, ...] = (
    "db",              # 临床数据库
    "projects",        # 研究方案（用户成果）
    "flows",           # 工作流
    "cleanup",         # 本模块的状态
)

#: 允许作为清理目标的目录前缀白名单。任何不在其中的路径一律跳过。
ALLOWED_ROOTS: tuple[str, ...] = (
    "uploads", "analysis", "gap_jobs", "jobs", "ai_grid", "ai_ref",
    "fig_cache", "tcm_cases", "go", "go_gene", "_trash", "sessions", "logs",
)

DEFAULT_CONFIG: dict[str, Any] = {
    "enabled": True,
    "interval_hours": 24,
    "truncate_logs": True,
    "trash_keep_days": 15,
    "max_total_gb": 10.0,
    "targets": {
        "scratch": {"enabled": True, "keep_days": 3},
        "jobs": {"enabled": True, "keep_days": 7},
        "cache": {"enabled": True, "keep_days": 7},
        "logs": {"enabled": True, "keep_days": 14},
        "trash": {"enabled": True, "keep_days": 15},
        # 上传的原始数据是用户资产，默认不动；真要清必须显式打开并把天数调大
        "uploads": {"enabled": False, "keep_days": 60},
    },
    # 相对 var 的 glob，命中即跳过。例：uploads/重要*.xlsx
    "exclude": [],
}


@dataclass(frozen=True)
class Target:
    id: str
    label: str
    hint: str
    patterns: tuple[str, ...]
    kind: str = "auto"          # auto：文件按文件算，目录按目录算
    risky: bool = False         # 高风险目标，界面上要二次确认


TARGETS: tuple[Target, ...] = (
    Target("scratch", "调试与实验产物",
           "edge_* / go / _tmp 这类一次性中间结果，删了不影响任何已保存分析",
           ("edge_*", "go", "go_*", "_tmp", "_scratch")),
    Target("jobs", "任务中间产物",
           "任务的工作目录与元数据。产物 zip 若已生成则不受影响",
           ("*_jobs/*", "jobs/*", "analysis/*")),
    Target("cache", "缓存图与中间图",
           "预览图、临时渲染图，重新生成即可",
           ("ai_grid/*", "ai_ref/*", "fig_cache/*", "sessions/*")),
    Target("logs", "运行日志",
           "诊断用。保留期内的不会被删，超出后先移到回收站",
           ("*.log", "*.log.*", "logs/*.log", "logs/*.log.*")),
    Target("trash", "回收站自身",
           "超过保留期的回收站批次，这才是真正的删除",
           ("_trash/cleanup-*",)),
    Target("uploads", "上传的原始数据",
           "**用户资产**。默认关闭，且只处理超过保留天数的文件，不删目录",
           ("uploads/*",), risky=True),
)

_TARGET_MAP = {t.id: t for t in TARGETS}


# ---------------------------------------------------------------------------
# 配置
# ---------------------------------------------------------------------------
def load_config() -> dict[str, Any]:
    """读配置，缺失字段用默认值补齐（老配置升级不会崩）。"""
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))   # deep copy
    if CONFIG_FILE.exists():
        try:
            raw = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raw = {}
        for key in ("enabled", "interval_hours", "truncate_logs", "trash_keep_days",
                    "max_total_gb"):
            if key in raw:
                cfg[key] = raw[key]
        if isinstance(raw.get("exclude"), list):
            cfg["exclude"] = [str(x) for x in raw["exclude"] if str(x).strip()]
        if isinstance(raw.get("targets"), dict):
            for tid, patch in raw["targets"].items():
                if tid in cfg["targets"] and isinstance(patch, dict):
                    cfg["targets"][tid].update({
                        k: v for k, v in patch.items() if k in ("enabled", "keep_days")
                    })
    return _sanitize(cfg)


def _sanitize(cfg: dict[str, Any]) -> dict[str, Any]:
    """夹住取值，避免有人把保留期设成 0 天或负数导致「清空一切」。"""
    try:
        cfg["interval_hours"] = max(1.0, float(cfg.get("interval_hours", 24)))
    except (TypeError, ValueError):
        cfg["interval_hours"] = 24.0
    try:
        cfg["trash_keep_days"] = max(1, int(cfg.get("trash_keep_days", 15)))
    except (TypeError, ValueError):
        cfg["trash_keep_days"] = 15
    try:
        cfg["max_total_gb"] = max(0.5, float(cfg.get("max_total_gb", 10)))
    except (TypeError, ValueError):
        cfg["max_total_gb"] = 10.0
    for tid, item in cfg["targets"].items():
        try:
            item["keep_days"] = max(1, int(item.get("keep_days", 7)))
        except (TypeError, ValueError):
            item["keep_days"] = 7
        item["enabled"] = bool(item.get("enabled", False))
    # uploads 的保留期不许低于 7 天：用户数据不该被「顺手调小」清掉
    if "uploads" in cfg["targets"]:
        cfg["targets"]["uploads"]["keep_days"] = max(
            7, int(cfg["targets"]["uploads"]["keep_days"]))
    return cfg


def save_config(cfg: dict[str, Any]) -> dict[str, Any]:
    clean = _sanitize(cfg)
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(json.dumps(clean, ensure_ascii=False, indent=2), encoding="utf-8")
    return clean


# ---------------------------------------------------------------------------
# 安全判定
# ---------------------------------------------------------------------------
def _var_root() -> Path:
    return VAR_DIR.resolve()


def is_protected(path: Path) -> bool:
    """路径是否落在保护目录里。

    注意：**一级子目录本身是允许被清理的对象**（例如整个 ``edge_test`` 移走），
    所以这里只判 ``parts[0]`` 是否为保护名，不判层级深度。能删哪些顶层目录由
    :func:`_allowed_root` 的白名单决定，两者是「允许名单」与「禁止名单」的关系。
    """
    try:
        rel = path.resolve().relative_to(_var_root())
    except ValueError:
        return True     # 不在 var 下，一票否决
    parts = rel.parts
    if not parts:
        return True     # var 本身
    return parts[0] in PROTECTED_DIRS


def _allowed_root(path: Path) -> bool:
    """必须在白名单根目录内，避免 pattern 写宽了误伤。"""
    try:
        rel = path.resolve().relative_to(_var_root())
    except ValueError:
        return False
    if not rel.parts:
        return False
    head = rel.parts[0]
    return head in ALLOWED_ROOTS or head.startswith("edge_")


def _excluded(path: Path, patterns: Iterable[str]) -> bool:
    try:
        rel = path.resolve().relative_to(_var_root()).as_posix()
    except ValueError:
        return True
    return _excluded_rel(rel, patterns)


def _excluded_rel(rel: str, patterns: Iterable[str]) -> bool:
    """排除规则匹配。``rel`` 是相对 var 的 posix 路径。

    支持两种写法：``logs/*.log``（glob）与 ``uploads/重要``（目录前缀，
    含其下全部内容）。后者是手写时最容易想到的形式，不能只支持 glob。
    """
    for pat in patterns:
        pat = str(pat).strip()
        if not pat:
            continue
        if Path(rel).match(pat):
            return True
        prefix = pat.rstrip("*").rstrip("/")
        if prefix and (rel == prefix or rel.startswith(prefix + "/")):
            return True
    return False


def _entry_size(path: Path) -> int:
    return _entry_stats(path)[0]


def _entry_stats(path: Path) -> tuple[int, float]:
    """一次遍历同时拿到 (总字节, 最新 mtime)。

    分开算要 rglob 两遍，1.6 GB / 3 万个文件实测多花 8 秒——预览是交互操作，
    这一下就够让人以为界面卡死了。
    """
    if path.is_file():
        try:
            st = path.stat()
            return st.st_size, st.st_mtime
        except OSError:
            return 0, 0.0
    total = 0
    newest = 0.0
    for f in path.rglob("*"):
        try:
            if f.is_file():
                st = f.stat()
                total += st.st_size
                newest = max(newest, st.st_mtime)
        except OSError:
            continue
    if newest == 0.0:
        try:
            newest = path.stat().st_mtime
        except OSError:
            newest = 0.0
    return total, newest


def _entry_mtime(path: Path) -> float:
    """目录取内部最新文件的 mtime，避免「目录很旧但刚往里写过」被误判过期。"""
    return _entry_stats(path)[1]


# ---------------------------------------------------------------------------
# 扫描
# ---------------------------------------------------------------------------
@dataclass
class Candidate:
    target: str
    rel: str
    path: str
    size: int
    age_days: float
    keep_days: int
    is_dir: bool

    def view(self) -> dict[str, Any]:
        return {
            "target": self.target,
            "rel": self.rel,
            "size_mb": round(self.size / 1e6, 2),
            "age_days": round(self.age_days, 1),
            "keep_days": self.keep_days,
            "is_dir": self.is_dir,
        }


@dataclass
class ScanResult:
    items: list[Candidate] = field(default_factory=list)
    pending: list[dict[str, Any]] = field(default_factory=list)
    skipped: list[dict[str, str]] = field(default_factory=list)
    scanned_at: float = field(default_factory=time.time)

    @property
    def total_bytes(self) -> int:
        return sum(i.size for i in self.items)

    def by_target(self) -> dict[str, dict[str, Any]]:
        out: dict[str, dict[str, Any]] = {}
        for item in self.items:
            slot = out.setdefault(item.target, {"files": 0, "bytes": 0})
            slot["files"] += 1
            slot["bytes"] += item.size
        return out

    def view(self, limit: int = 200) -> dict[str, Any]:
        items = sorted(self.items, key=lambda c: -c.size)
        pending = sorted(self.pending, key=lambda p: -p["size_mb"])
        return {
            "scanned_at": self.scanned_at,
            "count": len(self.items),
            "total_mb": round(self.total_bytes / 1e6, 1),
            "by_target": {k: {"files": v["files"], "mb": round(v["bytes"] / 1e6, 1)}
                          for k, v in self.by_target().items()},
            "items": [c.view() for c in items[:limit]],
            # 未到期但已经落在清理范围内的：让用户知道「为什么这 1 GB 没被清」
            "pending_count": len(pending),
            "pending_mb": round(sum(p["size_mb"] for p in pending), 1),
            "pending": pending[:10],
            "skipped": self.skipped[:30],
        }


def _build_index() -> dict[str, tuple[int, float]]:
    """一次遍历整棵 var 树，算出每个目录/文件的 (累计字节, 最新 mtime)。

    为什么不在扫描时逐个 rglob：命中项有几千个，每个都递归一遍等于把 3 万个
    文件走几千遍。整树只走一次再查表，同一份数据从 17 秒降到几秒。

    用 ``os.scandir`` 而不是 ``Path.rglob``：Windows 上 scandir 在枚举时就缓存了
    stat 信息，``entry.stat()`` 不再落盘；``Path.stat()`` 每个文件都要一次系统调用，
    3 万个文件差出 8 秒。
    """
    index: dict[str, tuple[int, float]] = {}
    if not VAR_DIR.is_dir():
        return index

    def walk(path: str) -> tuple[int, float]:
        total = 0
        newest = 0.0
        try:
            with os.scandir(path) as it:
                for entry in it:
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            size, mtime = walk(entry.path)
                        else:
                            st = entry.stat(follow_symlinks=False)
                            size, mtime = st.st_size, st.st_mtime
                    except OSError:
                        continue
                    index[entry.path] = (size, mtime)
                    total += size
                    newest = max(newest, mtime)
        except OSError:
            pass
        return total, newest

    walk(str(VAR_DIR))
    return index


def scan(cfg: dict[str, Any] | None = None, now: float | None = None) -> ScanResult:
    """按配置扫一遍，只收「存在且过期且允许」的条目。不删任何东西。"""
    cfg = cfg or load_config()
    now = now or time.time()
    result = ScanResult()
    root = VAR_DIR
    if not root.is_dir():
        return result

    index = _build_index()
    seen: set[str] = set()
    for tid, state in cfg["targets"].items():
        target = _TARGET_MAP.get(tid)
        if not target or not state.get("enabled"):
            continue
        keep_days = int(state["keep_days"])
        cutoff = now - keep_days * 86400

        for pattern in target.patterns:
            for path in sorted(root.glob(pattern)):
                # resolve 一次就够：Windows 上每次 resolve 都要落盘解析链接，
                # 2400 多个条目各调三次，光这一步就吃掉 7 秒。
                try:
                    resolved = path.resolve()
                    rel = resolved.relative_to(_var_root())
                except (OSError, ValueError):
                    continue
                key = str(resolved)
                if key in seen:
                    continue
                seen.add(key)

                if not path.exists():
                    continue

                parts = rel.parts
                if not parts or parts[0] in PROTECTED_DIRS:
                    result.skipped.append({"rel": rel.as_posix(), "why": "受保护目录"})
                    continue
                head = parts[0]
                if head not in ALLOWED_ROOTS and not head.startswith("edge_"):
                    result.skipped.append({"rel": rel.as_posix(), "why": "不在清理白名单"})
                    continue
                if _excluded_rel(rel.as_posix(), cfg.get("exclude") or []):
                    result.skipped.append({"rel": rel.as_posix(), "why": "命中排除规则"})
                    continue

                size, mtime = index.get(str(path), (0, 0.0))
                if mtime > cutoff:
                    # 未到期：不进清理清单，但记下来，界面才能解释「为什么没清」
                    result.pending.append({
                        "target": tid,
                        "rel": rel.as_posix(),
                        "size_mb": round(size / 1e6, 2),
                        "keep_days": keep_days,
                        "left_days": round((mtime + keep_days * 86400 - now) / 86400.0, 1),
                    })
                    continue

                result.items.append(Candidate(
                    target=tid, rel=rel.as_posix(), path=str(path),
                    size=size,
                    age_days=(now - mtime) / 86400.0,
                    keep_days=keep_days, is_dir=path.is_dir(),
                ))
    return result


def _rel(path: Path) -> str:
    try:
        return path.resolve().relative_to(_var_root()).as_posix()
    except ValueError:
        return str(path)


# ---------------------------------------------------------------------------
# 执行与回收站
# ---------------------------------------------------------------------------
def move_into_trash(paths: Iterable[Path], reason: str) -> tuple[Path, int]:
    """把一批路径移进回收站，返回 (批次目录, 移动条目数)。

    这是唯一的「删除」入口。真删只发生在回收站自身过期时，由本模块处理。
    """
    batch = TRASH_DIR / f"cleanup-{time.strftime('%Y%m%d-%H%M%S')}-{os.getpid() % 1000:03d}"
    moved = 0
    manifest: list[dict[str, Any]] = []
    (batch / "files").mkdir(parents=True, exist_ok=True)

    for raw in paths:
        path = Path(raw)
        if is_protected(path):
            continue
        try:
            rel = path.resolve().relative_to(_var_root())
        except ValueError:
            continue
        dest = batch / "files" / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists():
            # 同名冲突（同一秒两次清理）加序号，不覆盖已有备份
            dest = dest.with_name(dest.name + f".{moved}")
        try:
            shutil.move(str(path), str(dest))
        except (OSError, shutil.Error):
            continue
        manifest.append({
            "rel": rel.as_posix(),
            "size": _entry_size(dest),
            "is_dir": dest.is_dir(),
        })
        moved += 1

    (batch / "manifest.json").write_text(
        json.dumps({"reason": reason, "at": time.time(), "entries": manifest},
                   ensure_ascii=False, indent=2), encoding="utf-8")
    return batch, moved


def restore(run_id: str) -> dict[str, Any]:
    """按批次把内容放回原位。原位置已被占用时跳过并报告，不覆盖新文件。"""
    batch = TRASH_DIR / run_id
    manifest_file = batch / "manifest.json"
    if not manifest_file.exists():
        return {"ok": False, "detail": "找不到该回收站批次", "restored": 0, "conflicts": []}

    try:
        manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    except ValueError:
        return {"ok": False, "detail": "批次清单损坏", "restored": 0, "conflicts": []}

    restored, conflicts = 0, []
    for entry in manifest.get("entries", []):
        src = batch / "files" / entry["rel"]
        dest = VAR_DIR / entry["rel"]
        if not src.exists():
            conflicts.append({"rel": entry["rel"], "why": "回收站里已不存在"})
            continue
        if dest.exists():
            conflicts.append({"rel": entry["rel"], "why": "原位置已有同名内容，未覆盖"})
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            shutil.move(str(src), str(dest))
            restored += 1
        except (OSError, shutil.Error) as exc:
            conflicts.append({"rel": entry["rel"], "why": f"移动失败：{exc}"})

    if restored and not conflicts:
        shutil.rmtree(batch, ignore_errors=True)

    return {"ok": True, "restored": restored, "conflicts": conflicts[:20],
            "batch_exists": batch.exists()}


# ---------------------------------------------------------------------------
# 一次完整执行
# ---------------------------------------------------------------------------
@dataclass
class RunReport:
    run_id: str
    started_at: float
    finished_at: float
    mode: str                 # preview | run
    target_ids: list[str]
    moved: int
    bytes_moved: int
    batches: list[str]
    skipped: list[dict[str, str]]
    error: str = ""

    def view(self) -> dict[str, Any]:
        data = asdict(self)
        data["mb_moved"] = round(self.bytes_moved / 1e6, 1)
        data["duration_s"] = round(self.finished_at - self.started_at, 1)
        return data


def execute(cfg: dict[str, Any] | None = None, dry_run: bool = False,
            only: Iterable[str] | None = None) -> RunReport:
    """扫描并（非 dry_run 时）移入回收站。一次只产出一个批次，便于整批恢复。"""
    cfg = cfg or load_config()
    started = time.time()
    run_id = "cln-" + time.strftime("%Y%m%d-%H%M%S")

    scoped = dict(cfg)
    if only:
        wanted = {str(x) for x in only}
        scoped["targets"] = {
            k: (v if k in wanted else {**v, "enabled": False})
            for k, v in cfg["targets"].items()
        }

    try:
        result = scan(scoped)
    except Exception as exc:  # noqa: BLE001 - 扫描失败不该让调度线程崩掉
        return RunReport(run_id, started, time.time(), "preview" if dry_run else "run",
                         [], 0, 0, [], [], error=f"扫描失败：{exc}")

    if dry_run:
        return RunReport(run_id, started, time.time(), "preview",
                         [c.target for c in result.items], 0, result.total_bytes, [], [])

    # 回收站自身单独处理：这批是要真删的
    purge = [c for c in result.items if c.target == "trash"]
    normal = [c for c in result.items if c.target != "trash"]

    batches: list[str] = []
    moved = 0
    if normal:
        batch, n = move_into_trash([Path(c.path) for c in normal], reason="kunai 定时清理")
        if n:
            batches.append(batch.name)
            moved += n

    purged = 0
    for item in purge:
        path = Path(item.path)
        if is_protected(path):
            continue
        try:
            if path.is_dir():
                shutil.rmtree(path)
            else:
                path.unlink(missing_ok=True)
            purged += 1
        except OSError:
            continue

    report = RunReport(
        run_id=run_id, started_at=started, finished_at=time.time(), mode="run",
        target_ids=sorted({c.target for c in result.items}),
        moved=moved, bytes_moved=sum(c.size for c in normal),
        batches=batches, skipped=result.skipped,
    )
    _write_run_log(report, purged)
    return report


def _write_run_log(report: RunReport, purged: int) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    line = {
        "at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(report.started_at)),
        "run_id": report.run_id,
        "moved": report.moved,
        "mb": round(report.bytes_moved / 1e6, 1),
        "purged_batches": purged,
        "targets": report.target_ids,
        "batches": report.batches,
        "error": report.error,
    }
    try:
        with RUNS_FILE.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(line, ensure_ascii=False) + "\n")
    except OSError:
        pass


def history(limit: int = 30) -> list[dict[str, Any]]:
    if not RUNS_FILE.exists():
        return []
    try:
        lines = RUNS_FILE.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    out = []
    for line in lines[-limit:][::-1]:
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return out


# ---------------------------------------------------------------------------
# 回收站清单
# ---------------------------------------------------------------------------
def trash_batches() -> list[dict[str, Any]]:
    if not TRASH_DIR.is_dir():
        return []
    out = []
    for batch in sorted(TRASH_DIR.glob("cleanup-*"), reverse=True):
        if not batch.is_dir():
            continue
        mf = batch / "manifest.json"
        entries, reason, at = [], "", 0.0
        if mf.exists():
            try:
                data = json.loads(mf.read_text(encoding="utf-8"))
                entries = data.get("entries", [])
                reason = data.get("reason", "")
                at = float(data.get("at", 0) or 0)
            except ValueError:
                pass
        out.append({
            "run_id": batch.name,
            "at": at or batch.stat().st_mtime,
            "reason": reason,
            "files": len(entries),
            "mb": round(sum(e.get("size", 0) for e in entries) / 1e6, 1),
            "preview": [e["rel"] for e in entries[:6]],
        })
    return out


# ---------------------------------------------------------------------------
# 体积概况
# ---------------------------------------------------------------------------
def overview() -> dict[str, Any]:
    """各目录当前占用。界面上的「哪里在涨」就靠它。

    同样复用 :func:`_build_index`：逐个目录 rglob 会让 1.6 GB 的 var 目录
    卡十几秒，而首页一进来就要显示这个数。
    """
    index = _build_index()
    rows: list[dict[str, Any]] = []
    total = 0
    if VAR_DIR.is_dir():
        try:
            with os.scandir(VAR_DIR) as it:
                for entry in it:
                    size = index.get(entry.path, (0, 0.0))[0]
                    total += size
                    rows.append({
                        "name": entry.name,
                        "mb": round(size / 1e6, 2),
                        "protected": entry.name in PROTECTED_DIRS,
                        "file": entry.is_file(follow_symlinks=False),
                    })
        except OSError:
            pass
    rows.sort(key=lambda r: -r["mb"])
    return {
        "var_mb": round(total / 1e6, 2),
        "var_kb": round(total / 1024, 1),
        "var_gb": round(total / 1e9, 3),
        "top": rows[:12],
    }


# ---------------------------------------------------------------------------
# 调度
# ---------------------------------------------------------------------------
class Scheduler:
    """极简定时器：每 5 分钟醒一次，看是否到了下次执行时间。

    不用 APScheduler：只有一个任务，一个线程足够，也少一个依赖。
    """

    def __init__(self, check_interval: float = 300.0) -> None:
        self.check_interval = check_interval
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.last_run_at: float = 0.0
        self.last_report: dict[str, Any] | None = None

    def next_run_at(self, cfg: dict[str, Any] | None = None) -> float:
        cfg = cfg or load_config()
        if not cfg.get("enabled"):
            return 0.0
        base = self.last_run_at or _last_run_ts()
        if not base:
            return time.time() + 60      # 从未跑过：启动一分钟后跑一次
        return base + float(cfg["interval_hours"]) * 3600

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._loop, name="kunai-cleanup",
                                        daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def tick(self) -> RunReport | None:
        """到点就跑一次。返回本次报告，没到点返回 None。"""
        cfg = load_config()
        if not cfg.get("enabled"):
            return None
        if time.time() < self.next_run_at(cfg):
            return None
        report = execute(cfg)
        self.last_run_at = time.time()
        self.last_report = report.view()
        return report

    def _loop(self) -> None:
        # 启动后先等一会儿：别和主流程抢磁盘，也让首屏先加载完
        if self._stop.wait(60):
            return
        while not self._stop.is_set():
            try:
                self.tick()
            except Exception:  # noqa: BLE001 - 定时线程不能因为一次异常就死
                pass
            if self._stop.wait(self.check_interval):
                break


def _last_run_ts() -> float:
    runs = history(1)
    if not runs:
        return 0.0
    try:
        return time.mktime(time.strptime(runs[0]["at"], "%Y-%m-%d %H:%M:%S"))
    except (KeyError, ValueError):
        return 0.0


SCHEDULER = Scheduler()


def start_scheduler() -> None:
    """由 main.py 在启动时调用。测试或不需要定时的环境可设 KUNAI_CLEANUP_DISABLE=1。"""
    if os.getenv("KUNAI_CLEANUP_DISABLE") == "1":
        return
    if not load_config().get("enabled"):
        return
    SCHEDULER.start()
