"""缺口补全线的公共件（G1–G13 共用）。

为什么单独放一个模块
------------------
新补的十条训练线（SSL/VLM/扩散/GNN/联邦/分子/智能体/中医两条/分割/DDP）都要用同一套
种子、同一套指标、同一套 Bootstrap。各写一份就会出现「同一篇论文里 AUC 两种算法」的事故，
这是方法学审稿最容易被抓的点。

约定
----
* 一切指标函数只吃 numpy，不依赖 sklearn（裸环境 + .venv_pnp 都能跑）。
* torch 只在真正训练时导入，``has_torch()`` 用来给命令行一个明确的前置检查。
* 随机性全部走 ``seed_all``，同 seed 复跑两次差异应当 < 0.5 个点（各命令的验收线）。
"""
from __future__ import annotations

import json
import os
import random
import sys
import time
from typing import Callable

import numpy as np
from scipy import stats as st


# ---------------------------------------------------------------------------
# 进度回调（前端「训练日志」的唯一入口）
# ---------------------------------------------------------------------------
_HOOK: Callable[[dict], None] | None = None


def set_progress_hook(fn: Callable[[dict], None] | None) -> None:
    """注册进度回调；webapp 用它把训练日志推给前端，CLI 用 KUNAI_PROGRESS=1 打 stderr。"""
    global _HOOK
    _HOOK = fn


def progress(msg: str, **kv) -> None:
    """报告一条进度（epoch / round / 阶段）。

    不抛异常：日志失败绝不能把训练带崩。
    """
    payload = {"t": time.strftime("%H:%M:%S"), "msg": msg}
    if kv:
        payload.update(kv)
    try:
        if _HOOK is not None:
            _HOOK(payload)
        elif os.getenv("KUNAI_PROGRESS", "").strip() not in ("", "0"):
            print(json.dumps(payload, ensure_ascii=False), file=sys.stderr, flush=True)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# 环境
# ---------------------------------------------------------------------------
def has_torch() -> bool:
    import importlib.util

    return importlib.util.find_spec("torch") is not None


def has(module: str) -> bool:
    import importlib.util

    return importlib.util.find_spec(module) is not None


def require_torch(where: str) -> None:
    if not has_torch():
        raise RuntimeError(
            f"{where} 需要 torch。请按 kunai/README §4.3 装 torch（NPU 环境另装 torch_npu），"
            "或在本机用 .venv_pnp/Scripts/python.exe 运行"
        )


def seed_all(seed: int = 42) -> None:
    random.seed(seed)
    np.random.seed(seed)
    try:
        import torch

        torch.manual_seed(seed)
        torch.cuda.manual_seed_all(seed)
    except Exception:  # torch 未装或没有 CUDA
        pass


def torch_device(prefer: str = "auto"):
    """走 core.device 的统一判定，并设当前卡（昇腾多卡必须）。

    统一收口到 :mod:`kunai_std.core.nputil`：那里还负责 float64 下压、bf16 autocast、
    ``index_reduce`` 兜底，各训练线不必各写一遍。
    """
    from . import nputil

    return nputil.device(prefer)


# ---------------------------------------------------------------------------
# 指标（全部 numpy 实现，避免 sklearn 依赖）
# ---------------------------------------------------------------------------
def auroc(y, p) -> float:
    y = np.asarray(y, dtype=int)
    p = np.asarray(p, dtype=float)
    pos, neg = p[y == 1], p[y == 0]
    if pos.size == 0 or neg.size == 0:
        return float("nan")
    ranks = st.rankdata(np.concatenate([pos, neg]))
    return float((ranks[: pos.size].sum() - pos.size * (pos.size + 1) / 2) / (pos.size * neg.size))


def auprc(y, p) -> float:
    """平均精度（AP），与 sklearn.average_precision_score 同定义。"""
    y = np.asarray(y, dtype=int)
    p = np.asarray(p, dtype=float)
    order = np.argsort(-p)
    y = y[order]
    if y.sum() == 0:
        return float("nan")
    tp = np.cumsum(y)
    precision = tp / np.arange(1, len(y) + 1)
    recall = tp / y.sum()
    return float(np.sum(precision * np.diff(np.concatenate([[0.0], recall]))))


def ece(y, p, bins: int = 10) -> float:
    """期望校准误差：|acc - conf| 的分箱加权平均。"""
    y = np.asarray(y, dtype=float)
    p = np.asarray(p, dtype=float)
    edges = np.linspace(0.0, 1.0, bins + 1)
    idx = np.clip(np.digitize(p, edges[1:-1]), 0, bins - 1)
    total = 0.0
    for b in range(bins):
        m = idx == b
        if m.sum():
            total += m.mean() * abs(y[m].mean() - p[m].mean())
    return float(total)


def pcc(a, b) -> float:
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    if a.std() == 0 or b.std() == 0:
        return float("nan")
    return float(np.corrcoef(a, b)[0, 1])


def dice(a, b) -> float:
    a = np.asarray(a, dtype=bool)
    b = np.asarray(b, dtype=bool)
    denom = a.sum() + b.sum()
    return float(2 * (a & b).sum() / denom) if denom else 1.0


def bootstrap_ci(y, p, metric: Callable = auroc, n_boot: int = 200, seed: int = 42):
    """配对 Bootstrap：返回 (点估计, 2.5% 分位, 97.5% 分位)。"""
    y = np.asarray(y)
    p = np.asarray(p)
    rng = np.random.default_rng(seed)
    point = metric(y, p)
    vals = []
    n = len(y)
    for _ in range(n_boot):
        i = rng.integers(0, n, n)
        if len(np.unique(y[i])) < 2:
            continue
        vals.append(metric(y[i], p[i]))
    if not vals:
        return float(point), float("nan"), float("nan")
    return float(point), float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))


def icc(m, kind: str = "consistency") -> tuple[float, float]:
    """ICC(2,1)/(3,1)：同一受试者多次测量的一致性（跨设备可比性用它）。

    ``m`` 为 n 受试者 × k 次测量。返回 (ICC, 95%CI 下限的近似)。
    """
    m = np.asarray(m, dtype=float)
    n, k = m.shape
    if n < 3 or k < 2:
        return float("nan"), float("nan")
    grand = m.mean()
    ms_row = k * ((m.mean(axis=1) - grand) ** 2).sum() / (n - 1)
    ms_col = n * ((m.mean(axis=0) - grand) ** 2).sum() / (k - 1)
    ss_total = ((m - grand) ** 2).sum()
    ss_err = ss_total - k * ((m.mean(axis=1) - grand) ** 2).sum() - n * ((m.mean(axis=0) - grand) ** 2).sum()
    ms_err = ss_err / ((n - 1) * (k - 1))
    if kind == "absolute":
        denom = ms_row + (k - 1) * ms_err + k * (ms_col - ms_err) / n
        val = (ms_row - ms_err) / denom if denom else float("nan")
    else:  # consistency
        denom = ms_row + (k - 1) * ms_err
        val = (ms_row - ms_err) / denom if denom else float("nan")
    # 近似 CI：用 F 分布给出的区间（McGraw & Wong 1976 的一致性形式）
    if ms_err == 0:
        return float(val), float("nan")
    f_low = st.f.ppf(0.975, n - 1, (n - 1) * (k - 1))
    f_high = st.f.ppf(0.025, n - 1, (n - 1) * (k - 1))
    lo = (ms_row - f_low * ms_err) / (ms_row + (k - 1) * ms_err)
    return float(val), float(max(lo, -1.0))


# ---------------------------------------------------------------------------
# numpy 逻辑回归（GBDT/手工特征基线用，避免 sklearn 硬依赖）
# ---------------------------------------------------------------------------
def logit_fit(X, y, l2: float = 1.0, iters: int = 30, eps: float = 1e-8):
    """IRLS 拟合 L2 正则逻辑回归，返回 (coef, intercept)。"""
    X = np.asarray(X, dtype=float)
    y = np.asarray(y, dtype=float)
    n, d = X.shape
    mu, sd = X.mean(0), X.std(0)
    sd[sd == 0] = 1.0
    Z = (X - mu) / sd
    Z = np.hstack([np.ones((n, 1)), Z])
    beta = np.zeros(d + 1)
    reg = np.eye(d + 1) * l2
    reg[0, 0] = 0.0
    for _ in range(iters):
        eta = np.clip(Z @ beta, -30, 30)
        p = 1.0 / (1.0 + np.exp(-eta))
        w = np.clip(p * (1 - p), eps, None)
        grad = Z.T @ (y - p) - reg @ beta
        H = (Z * w[:, None]).T @ Z + reg
        try:
            step = np.linalg.solve(H, grad)
        except np.linalg.LinAlgError:
            break
        beta = beta + step
        if np.abs(step).max() < 1e-8:
            break
    return (beta[1:] / sd, beta[0] - (beta[1:] * mu / sd).sum())


def logit_predict(X, coef, intercept) -> np.ndarray:
    eta = np.asarray(X, dtype=float) @ np.asarray(coef) + intercept
    return 1.0 / (1.0 + np.exp(-np.clip(eta, -30, 30)))


def stratified_split(y, test_frac: float = 0.3, seed: int = 42):
    """分层切分，返回 (train_idx, test_idx)。小样本下比随机切分稳。"""
    y = np.asarray(y)
    rng = np.random.default_rng(seed)
    tr, te = [], []
    for c in np.unique(y):
        idx = np.where(y == c)[0]
        rng.shuffle(idx)
        cut = max(1, int(round(len(idx) * test_frac)))
        te.extend(idx[:cut].tolist())
        tr.extend(idx[cut:].tolist())
    return np.array(sorted(tr)), np.array(sorted(te))


def md_table(df, n: int = 12) -> str:
    from .result import _md_table

    return _md_table(df.head(n))
