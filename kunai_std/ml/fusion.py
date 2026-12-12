"""多视图自适应融合：把 ASFF 的"softmax 可学习权重"搬到表格/多组学上。

为什么要这一层
--------------
ASFF 原文解决的是"多尺度特征图怎么加权"，权重是逐像素的、可学习的。
临床多组学（影像组学 / 转录组 / 蛋白 / 证候量表）本质是**多视图**问题：
每个视图各训一个模型，再融合。最常见的做法是拍平均权重或取最好那一个，
前者被差视图拖累、后者浪费信息。

本模块按 ASFF 的思路给每个视图一个 **softmax 归一化权重**，区别有两点：
1. 权重在**参考集**上估计（训练折或内部验证折），再应用到测试集 —— 防信息泄漏；
2. 权重由各视图在参考集上的表现决定（默认 AUC），可加温度控制"平均 vs 押注"。

必须说清楚的边界
----------------
* 这不是"可学习的端到端融合"，权重是**两步估计**（先定权重再融合），
  优点是零依赖、可解释、小样本稳；缺点是放弃了视图间的交互项。
  真要交互项，请上堆叠（stacking）或 :mod:`kunai_std.dl` 的多模态网络。
* 权重只在参考集上算，样本量 <50 时 AUC 本身不稳，权重会跳，建议配 Bootstrap。
"""
from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

import numpy as np
import pandas as pd

from .evaluate import metrics as eval_metrics


#: 打分矩阵里可能出现的结局列名与 ID 列名（读 CSV 时自动剔除，不当成视图）
_Y_NAMES = ("结局", "y", "Y", "outcome", "label", "target")
_ID_NAMES = ("患者编号", "病人编号", "id", "ID", "subject_id", "sample_id", "编号")


def _split_matrix(obj, what: str = "打分矩阵"):
    """把"矩阵或文件路径"统一成 (scores, 文件自带结局或 None)。

    网页端只能传**文件路径**：原来 scores_ref 只认矩阵，用户填了 CSV 路径就报
    ``could not convert string to float: 'data/…csv'``——看起来像数据有问题，
    实际是压根没读文件。
    """
    if isinstance(obj, (str, Path)):
        p = Path(str(obj))
        if not p.exists():
            raise ValueError(f"{what}文件不存在：{p}")
        df = pd.read_csv(p)
    elif isinstance(obj, pd.DataFrame):
        df = obj.copy()
    else:
        return obj, None

    ycol = next((c for c in df.columns if str(c).strip() in _Y_NAMES), None)
    y = pd.to_numeric(df[ycol], errors="coerce").to_numpy(float) if ycol else None
    drop = [c for c in df.columns
            if c == ycol or str(c).strip() in _ID_NAMES]
    scores = df.drop(columns=drop)
    nonnum = [c for c in scores.columns if not pd.api.types.is_numeric_dtype(scores[c])]
    if nonnum:
        raise ValueError(
            f"{what}里这些列不是数值，无法当视图分数：{nonnum}"
            f"。矩阵应是「一行一个样本、一列一个视图」，ID 列名用"
            f"{list(_ID_NAMES[:3])}，结局列用「结局/y/outcome」。"
        )
    if scores.shape[1] == 0:
        raise ValueError(f"{what}里没有任何数值列（视图分数）")
    return scores, y


def _as_views(scores) -> dict[str, np.ndarray]:
    if isinstance(scores, Mapping):
        return {k: np.asarray(v, dtype=float).ravel() for k, v in scores.items()}
    if isinstance(scores, pd.DataFrame):
        return {c: scores[c].to_numpy(dtype=float) for c in scores.columns}
    arr = np.asarray(scores, dtype=float)
    if arr.ndim == 1:
        return {"view0": arr}
    return {f"view{i}": arr[:, i] for i in range(arr.shape[1])}


def fit_view_weights(
    y_ref: np.ndarray,
    scores_ref,
    temperature: float = 0.05,
    floor: float = 0.5,
) -> pd.DataFrame:
    """在参考集上估计各视图权重（softmax of AUC）。

    Args:
        y_ref: 二分类标签。
        scores_ref: 视图名 → 参考集上的预测概率（1D 数组），或 ``n×k`` 矩阵。
        temperature: softmax 温度。越小越"押注最好的视图"，越大越接近等权。
            0.05 时 AUC 差 0.02 约对应 1.5 倍权重。
        floor: AUC 下限，用于压低倒挂视图的影响（默认 0.5 = 与随机等价）。

    Returns:
        ``DataFrame``，列：视图 / 参考AUC / 权重。一行一个视图，按权重降序。
    """
    views = _as_views(scores_ref)
    rows = []
    for name, s in views.items():
        if s.shape[0] != len(y_ref):
            raise ValueError(f"视图 {name} 样本数 {s.shape[0]} 与参考集 {len(y_ref)} 不一致")
        auc = float(eval_metrics(y_ref, s)["auc"])
        rows.append({"视图": name, "参考AUC": round(auc, 4), "_logit": max(auc, floor)})
    df = pd.DataFrame(rows)
    z = df["_logit"].to_numpy() / max(temperature, 1e-6)
    w = np.exp(z - z.max())
    df["权重"] = (w / w.sum()).round(6)
    return df.drop(columns="_logit").sort_values("权重", ascending=False).reset_index(drop=True)


def fuse_scores(scores, weights: Mapping[str, float] | pd.DataFrame) -> np.ndarray:
    """按权重加权求和（返回融合后的概率向量，未做再校准）。"""
    views = _as_views(scores)
    if isinstance(weights, pd.DataFrame):
        w = dict(zip(weights["视图"], weights["权重"], strict=False))
    else:
        w = dict(weights)
    missing = set(views) - set(w)
    if missing:
        raise KeyError(f"权重里缺这些视图：{sorted(missing)}")
    total = sum(w[k] for k in views)
    if total <= 0:
        raise ValueError("权重之和必须为正")
    out = sum(views[k] * (w[k] / total) for k in views)
    return np.clip(out, 0.0, 1.0)


def fuse_views(
    y_ref: np.ndarray | None = None,
    scores_ref=None,
    scores_test=None,
    y_test: np.ndarray | None = None,
    temperature: float = 0.05,
) -> dict:
    """一步完成：参考集定权重 → 融合 →（可选）在测试集评价。

    ``scores_ref`` / ``scores_test`` 可以是矩阵，也可以是 **CSV 路径**
    （一行一样本、一列一个视图，可含「结局」列与 ID 列）。矩阵自带结局列时
    优先用它——避免"上传的表"和"路径指向的表"行序不一致导致的静默错配。

    Returns:
        ``{"weights": DataFrame, "fused_ref": 向量, "fused_test": 向量或 None,
        "auc_ref": float, "auc_test": float 或 None}``。
    """
    scores_ref, y_from_ref = _split_matrix(scores_ref, "参考集打分矩阵")
    if y_from_ref is not None:
        if y_ref is not None and len(np.ravel(y_ref)) != len(y_from_ref):
            raise ValueError(
                f"参考集结局长度 {len(np.ravel(y_ref))} 与打分矩阵行数 {len(y_from_ref)} 不一致，"
                "请确认矩阵与结局来自同一批样本"
            )
        y_ref = y_from_ref
    if y_ref is None:
        raise ValueError("参考集缺少结局：请让打分矩阵带上「结局」列，或另外指定结局列")
    weights = fit_view_weights(y_ref, scores_ref, temperature=temperature)
    fused_ref = fuse_scores(scores_ref, weights)
    out = {
        "weights": weights,
        "fused_ref": fused_ref,
        "auc_ref": float(eval_metrics(y_ref, fused_ref)["auc"]),
        "fused_test": None,
        "auc_test": None,
    }
    if scores_test is not None:
        scores_test, y_from_test = _split_matrix(scores_test, "测试集打分矩阵")
        if y_from_test is not None:
            y_test = y_from_test          # 同上：矩阵自带的结局最不会错位
        fused_test = fuse_scores(scores_test, weights)
        out["fused_test"] = fused_test
        if y_test is not None:
            out["auc_test"] = float(eval_metrics(y_test, fused_test)["auc"])
    return out
