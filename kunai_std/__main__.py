"""``python -m kunai_std`` 入口。

命令行一律用无界面后端（Agg）：医院服务器没有显示环境，Windows 上默认的 TkAgg
会在建图时尝试开窗口，直接卡死或被系统杀掉。
"""
from __future__ import annotations

import os
import sys

os.environ.setdefault("MPLBACKEND", "Agg")

from .cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
