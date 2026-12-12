"""轻量启动器：不开一套新服务，直接跑主应用（FastAPI）。

历史背景
--------
这个文件曾是「只用标准库的缺口控制台」。前端升级为覆盖 19 条能力线的单页应用后，
页面要用 `/api/caps`、`/api/harness`、`/api/code` 三组接口，再维护一套 stdlib 路由
就会变成两套会漂的实现。所以这里只保留**启动**职责：

    python webapp/gap_console.py                 # 默认 127.0.0.1:8010
    python webapp/gap_console.py --port 8020

没装 fastapi 时会明确告诉你装什么，而不是抛一堆 ImportError。
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

WEBAPP_DIR = Path(__file__).resolve().parent
REPO_ROOT = WEBAPP_DIR.parent
sys.path.insert(0, str(WEBAPP_DIR))
sys.path.insert(0, str(REPO_ROOT))

# 外部数据源：默认取项目同级的 kunai/data（存在才启用），可用环境变量覆盖。
# 必须在 import app 之前设置 —— kunai_std.core.config 在导入期就把路径读进 dataclass。
import os as _os  # noqa: E402

_EXT = Path("D:/kunai/data")
if _EXT.exists() and not _os.getenv("KUNAI_EXTERNAL_DATA"):
    _os.environ["KUNAI_EXTERNAL_DATA"] = str(_EXT)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="启动 kunai 研究平台（含 19 条能力线）")
    ap.add_argument("--host", default="127.0.0.1", help="默认只绑本机；对外暴露请走反向代理")
    ap.add_argument("--port", type=int, default=8010)
    args = ap.parse_args(argv)

    try:
        from app.main import app
    except ImportError as exc:
        print("缺少依赖：%s" % exc, file=sys.stderr)
        print("请先安装：pip install fastapi uvicorn pyyaml python-multipart", file=sys.stderr)
        print("（院内离线环境用 wheelhouse：pip install --no-index --find-links wheelhouse ...）",
              file=sys.stderr)
        return 2

    static = WEBAPP_DIR / "static" / "index.html"
    if not static.exists():
        print(f"前端文件缺失：{static}", file=sys.stderr)
        return 2

    print("=" * 66, flush=True)
    print(f"kunai 研究平台  http://{args.host}:{args.port}", flush=True)
    print("入口：研究入口（19 条线）/ 研究助手 / 代码浏览 / 缺口复现", flush=True)
    print("=" * 66, flush=True)
    uvicorn.run(app, host=args.host, port=args.port, log_level="info")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
