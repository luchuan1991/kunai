# journal_style — 期刊风格可视化

> 从「黄老师影像组学系统」集成的 SCI 期刊级图表风格系统：六套期刊风格 × 36 套配色，
> 提供 Matplotlib 主题 + PNG/SVG/PDF 多格式导出 + SHA-256 溯源。

## 六套风格

| 风格 | 代码 | 用途 |
|------|------|------|
| Radiology 系列 | RAD | 影像诊断 · ROC / KM / 热图 |
| Nature 系列 | NTR | 极简版式 · 多面板 / 机制图（5-7 pt 字号、89/183 mm 版心） |
| npj 系列 | NPJ | 数字医学 · AI / 模型比较（色盲安全） |
| The Lancet 系列 | LCT | 临床结局 · KM / 森林图（风险人数表） |
| 临床报告 | RPT | 大字清晰 · 汇报 / 屏幕 |
| JAMA 系列 | JMA | 医学统计 · 校准 / DCA（Arial 10 pt） |

每套风格 6 个配色，共 36 套方案。

## 快速开始

```python
from medtools.journal_style import (
    style_by_id, palettes_for_style, configure_matplotlib, style_axes,
)

# 1. 取风格
style = style_by_id("nature_series")
print(style["label"], style["guidance"])

# 2. 取配色
palette = palettes_for_style("nature_series")[0]
print(palette["label"], palette["colors"])

# 3. 应用 Matplotlib 主题
plt, theme = configure_matplotlib(theme={"styleId": "nature_series"})

import matplotlib.pyplot as plt
fig, ax = plt.subplots(figsize=(3.5, 2.8))   # 单栏 89 mm ≈ 3.5 inch
ax.plot([0, 1, 2], [0.1, 0.4, 0.9], color=theme["colors"][0], lw=1.5)
style_axes(ax, theme, grid_axis="y")
fig.savefig("figure.png", dpi=300, bbox_inches="tight")
```

## 完整 demo

运行 `python demo.py` 生成六套风格的 ROC 示意对比图，验证风格与配色。

## 来源与边界

- 来源：黄老师影像组学系统 `visualization/presets.py`、`visualization/theme.py`（纯 Python + matplotlib）。
- 规范见 `docs/期刊图表风格系统.md`、`docs/结果图规范.md`。
- 这些是期刊规范取向的可执行模板，非期刊官方排版文件，投稿前仍需按目标期刊当期作者指南核对。
- 重绘引擎 `renderer.py`（从结果 CSV/JSON 重绘 ROC/校准/DCA/KM）依赖源系统 pipeline 内部模块，未随附；需要时参考能力映射文档。
