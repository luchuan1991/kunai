# API Reference — fig4sci

## Contents

- [Constants](#constants)
- [MANDATORY font + SVG rules (always first, no exceptions)](#mandatory-font-svg-rules-always-first-no-exceptions)
- [apply_publication_style()](#apply_publication_style)
- [is_dark(hex_color, threshold=128)](#is_darkhex_color-threshold128)
- [add_panel_label(ax, label, ...)](#add_panel_labelax-label)
- [style_dark_image_ax(ax, ...)](#style_dark_image_axax)
- [create_subplots(nrows, ncols, ...)](#create_subplotsnrows-ncols-)
- [make_grouped_bar(ax, categories, series, labels, ...)](#make_grouped_barax-categories-series-labels)
- [make_trend(ax, x, y_series, labels, ...)](#make_trendax-x-y_series-labels)
- [make_forest_plot(ax, labels, estimates, ci_low, ci_high, ...)](#make_forest_plotax-labels-estimates-ci_low-ci_high)
- [make_heatmap(ax, matrix, ...)](#make_heatmapax-matrix)
- [make_scatter(ax, x, y, ...)](#make_scatterax-x-y-)
- [make_sphere_illustration(ax, ...)](#make_sphere_illustrationax-)
- [Numerical and annotation safety helpers](#numerical-and-annotation-safety-helpers)
- [finalize_figure(fig, out_path, ...)](#finalize_figurefig-out_path)
- [图表自检：fig4sci check / audit-pdf](#图表自检fig4sci-check--audit-pdf)
- [Validation Rules](#validation-rules)
- [Conventions](#conventions)


下面全部内容都已在安装好的 `fig4sci` 包里实现，**直接 import 使用，不要重写**：

```python
from fig4sci import (
    PALETTE, DEFAULT_COLORS, DEFAULT_COLORS_NMI_PASTEL,
    FigureStyle, apply_publication_style, is_dark,
    create_subplots, finalize_figure,
    add_panel_label, style_dark_image_ax,
    make_grouped_bar, annotate_bars, make_trend, make_forest_plot,
    make_heatmap, make_scatter, make_sphere_illustration,
    interp_monotone, label_y_above,
)
```

本文件是对「已安装 API」的说明，签名与 `packages/fig4sci/fig4sci/` 源码一一对应。

---

## Constants

### PALETTE

```python
PALETTE = {
    "blue_main":      "#0F4D92",
    "blue_secondary": "#3775BA",
    "green_1": "#DDF3DE",
    "green_2": "#AADCA9",
    "green_3": "#8BCF8B",
    "red_1":   "#F6CFCB",
    "red_2":   "#E9A6A1",
    "red_strong": "#B64342",
    "neutral_light": "#CFCECE",
    "neutral_mid":   "#767676",
    "neutral_dark":  "#4D4D4D",
    "neutral_black": "#272727",
    "gold":   "#FFD700",
    "teal":   "#42949E",
    "violet": "#9A4D8E",
    "magenta":"#EA84DD",
}

DEFAULT_COLORS = [
    PALETTE["blue_main"],
    PALETTE["green_3"],
    PALETTE["red_strong"],
    PALETTE["teal"],
    PALETTE["violet"],
    PALETTE["neutral_light"],
]

PALETTE_NMI_PASTEL = {
    "baseline_dark": "#484878",
    "baseline_mid":  "#7884B4",
    "baseline_soft": "#B4C0E4",
    "ours_tiny":  "#E4E4F0",
    "ours_base":  "#E4CCD8",
    "ours_large": "#F0C0CC",
    "bg_lilac": "#E0E0F0",
    "bg_aqua":  "#E0F0F0",
    "bg_peach": "#F0E0D0",
    "neutral_light": "#D8D8D8",
    "neutral_mid":   "#A8A8A8",
    "neutral_dark":  "#606060",
    "delta_up":   "#2E9E44",
    "delta_down": "#E53935",
}

DEFAULT_COLORS_NMI_PASTEL = [
    PALETTE_NMI_PASTEL["baseline_dark"],
    PALETTE_NMI_PASTEL["baseline_mid"],
    PALETTE_NMI_PASTEL["baseline_soft"],
    PALETTE_NMI_PASTEL["ours_tiny"],
    PALETTE_NMI_PASTEL["ours_base"],
    PALETTE_NMI_PASTEL["ours_large"],
]

PALETTE_NATURE_IMAGING = {
    "bg": "#000000",
    "context": "#B8B8B8",
    "cyan": "#22D7E6",
    "magenta": "#FF2AD4",
    "white": "#FFFFFF",
}

PALETTE_NATURE_MATERIAL = {
    "aqua": "#77D7D1",
    "teal": "#33B5A5",
    "lilac": "#B9A7E8",
    "violet": "#7C6CCF",
    "callout_red": "#E53935",
    "neutral": "#D9D9D9",
}

PALETTE_NATURE_CLINICAL = {
    "baseline": "#272727",
    "week6": "#E28E2C",
    "week13": "#D24B40",
    "week26": "#5B8FD6",
    "year1": "#7BAA5B",
    "year2": "#C45AD6",
    "group_band": "#F2E6D9",
}

PALETTE_NATURE_GENOMICS = {
    "neutral_light": "#D8D8D8",
    "neutral_mid": "#8F8F8F",
    "wave1": "#D9544D",
    "wave2": "#5B7FCA",
    "wave3": "#B89BD9",
    "outline": "#4D4D4D",
}
```

Use `DEFAULT_COLORS` when color itself carries explicit semantic meaning (`hero`, `baseline`, `positive variant`).
Use `DEFAULT_COLORS_NMI_PASTEL` when several compared methods belong to one or two related families and the page
should feel visually unified.

---

## MANDATORY font + SVG rules (always first, no exceptions)

These three lines are **non-negotiable** and must appear at the top of every script,
before any figure is created. They guarantee editable text in SVG output:

```python
plt.rcParams['font.family'] = 'sans-serif'
plt.rcParams['font.sans-serif'] = ['Arial', 'DejaVu Sans', 'Liberation Sans']
plt.rcParams['svg.fonttype'] = 'none'   # keeps text as <text> nodes, not paths
```

**Why `svg.fonttype = 'none'`**: matplotlib's default (`'path'`) converts every
glyph to a bezier path, making text unselectable, unsearchable, and impossible to
re-align in Illustrator / Inkscape. With `'none'`, text stays as SVG `<text>` elements
and font substitution happens at render time.

**Output format**: always save as `.svg` (primary). PNG/PDF are optional secondary
exports. Never use `.png` alone when the figure contains text that may need adjustment.

---

## apply_publication_style()

```python
def apply_publication_style(style=None, **overrides) -> FigureStyle:
    """把出版样式写入 matplotlib 全局 rcParams，返回实际生效的 FigureStyle。

    style: FigureStyle 实例，或预设名 "default" / "bars" / "compact"
    **overrides: 追加覆盖，如 font_size=20, axes_linewidth=2
    """
```

实际写入的关键项（一次调用即可，之后的图全部继承）：

```python
plt.rcParams['font.family']      = 'sans-serif'
plt.rcParams['font.sans-serif']  = ['Arial', 'DejaVu Sans', 'Liberation Sans', 'sans-serif']
plt.rcParams['svg.fonttype']     = 'none'   # MANDATORY：文字保留为 <text> 节点
plt.rcParams['pdf.fonttype']     = 42       # MANDATORY：PDF 中文字仍可编辑
plt.rcParams['font.size']        = style.font_size
plt.rcParams['axes.spines.right'] = False
plt.rcParams['axes.spines.top']   = False
plt.rcParams['axes.linewidth']    = style.axes_linewidth
plt.rcParams['legend.frameon']    = False
plt.rcParams['text.usetex']       = style.use_tex
```

**Presets**（`FIGURE_PRESETS`）：

| 预设 | 参数 | 用在 |
|------|------|------|
| `"default"` | `font_size=16, axes_linewidth=2.5` | 常规单栏图 |
| `"bars"` | `font_size=24, axes_linewidth=3.0` | 大柱状面板 |
| `"compact"` | `font_size=15, axes_linewidth=2.0` | 多面板紧凑图 |

期刊整版多面板可直接覆盖：`apply_publication_style("compact", font_size=8, axes_linewidth=1)`；需要 LaTeX 数学时 `apply_publication_style(use_tex=True)`（本机须装 LaTeX）。

---

## is_dark(hex_color, threshold=128)

```python
def is_dark(hex_color: str, threshold: int = 128) -> bool:
    """深色底应写白字。按 ITU-R BT.601 亮度加权；支持 #RRGGBB 与 #RGB。"""
```


---

## add_panel_label(ax, label, ...)

```python
def add_panel_label(ax, label, x=-0.06, y=1.02, fontsize=14,
                    color='black', fontweight='bold'):
    """Place a Nature-style panel label near the top-left edge."""
    ax.text(
        x, y, label,
        transform=ax.transAxes,
        fontsize=fontsize,
        fontweight=fontweight,
        color=color,
        ha='left',
        va='bottom',
    )
```

For dark image plates, move the label inside the panel and switch to white:
`add_panel_label(ax, 'a', x=0.01, y=0.98, color='white')`

---

## style_dark_image_ax(ax, ...)

```python
def style_dark_image_ax(ax, facecolor='black'):
    """Prepare an axes for microscopy / rendering plates."""
    ax.set_facecolor(facecolor)
    ax.set_xticks([])
    ax.set_yticks([])
    for spine in ax.spines.values():
        spine.set_visible(False)
    return ax
```

---

## create_subplots(nrows, ncols, ...)

```python
def create_subplots(nrows=1, ncols=1, figsize=None, **kwargs) -> tuple[Figure, np.ndarray]:
    """创建面板网格；axes 恒为一维数组（nrows*ncols 长），可直接 for 遍历。"""
```

`figsize` 用英寸：单栏 `(3.5, 2.6)`、双栏 `(7, 3)`、整版 `(14, 6)`。`**kwargs` 透传 `plt.subplots`（如 `sharex=True`）。

---

## make_grouped_bar(ax, categories, series, labels, ...)

```python
def make_grouped_bar(ax, categories, series, labels,
                     ylabel='Value', colors=None,
                     annotate=False, bar_width=0.8,
                     series_spread=None, error_kw=None):
    """
    Grouped bar chart.

    Parameters
    ----------
    ax         : matplotlib Axes
    categories : list[str]  — x-axis category names (length K)
    series     : list[array] — one array per group (each length K)
    labels     : list[str]  — legend label per group
    ylabel     : str
    colors     : list[str] | None  — defaults to DEFAULT_COLORS; override with
                                     DEFAULT_COLORS_NMI_PASTEL for unified-family figures
    annotate   : bool  — print value above each bar
    bar_width  : float — total width for all bars in one category
    error_kw   : dict  — passed to ax.bar as error_kw
    series_spread : list[array] | None — one uncertainty array per series

    Returns
    -------
    list[BarContainer]   # 每组一个，可直接传给 annotate_bars
    """
```

行为要点（与源码一致）：

- 柱子 `edgecolor='none'`（无描边的实心色块，符合当代期刊观感）；需要描边时自己 `ax.bar` 重画。
- `series_spread` 给误差数组时自动画误差线；`error_kw` 默认 `{'elinewidth': 2, 'capthick': 2, 'capsize': 10}`。
- `annotate=True` 用 `annotate_bars` 在柱顶标数值，格式由 `annotate_fmt` 控制（默认 `{:.2f}`）。
- 长度不一致、含 NaN/inf 直接抛 `ValueError`（不会静默出错图）。

---

## make_trend(ax, x, y_series, labels, ...)

```python
def make_trend(ax, x, y_series, labels,
               colors=None, ylabel=None, xlabel=None,
               show_shadow=True, shadow_alpha=0.15,
               marker=None, markersize=8, linewidth=2.5):
    """
    Multi-line trend plot.

    Parameters
    ----------
    x        : array-like   — shared x values
    y_series : list[array]  — one 1D array per line
    labels   : list[str]
    show_shadow : bool  — 2D 输入时画 fill_between
                          (R, N) 行=重复运行 → 按行求 mean/std；(N, 2) → 列 0 均值、列 1 标准差
    """
    import numpy as np
    if colors is None:
        colors = DEFAULT_COLORS
    for y, label, color in zip(y_series, labels, colors):
        y = np.asarray(y)
        if y.ndim == 2:
            mean, std = y.mean(0), y.std(0)
        else:
            mean, std = y, None
        ax.plot(x, mean, color=color, lw=lw, marker=marker,
                markersize=markersize, label=label)
        if show_shadow and std is not None:
            ax.fill_between(x, mean - std, mean + std,
                            color=color, alpha=shadow_alpha)
    if ylabel:
        ax.set_ylabel(ylabel)
    if xlabel:
        ax.set_xlabel(xlabel)
    ax.legend()
```

---

## make_forest_plot(ax, labels, estimates, ci_low, ci_high, ...)

```python
def make_forest_plot(ax, labels, estimates, ci_low, ci_high,
                     colors=None, ref=0.0, xlabel=None, xlim=None,
                     marker='o', markersize=5, linewidth=1.5,
                     log_scale=False):
    """
    Minimal forest plot helper for Nature-style clinical/statistical panels.
    """
    import numpy as np
    y = np.arange(len(labels))[::-1]
    if colors is None:
        colors = ['#B64342'] * len(labels)
    for yi, est, lo, hi, color in zip(y, estimates, ci_low, ci_high, colors):
        ax.plot([lo, hi], [yi, yi], color=color, lw=lw)
        ax.plot(est, yi, marker=marker, ms=markersize, color=color)
    ax.axvline(ref, color='#767676', linestyle='--', linewidth=1.2, alpha=0.8)
    ax.set_yticks(y)
    ax.set_yticklabels(labels)
    if xlabel:
        ax.set_xlabel(xlabel)
    if xlim is not None:
        ax.set_xlim(xlim)
    ax.spines['right'].set_visible(False)
    ax.spines['top'].set_visible(False)
```

Use pale `ax.axhspan(...)` bands behind contiguous label groups when you need the
clinical-triptych look from `Nature`.

---

## make_heatmap(ax, matrix, ...)

```python
def make_heatmap(ax, matrix, x_labels=None, y_labels=None,
                 cmap='magma', cbar_label=None, annotate=False,
                 fmt='{:.2f}', fontsize=12):
    """
    2D heatmap with optional colorbar and cell annotations.
    """
    import numpy as np
    import matplotlib as mpl
    im = ax.imshow(matrix, cmap=cmap, aspect='auto')
    if cbar_label:
        cbar = ax.figure.colorbar(im, ax=ax)
        cbar.set_label(cbar_label)
    if x_labels:
        ax.set_xticks(range(len(x_labels)))
        ax.set_xticklabels(x_labels, rotation=30, ha='right', rotation_mode='anchor')
    if y_labels:
        ax.set_yticks(range(len(y_labels)))
        ax.set_yticklabels(y_labels)
    if annotate:
        norm = mpl.colors.Normalize(vmin=matrix.min(), vmax=matrix.max())
        cm_obj = plt.get_cmap(cmap)
        for (i, j), val in np.ndenumerate(matrix):
            r, g, b, _ = cm_obj(norm(val))
            lum = 0.299*r + 0.587*g + 0.114*b
            color = 'white' if lum < 0.5 else 'black'
            ax.text(j, i, fmt.format(val), ha='center', va='center',
                    fontsize=fontsize, color=color)
```

---

## Numerical and annotation safety helpers

The tested helpers ship inside the package. Import them instead of calling `np.interp` directly on a curve whose direction has not been asserted:

```python
from fig4sci import interp_monotone, label_y_above

n_equivalent = interp_monotone(target_error, error_curve, example_counts)
label_y = label_y_above(metric_center, metric_spread)
```

`interp_monotone` accepts strictly increasing or decreasing `xp`, reverses a decreasing grid and its paired values together, and rejects duplicates/direction changes. `label_y_above` places a shared annotation above the upper uncertainty extent rather than relying on a fixed `LABEL_Y`.

For compact mathematical labels, prefer supported Unicode glyphs such as `R²` over `$R^2$` when the meaning is unchanged, then audit the exported PDF:

```bash
fig4sci audit-pdf figure.pdf --min-pt 5
```

---

## make_scatter(ax, x, y, ...)

```python
def make_scatter(ax, x, y, label=None, color=None, size=50,
                 alpha=0.7, edgecolor='none') -> PathCollection:
    """单序列散点图；x/y 长度必须一致。"""
```

---

## make_sphere_illustration(ax, ...)

```python
def make_sphere_illustration(ax, light_dir=(-0.5, 0.5, 0.8),
                            resolution=128, alpha=0.6,
                            color=PALETTE["blue_main"]) -> None:
    """用带兰伯特明暗的二维圆盘模拟三维球体（概念示意图专用）。

    大图用 resolution=280；ax 会被设为等比例并关闭坐标轴。
    """
```

---

## finalize_figure(fig, out_path, ...)

```python
def finalize_figure(fig, out_path, formats=None, dpi=300,
                    pad=2.0, bbox_inches=None, pad_inches=0.05,
                    close=True) -> list[Path]:
    """tight_layout + 自动建父目录 + 多格式导出，返回写盘路径列表。

    out_path       : 主名，带不带后缀均可（"out/fig1" 与 "out/fig1.png" 等价）
    formats        : ['png','pdf'] 等；None 时沿用 out_path 后缀，无后缀则 png+pdf
    dpi            : 位图分辨率；线图 300，密集柱状 600
    pad            : fig.tight_layout(pad=...)；传 None 跳过 tight_layout（已手工调版）
    bbox_inches    : 传 'tight' 时按内容裁剪，配 pad_inches 控边距
    """
```

---

## 图表自检：fig4sci check / audit-pdf

写完脚本、导出成图后，投稿前跑这两步（把「肉眼觉得没问题」变成可复核的检查）：

```bash
fig4sci check plot_myfig.py            # 源码预检：字号下限/字体/DPI/矢量导出/尺寸/可编辑文字
fig4sci check plot_myfig.py --strict   # WARN 也算未通过
fig4sci check plot_myfig.R --backend r # R 脚本同样支持（本包不含 R 后端实现，仅做静态检查）
fig4sci audit-pdf figure.pdf --min-pt 5  # 审计 PDF 实际 Tf 字号（抓 mathtext 上下标过小）
```

`check` 覆盖 20 项：`SOURCE-SYNTAX`、`FONT-FAMILY`、`FONT-SIZE`、`FONT-GLYPH-FLOOR`、
`LEGEND-LABEL-CASE`、`COLOR-MAP`、`EDITABLE-TEXT`、`EXPORT-VECTOR`、`EXPORT-RASTER`、
`RASTER-DPI`、`FINAL-WIDTH`、`DATA-SAMPLING`、`DATA-EXCLUSION`、`DEMO-DATA`、`LOG-GUARD`、
`INTERP-MONOTONIC`、`UNCERTAINTY-ENCODING`、`ROTATION-ANCHOR`、`ANNOTATION-WORKAROUND`、
`BACKEND-EXCLUSIVITY`。

Python 侧也可直接调用：

```python
from fig4sci import validate_source, audit_pdf
findings = validate_source(source_code, "python")   # -> list[Finding(check_id, level, message, evidence)]
result = audit_pdf(pdf_bytes, minimum_pt=5.0)       # -> {"auditable", "minimum_found_pt", ...}
```

---

## Validation Rules

- `make_grouped_bar`: `len(categories)` must equal length of each array in `series`.
- `make_grouped_bar`: if `series_spread` is supplied, it must mirror `series`; annotations clear `value + spread`.
- `make_trend`: 每个序列必须能对齐 `x`：`(N,)`、`(x 长度, 2)`、`(R, x 长度)`，否则抛 `ValueError`。
- `make_trend`: 2D run/seed arrays show a standard-deviation band by default; use a different definition only when explicitly justified and documented.
- `make_heatmap`: `matrix` must be 2D; `x_labels` length = `matrix.shape[1]`; `y_labels` length = `matrix.shape[0]`.
- `finalize_figure`: supported formats — `pdf`, `svg`, `eps`, `png`, `jpg/jpeg`, `tif/tiff`；其余格式直接抛 `ValueError`。
- `make_forest_plot`: `labels/estimates/ci_low/ci_high` 等长，且 `ci_high >= ci_low`；`log_scale=True` 时三者必须 > 0。

---

## Conventions

- Save outputs under `./figures/` (or path given by user); `finalize_figure` creates parent dirs.
- In headless / batch runs, set non-interactive backend before importing pyplot:
  ```python
  import matplotlib
  matplotlib.use('Agg')
  import matplotlib.pyplot as plt
  ```
- Always `plt.close(fig)` after saving to free memory.
- For multi-panel figures, prefer one baseline family plus one hero family; reserve green/red for delta cues.
- When color roles, resolution, or layout are underspecified and would change the figure, confirm with user before finalizing.
