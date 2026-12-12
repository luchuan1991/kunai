"""机器学习线三处"静默出错"的回归测试。

1. **分类变量被静默剔除**：特征筛选里 ``pd.to_numeric(性别)`` 整列变 NaN，
   打分恒为 0、排最后被剔掉，表里只显示"分数 0"，看起来像"没有关联"。
2. **融合只认矩阵不认文件**：网页端只能传路径，填了 CSV 就报
   ``could not convert string to float: 'data/…csv'``。
3. **dict 结果整包塞进 metrics**：融合返回 540 维向量，前端把它渲染成
   一长串数字（指标卡被 540 个小数撑爆），权重表反而看不到。
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from kunai_std.manifest import value_manifest  # noqa: E402
from kunai_std.ml.features import select_features  # noqa: E402
from kunai_std.ml.fusion import fuse_views  # noqa: E402


@pytest.fixture()
def cohort(tmp_path):
    rng = np.random.default_rng(19)
    n = 400
    age = rng.normal(60, 10, n)
    sex = rng.choice(["男", "女"], n)
    grade = rng.choice(["I级", "II级", "III级"], n)       # 多水平分类
    noise = rng.normal(0, 1, n)
    lp = -1.2 + 0.06 * (age - 60) + 1.1 * (sex == "男") - 0.2 * (grade == "I级")
    df = pd.DataFrame({"y": rng.binomial(1, 1 / (1 + np.exp(-lp))),
                       "年龄": age.round(1), "性别": sex, "分级": grade,
                       "噪声": noise.round(2)})
    return df


def test_categorical_features_are_scored_not_dropped(cohort):
    res = select_features(cohort, outcome="y",
                          features=["年龄", "性别", "分级", "噪声"],
                          max_features=4, task="binary", seed=42)
    tbl = res.tables["features"].set_index("特征")
    # 性别有真实效应（β=1.1），分数必须明显大于 0
    assert tbl.loc["性别", "单变量分数"] > 0.05
    assert "编码" in tbl.columns
    assert "女→男" in str(tbl.loc["性别", "编码"])
    # 多水平变量也要参与（按水平编号），不能因为是文字就消失
    assert tbl.loc["分级", "单变量分数"] > 0
    assert any("编码" in t for t in res.text)


def test_categorical_selection_is_stable(cohort):
    res = select_features(cohort, outcome="y", features=["年龄", "性别"], max_features=2,
                          task="binary", seed=42)
    assert "性别" in res.metrics["selected"]


@pytest.fixture()
def views(tmp_path):
    rng = np.random.default_rng(23)
    n = 300
    lp = rng.normal(0, 1.2, n)
    y = rng.binomial(1, 1 / (1 + np.exp(-lp)))
    strong = 1 / (1 + np.exp(-(lp + rng.normal(0, 0.3, n))))
    weak = 1 / (1 + np.exp(-(lp * 0.5 + rng.normal(0, 0.9, n))))
    ref = pd.DataFrame({"患者编号": [f"P{i}" for i in range(n)],
                        "临床": strong.round(4), "组学": weak.round(4), "结局": y})
    test = pd.DataFrame({"患者编号": [f"T{i}" for i in range(n // 2)],
                         "临床": strong[:n // 2].round(4), "组学": weak[:n // 2].round(4),
                         "结局": y[:n // 2]})
    ref.to_csv(tmp_path / "ref.csv", index=False, encoding="utf-8-sig")
    test.to_csv(tmp_path / "test.csv", index=False, encoding="utf-8-sig")
    return ref, test, tmp_path


def test_fusion_accepts_csv_paths(views):
    ref, test, tmp = views
    r = fuse_views(scores_ref=str(tmp / "ref.csv"), scores_test=str(tmp / "test.csv"))
    w = r["weights"].set_index("视图")
    # 强视图权重必须更大（softmax by AUC）
    assert w.loc["临床", "权重"] > w.loc["组学", "权重"]
    assert 0.5 < r["auc_ref"] < 1.0
    assert r["auc_test"] is not None

    # 与数组调用必须完全一致：证明读文件没有改变语义
    y = ref["结局"].to_numpy(float)
    X = ref[["临床", "组学"]].to_numpy(float)
    r2 = fuse_views(y, X, temperature=0.05)
    assert abs(r2["auc_ref"] - r["auc_ref"]) < 1e-9
    assert np.allclose(np.sort(r2["weights"]["权重"]), np.sort(r["weights"]["权重"]))


def test_fusion_rejects_length_mismatch(views):
    ref, _, tmp = views
    y = ref["结局"].to_numpy(float)[:50]        # 故意少一半
    with pytest.raises(ValueError, match="不一致"):
        fuse_views(y, str(tmp / "ref.csv"))


def test_fusion_missing_file_message(views):
    with pytest.raises(ValueError, match="文件不存在"):
        fuse_views(scores_ref="data/不存在.csv")


def test_dict_result_becomes_tables_and_scalar_metrics(views):
    ref, test, tmp = views
    r = fuse_views(scores_ref=str(tmp / "ref.csv"), scores_test=str(tmp / "test.csv"))
    m = value_manifest(r, name="融合")
    assert "weights" in m["tables"]
    keys = list(m["metrics"])
    # 向量不能整包进指标卡：只留条数与均值
    assert any("fused_ref（个数）" in k for k in keys)
    assert "fused_ref" not in keys
    assert m["metrics"]["fused_ref（个数）"] == len(ref)
    assert any(t.startswith("fused_ref 前 10 个值") for t in m["text"])


def test_dict_result_skips_empty_and_counts_rows():
    df = pd.DataFrame({"x": [1, 2, 3]})
    m = value_manifest({"train": df, "val": None}, name="拆分")
    assert list(m["tables"]) == ["train"]
    assert m["metrics"]["train（行数）"] == 3
    assert "val" not in m["metrics"]


def test_grid_imputes_with_train_median_only():
    """插补不能看测试集：``_prepare(impute=False)`` 必须保留 NaN，交给拆分后再填。"""
    from kunai_std.ml.grid import _prepare

    df = pd.DataFrame({"y": [0, 1, 0, 1], "x": [1.0, np.nan, 3.0, 4.0]})
    X_keep, _, _ = _prepare(df, "y", ["x"], impute=False)
    assert np.isnan(X_keep).any(), "impute=False 时不应填缺失"
    X_fill, _, _ = _prepare(df, "y", ["x"], impute=True)
    assert not np.isnan(X_fill).any()
    assert X_fill[1, 0] == 3.0          # 全表中位数 (1,3,4) → 3.0


def test_grid_and_compare_agree_on_holdout_auc():
    """同一份数据、同一 seed，网格搜索与多模型比较的留出集 AUC 必须一致。

    修前差 0.0003：grid 在全表上算中位数再拆分（信息泄漏），compare 用
    ``TabularEncoder.fit(train)`` 才是对的。两边统一成"训练集中位数"后应完全相同。
    """
    from kunai_std.ml.grid import grid_search
    from kunai_std.ml.insight import compare_models

    rng = np.random.default_rng(31)
    n = 320
    age = rng.normal(60, 10, n)
    alb = np.clip(rng.normal(38, 5, n), 20, 52)
    crp = np.abs(rng.gamma(1.6, 4, n))
    lp = -1.1 + 0.04 * (age - 60) - 0.07 * (alb - 38) + 0.16 * (crp - 6)
    df = pd.DataFrame({"y": rng.binomial(1, 1 / (1 + np.exp(-lp))),
                       "年龄": age.round(1), "白蛋白": alb.round(1), "CRP": crp.round(2)})
    idx = rng.choice(n, int(n * 0.08), replace=False)
    df.loc[idx, "CRP"] = np.nan                      # 有缺失才有插补差异

    feats = ["年龄", "白蛋白", "CRP"]
    g = grid_search(df, outcome="y", features=feats, model="logit_np",
                    param_grid={"max_iter": [300]}, cv=3, test_size=0.25, seed=42)
    # compare_models 至少要两个模型，取表里 logit_np 那一行来比
    c = compare_models(df, outcome="y", features=feats, models=["logit_np", "logit"],
                       test_size=0.25, missing="median", seed=42, plot=False)
    row = c.tables["compare"].set_index("模型").loc["logit_np"]
    gap = abs(float(g.metrics["留出集 AUC"]) - float(row["AUC"]))
    assert gap < 1e-6, f"两入口留出集 AUC 差 {gap:.6f}，说明插补/拆分仍不一致"
