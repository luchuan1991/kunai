---
name: kunai-radiomics-line
description: 影像组学能力线的选型与避坑：图像预处理、ROI/瘤周环/生境分区、特征提取、特征表合并、五步筛选、建模、报告。触发词：影像组学、radiomics、ROI、掩膜、勾画、瘤周环、生境分析、habitat、纹理特征、特征提取、特征筛选、ICC、Lasso 筛选、NIfTI、DICOM、PyRadiomics、影像组学建模、影像组学报告。
category: kunai-line
line: radiomics
version: 1.0.0
disable-model-invocation: false
---

# kunai-radiomics-line — 影像组学能力线

完整子命令与参数：`kunai-std radiomics --help`。步骤编号与 HuangSir 一一对应。

## 命令怎么敲（registry ≠ CLI）

`registry`（`kunai_std/core/registry.py`）登记的是**能力清单**，是唯一真相；
但 **CLI 只暴露其中一部分子命令**，个别能力的 CLI 名字还与 registry 不同。
照 registry 名直接敲 `kunai-std radiomics <名字>` **可能报未知命令**。

正确的做法：

1. **先看 CLI 实际有什么**：`kunai-std radiomics --help`（这是命令名的唯一权威）
2. **CLI 里没有的能力走 Python API**：
   ```python
   import kunai_std as ks
   ks.radiomics.<函数名>(...)      # 函数名见 registry 的 entry 字段
   ```
3. **不确定就走智能体**：让 `kunai-std agent plan "<你的问题>"` 给出建议工具。

本技能正文里用到的命令名取自 registry，**敲之前先在 `--help` 里确认一次**。

## 第一件事：有没有掩膜

**没有掩膜就没有影像组学。** 目录约定是 `root/images/` + `root/masks/`。

没有掩膜时先走 `dl` 线的分割流水线：

```
dl seg-prepare   # 数据体检（配对/空标/尺寸），不需要 torch
dl seg-train     # 训练 2D U-Net，需要 torch
dl seg-predict   # 批量勾画 → NIfTI
```

`seg-prepare` 不需要 torch，先跑它确认数据配对正确，再决定要不要装 torch 训练。

## 决策树

### 一条命令跑完

`pipeline` —— step0 到 step6 端到端，产物落 `step0_*` … `step6_*` + `manifest.json`。
**首次跑用它**，先看全流程产物，再决定要不要逐步控制。

### 逐步控制

```
io → preprocess → roi → extract → table → select → model → report
```

### 特殊 ROI 需求

| 需求 | 入口 |
|---|---|
| 瘤内 + 瘤周环 | `roi`（`--rings 3,5` 按**毫米**定义） |
| 生境分区 | `roi --habitat 3`（ROI 内 k-means） |
| 只想看某类纹理 | `extract --kind entropy` |

## 能力边界（必须先知道，否则结论不可比）

**内置引擎只覆盖 firstorder / shape / glcm 共 59 维**，没有 GLRLM / GLSZM / GLDM / NGTDM，
也没有 LoG / Wavelet 变换。

- 论文级全量特征：`pip install pyradiomics==3.1.0 SimpleITK`，然后 `--engine pyradiomics`。
- 形状特征是**体素近似**（体积偏差 <6%、球形度偏低），与 pyradiomics 的网格实现**不等价**。
- 换引擎就是换特征定义，**同一篇论文里不能混用两种引擎**。

## 特征筛选的顺序有讲究

`select` 的链条：**ICC 稳定性 → 方差 → 相关性剪枝 → 单变量 → Lasso**。

顺序不能改。先用 ICC（阈值 0.75，Koo & Li 2016）剔掉"不稳定"的特征，再做相关性剪枝，
否则会把稳定但高相关的特征对随机删掉一个。**每一步都记录删了谁**，审稿人会问。

没有重复勾画数据时 ICC 无法计算，函数会默认保留并在表里标注 —— 这时要在方法学段写明。

## 红线

1. **同一篇论文不能混用两种特征引擎。** 内置 59 维与 pyradiomics 全量不可比。
2. **特征筛选必须在训练集内做。** 全量筛选后再划分 = 泄漏。
3. **`table` 会做 ID 对齐审计并报警未匹配。** 报警必须处理，不能忽略后继续建模。
4. **影像组学样本量通常很小（<200 例）。** 优先 `simam`（零参数）或 `se` 注意力，
   ODConv 在 200 例分类任务上大概率过拟合。
5. **不要用影像组学特征去报"效应量"。** 特征是数据驱动的构造物，没有生物学剂量含义。
6. **掩膜质量决定一切。** 自动勾画的掩膜要先看 Dice，必要时人工复核。

## 与 dl 线的分工

| 场景 | 走哪 |
|---|---|
| 手工特征 + 统计建模 | 本线（`radiomics`） |
| 深度特征（CNN 抽特征） | `dl features` 出 CSV，再回本线 `select`/`model` |
| 端到端深度学习 | `dl train` |
| 两者融合 | 各训一模型后走 `ml fusion` |

**影像组学 + 临床 + 转录组的三模态融合**：三个视图各训一模型，`ml fusion` 按 AUC-softmax 加权，
权重只在参考折上估。这是多模态论文最常用的写法。

## 产出

`step0_preprocessed/` … `step6_report/` + `manifest.json`。
`report` 出 MD/HTML/Word + **自动方法学段**（含引擎名、特征数、筛选链）。
方法学段可直接抄进论文，但**必须人工核对引擎与特征数**。
