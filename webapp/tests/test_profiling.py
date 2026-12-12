"""数据画像可视化（profiling）测试。"""

import pandas as pd

from app.config import STATIC_DIR
from app.profiling import build_chart_data

SAMPLE = STATIC_DIR / "sample" / "demo_clinical.csv"


def test_build_chart_data_nonempty():
    df = pd.read_csv(SAMPLE)
    columns = [{"name": str(c), "dtype": "numeric", "n_unique": 0} for c in df.columns]
    data = build_chart_data(df, columns, len(df))

    assert data["ok"] is True
    assert data["missing_heatmap"]["columns"] == [str(c) for c in df.columns]
    assert data["histograms"], "demo_clinical 应含数值列直方图"
    assert data["category_balance"], "demo_clinical 应含分类列类别平衡"

    h = data["histograms"][0]
    assert set(h["stats"]) == {"mean", "std", "skew", "kurtosis", "shapiro_p", "n"}
    assert len(h["bins"]) == len(h["counts"])

    bal = data["category_balance"][0]
    assert bal["total"] == len(df)
    assert bal["counts"]


def test_build_chart_data_empty_and_all_missing():
    # 全缺失数值列不崩（直方图应跳过）；高基数数值列进直方图；
    # 低基数数值列（n_unique<=10）按约定归为分类平衡，不进直方图。
    df = pd.DataFrame({
        "num": list(range(15)),          # 高基数数值 → 直方图
        "allna": [None] * 15,            # 全缺失 → 跳过
        "lowcard": [0, 1] * 7 + [0],     # 低基数数值 → 类别平衡
        "cat": ["a", "b", "a"] * 5,
    })
    data = build_chart_data(df, [], len(df))
    assert data["ok"] is True
    hist_cols = {h["column"] for h in data["histograms"]}
    assert "allna" not in hist_cols
    assert "lowcard" not in hist_cols
    assert "num" in hist_cols
    balance_cols = {c["column"] for c in data["category_balance"]}
    assert "lowcard" in balance_cols
