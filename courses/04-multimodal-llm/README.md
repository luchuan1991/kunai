# M4 · 多模态融合与大模型

> 模块定位：把"图像 + 组学 + 临床文本"拧成一件事，并用大模型做科研助手。这是 kunai 的差异化高地。
> 对应平台资产：`medllm`（RAG/Agent/语义熵）、`medkg`（本体/NER/GraphRAG）、`medbio`（组学）、`meduncertainty`、solutions：sol16/50/43/44/47。

---

## 一、学习目标

1. 理解多模态融合的三类策略（特征级/决策级/模型级）与消融验证。
2. 用 `meddl` + 融合模块完成一个"影像+临床"多模态预后模型（如 TCGA-BRCA）。
3. 用 `medllm` 搭建一个医学 RAG 问答，理解检索增强如何降低幻觉。
4. 用 `medkg` 做中医/医学知识图谱实体抽取与多跳推理（GraphRAG）。
5. 掌握大模型不确定性（语义熵）与循证写作防幻觉工作流的结合。

---

## 二、章节网格

| 章节 | 主题 | 对应 notebook / solution | 公开数据集 | 状态 |
|------|------|--------------------------|-----------|------|
| 4.1 | 多模态融合预后预测 | `22_多模态融合.ipynb` / sol50 / sol16 | TCGA-BRCA(WSI+转录组+临床) | ✅ |
| 4.2 | 医学大模型与 RAG 助手 | sol44 / `medllm` | 指南/教科书(公开) | ✅ |
| 4.3 | 知识图谱与 GraphRAG | sol43 / `medkg` | 中医本体/公开 KG | ✅ |
| 4.4 | 组学预后签名（差异表达/WGCNA） | sol41 / `medbio` | TCGA | ✅ |
| 4.5 | 不确定性量化与可信部署 | sol45 / `meduncertainty` | — | ✅ |

---

## 三、前置依赖

- M1–M3 完成（统计、ML、DL 基础）。
- 了解"张量拼接/注意力"的直觉即可，融合代码以 notebook 跑通为验收。

---

## 四、平台映射

| 任务 | 平台落点 |
|------|---------|
| 跨模态融合 | `meddl.fusion`（cross-attention / 门控） |
| 大模型 RAG | `medllm.rag` / `medllm.semantic_entropy` |
| 知识图谱 | `medkg.ner` / `medkg.graphrag` |
| 组学分析 | `medbio.differential` / `medbio.wgcna` |

---

## 五、评估

- 章节 4.1 练习：在 TCGA-BRCA 子集跑"临床 vs 临床+影像"两模型，报告 ΔAUC（增量价值）。
- 章节 4.2 练习：用 `medllm` 对一个公开指南做 RAG 问答，给出带引用的答案。

---

## 六、内容文件

- [`讲义_多模态融合预后与医学大模型.md`](讲义_多模态融合预后与医学大模型.md)
- [`讲义_4.3_知识图谱与GraphRAG.md`](讲义_4.3_知识图谱与GraphRAG.md)
- [`讲义_4.4_组学预后签名_差异表达与WGCNA.md`](讲义_4.4_组学预后签名_差异表达与WGCNA.md)
- [`讲义_4.5_不确定性量化与可信部署.md`](讲义_4.5_不确定性量化与可信部署.md)
- [`exercises/练习_多模态与大模型.md`](exercises/练习_多模态与大模型.md)
- [`solutions/参考答案_多模态与大模型.md`](solutions/参考答案_多模态与大模型.md)
- 幻灯片大纲：`slides/`（见 [`slides/README.md`](slides/README.md)）
