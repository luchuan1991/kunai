# 安装学术稿降 AI 味技能（bahayonghang · MIT）并清理下载

日期：2026-12-07
落位：`skills/humanizer-paper/`

## 一、安装结果

```
skills/humanizer-paper/
├── SKILL.md
├── LICENSE.txt
├── openai.yaml              市场展示元数据（本次新写）
├── references/
│   ├── zh-dissertation.md    中文学位论文规则（GB/T 15834、15835）
│   ├── en-journal.md         英文期刊稿规则
│   └── ai-tells-academic.md  33 条 AI 写作迹象 + 5 条学术专属（23.6 KB）
├── scripts/
│   └── polish_lint.py        可量化痕迹的检查脚本
├── tests/
│   └── test_polish_lint.py   6 项单元测试
└── evals/
    └── evals.json            技能自带评测用例
```

8 个文件 md5 与下载源一致。

## 二、四个目录并列，这次不是两三个

前面几个技能结构各不相同（scripts+references / phases+concepts / 仅 references / 平铺），这次是四目录并列：`references/`、`scripts/`、`tests/`、`evals/`。

SKILL.md 里只显式引用了 4 个文件（3 篇 references + 1 个脚本），`tests/` 和 `evals/` 在正文里没提。但截图目录树明确显示这两个目录，而且 `test_polish_lint.py` 与 `evals.json` 就是对应的内容——所以按截图放，不按"SKILL.md 没提就不放"。

## 三、自带 6 项测试，跑通了

```
6 passed in 0.44s
```

没装 pytest 依赖问题，用的是项目 venv。这 6 项守的是 lint 的判据本身——比如破折号识别、几字+逗号短连接检测。脚本错了会误报，这份测试就是防线。

## 四、实跑两种语言，都点的准

### 中文（zh-dissertation）

输入一段刻意写满 AI 痕迹的文字（破折号、首先其次最后、重要意义、综上所述），输出：

```
- em dash (—): 1
- AI high-frequency words: 2
    '重要意义' / '综上所述'
- 几字+逗号 short connectors: 4
    '首先，' '其次，' '最后，' '综上所述，'
- mean length: 18.83  stdev: 12.89
- low burstiness: False
- over-long (> 28 字): 1 (16.7%)
```

### 英文（en-journal）

输入一段典型的 AI 腔英文（underscore / pivotal / moreover / robust / furthermore）：

```
- AI high-frequency words: 6
    'underscore' 'pivotal' 'moreover' 'robust' 'furthermore' +1
- sentences: 4  mean length: 11.75  stdev: 2.5
- low burstiness: True
```

**`low burstiness: True` 这个判断值得注意。** 英文那段的句长都在 9-15 词之间，标准差只有 2.5——读起来"太均匀"，这正是 AI 生成的典型特征。中文那段的 stdev 是 12.89，长短交错，所以判 False。这个指标比词表更靠得住，因为改词容易，改句长节奏难。

## 五、设计上最好的一点：它说自己是 reporter

脚本输出的最后一行：

> Reporter only: this maps quantifiable tells; the rewrite stays with the model, guided by references/. Judge by clusters, not single hits.

`--help` 里也写明 "A reporter, not a gate"，退出码恒为 0，从不改原文。

这个设计是对的，理由有三：

1. **单点命中不能当判据。** 破折号本身不是 AI 痕迹，人也会用；只有破折号 + 短连接 + 高频词 + 句长均匀**同时出现**才说明问题。脚本自己都说 "Judge by clusters, not single hits"。
2. **它不改稿。** 改写要靠 Agent 读 references 里的 33 条规则来做，脚本只管数数。这避免了"机械替换同义词"那种最糟的降 AI 做法。
3. **不生成假引用。** SKILL.md 写明「只引用你提供的文献，不帮你生成稿规避 AI 检测」——后半句很重要，市面上不少工具是教人怎么骗过检测器，这个不是。

## 六、学科归到人文学科

原名 `humanizer-paper`，关键词表里没命中，落「通用」。补了 `humanizer`、`academic-writ`、`paper-polish`、`writing` 四个词，归到人文学科。

`writing` 这个词覆盖面广，一次拉进来 11 个：`academic-writer`、`chinese-thesis-workbench`、`humanizer`、`literature-review`、`ml-paper-writing`、`paper-polishing`、`scientific-writing`、`nature-writing`、`evidence-based-writing-guard`、`hypothesis-generation`。

逐个看了，都是学术写作类，归一类是对的不是误伤。测试里额外断言医学生信类（`molecular-docking`、`experimental-design`、`dag-development`）没被带跑。

## 七、验证

- 8 个文件 md5 一致
- 自带 6 项测试通过
- 中英文各实跑一次，检出结果与预期一致
- 156 项 webapp 测试全过（新增 4 项）
- `seed()` 写入 945 条，`list_catalog(kind='skill')` 117 条
- 下载 8 个文件已删除（核对 8/8），临时目录已清理

## 八、和你已有技能的关系

你已经装过 `academic-aigc-zh`（中文论文降 AIGC）。两个的区别：

| | academic-aigc-zh | humanizer-paper |
|---|---|---|
| 侧重 | 降 AI 率、改检测标记段落、跨平台改写 | 按 33 条 wiki 规则 + 5 条学术专属逐条判 |
| 语言 | 中文 | 中文 + 英文 |
| 有无可量化脚本 | 无 | 有 `polish_lint.py` |
| 交付物 | 改后的段落 | 初稿 + 残留痕迹清单 + 终稿 + 修改说明 |

**不是替代关系。** humanizer-paper 的强项是「有据可查」——33 条规则来自维基百科的「AI 写作迹象」条目，逐条判断保留还是校准，还出残留痕迹清单。写学位论文或期刊稿时，这份清单比"我通读改了一遍"更能说明做了什么。

对你尤其有用的一点：它明确**保留限定语**。医学论文里的 "may"、"可能"、"提示" 这类限定是科学性的一部分，很多降 AI 工具会把它们一并删掉，反而让表述过度肯定。这个技能把限定语列为「保留不删」，方法部分的被动语态也保留——这两条恰好是医学论文最容易被降 AI 工具改坏的地方。
