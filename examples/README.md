# examples · kunai 分层教学示例

> 与 packages（17 个核心库）、solutions（56+ 端到端方案）、courses（M0–M4 课程）并列的**第四类平台资产**。
> 定位：把平台能力拆成**最小可运行、可复制、可教学**的示例，供学员「看了就跑、跑了就懂」。

---

## 一、设计原则

1. **零真实数据**：所有示例一律使用 [`_shared/toy_data.py`](_shared/toy_data.py) 生成的合成数据，绝不触碰 `data/` 中的真实临床数据，严守平台合规红线。
2. **开箱即跑**：除 tier3 推荐 torch 外，其余全部仅依赖 `numpy / pandas / scipy / scikit-learn / matplotlib / statsmodels`；tier3 在未装 torch 时自动降级为 numpy/sklearn 实现。
3. **平台映射**：每个示例都明确标注它对应哪个 `packages/` 模块、哪个 `courses/` 章节、哪个 `solutions/` 方案，形成「示例 ↔ 平台资产」的闭环。
4. **产出可见**：每个示例在自身目录下生成 `output/`，把图表/表格落地，终端同步打印精炼运行报告。

---

## 二、分层导航（难度递增）

```
examples/
├── _shared/                     # 共享：合成数据生成器 + 输出/图形工具（所有示例复用）
├── tier1-statistics/            # 无代码基础 → 临床统计出图
│   ├── ex01_descriptive_three_line_table/
│   ├── ex02_survival_km_cox/
│   ├── ex03_clinical_prediction_model/
│   └── ex04_psm_evalue/
├── tier2-ml/                    # 传统机器学习 / 影像组学
│   ├── ex01_radiomics_pipeline/
│   ├── ex02_structured_classification_shap/
│   └── ex03_multicenter_survival_ml/
├── tier3-dl/                    # 深度学习 / 计算病理（torch 可选）
│   ├── ex01_image_classification/
│   ├── ex02_segmentation/
│   └── ex03_pathology_mil/
└── tier4-multimodal-llm/        # 多模态融合 / 大模型 / 知识图谱
    ├── ex01_multimodal_fusion/
    ├── ex02_rag_literature/
    └── ex03_knowledge_graph_tcm/
```

每个示例目录统一结构：

```
<exxx_主题>/
├── README.md     # 目的 / 运行 / 学到的 / 平台映射 / 合规
├── run.py        # 自包含可运行脚本
└── output/       # 运行后生成（图表、表格、摘要）
```

---

## 三、总览表（13 个示例）

| 分层 | 示例 | 一句话 | 核心产出 | 平台映射 |
|------|------|--------|---------|---------|
| T1 | ex01 三线表 | 论文 Table 1 基线表 | `table1.csv` | medstat `01`/`02` |
| T1 | ex02 KM+Cox | 生存分析与校正风险比 | `km_curve.png` | medstat `10`/`11` |
| T1 | ex03 预测模型 | ROC/校准/DCA 三件套 | `prediction_eval.png` | medstat `08`/`13` |
| T1 | ex04 PSM+E-value | 因果初探与混杂敏感度 | `love_plot.png` | medcausal / medstat `12` |
| T2 | ex01 影像组学 | 特征选择+RF+置换重要性 | `radiomics_eval.png` | medml / sol1–4 |
| T2 | ex02 结构化分类 | 多分类+可解释性 | `structured_interp.png` | medml / sol1 |
| T2 | ex03 多中心生存 | 分层 Cox vs 忽略中心 | `multicenter_survival.csv` | medml/medstat / sol14 |
| T3 | ex01 图像分类 | MiniCNN（无 torch 降级 MLP） | `image_classification.png` | meddl / sol5–39 |
| T3 | ex02 分割 | MiniSeg（无 torch 降级阈值） | `segmentation.png` | meddl / sol22·36 |
| T3 | ex03 病理MIL | ABMIL（无 torch 降级均值池化） | 终端 AUC | meddl / sol30·31 |
| T4 | ex01 多模态融合 | 图像+临床+文本预后 | `fusion_compare.png` | meddl fusion / sol50 |
| T4 | ex02 RAG | TF-IDF 检索+语义熵代理 | 终端检索 | medllm / sol44 |
| T4 | ex03 中医KG | 证候→方剂→药材→靶点推理 | `tcm_knowledge_graph.png` | medkg / sol43 |

---

## 四、运行公约

```bash
# 1. 安装依赖（推荐用平台 uv 环境；或独立 venv）
pip install numpy pandas scipy scikit-learn matplotlib statsmodels
#    tier3 如需完整深度学习路径：pip install torch

# 2. 运行任一示例
cd tier1-statistics/ex01_descriptive_three_line_table
python run.py

# 3. 查看结果
#    终端：精炼运行报告
#    output/：图表 / 表格 / 摘要文件
```

所有示例通过 `sys.path.insert` 引入 `_shared/`，因此**无需 pip install examples**，clone 后直接运行即可。

---

## 五、与平台其余资产的衔接

| 你想做的事 | 去哪 |
|-----------|------|
| 跑通单个方法的最小 demo | 本 `examples/`（tier1–tier4） |
| 看方法在标准工程结构中的完整实现 | `packages/<包>/`（18+ 模块、backbones 等） |
| 复现一篇论文级完整流水线 | `solutions/solN.../` |
| 系统学习（讲义+练习+答案） | `courses/`（M0–M4） |
| 查通用技术写法与防坑 | `docs/医学AI通用技术资产库.md` |

> 学习路径建议：先按 `tier1 → tier4` 顺序跑示例建立直觉，再进入 `courses/` 按 M0–M4 系统学习，最后用 `solutions/` 复现论文。

---

## 六、合规红线（与平台一致）

1. **数据**：本目录全部为合成数据；严禁把 `data/` 真实临床数据引入任何示例。
2. **可复现**：所有合成数据生成函数均接受 `seed`，默认固定以保证结果可复现。
3. **防幻觉**：示例文档中的「平台映射」均指向真实存在的 `packages/solutions/courses` 路径；文献与数值结论以平台资产为准。
