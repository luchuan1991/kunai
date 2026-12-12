"""运行时路径解析：根目录唯一出口，不硬编码绝对路径。

优先级：``KUNAI_RUNTIME_HOME`` 环境变量 → 构造时传入的 ``root`` → 当前工作目录。
所有子目录都从这里派生，避免各处写死盘符路径（``Path("<盘符>/kunai/...")``）散落。
"""
from __future__ import annotations

import os
from pathlib import Path

#: 相对仓库根的路径（与 webapp/var 平行，独立命名空间，互不污染）
RUNTIME_REL = Path("var") / "runtime"
HOSTS_FILE = RUNTIME_REL / "hosts.json"
KEYS_DIR = RUNTIME_REL / "ssh_keys"
RUNS_DIR = RUNTIME_REL / "runs"


class RuntimePaths:
    """解析运行时各目录，惰创建（只在实际写入时才 mkdir）。"""

    def __init__(self, root: str | Path | None = None) -> None:
        env = os.getenv("KUNAI_RUNTIME_HOME", "").strip()
        base = env or (str(root) if root else os.getcwd())
        self.root = Path(base).expanduser().resolve()

    @property
    def hosts_file(self) -> Path:
        return self.root / HOSTS_FILE

    @property
    def keys_dir(self) -> Path:
        return self.root / KEYS_DIR

    @property
    def runs_dir(self) -> Path:
        return self.root / RUNS_DIR

    def key_path(self, alias: str) -> Path:
        """私钥落盘路径。别名做字符白名单，防目录穿越。"""
        if not alias or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-" for c in alias):
            raise ValueError(f"非法主机别名：{alias!r}")
        return self.keys_dir / f"{alias}.pem"

    def run_dir(self, run_id: str) -> Path:
        if not run_id or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-" for c in run_id):
            raise ValueError(f"非法 run_id：{run_id!r}")
        return self.runs_dir / run_id

    def ensure(self) -> None:
        """一次性建好运行时的三个基础目录。"""
        for p in (self.keys_dir, self.runs_dir, self.hosts_file.parent):
            p.mkdir(parents=True, exist_ok=True)
