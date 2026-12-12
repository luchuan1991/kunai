"""kunai_std · 统一配置与运行上下文。

设计约束（与 kunai 主仓一致）
----------------------------
1. **零绝对路径**：所有路径由环境变量或本文件位置反推，仓库换位置自动生效。
2. **每次分析一个 run 目录**：``<out>/runs/<YYYYmmdd-HHMMSS>-<name>-<hash>/``，
   里面固定放 ``metrics.json`` / ``tables/`` / ``figures/`` / ``summary.md``。
   医生重跑不会覆盖旧结果，这是可复现的最低要求。
3. **随机种子集中管理**：``cfg.seed`` 同时下发给 numpy 与调用方，禁止各模块自己写死。
"""
from __future__ import annotations

import os
import random
import secrets
import time
from dataclasses import dataclass, field
from pathlib import Path

#: 本包所在目录（stdlib 根）
PKG_ROOT = Path(__file__).resolve().parent.parent
#: 发行版根目录（kunai）
DIST_ROOT = PKG_ROOT.parent


def _env_path(name: str, default: Path) -> Path:
    raw = os.getenv(name, "").strip()
    return Path(raw).expanduser().resolve() if raw else default


@dataclass
class RunContext:
    """一次分析的上下文。传给所有对外函数，保证产物落同一个目录。"""

    run_id: str
    dir: Path
    name: str
    seed: int = 42
    meta: dict = field(default_factory=dict)

    # -- 产物路径 ---------------------------------------------------------
    @property
    def tables_dir(self) -> Path:
        return self.dir / "tables"

    @property
    def figures_dir(self) -> Path:
        return self.dir / "figures"

    def path(self, *parts: str) -> Path:
        p = self.dir.joinpath(*parts)
        p.parent.mkdir(parents=True, exist_ok=True)
        return p

    def table_path(self, name: str) -> Path:
        self.tables_dir.mkdir(parents=True, exist_ok=True)
        return self.tables_dir / (name if name.endswith((".csv", ".xlsx")) else f"{name}.csv")

    def figure_path(self, name: str) -> Path:
        self.figures_dir.mkdir(parents=True, exist_ok=True)
        return self.figures_dir / (name if name.endswith((".png", ".svg", ".pdf")) else f"{name}.png")


#: 平台相关的默认根目录：Linux 用 /data/kunai（医院服务器约定），
#: Windows/开发机用发行版目录下的 _data，避免写出盘符相对路径 ``\data\kunai``。
def _default_root() -> Path:
    """产物根目录。

    两种布局要分开：
    * 单包项目（kunai）：``<repo>/kunai_std`` → ``<repo>/_data``
    * 外网主仓（kunai）：``<repo>/packages/kunai_std`` → ``<repo>/data``
      若仍按上一种推，产物会落进 ``packages/_data``，与主仓 ``data/_outputs``
      的约定不一致，备份与清理都会漏。
    """
    if PKG_ROOT.parent.name == "packages":
        return PKG_ROOT.parent.parent / "data"
    if os.name == "nt":
        return DIST_ROOT / "_data"
    return Path("/data/kunai")


@dataclass
class KuaiConfig:
    """全局配置。用 :func:`load` 从环境变量构造，不要直接 new。"""

    home: Path = field(default_factory=lambda: _env_path("KUNAI_HOME", Path("/opt/kunai")))
    data_dir: Path = field(default_factory=lambda: _env_path("KUNAI_DATA_DIR", _default_root()))
    out_dir: Path = field(
        default_factory=lambda: _env_path("KUNAI_OUT_DIR", _default_root() / "_outputs")
    )
    #: 外部原始数据目录（只读）。留空表示只用 data_dir；设置后网页端可只读访问其子目录。
    #: 例：KUNAI_EXTERNAL_DATA=D:/kunai_data
    external_data: Path | None = field(
        default_factory=lambda: _env_path("KUNAI_EXTERNAL_DATA", None))
    seed: int = field(default_factory=lambda: int(os.getenv("KUNAI_SEED", "42")))
    device: str = field(default_factory=lambda: os.getenv("KUNAI_DEVICE", "auto"))
    locale: str = "zh_CN"

    # -- 目录 -------------------------------------------------------------
    def ensure(self) -> KuaiConfig:
        for d in (self.data_dir, self.out_dir):
            try:
                d.mkdir(parents=True, exist_ok=True)
            except OSError:
                # 无写权限（例如医生账号只读 /data）时退回用户目录，不直接报错
                fallback = Path.home() / ".kunai"
                self.data_dir = self.data_dir if self.data_dir.is_dir() else fallback / "data"
                self.out_dir = fallback / "outputs"
                self.out_dir.mkdir(parents=True, exist_ok=True)
        return self

    def new_run(self, name: str, **meta) -> RunContext:
        """创建一个 run 目录。name 只保留 ASCII 与中文，避免路径乱码。"""
        safe = "".join(c if c.isalnum() or c in "-_" else "-" for c in name)[:40] or "run"
        stamp = time.strftime("%Y%m%d-%H%M%S")
        rid = f"{stamp}-{safe}-{secrets.token_hex(2)}"
        rdir = self.out_dir / "runs" / rid
        rdir.mkdir(parents=True, exist_ok=True)
        random.seed(self.seed)
        try:
            import numpy as np

            np.random.seed(self.seed)
        except ImportError:  # pragma: no cover
            pass
        return RunContext(run_id=rid, dir=rdir, name=name, seed=self.seed, meta=dict(meta))


_CFG: KuaiConfig | None = None


def load(reload: bool = False) -> KuaiConfig:
    """读取（并缓存）全局配置。"""
    global _CFG
    if _CFG is None or reload:
        _CFG = KuaiConfig().ensure()
    return _CFG


def reset(cfg: KuaiConfig | None = None) -> KuaiConfig:
    """测试专用：注入自定义配置。"""
    global _CFG
    _CFG = (cfg or KuaiConfig()).ensure()
    return _CFG
