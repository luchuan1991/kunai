# kunai 分析工作台 · 教学教程（3 步上手）

> 本目录存放「分析工作台」12 个任务的端到端图文教程，帮助新手用**一份合成示例数据**跑通全部任务。全部为中文图文，视频后置（制作成本高、非代码）。

## 编号约定

- **教程文件名 = `analysis_registry` 的任务 `task_id`**（单一事实来源，勿另起编号）：
  `descriptive` / `table1` / `hypothesis` / `logistic` / `cox` / `km` / `psm` /
  `subgroup` / `ml_feature_select` / `ml_model` / `ml_evaluate` / `ml_interpretability`。
- 每篇教程由后端 `app/tutorials.py::TutorialService` 读取，合并
  `analysis_registry` 的 `label / desc / param_schema` 与
  `static/sample/manifest.json` 的推荐默认参数后渲染。
- API：`GET /api/tutorials`（列表）、`GET /api/tutorials/{task_id}`（单篇，含 `html` + `references`）。

## 每篇固定四段

1. **第 1 步 · 准备数据**：载入示例 `demo_clinical.csv` → 如何选列；
2. **第 2 步 · 配置参数**：默认参数表（口径摘自 `analysis_registry` 的 `param_schema`）；
3. **第 3 步 · 运行 & 看结果**：产物说明 + 结果解读 + 常见坑；
4. **扩展阅读**：引用 102 章技术资产库对应章节 + `courses/` 对应课程模块。

## 通用模板

```markdown
# <任务中文名>（<task_id>）

> 一句话说明这个任务解决什么问题。

## 第 1 步 · 准备数据
- 工作台「从示例数据开始」载入 demo_clinical.csv（200 例 × 17 列）。
- 本任务需要的列：…

## 第 2 步 · 配置参数
| 参数 | 说明 | 示例取值 |
|------|------|----------|
| … | … | … |

## 第 3 步 · 运行 & 看结果
- 产物：…（xlsx 表格 / png 图）。
- 解读：…
- 常见坑：…

## 扩展阅读
- 资产库第 N 章「…」
- 课程 `…`
```

## 合规

- 示例数据全部为**合成数据**（`static/sample/demo_clinical.csv`，无真实病例），符合课程体系「只用公开/合成数据」铁律。
- 教程正文不出现真实患者信息；分析工作台仅限研究环境、脱敏数据。
