# 把 academic-aigc-zh 装进 kunai 技能市场

## 一、现状：还差一个文件

你用到的 25 个文件已经核对完，包结构也能完整还原。**但 `SKILL.md` 第 57 行引用的
`references/local/academic-style/positive-style-academic.md` 不在下载内容里。**

检查器现在会明确报出来：

```
可打包文件：25
哈希一致：  4
哈希不符：  3
引用断裂：  1
    references/local/academic-style/positive-style-academic.md
结论：还缺东西
```

### 这个文件多重要

只在「需要处理套话或语体时」才读它（`SKILL.md` 第 57 行）。主流程——读报告、
固定事实、逐段改写、核对数据引文——**不依赖它**。所以缺了是降级，不是不可用。

但既然你选了「补齐后再装」，那就等你把文件放好。

## 二、你补齐后，一条命令搞定

```bash
cd /d/kunai/BaiduSyncdisk

# 只检查（不动任何文件）
python scripts/build_skill_pack.py --src "C:/Users/rd14-stu122/Downloads" --check

# 补齐后：打包 + 直接入库到技能市场（状态 uploaded，仍需审核）
python scripts/build_skill_pack.py \
  --src "C:/Users/rd14-stu122/Downloads" \
  --extra "C:/Users/rd14-stu122/Downloads/positive-style-academic.md" \
  --ingest
```

`--extra` 支持把文件放在任意目录，脚本按文件名认领并放到正确位置。

## 三、为什么需要脚本，不能手工搬

下载目录里的文件是**平铺**的，而且：

1. **5 个 `NOTICE` 文件名一样**（`NOTICE`、`NOTICE (1)` ~ `NOTICE (4)`），
   分别属于 5 个不同模块。手工 rename 必然错位——而错位意味着许可证归属写错。
2. **4 个脚本是 `.crdownload`**（Chrome 未完成的下载后缀）。文件名里没有
   脚本名，只能靠内容识别：

| 平铺文件 | 内容特征 | 目标名 |
|---|---|---|
| `未确认 734042.crdownload` | 哈希与 manifest 一致 | `scripts/scan_style.py` |
| `未确认 637731.crdownload` | `--before/--after/--terms` | `scripts/check_revision.py` |
| `未确认 445838.crdownload` | `Compare verified report values` | `scripts/compare_reports.py` |
| `未确认 431528.crdownload` | `Build an offline ... review report` | `scripts/render_review_report.py` |

3. **目录结构只存在于 `resource-manifest.json` 里**，靠文件名猜不出
   `references/local/<module>/` 这种层级。

## 四、脚本做的三项校验

| 校验 | 查什么 | 为什么 |
|---|---|---|
| **哈希** | 每个文件与 manifest 记录的 sha256 对比 | 4 个对上、3 个不符 |
| **引用闭合** | `SKILL.md` 里每个 `](...)` 都要能落到包里 | 缺一个就是"点开 404" |
| **脚本可编译** | 4 个 py 过 `ast.parse` | `.crdownload` 可能是截断的 |

### 3 个哈希不符的文件，按你的决定使用当前版本

```
references/local/academic-style/protected-spans.md
references/local/report-editing/report-editing.md
references/local/chinese-style/chinese-style.md
```

这三个内容完整、结构自洽（`../../resource-manifest.json` 等相对引用都正确），
只是与 manifest 记录的版本不同。可能是更新版，也可能本地改过。

**这不影响可用**，但你应该知道：你装进去的不是 manifest 记录的那一版。
如果之后发现行为与预期不符，先查这三个文件。

## 五、打包结果长什么样

```
academic-aigc-zh/
├── SKILL.md                    入口
├── openai.yaml                 界面元数据（display_name: 中文论文降 AIGC）
├── LICENSE.txt                 上游未声明许可，此处为说明
├── assets/                     icon.svg、style-patterns.json、rewrite-examples.json
├── references/
│   ├── rewrite-rules.md        改写规则
│   ├── report-workflow.md      检测报告与复测
│   ├── review-delivery.md      交付清单
│   ├── sources.md              来源
│   ├── resource-manifest.json  上游项目与哈希清单
│   └── local/                  五个模块，各自带 NOTICE（MIT）
│       ├── academic-style/     protected-spans.md、positive-style-academic.md、NOTICE
│       ├── paragraph-rewrite/  paragraph-rewrite.md、NOTICE
│       ├── report-editing/     report-editing.md、NOTICE
│       ├── chinese-style/      chinese-style.md、NOTICE
│       └── fidelity-review/    reverse-audit.md、NOTICE
└── scripts/                    4 个离线脚本
```

实测：26 个文件、50 KB，10 个 md + 4 个 py 齐全，**4 个脚本 `--help` 全部正常**。

## 六、入库后的状态

用占位文件实测过完整链路：

```
入库名: academic-aigc-zh
显示名: 中文论文降 AIGC     ← 取 openai.yaml 的 display_name
状态:   uploaded（待审核）
```

- 市场里**只有你自己和管理员看得到**，审核通过后才对所有人可见；
- 装上之后在实验室能直接调用 `/academic-aigc-zh`；
- 展示名取自 `openai.yaml`——顺带修了市场的一个疏漏：原来只读 `SKILL.md`
  的 `name`（是英文 slug），中文技能会显示成一串英文。

## 七、两件要提醒你的事

**① 许可状态。** `LICENSE.txt` 写明：上游仓库 `SoMic520/academic-aigc-zh`
**没有声明许可证**（无 LICENSE、README 也无陈述）。内部 5 个模块来自 MIT 项目，
NOTICE 齐全。这意味着：

- 你自己用、团队内部用：没问题；
- 放进**公开市场**给别人下载：严格说缺少授权依据。

如果要在公开市场开放，建议先联系作者取得授权，或只在团队内可见
（市场已有可见性控制，改 `approved` 状态时可以选择不公开上架）。

**② 这个技能的定位。** 它的目标函数是"降低 AIGC 检测比例"，属于**工具**，
不涉及学术判断。但它改写的是**要投稿的论文正文**。建议实际使用时的边界：

- 改写后必须逐项核对数据、引文、统计量有没有被改动（技能本身有
  `check_revision.py` 做这件事，`--before --after --terms`）；
- 期刊明确禁止 AI 辅助写作的，不要用；
- 技能自己也写了「不谈检测、只求读着自然」是另一个技能（`qu-ai-wei`）的定位——
  说明作者也在意这个区别。

## 八、还有一种更快的做法

如果你不想等文件补齐，也可以**先装一个"不含该模块"的版本**：

```bash
# 临时方案：跳过缺失项打包（脚本会警告但继续）
# 需要手动把 verify 的 ok 判断放宽，或直接用 --extra 传一个占位说明文件
```

我不建议这么做——技能里会有一条指向不存在文件的链接，用户点进去看到空白，
比没有这个技能更让人困惑。等文件到了再装，只差你一次下载。
