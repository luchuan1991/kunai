"""后端启动入口（薄封装）。

真实实现在 ``webapp/``：那边是可 pip 安装的包（``webapp/pyproject.toml``），
FastAPI 应用在 ``webapp/app/main.py``。这里只做路径转发，好处是**在仓库根就能
起服务**，不用先记住 ``cd webapp``。

用法::

    python backend/run.py                 # 默认 8000
    python backend/run.py --port 8010
    python backend/run.py --host 0.0.0.0  # 容器/局域网

等价于 ``cd webapp && python run.py ...``。
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENTRY = ROOT / "webapp" / "run.py"


def main(argv: list[str] | None = None) -> int:
    if not ENTRY.is_file():
        print(f"找不到后端入口：{ENTRY}", file=sys.stderr)
        return 2
    return subprocess.call([sys.executable, str(ENTRY), *(argv if argv is not None else sys.argv[1:])])


if __name__ == "__main__":
    raise SystemExit(main())
