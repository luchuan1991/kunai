"""R 运行时探测：Rscript 位置、版本、依赖包状态、脚本语法检查。

设计前提：R 是**系统级**运行时，不进 pip；因此本模块只做调用与判定，
任何缺失都以「给出明确安装指引」结束，绝不静默降级到 Python 重画
（R 与 matplotlib 的版面/字形无法等价，跨语言重画会让投稿图对不上）。
"""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

#: 按任务划分的 R 依赖（来自 references/r-workflow.md）
PACKAGES_BY_TASK: dict[str, tuple[str, ...]] = {
    "基础图（柱/箱/线/散点/火山）": ("ggplot2", "dplyr", "tidyr", "ggrepel"),
    "多面板拼装": ("patchwork",),
    "出版导出": ("svglite", "ragg"),
    "组学热图": ("ComplexHeatmap", "circlize"),
    "生存与临床亚组": ("survival", "survminer", "forestplot"),
    "通路富集": ("clusterProfiler", "enrichplot"),
}

#: 最小可用集合：没有它连模板都跑不起来
MINIMAL_PACKAGES: tuple[str, ...] = ("ggplot2", "patchwork")


@dataclass(frozen=True)
class REnv:
    """一次 R 环境探测的结果。"""

    rscript: str | None
    version: str | None
    packages: dict[str, bool] = field(default_factory=dict)
    error: str | None = None

    @property
    def available(self) -> bool:
        return self.rscript is not None

    @property
    def missing_minimal(self) -> list[str]:
        return [name for name in MINIMAL_PACKAGES if self.packages.get(name) is False]


def find_rscript() -> str | None:
    """定位 Rscript：``FIG4SCI_RSCRIPT`` 优先，其次 PATH 里的 Rscript / Rscript.exe。"""
    override = os.getenv("FIG4SCI_RSCRIPT", "").strip()
    if override:
        path = Path(override).expanduser()
        return str(path) if path.is_file() else override

    for name in ("Rscript", "Rscript.exe", "rscript"):
        found = shutil.which(name)
        if found:
            return found
    return None


def _run(cmd: list[str], timeout: int = 60) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def r_version(rscript: str) -> str | None:
    """取 R 版本号字符串，失败返回 None。"""
    try:
        result = _run([rscript, "--version"])
    except (OSError, subprocess.SubprocessError):
        return None
    text = (result.stdout or "") + (result.stderr or "")
    first = text.strip().splitlines()[0] if text.strip() else ""
    return first or None


def installed_packages(rscript: str, names: tuple[str, ...] | None = None) -> dict[str, bool]:
    """批量检查依赖包是否可 ``requireNamespace``，一次 Rscript 调用完成。"""
    wanted = list(names or MINIMAL_PACKAGES)
    if not wanted:
        return {}
    # 用 requireNamespace(quietly=TRUE) 而不是 installed.packages()：
    # 后者在库路径损坏时会抛错，前者稳定返回 TRUE/FALSE。
    expr = "; ".join(
        f'cat("{name}", requireNamespace("{name}", quietly=TRUE), "\\n")' for name in wanted
    )
    try:
        result = _run([rscript, "--vanilla", "-e", expr], timeout=120)
    except (OSError, subprocess.SubprocessError):
        return {name: False for name in wanted}

    status: dict[str, bool] = {name: False for name in wanted}
    for line in (result.stdout or "").splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0] in status:
            status[parts[0]] = parts[1].upper() in {"TRUE", "T"}
    return status


def check_script_syntax(rscript: str, script: Path, timeout: int = 60) -> tuple[bool, str]:
    """用 ``parse(file=)`` 做语法检查，不执行脚本。

    Returns:
        ``(是否通过, 诊断信息)``。
    """
    expr = f'invisible(parse(file="{script.as_posix()}"))'
    try:
        result = _run([rscript, "--vanilla", "-e", expr], timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        return False, f"{type(exc).__name__}: {exc}"
    if result.returncode == 0:
        return True, "语法通过"
    detail = ((result.stderr or "") + (result.stdout or "")).strip().splitlines()
    return False, " / ".join(detail[-3:]) if detail else "解析失败（无输出）"


def probe(package_names: tuple[str, ...] | None = None) -> REnv:
    """完整探测一次：Rscript 位置 + 版本 + 依赖状态。"""
    rscript = find_rscript()
    if not rscript:
        return REnv(
            rscript=None,
            version=None,
            error="未找到 Rscript；安装 R 后把 Rscript 加入 PATH，或设 FIG4SCI_RSCRIPT 指向它",
        )
    version = r_version(rscript)
    modules = installed_packages(rscript, package_names or MINIMAL_PACKAGES)
    return REnv(rscript=rscript, version=version, packages=modules)


def install_hint(missing: list[str]) -> str:
    """生成与缺失包对应的安装命令（只给建议，不自动执行）。"""
    if not missing:
        return ""
    quoted = ", ".join(f'"{name}"' for name in missing)
    return f"Rscript -e 'install.packages(c({quoted}), repos=\"https://cloud.r-project.org\")'"
