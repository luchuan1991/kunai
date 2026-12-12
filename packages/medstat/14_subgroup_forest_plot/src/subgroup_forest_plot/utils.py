"""共享工具函数：p 值 / 置信区间 / OR 格式化、表格与图形保存。"""
from __future__ import annotations

import os


def fmt_pvalue(p: float) -> str:
    """按临床报告规范格式化 p 值（保留 3 位小数，小于 0.001 记为 <0.001）。"""
    if p is None or p != p:  # NaN guard
        return "NA"
    if p < 0.001:
        return "<0.001"
    return f"{p:.3f}"


def fmt_ci(low: float, high: float, digits: int = 3) -> str:
    """格式化置信区间，如 1.200\u20133.400。"""
    if low is None or high is None or low != low or high != high:
        return "NA"
    return f"{low:.{digits}f}\u2013{high:.{digits}f}"


def fmt_or(or_val: float, low: float, high: float, digits: int = 2) -> str:
    """格式化 OR 及其 95% 置信区间，如 1.23 (0.56\u20132.71)。"""
    if or_val is None or or_val != or_val:  # NaN guard
        return "NA"
    return f"{or_val:.{digits}f} ({fmt_ci(low, high, digits)})"


def save_table(df, path: str) -> None:
    """保存 DataFrame 到 CSV（自动创建父目录）。"""
    path = str(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    df.to_csv(path, index=False)


def save_figure(fig, path: str) -> None:
    """以 300 dpi 保存 matplotlib 图形（自动创建父目录）。"""
    path = str(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fig.savefig(path, dpi=300, bbox_inches="tight")
