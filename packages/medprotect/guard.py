"""运行时防护：完整性自校验、反调试、环境指纹。

先接受事实
----------
客户端拿到的二进制一定可以被逆向。本模块的目标不是「不可能破解」，而是把
破解成本从「改一个 if」抬到「要脱壳 + 过校验 + 伪造服务端令牌」，让它在
经济上不划算。真正挡住盗用的是服务端令牌（见 :mod:`medserver.security`）：
本地补丁再彻底，没有有效令牌照样调不出云端算法。

三层校验的执行顺序
------------------
1. **清单验签**（本模块 :class:`IntegrityGuard`）：文件被替换即退出
2. **调试器检测**：附加调试器时降级（不直接退出，避免误伤医院运维工具）
3. **服务端令牌**：每个高价值方法调用都要令牌，本地 patch 无效
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import platform
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

#: 常见分析工具进程名。命中不退出，只上报——医院机器上可能真有 IDA 做安全审计。
ANALYSIS_TOOLS = (
    "ida64", "ida", "x64dbg", "x32dbg", "ollydbg", "windbg", "cheatengine",
    "processhacker", "scylla", "frida", "httpdebugger",
)


class TamperDetected(RuntimeError):
    """完整性校验失败。消息面向用户，不含内部路径。"""


# ---------------------------------------------------------------------------
# 清单
# ---------------------------------------------------------------------------
def file_digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def build_manifest(root: Path, patterns: tuple[str, ...] = ("*.pyd", "*.so", "*.pyc", "*.json")) -> dict[str, str]:
    """生成 ``{相对路径: sha256}``。发布时由 :mod:`medprotect.build` 调用。"""
    out: dict[str, str] = {}
    for pattern in patterns:
        for path in sorted(root.rglob(pattern)):
            if path.is_file():
                out[path.relative_to(root).as_posix()] = file_digest(path)
    return out


def seal_manifest(manifest: dict[str, str], key: bytes) -> str:
    """给清单签名。清单本身可读，但改动会导致验签失败。"""
    payload = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode()
    sig = hmac.new(key, payload, hashlib.sha256).hexdigest()
    return json.dumps({"manifest": manifest, "sig": sig}, sort_keys=True)


def open_manifest(sealed: str, key: bytes) -> dict[str, str]:
    try:
        data = json.loads(sealed)
        manifest = data["manifest"]
        sig = data["sig"]
    except (ValueError, KeyError) as exc:
        raise TamperDetected("程序校验文件损坏，请重新安装") from exc
    payload = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode()
    expected = hmac.new(key, payload, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, sig):
        raise TamperDetected("程序校验文件被修改，请重新安装")
    return manifest


# ---------------------------------------------------------------------------
# 校验器
# ---------------------------------------------------------------------------
@dataclass
class IntegrityReport:
    checked: int
    missing: list[str]
    modified: list[str]
    extra: list[str]

    @property
    def ok(self) -> bool:
        return not (self.missing or self.modified)

    def summary(self) -> str:
        if self.ok:
            return f"校验通过（{self.checked} 个文件）"
        parts = []
        if self.missing:
            parts.append(f"{len(self.missing)} 个文件缺失")
        if self.modified:
            parts.append(f"{len(self.modified)} 个文件被修改")
        return "、".join(parts)


class IntegrityGuard:
    """对照清单校验安装目录。

    ``strict=False`` 时只对 ``critical`` 里列出的文件强制失败，其余仅报告——
    医生机器上常被安全软件改动 dll 时间戳，一刀切退出会造成大量误报投诉。
    """

    def __init__(self, root: Path, key: bytes, strict: bool = True,
                 critical: tuple[str, ...] = ()) -> None:
        self.root = Path(root)
        self.key = key
        self.strict = strict
        self.critical = critical

    def check(self, sealed_path: Path | None = None) -> IntegrityReport:
        sealed_file = sealed_path or self.root / "integrity.json"
        if not sealed_file.exists():
            raise TamperDetected("缺少程序校验文件，安装包可能不完整")
        manifest = open_manifest(sealed_file.read_text(encoding="utf-8"), self.key)

        missing, modified = [], []
        for rel, digest in manifest.items():
            target = self.root / rel
            if not target.exists():
                missing.append(rel)
            elif file_digest(target) != digest:
                modified.append(rel)

        report = IntegrityReport(checked=len(manifest), missing=missing,
                                 modified=modified, extra=[])
        if self.strict and not report.ok:
            raise TamperDetected(report.summary() + "。请从官网重新下载安装包")
        if self.critical and any(p in self.critical for p in missing + modified):
            raise TamperDetected("关键组件校验失败，请联系服务商")
        return report


# ---------------------------------------------------------------------------
# 调试器与时间
# ---------------------------------------------------------------------------
def debugger_present() -> bool:
    """Windows 用系统 API，其它平台看 TracerPid。不抛异常。"""
    try:
        if sys.platform == "win32":
            import ctypes

            kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
            if kernel32.IsDebuggerPresent():
                return True
            remote = ctypes.c_int(0)
            kernel32.CheckRemoteDebuggerPresent(
                kernel32.GetCurrentProcess(), ctypes.byref(remote)
            )
            return bool(remote.value)
        status = Path("/proc/self/status")
        if status.exists():
            for line in status.read_text().splitlines():
                if line.startswith("TracerPid:"):
                    return int(line.split()[1]) != 0
    except Exception:  # noqa: BLE001 - 检测本身不能成为崩溃源
        return False
    return False


def analysis_tools_running() -> list[str]:
    """列出正在运行的常见分析工具。失败返回空列表。"""
    try:
        if sys.platform == "win32":
            out = subprocess.run(
                ["tasklist", "/fo", "csv", "/nh"],
                capture_output=True, text=True, timeout=3, check=False,
            ).stdout.lower()
        else:
            out = subprocess.run(["ps", "-A", "-o", "comm="],
                                 capture_output=True, text=True, timeout=3,
                                 check=False).stdout.lower()
    except (OSError, subprocess.SubprocessError):
        return []
    return [tool for tool in ANALYSIS_TOOLS if tool in out]


def clock_went_backwards(last_seen: float, tolerance: int = 3600) -> bool:
    return last_seen > 0 and time.time() < last_seen - tolerance


def environment_fingerprint() -> dict[str, Any]:
    """环境指纹。用于风控与售后定位，不含任何患者信息。"""
    return {
        "platform": platform.platform(),
        "python": sys.version.split()[0],
        "frozen": bool(getattr(sys, "frozen", False)),
        "debugger": debugger_present(),
        "tools": analysis_tools_running(),
        "user": os.getenv("USERNAME") or os.getenv("USER") or "",
    }


def ensure_intact(root: Path, key: bytes, strict: bool = True) -> IntegrityReport:
    """给启动流程用的一行入口。"""
    guard = IntegrityGuard(root=root, key=key, strict=strict,
                           critical=("kunai_core.pyd", "medserver/app.pyc"))
    return guard.check()
