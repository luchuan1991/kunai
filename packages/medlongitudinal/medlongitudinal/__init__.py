"""medlongitudinal 纵向时序医学分析包。

覆盖「同一患者多个时间点数据如何变、变化多快、如何预测结局」的 5 大方法：
① delta-radiomics、② 轨迹特征提取、③ 混合效应模型 + GEE、④ 时变生存 +
固定时点预测 + 联合模型、⑤ 多期时序深度学习（可选 torch）。

依赖边界：``import medlongitudinal`` **不触发** statsmodels/lifelines/torch/matplotlib/pandas
任何 import（核心依赖仅 numpy），重依赖一律在函数体内局部 import。

主要公开 API（按需求）：
    - R1：``delta`` / ``pairwise_delta``
    - R2：``extract_trajectory_features``
    - R3：``linear_mixed_model``
    - R4：``gee``
    - R5：``time_varying_cox``
    - R6：``fixed_timepoint_predict``
    - R7：``two_stage_joint_model``
    - R8：``nonlinear_mixed_model``
    - R9：``build_temporal_model`` / ``train_temporal_model`` / ``predict_temporal``
    - R10：``plot_trajectories`` / ``plot_mean_trend`` / ``plot_delta_distribution``
    - R11：``joint_model_shared``
    - R12：``build_multitask_model``
"""

from __future__ import annotations

from medlongitudinal.delta import delta, pairwise_delta
from medlongitudinal.trajectory import extract_trajectory_features
from medlongitudinal.mixed_effects import linear_mixed_model, nonlinear_mixed_model
from medlongitudinal.gee import gee
from medlongitudinal.survival import fixed_timepoint_predict, time_varying_cox
from medlongitudinal.joint_model import joint_model_shared, two_stage_joint_model
from medlongitudinal.deep_temporal import (
    build_multitask_model,
    build_temporal_model,
    predict_temporal,
    train_temporal_model,
)
from medlongitudinal.visualization import (
    plot_delta_distribution,
    plot_mean_trend,
    plot_trajectories,
)

__version__ = "0.1.0"

__all__ = [
    # R1
    "delta",
    "pairwise_delta",
    # R2
    "extract_trajectory_features",
    # R3 / R8
    "linear_mixed_model",
    "nonlinear_mixed_model",
    # R4
    "gee",
    # R5 / R6
    "time_varying_cox",
    "fixed_timepoint_predict",
    # R7 / R11
    "two_stage_joint_model",
    "joint_model_shared",
    # R9 / R12
    "build_temporal_model",
    "build_multitask_model",
    "train_temporal_model",
    "predict_temporal",
    # R10
    "plot_trajectories",
    "plot_mean_trend",
    "plot_delta_distribution",
]
