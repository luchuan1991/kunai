# examples 专业示例体系 · 完成概述

## 做了什么
将原本只有骨架 README 的 `E:\kunai\examples` 重构为一套**分层、可运行、平台对齐**的教学示例体系，与平台的 `packages / solutions / courses` 三类资产并列。

## 成果结构
```
examples/
├── README.md                    # 总索引：设计原则 + 分层导航 + 13 示例总览表 + 运行公约 + 资产衔接
├── _shared/                     # 共享：toy_data.py（合成数据）/ run_utils.py（输出与中文字体适配）
├── tier1-statistics/            # 4 示例：三线表 / KM+Cox / 预测模型(ROC校准DCA) / PSM+E-value
├── tier2-ml/                    # 3 示例：影像组学流水线 / 结构化多分类可解释 / 多中心生存
├── tier3-dl/                    # 3 示例：图像分类 / 分割(IoU) / 病理MIL（torch 可选，自动降级）
└── tier4-multimodal-llm/        # 3 示例：多模态融合 / RAG+语义熵 / 中医知识图谱推理
```
合计 **13 个示例**，每个含 `README.md + run.py`，运行后生成 `output/` 图表/表格。

## 关键设计决策
- **零真实数据**：全部复用 `_shared/toy_data.py` 的合成生成器（固定 seed），严守平台合规红线。
- **开箱即跑**：tier1/2/4 仅依赖 numpy/pandas/scipy/scikit-learn/matplotlib/statsmodels；tier3 在未装 torch 时自动降级为 numpy/sklearn 实现，已实测通过。
- **平台映射**：每个示例明确标注对应 `packages/` 模块、`courses/` 章节、`solutions/` 方案，形成闭环。
- **中文字体适配**：`run_utils` 自动探测系统 CJK 字体（SimHei/YaHei 等），本地运行中文图标签正常渲染。

## 验证
在隔离 venv 中逐个 `python run.py` 冒烟测试，**13/13 全部 PASS**，共生成 13 个产出文件（png/csv/txt）。

## 与平台约定衔接
- 根 `.gitignore` 已忽略 `**/output/`，生成的图表/表格不进 git，与 `data/`、`pretrain/` 外置管理一致。

## 后续可做（如有需要）
- 为 tier3 提供官方 `torch` 路径的单元测试（目前降级路径已验证）。
- 在 `courses/` 章节中引用对应 `examples/` 示例作为实操练习。
- 为示例补充 `requirements.txt` 或纳入平台 `uv` 工作流统一安装。
