"""R 脚本执行器：调用 Rscript、注入输出目录、收集成图。

约定（与 fig4sci 的 Python 侧一致）：

- 工作目录 = 脚本所在目录，脚本里的相对路径（读 CSV）按直觉生效；
- 输出目录由 ``FIG4SCI_OUT`` 注入，模板统一用 ``fig4sci_out()`` 取；
- 脚手架路径由 ``FIG4SCI_SCAFFOLD`` 注入，模板无需知道包安装在哪。
"""

from __future__ import annotations

import os
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path

from .runtime import find_rscript
from .templates import SCAFFOLD

#: 被当作"成图产物"收集的后缀
FIGURE_SUFFIXES = (".pdf", ".svg", ".png", ".tif", ".tiff", ".eps")


@dataclass
class RunResult:
    """一次 Rscript 执行的结果。"""

    script: Path
    out_dir: Path
    command: list[str] = field(default_factory=list)
    returncode: int = 0
    duration: float = 0.0
    stdout: str = ""
    stderr: str = ""
    produced: list[Path] = field(default_factory=list)
    dry_run: bool = False

    @property
    def ok(self) -> bool:
        return self.returncode == 0


def build_command(script: Path, rscript: str, vanilla: bool = True) -> list[str]:
    """构造 Rscript 命令；单独抽出来便于 dry-run 与测试。"""
    cmd = [rscript]
    if vanilla:
        cmd.append("--vanilla")  # 不读用户 .Rprofile，保证可复现
    cmd.append(script.name)  # 工作目录已切到脚本目录，避免绝对路径进日志
    return cmd


def _collect(out_dir: Path, since: float) -> list[Path]:
    """收集本次运行新写出的图（按 mtime 过滤，避免把旧图算进结果）。"""
    if not out_dir.is_dir():
        return []
    produced = []
    for path in sorted(out_dir.rglob("*")):
        if path.is_file() and path.suffix.lower() in FIGURE_SUFFIXES:
            if path.stat().st_mtime >= since - 1:  # 1 秒容差，规避文件系统精度
                produced.append(path)
    return produced


def run_script(
    script: str | Path,
    out_dir: str | Path | None = None,
    timeout: int = 600,
    dry_run: bool = False,
    rscript: str | None = None,
) -> RunResult:
    """执行一个 .R/.Rmd 绘图脚本。

    Args:
        script: 脚本路径。
        out_dir: 成图输出目录；None 时用脚本目录下的 ``figures/``。
        timeout: 单脚本超时秒数。
        dry_run: 只打印将执行的命令，不真正调用 R。
        rscript: 显式指定 Rscript 路径；None 时自动探测。

    Returns:
        ``RunResult``；``returncode != 0`` 表示失败，stderr 末尾已在 CLI 中回显。
    """
    path = Path(script).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"找不到 R 脚本：{path}")

    target_out = Path(out_dir).expanduser().resolve() if out_dir else path.parent / "figures"
    target_out.mkdir(parents=True, exist_ok=True)

    binary = rscript or find_rscript()
    command = build_command(path, binary or "Rscript")

    env = os.environ.copy()
    env["FIG4SCI_OUT"] = str(target_out)
    env.setdefault("FIG4SCI_SCAFFOLD", str(SCAFFOLD))

    if dry_run:
        return RunResult(
            script=path,
            out_dir=target_out,
            command=command,
            returncode=0,
            produced=[],
            dry_run=True,
        )

    if not binary:
        raise RuntimeError("未找到 Rscript；安装 R 后加入 PATH，或设 FIG4SCI_RSCRIPT")

    started_at = time.time()
    try:
        completed = subprocess.run(
            command,
            cwd=path.parent,
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        return RunResult(
            script=path,
            out_dir=target_out,
            command=command,
            returncode=124,
            duration=time.time() - started_at,
            stderr=f"执行超时（{timeout}s）：{exc}",
        )

    return RunResult(
        script=path,
        out_dir=target_out,
        command=command,
        returncode=completed.returncode,
        duration=time.time() - started_at,
        stdout=completed.stdout or "",
        stderr=completed.stderr or "",
        produced=_collect(target_out, started_at),
    )
