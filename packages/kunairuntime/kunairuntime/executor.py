"""统一执行器：本地与 SSH 同一接口，四种引擎同一出口。

引擎命令拼装
------------
* python：``<sys.executable> <command>``（command 为脚本路径）
* r：``Rscript <command>``；优先用 kunai_std.rbridge 定位解释器
* latex：``xelatex -interaction=nonstopmode -halt-on-error <command>``
* shell：原样执行（受控场景，调用方保证命令来源可信）

远程执行：把 command 与参数写进工作目录，用 scp 传过去再 ssh 执行，
结果拉回本地 ``workdir``。为保持零重依赖且避免复杂的远程路径协商，
远程模式要求 ``command`` 是工作目录内的相对脚本路径。
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from .hosts import HostRegistry
from .paths import RuntimePaths
from .graph import Task

_SHELL = shutil.which("bash") or ("cmd" if os.name == "nt" else "sh")


@dataclass
class ExecResult:
    """一次执行的归一化结果。"""

    ok: bool
    returncode: int
    stdout: str = ""
    stderr: str = ""
    error: str = ""
    summary: str = ""
    host: str = "local"

    def to_dict(self) -> dict[str, object]:
        return {"ok": self.ok, "returncode": self.returncode,
                "summary": self.summary, "error": self.error, "host": self.host}


class Executor:
    """按 Task 的 engine / host 分派到本地或 SSH。"""

    def __init__(self, paths: RuntimePaths, hosts: HostRegistry) -> None:
        self.paths = paths
        self.hosts = hosts

    def execute(self, task: Task, workdir: Path) -> ExecResult:
        workdir = Path(workdir)
        workdir.mkdir(parents=True, exist_ok=True)
        if task.host:
            return self._remote(task, workdir)
        return self._local(task, workdir)

    # -- 本地 -----------------------------------------------------------
    def _local(self, task: Task, workdir: Path) -> ExecResult:
        try:
            cmd = self._command(task)
        except RuntimeError as exc:
            return ExecResult(False, -1, error=str(exc))
        try:
            proc = subprocess.run(
                cmd, cwd=str(workdir), capture_output=True, text=True,
                encoding="utf-8", errors="replace", timeout=task.timeout, check=False,
            )
        except subprocess.TimeoutExpired:
            return ExecResult(False, -1, error=f"执行超时（>{task.timeout}s）", host="local")
        except OSError as exc:
            return ExecResult(False, -1, error=f"{type(exc).__name__}: {exc}", host="local")
        (workdir / "stdout.log").write_text(proc.stdout or "", encoding="utf-8")
        (workdir / "stderr.log").write_text(proc.stderr or "", encoding="utf-8")
        ok = proc.returncode == 0
        return ExecResult(
            ok=ok, returncode=proc.returncode,
            stdout=proc.stdout or "", stderr=proc.stderr or "",
            error="" if ok else (proc.stderr or "")[-400:],
            summary=f"{task.engine}:{Path(task.command).name}" if task.command else task.engine,
        )

    def _command(self, task: Task) -> list[str]:
        if task.engine == "python":
            return [sys.executable, task.command]
        if task.engine == "r":
            exe = self._rscript()
            return [exe, "--vanilla", task.command]
        if task.engine == "latex":
            engine = shutil.which("xelatex") or shutil.which("pdflatex")
            if not engine:
                raise RuntimeError("未找到 LaTeX 引擎；安装 TeX Live 或 MiKTeX 后再跑 latex 任务")
            return [engine, "-interaction=nonstopmode", "-halt-on-error", task.command]
        if task.engine == "shell":
            return [_SHELL, "-c", task.command] if _SHELL else task.command.split()
        raise RuntimeError(f"未知引擎：{task.engine}")

    @staticmethod
    def _rscript() -> str:
        try:
            from kunai_std.rbridge import Rscript, _find_rscript  # type: ignore

            exe = Rscript or _find_rscript()
            if exe:
                return exe
        except Exception:
            pass
        exe = os.getenv("KUNAI_RSCRIPT", "") or shutil.which("Rscript")
        if not exe:
            raise RuntimeError("未找到 Rscript；安装 R 或设 KUNAI_RSCRIPT")
        return exe

    # -- 远程 -----------------------------------------------------------
    def _remote(self, task: Task, workdir: Path) -> ExecResult:
        """把工作目录 scp 到远端执行，再拉回产物。

        远端路径用 ``~/kunai-runs/<host>/<workdir.name>``，避免污染用户其它目录。
        """
        alias = task.host or ""
        host = self.hosts.get(alias)
        if host is None:
            return ExecResult(False, -1, error=f"未登记主机：{alias}", host=alias)
        probe = self.hosts.probe(alias)
        if not probe.get("alive"):
            return ExecResult(False, -1, error=f"主机不可达：{probe.get('error', '')}", host=alias)

        remote_dir = f"~/kunai-runs/{alias}/{workdir.name}"
        # 1) 传目录
        mk = self.hosts.run(alias, f"mkdir -p {remote_dir}", timeout=30)
        if not mk.get("ok"):
            return ExecResult(False, -1, error="远端建目录失败：" + mk.get("stderr", ""), host=alias)
        cp = self.hosts.run(alias, f"echo __scp__", timeout=10)  # 探活已过，这里保持链路一致
        # 真正的 scp 用系统命令（零重依赖）
        key = self.hosts.key_path_for(host)
        scp_cmd = ["scp", "-P", str(host.port), "-o", "BatchMode=yes", "-r"]
        if key:
            scp_cmd += ["-i", str(key)]
        scp_cmd += [f"{workdir}/.", f"{host.target}:{remote_dir}/"]
        try:
            up = subprocess.run(scp_cmd, capture_output=True, text=True, timeout=300, check=False)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return ExecResult(False, -1, error=f"scp 上传失败：{type(exc).__name__}: {exc}", host=alias)
        if up.returncode != 0:
            return ExecResult(False, -1, error="scp 上传失败：" + up.stderr[-300:], host=alias)

        # 2) 远端执行（命令相对 remote_dir）
        remote_cmd = self._remote_command(task)
        run = self.hosts.run(alias, f"cd {remote_dir} && {remote_cmd}", timeout=task.timeout)
        (workdir / "stdout.log").write_text(run.get("stdout", ""), encoding="utf-8")
        (workdir / "stderr.log").write_text(run.get("stderr", ""), encoding="utf-8")

        # 3) 拉回产物
        down = list(scp_cmd)
        down[-2], down[-1] = f"{host.target}:{remote_dir}/.", f"{workdir}/"
        try:
            dn = subprocess.run(down, capture_output=True, text=True, timeout=300, check=False)
        except (OSError, subprocess.TimeoutExpired):
            dn = None
        ok = run.get("ok", False)
        return ExecResult(
            ok=ok, returncode=run.get("returncode", -1),
            stdout=run.get("stdout", ""), stderr=run.get("stderr", ""),
            error="" if ok else (run.get("stderr") or run.get("error") or "")[-400:],
            summary=f"ssh:{alias}/{task.engine}:{Path(task.command).name}",
            host=alias,
        )

    @staticmethod
    def _remote_command(task: Task) -> str:
        name = Path(task.command).name
        if task.engine == "python":
            return f"python {name}"
        if task.engine == "r":
            return f"Rscript --vanilla {name}"
        if task.engine == "latex":
            return f"xelatex -interaction=nonstopmode -halt-on-error {name}"
        return name
