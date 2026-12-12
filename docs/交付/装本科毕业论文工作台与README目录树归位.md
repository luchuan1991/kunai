# 装「本科毕业论文工作台」+ 让 README 目录树成为归位依据

这个技能 44 个文件、5 层目录，而且 SKILL.md **对其中一半文件只字未提**。
装它的过程逼出一个更根本的改进：**读 README 的目录树**，而不是靠猜引用。

## 一、装上结果

| 项 | 值 |
|---|---|
| 技能名 | `chinese-thesis-workbench` |
| 显示名 | 本科毕业论文工作台 |
| 作者 / 协议 | Zyhsec / MIT |
| 版本 | 86a5d1f459d7 |
| 唤起 | /chinese-thesis-workbench |
| 风险 | medium（自动判定：带 .py） |
| 文件 | **44 个** |

目录结构：

```
(根)        5 个   README.md、01-本科论文标准化最佳实践.md、02-公开标准与高校规范来源.md …
references/ 20 个  delivery/ evidence/ standards/ workflow/ writing/ 五个子目录
templates/  9 个   standard-profile、thesis-ai-spec、ai-review-rubric …
drawio/     6 个   系统架构、ER、时序、算法流程等图模板
scripts/    3 个   docx/ review/ workspace/
```

**与截图有一处不同**：截图显示 `assets/` 和 `tests/`，实际是 `templates/` 和 `drawio/`。
我以 **README 的目录树**为准——那是作者亲手写的，且与文件内容吻合
（`.drawio` 确实是图模板，不是测试样本）。截图那个面板可能按上传方式做了折叠。

## 二、核心改进：读 README 的目录树

### 为什么必须这么做

这个技能的 SKILL.md 引用了 26 个路径，但**只覆盖了一半文件**：

```
templates/ 9 个   → SKILL.md 一个都没提
drawio/    6 个   → 完全没提
根目录 3 个文档   → 没提
```

靠"抓 SKILL.md 的引用"永远认不出这些。而 README 里有一段：

```text
thesis-ai-standard/
  README.md
  01-本科论文标准化最佳实践.md
  templates/
    standard-profile.yaml
    ai-review-rubric.json
  drawio/
    system-architecture-template.drawio
```

按缩进还原层级就能得到全部路径。**依据是作者写下的结构，比猜准得多。**

### 踩的三个坑

**① 只取"项数最多的那块"会选错**

README 里有**两棵**树：资源包树、运行时目录树（`paper-context/`）。
第一版取"项数最多"的，结果选中了运行时树——它项数更多，把真正的资源树整个挤掉，
最后解析出 0 项。

改为**合并所有树**。

**② `drawio/` 不在已知目录清单里**

解析出 `templates/` 的 9 个，`.drawio` 的 6 个全丢。补进 `PACKAGE_DIRS`。

**③ 根层文件被当成"没有目录"跳过**

`README.md`、`01-xxx.md` 在树里是根层，`len(parts)==1` 时被 `continue` 掉。
现在按根放。

## 三、另外两个修复

### ④ 部署路径截后缀，而不是整条丢弃

SKILL.md 里唯一的引用写法是：

```
python3 ~/.clawsgo/skills/chinese-thesis-workbench/scripts/workspace/init_thesis_workspace.py .
```

上一轮我加了"排除部署路径"的规则，**排得太干净**——这条被整条丢弃，
导致 `init_thesis_workspace.py` 谁都认领不到，最后被漏掉。

现在从里面截出后缀 `scripts/workspace/init_thesis_workspace.py`，
既不会把文件塞进 `.clawsgo/`，也不会丢文件。

### ⑤ 未被引用的资料按内容认领

剩下 3 个 md 在 SKILL.md 里完全没有引用：
`quality-gates.md`、`final-delivery-check.md`、`reference-selection.md`。

两条判据：

| 判据 | 适用 |
|---|---|
| 正文提到技能名 ≥2 次 | 前两个（都写了 `chinese-thesis`） |
| 命中技能名的 ≥2 个主题词 | 第三个（只写 "Chinese undergraduate thesis"） |

主题词从技能名分词得来：`chinese-thesis-workbench` → `chinese`/`thesis`/`workbench`
（`workbench` 这类泛词排除）。命中 2 个才认领，**宁可留疑问也不乱抢**。

## 四、验证

| 检查 | 结果 |
|---|---|
| `test_ingest_skill.py` | **63/63**（56 → 63） |
| `test_market.py` | 32/32 |
| 归位结果 | 44 个，**0 存疑** |
| 目录分布 | 根 5 / references 20 / templates 9 / drawio 6 / scripts 3 |
| 详情页接口 | 标题/作者/协议/版本/唤起/风险/示例 全对 |

新增的 7 项测试里最能防退化的：

- `test_readme_tree_merges_all_blocks` —— 多棵树不能只留最多的
- `test_deployment_path_yields_suffix_ref` —— 截后缀而不是丢弃
- `test_unrelated_md_not_claimed` —— 无关文件不能被硬抢

## 五、关于那 8 个 `.crdownload`

附件列表里有 8 个 `未确认 xxx.crdownload`，但扫描时**一个都不存在**了——
浏览器在文件列表生成后完成了下载并改名。

所以这次没有走 `sniff_crdownload` 那条路径。不过上一轮加的能力仍在，
真的遇到下载中断时会把内容完整的临时文件认出来，语法不全的不收。

## 六、清理

44 个源文件已全部移入回收站。
