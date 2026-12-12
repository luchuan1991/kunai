"""把两个清理自测脚本纳入 pytest。

它们此前的跑法是 ``python tests/test_cleanup.py``——**手工**。放在 tests/ 下却不能
被 pytest 收集（文件里没有 ``test_*`` 函数），于是存储治理这块长期不在回归里：
``pytest`` 报 920 通过，但「保护目录有没有被误删」「回收站能不能恢复」一条都没验。

为什么用子进程而不是 import 调用
--------------------------------
两个脚本都会改进程级状态，在 pytest 进程里做等于污染后续测试：

* ``test_cleanup.py`` 会 ``del sys.modules`` 里全部 ``app*`` 再 reload，
  后续测试持有的模块对象会与新建的对不上；
* ``test_cleanup_api.py`` 在**导入时**就改 ``KUNAI_VAR_DIR`` 并导入 ``app.main``。

子进程跑完即弃，代价约几秒，换来这两套治理逻辑进回归。
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

WEBAPP = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("script", ["test_cleanup.py", "test_cleanup_api.py"])
def test_self_check_script_passes(script: str) -> None:
    proc = subprocess.run(
        [sys.executable, str(WEBAPP / "tests" / script)],
        cwd=str(WEBAPP), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300,
    )
    tail = (proc.stdout or "")[-2500:] + (proc.stderr or "")[-1500:]
    assert proc.returncode == 0, f"{script} 自测失败：\n{tail}"
    assert "通过" in proc.stdout, f"{script} 没有输出汇总行：\n{tail}"
    assert "0 失败" in proc.stdout, f"{script} 有失败项：\n{tail}"
