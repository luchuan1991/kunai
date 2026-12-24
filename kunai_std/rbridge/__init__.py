"""R 桥接：把 R 是"事实标准"的方法交给 R，Python 只负责备数据与归档结果。

为什么需要它
------------
临床统计里有一批方法，Python 侧的近似与文献/审稿人用的 R 口径对不上：
Cox 的 tie 处理、log-rank 的方差、MICE 的抽样、倾向性评分的匹配算法、
meta 的随机效应估计量（REML vs DL）。与其逐条复刻，不如直接调 R ——
结果可复现，方法学部分也写得实。

约定（所有调用方都按这套走）
----------------------------
* 输入：``write_input(df, wd)`` 把表写成 ``input.csv``（UTF-8、无 BOM）。
  Windows 下带 BOM 会让 R 把首列名读成 ``\\ufefftime``。
* 脚本：``run_r(code, wd, packages=[...])`` 拼上 ``library()`` 前置，落到
  ``analysis.R`` 再执行；脚本留在产物目录，方便人工复核与复现。
* 输出：R 侧把表写成 ``out_<名字>.csv``，图写成 ``out_<名字>.png``；
  ``read_outputs(wd)`` 收回 ``({表名: DataFrame}, [图片路径])``。
* 没有 R 时不抛在导入期，而是 ``r_status().available is False``，
  由 ``stats.r_backend.resolve_engine`` 决定回退 Python。
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

__all__ = [
    "REngineError", "RStatus", "r_status", "run_r", "write_input",
    "read_outputs", "doctor_report", "Rscript 路径",
]

#: 预检的常用包（够覆盖 r_backend / r_advanced 的全部方法）
COMMON_PACKAGES: tuple[str, ...] = (
    "jsonlite", "survival", "survey", "mice", "cmprsk", "lavaan", "lme4",
    "meta", "metafor", "rms", "tableone", "MatchIt", "glmnet", "data.table",
    "WeightIt", "lmerTest", "logistf", "ResourceSelection", "pROC", "dcurves",
)

_CANDIDATES = (
    os.environ.get("KUNAI_RSCRIPT", ""),
    r"D:/programs/R-4.6.2/bin/Rscript.exe",
    r"C:/Program Files/R/R-4.6.2/bin/Rscript.exe",
    r"C:/Program Files/R/R-4.5.1/bin/Rscript.exe",
    r"C:/Program Files/R/R-4.5.0/bin/Rscript.exe",
    r"C:/Program Files/R/R-4.4.1/bin/Rscript.exe",
)


class REngineError(RuntimeError):
    """R 不可用、缺包，或脚本执行失败。调用方可据此回退 Python。"""


def _find_rscript() -> str | None:
    # 非 Windows 一定先走 PATH：上面的 _CANDIDATES 是 Windows 装路径，
    # 在 Linux 上 Path("D:/...").exists() 会按相对路径 stat，cwd 不可读时抛
    # PermissionError，整个包导入就崩（root 下跑 CLI 工具时很容易踩到）。
    if os.name != "nt":
        found = shutil.which("Rscript")
        if found:
            return found
    for c in _CANDIDATES:
        try:
            if c and Path(c).exists():
                return c
        except OSError:
            continue
    try:
        import winreg

        for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            try:
                root = winreg.OpenKey(hive, r"SOFTWARE\R-core\R")
            except OSError:
                continue
            with root:
                i = 0
                while True:
                    try:
                        sub = winreg.EnumKey(root, i)
                    except OSError:
                        break
                    i += 1
                    try:
                        with winreg.OpenKey(root, sub) as k:
                            ip = winreg.QueryValueEx(k, "InstallPath")[0]
                    except OSError:
                        continue
                    exe = Path(ip) / "bin" / "Rscript.exe"
                    if exe.exists():
                        return str(exe)
            break
    except Exception:
        pass
    return shutil.which("Rscript")


# 兼容旧名字：有些脚本直接 `from kunai_std.rbridge import Rscript`
Rscript: str | None = _find_rscript()


def _run(cmd: list[str], timeout: int, cwd=None) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    if os.name == "nt":
        # Windows 上**不能**把 LANG/LC_ALL 传给 R：R for Windows 不认 C.UTF-8，
        # 会退回 C locale，任何非 ASCII 字节都报 "invalid input found on input
        # connection"，中文列值被读成 NA（表现为 svydesign 报 missing values in `id`）。
        # 本机从 Git Bash 启动时环境里就带着 LANG/LC_ALL，所以必须显式删掉。
        for k in ("LANG", "LC_ALL", "LC_CTYPE", "LC_NUMERIC", "LC_TIME", "R_ENCODING"):
            env.pop(k, None)
    else:
        env["R_ENCODING"] = "UTF-8"
        env.setdefault("LANG", "C.UTF-8")
    # cwd 必须显式传：R 脚本里写的是相对路径（read.csv("input.csv")），
    # 不给 cwd 时它按 Python 进程的目录找，直接报 "No such file or directory"
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, env=env, cwd=cwd)



def _probe_package(rs: str | None, pkg: str) -> bool:
    if not rs:
        return False
    try:
        proc = _run([rs, "--vanilla", "-e",
                     f'cat(requireNamespace("{pkg}", quietly = TRUE))'], 60)
        return (proc.stdout or "").strip().upper().startswith("TRUE")
    except Exception:
        return False


@dataclass
class RStatus:
    """R 环境快照。``r_status()`` 会缓存，避免每次调用都起一个 Rscript。"""

    available: bool
    rscript: str | None = None
    version: str | None = None
    packages: dict[str, bool] = field(default_factory=dict)
    detail: str = ""

    def require(self, packages=()) -> "RStatus":
        """确认 R 与所需包都在，否则抛 :class:`REngineError`（带安装提示）。"""
        if not self.available:
            raise REngineError(
                "本机没找到 Rscript。装 R 后把 bin 目录加进 PATH，"
                "或设环境变量 KUNAI_RSCRIPT 指向 Rscript.exe")
        missing = []
        for p in packages:
            if p in self.packages:
                if not self.packages[p]:
                    missing.append(p)
                continue
            # 预检表里没有的包（按需才用到的）现场查一次，否则会被误判成"缺包"
            ok = _probe_package(self.rscript, p)
            self.packages[p] = ok
            if not ok:
                missing.append(p)
        if missing:
            pk = ", ".join(f'"{p}"' for p in missing)
            raise REngineError(
                f"R 缺少包：{', '.join(missing)}。可执行："
                f'Rscript -e \'install.packages(c({pk}), type="binary")\'')
        return self

    def has(self, pkg: str) -> bool:
        if pkg in self.packages:
            return bool(self.packages[pkg])
        # 与 require() 保持一致：没预检过的包现场查一次，别一律报 False
        ok = _probe_package(self.rscript, pkg)
        self.packages[pkg] = ok
        return ok


_STATUS: RStatus | None = None
_LOCK = threading.Lock()


def _probe(rs: str) -> RStatus:
    """一次 Rscript 同时取版本与包状态。

    两个性能上的取舍：

    * 版本与包状态合并到同一次进程（原来分两次，各要 1.5–2 秒的 R 冷启动）；
    * 用 ``find.package`` 而不是 ``requireNamespace`` —— 后者会把 18 个包的
      namespace 全加载一遍，实测 6.7 秒；前者只查安装位置，0.8 秒。
      代价是"装了但装坏了"会被判成可用，这种情况由 R 在真正执行时报错，
      比图库每次打开都卡 7 秒划算。
    """
    pk = ", ".join(f'"{p}"' for p in COMMON_PACKAGES)
    code = (
        'cat("VER=", as.character(getRversion()), "\\n", sep = "");'
        f"pk <- c({pk});"
        'ok <- vapply(pk, function(p) length(find.package(p, quiet = TRUE)) > 0, logical(1));'
        'cat(paste(pk, as.integer(ok), sep = "="), sep = "\\n")'
    )
    try:
        proc = _run([rs, "--vanilla", "-e", code], 180)
    except Exception as exc:  # 路径存在但跑不起来
        return RStatus(False, rs, None, {}, f"{type(exc).__name__}: {exc}")

    lines = [ln.strip() for ln in (proc.stdout or "").splitlines() if ln.strip()]
    if proc.returncode != 0 or not lines or not lines[0].startswith("VER="):
        tail = ((proc.stderr or "") + (proc.stdout or "")).strip()[-200:]
        return RStatus(False, rs, None, {}, tail)

    version = lines[0][4:].strip()
    packages: dict[str, bool] = {p: False for p in COMMON_PACKAGES}
    for ln in lines[1:]:
        k, _, v = ln.partition("=")
        if k in packages:
            packages[k] = v.strip() == "1"
    return RStatus(True, rs, version, packages, "")


def r_status(refresh: bool = False) -> RStatus:
    """探测并缓存 R 环境（版本 + 常用包是否齐全）。"""
    global _STATUS
    with _LOCK:
        if _STATUS is not None and not refresh:
            return _STATUS
        rs = Rscript or _find_rscript()
        _STATUS = _probe(rs) if rs else RStatus(
            False, None, None, {},
            "本机没找到 Rscript（装 R 或设 KUNAI_RSCRIPT）")
        return _STATUS


def doctor_report() -> dict:
    """给 ``ks.doctor()`` 用的体检结果。"""
    st = r_status()
    return {
        "available": st.available,
        "rscript": st.rscript,
        "version": st.version,
        "packages": dict(st.packages),
        "detail": st.detail,
    }


def write_input(df: pd.DataFrame, workdir, name: str = "input.csv") -> Path:
    """把数据写成 R 能直接读的 CSV（UTF-8、无 BOM、行名不落盘）。"""
    wd = Path(workdir)
    wd.mkdir(parents=True, exist_ok=True)
    path = wd / name
    df.to_csv(path, index=False, encoding="utf-8")
    return path


_LIB = re.compile(r"^\s*library\(", re.M)


@contextmanager
def _r_lock(timeout: float = 1800.0):
    """跨进程串行执行 R。

    Windows 上两个 R 同时启动/加载包偶发访问冲突（退出码 -1），而能力台的每个
    任务是独立子进程，进程内的 threading.Lock 拦不住；用临时目录的锁文件做
    全局串行，既不丢结果，也不会让并发任务互相打崩。
    """
    import tempfile

    path = Path(tempfile.gettempdir()) / "kunai_r_engine.lock"
    end = time.time() + timeout
    fd = None
    while time.time() < end:
        try:
            fd = os.open(str(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode())
            break
        except FileExistsError:
            try:
                if time.time() - path.stat().st_mtime > 1800:
                    path.unlink(missing_ok=True)
                    continue
            except OSError:
                pass
            time.sleep(0.25)
    if fd is None:
        raise REngineError("等待 R 引擎锁超时：另一个 R 任务长时间未结束")
    try:
        yield
    finally:
        try:
            os.close(fd)
        except OSError:
            pass
        path.unlink(missing_ok=True)


def run_r(code: str, workdir, packages=None, timeout: int = 1800) -> str:
    """在 ``workdir`` 里执行 R 代码，脚本落成 ``analysis.R``。

    ``packages`` 会被前置成 ``suppressPackageStartupMessages(library(p))``，
    缺包直接抛 :class:`REngineError`（而不是让 R 跑到一半报错）。
    """
    st = r_status()
    pkgs = [p for p in (packages or ()) if p]
    if pkgs:
        st.require(pkgs)

    wd = Path(workdir)
    wd.mkdir(parents=True, exist_ok=True)
    head = "options(warn = 1)\n"
    if "jsonlite" in pkgs:
        head += "suppressPackageStartupMessages(library(jsonlite))\n"
    for p in pkgs:
        if p == "jsonlite":
            continue
        head += f'suppressPackageStartupMessages(library({p}))\n'
    script = wd / "analysis.R"
    script.write_text(head + code, encoding="utf-8")

    try:
        with _r_lock(timeout=timeout):
            proc = _run([st.rscript, "--vanilla", str(script)], timeout, cwd=str(wd))
    except subprocess.TimeoutExpired:
        raise REngineError(f"R 执行超时（>{timeout}s）") from None
    if proc.returncode != 0:
        tail = ((proc.stderr or "") + (proc.stdout or "")).strip().splitlines()[-8:]
        raise REngineError("R 执行失败：" + " ⏎ ".join(tail))
    return proc.stdout or ""


_IMG_EXT = {".png", ".pdf", ".svg", ".tif", ".tiff", ".jpg", ".jpeg"}


def read_outputs(workdir) -> tuple[dict[str, pd.DataFrame], list[Path]]:
    """收回 ``out_*.csv`` 与图片。

    表名去掉 ``out_`` 前缀与扩展名：``out_cox.csv`` → ``cox``；
    图片保持原文件名（调用方负责搬到 figures 目录）。
    """
    wd = Path(workdir)
    tables: dict[str, pd.DataFrame] = {}
    figs: list[Path] = []
    for f in sorted(wd.iterdir()):
        if f.name.startswith("out_") and f.suffix.lower() == ".csv":
            key = f.stem[len("out_"):] or f.stem
            try:
                tables[key] = pd.read_csv(f, encoding="utf-8")
            except UnicodeDecodeError:
                tables[key] = pd.read_csv(f, encoding="utf-8-sig")
        elif f.suffix.lower() in _IMG_EXT:
            figs.append(f)
    return tables, figs
