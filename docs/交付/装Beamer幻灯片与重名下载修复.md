# 装 Beamer 幻灯片 + 修一个会让你装不上的 bug

## 一、先说你这次差点装不上的原因

文件名是 **`SKILL (1).md`** —— 浏览器在目标文件已存在时自动加的序号。

我的工具直接报：

```
没有找到技能包（需要 SKILL.md）。
```

**这是可用性缺陷**：你每多下载一次同名文件，就会被浏览器改名，工具就不认了。
这不是偶发——只要下载过一次同名文件，第二次必然中招。

已修：兼容 `SKILL (1).md`、`SKILL (12).md`、`SKILL_2.md`、`SKILL-3.md` 四种写法。

### 修的边界（这一条很关键）

**NOTICE 系列故意不做归一化。**

```
一个技能可以有多个 NOTICE（各模块自带各自的许可）
把它们都折成 NOTICE → 互相覆盖 → 合规信息丢失
```

所以规则是：

| 文件 | 是否去重后缀 | 原因 |
|---|---|---|
| `SKILL (1).md` | ✓ | 一个技能只有一个 SKILL.md，重名必是下载造成 |
| `LICENSE (1).txt` | ✓ | 同上 |
| `NOTICE` / `NOTICE (1)` | ✗ | **多个是合法的**，折成一个会丢许可 |

顺带处理另一个易错点：`v2-report.md` 中间的数字是版本号，**不能**被当成后缀去掉。

## 二、Beamer 幻灯片已装

| 项 | 值 |
|---|---|
| 技能名 | `beamer` |
| 显示名 | Beamer 幻灯片 |
| 作者 / 协议 | **Noi1r** / MIT |
| 版本 | 86cea1f11de4 |
| 唤起 | /beamer |
| 风险 | **medium**（自动判定：`allowed-tools` 含 Bash） |
| 文件 | 3 个 |

三处细节以文件为准，不以截图为准：

1. **作者是 `Noi1r`（数字 1）**，截图看着像大写 `I`。文件里写的是
   `Copyright (c) 2026 Noi1r`，这里以文件为准。
2. **版本 `86cea1f11de4`** 是截图里的，自动提取拿不到（frontmatter 没有 version），已手工补。
3. **风险 medium 是自动判出来的**，不是我手填的——`allowed-tools` 里有 Bash，
   意味着它能执行 shell 命令。

## 三、这个技能也需要 TeX，本机同样缺

和上一个 arxiv 翻译一样，它要 **XeLaTeX** 编译（SKILL.md 明确写了「XeLaTeX only, never pdflatex」）。

我查了环境：

| 条件 | 状态 |
|---|---|
| XeLaTeX / TeX 发行版 | **缺** |
| 中文字体 | **够用**（本机 14 个：微软雅黑 msyh、黑体 simhei、宋体 simsun） |

SKILL.md 默认指定 `Noto Serif CJK SC` / `Noto Sans CJK SC`，本机没有。
但这不是问题——把 `\setCJKmainfont` 改成 `SimHei` 或 `SimSun` 即可，字体链不用另装。

**结论：只缺 TeX 这一环，装了就能用。**

## 四、验证

| 检查 | 结果 |
|---|---|
| `test_ingest_skill.py` | **49/49**（新增 8 项重名后缀测试） |
| `test_market.py` | 32/32 |
| 组合回归 | **81/81** |
| 详情页接口 | 标题/作者/协议/版本/唤起/风险/示例 全部正确 |

新增测试里两条最重要的：

- `test_notice_not_deduped` —— 保证多个 NOTICE 不被折成一个
- `test_dedup_base` —— 保证 `v2-report.md` 中间的版本号不被误删

## 五、清理

下载夹那 3 个文件（含我补的 openai.yaml）已移入回收站。
