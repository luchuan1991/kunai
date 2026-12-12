# 安装因果图（DAG）技能（Neal Caren · MIT）

日期：2026-12-07
来源：`C:\Users\rd14-stu122\Downloads\`（SKILL.md + 6 篇 phases + 6 篇 concepts + LICENSE）
落位：`skills/dag-development/`

## 一、安装结果

```
skills/dag-development/
├── SKILL.md                    DAG 开发技能正文
├── LICENSE.txt                 MIT
├── openai.yaml                 市场展示元数据（本次新写）
├── phases/                     六个阶段的执行指南
│   ├── phase0-theory.md            理论 → DAG 蓝图
│   ├── phase1-identification.md    识别分析：六步算法、d 分离、对撞、选择偏倚
│   ├── phase2-inputs.md            输入整理
│   ├── phase3-mermaid.md           Mermaid（mmdc）出图
│   ├── phase4-r.md                 R + ggdag 出图
│   └── phase5-python.md            Python + networkx 出图
└── concepts/                   六个因果推断概念
    ├── confounding.md              混杂
    ├── potential_outcomes.md       潜在结局
    ├── six_step_algorithm.md       Shrier & Platt 审查算法
    ├── d_separation.md             Greenland 充分性规则
    ├── colliders.md                对撞
    └── selection_bias.md           选择偏倚
```

14 个文件全部 md5 对比，与下载源一致。

## 二、目录结构是文件自己写明的，不是我猜的

这一条和上批的分子对接不同，判据有两个独立来源，互相印证：

- `SKILL.md` 第 36、50、62、71、80、89 行：`**Guide**: phases/phase0-theory.md`，六个阶段全是 `phases/` 前缀；
- `phases/phase1-identification.md` 第 12–16、30 行：`Refer to the concepts/ directory`，并逐个列出 `concepts/six_step_algorithm.md`、`concepts/d_separation.md`、`concepts/confounding.md`、`concepts/colliders.md`、`concepts/selection_bias.md`。

截图里的目录树也是 concepts / phases 两个，与文件内容一致。三方对得上才确定的。

一个细节：SKILL.md 里 concepts 只写了文件名（`**Concepts**: `confounding.md`、`potential_outcomes.md``），没带 `concepts/` 前缀。如果只看 SKILL.md 会以为它们和 SKILL.md 同级。是 phase1 文件里带前缀的写法把它确定下来的——**这种"某处不写全路径"的情况，只信一个文件会放错位置**。

## 三、顺手修了另一处：技能学科几乎全是「通用」

装完发现 `dag-development` 的学科判成了「通用」。查 `skills_from_disk()`：

```python
"discipline": "医学与临床研究" if "clinical" in d.name else "通用",
```

只认 `clinical` 一个词。结果 112 个技能里 91 个是「通用」——因果推断、DAG、计量、统计、生信这些技能在学科筛选里全部看不到，用户按学科浏览时等于筛不出来。

改成一张有序的表 `_SKILL_DISCIPLINE_HINTS`，按「先专后泛」的顺序匹配，把顺序写死在表里而不是写成 if 链：

| 学科 | 命中词 |
|---|---|
| 医学与临床研究 | clinical, medical, trial, diagnos, ehr, radiom, surg, pharma, nursing, tcm, docking, drug, admet |
| 生命科学 | bio, genom, omics, microb, protein, cell, ecolog, neuro, seq, align |
| 社会科学与经济 | causal, dag, econom, social, policy, survey, panel, sociolog, political |
| 人文学科 | thesis, history, literature-review, linguist, philosoph |
| 统计与机器学习 | stat, ml-, machine-learn, bayes, predict |

顺序是有意的：`clinical-dag-helper` 这种名字必须落到医学，不能因为含 `dag` 就归到社会科学。测试 `test_skill_discipline_helper_directly` 专门验这一条。

改完：通用 90、医学 14、人文学科 3、统计与机器学习 3、社会科学与经济 1、生命科学 1。`dag-development` → 社会科学与经济，`molecular-docking` → 医学与临床研究（这个词是我在上一批装的，当时也被归成了通用）。

## 四、这个技能的实际特点

正文里有一句值得注意：

> 每阶段停下请你确认再往下走。面向社会科学研究，因果假设由你把握，它不从数据里自动学结构。

也就是说它是**交互式**的技能，六个阶段各自停下来等用户确认，不会一口气跑完。这跟分子对接、绘图那类一次调用出结果的技能不同，用的时候要预期会有多轮对话。

六个 concepts 文件是识别分析的理论基础：`six_step_algorithm.md` 是 Shrier & Platt 的审查算法（用来系统检查文献里的调整变量选得对不对），`d_separation.md` 是 Greenland 的充分性规则，`colliders.md` 与 `selection_bias.md` 讲两类最容易搞错的偏倚。**按「调整变量里有没有对撞变量」这个示例任务来看，它最实用的地方恰恰是审别人已经做过的分析**，而不是只画自己的图。

## 五、验证

- 14 个文件 md5 全部一致
- `skills_from_disk()` 扫到 112 个技能，`dag-development` 摘要是 `Develop causal diagrams (DAGs) from social-science research questions and literature…`（取的是 frontmatter 的 description，上批修的摘要逻辑在这里正常生效）
- `seed()` 写入 938 条，`list_catalog(kind='skill')` 112 条，`dag-development` 学科为社会科学与经济
- 135 项测试全过（新增 3 项）

新增的 3 项：

- `test_dag_skill_installed`：12 个文件逐个存在；`SKILL.md` 里的 `phases/...` 与 `phase1-identification.md` 里的 `concepts/...` 都要能在文件系统里找到
- `test_skill_discipline_not_all_generic`：通用占比必须低于 90%，防止分类规则退化成全通用
- `test_skill_discipline_helper_directly`：先专后泛的顺序正确，`clinical-dag-helper` 归医学

## 六、使用前提

这个技能不依赖外部二进制。Mermaid 出图需要 `mmdc`（mermaid-cli，Node 包），R 出图需要 `ggdag`，Python 出图需要 `networkx`。三者选其一即可。

本机现有条件：Node 装了（`node` 在可用列表里），`ggdag` 属 R 包本机无 R，`networkx` 在 Python 侧未装。**如果要在本机出图，Mermaid 那条路最短**——装个 `@mermaid-js/mermaid-cli` 就能用，不用装 R。
