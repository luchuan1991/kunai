"""成果保存：每次运行一个独立目录，manifest 为唯一清单源。

目录约定 ``var/runtime/<run_id>/``
----------------------------------
    state.json          loop 的逐步状态（断点续跑依据）
    manifest.json       本次运行的最终清单（图 + 运行结果）
    steps/<step_id>/    每步的工作目录与产物
        analysis.R / script.py / job.sh   实际执行的脚本（可复核）
        stdout.log / stderr.log           输出
        out_*.csv / *.png / *.pdf ...     产物
    logs/<step_id>.log  人类可读的执行日志

与 analysis_artifacts 一样：对外只暴露相对 url，不泄漏本机绝对路径。
"""
from __future__ import annotations

import json
import zipfile
from pathlib import Path
from typing import Any

from .paths import RuntimePaths

_LOG_EXT = {".log", ".txt"}


class RunArtifacts:
    """单次运行的产物管理器。"""

    def __init__(self, paths: RuntimePaths, run_id: str) -> None:
        self.paths = paths
        self.run_id = run_id
        self.dir = paths.run_dir(run_id)

    def ensure(self) -> Path:
        self.dir.mkdir(parents=True, exist_ok=True)
        (self.dir / "steps").mkdir(exist_ok=True)
        (self.dir / "logs").mkdir(exist_ok=True)
        return self.dir

    def step_dir(self, step_id: str) -> Path:
        if not step_id or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-" for c in step_id):
            raise ValueError(f"非法 step_id：{step_id!r}")
        d = self.dir / "steps" / step_id
        d.mkdir(parents=True, exist_ok=True)
        return d

    def log(self, step_id: str, text: str) -> None:
        self.ensure()
        with (self.dir / "logs" / f"{step_id}.log").open("a", encoding="utf-8") as fh:
            fh.write(text.rstrip() + "\n")

    def write_manifest(self, payload: dict[str, Any]) -> Path:
        self.ensure()
        data = {"schema": "kunai.runtime.manifest.v1", "run_id": self.run_id, **payload}
        p = self.dir / "manifest.json"
        tmp = p.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        tmp.replace(p)
        return p

    def manifest(self) -> dict[str, Any]:
        p = self.dir / "manifest.json"
        if p.exists():
            try:
                return json.loads(p.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                pass
        return {}

    def artifacts(self) -> list[dict[str, Any]]:
        """扫描产物（排除元数据与日志），返回相对路径 + 大小。"""
        out: list[dict[str, Any]] = []
        if not self.dir.exists():
            return out
        for f in sorted((self.dir / "steps").rglob("*")):
            if not f.is_file():
                continue
            rel = f.relative_to(self.dir).as_posix()
            if f.suffix.lower() in _LOG_EXT and f.name in ("stdout.log", "stderr.log"):
                continue
            out.append({"path": rel, "name": f.name, "size": f.stat().st_size})
        return out

    def zip(self, target: Path | None = None) -> Path:
        """打包整次运行（含脚本与日志，便于投稿复现）。"""
        self.ensure()
        target = target or self.dir.parent / f"{self.run_id}.zip"
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zf:
            for f in sorted(self.dir.rglob("*")):
                if f.is_file():
                    zf.write(f, f.relative_to(self.dir.parent))
        return target

    def public(self) -> dict[str, Any]:
        """对外视图：只给相对路径，不泄漏 root 绝对路径。"""
        return {
            "run_id": self.run_id,
            "manifest": self.manifest(),
            "artifacts": self.artifacts(),
        }
