"""启动入口：python run.py [--host 0.0.0.0] [--port 8000] [--open]

「无法访问」最常见的原因不是服务没起，而是**访问的地址不对**：
浏览器把 localhost 解析成 IPv6 ``::1``、系统代理把 localhost 也代理走、
或者服务只绑了 127.0.0.1 而用户从另一台设备访问。这个入口因此做了四件事：

1. 启动后**自检一次**（连自己的 /api/health），把结论直接打在横幅里；
2. 打印本机 IPv4 地址，方便手机/另一台电脑访问（需 ``--host 0.0.0.0``）；
3. 端口被占用时给一句人话，而不是让 uvicorn 抛一屏 traceback；
4. ``--open`` 在自检通过后再开浏览器 —— 时机由自检结果决定，不是死等几秒。

关于 ``--open``
--------------
「点我运行.bat」原来用 ``start`` 另起一个黑窗口跑服务，于是双击一次会看到
两个窗口（启动器 + 服务）。为了收成一个窗口，改成由本脚本前台运行，
浏览器交给这里打开：早了会开出一个「连接被拒」的页面，让人以为平台坏了，
所以必须等 ``_self_check`` 返回 OK 之后再开。
"""
from __future__ import annotations

import argparse
import socket
import sys
import threading
import time


# 外部数据源：默认取仓库根的 data/（存在才启用），可用 KUNAI_EXTERNAL_DATA 覆盖。
# 放在 import app 之前——config 在导入期就把路径读进 dataclass 了。
#
# 注意：这里**不写绝对路径**。运行入口位于 webapp/，仓库根是它的父目录；
# 写死盘符在 mac/linux 与换机部署时必然失效（违反 kunai_paths 的路径不变量）。
import os as _os
from pathlib import Path as _Path


def _load_dotenv() -> None:
    """把 webapp/.env 里的 KUNAI_* 读进进程环境（仅 stdlib，不引入 python-dotenv）。

    只补缺失的键：已经在环境里显式设置的变量优先级更高，容器/CI 注入不会被文件覆盖。
    必须在 import app 之前调用——llm_costing 等模块在调用时才读环境，但 config
    在导入期就会把路径类变量读死。
    """
    env_file = _Path(__file__).resolve().parent / ".env"
    if not env_file.is_file():
        return
    try:
        lines = env_file.read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        if not key.startswith("KUNAI_") or key in _os.environ:
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        _os.environ[key] = value


_load_dotenv()

_ext = _Path(__file__).resolve().parent.parent / "data"
if _ext.is_dir() and not _os.getenv("KUNAI_EXTERNAL_DATA"):
    _os.environ["KUNAI_EXTERNAL_DATA"] = str(_ext)

import uvicorn

from app.config import APP_NAME, HOST, PORT


def _lan_ip() -> str:
    """取本机在局域网里的 IPv4（不实际发包，拿不到就返回空）。"""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except OSError:
        return ""
    finally:
        s.close()


def _self_check(port: int, path: str = "/api/health", tries: int = 40) -> str:
    """启动后自连一次：通说明服务没问题，问题在浏览器/网络。

    必须用空 ProxyHandler：进程环境里若有 HTTP_PROXY（沙箱/IDE 常见），
    默认 opener 会把 127.0.0.1 也发给代理，自检就会假失败。
    """
    import urllib.request

    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    last = ""
    for _ in range(tries):        # 最多等 8 秒（uvicorn 启动 + 目录预热）
        try:
            with opener.open(f"http://127.0.0.1:{port}{path}", timeout=2) as r:
                if r.status == 200:
                    return "OK"
                last = f"HTTP {r.status}"
        except Exception as exc:  # noqa: BLE001
            last = f"{type(exc).__name__}: {exc}"
        time.sleep(0.2)
    return f"失败（{last}）"


def _open_browser(url: str) -> None:
    """服务就绪后打开默认浏览器。

    ``webbrowser.open`` 在没有默认浏览器时会**返回 False 而不是抛异常**，
    所以不能只包 try；两条路都要给一句人话，否则用户以为脚本卡住了。
    """
    try:
        import webbrowser

        if not webbrowser.open(url):
            print(f"  [提示] 没能自动打开浏览器，请手动访问 {url}")
    except Exception as exc:  # noqa: BLE001
        print(f"  [提示] 自动打开浏览器失败（{type(exc).__name__}），请手动访问 {url}")


def _port_busy(host: str, port: int) -> bool:
    probe = "127.0.0.1" if host in ("0.0.0.0", "::") else host
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(0.5)
    try:
        return s.connect_ex((probe, port)) == 0
    finally:
        s.close()


def probe(host: str, port: int) -> str:
    """端口状态探针，供「点我运行.bat」判断该不该拉起新实例。

    返回三种结果之一，都是给批处理用的固定英文词：
      FREE  —— 没人监听，可以直接起
      OURS  —— 已经有一个 kunai 在跑（/api/health 返回 status=ok）
      OTHER —— 端口被别的程序占着，别再乱杀进程

    刻意不 import app.main：探针要秒回，而 app 的导入链会带起 pandas/torch 一堆东西。
    """
    if not _port_busy(host, port):
        return "FREE"
    import json
    import urllib.request

    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(f"http://127.0.0.1:{port}/api/health", timeout=2) as r:
            data = json.loads(r.read().decode("utf-8", "ignore"))
        if isinstance(data, dict) and data.get("status") == "ok" and "scripts_dir" in data:
            return "OURS"
    except Exception:  # noqa: BLE001
        pass
    return "OTHER"


def main() -> int:
    ap = argparse.ArgumentParser(description="kunai 医学AI平台")
    ap.add_argument("--host", default=HOST,
                    help="监听地址；127.0.0.1 仅本机，0.0.0.0 允许局域网/手机访问")
    ap.add_argument("--port", type=int, default=PORT)
    ap.add_argument("--probe", action="store_true",
                    help="只探测端口状态（FREE / OURS / OTHER）后退出，供启动脚本调用")
    ap.add_argument("--open", action="store_true",
                    help="自检通过后自动打开浏览器（启动脚本用，省掉第二个黑窗口）")
    args = ap.parse_args()

    if args.probe:
        # 不带换行：批处理用 set /p 读这一行，行尾多一个 CR 会让 if 比较失效
        sys.stdout.write(probe(args.host, args.port))
        return 0

    # 本地版默认：先门户后应用。可以绕过（KUNAI_REQUIRE_LOGIN=0）以便单机自测。
    # 注意这不影响"能不能被访问"，只影响"未登录的人看到哪一页"——
    # 真正的强制登录由 webapp/app/main.py 的根路由判断，两处口径一致。
    if _os.getenv("KUNAI_REQUIRE_LOGIN") is None:
        _os.environ["KUNAI_REQUIRE_LOGIN"] = "1"

    # 重依赖放到探针之后：批处理每次启动都会调一次 --probe，不能为它付 torch 的启动代价
    from app.main import app

    if _port_busy(args.host, args.port):
        print(f"端口 {args.port} 已被占用，可能已有一个实例在跑：")
        print(f"  先直接打开 http://127.0.0.1:{args.port}/")
        print(f"  要换端口：python run.py --port {args.port + 1}")
        print("  要重启：关掉旧黑窗口，或按端口结束进程后重试")
        return 1

    print("=" * 64)
    print(f"  {APP_NAME} v0.2.0")
    print("=" * 64)
    print(f"  门户（推荐）  http://127.0.0.1:{args.port}/portal.html")
    print(f"  应用直连      http://127.0.0.1:{args.port}/")
    lan = _lan_ip()
    if args.host in ("0.0.0.0", "::") and lan:
        print(f"  局域网/手机    http://{lan}:{args.port}/portal.html")
    elif lan:
        print(f"  局域网        需 --host 0.0.0.0 才可从 {lan}:{args.port} 访问")
    print(f"  健康检查      http://127.0.0.1:{args.port}/api/health")
    print("=" * 64)
    print("  首次使用：门户页注册第一个账号即成为管理员（技能审核用它）。")
    print("  不想强制登录（单机自测）：设 KUNAI_REQUIRE_LOGIN=0 再启动。")
    print("  浏览器里请用 127.0.0.1，不要用 localhost：")
    print("  部分环境把 localhost 解析成 IPv6(::1)，本服务只监听 IPv4。")
    print("=" * 64, flush=True)

    def _report() -> None:
        time.sleep(1.0)
        state = _self_check(args.port)
        if state == "OK":
            # 首屏是门户（未登录不放进应用外壳）；已登录则由根路由直接给应用。
            # 这里始终打开门户，登录过的人会自动跳过——省得出现"打开就是登录页"的误解。
            entry = f"http://127.0.0.1:{args.port}/portal.html"
            print(f"  [自检] 已就绪 → {entry}  （可直接打开）")
            print(f"         应用入口 http://127.0.0.1:{args.port}/")
            if args.open:
                _open_browser(entry)
        else:
            print(f"  [自检] 本机访问异常：{state}")
            print("         若与本机代理有关：把 127.0.0.1 加入浏览器代理例外。")
        print("=" * 64, flush=True)

    threading.Thread(target=_report, daemon=True).start()
    uvicorn.run(app, host=args.host, port=args.port, log_level="info")
    return 0


if __name__ == "__main__":
    sys.exit(main())
