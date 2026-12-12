# -*- coding: utf-8 -*-
"""journal_style demo —— 六套期刊风格 ROC 示意对比图。

运行：python demo.py
产出：demo_styles.png（六套风格并排）
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("MPLBACKEND", "Agg")

# 允许从任意目录直接运行：把 packages/ 加入 sys.path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import matplotlib.pyplot as plt

from medtools.journal_style import style_by_id, configure_matplotlib, style_axes

STYLE_IDS = [
    "radiology_series", "nature_series", "npj_series",
    "lancet_series", "clinical_report", "jama_series",
]


def demo_roc(ax, color):
    import numpy as np

    tpr = [0, 0.32, 0.55, 0.74, 0.86, 0.93, 1.0]
    fpr = [0, 0.05, 0.12, 0.24, 0.41, 0.65, 1.0]
    ax.plot(fpr, tpr, color=color, lw=1.8, label="Model (AUC=0.84)")
    ax.plot([0, 1], [0, 1], color="#9EA6A3", lw=0.9, ls="--", label="Chance")
    ax.set_xlabel("1 - Specificity")
    ax.set_ylabel("Sensitivity")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.legend(fontsize=6.5, frameon=False, loc="lower right")


def main():
    fig, axes = plt.subplots(2, 3, figsize=(10.5, 7))
    for ax, sid in zip(axes.flat, STYLE_IDS):
        style = style_by_id(sid)
        _, theme = configure_matplotlib(theme={"styleId": sid})
        demo_roc(ax, theme["colors"][0])
        style_axes(ax, theme)
        ax.set_title(f"{style['code']} · {style['tone']}", fontsize=10)
    fig.tight_layout()
    out = Path(__file__).parent / "demo_styles.png"
    fig.savefig(str(out), dpi=300, bbox_inches="tight")
    print("已生成", out)


if __name__ == "__main__":
    main()
