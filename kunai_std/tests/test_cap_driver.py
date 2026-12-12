"""cap_driver 的「列名 → 列数据」绑定测试。

前端只能传列名字符串（下拉选出来的），而这些入口的签名收的是 Series/ndarray。
不绑定就会把 "prob" 当数据传下去，报"无法识别为二分类（示例取值：['prob']）"。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from kunai_std import cap_driver  # noqa: E402


def _csv(tmp_path):
    rng = np.random.default_rng(3)
    y = np.array([0, 1] * 60)
    p = np.clip(y * 0.6 + rng.uniform(0, 0.4, size=y.size), 0, 1)
    f = tmp_path / "d.csv"
    pd.DataFrame({"outcome": y, "prob": p}).to_csv(f, index=False, encoding="utf-8-sig")
    return str(f)


def test_column_for_series_and_array():
    df = pd.DataFrame({"a": [1, 2, 3]})
    ser = cap_driver._column_for(df, "a", "pd.Series | np.ndarray")
    assert isinstance(ser, pd.Series)
    arr = cap_driver._column_for(df, "a", "np.ndarray")
    assert isinstance(arr, np.ndarray)
    assert arr.tolist() == [1, 2, 3]


def test_column_for_ignores_non_column_or_non_array_annotation():
    df = pd.DataFrame({"a": [1, 2, 3]})
    assert cap_driver._column_for(df, "不存在的列", "np.ndarray") is None
    # 注解是 str 说明这参数本来就是"列名字符串"（函数内部自己 df[列名]），不能换
    assert cap_driver._column_for(df, "a", "str") is None
    assert cap_driver._column_for(None, "a", "np.ndarray") is None


def test_driver_binds_columns_for_array_params(tmp_path, capsys):
    """端到端：前端只给列名，driver 要把它换成列数据，AUC 才能算出来。"""
    spec = {
        "entry": "kunai_std.ml.evaluate:evaluate_binary",
        "params": {"y_true": "outcome", "prob": "prob", "n_boot": 0},
        "data": _csv(tmp_path),
        "manifest": str(tmp_path / "m.json"),
        "name": "driver-binding",
        "line": "ml",
    }
    rc = cap_driver.run(spec)
    capsys.readouterr()
    assert rc == 0
    m = json.loads((tmp_path / "m.json").read_text(encoding="utf-8"))
    assert m["ok"] is True
    assert m["metrics"]["n"] == 120
    assert m["metrics"]["auc"] > 0.7        # 用列名就能算出真实的 AUC


def test_driver_reports_missing_required_param(tmp_path, capsys):
    spec = {
        "entry": "kunai_std.ml.evaluate:evaluate_binary",
        "params": {"y_true": "outcome"},     # 缺 prob
        "data": _csv(tmp_path),
        "manifest": str(tmp_path / "m.json"),
    }
    rc = cap_driver.run(spec)
    out = capsys.readouterr().out
    assert rc == 2
    assert "缺少必填参数" in out and "prob" in out


def test_llm_eval_through_driver_with_column_names(tmp_path, capsys):
    """LLM 评测入口的参数全列名；走 driver 能跑通说明这条线真的点得动。"""
    rows = []
    for model in ("模型A", "模型B"):
        for i in range(12):
            truth = "是" if i % 2 == 0 else "否"
            pred = truth if (model == "模型A" and i % 3) else ("否" if truth == "是" else "是")
            rows.append({"模型": model, "病例": f"C{i:02d}", "输出": pred, "答案": truth})
    f = tmp_path / "llm.csv"
    pd.DataFrame(rows).to_csv(f, index=False, encoding="utf-8-sig")
    spec = {
        "entry": "kunai_std.llm.evaluate:evaluate_llm",
        "params": {"output": "输出", "reference": "答案", "model": "模型",
                   "case": "病例", "task": "classification", "n_boot": 50},
        "data": str(f),
        "manifest": str(tmp_path / "m2.json"),
    }
    rc = cap_driver.run(spec)
    capsys.readouterr()
    assert rc == 0
    m = json.loads((tmp_path / "m2.json").read_text(encoding="utf-8"))
    assert m["ok"] is True
    assert m["metrics"]["n_models"] == 2
    assert m["metrics"]["paired"] is True


def test_coerce_union_annotation_keeps_list():
    """``str | list[str]`` 这种联合注解：列表不能被 str() 成 "['a']" 当列名用。

    真实症状：临床试验差值分析的 baseline 是多选下拉，传进来的是列表，
    但注解以 "str" 开头 -> 走 str 分支 -> 变成字符串 "['收缩压_基线']"，
    报「缺少必需列：["['收缩压_基线']"]」，完全看不出是类型转换的问题。
    """
    from kunai_std.cap_driver import _coerce

    assert _coerce(["收缩压_基线"], "str | list[str]") == ["收缩压_基线"]
    assert _coerce(["a", "b"], "str | list[str]") == ["a", "b"]
    # 单个字符串仍原样交给函数（函数自己 df[列名]）
    assert _coerce("收缩压_基线", "str | list[str]") == "收缩压_基线"
    # list[float] 不受影响
    assert _coerce(["1", "2"], "list[float]") == [1.0, 2.0]


def test_coerce_union_annotation_keeps_list():
    """``str | list[str]`` 这种联合注解：列表不能被 str() 成 "['a']" 当列名用。

    真实症状：临床试验差值分析的 baseline 是多选下拉，传进来的是列表，
    但注解以 "str" 开头 -> 走 str 分支 -> 变成字符串 "['收缩压_基线']"，
    报「缺少必需列：["['收缩压_基线']"]」，完全看不出是类型转换的问题。
    """
    from kunai_std.cap_driver import _coerce

    assert _coerce(["收缩压_基线"], "str | list[str]") == ["收缩压_基线"]
    assert _coerce(["a", "b"], "str | list[str]") == ["a", "b"]
    # 单个字符串仍原样交给函数（函数自己 df[列名]）
    assert _coerce("收缩压_基线", "str | list[str]") == "收缩压_基线"
    # list[float] 不受影响
    assert _coerce(["1", "2"], "list[float]") == [1.0, 2.0]
