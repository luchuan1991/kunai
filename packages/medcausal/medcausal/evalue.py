"""E-value 敏感度分析模块。

对应资产库第四十五章，需求 R-13。

量化"未测量的混杂需要多强才能推翻结论"。E-value 越大，结论越稳健。

公式（VanderWeele & Ding 2017）：
    E-value = RR + sqrt(RR*(RR-1))，其中 RR 为风险比（或近似 OR/HR）。
连续结局（SMD）通过 d→OR 转换（OR = exp(|d|·π/√3)）后套用同一公式。

用法：
    from medcausal import evalue
    ev = evalue(risk_ratio=1.5)   # 旧关键字别名，仍返回 float
    ev = evalue(1.5, ci_lower=1.2)  # 返回 {"evalue", "evalue_ci"}
"""

from __future__ import annotations

import math
import warnings
from typing import Optional, Union

import numpy as np


def _rr_evalue(rr: float) -> float:
    """由 >1 的风险比计算 E-value。"""
    if rr < 1:
        rr = 1 / rr
    if rr < 1 + 1e-12:
        return 1.0
    return rr + math.sqrt(rr * (rr - 1))


def evalue(estimate=None, ci_lower=None, scale: str = "rr", *,
           risk_ratio: Optional[float] = None) -> Union[float, dict]:
    """计算 E-value 敏感度指标。（R-13，向后兼容）

    参数:
        estimate: 观测效应（RR/OR/HR，或 SMD 当 scale="smd"）。
        ci_lower: 效应 95% CI 下界（给定时额外返回 CI 的 E-value）。
        scale: "rr" | "or" | "hr" | "smd"。
        risk_ratio: 旧关键字别名（弃用），等价于 estimate 且 scale="rr"。

    返回:
        ci_lower=None 时返回 float（点估计，向后兼容）；否则返回
        {"evalue": float, "evalue_ci": float}。
    """
    if risk_ratio is not None:
        warnings.warn(
            "risk_ratio parameter is deprecated; use estimate instead.",
            FutureWarning,
            stacklevel=2,
        )
        estimate = risk_ratio
        scale = "rr"
    if estimate is None:
        raise ValueError("必须提供 estimate（或旧关键字 risk_ratio）")

    if scale == "smd":
        point = evalue_smd(float(estimate))
    elif scale in ("rr", "or", "hr"):
        point = _rr_evalue(float(estimate))
    else:
        raise ValueError(f"未知 scale：{scale}（可选 rr/or/hr/smd）")

    if ci_lower is None:
        return float(point)
    ci_val = evalue_from_ci(float(ci_lower))
    return {"evalue": float(point), "evalue_ci": float(ci_val)}


def evalue_smd(smd, n1=None, n0=None, sd=None) -> float:
    """连续结局（标准化均差 SMD）的 E-value。（R-13）

    通过 d→OR 转换 OR = exp(|d|·π/√3)（Borenstein 等 logistic 假设），
    再套用 RR 公式。n1/n0/sd 为可选样本量信息（保留接口，当前不使用）。

    参数:
        smd: 标准化均差（Cohen's d）。
        n1: 可选，处理组样本量。
        n0: 可选，对照组样本量。
        sd: 可选，结局标准差。

    返回:
        float E-value。
    """
    d = abs(float(smd))
    if d < 1e-12:
        return 1.0
    odds = math.exp(d * math.pi / math.sqrt(3.0))
    return _rr_evalue(odds)


def evalue_hr(hr, ci_lower=None) -> Union[float, dict]:
    """风险比（HR）的 E-value（HR 近似 RR 处理）。（R-13）"""
    return evalue(hr, ci_lower=ci_lower, scale="hr")


def evalue_from_ci(ci_lower: float) -> float:
    """由置信区间下界计算 E-value（更保守版本）。"""
    if ci_lower < 1:
        ci_lower = 1 / ci_lower
    if ci_lower < 1 + 1e-12:
        return 1.0
    return ci_lower + math.sqrt(ci_lower * (ci_lower - 1))


def interpret(evalue_val: float) -> str:
    """E-value 解读（中文）。"""
    if evalue_val >= 2.0:
        return "稳健：需很强的未测量混杂才能推翻结论"
    elif evalue_val >= 1.5:
        return "中等：中等强度的未测量混杂可能推翻结论"
    else:
        return "脆弱：较弱的未测量混杂即可推翻结论"


__all__ = ["evalue", "evalue_smd", "evalue_hr", "evalue_from_ci", "interpret"]
