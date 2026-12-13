"""本地执行器 + 硬件探测。

设计原则
--------
**能本地算的绝不上云**。统计检验、传统机器学习、影像组学特征提取这些都吃 CPU，
本地跑既快又不出数据；只有真正需要大显存的任务才该走云端。

所以这里做两件事：

1. :func:`probe_hardware` —— 一次性探明本机有什么（显卡型号/显存/内存/bash/torch），
   探测结果喂给路由器做决策，不猜；
2. :class:`LocalRunner` —— 在本机跑一个 bash 脚本，收日志、收产物、控超时。

零重依赖：只用标准库。Windows 下没有 bash 时退化为「单行命令直调」，多行脚本直接报错，
不静默改写成 cmd 语法（改错了比报错更麻烦）。
"""

from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import sys
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

IS_WIN = os.name == "nt"


@dataclass
class GpuInfo:
    """一块本地显卡。"""

    name: str = ""
    vram_gb: float = 0.0
    driver: str = ""

    def __str__(self) -> str:
        return f"{self.name} {self.vram_gb:.0f}G"


@dataclass
class Hardware:
    """本机算力画像。"""

    platform: str = ""
    python: str = ""
    cpu_count: int = 0
    ram_gb: float = 0.0
    disk_free_gb: float = 0.0
    gpus: list[GpuInfo] = field(default_factory=list)
    torch: str = ""          # 已装版本号，空表示未装
    cuda: str = ""           # torch 自带 CUDA 版本
    bash: str = ""           # bash 可执行路径，空表示不可用

    @property
    def gpu(self) -> GpuInfo | None:
        return self.gpus[0] if self.gpus else None

    @property
    def vram_gb(self) -> float:
        """可用显存：单卡取最大那块，多卡按单卡算（数据并行不解决单模型显存）。"""
        return max((g.vram_gb for g in self.gpus), default=0.0)

    @property
    def has_gpu(self) -> bool:
        return bool(self.gpus)

    def summary(self) -> str:
        gpu = f"{len(self.gpus)}× {self.gpus[0]}" if len(self.gpus) == 1 else (
            f"{len(self.gpus)}× {self.gpus[0]} (多卡)" if self.gpus else "无 NVIDIA 显卡"
        )
        torch = f"torch {self.torch}" + (f" / CUDA {self.cuda}" if self.cuda else "") if self.torch else "未装 torch"
        return (
            f"{self.platform} | {self.cpu_count} 核 / {self.ram_gb:.0f}G 内存 / "
            f"剩余 {self.disk_free_gb:.0f}G 磁盘 | {gpu} | {torch}"
        )


def _run(cmd: list[str], timeout: int = 20) -> str:
    """跑一个探测命令，失败返回空串（探测失败不该抛异常）。"""
    try:
        kw = {}
        if IS_WIN:
            kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        out = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout, check=False, **kw
        )
        return out.stdout or ""
    except (OSError, subprocess.SubprocessError):
        return ""


def _ram_gb() -> float:
    if IS_WIN:
        try:
            import ctypes

            class _MemStat(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            stat = _MemStat()
            stat.dwLength = ctypes.sizeof(_MemStat)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat))
            return round(stat.ullTotalPhys / 1024**3, 1)
        except Exception:  # noqa: BLE001 - 探不到就返回 0
            return 0.0
    try:
        return round(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1024**3, 1)
    except (ValueError, OSError, AttributeError):
        return 0.0


def _disk_free_gb(path: Path) -> float:
    try:
        return round(shutil.disk_usage(path).free / 1024**3, 1)
    except OSError:
        return 0.0


def _detect_gpus() -> list[GpuInfo]:
    """用 nvidia-smi 读显卡，不引入 pynvml（少一个依赖就少一个装不上的理由）。"""
    out = _run(
        ["nvidia-smi", "--query-gpu=name,memory.total,driver_version",
         "--format=csv,noheader,nounits"]
    )
    gpus: list[GpuInfo] = []
    for line in out.strip().splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 2 or not parts[0]:
            continue
        try:
            vram = float(parts[1]) / 1024
        except ValueError:
            continue
        gpus.append(GpuInfo(name=parts[0], vram_gb=vram, driver=parts[2] if len(parts) > 2 else ""))
    return gpus


def _torch_info() -> tuple[str, str]:
    """只看已安装版本，不 import torch（import 一次要 3–8 秒，探测不该这么慢）。"""
    try:
        from importlib.metadata import PackageNotFoundError, version

        try:
            ver = version("torch")
        except PackageNotFoundError:
            return "", ""
    except ImportError:
        return "", ""
    cuda = ""
    try:
        from importlib.metadata import requires

        for req in requires("torch") or []:
            if "nvidia-cuda-runtime" in req or "cuda" in req.lower():
                cuda = req.split("==")[-1].split(";")[0].strip()[:12]
                break
    except Exception:  # noqa: BLE001
        pass
    return ver, cuda


def probe_hardware(fast: bool = True) -> Hardware:
    """探测本机算力画像。``fast=False`` 时额外读磁盘与 torch 元数据。"""
    hw = Hardware(
        platform=f"{sys.platform} / Python {sys.version_info.major}.{sys.version_info.minor}",
        python=sys.executable,
        cpu_count=os.cpu_count() or 0,
        bash=shutil.which("bash") or "",
    )
    hw.gpus = _detect_gpus()
    if not fast:
        hw.ram_gb = _ram_gb()
        hw.disk_free_gb = _disk_free_gb(Path.home())
        hw.torch, hw.cuda = _torch_info()
    return hw


@dataclass
class LocalResult:
    """本地执行结果。"""

    ok: bool
    log: str = ""
    exit_code: int = 0
    elapsed_s: float = 0.0
    workdir: Path | None = None
    files: dict[str, bytes] = field(default_factory=dict)


class LocalRunner:
    """在本机跑 bash 脚本。

    Example
    -------
    >>> r = LocalRunner()
    >>> res = r.run("python train.py", files={"train.py": b"print(1)"}, timeout=600)
    >>> res.ok, res.log
    (True, '1\\n')
    """

    def __init__(self, workdir: str | Path | None = None, keep: bool = True):
        self.base = Path(workdir) if workdir else Path.home() / ".kunai" / "jobs"
        self.keep = keep

    def run(
        self,
        script: str,
        files: dict[str, bytes] | None = None,
        timeout: int = 3600,
        env: dict[str, str] | None = None,
        linked: dict[str, str] | None = None,
    ) -> LocalResult:
        """执行脚本。

        ``linked`` 是大文件的原路径映射，用软链挂进任务目录而不是复制——
        一份 2 GB 的切片复制一次要几十秒，本地跑完全没必要。
        """
        job_id = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
        work = self.base / job_id
        work.mkdir(parents=True, exist_ok=True)

        for name, data in (files or {}).items():
            target = work / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)

        for name, source in (linked or {}).items():
            target = work / name
            target.parent.mkdir(parents=True, exist_ok=True)
            try:
                if target.exists() or target.is_symlink():
                    target.unlink()
                target.symlink_to(source)
            except OSError:
                # Windows 无权限建软链时退回硬链，再不行就留个说明文件
                try:
                    os.link(source, target)
                except OSError:
                    (work / f"{name}.MISSING").write_text(
                        f"无法链接大文件，请手动指定路径：{source}\n", encoding="utf-8"
                    )

        (work / "run.sh").write_text(script, encoding="utf-8")
        # 约定：产物放 outputs/，执行前先建好，免得脚本自己 mkdir 忘了就报错
        (work / "outputs").mkdir(exist_ok=True)

        cmd = self._build_cmd(script, work)
        run_env = {**os.environ, **(env or {})}
        run_env.setdefault("PYTHONUNBUFFERED", "1")
        run_env.setdefault("KUNai_JOB_DIR", str(work))
        run_env.setdefault("KUNAI_JOB_DIR", str(work))

        t0 = time.time()
        try:
            proc = subprocess.run(
                cmd,
                cwd=str(work),
                capture_output=True,
                text=True,
                timeout=timeout,
                env=run_env,
                check=False,
                **( {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)} if IS_WIN else {} ),
            )
            log = (proc.stdout or "") + (proc.stderr or "")
            code = proc.returncode
            ok = code == 0
        except subprocess.TimeoutExpired as exc:
            log = (exc.stdout or "") if isinstance(exc.stdout, str) else ""
            log += f"\n[本地执行超时 >{timeout}s，已终止]"
            code, ok = -9, False
        except OSError as exc:
            log, code, ok = f"[本地执行失败] {exc}", -1, False

        elapsed = time.time() - t0
        (work / "log.txt").write_text(log, encoding="utf-8")
        return LocalResult(
            ok=ok,
            log=log,
            exit_code=code,
            elapsed_s=elapsed,
            workdir=work,
            files=self._collect(work),
        )

    # ---------------------------------------------------------------- 内部

    def _build_cmd(self, script: str, work: Path) -> list[str]:
        if script == "python job.py" and (work / "job.py").is_file():
            return [sys.executable, "job.py"]
        bash = shutil.which("bash")
        if bash:
            return [bash, "-lc", script]
        if IS_WIN:
            # 没有 bash：只支持「单行、无 shell 元字符」的命令，其余明确报错
            single = script.strip()
            if "\n" not in single and not any(c in single for c in "|&;><$`"):
                if single.startswith(("python ", "python3 ")):
                    return [sys.executable, *shlex.split(single)[1:]]
                return shlex.split(single, posix=False)
            raise RuntimeError(
                "本机没有 bash（Git Bash / WSL），多行脚本无法在 Windows cmd 下安全执行。"
                "请安装 Git Bash，或改用云端执行。"
            )
        return ["/bin/sh", "-c", script]

    @staticmethod
    def _collect(work: Path, limit_mb: float = 50) -> dict[str, bytes]:
        """回传 ``outputs/`` 下的文件，超过上限的跳过（大权重别走这里）。"""
        out_dir = work / "outputs"
        if not out_dir.is_dir():
            return {}
        files: dict[str, bytes] = {}
        for path in sorted(out_dir.rglob("*")):
            if not path.is_file():
                continue
            if path.stat().st_size > limit_mb * 1024 * 1024:
                continue
            files[str(path.relative_to(out_dir))] = path.read_bytes()
        return files
