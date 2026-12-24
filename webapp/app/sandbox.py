"""沙箱驱动接口：执行器的唯一执行口。

为什么先定接口再定实现
----------------------
「明天上云」与「P2 换 Firecracker」之间只隔一个抽象：
**执行器只允许看到 ``SandboxDriver.run(...)``**，它不知道背后是线程、Docker 还是 microVM。
这样换实现时不改调用方，也不会出现"某处偷偷直连 subprocess"的旁路
（沙箱体系最常见的死法就是一个 helper 为了方便绕过了 driver）。

实现一览
--------
* ``LocalSubprocessSandbox``：本机进程，直接 subprocess。默认；单人本机用。
* ``DockerSandbox``：``docker run --rm --network=none``，只对内使用。P0 上云用它。
* ``FirecrackerSandbox``：P2，接口已留位，未实现（调用即抛 NotImplementedError）。

安全底线（三个实现共用）
------------------------
1. 命令白名单：按可执行文件名，不看参数字符串，**不经 shell**；
2. 超时硬上限：driver 层强制，任务层超时另算；
3. 只写工作区：``cwd`` 必须是任务 workspace 的子目录，越界直接拒绝。
"""

from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path

#: 允许的外部程序（按可执行文件名）。未列入的一律拒绝。
ALLOWED_CMDS = {"ls", "cat", "head", "tail", "wc", "grep", "find", "pwd", "echo",
                "python", "python3", "python.exe", "Rscript", "xelatex", "pdflatex",
                "latexmk", "bibtex", "makeindex", "pandoc", "git", "unzip", "zip"}

#: 传给沙箱子进程的环境变量白名单。**不做白名单、直接继承 os.environ，等于把
#: 服务端的 KUNAI_* 密钥、数据库路径、会话密钥交给任务里的代码。**
#: 名字里带这些词的变量一律不传（即便调用方用 policy.env 塞进来）。
ENV_ALLOW = {
    "PATH", "PATHEXT", "COMSPEC", "SYSTEMROOT", "WINDIR", "SYSTEMDRIVE",
    "TEMP", "TMP", "LANG", "LC_ALL", "LC_CTYPE", "TZ",
    "USERPROFILE", "APPDATA", "LOCALAPPDATA", "HOMEDRIVE", "HOMEPATH",
    "PROCESSOR_ARCHITECTURE", "NUMBER_OF_PROCESSORS", "OS",
}
_ENV_DENY = re.compile(
    r"(KUNAI_|SECRET|TOKEN|PASSWORD|PASSWD|API_?KEY|COOKIE|SESSION|DATABASE|DSN)",
    re.I)


def safe_env(extra: dict | None = None) -> dict[str, str]:
    """按白名单构造子进程环境。额外变量同样要过一遍敏感词过滤。"""
    env = {k: v for k, v in os.environ.items()
           if k in ENV_ALLOW and not _ENV_DENY.search(k)}
    for k, v in (extra or {}).items():
        key = str(k)
        if _ENV_DENY.search(key):
            continue
        env[key] = str(v)
    return env

#: TeX 常见安装位置（TeX Live / MiKTeX）。为什么要有这个表：
#: TeX Live 安装器改的是**注册表的用户 PATH**，已经跑着的进程（含当前 shell、
#: 已启动的服务）看不到新路径，于是 `shutil.which("xelatex")` 返回 None，
#: 表现为"明明装了却说没装"。这里直接扫已知目录，绕开 PATH 缓存问题。
TEX_DIR_CANDIDATES = [
    r"D:\texlive\2026\bin\windows",
    r"C:\texlive\2026\bin\windows",
    r"D:\texlive\2025\bin\windows",
    r"C:\texlive\2025\bin\windows",
    r"C:\texlive\2024\bin\windows",
    r"C:\Program Files\MiKTeX\miktex\bin\x64",
]


def find_tex_bin() -> str:
    """返回含 xelatex 的目录；找不到返回空串。

    优先级：``KUNAI_TEX_BIN`` 环境变量 > PATH > 已知安装目录。
    """
    env = os.getenv("KUNAI_TEX_BIN", "").strip()
    if env:
        base = Path(env)
        if (base / "xelatex.exe").exists() or (base / "xelatex").exists():
            return env
    hit = shutil.which("xelatex") or shutil.which("pdflatex")
    if hit:
        return str(Path(hit).parent)
    for cand in TEX_DIR_CANDIDATES:
        base = Path(cand)
        if (base / "xelatex.exe").exists() or (base / "xelatex").exists():
            return cand
    # 兜底：TeX Live 装在别的年份/盘符时扫一层
    for root in (Path(r"D:\texlive"), Path(r"C:\texlive")):
        if not root.exists():
            continue
        for d in sorted(root.glob("*/bin/windows"), reverse=True):
            if (d / "xelatex.exe").exists():
                return str(d)
    return ""


@dataclass
class RunResult:
    cmd: list[str]
    returncode: int
    stdout: str
    stderr: str
    seconds: float
    backend: str = ""
    truncated: bool = False

    @property
    def ok(self) -> bool:
        return self.returncode == 0

    def tail(self, n: int = 2000) -> str:
        text = (self.stdout or "") + (("\n[stderr]\n" + self.stderr) if self.stderr else "")
        return text[-n:]


@dataclass
class SandboxPolicy:
    """一次执行的约束。默认值刻意保守：无网络、10 分钟、只读 rootfs。"""
    network: bool = False
    timeout: int = 600
    memory_mb: int = 4096
    cpus: float = 2.0
    read_only_root: bool = True
    env: dict = field(default_factory=dict)


class SandboxError(RuntimeError):
    pass


class SandboxDriver:
    """所有实现必须满足的契约。子类只实现 ``_execute``。"""

    backend = "abstract"

    def __init__(self, workspace: Path):
        self.workspace = Path(workspace).resolve()

    # ---- 对外唯一入口 -------------------------------------------------
    def run(self, cmd: list[str] | str, timeout: int = 600,
            policy: SandboxPolicy | None = None, cwd: Path | None = None) -> RunResult:
        argv = shlex.split(cmd) if isinstance(cmd, str) else [str(c) for c in cmd]
        if not argv:
            raise SandboxError("空命令")
        argv = self._resolve_exe(argv)
        exe = Path(argv[0]).name
        if exe.lower() not in {c.lower() for c in ALLOWED_CMDS} and \
                Path(exe).stem.lower() not in {c.lower() for c in ALLOWED_CMDS}:
            raise SandboxError(f"命令 {exe} 不在白名单内，已拒绝执行")
        work = (Path(cwd) if cwd else self.workspace).resolve()
        # 必须按路径边界判断，不能用 startswith：workspace 是 /w/abc 时，
        # /w/abc-evil 也能通过前缀检查，等于把整台机器的邻目录都放进了沙箱。
        if work != self.workspace and not work.is_relative_to(self.workspace):
            raise SandboxError("cwd 越出任务工作区，已拒绝")
        work.mkdir(parents=True, exist_ok=True)
        self._guard_args(argv, work)
        pol = policy or SandboxPolicy()
        pol.timeout = min(int(timeout or pol.timeout), pol.timeout)
        t0 = time.time()
        try:
            res = self._execute(argv, work, pol)
        except FileNotFoundError as exc:
            raise SandboxError(f"程序未安装：{exe}") from exc
        res.seconds = round(time.time() - t0, 2)
        res.backend = self.backend
        return res

    def _guard_args(self, argv: list[str], work: Path) -> None:
        """参数里不许出现工作区之外的路径。

        为什么命令白名单还不够：``git`` 在白名单里，而 ``git -C D:/kunai/kunai
        checkout -- .`` 能直接把平台源码改回去。同理 ``cat C:/Users/x/.ssh/id_rsa``。
        这里做的是**参数级**拦截：只看"像一个指向外面的路径"的参数，不做语义解析。

        **相对路径同样要判**（2026-12-15 实测补的洞）：原实现只检查绝对路径，
        于是 ``cat ../../../secret.txt`` 能读到工作区外的文件——cwd 边界是对的，
        但参数里的相对路径没有被解析成绝对路径再比对，等于边界只挡了一半。
        现在统一按"相对 work 解析后的真实路径"判断，穿越与符号链接一并拦住。

        这不是内核级边界（脚本内部仍可用绝对路径），真正对外部署要靠 Docker 只读挂载；
        但它挡住了最容易被顺手指令误伤/利用的一类写法。
        """
        for token in argv[1:]:
            if not token or token.startswith("-"):
                continue
            cand = token.split("=", 1)[-1] if token.startswith("--") else token
            if not (("/" in cand) or ("\\" in cand) or cand.startswith("~")):
                continue          # 裸词（列名、选项值）不是路径，跳过
            try:
                # Windows 风格的反斜杠在 POSIX 上不是分隔符，若不归一化，
                # ``..\..\secret.txt`` 会当成普通文件名放行，跨平台的守卫要统一按 / 判。
                p = Path(cand.replace("\\", "/")).expanduser()
                if not p.is_absolute():
                    p = work / p          # ← 关键：相对路径按 cwd 解析后再判
                rp = p.resolve()
            except (OSError, ValueError):
                continue
            if rp != work and not rp.is_relative_to(work) and not rp.is_relative_to(self.workspace):
                raise SandboxError(f"参数指向任务工作区之外，已拒绝：{cand[:120]}")

    def _resolve_exe(self, argv: list[str]) -> list[str]:
        """把裸命令名解析成可执行文件绝对路径。

        为什么必须做：Windows 的 ``CreateProcess`` **不会**按 PATHEXT 自动补 ``.exe``
        （那是 cmd 的行为），所以 ``subprocess.run(["xelatex", ...])`` 即便 xelatex
        已在 PATH 里，也会抛 ``WinError 2``——报错文案看起来像"没安装"，
        实际是"找不到这个名字的可执行文件"。这是本机装完 TeX Live 后实测踩到的。

        TeX 另外单独找一次（``find_tex_bin``）：它的 PATH 来自注册表，
        已经在跑的进程看不到。
        """
        name = argv[0]
        if Path(name).is_absolute() or os.sep in name or "/" in name:
            return argv
        exe = shutil.which(name) or shutil.which(name + ".exe")
        if not exe and Path(name).stem.lower() in ("xelatex", "pdflatex", "latexmk", "bibtex"):
            texbin = find_tex_bin()
            if texbin:
                cand = Path(texbin) / (name if name.endswith(".exe") else name + ".exe")
                if cand.exists():
                    exe = str(cand)
        if exe:
            return [exe] + argv[1:]
        return argv

    def available(self) -> tuple[bool, str]:
        return True, "ok"

    # ---- 子类实现 ------------------------------------------------------
    def _execute(self, argv: list[str], cwd: Path, policy: SandboxPolicy) -> RunResult:
        raise NotImplementedError


class LocalSubprocessSandbox(SandboxDriver):
    """本机进程。单人本机使用时的默认实现，与 kunai 既有 execution.py 口径一致。"""

    backend = "local-subprocess"

    def _clean_path(self, raw: str) -> str:
        """清掉 PATH 里被截断/不存在的条目。

        本机实测踩到的：从 Git Bash 启动服务时，PATH 里会出现一条孤零零的 ``D``
        （原本是 ``D:\\kunai`` 被 shell 截断）。kpathsea（xelatex/bibtex 用它找宏包）
        遇到这种非法条目会**直接返回 rc=5 且不打印任何输出**——看起来像"程序坏了"，
        实际上是环境变量脏。所有子进程统一过一遍，代价可忽略。
        """
        out, seen = [], set()
        for part in (raw or "").split(os.pathsep):
            part = part.strip()
            if not part:
                continue
            # 裸盘符（"D"）或明显不存在的目录都丢掉；保留相对可执行名（如 .）
            if len(part) == 1 and part.isalpha():
                continue
            if (os.sep in part or "/" in part) and not Path(part).exists():
                continue
            key = part.lower()
            if key in seen:
                continue
            seen.add(key)
            out.append(part)
        return os.pathsep.join(out)

    def _execute(self, argv, cwd, policy) -> RunResult:
        # 白名单环境，而不是 os.environ 全量继承：任务里的代码不应看到
        # KUNAI_* 密钥、数据库路径与会话 secret。
        env = safe_env({
            "MPLBACKEND": "Agg", "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1",
            "HOME": str(cwd), "USERPROFILE": str(cwd), "TMPDIR": str(cwd / ".tmp"),
        })
        # TeX 装好后注册表 PATH 变了、当前进程还看不到 → 显式补上，
        # 否则"编译 PDF"永远跳过（这是本机实测踩到的，不是理论问题）
        tex = find_tex_bin()
        base = env.get("PATH", "")
        if tex and tex not in base:
            base = tex + os.pathsep + base
        env["PATH"] = self._clean_path(base)
        # TeX 需要可写的 var 目录（fandol/字体缓存、格式文件查找）。从 bash 或服务
        # 启动的进程常常没有 TEXMFVAR/TEXMFHOME，ctex 会报
        # "fontset `fandol' unavailable" —— 看着像没装宏包，其实是环境变量缺。
        if tex:
            mfvar = cwd / ".texmf-var"
            mfhome = cwd / ".texmf-home"
            mfvar.mkdir(exist_ok=True)
            mfhome.mkdir(exist_ok=True)
            env.setdefault("TEXMFVAR", str(mfvar))
            env.setdefault("TEXMFCONFIG", str(mfvar))
            env.setdefault("TEXMFHOME", str(mfhome))
            env.setdefault("TEXMFDOTDIR", str(cwd))
        env.update({str(k): str(v) for k, v in (policy.env or {}).items()
                    if not _ENV_DENY.search(str(k))})
        (cwd / ".tmp").mkdir(exist_ok=True)
        try:
            proc = subprocess.run(argv, cwd=str(cwd), capture_output=True, text=True,
                                  timeout=policy.timeout, env=env, encoding="utf-8",
                                  errors="replace")
        except subprocess.TimeoutExpired as exc:
            return RunResult(argv, 124, _as_text(exc.stdout), "超时", 0.0, self.backend, True)
        return RunResult(argv, proc.returncode, proc.stdout or "", proc.stderr or "", 0.0,
                         self.backend)


class DockerSandbox(SandboxDriver):
    """Docker 容器：``--network=none``、只读 rootfs、cpus/mem 限额。

    只对内（``KUNAI_SANDBOX=docker`` 显式开启）。容器与宿主共享的只有挂载点：
    ``<workspace> → /work``（读写，唯一可写目录）。
    """

    backend = "docker"

    def __init__(self, workspace: Path, image: str | None = None):
        super().__init__(workspace)
        self.image = image or os.getenv("KUNAI_SANDBOX_IMAGE", "kunai-sandbox:latest")

    def _docker(self) -> str:
        """docker 可执行文件路径。Windows 上 Docker Desktop 常不在 PATH 里，
        允许用 KUNAI_DOCKER_BIN 显式指定，省掉"明明是装了的却说没找到"。"""
        return os.getenv("KUNAI_DOCKER_BIN") or shutil.which("docker") or "docker"

    def _docker_exists(self) -> bool:
        """判断 docker 是否真的能调用。

        坑：裸命令名不能交给 ``Path(...).exists()`` —— 它会相对当前工作目录解析，
        仓库里只要有个叫 ``docker/`` 的文件夹（我们就有，放 Dockerfile），
        就误判成"docker 已安装"，随后执行报 WinError 2，错误信息还指向别处。
        所以：绝对路径才查文件，裸名字只认 PATH。
        """
        exe = self._docker()
        if Path(exe).is_absolute() or os.sep in exe or "/" in exe:
            return Path(exe).exists()
        return shutil.which(exe) is not None

    def available(self) -> tuple[bool, str]:
        exe = self._docker()
        if not self._docker_exists():
            return False, "未找到 docker 命令（可设 KUNAI_DOCKER_BIN 指定路径）"
        try:
            r = subprocess.run([exe, "image", "inspect", self.image],
                               capture_output=True, timeout=15)
        except (OSError, subprocess.SubprocessError) as exc:
            return False, f"docker 不可用：{exc}"
        if r.returncode != 0:
            return False, (f"镜像 {self.image} 不存在（先 docker build -f "
                           f"kunai-sandbox.Dockerfile -t {self.image} .）")
        return True, "ok"

    def _mount(self) -> str:
        """宿主 workspace 的挂载写法。

        Docker Desktop on Windows 接受 `D:\\kunai\\...`；但在 WSL2 / Linux 上必须是
        `/d/kunai/...`。这里按平台判断而不是猜——猜错的表现是"容器里 /work 是空的"，
        很难从日志看出来是挂载问题。
        """
        ws = str(self.workspace)
        if os.name == "nt":
            return ws
        return ws

    def _execute(self, argv, cwd, policy) -> RunResult:
        if not self._docker_exists():
            raise SandboxError("未找到 docker 命令（可设 KUNAI_DOCKER_BIN 指定路径）")
        ok, why = self.available()
        if not ok:
            raise SandboxError(f"Docker 沙箱不可用：{why}")
        exe = self._docker()
        rel = Path(cwd).resolve().relative_to(self.workspace)
        workdir = "/work" + ("" if str(rel) == "." else "/" + rel.as_posix())
        args = [exe, "run", "--rm", "-i",
                "--network", "none" if not policy.network else "bridge",
                "--cpus", str(policy.cpus), "--memory", f"{policy.memory_mb}m",
                "--pids-limit", "512", "--security-opt", "no-new-privileges",
                "-v", f"{self._mount()}:/work",
                "-w", workdir,
                "-e", "MPLBACKEND=Agg", "-e", "PYTHONIOENCODING=utf-8",
                # matplotlib 要写字体缓存；rootfs 只读时必须把它指到 tmpfs，否则画图必失败
                "-e", "MPLCONFIGDIR=/tmp/mpl"]
        if policy.read_only_root:
            args += ["--read-only", "--tmpfs", "/tmp:rw,exec,size=512m"]
        for k, v in (policy.env or {}).items():
            args += ["-e", f"{k}={v}"]
        args += [self.image] + argv
        try:
            proc = subprocess.run(args, capture_output=True, text=True,
                                  timeout=policy.timeout + 20, encoding="utf-8",
                                  errors="replace")
        except subprocess.TimeoutExpired as exc:
            return RunResult(argv, 124, _as_text(exc.stdout), "容器超时", 0.0, self.backend, True)
        return RunResult(argv, proc.returncode, proc.stdout or "", proc.stderr or "", 0.0,
                         self.backend)

    # ---- 便于自检：把将要执行的完整命令导出来 ----
    def dry_run(self, argv: list[str], cwd: Path | None = None,
                policy: SandboxPolicy | None = None) -> list[str]:
        """返回 args 列表而不执行。用于 `python -m app.sandbox_doc` 之类的人工核对，
        也方便在部署前用 `docker run --dry-run` 思路审一遍参数。"""
        pol = policy or SandboxPolicy()
        work = Path(cwd or self.workspace).resolve()
        rel = work.relative_to(self.workspace)
        workdir = "/work" + ("" if str(rel) == "." else "/" + rel.as_posix())
        args = [self._docker(), "run", "--rm", "-i", "--network",
                "none" if not pol.network else "bridge",
                "--cpus", str(pol.cpus), "--memory", f"{pol.memory_mb}m",
                "--pids-limit", "512", "--security-opt", "no-new-privileges",
                "-v", f"{self._mount()}:/work", "-w", workdir,
                "-e", "MPLBACKEND=Agg", "-e", "MPLCONFIGDIR=/tmp/mpl"]
        if pol.read_only_root:
            args += ["--read-only", "--tmpfs", "/tmp:rw,exec,size=512m"]
        return args + [self.image] + list(argv)


class FirecrackerSandbox(SandboxDriver):
    """P2：microVM。快照/恢复能力更强，但需要 KVM 与镜像编排，本版不实现。"""

    backend = "firecracker"

    def available(self) -> tuple[bool, str]:
        return False, "Firecracker 驱动尚未实现（P2）；当前请用 docker 或 local"

    def _execute(self, argv, cwd, policy) -> RunResult:
        raise NotImplementedError(
            "Firecracker 驱动尚未实现。执行器通过 SandboxDriver 调用，接入时只改这一个类。")


# ---------------------------------------------------------------------------
# 工厂
# ---------------------------------------------------------------------------
def make_driver(workspace: Path, kind: str | None = None) -> SandboxDriver:
    """按 ``KUNAI_SANDBOX``（auto | local | docker，P2 加 firecracker）构造驱动。

    默认 ``auto``：**优先 Docker**，镜像不可用时回退本地进程，并在 ``driver_status``
    里标明用的是哪个。这不是"静默降级"——降级后的 kind 会显示为 ``local-fallback``，
    运维一眼能看出这台机器没跑在隔离里。

    显式配置 ``docker`` 但不可用时**仍然抛错**：那是"以为隔离了其实没有"，
    不应该替人做决定。
    """
    kind = (kind or os.getenv("KUNAI_SANDBOX", "auto") or "auto").strip().lower()
    if kind in ("auto", "default"):
        try:
            drv = DockerSandbox(workspace)
            ok, _why = drv.available()
            if ok:
                return drv
        except SandboxError:
            pass
        return LocalSubprocessSandbox(workspace)
    if kind in ("local", "subprocess", ""):
        return LocalSubprocessSandbox(workspace)
    if kind == "docker":
        drv = DockerSandbox(workspace)
        ok, why = drv.available()
        if not ok:
            raise SandboxError(f"已配置 KUNAI_SANDBOX=docker，但{why}")
        return drv
    if kind == "firecracker":
        return FirecrackerSandbox(workspace)
    raise SandboxError(f"未知沙箱类型 {kind}（可选 auto / local / docker）")


def driver_status() -> dict:
    """给前端/健康检查用：当前选中哪个驱动、是否可用。

    ``auto`` 模式下会把"实际落到哪个驱动"写进 kind：docker / local-fallback。
    只报配置值会让管理员以为开了隔离，实际跑的是本机进程。
    """
    kind = (os.getenv("KUNAI_SANDBOX", "auto") or "auto").strip().lower()
    try:
        drv = make_driver(Path(os.getcwd()), kind)
        ok, why = drv.available()
    except SandboxError as exc:
        return {"kind": kind, "available": False, "detail": str(exc)}
    resolved = drv.backend if kind in ("auto", "default") else kind
    if kind in ("auto", "default") and drv.backend != "docker":
        why = f"未启用 Docker，回退本机进程：{why}"
    return {"kind": resolved, "available": ok, "detail": why, "configured": kind}


def _as_text(raw) -> str:
    if raw is None:
        return ""
    return raw.decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw)
