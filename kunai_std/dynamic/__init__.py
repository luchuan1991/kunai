"""动态预测：患者—次面板、时间验证、滚动更新、多定义稳健性、联合建模。

对应博士后在站课题的核心方法学需求：
* 患者—次（4.5 万条透析次）样本构造与窗口特征 → :mod:`panel`
* 时间外部验证、滚动重训、动态 AUC → :mod:`landmark`
* IDH 三定义并行稳健性 → :mod:`robustness`
* 纵向指标 + 心血管事件的联合建模（两步法 + R JM 复核） → :mod:`joint`
"""
from __future__ import annotations

from .joint import joint_model
from .landmark import dynamic_eval, rolling_refit, temporal_split
from .panel import build_patient_visit, panel_summary, window_features
from .robustness import multi_definition

__all__ = [
    "build_patient_visit", "window_features", "panel_summary",
    "temporal_split", "dynamic_eval", "rolling_refit",
    "multi_definition", "joint_model",
]
