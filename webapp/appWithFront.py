# -*- coding: UTF-8 -*-
"""兼容入口：保留老的 19999 端口，内部统一转发到 FastAPI 主应用。

历史背景
--------
这个文件原先依赖 Flask 和 ``app.createAppWithFront``（已不存在），且要求先 `npm build`
到 ``backend/static``。现在前端是 ``webapp/static``（无需构建），后端是 ``app.main``
（FastAPI），所以这里只做一件事：用 uvicorn 把同一个 app 起在 19999 端口。

用法::

    python appWithFront.py            # http://127.0.0.1:19999
    uvicorn appWithFront:app --port 19999
"""
from __future__ import annotations

import os

import uvicorn

from app.main import app

if __name__ == "__main__":
    host = os.getenv("ONEKEY_HOST", "127.0.0.1")
    port = int(os.getenv("ONEKEY_PORT", "19999"))
    print("=" * 60)
    print(f"  兼容入口（19999）：前端 http://{host}:{port}/")
    print("  新部署请直接用 python run.py（默认 8000）")
    print("=" * 60)
    uvicorn.run(app, host=host, port=port, log_level="info")
