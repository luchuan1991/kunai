"""轨迹可视化模块（对应需求 R10）。

三个函数均返回 matplotlib Axes、不调用 ``plt.show()``；matplotlib 局部 import，
缺失时仅本模块报错、不影响核心统计模块。
"""

from __future__ import annotations

from typing import Optional

import numpy as np

from medlongitudinal._utils import _get_pandas, _lazy, validate_long

__all__ = ["plot_trajectories", "plot_mean_trend", "plot_delta_distribution"]


def _get_plt():
    """局部 import matplotlib.pyplot（缺失抛友好错误）。"""
    return _lazy("matplotlib.pyplot", "matplotlib", extra="viz")


def plot_trajectories(data, subject_id: str = "subject_id", time: str = "time",
                      value: str = "value", group=None, ax=None, **kw):
    """个体轨迹图（group 分组着色）。返回 Axes，不 plt.show()。

    参数:
        data: 长格式 DataFrame。
        subject_id: 患者 ID 列名。
        time: 时点列名。
        value: 指标值列名。
        group: 分组列名（可选，按组着色）。
        ax: 可选已有 Axes。

    返回:
        matplotlib.axes.Axes。
    """
    plt = _get_plt()
    df = validate_long(data, subject_id, time, value)
    if ax is None:
        _, ax = plt.subplots()

    palette = ["#1f77b4", "#d62728", "#2ca02c", "#9467bd"]
    if group is not None:
        if group not in df.columns:
            raise ValueError(f"缺少分组列：{group}")
        for g_val in sorted(df[group].unique()):
            color = palette[int(g_val) % len(palette)]
            sub = df[df[group] == g_val]
            first = True
            for _, grp in sub.groupby(subject_id, sort=False):
                label = f"{group}={g_val}" if first else None
                ax.plot(grp[time], grp[value], color=color, label=label, **kw)
                first = False
        ax.legend()
    else:
        for _, grp in df.groupby(subject_id, sort=False):
            ax.plot(grp[time], grp[value], **kw)

    ax.set_xlabel(time)
    ax.set_ylabel(value)
    return ax


def plot_mean_trend(data, group, time: str = "time", value: str = "value",
                    ci: bool = True, ax=None):
    """分组均值趋势线（ci=True 加 ±1.96·SEM 置信带）。返回 Axes。

    参数:
        data: 长格式 DataFrame。
        group: 分组列名。
        time: 时点列名。
        value: 指标值列名。
        ci: 是否绘制置信带。
        ax: 可选已有 Axes。

    返回:
        matplotlib.axes.Axes。
    """
    plt = _get_plt()
    pd = _get_pandas()
    if not isinstance(data, pd.DataFrame):
        raise ValueError("data 必须是 pandas.DataFrame")
    for col in (group, time, value):
        if col not in data.columns:
            raise ValueError(f"缺少列：{col}")
    if ax is None:
        _, ax = plt.subplots()

    for g_val in sorted(data[group].unique()):
        sub = data[data[group] == g_val]
        agg = sub.groupby(time)[value].agg(["mean", "sem"])
        ax.plot(agg.index, agg["mean"], marker="o", label=f"{group}={g_val}")
        if ci:
            ax.fill_between(
                agg.index,
                agg["mean"] - 1.96 * agg["sem"],
                agg["mean"] + 1.96 * agg["sem"],
                alpha=0.2,
            )
    ax.set_xlabel(time)
    ax.set_ylabel(value)
    ax.legend()
    return ax


def plot_delta_distribution(data, subject_id: str = "subject_id", time: str = "time",
                            value: str = "value", ax=None, **kw):
    """delta 分布直方图（复用 delta(kind="both") 结果列）。返回 Axes。

    参数:
        data: 长格式 DataFrame。
        subject_id: 患者 ID 列名。
        time: 时点列名。
        value: 指标值列名。
        ax: 可选已有 Axes。

    返回:
        matplotlib.axes.Axes。
    """
    plt = _get_plt()
    from medlongitudinal.delta import delta

    d = delta(data, subject_id=subject_id, time=time, value=value, kind="both")
    if ax is None:
        _, ax = plt.subplots()
    ax.hist(d["delta"].to_numpy(dtype=float), **kw)
    ax.set_xlabel("delta")
    ax.set_ylabel("count")
    return ax
