"""数值守门：平台算出来的数，必须与权威实现一致。

这层守的是"改统计代码把口径改坏了"——参数绑定、权重、时间列、偏移量这类改动
不会让任务失败，只会让数字悄悄变样。``audit_stats_caps.py`` 管"能不能跑"，
本测试管"算得对不对"。

做法：跑 ``scripts/verify_stats_numbers.py``（15 个方法 / 31 项指标，与
scipy、statsmodels、scikit-learn、lifelines 独立重算比对），只要有任一项
超出容差就失败。

跳过条件
--------
* 示例数据不存在（裸仓库、只装了部分包）；
* 环境变量 ``KUNAI_SKIP_NUMBER_CHECK=1``（比如 CI 机上没有 R，且不想等 90 秒）。
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

WEBAPP = Path(__file__).resolve().parents[1]
REPO = WEBAPP.parent
SCRIPT = WEBAPP / "scripts" / "verify_stats_numbers.py"
CSV = WEBAPP / "var" / "stats_numbers_check.csv"


def test_platform_numbers_match_authoritative_implementations():
    if not (REPO / "data" / "stats" / "临床统计示例队列.csv").exists():
        pytest.skip("示例数据缺失，跳过数值核对")
    if os.getenv("KUNAI_SKIP_NUMBER_CHECK"):
        pytest.skip("按 KUNAI_SKIP_NUMBER_CHECK 跳过")

    proc = subprocess.run([sys.executable, str(SCRIPT)], cwd=str(WEBAPP),
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
    tail = ((proc.stdout or "")[-3000:] + "\n" + (proc.stderr or "")[-1500:]).strip()
    assert proc.returncode == 0, f"数值核对未通过：\n{tail}"

    df = pd.read_csv(CSV, encoding="utf-8-sig")
    assert len(df) >= 20, f"核对项太少（{len(df)}），脚本可能没跑完：\n{tail}"
    bad = df[df["结论"].isin(["不一致", "缺值", "异常", "未达均衡"])]
    assert bad.empty, "以下指标与权威实现不一致：\n" + bad.to_string(index=False)
