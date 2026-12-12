"""冒烟 / 一致性测试：零重依赖 import 断言 + demo 两次运行逐位一致。"""

from __future__ import annotations

import os
import subprocess
import sys

_PKG_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

_HEAVY = ["pandas", "statsmodels", "lifelines", "torch", "matplotlib"]


def _env():
    env = os.environ.copy()
    env["PYTHONPATH"] = _PKG_DIR + os.pathsep + env.get("PYTHONPATH", "")
    env["MPLBACKEND"] = "Agg"
    return env


def test_import_medlongitudinal_no_heavy_deps():
    """import medlongitudinal 不触发 pandas/statsmodels/lifelines/torch/matplotlib。"""
    code = (
        "import sys, medlongitudinal; "
        "heavy = ['pandas','statsmodels','lifelines','torch','matplotlib']; "
        "print('OK' if all(m not in sys.modules for m in heavy) else 'BAD: ' + "
        "str([m for m in heavy if m in sys.modules]))"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                         env=_env())
    assert "OK" in out.stdout, out.stdout + out.stderr


def test_demo_runs_and_is_reproducible():
    """python -m medlongitudinal.demo 跑通且两次运行输出逐位一致。"""
    cmd = [sys.executable, "-m", "medlongitudinal.demo"]
    out1 = subprocess.run(cmd, capture_output=True, text=True, env=_env(), timeout=300)
    assert out1.returncode == 0, out1.stderr[-3000:]
    assert "演示完成" in out1.stdout

    out2 = subprocess.run(cmd, capture_output=True, text=True, env=_env(), timeout=300)
    assert out2.returncode == 0, out2.stderr[-3000:]
    assert out1.stdout == out2.stdout
