"""服务端持久化：方案（solutions）与运行记录（runs）。

为什么用 JSON 文件而不是数据库
------------------------------
一台院内工作站，同时用的人个位数，写冲突几乎为零。JSON 文件的好处是**可读、可备份、
可直接 git 管理**：出问题时打开文件就能看到"方案到底存了什么"，不需要连数据库。
真要多用户并发，把 :class:`Store` 换成 sqlite 实现即可，接口不变。

目录布局::

    <root>/
      solutions/<id>.json      # 方案规格（SolutionSpec.to_dict）
      runs/<run_id>.json       # 一次执行的记录（步骤状态、日志、产物路径）
      runs/<run_id>/logs/      # 每步日志
      config.json              # 全局配置（数据根目录、默认模型、随机种子）
"""
from __future__ import annotations

import json
import re
import threading
import time
import uuid
from pathlib import Path
from typing import Any

_ID_RE = re.compile(r"[^A-Za-z0-9_\-\u4e00-\u9fff]+")


def safe_id(text: str, fallback: str | None = None) -> str:
    """把任意名字变成可用作文件名/URL 段的 id（保留中文，去掉路径分隔符）。"""
    cleaned = _ID_RE.sub("-", (text or "").strip()).strip("-")
    return cleaned or fallback or uuid.uuid4().hex[:8]


class Store:
    """方案与运行记录的读写。所有写操作加锁，避免并发执行时互相覆盖。"""

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root).resolve()
        self.solutions_dir = self.root / "solutions"
        self.runs_dir = self.root / "runs"
        self.solutions_dir.mkdir(parents=True, exist_ok=True)
        self.runs_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()

    # -- 通用 -------------------------------------------------------------
    def _read(self, path: Path, default: Any = None) -> Any:
        if not path.exists():
            return default
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return default

    def _write(self, path: Path, payload: Any) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(path)  # 原子替换，避免写到一半被读

    # -- 方案 -------------------------------------------------------------
    def list_solutions(self) -> list[dict]:
        out = []
        for p in sorted(self.solutions_dir.glob("*.json")):
            data = self._read(p, {})
            if not data:
                continue
            out.append({
                "id": data.get("id", p.stem), "name": data.get("name", p.stem),
                "task": data.get("task"), "data": data.get("data"),
                "steps": len(data.get("steps") or []),
                "updated": time.strftime("%Y-%m-%d %H:%M:%S",
                                         time.localtime(p.stat().st_mtime)),
            })
        return out

    def get_solution(self, solution_id: str) -> dict | None:
        return self._read(self.solutions_dir / f"{solution_id}.json")

    def save_solution(self, payload: dict) -> dict:
        sid = safe_id(payload.get("id") or payload.get("name") or "")
        payload = {**payload, "id": sid}
        with self._lock:
            self._write(self.solutions_dir / f"{sid}.json", payload)
        return payload

    def delete_solution(self, solution_id: str) -> bool:
        path = self.solutions_dir / f"{solution_id}.json"
        with self._lock:
            if path.exists():
                path.unlink()
                return True
        return False

    # -- 运行记录 ---------------------------------------------------------
    def new_run(self, solution_id: str, steps: list[str]) -> dict:
        rid = f"{time.strftime('%Y%m%d-%H%M%S')}-{safe_id(solution_id)}-{uuid.uuid4().hex[:4]}"
        rec = {"run_id": rid, "solution_id": solution_id, "created": time.strftime("%Y-%m-%d %H:%M:%S"),
               "status": "running", "steps": {s: {"status": "pending"} for s in steps},
               "logs": []}
        (self.runs_dir / rid).mkdir(parents=True, exist_ok=True)
        self.save_run(rec)
        return rec

    def save_run(self, rec: dict) -> dict:
        rid = rec["run_id"]
        with self._lock:
            self._write(self.runs_dir / f"{rid}.json", rec)
        return rec

    def get_run(self, run_id: str) -> dict | None:
        return self._read(self.runs_dir / f"{run_id}.json")

    def list_runs(self, limit: int = 20) -> list[dict]:
        files = sorted(self.runs_dir.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
        out = []
        for p in files[:limit]:
            d = self._read(p, {})
            if d:
                out.append({k: d.get(k) for k in ("run_id", "solution_id", "status", "created")})
        return out

    def update_step(self, run_id: str, step_id: str, **fields) -> dict | None:
        with self._lock:
            rec = self.get_run(run_id)
            if rec is None:
                return None
            rec["steps"].setdefault(step_id, {}).update(fields)
            if all(v.get("status") in ("success", "skipped", "failed")
                   for v in rec["steps"].values()):
                rec["status"] = ("failed" if any(v.get("status") == "failed"
                                                 for v in rec["steps"].values())
                                 else "success")
            return self.save_run(rec)

    def append_log(self, run_id: str, step_id: str, text: str) -> None:
        """日志同时进 jsonl（给接口读）与纯文本（给人看）。"""
        rec_dir = self.runs_dir / run_id
        rec_dir.mkdir(parents=True, exist_ok=True)
        line = {"t": time.strftime("%H:%M:%S"), "step": step_id, "text": text}
        with (rec_dir / "logs.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(line, ensure_ascii=False) + "\n")
        with self._lock:
            rec = self.get_run(run_id) or {}
            rec.setdefault("logs", []).append(line)
            if rec.get("run_id"):
                self.save_run(rec)

    def read_logs(self, run_id: str, step_id: str | None = None, tail: int = 300) -> list[dict]:
        path = self.runs_dir / run_id / "logs.jsonl"
        if not path.exists():
            return []
        lines = []
        for raw in path.read_text(encoding="utf-8").splitlines():
            try:
                item = json.loads(raw)
            except json.JSONDecodeError:
                continue
            if step_id and item.get("step") != step_id:
                continue
            lines.append(item)
        return lines[-tail:]

    def list_files(self, run_id: str) -> list[dict]:
        """运行目录下的产物清单（表、图、日志）。"""
        base = self.runs_dir / run_id
        if not base.exists():
            return []
        out = []
        for p in sorted(base.rglob("*")):
            if p.is_file():
                out.append({"path": str(p.relative_to(base)).replace("\\", "/"),
                            "size": p.stat().st_size})
        return out

    def read_file(self, run_id: str, rel_path: str, max_bytes: int = 2_000_000) -> dict:
        """读产物内容；拒绝 ``..`` 穿越，只允许读运行目录内的文件。"""
        base = (self.runs_dir / run_id).resolve()
        target = (base / rel_path).resolve()
        if not str(target).startswith(str(base)):
            raise PermissionError("只允许读取本次运行目录内的文件")
        if not target.exists() or not target.is_file():
            raise FileNotFoundError(rel_path)
        if target.stat().st_size > max_bytes:
            return {"path": rel_path, "truncated": True, "size": target.stat().st_size}
        if target.suffix.lower() in {".png", ".jpg", ".jpeg", ".pdf"}:
            return {"path": rel_path, "binary": True, "size": target.stat().st_size}
        return {"path": rel_path, "text": target.read_text(encoding="utf-8", errors="replace")}

    # -- 配置 -------------------------------------------------------------
    def config(self) -> dict:
        return self._read(self.root / "config.json",
                          {"data_root": str(self.root / "data"), "default_model": "logit_np",
                           "seed": 42})

    def save_config(self, payload: dict) -> dict:
        cfg = {**self.config(), **(payload or {})}
        with self._lock:
            self._write(self.root / "config.json", cfg)
        return cfg
