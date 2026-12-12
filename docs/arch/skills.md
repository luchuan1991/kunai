# 科研 Skill 体系

kunai 把「科研能力」统一建模为 **Skill（技能）** 概念：一个技能 = 一段可被 Agent 按需加载的方法/工具/模板。平台内置三层 skill 资产，合计 **288 个 skill**。

## 三层 skill 体系

| 层 | 位置 | 内容 | 加载方式 |
|----|------|------|---------|
| **1. 平台内置加载器** | `packages/medllm/medllm/skill_loader.py` | `SkillLoader` / `Skill`，解析 SKILL.md 五要素 | `from medllm import SkillLoader` |
| **2. 开源科研 skill 库** | `packages/medllm/skills/` | 264 个 SKILL.md，12 类专业领域 | 直接扫描或复制到项目 |
| **2b. kunai 自有科研 skill** | `skills/` | 24 个 SKILL.md，7 类（深度研究 / 论文写作 / 文献检索 / 循证审稿 / 科研图表 / 文献解析 / 临床研究工作台） | webapp 门户「科研 Skill」页实时扫描 |
| **3. 方法论模板** | `docs/methodology/` | 八维审视 / 专利 / 审稿 / 协议 / 报告规范 | 文档引用 + 方案复现 |

> kunai 平台自有 skill（`skills/`，24 个；2026-11-23 由 89 个合并后按 SCI 写作/课题申报相关性裁剪）覆盖「深度研究 → 论文写作 → 文献检索 → 循证审稿 → 科研图表 → 文献解析」全链路，与 264 个开源 skill（`packages/medllm/skills/`）在 webapp「科研 Skill」页以来源标签区分展示，合计 **288 个 skill**。

---

## 层 1：平台内置 SkillLoader

`medllm.skill_loader` 提供 SKILL.md 的标准解析器，把 Agent 技能规范为五要素（对应资产库第 101 章「SKILL.md 规范五要素」）：

- **元数据**（name / description）
- **依赖**（dependencies）
- **输入**（inputs）
- **输出**（outputs）
- **错误处理**

```python
from medllm import SkillLoader

loader = SkillLoader()
skills = loader.scan_dir("packages/medllm/skills")  # 扫描 264 个
top = loader.match("molecular docking", skills, top_k=3)  # 按描述匹配
print(top[0].name, top[0].description)
```

---

## 层 2：264 个开源 skill

平台内置的开源科研 skill 库，按 12 类组织（原 17 类中的 research / writing / visualization / document-parsing / scholar-evaluation 共 31 个科研类已转正入 `skills/`）：

| 分类 | 数量 | 代表技能 |
|------|------|---------|
| ML 训练（ml-training） | 52 | DeepSpeed、Axolotl、Flash Attention、RL |
| 生物学（biology） | 43 | Biopython、ESM、单细胞、临床影像 |
| 数据库（databases） | 32 | ClinicalTrials、DrugBank、COSMIC、BRENDA |
| LLM 工具（llm-tools） | 31 | DSPy、FAISS、CLIP、tokenizers |
| 化学（chemistry） | 23 | 分子对接、DiffDock、ADMET、从头设计 |
| 物理（physics） | 23 | astropy、PDE 求解器、贝叶斯推断 |
| 编码（coding） | 20 | scikit-learn、NetworkX、PyMC、SHAP |
| 云计算（cloud-compute） | 10 | Modal、Tinker、SkyPilot、Lambda |
| 数据工程（data-engineering） | 10 | Polars、Dask、Zarr、HDF5 |
| 推理（ml-inference） | 9 | vLLM、llama.cpp、TensorRT-LLM |
| 其他（other） | 7 | 实验档案、资源发现 |
| 量子（quantum） | 4 | Qiskit、PennyLane、Cirq、QuTiP |

> 每个 skill 都教 Agent 一个真实工具的实际接口、标志位与失败模式，由 `medllm.SkillLoader` 按需加载，服务于科研 Agent 场景。

---

## 层 3：方法论模板

`docs/methodology/` 沉淀了科研全流程的可复用模板：

| 模板 | 用途 |
|------|------|
| [科研选题八维审视框架](../methods/methodology/科研选题八维审视框架.md) | 论文/标书/课题评审八维自检 |
| [专利交底书模板](../methods/methodology/专利交底书模板.md) | 专利框架与披露 |
| [审稿回复四段式](../methods/methodology/审稿回复四段式.md) | Point-by-point 审稿回复 |
| [医工合作协议模板](../methods/methodology/医工合作协议模板.md) | 医工合作、多中心合约、IP 归属 |
| [临床研究报告规范清单](../methods/methodology/临床研究报告规范清单.md) | CONSORT / STROBE / STARD / PRISMA / TRIPOD+AI |

---

## 快速验证

```bash
cd /e/kunai
# 扫描开源 skill 库
python -c "from medllm import SkillLoader; s=SkillLoader().scan_dir('packages/medllm/skills'); print(len(s), 'skills loaded')"
# 预期输出：264 skills loaded
```
