"""
结构化多模态融合 DNN（ZkeyNet）——临床 / 深度学习 / 影像组学三分支融合。

数据路径解析优先级：显式参数 > 环境变量 > 仓库本地 ``data/structured``。

作为模块导入时**不触发训练**，仅在 ``python ZkeyNet.py`` 或
``if __name__ == "__main__"`` 时执行。
"""
from __future__ import annotations

import argparse
import os
from collections import namedtuple
from pathlib import Path

# 仓库本地结构化数据目录（相对本文件定位到 <repo>/data/structured）
_REPO_DATA_DIR = Path(__file__).resolve().parents[6] / "data" / "structured"


def _local(name: str) -> str:
    p = _REPO_DATA_DIR / name
    return str(p) if p.exists() else ""


def build_input_settings(
    clinical_file: str = "",
    deeplearning_file: str = "",
    radiomics_file: str = "",
) -> dict:
    """构建三分支输入配置（feature_file 为空时该分支不加载）。"""
    return {
        "Clinical": {
            "feature_file": clinical_file or _local("clinical.csv"),
            "input_dim": 8, "hidden_unit": [32, 16, 8, 4], "dropout": 0.2,
        },
        "DeepLearning": {
            "feature_file": deeplearning_file or _local("dl_features.csv"),
            "input_dim": 32, "hidden_unit": [32, 64, 128, 32], "dropout": 0.4,
        },
        "Radiomics": {
            "feature_file": radiomics_file or _local("rad_features.csv"),
            "norm": True, "input_dim": 107, "hidden_unit": [64, 128, 32],
            "dropout": 0.5,
        },
    }


def main(
    clinical_file: str = "",
    deeplearning_file: str = "",
    radiomics_file: str = "",
    label_file: str = "",
    model_root: str = "zkey_models",
    epochs: int = 8,
    trans_dim: int | None = 64,
    optimizer: str = "sgd",
) -> object:
    """训练结构化三分支融合 DNN。

    返回训练好的模型对象；``label_file`` 为标签 CSV（含 ``label`` 列）。
    """
    from zkey_algo.structure_dnn.run_structure_ZkeyNet import main as zkey_main

    input_settings = build_input_settings(
        clinical_file, deeplearning_file, radiomics_file)
    task_settings = {
        "pCR": {
            "label_file": label_file or _local("label.csv"),
            "type": "clf", "num_classes": 2, "weights": 1,
        }
    }
    fusion_settings = {"hidden_unit": [16, 32, 16], "dropout": 0.1}

    params = dict(
        input_settings=input_settings,
        task_settings=task_settings,
        fusion_settings=fusion_settings,
        trans_dim=trans_dim,
        batch_size=32,
        epochs=epochs,
        init_lr=0.0001,
        optimizer=optimizer,
        retrain="",
        model_root=model_root,
        add_date=False,
        iters_start=0,
        iters_verbose=1,
        save_per_epoch=True,
    )
    Args = namedtuple("Args", params)
    return zkey_main(Args(**params))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="结构化三分支融合 DNN 训练")
    parser.add_argument("--clinical", default="", help="临床特征 CSV")
    parser.add_argument("--deeplearning", default="", help="深度学习特征 CSV")
    parser.add_argument("--radiomics", default="", help="影像组学特征 CSV")
    parser.add_argument("--label", default="", help="标签 CSV")
    parser.add_argument("--model-root", default="zkey_models")
    parser.add_argument("--epochs", type=int, default=8)
    parser.add_argument("--trans-dim", type=int, default=64)
    parser.add_argument("--optimizer", default="sgd")
    args = parser.parse_args()
    main(
        clinical_file=args.clinical,
        deeplearning_file=args.deeplearning,
        radiomics_file=args.radiomics,
        label_file=args.label,
        model_root=args.model_root,
        epochs=args.epochs,
        trans_dim=args.trans_dim,
        optimizer=args.optimizer,
    )
