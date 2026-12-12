"""轻量 HTTP 服务（标准库实现，无 Flask/FastAPI 依赖）。

为什么不用框架
--------------
内网装包麻烦，而这个服务的职责很窄：十几个 JSON 接口 + 静态文件。``http.server``
足够，且**零依赖**意味着拷到任何一台医院电脑上都能起来。

安全默认值（涉及患者数据时必须遵守）：

* 默认只监听 ``127.0.0.1``，同机浏览器访问；要让同事访问得显式 ``--host 0.0.0.0``
* 不做登录鉴权——**不要直接暴露到院内网**，需要多人用时请在前面加反向代理并做认证
* 读产物文件时限制在本次运行目录内，拒绝 ``..`` 路径穿越
* 日志与产物只落本机磁盘，不上传任何外部服务

启动::

    python -m kunai_std.serving --port 8848 --data ./server_data
    kunai-std serve --port 8848
"""
from __future__ import annotations

import json
import mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .api import Api
from .store import Store


def make_handler(api: Api, static_dir: Path | None = None):
    """构造请求处理器（把 Api 与静态目录绑进闭包）。"""

    class Handler(BaseHTTPRequestHandler):
        server_version = "kunai-std"
        protocol_version = "HTTP/1.1"

        # -- 工具 ---------------------------------------------------------
        def _send(self, status: int, payload: dict | bytes, content_type: str) -> None:
            body = payload if isinstance(payload, bytes) else json.dumps(
                payload, ensure_ascii=False, default=str).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Access-Control-Allow-Methods", "GET,POST,DELETE,OPTIONS")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, status: int, payload: dict) -> None:
            self._send(status, payload, "application/json; charset=utf-8")

        def _body(self) -> dict:
            n = int(self.headers.get("Content-Length") or 0)
            if n <= 0:
                return {}
            raw = self.rfile.read(n)
            try:
                data = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                return {}
            return data if isinstance(data, dict) else {"data": data}

        def _static(self, path: str) -> bool:
            """命中静态文件则返回 True（不存在的前端目录不算错误）。"""
            if static_dir is None:
                return False
            rel = "index.html" if path in ("", "/") else path.lstrip("/")
            target = (static_dir / rel).resolve()
            if not str(target).startswith(str(static_dir.resolve())):
                return False
            if not target.is_file() and (static_dir / "index.html").is_file():
                target = static_dir / "index.html"  # 单页应用回退
            if not target.is_file():
                return False
            ctype = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
            self._send(200, target.read_bytes(), ctype)
            return True

        # -- 路由 ---------------------------------------------------------
        def do_OPTIONS(self) -> None:  # noqa: N802
            self._send(204, b"", "text/plain")

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            if parsed.path.startswith("/api"):
                query = {k: v[-1] for k, v in parse_qs(parsed.query).items()}
                status, payload = api.handle("GET", parsed.path, query=query)
                self._json(status, payload)
                return
            if not self._static(parsed.path):
                self._json(404, {"error": "not found", "path": parsed.path})

        def do_POST(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            query = {k: v[-1] for k, v in parse_qs(parsed.query).items()}
            status, payload = api.handle("POST", parsed.path, query=query, body=self._body())
            self._json(status, payload)

        def do_DELETE(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            status, payload = api.handle("DELETE", parsed.path)
            self._json(status, payload)

        def log_message(self, fmt: str, *args) -> None:  # 静音默认访问日志
            return

    return Handler


def make_server(host: str = "127.0.0.1", port: int = 8848,
                data_dir: str | Path = "server_data",
                static_dir: str | Path | None = None) -> ThreadingHTTPServer:
    """创建（未启动的）服务实例，方便测试里起在随机端口。"""
    store = Store(data_dir)
    api = Api(store)
    handler = make_handler(api, Path(static_dir) if static_dir else None)
    httpd = ThreadingHTTPServer((host, port), handler)
    httpd.daemon_threads = True
    httpd.api = api  # 供测试直接访问
    return httpd


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(description="kunai-std 本地服务：方案编排 + 运行记录")
    ap.add_argument("--host", default="127.0.0.1",
                    help="监听地址；默认仅本机。对外暴露前请自行加认证")
    ap.add_argument("--port", type=int, default=8848)
    ap.add_argument("--data", default="server_data", help="方案与运行记录的存放目录")
    ap.add_argument("--static", default=None, help="前端静态目录（可选）")
    args = ap.parse_args(argv)

    httpd = make_server(args.host, args.port, args.data, args.static)
    print(f"kunai-std 服务已启动：http://{args.host}:{args.port}")
    print(f"数据目录：{Path(args.data).resolve()}")
    print("接口自检：GET /api/health  方案列表：GET /api/solutions")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n正在停止…")
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
