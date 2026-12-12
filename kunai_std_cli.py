"""kunai 统一命令行入口：先注入包路径，再转 kunai_std.cli。

外网版（kunai）的包在 packages/ 下，不能直接 ``python -m kunai_std``；
``kunai`` 是单包项目才可以直接 -m。本启动器把两者拉平：

    python kunai_std_cli.py ask "随访数据想预测并发症"
    python kunai_std_cli.py stats table1 --data 数据.csv --group 分组

Windows 下可直接用同目录的 kunai-std.bat。
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import kunai_runtime  # noqa: E402

kunai_runtime.enable_all()

from kunai_std.cli import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
