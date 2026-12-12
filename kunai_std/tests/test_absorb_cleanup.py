"""_absorb 的清理容错：删不掉旧副本时不能把整个分析带崩。

真实触发：某些环境（沙箱、杀软、受管终端）会拦截批量删除并抛出非 Exception
的信号（SystemExit 一类），predflow 在合并子步骤表时删临时副本就会中招，
表现为"退出码 1、没有任何报错信息"，排查起来极其费劲。
"""
from __future__ import annotations

import pathlib
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from kunai_std.core.config import RunContext  # noqa: E402
from kunai_std.core.result import Result  # noqa: E402
from kunai_std.stats.predflow import _absorb  # noqa: E402


def test_absorb_survives_blocked_unlink(tmp_path, monkeypatch):
    run = RunContext(run_id="t-absorb", dir=tmp_path, name="t-absorb")
    dst = Result.create("总结果", run)
    src = Result.create("子步骤", run)
    src.add_table("split_rule", pd.DataFrame({"项目": ["方法"], "取值": ["随机"]}))

    def boom(self, *args, **kwargs):
        raise SystemExit(1)          # 环境的删除保护抛的不是 Exception

    monkeypatch.setattr(pathlib.Path, "unlink", boom)
    out = _absorb(dst, src, "1_")
    assert "1_split_rule" in out.tables
    assert (tmp_path / "tables" / "1_split_rule.csv").exists()


def test_absorb_preserves_values(tmp_path):
    run = RunContext(run_id="t-absorb2", dir=tmp_path, name="t-absorb2")
    dst, src = Result.create("总", run), Result.create("子", run)
    src.add_table("t1", pd.DataFrame({"x": [1, 2, 3]}))
    src.figures.append(pathlib.Path("a.png"))
    src.text.append("说明")
    out = _absorb(dst, src, "2_")
    assert out.tables["2_t1"]["x"].tolist() == [1, 2, 3]
    assert "说明" in out.text
