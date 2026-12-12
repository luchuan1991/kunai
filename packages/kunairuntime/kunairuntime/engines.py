"""三引擎（Python / R / LaTeX）与 GPU 设备探测。

引擎探测
--------
* Python：当前解释器版本 + 关键科学计算库是否可 import。
* R：复用 ``kunai_std.rbridge`` 的 doctor_report（若可见），否则找 Rscript 探版本。
* LaTeX：依次找 xelatex / pdflatex / lualatex / latexmk（中文论文用 xelatex）。

设备统一
--------
本地 CUDA（nvidia-smi）/ NPU（npu_compat）/ CPU，与 SSH 远程 GPU 统一成
:class:`DeviceProfile`。远程通过 :meth:`HostRegistry.run` 执行 ``nvidia-smi`` 查询。
`kind` ∈ ``cuda | npu | cpu``，``scope` ∈ ``local | ssh``。
"""
from __future__ import annotations

import importlib.util
import os
import re
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass, field
from typing import Any

from .hosts import HostRegistry

#: 常用统计与绘图库（对齐 env/runtime_manifest.toml 的 Python 部分）
CORE_PY_PACKAGES = (
    "numpy", "pandas", "scipy", "statsmodels", "sklearn", "matplotlib",
    "seaborn", "lifelines", "openpyxl", "networkx",
)
OPTIONAL_PY_PACKAGES = ("torch", "xgboost", "lightgbm", "rdkit", "jinja2")


@dataclass
class EngineProbe:
    """一次引擎体检快照。"""

    python: dict[str, Any] = field(default_factory=dict)
    r: dict[str, Any] = field(default_factory=dict)
    latex: dict[str, Any] = field(default_factory=dict)

    def summary(self) -> dict[str, Any]:
        return {
            "python": self.python.get("version", ""),
            "python_ok": self.python.get("ok", False),
            "r": self.r.get("version", ""),
            "r_ok": self.r.get("available", False),
            "latex": self.latex.get("engine", ""),
            "latex_ok": self.latex.get("available", False),
        }


def detect_engines(host: str | None = None, hosts: HostRegistry | None = None) -> EngineProbe:
    """探测本机三引擎。``host`` 参数保留给未来远程引擎探测，当前仅本机。"""
    return EngineProbe(
        python=_probe_python(),
        r=_probe_r(),
        latex=_probe_latex(),
    )


def _probe_python() -> dict[str, Any]:
    present = {p: importlib.util.find_spec(p) is not None for p in CORE_PY_PACKAGES}
    optional = {p: importlib.util.find_spec(p) is not None for p in OPTIONAL_PY_PACKAGES}
    missing = [p for p, ok in present.items() if not ok]
    return {
        "version": sys.version.split()[0],
        "executable": sys.executable,
        "packages": present,
        "optional": optional,
        "missing": missing,
        "ok": not missing,
    }


def _probe_r() -> dict[str, Any]:
    # 优先用 kunai_std 的成熟桥接（能一次拿到 19 个包状态）
    try:
        from kunai_std.rbridge import doctor_report  # type: ignore

        rep = doctor_report()
        return {
            "available": bool(rep.get("available")),
            "version": rep.get("version") or "",
            "rscript": rep.get("rscript") or "",
            "missing": [k for k, v in (rep.get("packages") or {}).items() if not v],
            "detail": rep.get("detail") or "",
        }
    except Exception:
        pass
    exe = os.getenv("KUNAI_RSCRIPT", "") or shutil.which("Rscript")
    if not exe:
        return {"available": False, "version": "", "rscript": "", "missing": [],
                "detail": "未找到 Rscript；安装 R 或设 KUNAI_RSCRIPT"}
    try:
        proc = subprocess.run(
            [exe, "--vanilla", "-e", 'cat(as.character(getRversion()))'],
            capture_output=True, text=True, timeout=30, check=False,
        )
        ver = (proc.stdout or "").strip()
        return {"available": proc.returncode == 0, "version": ver,
                "rscript": exe, "missing": [], "detail": ""}
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"available": False, "version": "", "rscript": exe,
                "missing": [], "detail": f"{type(exc).__name__}: {exc}"}


def _probe_latex() -> dict[str, Any]:
    # xelatex 优先（中文论文）；latexmk 作为一键编译入口
    candidates = ("xelatex", "pdflatex", "lualatex", "latexmk")
    found = {name: shutil.which(name) for name in candidates}
    engine = next((n for n in ("xelatex", "lualatex", "pdflatex") if found.get(n)), "")
    version = ""
    if engine:
        try:
            proc = subprocess.run([found[engine], "--version"], capture_output=True,
                                  text=True, timeout=20, check=False)
            first = (proc.stdout or "").splitlines()
            version = first[0] if first else ""
        except (OSError, subprocess.TimeoutExpired):
            pass
    return {
        "available": bool(engine),
        "engine": engine,
        "version": version,
        "paths": {k: v for k, v in found.items() if v},
        "detail": "" if engine else "未找到 TeX 引擎；安装 TeX Live（scheme-chinese）或 MiKTeX",
    }


@dataclass
class DeviceProfile:
    """统一设备画像。本地与远程同构，编排层不关心跑在哪。"""

    scope: str                      # local | ssh
    kind: str                       # cuda | npu | cpu
    name: str = ""
    memory_gb: float = 0.0
    host: str = ""                  # ssh 别名；local 为空
    detail: str = ""
    available: bool = True

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def probe_device(host: str | None = None, hosts: HostRegistry | None = None) -> DeviceProfile:
    """探测设备。给 host 别名走 SSH nvidia-smi；否则探本机 CUDA/NPU/CPU。"""
    if host:
        if hosts is None:
            raise ValueError("远程设备探测需要 HostRegistry 实例")
        return _probe_remote_gpu(host, hosts)
    return _probe_local()


def _probe_local() -> DeviceProfile:
    # 1) CUDA：nvidia-smi 是最可靠的硬件事实
    if shutil.which("nvidia-smi"):
        try:
            proc = subprocess.run(
                ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
                capture_output=True, text=True, timeout=20, check=False,
            )
            first = (proc.stdout or "").strip().splitlines()
            if proc.returncode == 0 and first:
                parts = [p.strip() for p in first[0].split(",")]
                name = parts[0] if parts else "cuda"
                mem = float(parts[1]) / 1024 if len(parts) > 1 and parts[1] else 0.0
                return DeviceProfile("local", "cuda", name, round(mem, 1))
        except (OSError, subprocess.TimeoutExpired, ValueError):
            pass
    # 2) NPU：复用 npu_compat 的判定（若可见）
    try:
        from npu_compat import is_npu_available  # type: ignore

        if is_npu_available():
            return DeviceProfile("local", "npu", "Ascend NPU")
    except Exception:
        pass
    # 3) CPU 兜底
    return DeviceProfile("local", "cpu", os.cpu_info().brand if hasattr(os, "cpu_info") else "CPU")


def _probe_remote_gpu(alias: str, hosts: HostRegistry) -> DeviceProfile:
    h = hosts.get(alias)
    if h is None:
        return DeviceProfile("ssh", "cpu", host=alias, available=False,
                             detail=f"未登记主机：{alias}")
    r = hosts.run(alias, "nvidia-smi --query-gpu=name,memory.total --format=csv,noheader,nounits",
                  timeout=30)
    if r.get("ok"):
        lines = [ln.strip() for ln in r["stdout"].splitlines() if ln.strip()]
        if lines:
            parts = [p.strip() for p in lines[0].split(",")]
            name = parts[0] if parts else "cuda"
            try:
                mem = float(parts[1]) / 1024 if len(parts) > 1 else 0.0
            except ValueError:
                mem = 0.0
            return DeviceProfile("ssh", "cuda", name, round(mem, 1), host=alias,
                                 detail=f"{len(lines)} 张卡")
        return DeviceProfile("ssh", "cpu", "no-GPU", host=alias,
                             detail="主机可达但无 nvidia-smi 输出")
    # 主机可达但无卡，或根本连不上
    alive = hosts.probe(alias)
    detail = "主机可达但无 GPU" if alive.get("alive") else (r.get("stderr") or alive.get("error") or "不可达")
    return DeviceProfile("ssh", "cpu", host=alias, available=bool(alive.get("alive")),
                         detail=detail[:200])
