"""期刊风格可视化服务（从黄老师影像组学系统集成）。

提供六套期刊风格（Radiology / Nature / npj / The Lancet / 临床报告 / JAMA）与
36 套配色的 Matplotlib 主题配置 + PNG/SVG/PDF 多格式导出。

- `presets`：六套期刊风格 + 配色 + 版式 profile（纯 Python，零重依赖）
- `theme`：Matplotlib 主题应用、中文字体、多格式导出与 SHA-256 溯源（依赖 matplotlib）

来源：黄老师影像组学系统 `visualization/`（https://clinstudy.cn 同源科研工程），
仅抽取可独立复用的 presets / theme 两层；重绘引擎 renderer 依赖其 pipeline 内部模块，未随附。

用法：

    from medtools.journal_style import style_by_id, configure_matplotlib

    style = style_by_id("nature_series")      # 取 Nature 系列风格
    plt, theme = configure_matplotlib(theme={"styleId": "nature_series"})
"""

from .presets import (
    DEFAULT_PROFILE,
    FIGURE_PALETTE_OPTIONS,
    FIGURE_STYLE_OPTIONS,
    STYLE_PALETTE_OPTIONS,
    build_style_manifest,
    palette_by_id,
    palettes_for_style,
    style_by_id,
)
from .theme import (
    colors_for_output,
    configure_matplotlib,
    load_theme,
    save_publication_figure,
    style_axes,
)

__all__ = [
    "DEFAULT_PROFILE",
    "FIGURE_PALETTE_OPTIONS",
    "FIGURE_STYLE_OPTIONS",
    "STYLE_PALETTE_OPTIONS",
    "build_style_manifest",
    "colors_for_output",
    "configure_matplotlib",
    "load_theme",
    "palette_by_id",
    "palettes_for_style",
    "save_publication_figure",
    "style_axes",
    "style_by_id",
]
