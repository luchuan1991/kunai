"""远程 GPU 节点接入 (SSH).

设计前提 (实测于 2026-12-07):
  本机是 QEMU 虚拟机, 无 NVIDIA 显卡.
  目标节点 10.1.12.5:22 (Host ai4) 当前 ICMP 不通、SSH 22 端口超时,
  需信管办开通 VPN 白名单后方可直连.
  堡垒机 172.16.201.5:62222 (Host hb) 可达, 但仅支持交互式密码登录,
  不适用于无人值守的自动化.

因此这里的设计原则:
  - 连接不上时快速失败并给出可操作提示, 不无限重试
  - 所有远程任务走"上传脚本 -> 执行 -> 拉回产物"三段式
  - 远程目录与本地 run 目录一一对应, 便于断点续跑定位
"""

from __future__ import annotations

import logging
import re
import shlex
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

log = logging.getLogger("labkit.remote")


@dataclass
class RemoteTarget:
    """SSH 目标. host 可以是 ~/.ssh/config 里的别名."""

    host: str = "ai4"
    user: str | None = None
    port: int = 22
    workdir: str = "~/labkit"
    conda_env: str | None = None
    connect_timeout: int = 10

    def ssh_cmd(self) -> list[str]:
        cmd = ["ssh", "-o", f"ConnectTimeout={self.connect_timeout}",
               "-o", "BatchMode=yes", "-o", "ServerAliveInterval=30"]
        if self.port != 22:
            cmd += ["-p", str(self.port)]
        dest = f"{self.user}@{self.host}" if self.user else self.host
        return cmd + [dest]


@dataclass
class RemoteResult:
    ok: bool
    stdout: str
    stderr: str
    returncode: int
    duration: float

    def tail(self, n: int = 30) -> str:
        return "\n".join((self.stdout + "\n" + self.stderr).strip().splitlines()[-n:])


class RemoteGPU:
    """远程 GPU 节点操作封装.

    用法:
        gpu = RemoteGPU(RemoteTarget(host="ai4"))
        st = gpu.probe()          # 先探测, 不通立刻给出原因
        if st["reachable"]:
            gpu.push(some_script)
            gpu.run("python train.py --epochs 100", timeout=3600)
            gpu.pull("/remote/out", local_dir)
    """

    def __init__(self, target: RemoteTarget) -> None:
        self.target = target

    # ---------- 连通性 ----------

    def probe(self) -> dict[str, Any]:
        """返回可达性、GPU 列表、Python/conda 环境情况."""
        info: dict[str, Any] = {"host": self.target.host, "reachable": False}
        try:
            r = self._ssh("hostname && echo '---' && "
                          "command -v nvidia-smi >/dev/null && "
                          "nvidia-smi --query-gpu=index,name,memory.total,"
                          "driver_version --format=csv,noheader || echo 'NO_GPU'"
                          " && echo '---' && "
                          "(command -v python3 || command -v python || echo NO_PYTHON)"
                          " && echo '---' && "
                          "(command -v conda || echo NO_CONDA)",
                          timeout=self.target.connect_timeout + 10)
            if r.returncode != 0:
                info["error"] = self._diagnose(r)
                return info
            parts = [p.strip() for p in r.stdout.split("---")]
            info["reachable"] = True
            info["hostname"] = parts[0] if parts else ""
            gpu_raw = parts[1] if len(parts) > 1 else ""
            info["gpus"] = [] if "NO_GPU" in gpu_raw else [
                line.strip() for line in gpu_raw.splitlines() if line.strip()]
            info["python"] = parts[2].strip() if len(parts) > 2 else ""
            info["conda"] = parts[3].strip() if len(parts) > 3 else ""
            return info
        except subprocess.TimeoutExpired:
            info["error"] = f"连接 {self.target.host} 超时"
            return info
        except FileNotFoundError:
            info["error"] = "本机未找到 ssh 客户端"
            return info

    @staticmethod
    def _diagnose(r: RemoteResult) -> str:
        text = (r.stderr or "") + (r.stdout or "")
        if "timed out" in text.lower() or r.returncode == 255:
            return ("SSH 连接超时. 常见原因: (1) 未连 VPN 或 IP 白名单未开通; "
                    "(2) 目标节点关机或 SSH 服务未启动; (3) 端口不是 22.")
        if "Permission denied" in text:
            return "认证失败. 检查密钥是否已加入目标机 authorized_keys."
        if "Host key verification failed" in text:
            return "主机密钥不匹配. 在确认目标机身份后执行 ssh-keygen -R <host> 清除旧记录."
        return (r.stderr or "未知错误").strip()[:300]

    # ---------- 传输 ----------

    def push(self, local: str | Path, remote_path: str | None = None) -> bool:
        local = Path(local)
        dest_dir = remote_path or self.target.workdir
        self._ssh(f"mkdir -p {shlex.quote(dest_dir)}", timeout=30)
        dest = f"{self.target.host}:{dest_dir}/{local.name}"
        r = subprocess.run(["scp", "-o", "BatchMode=yes", str(local), dest],
                           capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=300)
        if r.returncode != 0:
            log.error("上传失败: %s", r.stderr[:300])
            return False
        return True

    def pull(self, remote_path: str, local_dir: str | Path) -> bool:
        Path(local_dir).mkdir(parents=True, exist_ok=True)
        r = subprocess.run(
            ["scp", "-r", "-o", "BatchMode=yes",
             f"{self.target.host}:{remote_path}", str(local_dir)],
            capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=1800)
        if r.returncode != 0:
            log.error("下载失败: %s", r.stderr[:300])
            return False
        return True

    # ---------- 执行 ----------

    def run(self, command: str, *, timeout: float = 3600,
            env: dict[str, str] | None = None) -> RemoteResult:
        """在远程执行命令. conda_env 指定时先激活环境."""
        prefix = ""
        if self.target.conda_env:
            prefix = (f"source $(conda info --base)/etc/profile.d/conda.sh && "
                      f"conda activate {shlex.quote(self.target.conda_env)} && ")
        if env:
            prefix += " ".join(f"{k}={shlex.quote(v)}" for k, v in env.items()) + " "
        return self._ssh(prefix + command, timeout=timeout)

    def submit_nohup(self, command: str, log_name: str = "task.log") -> str:
        """提交长任务到后台, 返回可用于 poll 的 task id.

        解决 SSH 会话断开导致训练被杀的问题.
        """
        task_id = time.strftime("%Y%m%d-%H%M%S")
        remote_log = f"{self.target.workdir}/logs/{task_id}-{log_name}"
        script = (f"mkdir -p {self.target.workdir}/logs && "
                  f"nohup setsid bash -lc {shlex.quote(command)} "
                  f">> {shlex.quote(remote_log)} 2>&1 & echo $!")
        r = self._ssh(script, timeout=30)
        pid = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else ""
        log.info("远程任务已提交 pid=%s log=%s", pid, remote_log)
        return task_id

    def poll(self, task_id: str, log_name: str = "task.log") -> dict[str, Any]:
        remote_log = f"{self.target.workdir}/logs/{task_id}-{log_name}"
        r = self._ssh(f"tail -n 20 {shlex.quote(remote_log)} 2>/dev/null; "
                      f"echo '---RUNNING---'; "
                      f"pgrep -f {shlex.quote(task_id)} >/dev/null && echo RUNNING || echo DONE",
                      timeout=30)
        running = "RUNNING" in r.stdout
        return {"task_id": task_id, "running": running, "tail": r.stdout[:2000]}

    # ---------- 内部 ----------

    def _ssh(self, command: str, timeout: float = 60) -> RemoteResult:
        t0 = time.time()
        try:
            r = subprocess.run(self.target.ssh_cmd() + [command],
                               capture_output=True, text=True, encoding="utf-8",
                               errors="replace", timeout=timeout)
            return RemoteResult(r.returncode == 0, r.stdout or "", r.stderr or "",
                                r.returncode, time.time() - t0)
        except subprocess.TimeoutExpired:
            return RemoteResult(False, "", f"命令超时({timeout}s)", -1, time.time() - t0)
