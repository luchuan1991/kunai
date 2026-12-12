"""多中心回归 · 逻辑回归（二分类）交叉验证脚本。

对形如 ``编号, 特征列..., label, <尾列>`` 的表格数据做 5 折交叉验证：
取第 ``k`` 折作为验证集，其余折训练，输出验证集与测试集的
准确率 / 精确率 / 召回率 / F1，并保存模型权重。

数据契约
--------
- 第 0 列：样本编号（``编号``）
- 中间列（``iloc[:, 1:-2]``）：特征
- ``label`` 列：二分类标签（0/1）
- 最后两列之一为 ``label``，另一列可为中心/分组等（忽略）

输入文件支持 ``.csv`` / ``.tsv`` / ``.xlsx``（按扩展名自动识别，默认 ``.xlsx``）。

作为模块导入时**不触发任何文件读写或目录创建**，仅在
``python LogReg.py`` 或 ``if __name__ == "__main__"`` 时执行。
"""
from __future__ import annotations

import argparse
import os

import numpy as np
import pandas as pd
from joblib import dump
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score
from sklearn.model_selection import KFold

# 默认输入 / 输出路径（可由命令行覆盖）
DEFAULT_TRAIN_PATH = r"./data/train_data_info.xlsx"
DEFAULT_TEST_PATH = r"./data/test_data_info.xlsx"
DEFAULT_WORK_DIR = r"./runs/logreg"

# 默认超参
DEFAULT_EPOCHS = 100
DEFAULT_K = 4
DEFAULT_SEED = 2024


def _read_tabular(path: str) -> pd.DataFrame:
    """按扩展名自动选择 CSV / TSV / Excel 读取。"""
    lower = path.lower()
    if lower.endswith((".csv", ".tsv")):
        sep = "\t" if lower.endswith(".tsv") else ","
        return pd.read_csv(path, sep=sep)
    return pd.read_excel(path)


def build_argparser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="逻辑回归二分类交叉验证")
    parser.add_argument(
        "-train_dxp", "--train_data_xlsx_path",
        type=str, default=DEFAULT_TRAIN_PATH,
    )
    parser.add_argument(
        "-test_dxp", "--test_data_xlsx_path",
        type=str, default=DEFAULT_TEST_PATH,
    )
    parser.add_argument("--work_dir", type=str, default=DEFAULT_WORK_DIR)
    parser.add_argument("--epochs", type=int, default=DEFAULT_EPOCHS)
    parser.add_argument("-k", "--k", type=int, default=DEFAULT_K)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    return parser


def build_model(args: argparse.Namespace) -> LogisticRegression:
    return LogisticRegression(max_iter=args.epochs, random_state=args.seed)


def get_train_data(args: argparse.Namespace) -> tuple[dict, dict]:
    """读取训练表，按 5 折切分，返回第 ``k`` 折作为验证集的 (train_data, val_data)。"""
    data_info = (
        _read_tabular(args.train_data_xlsx_path)
        .sample(frac=1, random_state=args.seed)
        .reset_index(drop=True)
    )

    kfold = KFold(n_splits=5, shuffle=True, random_state=args.seed)

    folds: dict = {}
    for i, (train_indices, val_indices) in enumerate(kfold.split(data_info)):
        if i == args.k:
            folds = {
                "train": data_info.iloc[train_indices],
                "val": data_info.iloc[val_indices],
            }

    train_patient_index = folds["train"]["编号"]
    train_X = folds["train"].iloc[:, 1:-2].values.astype(np.float32)
    train_y = folds["train"]["label"].values
    val_patient_index = folds["val"]["编号"]
    val_X = folds["val"].iloc[:, 1:-2].values.astype(np.float32)
    val_y = folds["val"]["label"].values

    train_data = {"编号": train_patient_index, "X": train_X, "y": train_y}
    val_data = {"编号": val_patient_index, "X": val_X, "y": val_y}

    return train_data, val_data


def get_test_data(args: argparse.Namespace) -> dict:
    data_info = (
        _read_tabular(args.test_data_xlsx_path)
        .sample(frac=1, random_state=args.seed)
        .reset_index(drop=True)
    )

    test_patient_index = data_info["编号"]
    test_X = data_info.iloc[:, 1:-2].values.astype(np.float32)
    test_y = data_info["label"].values

    return {"编号": test_patient_index, "X": test_X, "y": test_y}


def predict(model: LogisticRegression, data: dict) -> dict:
    y_pred = model.predict(data["X"])

    acc = accuracy_score(data["y"], y_pred)
    precision = precision_score(data["y"], y_pred, zero_division=0)
    recall = recall_score(data["y"], y_pred, zero_division=0)
    f1 = f1_score(data["y"], y_pred, zero_division=0)

    return {"pred": y_pred, "acc": acc, "precision": precision, "recall": recall, "f1": f1}


def save_result(
    model: LogisticRegression,
    val_data: dict,
    test_data: dict,
    args: argparse.Namespace,
) -> None:
    dump(model, os.path.join(args.work_dir, "weights.pkl"))

    val_result = predict(model, val_data)
    test_result = predict(model, test_data)

    split_line = "=" * 100 + "\n"
    with open(os.path.join(args.work_dir, "val_result.txt"), "w", encoding="utf-8") as f:
        f.writelines(
            f"编号: {i} - true: {p!s}, pred: {t!s}\n"
            for i, p, t in zip(val_data["编号"], val_data["y"], val_result["pred"])
        )
        f.write(split_line)
        f.write(
            f"acc: {val_result['acc']!s}\n"
            f"precision: {val_result['precision']!s}\n"
            f"recall: {val_result['recall']!s}\n"
            f"f1: {val_result['f1']!s}\n"
        )
    with open(os.path.join(args.work_dir, "test_result.txt"), "w", encoding="utf-8") as f:
        f.writelines(
            f"编号: {i} - true: {p!s}, pred: {t!s}\n"
            for i, p, t in zip(test_data["编号"], test_data["y"], test_result["pred"])
        )
        f.write(split_line)
        f.write(
            f"acc: {test_result['acc']!s}\n"
            f"precision: {test_result['precision']!s}\n"
            f"recall: {test_result['recall']!s}\n"
            f"f1: {test_result['f1']!s}\n"
        )


def main(argv: list[str] | None = None) -> dict:
    """解析参数、创建输出目录并执行训练 → 验证 → 测试 → 保存。

    Returns
    -------
    dict:
        含 ``work_dir`` 及验证/测试集指标摘要。
    """
    args = build_argparser().parse_args(argv)
    args.work_dir = os.path.join(args.work_dir, str(args.k))
    os.makedirs(args.work_dir, exist_ok=True)

    train_data, val_data = get_train_data(args)
    test_data = get_test_data(args)

    model = build_model(args)
    model.fit(train_data["X"], train_data["y"])

    save_result(model, val_data, test_data, args)

    val_metric = predict(model, val_data)
    test_metric = predict(model, test_data)
    print(f"工作目录: {args.work_dir}")
    print(
        f"验证集 - acc: {val_metric['acc']:.4f}, f1: {val_metric['f1']:.4f}"
    )
    print(
        f"测试集 - acc: {test_metric['acc']:.4f}, f1: {test_metric['f1']:.4f}"
    )
    print("Done.")

    return {
        "work_dir": args.work_dir,
        "val": {k: v for k, v in val_metric.items() if k != "pred"},
        "test": {k: v for k, v in test_metric.items() if k != "pred"},
    }


if __name__ == "__main__":
    main()
