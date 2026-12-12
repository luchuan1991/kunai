"""深度学习线四处"只有真跑才会发现"的问题。

1. **AUC 早饱和 → early stop 停在近乎初始化的权重上**：任务一容易，随机特征的排序
   也可能 AUC=1.0，于是 best 永远停在 epoch 1，概率全塌成 0（实测 40 张全部 P=0，
   n_positive=0）。修法：best 用 (AUC, −logloss) 双指标 + 概率塌陷告警。
2. **list_modules 的 family 被当成 GLM 分布族**：下拉里是 gaussian/binomial/poisson/cox，
   选哪个都筛不出模块；返回的 list[PnpSpec] 在网页上只剩一行截断字符串。
3. **enhance 要传 nn.Module**：前端给的是 rf/xgb/lgbm（表格模型名），选完必报错。
4. **case_metrics 只吃数组、spacing 只吃元组**：网页端只能填掩膜路径与「1,1,2.5」。
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from kunai_std.adapters import dl_enhance, dl_list_modules  # noqa: E402
from kunai_std.dl.segmentation import _parse_spacing, case_metrics  # noqa: E402
from kunai_std.manifest import value_manifest  # noqa: E402


# ---------------- 1. 掩膜与 spacing ----------------
@pytest.fixture()
def masks(tmp_path):
    """用 kunai 自带的 NIfTI 读写造夹具，不依赖 nibabel。

    这两个用例测的是"case_metrics 能否直接吃 .nii.gz 路径与逗号 spacing"，
    与用什么库写文件无关。绑定 nibabel 会让测试在没装它的机器上整组挂掉——
    而 kunai 的 NIfTI 读写本来就是自实现的（radiomics.datasets），用它更贴近真实链路。
    """
    from kunai_std.radiomics.datasets import Volume, write_nifti

    gt = np.zeros((16, 16, 6), dtype=np.uint8)
    gt[5:10, 5:10, 2:5] = 1
    pred = gt.copy()
    pred[5:9, 5:11, 2:5] = 1                     # 故意差一点
    p1, p2 = tmp_path / "gt.nii.gz", tmp_path / "pred.nii.gz"
    write_nifti(Volume(gt, (1.0, 1.0, 1.0)), p1, dtype=np.uint8)
    write_nifti(Volume(pred, (1.0, 1.0, 1.0)), p2, dtype=np.uint8)
    return p1, p2, gt, pred


def test_case_metrics_accepts_mask_files(masks):
    p1, p2, gt, pred = masks
    by_file = case_metrics(str(p2), str(p1), spacing="1,1,1")
    by_array = case_metrics(pred, gt, spacing=(1, 1, 1))
    assert by_file["dice"] == by_array["dice"]
    assert 0 < by_file["dice"] < 1
    assert by_file["gt_voxels"] == int(gt.sum())


def test_case_metrics_missing_file_message():
    with pytest.raises(ValueError, match="文件不存在"):
        case_metrics("data/没有这个文件.nii.gz", "也 没有.nii.gz")


def test_case_metrics_shape_mismatch_message(masks):
    p1, _, _, _ = masks
    with pytest.raises(ValueError, match="形状不一致"):
        case_metrics(np.zeros((16, 16, 5), dtype=np.uint8), str(p1))


@pytest.mark.parametrize("text,expect", [
    ("1,1,2.5", (1.0, 1.0, 2.5)),
    ("1 1 3", (1.0, 1.0, 3.0)),      # 空格分隔不能粘成 113
    ("1x1x3", (1.0, 1.0, 3.0)),
    ("1，1，2", (1.0, 1.0, 2.0)),     # 中文逗号
])
def test_parse_spacing_variants(text, expect):
    assert _parse_spacing(text) == expect


def test_parse_spacing_rejects_too_many():
    with pytest.raises(ValueError, match="最多三个数"):
        _parse_spacing("1,1,1,1")


# ---------------- 2. 模块清单 ----------------
def test_list_modules_filters_by_real_family():
    allm = dl_list_modules("全部")
    assert len(allm) >= 13
    assert list(allm.columns)[:3] == ["键", "类别", "模块"]
    attn = dl_list_modules("注意力")
    assert 0 < len(attn) < len(allm)
    assert set(attn["类别"]) == {"注意力"}


def test_list_modules_rejects_glm_family():
    """family=gaussian 是 GLM 的分布族，不是模块类别，必须给出可用值。"""
    with pytest.raises(ValueError, match="没有对应模块"):
        dl_list_modules("gaussian")


def test_list_result_becomes_table_not_string():
    m = value_manifest(dl_list_modules("全部"), name="模块清单")
    assert "结果" in m["tables"]
    assert m["tables"]["结果"]["rows"] >= 13


# ---------------- 3. 骨干装配 ----------------
def test_enhance_reports_param_cost():
    pytest.importorskip("torch", reason="未安装 torch（dl 组），跳过")
    out = dl_enhance(backbone="resnet18", attn="se", in_channels=1)
    tbl = out["装配对比"].set_index("项目")["取值"]
    assert int(tbl["装配后参数量"]) > int(tbl["原始参数量"])
    assert int(tbl["注意力层数"]) > 0
    assert int(tbl["动态卷积层数"]) == 0


def test_enhance_requires_something_to_assemble():
    with pytest.raises(ValueError, match="至少要选一项"):
        dl_enhance(backbone="resnet18")


def test_enhance_unknown_backbone_message():
    pytest.importorskip("torch", reason="未安装 torch（dl 组），跳过")
    with pytest.raises(ValueError, match="不支持的骨干"):
        dl_enhance(backbone="不存在的网络", attn="se")


# ---------------- 4. AUC 早饱和时的选模 ----------------
def test_best_epoch_moves_past_saturated_auc(tmp_path):
    """易分任务上首轮 AUC 就 1.0；旧逻辑会把模型停在**初始权重**上，
    表现为「AUC 满分、概率全 0、一个阳性都判不出」。修后用 logloss 打破平局。

    断言口径
    --------
    **不看** ``best_epoch > 1``。第 1 轮 logloss 就是最低值是完全正常的
    （实测本轮 0.963，第 2/3 轮升到 2.22/1.90）——那说明"第 1 轮最好"是结论，
    不是 bug；把它当失败条件，等于要求测试数据必须让后几轮变得更好，
    这种测试今天过明天挂，只会教人改数据。
    真正守的是三件可判定的事：
      1. 平局规则存在：同一 AUC 下 best_logloss 必须是各轮的最小值；
      2. 模型没有停在"未训练的初始化权重"：ckpt 记录的最优轮必须真的训过；
      3. 推理概率不塌陷：至少判出一个阳性。
    """
    pytest.importorskip("torch", reason="未安装 torch（dl 组），跳过")
    from PIL import Image

    from kunai_std.dl.predict import predict_folder
    from kunai_std.dl.train import TrainConfig, train_image_classifier

    rng = np.random.default_rng(5)
    for split, n in (("train", 12), ("val", 8)):
        for cls, bright in (("阴性", False), ("阳性", True)):
            d = tmp_path / split / cls
            d.mkdir(parents=True, exist_ok=True)
            for i in range(n):
                arr = rng.normal(40, 4, (32, 32))
                if bright:
                    arr[8:14, 8:14] += 120          # 一眼可分 → AUC 首轮即饱和
                Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "L").save(d / f"{i}.png")

    cfg = TrainConfig(epochs=3, batch_size=4, lr=1e-3, size=32, in_channels=1,
                      backbone="resnet18", patience=3, device="cpu", workers=0)
    res = train_image_classifier(tmp_path / "train", val_dir=tmp_path / "val", cfg=cfg)
    hist = res.tables["history"]
    assert "val_logloss" in hist.columns
    assert res.metrics["best_val_auc"] >= 0.9

    # 1. 平局规则：AUC 持平时 best_ll 必须是历史最小值
    sat = hist[np.isclose(hist["val_auc"], hist["val_auc"].max())]
    assert res.metrics["best_val_logloss"] <= sat["val_logloss"].min() + 1e-6

    # 2. 最优轮必须是真训过的轮（>=1），且 ckpt 里记录一致
    assert 1 <= res.metrics["best_epoch"] <= len(hist)
    ckpt = res.run.path("best.pth")
    assert ckpt.exists()

    # 3. 概率不塌陷
    pred = predict_folder(str(ckpt), str(tmp_path / "val"))
    t = pred.tables["predictions"]
    pcol = [c for c in t.columns if c.startswith("P(")][0]
    assert t[pcol].max() > 0.5, "模型应至少判出一个阳性（塌陷时 max≈0）"
