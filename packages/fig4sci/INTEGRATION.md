# fig4sci 在 kunai 里的落地说明

本目录是 fig4sci（SCI 级出版配图）的完整源码，原位于主仓 `packages/fig4sci`，现已并入本仓库，
已复制到本仓并做了路径与入口适配。技能规则文档在同级 `../../skills/fig4sci/`。

## 目录

```
packages/fig4sci/            包源码（v1.4.0，47 个 .py）
  fig4sci/                   11+ API、CLI、校验器、PDF 字号审计、5 类模板、30 个示例
  figures/                   示例成图
  tests/                     包自带测试
skills/fig4sci/              技能文档（SKILL.md + 17 份 references）
scripts/fig4sci_cli.py       本仓启动器（推荐入口）
```

## 怎么用

```bash
# 自检（依赖、字体、示例、输出目录）
python scripts/fig4sci_cli.py doctor

# 列示例 / 跑示例
python scripts/fig4sci_cli.py list
python scripts/fig4sci_cli.py run CellSpliceNet

# 五类成品模板（火山图、森林图、热图、箱线、趋势）
python scripts/fig4sci_cli.py template volcano --input deg.csv --output figs/fig1
```

Python API：

```python
import sys
sys.path.insert(0, "D:/kunai/packages/fig4sci")   # 或在脚本里用启动器同样的方式
from fig4sci import apply_publication_style, create_subplots, make_forest_plot, finalize_figure
```

成图默认落 `_data/_outputs/fig4sci/`（启动器已设 `FIG4SCI_OUT_DIR`）；
需要换目录时改这个环境变量即可。

## 一个必须知道的路径坑

本机 `site-packages` 里的 `_editable_impl_fig4sci.pth` 把 `D:\kunai\packages\fig4sci`
写进了 `sys.path` 前段，**优先级高于 `PYTHONPATH`**。所以：

* 直接 `import fig4sci` 拿到的是 **旧安装目录那份**，不是本仓副本；
* 要用本仓副本，走 `scripts/fig4sci_cli.py`（它先把 `packages/fig4sci` 插到 `sys.path[0]`）。

判断当前用的是哪一份：

```python
import kunai_std as ks
ks.viz.fig4sci_info()
# {'available': True, 'path': 'D:\\kunai\\packages\\fig4sci\\fig4sci\\__init__.py',
#  'local_copy': False, 'local_root': 'D:\\kunai\\packages\\fig4sci'}
```

`local_copy=False` 就说明拿到的是全局那份。若想让本仓副本成为默认，执行：

```bash
pip install -e D:/kunai/packages/fig4sci --no-deps
```

这会覆盖 .pth 指向。两个仓库的代码当前完全一致，切换不影响 D:/kunai；
但之后各自独立改动时，需要决定以哪边为准。

## 与 kunai_std.viz 的分工

| 场景 | 用哪个 |
|------|--------|
| 分析图直接吃结果表（ROC、KM、森林图、PSM 均衡图） | `kunai_std.viz` / `stats.*` |
| 论文成品图（配色、多面板、600 dpi、PDF 导出） | fig4sci |
| 投稿前自检（源码预检、PDF 字号审计） | `fig4sci check` / `fig4sci audit-pdf` |

推荐流程：先用 `stats` 出分析图确认结论，再用 fig4sci 的样式函数重绘成投稿版，
最后 `audit-pdf` 查字号是否低于期刊下限（多数期刊要求 ≥6 pt，Nature 系 ≥5 pt）。

## 语言

fig4sci 面向英文期刊，默认英文标注。中文核心期刊投稿时，把标签写成中文即可——
包的 `style.py` 会按可用字体回退到中文字体；本仓 `core/fonts.py` 的字体策略与之独立，
不要同时依赖两套（二选一，避免 rcParams 互相覆盖）。
