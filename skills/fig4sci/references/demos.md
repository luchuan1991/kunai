# Real-World Demos and Figure Scripts

本 skill 的设计规则、图案与写法，全部来自 fig4sci 内置示例脚本（上游为 Chen Liu, Yale 的 figures4papers 项目）。这些脚本就是本 skill 的**规范实现**。

## 示例代码在哪

| 位置 | 内容 |
|------|------|
| `kunai/packages/fig4sci/fig4sci/demos/figure_*/` | **源码**：29 个绘图脚本，与上游逐字一致 |
| `data/_outputs/fig4sci/figure_*/`（相对仓库根） | **成图**：`fig4sci run <demo>` 产出的 PNG/PDF |
| `fig4sci list` | 命令行列出现有示例与脚本名 |

## 示例清单

| 示例目录 | 主要脚本 | 图型 |
|----------|----------|------|
| **figure_ImmunoStruct** | `plot_bars.py` | 定量对比柱状图（带误差线、图例列） |
| **figure_CellSpliceNet** | `plot_comparison.py`、`plot_ablation.py` | 对比与消融柱状图 |
| **figure_Brainteaser** | `plot_brute_force.py` 等 5 个 | 组成分解柱状图（堆叠/分组） |
| **figure_VIGIL** | `plot_comparison_radar.py`、`plot_concept.py`、`plot_posttraining.py`、`plot_ablation.py` | 雷达图、折线、概念示意图 |
| **figure_ophthal_review** | `plot_trend.py`、`plot_composition.py` | 趋势折线、构成热图 |
| **figure_RNAGenScape** | `plot_manifold.py`、`plot_hole_manifold.py`、`plot_sweep.py`、`plot_comparison*.py` | 热图、流形可视化、扫参 |
| **figure_Dispersion** | `plot_illustration.py`、`plot_idea.py` | 立体球概念图、性能图 |
| **figure_Cflows** | `plot_comparison_*.py`、`diffusion_swiss_roll.py` | 对比/消融/轨迹图 |
| **figure_MACL** | `plot_overview.py`、`plot_exp_*.py` | 总览多面板与实验面板 |

## 三条用法

1. **直接复现**：`fig4sci run VIGIL`（成图进输出目录，脚本零改动）。
2. **改数据**：把脚本复制到你自己的方案目录，保留 `apply_publication_style` + `finalize_figure` 的骨架，只换数据段。
3. **从零写**：`from fig4sci import ...`，按 [api.md](api.md) 调助手函数，版式参照最接近的 `figure_*`。

## 移植脚本时的两个坑

- 脚本里用 `./figures/xxx.png` 相对路径输出，**必须在脚本自身目录下运行**（或先 `mkdir figures`）。`fig4sci run` 已代劳。
- 7 个脚本打开了 `text.usetex=True`：本机没有 LaTeX 时会失败。`fig4sci run` 会自动降级为 mathtext；若脚本是你自己拷贝出去的，记得手动把 `text.usetex` 关掉，或把 `\texttt{}` 改成 `\mathtt{}`。

## Related files

- [SKILL.md](../SKILL.md) — When to load this skill
- [api.md](api.md) — Constants, helpers, validation
- [common-patterns.md](common-patterns.md) — Layout and legend patterns
- [design-theory.md](design-theory.md) — Style theory and reproduction rules
- [tutorials.md](tutorials.md) — Step-by-step figure builds
