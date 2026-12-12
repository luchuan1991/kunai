# fig4sci

SCI 级出版配图工具：**figures4papers 家族样式 + 可复用 matplotlib API + 基金技术路线图 + 成图自检 + 30 个可直接跑通的示例脚本**。

- 上游来源：[ChenLiu-1996/figures4papers](https://github.com/ChenLiu-1996/figures4papers)（Chen Liu，Yale）
- 上游版本：`scientific-figure-making` skill（2026-11 快照）
- 本项目：统一更名为 `fig4sci`，并接入 kunai 的路径与运行约定；原先并行的 `nature-figure` skill 已收敛进来（配色板 / 面板标号 / 森林图 / 源码预检 / PDF 字号审计 / 安全助手）
- 许可证：**CC BY-NC 4.0（署名-非商业性使用）**，见 `LICENSE`。论文/教学/内部科研可自由使用；**对外商业售卖或收费服务前须另行确认授权**。

## 为什么是一个包，而不是一份文档

上游只给了「约定 + 说明文档」，`apply_publication_style`、`make_grouped_bar` 这些函数在仓库里**没有实现**（仅在 `references/api.md` 中描述）。本包按该规格把 API **落地为可 import 的代码**，并把 29 个示例脚本随包分发，所以既能当 skill 给 AI 引用，也能当库和命令行工具直接用。

## 安装

```bash
# 依赖（版本区间与 kunai requirements-cpu.txt 对齐，matplotlib 锁 3.9.x）
pip install numpy scipy "matplotlib>=3.9,<3.10" seaborn python-dateutil

# 装入当前环境（kunai 仓库内建议 editable，便于随仓库同步）
pip install -e packages/fig4sci
```

验证：

```bash
fig4sci doctor        # 依赖/字体/示例/输出目录自检
fig4sci list          # 10 个示例 / 30 个脚本
fig4sci run VIGIL     # 跑某个示例，成图收进输出目录
```

## 命令行

| 命令 | 作用 |
|------|------|
| `fig4sci doctor` | 环境自检，全通过退出码 0 |
| `fig4sci list [--json]` | 列出内置示例与脚本 |
| `fig4sci run <demo>` | 运行示例；`--script` 选单个、`--out` 指定输出目录、`--in-place` 原地跑 |
| `fig4sci template <family> --output out/fig1` | 五类已验证模板出图（`volcano`/`roc`/`dotplot`/`marginal`/`paired`，需真实 CSV，`--demo` 出演示版并写 QA JSON） |
| `fig4sci roadmap --demo imn` | 画基金技术路线图（内置 IMN 复刻）；`--spec x.json` 画自定义声明式路线图 |
| `fig4sci check <src.py>` | 成图源码预检（20 项：字号/字体/DPI/矢量导出/尺寸/可编辑文字…）；`--strict`、`--json`、`--backend r` |
| `fig4sci audit-pdf <fig.pdf>` | 审计导出 PDF 的实际 Tf 字号下限（抓 mathtext 上下标过小）；`--min-pt 5` |
| `fig4sci path` | 打印包目录 / 示例目录 / 仓库根 / 输出根 |
| `fig4sci --version` | 版本号 |

`<demo>` 可省略 `figure_` 前缀并忽略大小写：`VIGIL`、`figure_VIGIL` 等价。

## Python API

```python
from fig4sci import (
    PALETTE,
    DEFAULT_COLORS,
    DEFAULT_COLORS_NMI_PASTEL,
    FigureStyle,
    apply_publication_style,
    is_dark,
    create_subplots,
    finalize_figure,
    add_panel_label,
    style_dark_image_ax,
    make_grouped_bar,
    annotate_bars,
    make_trend,
    make_forest_plot,
    make_heatmap,
    make_scatter,
    make_sphere_illustration,
    interp_monotone,
    label_y_above,  # 数值/标注安全助手
    validate_source,
    audit_pdf,  # 自检入口
)

apply_publication_style("bars")  # 预设：default / bars / compact，也可传 FigureStyle

fig, axes = create_subplots(1, 2, figsize=(12, 4))  # axes 恒为一维数组
make_grouped_bar(
    axes[0],
    ["A", "B", "C"],
    [[1, 2, 3], [2, 1, 2]],
    ["Ours", "Baseline"],
    ylabel="AUROC",
    annotate=True,
)
saved = finalize_figure(fig, "figures/fig2", formats=["png", "pdf"], dpi=600)
```

要点：

- `axes` 一律压平成一维，`for ax in axes` 直接遍历，不用关心 `nrows/ncols`。
- `finalize_figure` 自动建父目录，可一次导出多格式；`svg.fonttype='none'` + `pdf.fonttype=42` 保证文字在 AI/Illustrator 中可编辑。
- 输入数据先做 `NaN/inf` 与长度校验，脏数据会**报错而不是静默画出错图**。
- `make_trend` 支持三种输入：`(N,)` 纯折线、`(R, x 长度)` 重复运行矩阵（按行求 mean±std）、
  `(x 长度, 2)` 均值/标准差两列；有不确定性时自动加阴影带。
- `make_forest_plot` 出临床最常见的森林图（HR/OR/β + CI + 参考线，`log_scale=True` 走对数轴）。
- `finalize_figure` 的 `pad` 是 `tight_layout(pad=...)`；要按内容裁剪时传 `bbox_inches="tight"`。

## 路径与 kunai 集成

| 用途 | 解析规则 |
|------|----------|
| 输出根 | `FIG4SCI_OUT_DIR` > `<kunai仓库根>/data/_outputs/fig4sci` > `<cwd>/fig4sci_outputs` |
| 仓库根 | `FIG4SCI_HOME` > `kunai_paths.repo_root()` > 向上查找 `kunai_paths.py` |

实现见 `fig4sci/paths.py`：不写死任何绝对路径，仓库整体搬盘、换机器、装进 site-packages 都能跑。仓库根用「向上查找 `kunai_paths.py`」而不是 `parents[n]`，与 kunai `kunai_paths.find_repo_root` 同构。

## 示例脚本（30 个）

`fig4sci/demos/` 下的脚本自上游**原样复制，未改一行**。它们用 `./figures/` 相对路径输出，因此 `fig4sci run` 的做法是：把示例复制到临时工作区 → 以脚本目录为 cwd 运行 → 把 `figures/` 里的图收进 kunai 输出目录 → 清理临时区。这样既不改脚本，也不往安装目录写垃圾。

| 示例 | 脚本 | 类型 |
|------|------|------|
| figure_ImmunoStruct | plot_bars.py | 定量对比柱状图 |
| figure_Brainteaser | plot_brute_force.py 等 5 个 | 组成分解柱状图 |
| figure_VIGIL | plot_comparison_radar.py 等 4 个 | 雷达图、折线、概念图 |
| figure_Dispersion | plot_illustration.py 等 2 个 | 立体球、性能图 |
| figure_RNAGenScape | plot_manifold.py 等 5 个 | 热图、流形、扫参 |
| figure_Cflows | plot_comparison_*.py 等 4 个 | 对比/消融/轨迹 |
| figure_MACL | plot_overview.py 等 4 个 | 总览与实验面板 |
| figure_CellSpliceNet | plot_comparison.py 等 2 个 | 对比与消融 |
| figure_ophthal_review | plot_trend.py 等 2 个 | 趋势与构成 |
| figure_TechRoadmap | plot_imn_roadmap.py | **新增**：基金技术路线图（非上游，用 `roadmap` API） |

上表前 9 行自上游**原样复制，未改一行**；`figure_TechRoadmap` 是本包新增，演示技术路线图 API。
各示例的原始成图见上游仓库 `figure_*/figures/`（本包不携带 40 张预渲染 PNG，避免仓库膨胀）。

## 与上游的差异（全部改动）

1. 包名 / 导入名 / 命令入口：`scientific-figure-making` → `fig4sci`。
2. 按 `references/api.md` 规格**实现**了 API（上游只有文档）。
3. 新增 `paths.py`（kunai 路径事实源接入）、`cli.py`（doctor/list/run/check/audit-pdf/path）、`demos.py`（示例注册）、`_runner.py`（示例运行器）。
4. 依赖显式声明并锁定区间，matplotlib 与 kunai `requirements-cpu.txt` 的 3.9.4 保持一致。
5. 示例脚本与绘图约定零改动，保证产出与上游一致。

### 收敛 nature-figure 带来的增量（v1.1.0 / v1.2.0）

原 `skills/nature-figure`（另一个出版配图 skill）与本包定位重叠，已并入并从 `skills/` 删除：

| 迁入内容 | 落点 | 说明 |
|---|---|---|
| 扩展色板 | `style.py` | `PALETTE_NMI_PASTEL` / `PALETTE_NATURE_IMAGING·MATERIAL·CLINICAL·GENOMICS` + `is_dark()` |
| 面板标号与图版 | `plots.py` | `add_panel_label()`、`style_dark_image_ax()` |
| 森林图 | `plots.py` | `make_forest_plot()`（含 `log_scale`、CI 上下界校验） |
| 数值/标注安全 | `safety.py` | `interp_monotone()`（单调插值防方向错）、`label_y_above()` |
| 五类成品模板 | `templates.py` + `fig4sci template` | volcano/roc/dotplot/marginal/paired，输出 SVG+PDF+TIFF+QA JSON，`--demo` 必标注 |
| 基金技术路线图 | `roadmap.py` + `fig4sci roadmap` | 分层泳道/圆角方框/箭头/全中文，含 IMN 复刻；`to_spec/from_spec` 可存档复现 |
| 源码预检 | `validate.py` + `fig4sci check` | 20 项静态检查，Python 与 R 源码均可查 |
| PDF 字号审计 | `pdf_audit.py` + `fig4sci audit-pdf` | 扫 PDF `Tf` 算子，抓 mathtext 上下标过小 |
| 图注/投稿规范 | `skills/fig4sci/references/` | `figure-contract`、`figure-legend-conventions`、`nature-article-requirements`、`nature-2026-observations`、`qa-contract`、`chart-types`、`asset-adaptation`、`template-catalog` |

**R 后端由姊妹包承接**：R/ggplot2 部分拆到 `packages/fig4sci-rmd`（命令 `fig4sci-rmd`），
共享同一套色板与版式契约、共享后端偏好（`fig4sci-rmd backend r`）。两份规范文档
（`r-workflow`、`backend-selection`）也留在本 skill 的 references 里，便于按需查阅。

**仍未纳入**（随 nature-figure 归档于 `_archive/skills/nature-figure-20261118/`）：
AI 图形摘要与 OpenRouter 生图、声明式路由（`manifest.yaml`、`agents/`、`evals/`、`static/`）。

### 迁移时修正的一个真实缺陷

`validate.py` 原正则不识别字典键写法 `plt.rcParams['font.size'] = 24`，而**上游 29 个示例全部用这种写法**，
导致字号检查长期停在 `WARN`、从不触发下限判断。已补第二组正则，现在能正确读出示例里的 24/32/14 等字号。

## 开发

```bash
pytest packages/fig4sci/tests -q     # 26 项回归测试
ruff check packages/fig4sci
```
