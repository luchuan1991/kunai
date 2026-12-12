"""把「返回 matplotlib Figure」的绘图函数包成平台统一的 ``Result``。

为什么需要这一层
----------------
``plots.py`` / ``layout.py`` 里的函数是**库函数**：给定数据返回一个 Figure，
给 Python 调用者用。但网页端的任务驱动只能识别 ``Result``（它负责落盘到
``figures/``、写 ``manifest.json``、把图喂给前端）。

结果就是：桑基、瀑布、网络、聚类热图、雨云、KM 这六个命令在能力台的参数表单里
能看到、能点运行、日志也显示"完成"，但产物目录里没有图 —— 前端拿到的是空
``figures`` 列表。这不是前端 bug，是接口层级没对齐。

这一层只做三件事：调用原函数 → 收下 Figure → 存成 Result。不复制任何绘图逻辑，
原函数的参数与行为完全不变。

为什么不改原函数直接返回 Result
------------------------------
1. ``plots.py`` 的返回值被其它模块（panel 拼图、方案编排、脚本）直接当 Figure 用，
   改签名会连锁破坏；
2. 库函数保持"纯"更容易测试，落盘是应用层的事。
"""
from __future__ import annotations

import pandas as pd

from ..core.io import style
from ..core.result import Result
from .layout import panel_grid as _panel_grid
from .plots import clustered_heatmap as _heatmap
from .plots import km_with_risk_table as _km
from .plots import network as _network
from .plots import raincloud as _raincloud
from .plots import sankey as _sankey
from .plots import waterfall as _waterfall

__all__ = ["sankey_result", "waterfall_result", "network_result", "heatmap_result",
           "raincloud_result", "km_risk_result", "panel_result"]


def _wrap(fig, name: str, key: str, note: str, **meta) -> Result:
    res = Result.create(name, None, **meta)
    res.add_figure(fig, key)
    style().close(fig)
    res.add_text(note)
    res.save()
    return res


def sankey_result(
    flows: pd.DataFrame | None = None,
    title: str = "",
    alpha: float = 0.45,
    label_fontsize: int = 9,
    gap: float = 0.02,
    flows_data: pd.DataFrame | None = None,
):
    """桑基图（结果版）。``flows_data`` 只是给前端表单用的别名。

    前端上传的 CSV 会被注入到名为 ``data`` 的参数；桑基的语义参数叫 ``flows``，
    两个名字都接受，避免"上传了文件却提示缺少 flows"。
    """
    df = flows if flows is not None else flows_data
    if df is None:
        raise ValueError("请提供流量表（三列：source, target, value）")
    fig = _sankey(df, alpha=alpha, label_fontsize=label_fontsize, gap=gap, title=title)
    return _wrap(fig, "桑基图", "sankey",
                 f"流量表 {len(df)} 条边；流宽正比于数值。", n_edges=int(len(df)))


def waterfall_result(
    values: pd.DataFrame | None = None,
    top: int = 30,
    cumulative: bool = False,
    rotate: int = 90,
    ylabel: str = "",
    values_data: pd.DataFrame | None = None,
):
    """瀑布图（结果版）：按数值大小排序的竖条，可加累积曲线。"""
    df = values if values is not None else values_data
    if df is None:
        raise ValueError("请提供数值表（每行一个个体/基因）")
    fig = _waterfall(df, top=top if top and top > 0 else None,
                     cumulative=cumulative, rotate=rotate, ylabel=ylabel)
    return _wrap(fig, "瀑布图", "waterfall",
                 f"共 {len(df)} 行；按数值排序" + ("，含累积曲线" if cumulative else "") + "。",
                 n=int(len(df)))


def network_result(
    edges: pd.DataFrame | None = None,
    layout: str = "spring",
    labels: bool = True,
    title: str = "",
    edges_data: pd.DataFrame | None = None,
):
    """网络图（结果版）：两列边表（可加权重列），力导向或环形布局。"""
    df = edges if edges is not None else edges_data
    if df is None:
        raise ValueError("请提供边表（至少两列：源、目标）")
    fig = _network(df, layout=layout, labels=labels, title=title)
    return _wrap(fig, "网络图", "network", f"边表 {len(df)} 条；布局 {layout}。",
                 n_edges=int(len(df)))


def heatmap_result(
    data: pd.DataFrame | None = None,
    row_cluster: bool = True,
    col_cluster: bool = True,
    zscore: str = "row",
    cmap: str = "RdBu_r",
    annot: bool = False,
    label_fontsize: int = 8,
    max_rows: int = 60,
):
    """聚类热图（结果版）：行列层次聚类 + 树，默认按行 z-score。

    ``max_rows``：行数超过它时按行方差（信息量）取前 N 行。热图一行占 0.2 inch
    才分得清，直接画 1000 行只会得到一张 5 米高、糊成色带的图——那不是数据量大，
    是没选题。截断只影响这张图，不改动用户的表，note 里会写明原行数。
    """
    if data is None:
        raise ValueError("请提供矩阵（首列行名，其余列数值）")
    n0 = int(data.shape[0])
    trimmed = 0
    if max_rows and n0 > max_rows:
        num = data.apply(pd.to_numeric, errors="coerce")
        var = num.var(axis=1, skipna=True)
        order = var.sort_values(ascending=False).index[:max_rows]
        data = data.loc[order]
        trimmed = n0 - max_rows
    fig = _heatmap(data, row_cluster=row_cluster, col_cluster=col_cluster,
                   zscore=zscore, cmap=cmap, annot=annot, label_fontsize=label_fontsize)
    note = f"矩阵 {data.shape[0]} 行 × {data.shape[1]} 列；z-score={zscore}。"
    if trimmed:
        note += f"原 {n0} 行，按行方差取信息量最大的前 {max_rows} 行（表格未改动）。"
    return _wrap(fig, "聚类热图", "heatmap", note,
                 n_rows=int(data.shape[0]))


def raincloud_result(
    data: pd.DataFrame | None = None,
    value: str | None = None,
    group: str | None = None,
    ylabel: str | None = None,
):
    """雨云图（结果版）：半边小提琴 + 箱线 + 抖动散点。"""
    if data is None or not value or not group:
        raise ValueError("需要数据表、数值列与分组列")
    fig = _raincloud(data, value=value, group=group, ylabel=ylabel)
    return _wrap(fig, "雨云图", "raincloud",
                 f"按 {group} 分组比较 {value}；含原始散点。", n=int(len(data)))


def km_risk_result(
    data: pd.DataFrame | None = None,
    time: str | None = None,
    event: str | None = None,
    group: str | None = None,
    xlabel: str = "随访时间",
    ylabel: str = "生存概率",
    show_p: bool = True,
):
    """KM 曲线 + Number at risk 表（结果版）。"""
    if data is None or not time or not event:
        raise ValueError("需要数据表、时间列与事件列")
    fig = _km(data, time=time, event=event, group=group, xlabel=xlabel,
              ylabel=ylabel, show_p=show_p)
    return _wrap(fig, "KM 生存曲线", "km_risk",
                 f"时间列 {time}，事件列 {event}" + (f"，分组 {group}" if group else "") + "。",
                 n=int(len(data)))


def panel_result(
    panels: list[str] | str | None = None,
    ncol: int = 2,
    title: str = "",
    labels: list[str] | None = None,
):
    """多面板拼图（结果版）：把多个图片文件拼成一张 Figure。"""
    if not panels:
        raise ValueError("请提供要拼接的图片路径（逗号分隔）")
    if isinstance(panels, str):
        panels = [p.strip() for p in panels.replace("，", ",").split(",") if p.strip()]
    fig = _panel_grid(list(panels), ncol=int(ncol), labels=labels, title=title or None)
    return _wrap(fig, "多面板拼图", "panel", f"拼接 {len(panels)} 个面板，{ncol} 列。",
                 n_panels=len(panels))
