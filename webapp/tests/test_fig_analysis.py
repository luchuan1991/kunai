"""本地分析的输入契约、统计量与序列化精度。"""
import numpy as np
import pandas as pd
import pytest

from app import ability_catalog
from app.fig_analysis import METHODS, analyze, example, parse, table_payload


@pytest.mark.parametrize("method", sorted(METHODS))
def test_example_contract(method):
    frame = parse(method, example(method))
    assert len(frame) > 1
    with pytest.raises(ValueError, match="缺少必需列"):
        parse(method, "unknown\n1")


def test_directory_links():
    routes = [item["route"] for item in ability_catalog.ABILITIES
              if item["route"].startswith("figures/abilities?analysis=")]
    assert {route.split("=")[1] for route in routes} == {key for key in METHODS if "-" not in key}


def test_unquoted_tree_paste():
    text = "tree\n(A,(B,C));\n((A,B),C);"
    assert parse("mb-tangle", text).tree.tolist() == text.splitlines()[1:]


def test_table_precision():
    frame = pd.DataFrame({"p": [1e-42, np.nan]})
    assert table_payload(frame)["data"] == [[1e-42], [None]]


def test_individual_prediction_interval():
    sm = pytest.importorskip("statsmodels.api")
    text = example("pred_interval")
    df = parse("pred_interval", text)
    fit = sm.OLS(df.y, sm.add_constant(df.age)).fit()
    table = analyze("pred_interval", text)["tables"]["预测区间"]
    grid, pred, lower, upper = np.array(table["data"]).T
    check = fit.get_prediction(sm.add_constant(grid)).summary_frame()
    np.testing.assert_allclose([pred, lower, upper], [check["mean"], check.obs_ci_lower, check.obs_ci_upper])


@pytest.mark.parametrize("method,table", [
    ("wqs", "权重"), ("drug_coloc", "后验概率"), ("mb-vpa", "方差分解"),
])
def test_components_sum_to_one(method, table):
    pytest.importorskip("sklearn")
    result = analyze(method, example(method))
    assert sum(row[1] for row in result["tables"][table]["data"]) == pytest.approx(1)
