"""成图助手：面板布局、导出、柱状/趋势/热图/散点/森林图/立体球。

全部函数只依赖 matplotlib + numpy，不写死路径，可在 kunai 任意方案目录调用。
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import to_rgb
from matplotlib.figure import Figure

from .style import DEFAULT_COLORS, PALETTE, is_dark

#: finalize_figure 允许的导出格式
SUPPORTED_FORMATS: tuple[str, ...] = ("pdf", "svg", "eps", "png", "jpg", "jpeg", "tif", "tiff")

PathLike = str | Path


# --------------------------------------------------------------------------- #
# 布局与导出
# --------------------------------------------------------------------------- #
def create_subplots(
    nrows: int = 1,
    ncols: int = 1,
    figsize: tuple[float, float] | None = None,
    **kwargs: Any,
) -> tuple[Figure, np.ndarray]:
    """创建面板网格，``axes`` 统一压平成一维数组，便于循环遍历。

    Args:
        nrows: 行数。
        ncols: 列数。
        figsize: 英寸宽度与高度，出版图常用 (7, 3) 单栏 / (14, 6) 双栏。
        **kwargs: 透传给 ``plt.subplots``（如 ``sharex``、``gridspec_kw``）。

    Returns:
        ``(fig, axes)``，其中 ``axes`` 为 ``nrows * ncols`` 长度的一维数组。

    Examples:
        >>> fig, axes = create_subplots(2, 2, figsize=(12, 8))
        >>> for ax in axes:
        ...     ax.set_axis_off()
    """
    kwargs.pop("squeeze", None)
    fig, axes = plt.subplots(nrows, ncols, figsize=figsize, squeeze=False, **kwargs)
    return fig, axes.ravel()


def _split_target(out_path: PathLike, formats: Iterable[str] | None) -> tuple[Path, list[str]]:
    """把输出路径拆成「去后缀的主名 + 格式列表」。"""
    raw = Path(out_path)
    suffix = raw.suffix.lstrip(".").lower()
    stem = raw.with_suffix("") if suffix in SUPPORTED_FORMATS else raw

    if formats is None:
        picked = [suffix] if suffix in SUPPORTED_FORMATS else ["png", "pdf"]
    else:
        picked = [str(f).lstrip(".").lower() for f in formats]

    bad = [f for f in picked if f not in SUPPORTED_FORMATS]
    if bad:
        raise ValueError(f"不支持的导出格式 {bad}，可选：{', '.join(SUPPORTED_FORMATS)}")
    if not picked:
        raise ValueError("formats 不能为空")
    return stem, picked


def finalize_figure(
    fig: Figure,
    out_path: PathLike,
    formats: Iterable[str] | None = None,
    dpi: int = 300,
    pad: float | None = 2.0,
    bbox_inches: str | None = None,
    pad_inches: float = 0.1,
    close: bool = True,
    **kwargs: Any,
) -> list[Path]:
    """保存成图（可一次导出多格式），自动创建父目录。

    Args:
        fig: matplotlib Figure。
        out_path: 输出主名，可带或不带后缀；``"out/fig1"`` 与 ``"out/fig1.png"`` 等价。
        formats: 格式列表（``["png", "pdf"]``）。为 None 时沿用 ``out_path`` 的后缀，
            无后缀则默认导出 png + pdf。
        dpi: 位图分辨率，线图 300、密集柱状面板 600。
        pad: ``fig.tight_layout(pad=...)`` 的留白；传 None 跳过 tight_layout（已手工调版时用）。
        bbox_inches: 传 ``"tight"`` 时按内容裁剪，配合 ``pad_inches`` 控制边缘留白。
        pad_inches: 仅当 ``bbox_inches`` 非空时生效；默认 0.1 in = 2.54 mm，
            与 ``audit-figure`` 的 V-07（四边白边 ≥2 mm）对齐，tight 裁剪后仍留够边。
        close: 保存后是否关闭 figure，批量出图置 True 可防内存累积。
        **kwargs: 透传给 ``fig.savefig``（如 ``facecolor``、``transparent``）。

    Returns:
        实际写盘的 ``Path`` 列表。
    """
    stem, picked = _split_target(out_path, formats)
    stem.parent.mkdir(parents=True, exist_ok=True)

    if pad is not None:
        fig.tight_layout(pad=pad)

    save_kwargs: dict[str, Any] = {"dpi": dpi}
    if bbox_inches is not None:
        save_kwargs["bbox_inches"] = bbox_inches
        save_kwargs["pad_inches"] = pad_inches
    save_kwargs.update(kwargs)

    saved: list[Path] = []
    for fmt in picked:
        target = stem.with_suffix(f".{fmt}")
        fig.savefig(target, format=fmt, **save_kwargs)
        saved.append(target)

    if close:
        plt.close(fig)
    return saved


# --------------------------------------------------------------------------- #
# 面板标注与图版
# --------------------------------------------------------------------------- #
def add_panel_label(
    ax: plt.Axes,
    label: str,
    x: float | None = None,
    y: float | None = None,
    fontsize: float | None = None,
    color: str | None = None,
    fontweight: str = "bold",
    anchor: str | None = None,
    avoid_title: bool = True,
) -> Any:
    """在面板上加 a/b/c 标号（薄封装 :func:`fig4sci.layout.panel_label`）。

    默认走 ``"left-top"`` 锚点并自动避开面板标题；同一张图内锚点强制统一。
    深色图版（显微/渲染）要把标号放进去并改白字：
    ``add_panel_label(ax, "a", x=0.01, y=0.98, color="white")``——显式给 x/y 即走
    ``"custom"``，不参与锚点一致性检查。

    Args:
        ax: 目标 Axes。
        label: 标号文字。
        x, y: 自定义坐标（axes 分数），给出则视为 custom 锚点。
        fontsize: 字号；None 跟随当前样式的 ``axes.titlesize``。
        color: 墨色；None 跟随 ``text.color``。
        fontweight: 字重。
        anchor: ``"left-top"`` / ``"bottom-center"`` / ``"custom"``；None 沿用本图已登记锚点。
        avoid_title: left-top 锚点下是否自动避开 left 对齐的标题。
    """
    from .layout import panel_label  # noqa: PLC0415 —— 避免循环导入

    return panel_label(
        ax,
        label,
        anchor=anchor,
        fontsize=fontsize,
        color=color,
        fontweight=fontweight,
        x=x,
        y=y,
        avoid_title=avoid_title,
    )


def style_dark_image_ax(ax: plt.Axes, facecolor: str = "black") -> plt.Axes:
    """把 Axes 处理成显微/渲染图版：深底、无刻度、无边框。"""
    ax.set_facecolor(facecolor)
    ax.set_xticks([])
    ax.set_yticks([])
    for spine in ax.spines.values():
        spine.set_visible(False)
    return ax


# --------------------------------------------------------------------------- #
# 图表助手
# --------------------------------------------------------------------------- #
def _as_1d(values: Any, name: str) -> np.ndarray:
    """转成一维 float 数组，并拒绝标量/空输入。"""
    arr = np.asarray(values, dtype=float).ravel()
    if arr.size == 0:
        raise ValueError(f"{name} 不能为空")
    if not np.all(np.isfinite(arr)):
        # NaN/inf 会让柱状图与误差线静默错位，先暴露出来
        raise ValueError(f"{name} 含 NaN/inf，请先清洗数据")
    return arr


def make_grouped_bar(
    ax: plt.Axes,
    categories: Sequence[str],
    series: Sequence[Sequence[float]],
    labels: Sequence[str] | None = None,
    ylabel: str = "Value",
    colors: Sequence[str] | None = None,
    annotate: bool = False,
    annotate_fmt: str = "{:.2f}",
    bar_width: float = 0.8,
    legend: bool = True,
    series_spread: Sequence[Sequence[float]] | None = None,
    error_kw: dict[str, Any] | None = None,
    fontsize: float | None = None,
) -> list[Any]:
    """绘制分组柱状图。

    Args:
        ax: 目标 Axes。
        categories: x 轴分类标签。
        series: 每组一个序列，形状 ``(n_groups, n_categories)``。
        labels: 图例文本，长度与 ``series`` 一致。
        ylabel: y 轴标题。
        colors: 取色序列，缺省用 ``DEFAULT_COLORS``；同族方法对比可用
            ``DEFAULT_COLORS_NMI_PASTEL``。
        annotate: 是否在柱顶标注数值。
        annotate_fmt: 标注数字格式。
        bar_width: 组内柱子的总占宽。
        legend: 是否画图例（多组时）。
        series_spread: 每组一个误差数组（与 ``series`` 同形），画成误差线。
        error_kw: 透传给 ``ax.bar`` 的误差线样式，如
            ``{"elinewidth": 2, "capthick": 2, "capsize": 10}``。

    Returns:
        每组一个 ``BarContainer`` 组成的列表（便于逐个 ``annotate_bars``）。

    Examples:
        >>> bars = make_grouped_bar(ax, ["A", "B", "C"], [[1, 2, 3], [2, 1, 2]], ["X", "Y"])
        >>> len(bars)
        2
    """
    cats = list(categories)
    if not cats:
        raise ValueError("categories 不能为空")

    groups = [_as_1d(s, f"series[{i}]") for i, s in enumerate(series)]
    if not groups:
        raise ValueError("series 不能为空")
    for i, arr in enumerate(groups):
        if arr.size != len(cats):
            raise ValueError(f"series[{i}] 长度 {arr.size} 与 categories 长度 {len(cats)} 不一致")

    spreads: list[np.ndarray] | None = None
    if series_spread is not None:
        spreads = [_as_1d(s, f"series_spread[{i}]") for i, s in enumerate(series_spread)]
        if len(spreads) != len(groups):
            raise ValueError(
                f"series_spread 有 {len(spreads)} 组，与 series 的 {len(groups)} 组不一致"
            )
        for i, arr in enumerate(spreads):
            if arr.size != len(cats):
                raise ValueError(f"series_spread[{i}] 长度 {arr.size} 与 categories 长度不一致")

    n_cat, n_grp = len(cats), len(groups)
    palette = list(colors) if colors else list(DEFAULT_COLORS)
    x = np.arange(n_cat)
    width = bar_width / n_grp
    names = list(labels) if labels else [f"series {i + 1}" for i in range(n_grp)]
    err_style = {"elinewidth": 2, "capthick": 2, "capsize": 10}
    if error_kw:
        err_style.update(error_kw)

    containers = []
    for i, arr in enumerate(groups):
        offset = (i - (n_grp - 1) / 2) * width
        container = ax.bar(
            x + offset,
            arr,
            width,
            yerr=None if spreads is None else spreads[i],
            error_kw=err_style if spreads is not None else None,
            label=names[i] if i < len(names) else f"series {i + 1}",
            color=palette[i % len(palette)],
            edgecolor="none",
        )
        containers.append(container)

    ax.set_xticks(x)
    ax.set_xticklabels(cats, fontsize=fontsize)
    ax.set_ylabel(ylabel, fontsize=fontsize)
    if fontsize is not None:
        ax.tick_params(axis="y", labelsize=fontsize)
    if legend and len(containers) > 1:
        ax.legend(fontsize=fontsize)
    if annotate:
        annotate_bars(ax, containers, fmt=annotate_fmt,
                      fontsize=fontsize if fontsize is not None else 10)
    return containers


def annotate_bars(
    ax: plt.Axes,
    bars: Any,
    fmt: str = "{:.2f}",
    fontsize: int = 10,
    padding: int = 3,
) -> None:
    """在柱顶逐根标注数值。

    ``bars`` 可以是单个 ``BarContainer``，也可以是 ``make_grouped_bar`` 返回的列表。
    """
    containers = bars if isinstance(bars, (list, tuple)) else [bars]
    for container in containers:
        for rect in container:
            height = rect.get_height()
            ax.annotate(
                fmt.format(height),
                xy=(rect.get_x() + rect.get_width() / 2, height),
                xytext=(0, padding),
                textcoords="offset points",
                ha="center",
                va="bottom",
                fontsize=fontsize,
            )


def make_trend(
    ax: plt.Axes,
    x: Sequence[float],
    y_series: Sequence[Any],
    labels: Sequence[str] | None = None,
    colors: Sequence[str] | None = None,
    ylabel: str | None = None,
    xlabel: str | None = None,
    show_shadow: bool = True,
    shadow_alpha: float = 0.15,
    marker: str | None = None,
    markersize: float = 8,
    linewidth: float | None = 2.5,
) -> None:
    """绘制折线（可选不确定性阴影带）。

    ``y_series`` 的每个元素支持三种形态：

    * 一维序列：纯折线；
    * ``(R, N)`` 数组（R 条重复运行）：按行求均值与标准差后画阴影带；
    * ``(N, 2)`` 数组：第 0 列均值、第 1 列标准差。

    判定顺序：列数等于 ``x`` 长度 → 视为重复运行矩阵；否则若行数等于 ``x`` 长度且 2 列 →
    视为 mean/std。形状歧义时按前者解释。

    Examples:
        >>> make_trend(ax, epochs, [acc_a, acc_b], ["Model A", "Model B"], ylabel="Accuracy")
    """
    xv = _as_1d(x, "x")
    palette = list(colors) if colors else list(DEFAULT_COLORS)

    for i, series in enumerate(y_series):
        arr = np.asarray(series, dtype=float)
        color = palette[i % len(palette)]
        label = labels[i] if labels and i < len(labels) else None
        plot_kwargs: dict[str, Any] = {"color": color, "label": label}
        if marker:
            plot_kwargs["marker"] = marker
            plot_kwargs["markersize"] = markersize
        if linewidth is not None:
            plot_kwargs["linewidth"] = linewidth

        if arr.ndim == 2 and arr.shape[1] == xv.size:
            mean = _as_1d(arr.mean(axis=0), f"y_series[{i}].mean")
            std = _as_1d(arr.std(axis=0), f"y_series[{i}].std")
        elif arr.ndim == 2 and arr.shape[0] == xv.size and arr.shape[1] == 2:
            mean = _as_1d(arr[:, 0], f"y_series[{i}].mean")
            std = _as_1d(np.abs(arr[:, 1]), f"y_series[{i}].std")
        elif arr.ndim == 2:
            raise ValueError(
                f"y_series[{i}] 形状 {arr.shape} 无法对齐 x 长度 {xv.size}；"
                "需为 (N,) / (R, x 长度) / (x 长度, 2)"
            )
        else:
            mean = _as_1d(arr, f"y_series[{i}]")
            std = None

        if std is not None and show_shadow:
            ax.fill_between(
                xv, mean - std, mean + std, color=color, alpha=shadow_alpha, linewidth=0
            )
        ax.plot(xv, mean, **plot_kwargs)

    if ylabel:
        ax.set_ylabel(ylabel)
    if xlabel:
        ax.set_xlabel(xlabel)
    if labels:
        ax.legend()


def make_heatmap(
    ax: plt.Axes,
    matrix: Any,
    x_labels: Sequence[str] | None = None,
    y_labels: Sequence[str] | None = None,
    cmap: str = "magma",
    cbar_label: str | None = None,
    annotate: bool = False,
    fmt: str = "{:.2f}",
    fontsize: float = 12,
    vmin: float | None = None,
    vmax: float | None = None,
) -> Any:
    """绘制二维热图，可选色条与单元格数值。

    标注文字颜色按单元格颜色的亮度自动取黑/白，避免深底黑字看不清。

    Returns:
        ``AxesImage``，便于外层继续添加色条或调整。
    """
    data = np.asarray(matrix, dtype=float)
    if data.ndim != 2:
        raise ValueError(f"matrix 需为二维，收到 {data.ndim} 维")

    image = ax.imshow(
        data,
        cmap=cmap,
        aspect="auto",
        vmin=vmin,
        vmax=vmax,
        interpolation="nearest",
    )

    if x_labels is not None:
        ax.set_xticks(np.arange(len(x_labels)))
        ax.set_xticklabels(list(x_labels), rotation=30, ha="right", rotation_mode="anchor")
    if y_labels is not None:
        ax.set_yticks(np.arange(len(y_labels)))
        ax.set_yticklabels(list(y_labels))

    if cbar_label:
        cbar = ax.figure.colorbar(image, ax=ax, fraction=0.046, pad=0.04)
        cbar.set_label(cbar_label)

    if annotate:
        cmap_obj = plt.get_cmap(cmap)
        lo, hi = image.get_clim()
        span = (hi - lo) or 1.0
        for (row, col), value in np.ndenumerate(data):
            r, g, b, _ = cmap_obj((value - lo) / span)
            hex_color = f"#{int(r * 255):02X}{int(g * 255):02X}{int(b * 255):02X}"
            ax.text(
                col,
                row,
                fmt.format(value),
                ha="center",
                va="center",
                color="white" if is_dark(hex_color) else "black",
                fontsize=fontsize,
            )
    return image


def make_scatter(
    ax: plt.Axes,
    x: Sequence[float],
    y: Sequence[float],
    label: str | None = None,
    color: str | None = None,
    size: float = 50,
    alpha: float = 0.7,
    edgecolor: str = "none",
) -> Any:
    """单序列散点图。"""
    xv = _as_1d(x, "x")
    yv = _as_1d(y, "y")
    if xv.size != yv.size:
        raise ValueError(f"x 长度 {xv.size} 与 y 长度 {yv.size} 不一致")

    scatter = ax.scatter(
        xv,
        yv,
        s=size,
        alpha=alpha,
        label=label,
        color=color or PALETTE["blue_main"],
        edgecolors=edgecolor,
    )
    if label:
        ax.legend()
    return scatter


def make_forest_plot(
    ax: plt.Axes,
    labels: Sequence[str],
    estimates: Sequence[float],
    ci_low: Sequence[float],
    ci_high: Sequence[float],
    colors: Sequence[str] | None = None,
    ref: float | None = 0.0,
    xlabel: str | None = None,
    xlim: tuple[float, float] | None = None,
    marker: str = "o",
    markersize: float = 5,
    linewidth: float = 1.5,
    log_scale: bool = False,
) -> None:
    """森林图（临床/统计学面板最常用）。

    标签自上而下排列，与传入顺序一致；每条为「点估计 + 水平置信区间 + 参考线」。

    Args:
        ax: 目标 Axes。
        labels: 每个条目的标签（如各亚组名）。
        estimates: 点估计（HR / OR / β）。
        ci_low: 置信区间下界。
        ci_high: 置信区间上界。
        colors: 每个条目的颜色，缺省统一深红。
        ref: 参考线位置（HR 通常 1.0，β 通常 0.0）；None 不画。
        xlabel: x 轴标题。
        xlim: x 轴范围。
        marker: 点标记。
        markersize: 点大小。
        linewidth: 区间线宽。
        log_scale: HR/OR 类比值置 True（对数轴，参考线应给 1.0）。

    Examples:
        >>> make_forest_plot(ax, ["Age >= 65", "Male", "CKD 3-4"],
        ...                  [1.82, 1.15, 2.40], [1.21, 0.86, 1.55], [2.74, 1.54, 3.72],
        ...                  ref=1.0, xlabel="Hazard ratio (95% CI)", log_scale=True)
    """
    names = list(labels)
    est = _as_1d(estimates, "estimates")
    low = _as_1d(ci_low, "ci_low")
    high = _as_1d(ci_high, "ci_high")
    if not (len(names) == est.size == low.size == high.size):
        raise ValueError(
            f"长度不一致：labels={len(names)} estimates={est.size} "
            f"ci_low={low.size} ci_high={high.size}"
        )
    if np.any(high < low):
        raise ValueError("存在 ci_high < ci_low 的条目，检查上下界是否传反")
    if log_scale and np.any(np.concatenate([est, low, high]) <= 0):
        raise ValueError("对数轴上估计值与置信界必须 > 0")

    palette = list(colors) if colors else [PALETTE["red_strong"]] * len(names)
    positions = np.arange(len(names))[::-1]

    for position, point, lower, upper, color in zip(
        positions, est, low, high, palette, strict=True
    ):
        ax.plot(
            [lower, upper],
            [position, position],
            color=color,
            linewidth=linewidth,
            solid_capstyle="butt",
        )
        ax.plot(
            point, position, marker=marker, markersize=markersize, color=color, linestyle="none"
        )

    if ref is not None:
        ax.axvline(ref, color=PALETTE["neutral_mid"], linestyle="--", linewidth=1.2, alpha=0.8)

    ax.set_yticks(positions)
    ax.set_yticklabels(names)
    ax.set_ylim(-0.6, len(names) - 0.4)
    if xlabel:
        ax.set_xlabel(xlabel)
    if xlim is not None:
        ax.set_xlim(xlim)
    if log_scale:
        ax.set_xscale("log")
    ax.spines["right"].set_visible(False)
    ax.spines["top"].set_visible(False)


def make_sphere_illustration(
    ax: plt.Axes,
    light_dir: tuple[float, float, float] = (-0.5, 0.5, 0.8),
    resolution: int = 128,
    alpha: float = 0.6,
    color: str = PALETTE["blue_main"],
) -> None:
    """用带兰伯特明暗的二维圆盘模拟三维球体，用于概念示意图。

    Args:
        ax: 目标 Axes（会被设为等比例并关闭坐标轴）。
        light_dir: 光源方向向量，决定高光位置。
        resolution: 贴图边长（像素），280 左右适合大图。
        alpha: 不透明度。
        color: 球体基色。
    """
    n = int(resolution)
    if n < 8:
        raise ValueError("resolution 至少为 8")

    lin = np.linspace(-1.0, 1.0, n)
    xx, yy = np.meshgrid(lin, lin)
    rr2 = xx**2 + yy**2
    inside = rr2 <= 1.0
    zz = np.sqrt(np.clip(1.0 - rr2, 0.0, None))

    light = np.asarray(light_dir, dtype=float)
    norm = np.linalg.norm(light)
    if norm == 0:
        raise ValueError("light_dir 不能为零向量")
    light = light / norm

    lambert = np.clip(xx * light[0] + yy * light[1] + zz * light[2], 0.0, 1.0)
    shade = 0.25 + 0.75 * lambert  # 0.25 环境光，避免背光面全黑

    base = np.asarray(to_rgb(color), dtype=float)
    rgba = np.zeros((n, n, 4), dtype=float)
    rgba[..., :3] = base[None, None, :] * shade[..., None]
    rgba[..., 3] = np.where(inside, alpha, 0.0)

    ax.imshow(rgba, extent=(-1.0, 1.0, -1.0, 1.0), origin="lower", zorder=0)
    ax.set_aspect("equal")
    ax.set_axis_off()


def flatten_rgb(path: str | Path, background: str = "white") -> Path:
    """把导出位图的 alpha 通道压平成 RGB，多数期刊不接受透明背景的 PNG/TIFF。

    实现上先把源文件读进内存再解码：Windows 下 PIL 对磁盘文件的懒加载句柄不会及时释放，
    直接覆盖同一路径会抛 ``OSError(EINVAL)`` / ``PermissionError``。

    Args:
        path: ``finalize_figure`` 写出的 PNG 或 TIFF 路径（原地覆盖）。
        background: 压平用的底色，默认白色。

    Returns:
        覆盖后的同一路径。
    """
    import io

    from PIL import Image

    target = Path(path)
    is_tiff = target.suffix.lower() in {".tif", ".tiff"}
    with Image.open(io.BytesIO(target.read_bytes())) as img:
        dpi = img.info.get("dpi", (300, 300))
        if img.mode in ("RGBA", "LA", "P"):
            rgba = img.convert("RGBA")
            canvas = Image.new("RGB", rgba.size, background)
            canvas.paste(rgba, mask=rgba.split()[-1])
        else:
            canvas = img.convert("RGB")
    if is_tiff:
        canvas.save(target, format="TIFF", dpi=dpi, compression="tiff_lzw")
    else:
        canvas.save(target, format="PNG", dpi=dpi)
    return target


def make_proportion_bar(
    ax: plt.Axes,
    labels: Sequence[str],
    matrix: Any,
    series_names: Sequence[str],
    colors: Sequence[str] | None = None,
    ylabel: str = "Proportion (%)",
    annotate: bool = False,
    annotate_min: float = 5.0,
    annotate_fmt: str = "{:.0f}",
    bar_width: float = 0.72,
    legend: bool = True,
    legend_loc: str = "upper center",
    legend_bbox: tuple[float, float] = (0.5, 1.16),
    fontsize: float = 11,
) -> Any:
    """绘制 100% 堆叠柱状图，用于「构成比例随分组/时间怎么变」。

    比并排的多个小饼图更好读：同一构成项在所有分组里落在同一条带上，趋势是连续可见的，
    而小多组饼图需要读者在不同半径、不同角度之间做心算。

    Args:
        ax: 目标 Axes。
        labels: 分组标签（时间点、状态等）。
        matrix: ``(n_series, n_groups)``，行是构成项、列是各个分组。
        series_names: 构成项名称，长度 = 行数。
        colors: 构成项配色；None 用 ``DEFAULT_COLORS``。
        ylabel: y 轴标题。
        annotate: 是否在段内标百分比。
        annotate_min: 段占比小于该值时不再标注，避免挤成一团。
        annotate_fmt: 百分比格式（占位符不含 % 号）。
        bar_width: 柱宽（0–1）。
        legend: 是否画图例。
        legend_loc: 图例锚点位置。
        legend_bbox: 图例锚点坐标（Axes 坐标）。
        fontsize: 轴标签与刻度字号。

    Returns:
        ``BarContainer`` 列表，自下而上对应各构成项。
    """
    data = np.asarray(matrix, dtype=float)
    if data.ndim != 2:
        raise ValueError(f"matrix 需为二维 (构成项×分组)，收到 {data.ndim} 维")
    if data.shape[1] != len(labels):
        raise ValueError(f"matrix 有 {data.shape[1]} 列，labels 有 {len(labels)} 项，必须一致")
    if data.shape[0] != len(series_names):
        raise ValueError(f"matrix 有 {data.shape[0]} 行，series_names 有 {len(series_names)} 项")
    if not np.all(np.isfinite(data)):
        raise ValueError("matrix 含 NaN/inf，请先清洗数据")
    if np.any(data < 0):
        raise ValueError("100% 堆叠不接受负值，请把负值归零或改用双向堆叠")
    totals = data.sum(axis=0)
    if np.any(totals <= 0):
        raise ValueError("存在合计为 0 的分组，无法换算成百分比")

    pct = data / totals * 100.0
    palette = list(colors) if colors is not None else list(DEFAULT_COLORS)
    if len(palette) < data.shape[0]:
        raise ValueError(f"colors 只有 {len(palette)} 项，少于构成项数 {data.shape[0]}")

    x = np.arange(len(labels))
    bottom = np.zeros(len(labels))
    bars = []
    for k in range(data.shape[0]):
        bars.append(ax.bar(x, pct[k], bar_width, bottom=bottom,
                           color=palette[k], edgecolor="white", linewidth=0.8,
                           label=str(series_names[k])))
        if annotate:
            for xi, (value, base) in enumerate(zip(pct[k], bottom, strict=True)):
                if value >= annotate_min:
                    ax.text(xi, base + value / 2, annotate_fmt.format(value),
                            ha="center", va="center", fontsize=fontsize - 1, color="white")
        bottom += pct[k]

    ax.set_xticks(x)
    ax.set_xticklabels(list(labels), fontsize=fontsize)
    ax.set_ylim(0, 100)
    ax.set_ylabel(ylabel, fontsize=fontsize)
    ax.tick_params(axis="y", labelsize=fontsize - 1)
    ax.set_xlim(-0.6, len(labels) - 0.4)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    if legend:
        ax.legend(loc=legend_loc, bbox_to_anchor=legend_bbox, ncol=min(4, data.shape[0]),
                  frameon=False, fontsize=fontsize - 1, handlelength=1.1, columnspacing=1.6)
    return bars


def make_rank_bar(
    ax: plt.Axes,
    labels: Sequence[str],
    values: Any,
    colors: Sequence[str] | str | None = None,
    sort: bool = True,
    fmt: str = "{:.0f}",
    xlabel: str = "",
    annotate: bool = True,
    bar_height: float = 0.68,
    fontsize: float = 10,
    highlight: Sequence[int] | None = None,
    highlight_color: str | None = None,
) -> Any:
    """排序条形图（横向）—— 饼图的常规替代：长度是唯一编码通道，类别间可直接比长短。

    Args:
        ax: 目标 Axes。
        labels: 类别名。
        values: 数值，非负。
        colors: 单色或逐条颜色；None 用 ``PALETTE["blue_main"]``。
        sort: 是否按数值降序重排。
        fmt: 条端数值格式。
        xlabel: x 轴标题。
        annotate: 是否在条端标数值。
        bar_height: 条形高度（0–1）。
        fontsize: 刻度与数值字号。
        highlight: 需要强调的条形下标（排序后的位置），配合 ``highlight_color``。
        highlight_color: 强调色。

    Returns:
        ``BarContainer``。
    """
    vals = np.asarray(values, dtype=float).ravel()
    names = [str(item) for item in labels]
    if vals.size != len(names):
        raise ValueError(f"labels 有 {len(names)} 项，values 有 {vals.size} 项，必须一致")
    if not np.all(np.isfinite(vals)) or np.any(vals < 0):
        raise ValueError("values 需为有限非负数")

    order = np.argsort(vals, kind="stable") if sort else np.arange(vals.size)
    if sort:
        order = order[::-1]                    # 从大到小，最上面那根是最大值
    names = [names[i] for i in order]
    vals = vals[order]

    if isinstance(colors, str) or colors is None:
        bar_colors = [colors or PALETTE["blue_main"]] * vals.size
    else:
        picked = [str(c) for c in colors]
        if len(picked) < vals.size:
            raise ValueError(f"colors 只有 {len(picked)} 项，少于类别数 {vals.size}")
        bar_colors = [picked[i] for i in order]
    if highlight and highlight_color:
        for idx in highlight:
            if 0 <= idx < vals.size:
                bar_colors[idx] = highlight_color

    y = np.arange(vals.size)
    bars = ax.barh(y, vals, bar_height, color=bar_colors, edgecolor="none")
    ax.set_yticks(y)
    ax.set_yticklabels(names, fontsize=fontsize)
    ax.tick_params(axis="y", length=0)        # 左侧轴线已隐藏，刻度线留着像破折号
    ax.invert_yaxis()                          # 最大值排在最上
    ax.set_xlabel(xlabel, fontsize=fontsize)
    ax.tick_params(axis="x", labelsize=fontsize - 1)
    ax.set_xlim(0, vals.max() * 1.18)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    if annotate:
        for rect, value in zip(bars, vals, strict=True):
            ax.text(rect.get_width() + vals.max() * 0.02, rect.get_y() + rect.get_height() / 2,
                    fmt.format(value), va="center", ha="left", fontsize=fontsize - 1)
    return bars
