---
hide:
  - toc
---

<div class="kunai-hero">
  <h1>kunai · 标准医学 AI 科研平台</h1>
  <p>临床问题驱动的医学 AI 全栈平台：把临床数据变成可复现的科研产出，本机跑 CPU，重活推 2 号机。</p>
</div>

**kunai** 是一个面向临床 AI 课题的一站式科研平台。它把日常科研中反复出现的统计、建模、影像、组学、大模型能力，封装为 **17 个可 `pip install` 的 Python 包**，配套 **39 个端到端临床 AI 方案**、**288 个科研 skill** 与 **100+ 章通用技术资产库**，并以 **webapp 统一门户** 实时链接全平台资产。

<div class="kunai-stats">
  <div class="stat"><span class="num">14</span><span class="label">标准化核心包</span></div>
  <div class="stat"><span class="num">39</span><span class="label">端到端临床 AI 方案</span></div>
  <div class="stat"><span class="num">360</span><span class="label">科研 Skill</span></div>
  <div class="stat"><span class="num">100+</span><span class="label">章通用技术资产</span></div>
</div>

## 研究闭环

kunai 把一次临床 AI 课题收敛为四步（目标 → 研究循环 → 报告）：

```mermaid
flowchart LR
    Q["临床问题"] --> D["数据<br/>CSV / DICOM / 病理 / 组学"]
    D --> A["算法<br/>14 包 + 39 方案 + 288 skill"]
    A --> C["计算<br/>CPU 本机 / GPU 2号机"]
    C --> O["产出<br/>图表 / 模型 / 论文方案"]
    O -.-> Q
```

## 四大支柱

<div class="grid cards" markdown>

- :material-package-variant-closed: **核心库 `packages/`**
  
    17 个零重依赖（仅 numpy）起步的标准化 Python 包，覆盖临床统计、机器学习、深度学习、大模型、知识图谱、因果推断、不确定性量化、组学、药物 AI、光谱、影像组学、报告导出、纵向时序、出版配图。重依赖（torch / sklearn / rdkit）做成可选安装。

- :material-file-document-multiple: **论文方案 `solutions/`**
  
    39 个端到端临床 AI 方案（sol1~sol39），遵循统一项目结构（`main.py --mode data/train/eval/infer`），替换数据即可复现完整论文流水线。

- :material-robot-outline: **科研 Skill 体系**
  
    264 个开源科研 skill（ML 训练 / 生物学 / 数据库 / LLM / 化学 / 物理等 12 类）+ 24 个 kunai 平台自有 skill（2026-11-23 由 89 个合并、再按 SCI/课题相关性裁剪）+ 平台内置 `SkillLoader`，按「目标 → 研究循环 → 报告」范式服务科研智能体。

- :material-school: **课程体系 `courses/`**
  
    分章讲义 + 练习 + 分层示例（tier1 统计 → tier4 多模态），让零基础临床医生也能在 1 小时内跑出符合 SCI 方法学规范的图表。

</div>

## 计算路由（CPU 本机 / GPU 2号机）

```mermaid
flowchart LR
    subgraph 本机["本机 · CPU"]
        D["临床数据"] --> M["medstat/medml/medllm/medkg<br/>统计与建模"]
        W["webapp 门户"] --> M
    end
    subgraph 2号机["2 号机 · GPU (RTX 4090)"]
        G["meddl 训练/推理"]
    end
    M -.->|"ssh 2haoji · gpu_remote"| G
    G -.->|结果回传| M
```

- **CPU 本机**（默认）：统计、传统 ML、LLM 推理、KG、组学。
- **GPU 2 号机**：深度学习训练/推理、大模型，通过 `ssh 2haoji` 调度。
- 详见 [远程 GPU 部署指南](ops/deploy_remote_gpu.md) 与 [临床平台基线](arch/CLINICAL_PLATFORM.md)。

## 统一门户（webapp）

[webapp](../webapp/README.md) 实时扫描 `E:\kunai` 仓库生成门户，动态链接 14 包 / 39 方案 / 课程 / 数据集 / 工具，支持脚本在线执行、技术资产库搜索、知识关联图谱与临床控制平面。启动：

```bash
cd webapp && python run.py        # http://localhost:8000
```

## 技术主线

```
临床统计 → 机器学习 → 深度学习 → 大模型 → 知识图谱 → 因果推断 → 端到端论文方案
   ↑ 不确定量化 / 组学 / 药物AI / 光谱 横向贯穿
```

| 我有的数据 | 研究目标 | 对应模块 |
|-----------|---------|---------|
| 只有 CSV（临床指标 / 量表） | 统计、生存曲线 | `medstat` |
| CT / MRI + Mask | 传统影像组学 | `medml` |
| 2D 图像（舌象 / 病理 / 皮肤） | 深度学习分类 / 分割 | `meddl` |
| 多模态（图像 + 临床） | 多模态融合 | `meddl` + `solutions` |
| 电子病历文本 | NLP / 大模型 | `medllm` |
| 组学数据（转录组） | 差异表达 / 预后签名 | `medbio` |
| 想参考完整论文流程 | 端到端方案 | `solutions` |

## 从这里开始

<div class="grid cards" markdown>

- :material-rocket-launch: **[快速上手](user/quickstart.md)**
  
    5 分钟装好环境，跑通第一个包与第一个方案。

- :material-cube-outline: **[核心模块总览](arch/modules.md)**
  
    逐一了解 17 个包的定位、关键模块与典型用法。

- :material-flask: **[论文方案库](methods/solutions.md)**
  
    按研究方向检索 39 个端到端临床 AI 方案，替换数据即可复现。

- :material-book-open-page-variant: **[通用技术资产库](methods/医学AI通用技术资产库.md)**
  
    100+ 章方法论速查，从选题到变现全链路复用。

- :material-robot-outline: **[科研 Skill 体系](arch/skills.md)**
  
    288 个 skill，7 类 + 三来源，关联包与方案。

</div>

## 合规红线 {#compliance}

!!! warning "数据合规铁律"
    - 课程与示例一律使用**公开数据集**（ISIC / SEER / TCGA / NHANES / BraTS 等），严禁分发 `data/` 中的真实临床数据。
    - 涉及患者信息须先完成 **DICOM 去标识化**并确认授权来源。
    - 人体数据研究须先通过 **IRB / 伦理审查**。
    - 所有文献引用走 [循证写作防幻觉指南](methods/循证写作防幻觉技术指南.md)，禁止凭记忆编造 PMID / DOI。

---

> 站点使用 [Material for MkDocs](https://squidfunk.github.io/mkdocs-material/) 构建。
> 本地预览：`uv run mkdocs serve`；构建静态站：`uv run mkdocs build`。
