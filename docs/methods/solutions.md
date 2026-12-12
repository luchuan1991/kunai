# 论文方案库 · 总览与分类

`solutions/` 是 kunai 的**端到端论文流水线仓库**：每个方案都是自包含项目（数据 + 配置 + 代码），遵循统一结构，**替换数据即可复现**完整论文流程。从影像组学、计算病理到多模态融合、生存分析，覆盖医学 AI 主要研究方向。

当前共 **39 个临床 AI 方案**（sol1~sol39），逐方案流程与运行说明以仓库源文件 `solutions/README.md` 为权威，本页为站点总览与检索入口。

> 原 sol40~sol88 共 49 个「教学版模板方案」（纯 numpy 教学版、复用 med* 核心库）已于 2026-08-16 归档至 `_archive/teaching_solutions_2026-08-16/`，不属于临床 AI 方案。

## 统一项目结构

每个 `sol` 均遵循标准结构，降低复用门槛：

```
sol_name/
├── main.py        # 统一入口（--mode data/train/eval/infer）
├── dataset.py     # 数据准备与划分
├── train.py       # 模型训练
├── eval.py        # 效能评估（ROC / 临床 / Nomogram）
├── inference.py   # 推理、特征提取、Grad-CAM 可视化
├── utils.py       # 通用工具函数
├── config.yaml    # 超参数与路径配置
└── README.md      # 方案说明与运行步骤
```

**统一运行方式：**

```bash
python main.py --mode data    # 数据准备（多数内置 toy data 生成）
python main.py --mode train   # 模型训练
python main.py --mode eval    # 效能评估
python main.py --mode infer   # 推理 / 可视化
```

## 39 个方案完整清单

| 编号 | 方案 | 定位 |
|------|------|------|
| sol1 | 传统组学-单中心-临床 | 最基础传统组学，单中心二分类 |
| sol2 | 传统组学-多中心-临床-带调参 | 多中心验证 + 网格搜索调参 |
| sol3 | 传统组学-多中心-瘤内瘤周-临床 | 瘤内 / 瘤周 / 联合三组对比 |
| sol4 | 传统组学-单中心-多模态-临床 | 多模态（CT+MR）组学对比融合 |
| sol5 | 深度（迁移）学习-单（多）中心 | 纯 2D 深度学习分类 |
| sol6 | 病理-弱监督深度学习-迁移学习 | WSI 弱监督 MIL |
| sol7 | 传统组学-多中心-多模态-模态对比 | 不同模态效能对比 |
| sol8 | 深度学习-单（多）中心-多通道融合 | 2.5D 多通道图像融合 |
| sol9 | 生境分析-(多)单中心-临床 | 肿瘤内异质性生境聚类 |
| sol10 | 传统组学-多模态-配准-模态对比 | 配准后多模态组学 |
| sol11 | 深度学习-组学特征-融合（2D） | 放射组学 + 深度学习融合 |
| sol12 | 3D 深度学习-组学特征-融合 | sol11 的 3D 版本 |
| sol13 | 传统组学-Delta-前后对比 | Pre / Post / Delta 疗效评估 |
| sol14 | 传统组学-生存分析-临床 | 组学特征生存预测 |
| sol15 | 深度学习-组学融合-树模型可解释 | 融合 + 树模型可解释性 |
| sol16 | 多组学-病理弱监督-瘤内瘤周 | 影像 + 病理多组学 |
| sol17 | 大生境-瘤周-临床 | 生境 + 瘤周区域分析 |
| sol18 | 传统组学-瘤内瘤周-任意对比 | 任意区域组合对比 |
| sol19 | 多组学-病理监督多分类-多序列融合 | 多序列融合多分类 |
| sol20 | 传统组学-多分类-拆分二分类对比 | 多分类拆分对比，兼容多模态 |
| sol21 | 生境分析-区域对比-临床 | 不同生境区域对比 |
| sol22 | 自动勾画+ | 自动分割评估 |
| sol23 | 无监督聚类 + 弱监督病理 | 病理无监督聚类 |
| sol24 | 环境暴露-轨迹-时空关联 | 环境健康时空暴露分析 |
| sol25 | 多通道融合 vs 2D 深度学习 | 融合 vs 单路对比实验 |
| sol26 | 传统组学-2D 深度学习-生存分析 | 2D DL 生存分析 |
| sol27 | 传统组学-2.5D vs 2D-生存分析 | 2.5D / 2D 对比生存 |
| sol28 | 深度学习-组学-ZkeyNet 融合 | ZkeyNet 端到端融合 |
| sol29 | 2D 深度学习-二分类 | 2D 二分类 |
| sol30 | 病理-弱监督 vs 有监督 | 监督策略对比 |
| sol31 | 病理-弱监督-Transformer 融合 | Transformer 病理融合 |
| sol32 | 结构化数据-Transformer-时序 | 时序结构化数据 |
| sol33 | 文本-临床 | 临床文本 NLP |
| sol34 | ZkeyNet+ | 多模态融合（文本+生境+2D） |
| sol35 | 2D 深度学习-传统组学-多分类 | 多分类融合 |
| sol36 | 自动勾画+3D 深度学习-融合 | 分割 + 3D 组学融合 |
| sol37 | 2.5D 多通道-组学特征-融合 | 2.5D 融合 |
| sol38 | 3D 深度学习-组学融合-ZkeyWeb | 3D 融合 + Web 交互 |
| sol39 | 传统组学-3D 深度学习-生存分析 | 3D 生存分析 |

## 方案选择指南

| 研究设计关键词 | 推荐方案 |
|--------------|---------|
| 传统组学、单中心、二分类 | sol1 |
| 传统组学、多中心验证 | sol2 |
| 瘤内+瘤周对比 | sol3 / sol17 / sol18 |
| 多模态（CT+MR）对比 | sol4 / sol7 / sol10 |
| 纯深度学习（2D） | sol5 / sol29 |
| 病理 WSI 弱监督 | sol6 / sol30 / sol31 |
| 组学+深度学习融合（2D） | sol11 / sol15 / sol28 |
| 组学+深度学习融合（3D） | sol12 |
| 多通道图像融合 | sol8 / sol25 |
| 生境分析 | sol9 / sol17 / sol21 |
| Delta 组学（前后对比） | sol13 |
| 生存分析 | sol14 / sol26 / sol27 / sol39 |
| 多组学（影像+病理） | sol16 / sol19 |
| 多分类任务 | sol20 / sol35 |
| 自动勾画评估 | sol22 |
| 时序结构化数据 | sol32 |
| 文本/NLP | sol33 |
| ZkeyNet 端到端融合 | sol28 / sol34 |
| 自动勾画 + 3D 融合 | sol36 |
| 2.5D 多通道 + 组学融合 | sol37 |
| 3D 融合 + Web 交互 | sol38 |
| 环境暴露 / 时空关联 | sol24 |

## 按研究方向检索

<div class="grid cards" markdown>

- :material-image: **影像组学 / 放射组学**

    sol1~sol4、sol7、sol9、sol10、sol13、sol14、sol17、sol18、sol20、sol21、sol26、sol27、sol39。

- :material-microscope: **计算病理 / 弱监督**

    sol6、sol16、sol19、sol22、sol23、sol30、sol31：WSI 弱监督 MIL、自动分割、Patch→WSI 热图。

- :material-neural: **深度学习 / 迁移学习**

    sol5、sol8、sol11、sol12、sol15、sol25、sol28、sol29、sol35：迁移学习、多通道融合、组学+DL 融合。

- :material-layer-group: **多模态 / 多组学融合**

    sol4、sol10、sol11、sol16、sol19、sol34：跨模态融合、病理+组学融合。

- :material-chart-timeline: **生存分析 / 临床预测**

    sol14、sol26、sol27、sol39：KM / Cox / 生存签名。

- :material-map-marker: **环境健康 / 时空暴露**

    sol24：轨迹大数据 + 环境暴露 + 健康关联。

</div>

## 与核心包的映射

| 核心包 | 主要对应方案 |
|--------|-------------|
| `medstat` | sol14、sol32、sol33（统计 / 生存 / 文本） |
| `medml` | sol1~sol21（影像组学 / 融合） |
| `meddl` | sol5~sol39（DL / 分割 / 病理） |
| `medradiomics` | sol1~sol4、sol7、sol9、sol10、sol13、sol14、sol17、sol18、sol20、sol21（影像组学全流程） |
| `medbio` | sol16、sol19（多组学） |
| `medkg` | sol33（文本 / 知识） |
| `medllm` | sol33（临床文本 NLP） |

## 使用流程建议

1. **选方向**：对照上方「方案选择指南」或「按研究方向检索」找到最贴近的方案。
2. **读 README**：每个方案目录下的 `README.md` 写清流程与运行步骤。
3. **跑 toy data**：先 `--mode data` 用内置伪数据跑通，确认环境无误。
4. **替换数据**：把自己的数据按 `dataset.py` 的规范接入，注意 [合规红线](../index.md#compliance)。
5. **复现图表**：`--mode eval` 产出 ROC / Nomogram / 生存曲线，直接进论文。

> 完整方案逐条说明（流程 / 适用场景）见仓库源文件 `solutions/README.md`。
