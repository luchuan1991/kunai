"""统一执行环境: 探测工具链, 执行 Python / R / LaTeX / 任意命令.

设计原则:
  - 先探测后执行: 缺什么先报清楚, 不让任务跑到一半才炸
  - 全部通过 subprocess 走独立进程: 任务代码崩溃不会带走编排器
  - 日志与产物路径由 RunContext 统一提供
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Sequence

from ..core.context import RunContext

IS_WIN = os.name == "nt"


@dataclass
class ToolStatus:
    name: str
    path: str | None
    version: str | None = None
    note: str = ""

    @property
    def ok(self) -> bool:
        return self.path is not None


@dataclass
class CmdResult:
    cmd: list[str]
    returncode: int
    stdout: str
    stderr: str
    duration: float
    timed_out: bool = False

    @property
    def ok(self) -> bool:
        return self.returncode == 0 and not self.timed_out

    def tail(self, n: int = 40) -> str:
        """取输出尾部, 用于错误报告."""
        lines = (self.stdout + "\n" + self.stderr).strip().splitlines()
        return "\n".join(lines[-n:])


def _probe(cmd: str, args: Sequence[str] = ("--version",)) -> ToolStatus:
    path = shutil.which(cmd)
    if not path:
        return ToolStatus(cmd, None)
    try:
        r = subprocess.run([path, *args], capture_output=True, text=True,
                           timeout=20, encoding="utf-8", errors="replace")
        first = (r.stdout or r.stderr).strip().splitlines()
        ver = first[0][:80] if first else None
        return ToolStatus(cmd, path, ver)
    except Exception as exc:  # noqa: BLE001
        return ToolStatus(cmd, path, None, f"探测失败: {exc}")


def detect_environment() -> dict[str, Any]:
    """一次探测全部依赖, 返回可直接打印或落盘的报告."""
    py_libs = ["numpy", "pandas", "scipy", "sklearn", "matplotlib", "seaborn",
               "statsmodels", "lifelines", "xgboost", "lightgbm", "shap",
               "PIL", "openpyxl", "docx", "pptx", "yaml", "jinja2", "pymupdf"]
    libs: dict[str, str | None] = {}
    for m in py_libs:
        try:
            mod = __import__(m)
            libs[m] = str(getattr(mod, "__version__", "?"))
        except Exception:  # noqa: BLE001
            libs[m] = None

    tex = {t: _probe(t, ("--version",)) for t in
           ("xelatex", "pdflatex", "lualatex", "latexmk", "biber", "bibtex")}
    others = {
        "R": _probe("Rscript", ("--version",)),
        "git": _probe("git", ("--version",)),
        "pandoc": _probe("pandoc", ("--version",)),
    }
    return {
        "python": {
            "executable": sys.executable,
            "version": sys.version.split()[0],
            "libs": libs,
        },
        "latex": {k: {"ok": v.ok, "path": v.path, "version": v.version} for k, v in tex.items()},
        "tools": {k: {"ok": v.ok, "path": v.path, "version": v.version} for k, v in others.items()},
        "os": {"name": os.name, "platform": sys.platform},
    }


class Executor:
    """执行外部命令与多语言脚本.

    所有方法都返回 CmdResult, 由调用方决定失败怎么处理 ——
    编排层需要知道失败原因, 所以这里不抛异常.
    """

    def __init__(self, cwd: str | Path | None = None,
                 env: dict[str, str] | None = None) -> None:
        self.cwd = str(cwd) if cwd else None
        self.env = {**os.environ, **(env or {})}

    def _run(self, cmd: list[str], cwd: str | Path | None = None,
             timeout: float | None = None,
             log_file: Path | None = None) -> CmdResult:
        t0 = time.time()
        workdir = str(cwd) if cwd else self.cwd
        try:
            proc = subprocess.run(
                cmd, cwd=workdir, env=self.env, capture_output=True,
                timeout=timeout, encoding="utf-8", errors="replace",
            )
            out, err, rc, timed = proc.stdout or "", proc.stderr or "", proc.returncode, False
        except subprocess.TimeoutExpired as exc:
            out = (exc.stdout or "") if isinstance(exc.stdout, str) else ""
            err = (exc.stderr or "") if isinstance(exc.stderr, str) else ""
            rc, timed = -1, True
        res = CmdResult(cmd, rc, out, err, time.time() - t0, timed)
        if log_file is not None:
            log_file.parent.mkdir(parents=True, exist_ok=True)
            with open(log_file, "w", encoding="utf-8") as f:
                f.write(f"$ {' '.join(cmd)}\n")
                f.write(f"# exit={rc} timeout={timed} duration={res.duration:.2f}s\n")
                f.write("\n--- stdout ---\n" + out)
                f.write("\n--- stderr ---\n" + err)
        return res

    # ---------- 各语言入口 ----------

    def run_cmd(self, cmd: Sequence[str], *, cwd: str | Path | None = None,
                timeout: float | None = None, log_file: Path | None = None) -> CmdResult:
        return self._run(list(cmd), cwd=cwd, timeout=timeout, log_file=log_file)

    def run_python(self, script: Path | str, args: Sequence[str] = (), *,
                   cwd: str | Path | None = None, timeout: float | None = None,
                   log_file: Path | None = None) -> CmdResult:
        script = Path(script)
        if script.exists():
            cmd = [sys.executable, "-X", "utf8", "-B", str(script), *args]
        else:
            # 允许直接传 -c 代码串
            cmd = [sys.executable, "-X", "utf8", *args]
        return self._run(cmd, cwd=cwd, timeout=timeout, log_file=log_file)

    def run_python_code(self, code: str, *, cwd: str | Path | None = None,
                        timeout: float | None = None,
                        log_file: Path | None = None) -> CmdResult:
        return self._run([sys.executable, "-X", "utf8", "-c", code],
                         cwd=cwd, timeout=timeout, log_file=log_file)

    def run_r(self, script: Path | str, args: Sequence[str] = (), *,
              cwd: str | Path | None = None, timeout: float | None = None,
              log_file: Path | None = None) -> CmdResult:
        rscript = shutil.which("Rscript")
        if not rscript:
            raise FileNotFoundError("未找到 Rscript, 请先安装 R")
        return self._run([rscript, "--vanilla", str(script), *args],
                         cwd=cwd, timeout=timeout, log_file=log_file)

    def compile_latex(self, tex: Path, *, engine: str | None = None,
                      runs: int = 1, cwd: str | Path | None = None,
                      timeout: float | None = None,
                      log_file: Path | None = None) -> CmdResult:
        """编译 LaTeX. 中文优先 xelatex, 有 latexmk 时让它自动跑多遍."""
        tex = Path(tex)
        target_cwd = str(cwd or tex.parent)
        if shutil.which("latexmk") and engine is None:
            cmd = ["latexmk", "-xelatex", "-interaction=nonstopmode",
                   "-halt-on-error", "-file-line-error", tex.name]
        else:
            eng = engine or ("xelatex" if shutil.which("xelatex") else "pdflatex")
            if not shutil.which(eng):
                raise FileNotFoundError(f"未找到 {eng}, 请先安装 TeX Live 并加入 PATH")
            cmd = [eng, "-interaction=nonstopmode", "-halt-on-error",
                   "-file-line-error", tex.name]
        result = self._run(cmd, cwd=target_cwd, timeout=timeout, log_file=log_file)
        if result.ok and runs > 1 and engine is None and not shutil.which("latexmk"):
            for _ in range(runs - 1):
                result = self._run(cmd, cwd=target_cwd, timeout=timeout, log_file=log_file)
        return result


def make_executor(ctx: RunContext) -> Executor:
    """按 RunContext 构造执行器, 并把 scratch 加入 PYTHONPATH."""
    extra = {"PYTHONPATH": str(ctx.workdir)}
    return Executor(cwd=ctx.scratch, env=extra)
