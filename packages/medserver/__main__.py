"""后端进程入口：``python -m medserver``。

桌面壳的启动顺序是：拉起本进程 → 读 ``~/.kunai/server.json`` 拿端口 →
用内置 token 调 ``/health`` → 显示界面。用户看不到任何命令行窗口。
"""
from __future__ import annotations

import argparse
import socket
import sys


def find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="medserver", description="kunai 本地后端")
    parser.add_argument("--host", default="127.0.0.1", help="只允许 127.0.0.1")
    parser.add_argument("--port", type=int, default=0, help="0 表示随机端口")
    parser.add_argument("--dev", action="store_true", help="开发模式：开 /docs、跳过授权")
    parser.add_argument("--reload", action="store_true")
    args = parser.parse_args(argv)

    if args.host not in ("127.0.0.1", "localhost"):
        print("拒绝启动：本服务只允许绑定回环地址。需要远程访问请走 HTTPS 反向代理",
              file=sys.stderr)
        return 2

    if args.dev:
        import os

        os.environ["KUNAI_DEV"] = "1"

    port = args.port or find_free_port()

    from .app import write_runtime_info

    info = write_runtime_info(port)
    print(f"kunai backend v{__import__('medserver').__version__} → http://127.0.0.1:{port}")
    print(f"运行时信息：{info}")

    import uvicorn

    uvicorn.run(
        "medserver.app:app",
        host=args.host,
        port=port,
        reload=args.reload,
        log_level="info",
        access_log=False,   # 访问日志会记下 job 参数，含 PHI 风险
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
