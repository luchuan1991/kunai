"""坏输入体检：报错要指得出问题，警告要不该沉默时沉默。

面向的是"不会写代码的医生"——他们最常踩的四类坑：

1. 列名打错（下拉里选错、手输错字）；
2. 某列整列缺失（导数据时就没这一列的值）；
3. 分组变量只有一个水平（筛完数据忘了）；
4. 两个变量完全共线（年龄与年龄×1 这类复制列）。

这几类如果**静默给结果**，比报错危险得多：用户会把 p 值和 OR 直接写进论文。
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

WEBAPP = Path(__file__).resolve().parents[1]
REPO = WEBAPP.parent
sys.path.insert(0, str(WEBAPP))
sys.path.insert(0, str(REPO))

DATA = REPO / "data" / "stats" / "临床统计示例队列.csv"


@pytest.fixture(scope="module")
def df():
    if not DATA.exists():
        pytest.skip("示例数据缺失")
    return pd.read_csv(DATA, encoding="utf-8-sig")


def test_wrong_column_lists_available_columns(df):
    from kunai_std.stats.hypothesis import hypothesis_test

    with pytest.raises(KeyError) as exc:
        hypothesis_test(df, kind="t2", y="收缩压X", group="组别")
    msg = str(exc.value)
    assert "收缩压X" in msg, "报错里必须出现用户填的那个列名"
    assert "可用列" in msg, "要告诉用户有哪些列可选，否则只能瞎猜"


def test_all_missing_outcome_blames_the_right_column(df):
    from kunai_std.stats.hypothesis import hypothesis_test

    bad = df.copy()
    bad["收缩压"] = np.nan
    with pytest.raises(ValueError) as exc:
        hypothesis_test(bad, kind="t2", y="收缩压", group="组别")
    msg = str(exc.value)
    # 早先这里报"组别 有 0 个水平"，把人引到分组变量上去查，其实问题在结局列
    assert "收缩压" in msg and "缺失" in msg
    assert "组别 有 0 个水平" not in msg


def test_single_group_table1_warns(df):
    from kunai_std.stats.table1 import table1

    one = df[df["组别"] == "对照"]
    res = table1(one, by="组别", vars=["年龄", "BMI"])
    warns = "；".join(res.warnings or [])
    assert "1 个水平" in warns, "单组基线表会输出一张没有 P 值的表，必须提示"


def test_collinear_covariates_warn(df):
    from kunai_std.stats.logistic import logit

    dup = df.copy()
    dup["年龄2"] = dup["年龄"]
    res = logit(dup, y="事件", xs=["年龄", "年龄2"], plot=False)
    warns = "；".join(res.warnings or [])
    assert "共线" in warns and "年龄2" in warns, "完全共线时两个变量都会'显著'，必须提示"
    assert "vif" in res.tables, "同时把 VIF 表给出来，用户才知道是哪一个变量"


def test_tiny_sample_warns(df):
    from kunai_std.stats.hypothesis import hypothesis_test

    res = hypothesis_test(df.head(6), kind="t2", y="收缩压", group="组别", plot=False)
    warns = "；".join(res.warnings or [])
    assert "样本过少" in warns, f"每组 3 例也能算出 P，必须提示效能不足：{warns}"


def test_binary_outcome_rejects_continuous(df):
    from kunai_std.stats.logistic import logit

    with pytest.raises(ValueError) as exc:
        logit(df, y="随访月", xs=["年龄"])
    assert "0/1" in str(exc.value)


def test_normal_inputs_are_not_noisy(df):
    """防误报：正常数据不该弹任何警告。"""
    from kunai_std.stats.logistic import logit
    from kunai_std.stats.table1 import table1

    assert not (table1(df, by="组别", vars=["年龄", "BMI", "性别"]).warnings or [])
    assert not (logit(df, y="事件", xs=["年龄", "BMI"], plot=False).warnings or [])
