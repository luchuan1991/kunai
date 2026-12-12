"""SSH 通道：AutoDL 上真正可用的执行方式。

为什么不用 Jupyter 守候通道
--------------------------
实测（2026-11-29，一台 4080S-32G 实例）发现两件事，任一件都足以让守候通道不可用：

1. **Jupyter 与 SSH 看到的不是同一个文件系统**。
   通过 Jupyter 上传 `run.sh` / `go` 到 `/root/autodl-nas/kunai/jobs/<id>/`，
   再 `ssh` 进去 `ls` 同一路径，只有 `start_command` 自己写的 `state.txt`，没有那两个文件；
   反过来 Jupyter 也看不到 `state.txt`。守候通道的整个前提（"传文件给对方读"）不成立。
2. **镜像里 `python` 不在非登录 shell 的 PATH**。
   `bash run.sh` 里 `python job.py` 直接 `command not found`；正确做法是
   `bash -lc`（登录 shell，conda 已激活）或显式 `export PATH=/root/miniconda3/bin:$PATH`。

所以这条通道改成：**pscp/scp 传文件 + ssh 执行 + 打包回传产物**，全程不碰 Jupyter。

后端选择
--------
* Windows：PuTTY 的 ``plink`` / ``pscp``（多数机器有；没有就装 PuTTY 或 OpenSSH）
* Linux/macOS：``ssh`` / ``scp`` + ``sshpass``（AutoDL 给的是密码，不是密钥）

主机指纹：``plink`` 首次连接会拒绝未知主机。这里先连一次，从错误信息里取
``SHA256:...`` 再带上重试——等价于 paramiko 的 ``AutoAddPolicy``，但不需要装 paramiko
（本机实测环境装不上它）。
"""
from __future__ import annotations

import base64
import io
import re
import shutil
import subprocess
import tarfile
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

#: 常见 PuTTY 安装位置（Windows 下 PATH 里通常没有）
_PUTTY_DIRS = (
    r"C:\Program Files\PuTTY",
    r"C:\Program Files (x86)\PuTTY",
)


@dataclass
class SshResult:
    ok: bool
    log: str = ""
    files: dict[str, bytes] = field(default_factory=dict)
    elapsed_s: float = 0.0
    exit_code: int = 0


def _find(tool: str) -> str:
    """在 PATH 与常见 PuTTY 目录里找可执行文件。"""
    hit = shutil.which(tool)
    if hit:
        return hit
    for d in _PUTTY_DIRS:
        p = Path(d) / f"{tool}.exe"
        if p.is_file():
            return str(p)
    return ""


class SshRunner:
    """一次远程任务：建目录 → 传文件 → 执行 → 收产物。

    每个方法都返回/抛出可读信息，绝不静默失败：这条链路上"没反应"比"报错"更难查。
    """

    def __init__(self, host: str, port: int, password: str = "",
                 user: str = "root", keyfile: str = "", timeout: int = 60):
        if not host or not port:
            raise ValueError("SSH 需要 host 与 port（见实例详情里的 ssh_command）")
        self.host = host
        self.port = int(port)
        self.user = user or "root"
        self.password = password
        self.keyfile = keyfile
        self.timeout = timeout
        self.hostkey = ""
        self._plink = _find("plink")
        self._pscp = _find("pscp")
        self._ssh = _find("ssh")
        self._scp = _find("scp")
        self._sshpass = _find("sshpass")
        if not (self._plink and self._pscp) and not self._ssh:
            raise RuntimeError(
                "找不到可用的 SSH 客户端：Windows 请安装 PuTTY（plink/pscp）或启用 OpenSSH；"
                "Linux/macOS 请安装 sshpass（AutoDL 提供的是密码登录）")

    # ------------------------------------------------------------------ 底层
    def _base(self, tool: str) -> list[str]:
        """拼 plink/pscp 或 ssh/scp 的公共参数。"""
        if tool in ("plink", "pscp"):
            prog = self._plink if tool == "plink" else self._pscp
            args = [prog, "-P", str(self.port)]
            if self.password:
                args += ["-pw", self.password]
            if self.hostkey:
                args += ["-hostkey", self.hostkey]
            return args + ["-batch"]
        # OpenSSH：密码只能靠 sshpass 包一层（ssh 不支持从参数读密码）
        prog = self._ssh if tool == "ssh" else self._scp
        args: list[str] = []
        if self._sshpass and self.password:
            args += [self._sshpass, "-p", self.password]
        args += [prog, "-p" if tool == "ssh" else "-P", str(self.port)]
        if self.keyfile:
            args += ["-i", self.keyfile]
        return args + ["-o", "StrictHostKeyChecking=accept-new"]

    def _exec(self, command: str, timeout: int | None = None) -> tuple[int, str, str]:
        if self._plink:
            args = self._base("plink") + [f"{self.user}@{self.host}", command]
        else:
            args = self._base("ssh") + [f"{self.user}@{self.host}", command]
        proc = subprocess.run(args, capture_output=True, text=True,
                              timeout=timeout or self.timeout)
        err = proc.stderr or ""
        # 首次连接：从拒绝信息里取指纹后重试一次
        if not self.hostkey and "host key is not cached" in err:
            m = re.search(r"SHA256:[A-Za-z0-9+/=]+", err)
            if m:
                self.hostkey = m.group(0)
                return self._exec(command, timeout)
        return proc.returncode, proc.stdout or "", err

    def _put(self, data: bytes, remote: str) -> None:
        with tempfile.TemporaryDirectory() as td:
            local = Path(td) / "payload.bin"
            local.write_bytes(data)
            if self._pscp:
                args = self._base("pscp") + [str(local), f"{self.user}@{self.host}:{remote}"]
            else:
                args = self._base("scp") + [str(local), f"{self.user}@{self.host}:{remote}"]
            proc = subprocess.run(args, capture_output=True, text=True, timeout=self.timeout)
        if proc.returncode != 0:
            err = (proc.stderr or "").strip()
            if not self.hostkey and "host key" in err.lower():
                m = re.search(r"SHA256:[A-Za-z0-9+/=]+", err)
                if m:
                    self.hostkey = m.group(0)
                    return self._put(data, remote)
            raise RuntimeError(f"上传 {remote} 失败：{err[:200]}")

    def ready(self) -> tuple[bool, str]:
        """连通性 + 指纹探测。返回 (是否可用, 说明)。"""
        try:
            rc, out, err = self._exec("echo SSH_OK; command -v python3 || true", timeout=45)
        except Exception as exc:  # noqa: BLE001
            return False, f"{type(exc).__name__}: {exc}"
        if "SSH_OK" in out:
            return True, out.replace("SSH_OK", "").strip() or "已连通"
        return False, (err or out or "未知错误").strip()[:200]

    # ------------------------------------------------------------------ 主流程
    def run(self, script: str, files: dict[str, bytes], workdir: str,
            timeout: int = 3600) -> SshResult:
        """执行一个 bash 脚本并回传 ``outputs/`` 下的产物。

        ``script`` 是 bash（由 :func:`app.compute_jobs.to_bash` 生成）；
        ``files`` 是要一起传上去的数据，键是相对 ``workdir`` 的路径。
        """
        t0 = time.time()
        # LF 归一是必需的：CRLF 会让 bash 把 ``job.py\\r`` 当文件名
        script = script.replace("\r\n", "\n")
        rc, out, err = self._exec(f"mkdir -p {workdir} && echo READY", timeout=60)
        if "READY" not in out:
            raise RuntimeError(f"创建远端目录失败：{(err or out)[:200]}")

        payload = script.encode("utf-8")
        self._put(payload, f"{workdir}/run.sh")
        for name, data in files.items():
            self._put(data.replace(b"\r\n", b"\n") if name.endswith((".csv", ".txt", ".json", ".jsonl")) else data,
                      f"{workdir}/{name}")

        # bash -lc：登录 shell 才有 conda 的 PATH（``python`` 在 /root/miniconda3/bin）
        cmd = (f"bash -lc 'cd {workdir} && bash run.sh > log.txt 2>&1; "
               f"echo __EXIT__$?; "
               f"tar -czf - outputs 2>/dev/null | base64 -w0'")
        rc2, out2, err2 = self._exec(cmd, timeout=timeout)
        log, files_out, code = "", {}, rc2
        if "__EXIT__" in out2:
            head, _, tail = out2.partition("__EXIT__")
            num, _, b64 = tail.partition("\n")
            try:
                code = int(num.strip())
            except ValueError:
                code = rc2
            blob = (b64 or "").strip()
            if blob:
                files_out = _untar(base64.b64decode(blob))
        else:
            log = (err2 or out2 or "远端没有返回 __EXIT__ 标记")[:2000]
        # 日志单独取一次（放进 tar 里也行，但单独取便于失败时也能看到）
        rcl, log2, _ = self._exec(f"cat {workdir}/log.txt 2>/dev/null", timeout=60)
        if log2:
            log = log2
        return SshResult(ok=code == 0, log=log, files=files_out,
                         elapsed_s=round(time.time() - t0, 1), exit_code=code)


def _untar(blob: bytes) -> dict[str, bytes]:
    """解开产物 tar.gz，键变成 ``outputs/`` 之后的相对路径（与 Jupyter 通道一致）。"""
    out: dict[str, bytes] = {}
    try:
        with tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz") as tf:
            for m in tf.getmembers():
                if not m.isfile():
                    continue
                f = tf.extractfile(m)
                if f is None:
                    continue
                name = m.name
                if name.startswith("./"):
                    name = name[2:]
                out[name[len("outputs/"):] if name.startswith("outputs/") else name] = f.read()
    except tarfile.TarError:
        return {}
    return out


def from_instance(info: dict) -> SshRunner:
    """从 AutoDL 的 ``snapshot()`` 结果构造 runner。"""
    host = info.get("proxy_host") or ""
    port = info.get("ssh_port") or 0
    return SshRunner(host=host, port=int(port), password=str(info.get("root_password") or ""))


def available() -> bool:
    """本机有没有可用 SSH 客户端（供界面提示）。"""
    try:
        return bool((_find("plink") and _find("pscp")) or _find("ssh"))
    except Exception:  # noqa: BLE001
        return False


__all__ = ["SshRunner", "SshResult", "from_instance", "available"]
