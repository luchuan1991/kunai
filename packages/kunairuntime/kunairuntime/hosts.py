"""SSH 云主机注册与探活。

对齐「Agent 与云主机」面板字段：别名 / 登录用户名 / 地址 / 端口 / 私钥。
截图示例：别名 ``gpu-lab``，用户 ``ubuntu``，地址 ``192.168.1.10``，端口 ``22``，
私钥粘贴 ``-----BEGIN ... PRIVATE KEY-----``。

安全约定
--------
* 私钥**不进** ``hosts.json``，单独落 ``var/runtime/ssh_keys/<alias>.pem``，
  写后 chmod 600（Windows 尽力而为，POSIX 强制）；``var/`` 已被 gitignore。
* 注册表只存 ``key_ref``（相对路径字符串）与 ``key_fingerprint``（SHA-256 前 16 位），
  便于核对"是不是那把钥匙"而不暴露私钥内容。
* 任何对外序列化（``to_public`` / API 返回）都不含私钥正文。

执行策略
--------
不引 paramiko（零重依赖），走系统 ``ssh`` 命令 + ``-i <key>`` + BatchMode。
Windows 10/11 自带 OpenSSH 客户端；缺 ssh 时给出明确安装提示。
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
import subprocess
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from .paths import RuntimePaths

_SSH_OPTS = [
    "-o", "BatchMode=yes",          # 绝不交互问密码
    "-o", "StrictHostKeyChecking=accept-new",  # 首次自动信任，之后校主机指纹
    "-o", "ConnectTimeout=10",
]


@dataclass
class Host:
    """一台 SSH 云主机的登记信息（不含私钥正文）。"""

    alias: str
    user: str
    address: str
    port: int = 22
    description: str = ""
    key_ref: str = ""             # 相对 root 的私钥路径，如 var/runtime/ssh_keys/gpu-lab.pem
    key_fingerprint: str = ""     # 私钥 SHA-256 前 16 位，仅用于核对
    tags: list[str] = field(default_factory=list)

    @property
    def target(self) -> str:
        return f"{self.user}@{self.address}"

    def to_public(self) -> dict[str, Any]:
        """对外视图：永不含私钥。key_present 只回答"有没有钥匙"。"""
        d = asdict(self)
        d["key_present"] = bool(self.key_ref)
        d["target"] = self.target
        return d


class HostRegistry:
    """SSH 主机注册表，JSON 落盘，读改写全程带锁（进程内）。"""

    def __init__(self, paths: RuntimePaths) -> None:
        self.paths = paths
        self._lock = __import__("threading").Lock()

    # -- 持久化 ---------------------------------------------------------
    def _read(self) -> dict[str, dict[str, Any]]:
        p = self.paths.hosts_file
        if not p.exists():
            return {}
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return {}
        return data.get("hosts", {}) if isinstance(data, dict) else {}

    def _write(self, hosts: dict[str, dict[str, Any]]) -> None:
        self.paths.ensure()
        payload = {"schema": "kunai.runtime.hosts.v1", "hosts": hosts}
        tmp = self.paths.hosts_file.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.paths.hosts_file)

    # -- CRUD -----------------------------------------------------------
    def add(
        self,
        alias: str,
        user: str,
        address: str,
        port: int = 22,
        private_key: str = "",
        description: str = "",
        tags: list[str] | None = None,
    ) -> Host:
        """登记一台主机。``private_key`` 为 PEM 正文，单独落盘并收紧权限。"""
        if not all([alias, user, address]):
            raise ValueError("别名、用户名、地址不能为空")
        # 先过一遍白名单：即使这次没传私钥也要拦，否则 hosts.json 可被写入穿越键名
        self.paths.key_path(alias)
        if not (1 <= int(port) <= 65535):
            raise ValueError(f"端口越界：{port}")
        host = Host(
            alias=alias, user=user, address=address, port=int(port),
            description=description, tags=list(tags or []),
        )
        if private_key.strip():
            key_path = self.paths.key_path(alias)
            self.paths.ensure()
            key_path.write_text(private_key.strip() + "\n", encoding="utf-8")
            self._harden(key_path)
            host.key_ref = str(key_path.relative_to(self.paths.root))
            host.key_fingerprint = hashlib.sha256(
                private_key.strip().encode("utf-8")
            ).hexdigest()[:16]
        with self._lock:
            hosts = self._read()
            hosts[alias] = asdict(host)
            self._write(hosts)
        return host

    def get(self, alias: str) -> Host | None:
        d = self._read().get(alias)
        return Host(**d) if d else None

    def remove(self, alias: str, delete_key: bool = True) -> bool:
        """删除主机登记；默认连私钥一起删（不留孤儿密钥）。"""
        with self._lock:
            hosts = self._read()
            if alias not in hosts:
                return False
            hosts.pop(alias)
            self._write(hosts)
        if delete_key:
            self.paths.key_path(alias).unlink(missing_ok=True)
        return True

    def list(self) -> list[Host]:
        return [Host(**d) for d in self._read().values()]

    def list_public(self) -> list[dict[str, Any]]:
        return [h.to_public() for h in self.list()]

    def key_path_for(self, host: Host) -> Path | None:
        if not host.key_ref:
            return None
        # key_ref 是相对 root 的路径，仍做一次解析校验防篡改
        p = (self.paths.root / host.key_ref).resolve()
        if not str(p).startswith(str(self.paths.root)):
            raise ValueError(f"私钥路径越界：{host.key_ref}")
        return p if p.exists() else None

    # -- 探活与执行 -----------------------------------------------------
    def _ssh_base(self, host: Host) -> list[str]:
        if shutil.which("ssh") is None:
            raise RuntimeError(
                "系统未找到 ssh 命令。Windows 请在「设置 → 应用 → 可选功能」安装 OpenSSH 客户端，"
                "或安装 Git for Windows 后重试。"
            )
        cmd = ["ssh", "-p", str(host.port), *_SSH_OPTS]
        key = self.key_path_for(host)
        if key:
            cmd += ["-i", str(key)]
        cmd.append(host.target)
        return cmd

    def run(self, alias: str, remote_command: str, timeout: int = 120) -> dict[str, Any]:
        """在指定主机执行一条远程命令，返回 stdout/stderr/returncode。"""
        host = self.get(alias)
        if host is None:
            raise KeyError(f"未登记的主机别名：{alias}")
        cmd = [*self._ssh_base(host), remote_command]
        try:
            proc = subprocess.run(
                cmd, capture_output=True, text=True, encoding="utf-8",
                errors="replace", timeout=timeout, check=False,
            )
        except subprocess.TimeoutExpired:
            return {"ok": False, "alias": alias, "error": f"SSH 超时（>{timeout}s）",
                    "stdout": "", "stderr": "", "returncode": -1}
        except OSError as exc:
            return {"ok": False, "alias": alias, "error": f"{type(exc).__name__}: {exc}",
                    "stdout": "", "stderr": "", "returncode": -1}
        return {
            "ok": proc.returncode == 0,
            "alias": alias,
            "target": host.target,
            "stdout": proc.stdout or "",
            "stderr": proc.stderr or "",
            "returncode": proc.returncode,
        }

    def probe(self, alias: str, timeout: int = 15) -> dict[str, Any]:
        """探活：跑一句远端 echo，附带主机基本信息。"""
        r = self.run(alias, "echo __KUNAI_OK__; hostname; uname -s 2>/dev/null || ver", timeout)
        out = r.get("stdout", "")
        alive = "__KUNAI_OK__" in out
        lines = [ln.strip() for ln in out.splitlines() if ln.strip() and "__KUNAI_OK__" not in ln]
        return {
            "alias": alias,
            "alive": alive,
            "hostname": lines[0] if lines else "",
            "os": lines[1] if len(lines) > 1 else "",
            "error": "" if alive else (r.get("stderr") or r.get("error") or "无响应"),
        }

    def probe_all(self, timeout: int = 15) -> list[dict[str, Any]]:
        return [self.probe(h.alias, timeout) for h in self.list()]

    # -- 内部 -----------------------------------------------------------
    @staticmethod
    def _harden(path: Path) -> None:
        """收紧私钥文件权限：POSIX 600；Windows 尽力去掉组/其他用户继承。"""
        try:
            path.chmod(stat.S_IRUSR | stat.S_IWUSR)  # 0o600
        except OSError:
            pass
        if os.name == "nt":  # pragma: no cover - 仅 Windows 生效
            try:
                subprocess.run(
                    ["icacls", str(path), "/inheritance:r", "/grant:r",
                     f"{os.getenv('USERNAME', '*SID')}:(F)"],
                    capture_output=True, check=False, timeout=10,
                )
            except (OSError, subprocess.TimeoutExpired):
                pass
