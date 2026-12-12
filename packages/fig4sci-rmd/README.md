# fig4sci-rmd

`fig4sci` 的 **R 后端**：同一条「出版版式契约」在 R 侧的实现与执行通道。

- Rscript 探测与依赖体检（`doctor`）
- 5 个可直接跑通的 ggplot2 模板（`templates` / `new`）
- 渲染执行与产物收集（`run`）
- R 源码预检（`check`，复用 `fig4sci` 的 20 项规则）
- Python / R 后端偏好记忆（`backend`）

## 为什么单独成包

- **依赖边界不同**：fig4sci 依赖 matplotlib / numpy / scipy；本包 Python 侧零第三方依赖，R 是系统级运行时，不进 pip。
- **执行语言不同**：R 的版面、字形、设备导出（cairo / svglite / ragg）与 matplotlib 无法等价互换。混在一个包里迟早出现「用 Python 顶一个 R 预览」的静默降级。
- **可以独立开关**：没装 R 的机器上装 fig4sci 不受影响；需要 R 出图时再装本包。

## 安装

```bash
# 1) 装 R（4.2+）：https://cran.r-project.org/
#    确认 Rscript 在 PATH 上，或设置 FIG4SCI_RSCRIPT 指向它
# 2) 装模板必需包
Rscript -e 'install.packages(c("ggplot2","patchwork"), repos="https://cloud.r-project.org")'
# 3) 建议再装导出增强（没装会自动降级到 grDevices 设备）
Rscript -e 'install.packages(c("svglite","ragg"), repos="https://cloud.r-project.org")'

# 4) Python 侧（零依赖）
pip install -e packages/fig4sci-rmd
#    想要 check 用完整规则，同时装 fig4sci：
pip install -e packages/fig4sci -e packages/fig4sci-rmd
```

验证：

```bash
fig4sci-rmd doctor        # R/包/模板语法三项一次看清
fig4sci-rmd templates     # 5 个模板与各自 CSV 列
```

## 命令

| 命令 | 作用 |
|------|------|
| `fig4sci-rmd doctor` | 环境自检：Rscript、R 版本、依赖包、模板资产与**逐个 parse 语法检查** |
| `fig4sci-rmd templates` | 列出模板（图族、CSV 列、建议尺寸） |
| `fig4sci-rmd new <family> --out DIR` | 落地模板：复制 `scaffold.R` + 模板脚本到 DIR |
| `fig4sci-rmd run <script.R> [--out DIR] [--dry-run]` | Rscript --vanilla 执行，收集本次新产出的 PDF/SVG/PNG |
| `fig4sci-rmd check <script.R>` | R 源码预检（装了 fig4sci 走 20 项规则，否则退化为 R 语法检查） |
| `fig4sci-rmd backend [python\|r]` | 读/写出图后端偏好，存 `~/.config/fig4sci/backend.json` |

`<family>` 支持别名与中文：`grouped_bar` / `bar` / `柱状图`、`forest` / `森林图`、`box` / `箱线图`。

## 模板

| family | 图型 | CSV 列 | 尺寸 |
|--------|------|--------|------|
| `grouped_bar` | 分组柱状（可带误差线） | `category, group, value[, sd]` | 89×70 mm |
| `trend` | 多序列趋势（可带 ribbon） | `x, series, y[, sd]` | 89×70 mm |
| `heatmap` | 热图（可注数值） | `row, col, value[, label]` | 89×80 mm |
| `forest` | 森林图（HR/OR/β + CI） | `label, estimate, ci_low, ci_high` | 89×60 mm |
| `box` | 分组箱线（叠加原始点） | `group, value` | 89×70 mm |

不给 CSV 时用内置演示数据，输出文件名会带 `_demo` 后缀并在图标题标注 **DEMO data — do not submit**，防止误投。

## 版式契约（`r_assets/scaffold.R`）

```r
source("scaffold.R")          # 或由 run 注入的 FIG4SCI_SCAFFOLD
p <- ggplot(df, aes(...)) + theme_fig4sci()
save_pub(p, "fig1", width_mm = 183, formats = c("pdf", "png"))
```

- `theme_fig4sci(base_size = 7)`：左/下轴线 0.35、无网格、无框图例、字号按**最终印刷尺寸**给（6~8 pt），不做缩放凑。
- `fig4sci_palette`：与 fig4sci Python 侧同一套语义色（蓝=主方法、绿=改进、红=基线）。
- `save_pub()`：默认 PDF + 600 dpi PNG；`svglite`/`ragg` 缺失时降级到 `grDevices` 设备并 message 提示。
- `read_input()`：命令行第 1 个参数读 CSV；无参数用演示数据并显式标注。

## 与 fig4sci 的分工

| 场景 | 用哪个 |
|------|--------|
| 数据是 CSV / DataFrame，想要 matplotlib 生态 | `fig4sci` |
| 已有 R 脚本、要用 ggplot2 / ComplexHeatmap / survminer | `fig4sci-rmd` |
| 只想看某图族的样子 | 两边都能：`fig4sci run <demo>` / `fig4sci-rmd new <family>` |
| 投稿前自检 | `fig4sci check <src>`（Python）、`fig4sci-rmd check <src.R>`（R） |

**R-only 执行规则**：一旦选定 R，所有绘图、预览、导出、视觉核查都在 R 内完成；R 或依赖缺失时**停止并报告**，不允许用 Python 临时重画一个「差不多」的版本。

## 无 R 环境下的行为

`doctor` 会 FAIL 并给出安装指引，`run` / `check` 报错退出（退出码 2），只有 `templates` / `new` / `backend` 可用——包本身可安装、可自检，只是不能渲染。

## 许可

CC BY-NC 4.0（署名-非商业性使用），与上游 figures4papers / fig4sci 一致。R 模板改编自 `nature-figure` 归档（该 skill 已并入 fig4sci）。
