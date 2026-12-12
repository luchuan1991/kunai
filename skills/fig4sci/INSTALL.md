# fig4sci · ima Copilot 安装说明

本 zip 是 **fig4sci** 技能的完整分发包，遵循 ima skill 规范：
顶层 `SKILL.md`（规则入口）+ `references/`（17 份规范）+ `packages/`（可执行的 Python 源码）。

## 一、导入步骤（PC 端，移动端不支持）

1. 打开 ima 电脑客户端 → 进入 **Copilot 对话**界面。
2. 右上角齿轮 → **copilot 设置** → **Skills 管理**。
3. 浮窗右上角 **「+」** → 选择本 zip 导入。
4. 导入后在「我的 Skills」列表确认技能名为 **fig4sci**，点击启用。
5. 直接描述需求即可触发，例如「用 fig4sci 画一张基金申请书技术路线图」。

> 若导入失败，可解压后只上传 `SKILL.md`（仅规则，能规范出图思路，但无法调用包内 CLI/API）。

## 二、这个包里有什么

| 路径 | 内容 | 作用 |
|---|---|---|
| `SKILL.md` | 规则入口（版本 3.2.0） | 何时触发、五条出图路径、API 速查、常见坑 |
| `references/` | 17 份规范文档 | 含新增 `roadmap.md`（技术路线图）；动笔前读 figure-contract |
| `packages/fig4sci/` | Python 包源码（v1.3.0） | 11+ API + 基金技术路线图、CLI、校验器、PDF 审计、5 类模板、**30 个可跑示例** |
| `packages/fig4sci-rmd/` | R 后端包源码（v1.0.0） | Rscript 探测、ggplot2 五模板、R 源码预检 |

## 三、依赖与环境（重要）

`SKILL.md` 里的命令路径按 kunai 工作区写成 `kunai/packages/fig4sci/...`。
在本 zip 内，对应的是 `packages/fig4sci/...`（即解压后的相对路径）。**路径需按你的实际环境调整。**

Python 侧依赖（建议 Python ≥ 3.10）：

```bash
pip install "numpy>=1.24" "scipy>=1.10" "matplotlib>=3.9,<3.10" "seaborn>=0.12" "python-dateutil>=2.8"
pip install -e packages/fig4sci          # 获得 fig4sci 命令与 import fig4sci
# 可选：R 后端
pip install -e packages/fig4sci-rmd
```

注意：
- **matplotlib 锁 3.9.x**，3.10+ 与 seaborn 0.13 冲突。
- 技术路线图为全中文，依赖系统中文字体（Microsoft YaHei/SimHei/Noto Sans CJK 任一）。
  `Roadmap` 会自动探测并启用；无需手动设字体。
- ima 沙盒若不允许 `pip install`，技能仍可作为「规范顾问」使用——AI 会按 references 生成
  符合出版标准的绘图代码，你在**自己的 Python 环境**里执行即可。
- R 后端需要系统安装 R（≥4.2）与 `ggplot2`/`patchwork`，本机无 R 时 `fig4sci-rmd` 会报依赖错误，
  不会静默用 Python 重画。

## 四、验证是否装好

```bash
fig4sci doctor                       # 期望：依赖/字体/示例/输出目录全部 OK
fig4sci list                         # 10 个示例 / 30 个脚本
fig4sci roadmap --demo imn           # 端到端出一张技术路线图
fig4sci run VIGIL                    # 复现上游示例
```

## 五、许可

CC BY-NC 4.0（署名-非商业性使用）：论文、教学、内部科研可自由使用；
**对外商业售卖或收费服务前须确认授权**。上游来源 figures4papers（Chen Liu, Yale）。

## 六、基金技术路线图（v3.2.0 新增能力）

```bash
fig4sci roadmap --demo imn                          # 内置 IMN 复刻（省自然基金 V5 图1）
fig4sci roadmap --spec my_roadmap.json --out figs/  # 自定义声明式 spec
```

节点用 grid 坐标声明（`Roadmap.add_node(row, col, colspan, kind)`），
类型 `data`/`process`/`model`/`output`/`decision`/`note` 决定配色；
`link(a, b)` 自动走方框边缘连箭头。中文字体自动选中 Microsoft YaHei/SimHei，无需手动设置。
整张图可用 `to_spec()` / `from_spec()` 存成 JSON 复现。规范见 `references/roadmap.md`。
