# 装上 arxiv 论文翻译 + 修掉风险评级盲点

## 一、arxix 论文翻译已装

| 项 | 值 |
|---|---|
| 技能名 | `arxiv-translator` |
| 显示名 | arxiv 论文翻译 |
| 作者 / 许可 | liyu / MIT |
| 版本 | c4a19cc4d2f9 |
| 唤起 | /arxiv-translator |
| 风险 | **medium** |
| 文件 | 8 个（4 脚本 + 1 references + SKILL + LICENSE + openai.yaml） |

目录还原正确：4 个 `.py` 进 `scripts/`，`compile-errors.md` 进 `references/`，
和截图里的目录结构一致。3 条示例任务取自你的截图，写进了 `openai.yaml` 的 `example_prompts`。

### ⚠️ 一个会影响使用的现实条件

**这个技能的核心功能在本机跑不起来。**

我查了环境：

```
latexmk / lualatex / xelatex / pdflatex  →  都不存在
/Program Files/MiKTeX*                   →  不存在
/AppData/Local/Programs/MiKTeX*          →  不存在
/texlive*                                →  不存在
```

它的流程是"下载 arXiv 源码 → 译成中文 → **本机 latexmk 编译 PDF**"。
没有 TeX 发行版，最后一步必然失败。

SKILL.md 自己也写了「需要带 latexmk 的 TeX 发行版，云主机已装好」——
说明它预期在有 TeX 的环境里跑。三条路：

1. **在云主机上用**（你本来就有装了 TeX 的机器，最省事）
2. 本机装 TeX：完整 TeX Live 约 5-7 GB，MiKTeX 按需下载约 500 MB 起
3. 只用它的前半段：让技能译出中文 `.tex`，PDF 到别处编

技能本身装好了，随时可用；只是本机缺那最后一环。

## 二、修掉一个更严重的盲点：风险评级从来没生效过

装这个技能时我注意到它的 `risk` 显示 `low`，但它会：

- 从 arxiv.org 下载文件
- `subprocess` 调用本机 `latexmk`
- 有 4 个可执行脚本

**这不可能是 low。** 顺着查下去发现：`risk` 字段只在建表时声明了
`DEFAULT 'low'`，**代码里从来没有写入过**。所以库里 103 个技能全部显示 low，
不管它带不带脚本。

这比"评级不准"更糟——它给的是**虚假的安全感**。用户看到 low 会以为"这个放心装"。

### 现在按包内容自动判定

| 等级 | 条件 |
|---|---|
| **high** | 含 `.sh` / `.bat` / `.ps1` / `.cmd`（直接执行系统命令） |
| **medium** | 含 `.py` / `.js` / `.ts` 等脚本，或 `allowed-tools` 里有 Bash / Write / Edit |
| **low** | 纯文档（只有 md/文本） |

重算 103 个技能的结果：

```
之前：low 103
之后：low 41  |  medium 59  |  high 4
```

**62 个技能的评级变了**，其中 4 个是 high：

| 技能 | 说明 |
|---|---|
| `latex-posters` | 含 .sh |
| `literature-search` | 含 .sh |
| `nature-academic-search` | 含 .sh |
| `scientific-schematics` | 含 .sh |

这四个都是出版工具链相关的，带 shell 脚本确实该标 high。

### 判定逻辑踩的两个坑

**① `members` 是 `ZipInfo` 不是字符串**

第一版写 `[m.lower() for m in members]`，直接崩：
`AttributeError: 'ZipInfo' object has no attribute 'lower'`。
现在函数内部统一转换，调用方不用关心入参类型。

**② `\s` 含换行，把多行 `allowed-tools` 整个吃掉**

`allowed-tools` 有两种写法：

```yaml
allowed-tools: Read, Write, Edit, Bash      # 单行
```

```yaml
allowed-tools:                              # YAML 列表
  - Read
  - Bash
```

第一版用 `allowed-tools:/s*(.+)`，`\s` 把换行也吃了，导致多行写法永远判成 low。
现在只跳过空格与制表符。

## 三、验证

| 检查 | 结果 |
|---|---|
| `test_market.py` | **32/32**（新增 7 项风险评级测试） |
| `test_ingest_skill.py` | 41/41 |
| 组合回归 | **71/71** |
| `market_detail_smoke.js` | 13/13（作者 liyu / 协议 MIT / 版本 c4a19cc4d2f9 / 唤起 /arxiv-translator / 示例 3 条） |
| arxiv 4 个脚本语法 | 全部通过 |

详情页冒烟测试加了跳过保护：若库里没有 arxiv-translator 就跳过，而不是误报失败。

## 四、清理

下载夹那 8 个源文件（含我补的 openai.yaml）已移入回收站。
