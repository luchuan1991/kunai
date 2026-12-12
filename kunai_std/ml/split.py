"""数据划分：先划分、再预处理，避免信息泄漏。

三种划分
--------
* **随机分层**：单中心最常用，按结局比例分层
* **按中心**：多中心外部验证（留一个中心做 test）
* **按时间**：时间外部验证（用早期数据训练、后期数据验证）

**为什么单独一个模块**：绝大多数"模型太好"的论文错在这里——先在全样本上做
标准化/特征筛选，再划分。本模块强制返回"划分后的索引"，让预处理只能在训练集上 fit。
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def split_cohort(
    df: pd.DataFrame,
    outcome: str | None = None,
    test_size: float = 0.3,
    val_size: float = 0.0,
    by_center: str | None = None,
    test_center: str | None = None,
    by_time: str | None = None,
    seed: int = 42,
) -> dict[str, pd.DataFrame]:
    """返回 ``{"train": df, "val": df|None, "test": df}``。

    参数
    ----
    outcome
        结局列，给出则按它分层（分类）或分位数分层（连续）。
    by_center / test_center
        按中心划分：``test_center`` 指定的中心整体进 test，其余按 test_size 再切。
    by_time
        时间列：按分位数切，后段作 test。
    """
    if by_center:
        if not test_center or test_center not in set(df[by_center].dropna()):
            raise ValueError(f"test_center={test_center!r} 不在 {by_center} 的取值中")
        test_mask = df[by_center] == test_center
        rest = df[~test_mask].sample(frac=1.0, random_state=seed)
        n_val = int(len(rest) * val_size) if val_size > 0 else 0
        val = rest.iloc[:n_val] if n_val else None
        train = rest.iloc[n_val:]
        return {"train": train, "val": val, "test": df[test_mask]}

    if by_time:
        s = pd.to_numeric(df[by_time], errors="coerce")
        cutoff = s.quantile(1 - test_size)
        test_mask = s > cutoff
        rest = df[~test_mask]
        n_val = int(len(rest) * val_size) if val_size > 0 else 0
        val = rest.iloc[:n_val] if n_val else None
        return {"train": rest.iloc[n_val:], "val": val, "test": df[test_mask]}

    # 随机分层
    if outcome and outcome in df.columns:
        y = df[outcome]
        if pd.api.types.is_numeric_dtype(y) and y.nunique() > 5:
            strata = pd.qcut(y, q=5, labels=False, duplicates="drop")
        else:
            strata = y.astype("string").fillna("缺失")
        rng = np.random.default_rng(seed)
        idx_test, idx_rest = [], []
        for _, grp in df.groupby(strata, observed=True):
            ids = grp.index.to_numpy(copy=True)
            rng.shuffle(ids)
            k = max(1, int(round(len(ids) * test_size)))
            idx_test.extend(ids[:k].tolist())
            idx_rest.extend(ids[k:].tolist())
        rest = df.loc[idx_rest]
        test = df.loc[idx_test]
        if val_size > 0:
            n_val = min(max(1, int(len(df) * val_size)), len(rest) - 1)
            shuffled = rest.sample(frac=1.0, random_state=seed)
            return {"train": shuffled.iloc[n_val:], "val": shuffled.iloc[:n_val], "test": test}
        return {"train": rest, "val": None, "test": test}

    shuffled = df.sample(frac=1.0, random_state=seed)
    n_test = max(1, int(len(df) * test_size))
    return {"train": shuffled.iloc[n_test:], "val": None, "test": shuffled.iloc[:n_test]}


def cv_folds(
    df: pd.DataFrame, outcome: str | None = None, n_splits: int = 5, seed: int = 42
) -> list[tuple[np.ndarray, np.ndarray]]:
    """分层 K 折索引（返回 (train_idx, valid_idx) 列表，供交叉验证用）。"""
    rng = np.random.default_rng(seed)
    if outcome and outcome in df.columns:
        y = df[outcome]
        strat = y.astype("string").fillna("缺失") if y.nunique() <= 5 else pd.qcut(
            pd.to_numeric(y, errors="coerce"), q=n_splits, labels=False, duplicates="drop"
        )
    else:
        strat = pd.Series(0, index=df.index)

    fold_of = pd.Series(-1, index=df.index)
    for _, grp in df.groupby(strat, observed=True):
        ids = grp.index.to_numpy(copy=True)
        rng.shuffle(ids)
        for i, idx in enumerate(ids):
            fold_of.loc[idx] = i % n_splits

    folds = []
    for k in range(n_splits):
        valid = np.where(fold_of.to_numpy() == k)[0]
        train = np.where(fold_of.to_numpy() != k)[0]
        if len(valid) and len(train):
            folds.append((train, valid))
    return folds
