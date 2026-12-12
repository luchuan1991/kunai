"""用本仓（kunai）自带的 fig4sci 运行，不影响全局安装。

为什么需要这个启动器
--------------------
本机 site-packages 里的 `_editable_impl_fig4sci.pth` 把 ``D://kunai//packages//fig4sci``
排在了 ``sys.path`` 最前，设 ``PYTHONPATH`` 也抢不过它。想用本仓那份代码，
必须在导入前把 ``packages/`` 插到 ``sys.path[0]``。

用法（等价于全局的 fig4sci 命令）::

    python scripts/fig4sci_cli.py doctor
    python scripts/fig4sci_cli.py list
    python scripts/fig4sci_cli.py template volcano --input deg.csv --output figs/fig1
    python scripts/fig4sci_cli.py run VIGIL

成图默认落 ``<kunai>/_data/_outputs/fig4sci/``；需要换目录时设 ``FIG4SCI_OUT_DIR``。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# 让 fig4sci 认 kunai 为仓库根，成图落到本项目的 _data/_outputs
os.environ.setdefault("FIG4SCI_HOME", str(ROOT))
os.environ.setdefault("FIG4SCI_OUT_DIR", str(ROOT / "_data" / "_outputs" / "fig4sci"))

# 包根是 packages/fig4sci（其下才是 fig4sci/__init__.py），不是 packages/
PKG_ROOT = ROOT / "packages" / "fig4sci"
if str(PKG_ROOT) not in sys.path[:1]:
    sys.path.insert(0, str(PKG_ROOT))

from fig4sci.cli import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
