"""启动 kunai 服务，并让它脱离当前会话独立存活。

为什么用这个脚本而不是 bat 里的 PowerShell
------------------------------------------
Windows 上"子进程随父会话被回收"有三种表现：start /b、Start-Process、
甚至 nohup 都试过，在 Agent 会话被回收时都一起死。真正稳的是
DETACHED_PROCESS + CREATE_NEW_PROCESS_GROUP，进程没有控制台、没有父作业
关联，任务管理器里也看不出是谁拉起的。

用法：
    python launch_server.py          # 启动（已在跑就只打印状态）
    python launch_server.py --stop   # 停止
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
PORT = 8000
HEALTH = f"http://127.0.0.1:{PORT}/api/health"
PIDFILE = os.path.join(ROOT, "var", "kunai.pid")
LOGFILE = os.path.join(ROOT, "var", "kunai_server.log")


STATEFILE = os.path.join(ROOT, "var", "env_ready.json")


def _find_python() -> str:
    """解释器：就绪标记（env/setup_env.ps1 写）> webapp/.venv > 当前解释器。

    与 kunai.bat、env/update_and_launch.ps1 同一顺序。venv 可以建在仓库外
    （如 D:/kunai/_nosync/venv），只看 webapp/.venv 会找不到它。
    """
    try:
        with open(STATEFILE, encoding="utf-8-sig") as f:
            py = (json.load(f) or {}).get("python") or ""
        if py and os.path.exists(py):
            return py
    except (OSError, ValueError):
        pass
    py = os.path.join(ROOT, ".venv", "Scripts", "python.exe")
    return py if os.path.exists(py) else sys.executable


def port_open(timeout: float = 0.6) -> bool:
    s = socket.socket()
    s.settimeout(timeout)
    try:
        return s.connect_ex(("127.0.0.1", PORT)) == 0
    finally:
        s.close()


def healthy() -> bool:
    try:
        with urllib.request.urlopen(HEALTH, timeout=3) as r:
            return json.loads(r.read().decode()).get("status") == "ok"
    except Exception:
        return False


def stop() -> None:
    """按 PID 文件停，再兜底按端口属主停。"""
    killed = []
    try:
        pid = int(open(PIDFILE).read().strip())
    except Exception:
        pid = 0
    if pid:
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"],
                       capture_output=True)
        killed.append(pid)
    # 端口上的真实属主可能与 pidfile 不同（uv 的 python.exe 是转接器，
    # 真正绑端口的解释器是它的子进程），所以再按端口查一遍。
    # netstat 用绝对路径：从 Git Bash 里调用时它不在 PATH 上。
    netstat = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"),
                           "System32", "netstat.exe")
    try:
        # text=True 用系统默认编码会撞上中文 Windows 的 GBK 输出（taskkill/netstat
        # 的提示都是本地化的），直接 decode 会抛 UnicodeDecodeError。
        raw = subprocess.run([netstat, "-ano"], capture_output=True, timeout=15).stdout or b""
        out = raw.decode("mbcs", "ignore")
    except (OSError, subprocess.SubprocessError):
        out = ""
    for line in out.splitlines():
        if f":{PORT} " in line and "LISTENING" in line:
            owner = line.split()[-1]
            if owner.isdigit() and int(owner) not in killed:
                subprocess.run(["taskkill", "/PID", owner, "/T", "/F"], capture_output=True)
                killed.append(int(owner))
    print("stopped:", killed or "nothing")


def start() -> None:
    if port_open() and healthy():
        print(f"already running on {PORT}")
        return
    if port_open():
        print(f"port {PORT} busy but not healthy - stop first (--stop)")
        return

    # 本机环境里 HTTP(S)_PROXY 与 http(s)_proxy 并存，且指向一个本地中继：
    # 子进程继承后，凡是走 urllib/requests 的地方都会卡住。这里只清子进程的环境。
    env = {k: v for k, v in os.environ.items()
           if k.lower() not in ("http_proxy", "https_proxy")}
    env["NO_PROXY"] = "127.0.0.1,localhost,::1"
    env["KUNAI_REQUIRE_LOGIN"] = env.get("KUNAI_REQUIRE_LOGIN", "1")

    os.makedirs(os.path.join(ROOT, "var"), exist_ok=True)
    log = open(LOGFILE, "ab", buffering=0)
    py = _find_python()
    proc = subprocess.Popen(
        [py, "-u", "run.py", "--host", "127.0.0.1", "--port", str(PORT)],
        cwd=ROOT, env=env, stdin=subprocess.DEVNULL,
        stdout=log, stderr=log, close_fds=True,
        # CREATE_NO_WINDOW 而不是 DETACHED_PROCESS —— 这个区别很关键。
        #
        # 本仓库的 venv 由 uv 创建，.venv\Scripts\python.exe 是一个 **转接器**：
        # 它自己再 CreateProcess 拉起真正的解释器。于是"父进程有没有控制台"
        # 会决定子进程的命运：
        #   * DETACHED_PROCESS：父进程完全没有控制台。转接器拉起的真解释器是
        #     控制台子系统程序，Windows 只好给它**新分配一个可见控制台** ——
        #     用户屏幕上就冒出一个黑色 python.exe 窗口，标题是解释器路径。
        #   * CREATE_NO_WINDOW：父进程有一个**不可见**的控制台，子进程继承它，
        #     永远不会弹窗，同时又不再挂在启动它的那个控制台上（关掉宿主窗口
        #     服务照样活着）。
        # 一句话：要"没有窗口"就得给它一个看不见的控制台，而不是一点控制台都不给。
        creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP,
    )
    with open(PIDFILE, "w") as f:
        f.write(str(proc.pid))

    # 冷启动要导入 torch/pandas，30-90 秒；给到 180 秒。
    deadline = time.time() + 180
    while time.time() < deadline:
        if healthy():
            print(f"ready on http://127.0.0.1:{PORT}/portal.html  (pid {proc.pid})")
            return
        if proc.poll() is not None:
            print(f"process exited with {proc.returncode}; see {LOGFILE}")
            return
        time.sleep(2)
    print(f"timeout after 180s; see {LOGFILE}")


def issue_login(uid: int = 1, ttl: int = 300, next_path: str = "/portal.html") -> str:
    """生成一次性登录票据，返回可以直接在浏览器打开的 URL。

    票据写进 var/sso_tickets.json，服务端 /api/account/sso 校验后换会话并重定向。
    单次有效、默认 5 分钟过期——目的只是"重启后一键进站"，不是长期免密。
    """
    import secrets

    path = os.path.join(ROOT, "var", "sso_tickets.json")
    data = {}
    if os.path.exists(path):
        try:
            data = json.load(open(path, encoding="utf-8")) or {}
        except Exception:
            data = {}
    now = time.time()
    # 清掉过期的，避免文件里堆历史票据
    data = {k: v for k, v in data.items() if float(v.get("exp", 0)) > now}
    code = secrets.token_urlsafe(18)
    data[code] = {"uid": int(uid), "exp": now + ttl}
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f)
    return f"http://127.0.0.1:{PORT}/api/account/sso?code={code}&next={next_path}"


def status() -> None:
    print(f"port {PORT} listening: {port_open()}")
    print(f"health ok: {healthy()}")
    try:
        pid = open(PIDFILE).read().strip()
    except Exception:
        pid = "(no pidfile)"
    print(f"recorded pid: {pid}")


if __name__ == "__main__":
    args = sys.argv[1:]

    def opt(name: str) -> bool:
        return name in args

    def val(name: str, default: str = "") -> str:
        for a in args:
            if a.startswith(name + "="):
                return a.split("=", 1)[1]
        return default

    if opt("--stop"):
        stop()
    elif opt("--status"):
        status()
    elif opt("--restart"):
        # 一次搞定"停 → 起 → 重新登录 → 开浏览器"。
        # 加这个是因为：改后端代码必须重启，而重启期间浏览器里每一个请求都是
        # Failed to fetch，用户看到的就是"又被踢下线了"。用 --restart 就不会
        # 停在半路——重启完自动把新的登录态送进浏览器。
        stop()
        start()
        url = issue_login(int(val("--uid", "1") or 1), next_path=val("--next", "/portal.html"))
        print(url)
        if not opt("--no-open"):
            os.startfile(url)
    elif opt("--login"):
        if not healthy():
            start()
        url = issue_login(int(val("--uid", "1") or 1), next_path=val("--next", "/portal.html"))
        print(url)
        if opt("--open") or opt("--restart-open"):
            os.startfile(url)
    elif opt("--open"):
        start()
        url = issue_login(next_path=val("--next", "/portal.html"))
        print(url)
        os.startfile(url)
    else:
        start()
