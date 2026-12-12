"""数据操作（dataops）的行为测试：重点在"表单值转成正确类型"和"排出来像不像临床表"。

这些用例都来自实际踩过的坑：字符串边界直接丢给 pandas 会抛错、字符串键 map 数字列
会静默失效、长转宽的时点列会被字典序排成 3月/6月/基线。
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from kunai_std.core.config import RunContext  # noqa: E402
from kunai_std.stats.dataops import (  # noqa: E402
    cut_column, dataops, recode_column, reshape_wide,
)


@pytest.fixture()
def df():
    rng = np.random.default_rng(7)
    return pd.DataFrame({
        "id": [f"P{i:02d}" for i in range(1, 9)],
        "sex": [1, 2, 1, 1, 2, 1, 2, 1],
        "group": ["A", "A", "B", "B", "A", "B", "A", "B"],
        "age": [23, 41, 55, 63, 71, 38, 66, 49],
        "sbp": rng.normal(140, 12, 8).round(1),
    })


@pytest.fixture()
def run(tmp_path):
    return RunContext(run_id="t-dataops", dir=tmp_path, name="t-dataops")


def test_recode_string_keys_hit_numeric_column(df):
    """表单里写 "1=男" 时列里是整数 1，必须能命中（否则输出和输入一模一样）。"""
    out = recode_column(df, "sex", "1=男,2=女")
    assert out["sex"].tolist()[:4] == ["男", "女", "男", "男"]
    assert set(out["sex"]) == {"男", "女"}


def test_recode_keeps_unmapped_values(df):
    out = recode_column(df, "group", {"A": "试验组"})
    assert out["group"].tolist() == ["试验组", "试验组", "B", "B", "试验组", "B", "试验组", "B"]


def test_recode_rejects_empty_mapping(df):
    with pytest.raises(ValueError, match="映射"):
        recode_column(df, "sex", "")


def test_cut_accepts_comma_string_and_labels(df):
    out = cut_column(df, "age", "0,45,60,200", "45 岁以下,45-59,60 岁及以上")
    got = out["age_分组"].astype(str).tolist()
    assert got == ["45 岁以下", "45 岁以下", "45-59", "60 岁及以上",
                   "60 岁及以上", "45 岁以下", "60 岁及以上", "45-59"]
    assert out["age_分组"].isna().sum() == 0


def test_cut_rejects_unsorted_bins(df):
    with pytest.raises(ValueError, match="从小到大"):
        cut_column(df, "age", "60,0,200")


def test_cut_rejects_label_count_mismatch(df):
    with pytest.raises(ValueError, match="标签个数"):
        cut_column(df, "age", "0,45,60,200", "低,高")


def test_reshape_wide_keeps_time_order():
    """时点列按原表首次出现顺序（基线→3月→6月），不能被字典序排成 3月/6月/基线。"""
    long = pd.DataFrame({
        "id": ["P1", "P1", "P1", "P2", "P2", "P2"],
        "时点": ["基线", "3月", "6月"] * 2,
        "sbp": [150, 140, 135, 160, 148, 142],
    })
    wide = reshape_wide(long, ["id"], "时点", "sbp")
    assert list(wide.columns) == ["id", "基线", "3月", "6月"]
    assert wide.loc[wide["id"] == "P1", "6月"].iloc[0] == 135


def test_unknown_action_lists_choices(df, run):
    with pytest.raises(ValueError, match="未知操作") as ei:
        dataops(df, "pivot_table", run=run)
    assert "profile" in str(ei.value) and "cut" in str(ei.value)


def test_action_accepts_chinese_alias(df, run):
    res = dataops(df, "频数表", col="sex", run=run)
    assert "frequency" in res.tables


def test_freq_grouped_percent_by_column(df, run):
    """percent=column：每列（每个中心）内部构成加起来 100%。"""
    res = dataops(df, "freq", col="sex", by="group", percent="column", run=run)
    tab = res.tables["frequency"]
    for g in ("A", "B"):
        pct = tab[f"{g}_%"].dropna().sum()
        assert abs(pct - 100) < 0.01


def test_aggregate_funcs_string(df, run):
    res = dataops(df, "aggregate", by="group", vars=["sbp"],
                  funcs="mean,std,median", run=run)
    tab = res.tables["aggregate"]
    assert {"sbp_mean", "sbp_std", "sbp_median"} <= set(tab.columns)
    assert abs(tab.loc[tab["group"] == "A", "sbp_mean"].iloc[0]
               - df.loc[df["group"] == "A", "sbp"].mean()) < 1e-9


def test_filter_records_dropped(df, run):
    res = dataops(df, "filter", expr="age >= 60", run=run)
    assert res.tables["filtered"].shape[0] == 3
    assert res.metrics["n_dropped"] == 5


def test_filter_empty_expr_raises(df, run):
    with pytest.raises(ValueError, match="筛选条件"):
        dataops(df, "filter", run=run)


def test_duplicates_finds_extra_rows(df, run):
    dup = pd.concat([df, df.iloc[[0]]], ignore_index=True)
    res = dataops(dup, "duplicates", vars=["id"], run=run)
    assert len(res.tables["duplicates"]) == 1
    assert res.metrics["n_duplicates"] == 1


def test_standardize_z_has_zero_mean(df, run):
    res = dataops(df, "standardize", vars=["sbp", "age"], method="z", run=run)
    tab = res.tables["standardized"]
    assert abs(tab["sbp"].mean()) < 1e-9
    assert abs(tab["sbp"].std(ddof=1) - 1) < 1e-9
