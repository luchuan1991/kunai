---
name: kunai-serving-line
description: 投稿交付能力线（5 个命令）的选型与避坑：环境与版本快照、产物清单、投稿素材体检、复现包打包、本地 HTTP 服务。触发词：投稿、交付、复现、复现包、环境快照、版本、Methods 软件段、产物清单、图号表号、投稿体检、dpi 检查、栏宽、文件命名、附录表、zip 打包、数据可用性声明、本地服务、REST 接口。
category: kunai-line
line: serving
version: 1.0.0
disable-model-invocation: false
---

# kunai-serving-line — 投稿交付能力线

**这条线是论文收尾的最后一道关。** 完整子命令与参数：`kunai-std serving --help`。

## 命令怎么敲（registry ≠ CLI）

`registry`（`kunai_std/core/registry.py`）登记的是**能力清单**，是唯一真相；
但 **CLI 只暴露其中一部分子命令**，个别能力的 CLI 名字还与 registry 不同。
照 registry 名直接敲 `kunai-std serving <名字>` **可能报未知命令**。

正确的做法：

1. **先看 CLI 实际有什么**：`kunai-std serving --help`（这是命令名的唯一权威）
2. **CLI 里没有的能力走 Python API**：
   ```python
   import kunai_std as ks
   ks.serving.<函数名>(...)      # 函数名见 registry 的 entry 字段
   ```
3. **不确定就走智能体**：让 `kunai-std agent plan "<你的问题>"` 给出建议工具。

本技能正文里用到的命令名取自 registry，**敲之前先在 `--help` 里确认一次**。

## 决策树

| 场景 | 入口 |
|---|---|
| 写 Methods 的"软件与版本"段 | `env` |
| 投前看"图有几个、多大、是不是 300 dpi" | `inventory` |
| 按期刊硬要求体检 | `precheck` |
| 打复现包给审稿人/读者 | `bundle` |
| 给前端/同事提供接口 | `本地服务` |

## 为什么每个都必要

**`env`（环境与版本快照）** —— 审稿人复算失败，八成是因为版本没写全（尤其 numpy/pandas
的默认行为差异）。它把能自动取到的都取出来，**取不到的显式写"未知"，不留空白**。

**`inventory`（产物清单）** —— 编号只是**建议**（正文里 Figure 1 由作者排，工具不猜叙事顺序），
但"图有几个、分别多大、是不是 300 dpi"必须先摆在一张表上。
否则投稿前一天才发现 Figure 4 是 150 dpi 就来不及重画。

**`precheck`（投稿素材体检）** —— 只报"投稿系统会卡住"的问题，**不评价审美**。
级别分三档：**高** = 会被退改或违反伦理要求，**中** = 排版容易返工，**低** = 建议但不影响录用。
检查项：dpi / 栏宽（默认单栏 85mm、双栏 170mm）/ 文件命名 / 附表标识符。

**`bundle`（复现包）** —— 包里放"别人拿到就能重跑"的最小集合：产物 + 参数 + 版本 + 复现步骤。

## 红线

1. **原始数据默认不打包。** 多数数据不能出院/再分发，README 里留出获取途径的位置，
   这比塞一个没人能合法使用的数据副本更符合数据可用性声明（Data Availability Statement）的要求。
2. **`precheck` 的"高"级问题必须清零才能投**，那是会被退改或违反伦理的。
3. **不要把 `inventory` 的建议编号当成最终图号** —— 正文叙事顺序由作者决定。
4. **本地服务只听 `127.0.0.1`、不做鉴权、读产物限制在本次运行目录内（拒绝 `..` 穿越）。**
   涉及患者数据时**不要直接开 `0.0.0.0`**；需要多人用时在前面加反向代理并做认证。
5. **执行走后台线程**，接口立即返回 `run_id`，前端轮询 `/api/runs/{run_id}` 看进度
   （同步等待会让长任务把浏览器拖到超时）。

## 投前清单

```
env        → 写进 Methods 软件段
inventory  → 确认图都 300 dpi、尺寸合规
precheck   → 高级问题清零
bundle     → 复现包（不含原始数据）
```

## 产出

- `env` → 表格（含 OS/Python/包版本/GPU/代码版本），直接对应 Methods 段
- `inventory` → 图表清单 + 建议编号 + 尺寸 DPI
- `precheck` → 三级问题清单
- `bundle` → zip（产物 + 参数 + 环境 + README）

## 什么时候不该用这条线

- 还在探索方法 → 先跑各能力线，产出稳定后再走这条线。
- 需要正式期刊格式排版（Word/LaTeX 模板） → 走 `latex-*` / `word-report-formatting` 类技能，
  本线只管素材合规与复现，不做排版。
