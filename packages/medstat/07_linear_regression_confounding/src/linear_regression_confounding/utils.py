"""共享工具：p 值/效应量格式化、表格与图形保存。"""
from __future__ import annotations

import os


def fmt_pvalue(p: float) -> str:
    """按临床报告规范格式化 p 值（3 位小数，<0.001 记为 <0.001）。"""
    if p is None or p != p:  # NaN guard
        return "NA"
    if p < 0.001:
        return "<0.001"
    return f"{p:.3f}"


def fmt_ci(lower: float, upper: float) -> str:
    """格式化置信区间，如 0.012-0.456。"""
    return f"{lower:.3f}-{upper:.3f}"


def fmt_or(or_val: float, ci_lower: float, ci_upper: float) -> str:
    """格式化 OR 及其 95% CI。"""
    return f"{or_val:.3f} ({ci_lower:.3f}-{ci_upper:.3f})"


def fmt_hr(hr_val: float, ci_lower: float, ci_upper: float) -> str:
    """格式化 HR 及其 95% CI。"""
    return f"{hr_val:.3f} ({ci_lower:.3f}-{ci_upper:.3f})"


def fmt_beta(beta: float, ci_lower: float, ci_upper: float) -> str:
    """格式化回归系数及其 95% CI。"""
    return f"{beta:.4f} ({ci_lower:.4f}-{ci_upper:.4f})"


def save_table(df, path: str) -> None:
    """将 DataFrame 保存为 CSV（自动创建父目录）。"""
    path = str(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if path.endswith(".xlsx"):
        df.to_excel(path, index=False)
    else:
        df.to_csv(path, index=False)


def save_figure(fig, path: str) -> None:
    """以 300 dpi 保存 matplotlib 图形（自动创建父目录）。"""
    path = str(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fig.savefig(path, dpi=300, bbox_inches="tight")
