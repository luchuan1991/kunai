"""类别不平衡：SMOTE 过采样、类别权重、不平衡体检。

为什么单独成文件
----------------
医学数据里阳性率 10%–20% 是常态，AUC 高但敏感度低是这类论文最常见的硬伤。
处理手段只有三种，且**只能在训练集内做**：

| 手段 | 适用 | 代价 |
|------|------|------|
| 类权重（:func:`class_weights`） | 首选，不制造假样本 | 需要模型支持 ``class_weight`` |
| SMOTE（:func:`smote`） | 影像组学/表格特征，样本量够 | 合成样本落在噪声上会放大过拟合 |
| 阈值调整 | 只关心决策点 | 不改模型，改报告口径 |

实现说明
--------
SMOTE 只用数值列插值，类别列沿用父样本之一（对应 SMOTE-NC 的简化做法），
全程 numpy 向量化，不依赖 imblearn。合成样本带 ``_synthetic=True`` 标记，
方便在特征重要性里回溯"这个结论有没有被假样本带偏"。

**验证集绝对不能过采样**——这是数据泄漏里最隐蔽的一种：验证集被合成样本"平均化"，
指标虚高，外部验证立刻打回。
"""
from __future__ import annotations

from collections.abc import Iterable, Sequence

import numpy as np
import pandas as pd

from ..core.config import RunContext
from ..core.result import Result
from ..core.validate import coerce_binary


def class_weights(y: Iterable, mode: str = "balanced") -> dict[int, float]:
    """给两类样本算权重：``balanced`` 时少数类权重 = 多数类/少数类。"""
    v = coerce_binary(pd.Series(y), "outcome").to_numpy()
    n1, n0 = int((v == 1).sum()), int((v == 0).sum())
    if n1 == 0 or n0 == 0:
        raise ValueError("只有单一类别，无法计算权重")
    if mode != "balanced":
        return {0: 1.0, 1: 1.0}
    return {0: len(v) / (2 * n0), 1: len(v) / (2 * n1)}


def balance_report(y: Iterable, run: RunContext | None = None) -> Result:
    """类别比例 + 需要多少阳性样本才能让 EPV 达标。

    EPV<10 时，阳性样本数不足会让 Logistic 系数不稳，这是审稿人常问的点。
    """
    v = coerce_binary(pd.Series(y), "outcome").to_numpy()
    n, n1 = len(v), int(v.sum())
    res = Result.create("类别不平衡体检", run, n=n, positives=n1)
    res.add_table("balance", pd.DataFrame([
        {"类别": 1, "例数": n1, "占比": round(n1 / n, 4)},
        {"类别": 0, "例数": n - n1, "占比": round((n - n1) / n, 4)},
    ]))
    ratio = (n - n1) / max(n1, 1)
    res.add_metric("imbalance_ratio", round(ratio, 3))
    if n1 < 30:
        res.warn(f"阳性仅 {n1} 例：AUC 的 95%CI 会很宽，建议 ≥50 例再做外部验证")
    if ratio > 3:
        res.warn(f"不平衡比 {ratio:.1f}:1，AUC 会高估实际表现，应同时报告敏感度/NPV")
    res.add_text(
        f"阳性 {n1}/{n}（{n1 / n:.1%}）。按 EPV≥10，若用 10 个特征需 ≥{10 * 10} 个阳性样本。"
    )
    res.save()
    return res


def smote(
    df: pd.DataFrame,
    outcome: str,
    k: int = 5,
    ratio: float = 1.0,
    seed: int = 42,
    numeric: Sequence[str] | None = None,
    categorical: Sequence[str] | None = None,
    keep_original: bool = True,
) -> pd.DataFrame:
    """SMOTE 过采样（仅用于训练集）。

    参数
    ----
    k
        近邻数；少数类样本少于 ``k+1`` 时自动降到 ``n_min-1``。
    ratio
        合成后少数类 / 多数类的比例，1.0 表示完全平衡。
    numeric / categorical
        不传则自动按 dtype 判断（数值列插值、其余沿用父样本）。

    返回
    ----
    含合成样本的新表，多一列 ``_synthetic``（True 标记合成）。
    """
    if outcome not in df.columns:
        raise ValueError(f"缺少结局列 {outcome!r}")
    y = coerce_binary(df[outcome], outcome).to_numpy()
    numeric = list(numeric) if numeric else [
        c for c in df.columns if c != outcome and pd.api.types.is_numeric_dtype(df[c])
    ]
    categorical = list(categorical) if categorical else [
        c for c in df.columns if c != outcome and c not in numeric
    ]
    if not numeric:
        raise ValueError("没有数值特征可用于插值；请显式指定 numeric")

    # 少数类由样本数决定，不能写死成 y==1：临床上完全可能阳性占多数
    n0, n1 = int((y == 0).sum()), int((y == 1).sum())
    minor_label = 0 if n0 < n1 else 1
    pos = df.loc[y == minor_label]
    neg = df.loc[y == 1 - minor_label]
    if len(pos) < 2:
        raise ValueError(f"少数类（标签 {minor_label}）少于 2 例，SMOTE 无法插值")
    if len(pos) >= len(neg):
        return df.assign(_synthetic=False) if "_synthetic" not in df.columns else df

    k_eff = min(k, len(pos) - 1)
    n_target = int(round(len(neg) * ratio)) - len(pos)
    if n_target <= 0:
        return df.assign(_synthetic=False) if "_synthetic" not in df.columns else df

    X = pos[numeric].astype(float).to_numpy()
    # 近邻关系只在少数类内部找，距离用标准化后的欧氏距离（尺度差异否则会主导）
    mu, sd = X.mean(0), X.std(0)
    sd[sd == 0] = 1.0
    Z = (X - mu) / sd
    d2 = ((Z[:, None, :] - Z[None, :, :]) ** 2).sum(-1)
    np.fill_diagonal(d2, np.inf)
    nn = np.argsort(d2, axis=1)[:, :k_eff]

    rng = np.random.default_rng(seed)
    base = rng.integers(0, len(pos), n_target)
    partner = nn[base, rng.integers(0, k_eff, n_target)]
    alpha = rng.random((n_target, 1))
    Xs = X[base] + alpha * (X[partner] - X[base])

    synth = pd.DataFrame(Xs, columns=numeric)
    for col in categorical:
        pick = rng.random(n_target) < 0.5
        vals = pos[col].to_numpy()
        synth[col] = np.where(pick, vals[base], vals[partner])
    synth[outcome] = minor_label
    synth["_synthetic"] = True

    original = df.assign(_synthetic=False) if "_synthetic" not in df.columns else df.copy()
    if not keep_original:
        original = original.loc[original[outcome].astype(int) == 1 - minor_label]
    out = pd.concat([original, synth[numeric + categorical + [outcome, "_synthetic"]]],
                    ignore_index=True, sort=False)
    return out.sample(frac=1.0, random_state=seed).reset_index(drop=True)
