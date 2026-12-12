"""出版级样式：语义配色 + rcParams 预设。

设计取向沿用上游 figures4papers 的房屋风格：细瘦的左侧/底部轴线、
去掉上右框线、图例无边框、字体统一、矢量导出保留可编辑文字。
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import matplotlib as mpl

#: 语义色板：蓝=主方法，绿=改进，红=基线/对照，中性色=背景/参照
PALETTE: dict[str, str] = {
    "blue_main": "#0F4D92",
    "blue_secondary": "#3775BA",
    "green_1": "#DDF3DE",
    "green_2": "#AADCA9",
    "green_3": "#8BCF8B",
    "red_1": "#F6CFCB",
    "red_2": "#E9A6A1",
    "red_strong": "#B64342",
    "neutral_light": "#CFCECE",
    "neutral_mid": "#767676",
    "neutral_dark": "#4D4D4D",
    "neutral_black": "#272727",
    "gold": "#FFD700",
    "teal": "#42949E",
    "violet": "#9A4D8E",
    "magenta": "#EA84DD",
}

#: 兼容旧键名（早期只暴露 neutral / highlight）
PALETTE["neutral"] = PALETTE["neutral_light"]
PALETTE["highlight"] = PALETTE["gold"]

#: 未显式指定颜色时的取色顺序
DEFAULT_COLORS: tuple[str, ...] = (
    PALETTE["blue_main"],
    PALETTE["green_3"],
    PALETTE["red_strong"],
    PALETTE["teal"],
    PALETTE["violet"],
    PALETTE["neutral_light"],
)

#: 双层语义粉彩板：``fill`` 铺底、``edge`` 描边、``accent`` 只给两处强调。
#: 数值来自 91 张顶刊/顶会配图的实测分布（彩色像素饱和度中位 0.16、明度中位 0.88），
#: 键名按**语义**而非颜色命名，跨图复用同一含义时必须取同一键。
#: 用于架构图/概念图/示意图的卡片底层；统计图的对比系列仍走 :data:`PALETTE`。
PASTEL_SEMANTIC: dict[str, str] = {
    # —— fill：底层填充，饱和度 <= 0.25、明度 >= 0.85 ——
    "paper": "#FBF8F2",  # 图底纸色（大容器）
    "data": "#F6EBD4",  # 输入数据 / 样本 / 语料
    "encoder": "#D6E4F0",  # 编码器 / 表征 / 隐空间
    "fuse": "#DCE9D5",  # 融合 / 输出 / 预测头
    "inter": "#E6CAB0",  # 中间态 / 任务头 / 缓冲
    "aux": "#C3D2E0",  # 辅助通道 / 旁路 / 监控
    "container": "#EDE8DF",  # 容器底 / 补充说明 / 失败模式
    # —— edge：描边，比 fill 深两档，统一用一个值保证线重一致 ——
    "edge": "#9C9489",
    # —— accent：强调，全图只允许这两处出现饱和色 ——
    "ours": "#A96D43",  # 本方法（暖棕）
    "base": "#9AA5AF",  # 基线 / 对照（中性冷灰）
    # —— semantic：语义专用，不得复用到数据系列 ——
    "warn": "#A8453A",  # 失败 / 告警 / 拒绝
    "ok": "#4F7A46",  # 成立 / 通过 / 接受
    # —— ink：文字墨色，不用纯黑 ——
    "ink": "#262626",
    "ink_muted": "#4A4A4A",
}

#: ``fill`` 键的推荐铺底顺序（画多块卡片时按需取，不强制用完）
PASTEL_FILLS: tuple[str, ...] = (
    PASTEL_SEMANTIC["data"],
    PASTEL_SEMANTIC["encoder"],
    PASTEL_SEMANTIC["fuse"],
    PASTEL_SEMANTIC["inter"],
    PASTEL_SEMANTIC["aux"],
    PASTEL_SEMANTIC["container"],
)

#: NMI 风格的柔和同族配色：用于「多个基线属于同一家族」的对比图，避免页面花掉
PALETTE_NMI_PASTEL: dict[str, str] = {
    "baseline_dark": "#484878",
    "baseline_mid": "#7884B4",
    "baseline_soft": "#B4C0E4",
    "ours_tiny": "#E4E4F0",
    "ours_base": "#E4CCD8",
    "ours_large": "#F0C0CC",
    "bg_lilac": "#E0E0F0",
    "bg_aqua": "#E0F0F0",
    "bg_peach": "#F0E0D0",
    "neutral_light": "#D8D8D8",
    "neutral_mid": "#A8A8A8",
    "neutral_dark": "#606060",
    "delta_up": "#2E9E44",
    "delta_down": "#E53935",
}

DEFAULT_COLORS_NMI_PASTEL: tuple[str, ...] = (
    PALETTE_NMI_PASTEL["baseline_dark"],
    PALETTE_NMI_PASTEL["baseline_mid"],
    PALETTE_NMI_PASTEL["baseline_soft"],
    PALETTE_NMI_PASTEL["ours_tiny"],
    PALETTE_NMI_PASTEL["ours_base"],
    PALETTE_NMI_PASTEL["ours_large"],
)

#: 荧光显微/渲染图版配色
PALETTE_NATURE_IMAGING: dict[str, str] = {
    "bg": "#000000",
    "context": "#B8B8B8",
    "cyan": "#22D7E6",
    "magenta": "#FF2AD4",
    "white": "#FFFFFF",
}

#: 材料/器件类示意图配色
PALETTE_NATURE_MATERIAL: dict[str, str] = {
    "aqua": "#77D7D1",
    "teal": "#33B5A5",
    "lilac": "#B9A7E8",
    "violet": "#7C6CCF",
    "callout_red": "#E53935",
    "neutral": "#D9D9D9",
}

#: 临床随访分组的固定配色（基线/6周/13周/26周/1年/2年）
PALETTE_NATURE_CLINICAL: dict[str, str] = {
    "baseline": "#272727",
    "week6": "#E28E2C",
    "week13": "#D24B40",
    "week26": "#5B8FD6",
    "year1": "#7BAA5B",
    "year2": "#C45AD6",
    "group_band": "#F2E6D9",
}

#: 基因组学类图配色
PALETTE_NATURE_GENOMICS: dict[str, str] = {
    "neutral_light": "#D8D8D8",
    "neutral_mid": "#8F8F8F",
    "wave1": "#D9544D",
    "wave2": "#5B7FCA",
    "wave3": "#B89BD9",
    "outline": "#4D4D4D",
}


def is_dark(hex_color: str, threshold: int = 128) -> bool:
    """判断颜色是否为深色（深色底色上应写白字）。

    用 ITU-R BT.601 亮度加权：``0.299R + 0.587G + 0.114B``。

    Examples:
        >>> is_dark("#B64342")   # 深红
        True
        >>> is_dark("#FFD700")   # 金黄
        False
    """
    value = hex_color.lstrip("#")
    if len(value) == 3:  # 支持 #abc 简写
        value = "".join(ch * 2 for ch in value)
    if len(value) != 6:
        raise ValueError(f"无法解析颜色 {hex_color!r}，需 #RRGGBB 或 #RGB")
    r, g, b = int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)
    return (0.299 * r + 0.587 * g + 0.114 * b) < threshold


@dataclass(frozen=True)
class FigureStyle:
    """一套成图参数的不可变描述。

    Attributes:
        font_size: 基础字号；大柱状面板用 24，紧凑图用 15~16，纸感卡片图用 7。
        axes_linewidth: 轴线宽度；大图 3，紧凑图 2，纸感卡片图 0.7。
        use_tex: 仅在装有 LaTeX 且需要数学标签时置 True。
        font_family: 无衬线字体的回退序列。
        ink: 文字与轴线墨色；``#000000`` 为旧行为，纸感图用 ``#262626``。
        tick_width: 刻度线宽；None 表示沿用 matplotlib 默认（旧行为不变）。
        tick_length: 刻度长度；None 表示沿用默认。
        math_style: ``mathtext.default``；``"regular"`` 旧行为，``"it"`` 是公式斜体分层。
        title_pad: 标题与面板的间距；None 表示沿用默认。
    """

    font_size: int = 16
    axes_linewidth: float = 2.5
    use_tex: bool = False
    font_family: tuple[str, ...] = (
        "Arial",
        "DejaVu Sans",
        "Liberation Sans",
        "sans-serif",
    )
    ink: str = "#000000"
    tick_width: float | None = None
    tick_length: float | None = None
    math_style: str = "regular"
    title_pad: float | None = None


#: 命名预设，按图的体量挑：bars（大柱状）/ compact（多面板紧凑）/ paper（纸感卡片图）
FIGURE_PRESETS: dict[str, FigureStyle] = {
    "default": FigureStyle(),
    "bars": FigureStyle(font_size=24, axes_linewidth=3.0),
    "compact": FigureStyle(font_size=15, axes_linewidth=2.0),
    # 顶刊纸感卡片图：7 pt 基准、0.7 pt 细轴、深灰墨、公式斜体
    "paper": FigureStyle(
        font_size=7,
        axes_linewidth=0.7,
        ink=PASTEL_SEMANTIC["ink"],
        tick_width=0.7,
        tick_length=2.4,
        math_style="it",
        title_pad=3.0,
    ),
}

#: 纸感图字号比例契约（相对 ``font_size``）
TYPE_SCALE: dict[str, float] = {
    "panel_title": 1.07,
    "label": 1.00,
    "footnote": 0.75,
}

#: 含上下标的公式基准下限：mathtext 的 script 按 0.7 缩放，5 pt 下限反推得 7.2 pt。
MATH_BASE_MIN_PT: float = 7.2


def apply_publication_style(
    style: FigureStyle | str | None = None,
    **overrides: object,
) -> FigureStyle:
    """把出版样式写入 matplotlib 全局 rcParams，返回实际生效的样式对象。

    Args:
        style: ``FigureStyle`` 实例，或 ``FIGURE_PRESETS`` 的预设名（如 ``"bars"``）。
        **overrides: 追加覆盖字段，例如 ``font_size=20``。

    Returns:
        实际应用到 rcParams 的 ``FigureStyle``。

    Examples:
        >>> apply_publication_style("bars")
        >>> apply_publication_style(font_size=18, axes_linewidth=2)
    """
    if style is None:
        resolved = FIGURE_PRESETS["default"]
    elif isinstance(style, str):
        key = style.strip().lower()
        if key not in FIGURE_PRESETS:
            raise KeyError(f"未知预设 {style!r}，可选：{', '.join(sorted(FIGURE_PRESETS))}")
        resolved = FIGURE_PRESETS[key]
    elif isinstance(style, FigureStyle):
        resolved = style
    else:
        raise TypeError(f"style 期望 FigureStyle 或预设名，收到 {type(style).__name__}")

    if overrides:
        resolved = replace(resolved, **overrides)

    mpl.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": list(resolved.font_family),
            "font.size": resolved.font_size,
            "axes.titlesize": resolved.font_size,
            "axes.labelsize": resolved.font_size,
            "xtick.labelsize": max(resolved.font_size - 2, 6),
            "ytick.labelsize": max(resolved.font_size - 2, 6),
            "legend.fontsize": max(resolved.font_size - 2, 6),
            "axes.linewidth": resolved.axes_linewidth,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.edgecolor": resolved.ink,
            "axes.labelcolor": resolved.ink,
            "text.color": resolved.ink,
            "xtick.color": resolved.ink,
            "ytick.color": resolved.ink,
            "axes.grid": False,
            "legend.frameon": False,
            "xtick.direction": "out",
            "ytick.direction": "out",
            "text.usetex": bool(resolved.use_tex),
            "mathtext.default": resolved.math_style,
            "figure.dpi": 150,
            "savefig.dpi": 300,
            "savefig.transparent": False,
            "pdf.fonttype": 42,  # 保持文字可编辑（TrueType 嵌入）
            "ps.fonttype": 42,
            "svg.fonttype": "none",
        }
    )
    # 刻度线宽/长度只在预设显式给出时改写，避免影响既有示例的渲染结果
    for key, value in (
        ("xtick.major.width", resolved.tick_width),
        ("ytick.major.width", resolved.tick_width),
        ("xtick.major.size", resolved.tick_length),
        ("ytick.major.size", resolved.tick_length),
        ("axes.titlepad", resolved.title_pad),
    ):
        if value is not None:
            mpl.rcParams[key] = value
    return resolved


def type_size(level: str, style: FigureStyle | str | None = None) -> float:
    """按 :data:`TYPE_SCALE` 比例取某一层级的字号（pt）。

    Args:
        level: ``"panel_title"`` / ``"label"`` / ``"footnote"``。
        style: ``FigureStyle`` 或预设名；None 取 ``"default"``。

    Examples:
        >>> type_size("panel_title", "paper")   # 7 * 1.07
        7.49
    """
    if level not in TYPE_SCALE:
        raise KeyError(f"未知字号层级 {level!r}，可选：{', '.join(TYPE_SCALE)}")
    if style is None:
        resolved = FIGURE_PRESETS["default"]
    elif isinstance(style, str):
        if style not in FIGURE_PRESETS:
            raise KeyError(f"未知预设 {style!r}，可选：{', '.join(sorted(FIGURE_PRESETS))}")
        resolved = FIGURE_PRESETS[style]
    elif isinstance(style, FigureStyle):
        resolved = style
    else:
        raise TypeError(f"style 期望 FigureStyle 或预设名，收到 {type(style).__name__}")
    return round(resolved.font_size * TYPE_SCALE[level], 2)


def mm_figsize(width_mm: float = 183.0, height_mm: float | None = None) -> tuple[float, float]:
    """按期刊栏宽给 ``figsize``（英寸），不靠后期缩放凑尺寸。

    Args:
        width_mm: 物理宽度，单栏 89、双栏 183。
        height_mm: 物理高度；None 时按 0.66 宽高比推算。

    Returns:
        ``(width_inch, height_inch)``，可直接传给 ``plt.figure``。

    Examples:
        >>> mm_figsize(183, 132)
        (7.205, 5.197)
    """
    if width_mm <= 0:
        raise ValueError(f"width_mm 必须为正数，收到 {width_mm}")
    height_mm = width_mm * 0.66 if height_mm is None else height_mm
    if height_mm <= 0:
        raise ValueError(f"height_mm 必须为正数，收到 {height_mm}")
    return (round(width_mm / 25.4, 3), round(height_mm / 25.4, 3))


def installed_fonts(candidates: tuple[str, ...] | None = None) -> dict[str, bool]:
    """检查候选中文字体族是否已安装，供 doctor 排障（无需绘图）。"""
    from matplotlib import font_manager  # noqa: PLC0415 —— 延迟导入，加快 CLI 启动

    names = candidates or ("Arial", "DejaVu Sans", "Liberation Sans", "Times New Roman")
    available = {f.name for f in font_manager.fontManager.ttflist}
    return {name: name in available for name in names}
