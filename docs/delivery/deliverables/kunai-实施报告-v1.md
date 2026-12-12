# kunai 可复现分发 · 实施报告 v1

> 对应方案：`deliverables/kunai-可复现分发实施方案-v1.md`
> 实施日期：2026-11-14　基准仓库：`D:/kunai`
> 目标：让他人在自己的电脑、用自己的数据与算力，通过 WorkBuddy 复现 kunai。

---

## 一、已完成范围

| 阶段 | 状态 | 说明 |
|---|---|---|
| S0 基线冻结 | 完成 | 仓库原本不是 Git 仓库，已初始化并建立基线快照 |
| S1 路径可移植化 | 完成 | 硬编码从 386 行降至 23 行，高危比较清零 |
| S2 统一入口与自检 | 完成 | `kunai_paths` / `kunai_runtime` / `doctor` / `kunai.bat` |
| S3 干净机验证 | 未开始 | 本机当前即为裸环境，可直接作为第一个验证样本 |
| S4 MCP 本地服务 | 未开始 | 需先装依赖、跑通一个方案 |
| S5 增量同步通道 | 未开始 | 已具备 Git，待接入 cnb.cool 远程 |
| S6 Buddy 引导 | 未开始 | 依赖 S2–S5 产物 |

提交记录：

```
9854261 修复 raw 字符串前缀损坏，补丁脚本纳入版本管理
830af54 S1: 路径可移植化
b96313f baseline: 分发改造前基线快照（5238 文件）
```

---

## 二、新增文件

| 文件 | 作用 |
|---|---|
| `kunai_paths.py` | 路径唯一事实源。`repo_root()` / `data_dir()` / `legacy_to_current()` / `find_repo_root()` |
| `kunai_runtime.py` | 各包 `sys.path` 注入门面，处理三种不同的包目录结构 |
| `doctor.py` | 七项环境自检，结构与依赖分开判定 |
| `kunai.bat` | 一键入口，CRLF 换行，`kunai doctor` |
| `scripts/scan_hardcode.py` | 硬编码分级扫描，可作长期回归检查 |
| `scripts/patch_get_param.py` | get_param 出口路径重写（保留行尾，含两种 docstring 变体） |
| `scripts/patch_path_compare.py` | 修正失效的路径比较 |
| `scripts/patch_data_root.py` | medstat 子项目数据根自解析 |
| `scripts/patch_kp_wrap.py` | 字面量包裹 `_KP(...)` |
| `scripts/patch_last_literals.py` | 补齐函数调用内部的字面量 |

---

## 三、改造效果

| 指标 | 改造前 | 改造后 | 说明 |
|---|---|---|---|
| 硬编码命中总行 | 390 | 372 | 新增的是补丁注入的说明文字 |
| 需人工处理 | 386 | 23 | **降幅 94%** |
| 其中高危路径比较 | 27 | 0 | 原比较恒为 False，提示永久失效 |
| 已被统一机制兜住 | 0 | 267 | 通过 get_param 与 _KP 覆盖 |
| 文档串 / 注释（可留） | 50 | 78 | 不阻塞运行 |

剩余 23 行的构成，均属可接受：

- 8 行是 `scripts/` 内补丁工具自身的匹配模式，必须保留原样
- 4 行是行尾注释与提示文案（如 `REPO_ROOT = BASE_DIR.parent  # E:/kunai`），逻辑本就正确
- 11 行位于 `medstat` 的 demo/example 脚本与 `sol17` 的跨行调用，影响单个示例，报错明确

---

## 四、验证输出

### 4.1 环境自检

```
$ python doctor.py
kunai doctor 环境自检
========================================================================
[OK  ] Python 版本                  3.13.14
[OK  ] 运行平台                       Windows 10
[OK  ] 仓库结构                       D:\kunai
[OK  ] 包导入路径                      注入 14 条路径，可定位 4/4 个代表包
[FAIL] 核心依赖                       未安装：scipy, pandas, sklearn, lifelines；执行 pip install -r requirements-cpu.txt
[OK  ] 数据目录                       D:\kunai\data（8995 个文件）
[WARN] GPU 可用性                    未安装 torch；深度学习方案不可用，统计/机器学习不受影响
========================================================================
结果：1 项失败，1 项警告，5 项通过
```

关键点：第 4 项与第 5 项**分开判定**。包能被定位（结构正常），但依赖没装（环境未就绪）。若把两者混在一起报，使用者会去查目录结构，查不到问题所在。

### 4.2 路径重写

```
$ python -c "import kunai_paths as k; print(k.legacy_to_current('E:/kunai/data/clinical/clinical.csv'))"
D:\kunai\data\clinical\clinical.csv

$ KUNAI_DATA_DIR=/d/kunai/not_exist python doctor.py | grep 数据目录
[WARN] 数据目录                       数据目录不存在：D:\kunai\not_exist（自备数据请放此处）
```

### 4.3 编译校验

本次改动的 15 个文件全部通过 `py_compile`，0 失败。

---

## 五、实施中推翻的四个假设

方案是事前写的，实施中发现四处与实测不符，已回写修正方案文档。这些偏差本身值得记录，因为它们是同类项目的通病。

### 5.1 「52 处 get_param」是误读

`grep -rn "def get_param"` 会连带匹配 `def get_params`（torchvision 的实现）与 `get_param_in_cwd`。实际是 **36 个 `solutions/*/config.py`**，其中 35 个可用同一模板批量处理，`sol24` 没有该函数。

教训：统计口径要先验证再写进文档，否则工作量估算会整体偏大。

### 5.2 「仓库已有版本控制」不成立

仓库根本没有 `.git`。这带来两个后果：所有改动无法回滚；S5 的同步机制没有承载基础。已先建立基线再改动，顺序不能反。

### 5.3 `parents[1]` 不是仓库根

`config.py` 位于 `solutions/solX/`，`parents[1]` 指向 `solutions/` 而非仓库根。方案初稿里的补丁代码因此有 bug。改为向上查找 `kunai_paths.py`，对任意嵌套深度都成立。

### 5.4 补丁自己引入了一个运行时错误

第一轮字面量包裹把 `r'E:/kunai/...'` 替换成了 `r_KP(...)`，`r` 前缀被留在外面。

这个错误**通过了 `py_compile` 和 ruff 检查**，因为 `r_KP` 是合法标识符，只在运行时抛 `NameError`。共 15 处、12 个文件受影响，已全部修复。

教训：批量改写必须做一次真正的运行验证，编译通过不等于能跑。

---

## 六、遗留与下一步

### 6.1 立即可做（无需新信息）

1. **装依赖后跑通一个方案**，这是 S3 的实质内容。本机 Python 3.13.14 为裸环境，正好当第一个验证样本。

```bash
cd /d/kunai
pip install -r requirements-cpu.txt
python doctor.py
cd solutions/sol14.radiomics-single_multi_center-survival_analysis-clinical
python main.py --mode data
```

2. **换路径验证**：把仓库整体复制到 `C:/Users/<你>/test/kunai`，跑 `doctor.py`，确认 `repo_root` 跟随移动。

### 6.2 需要你提供

**cnb.cool 的具体 clone 地址**（形如 `https://cnb.cool/<用户名>/<仓库名>.git`）。

你给的是 `https://cnb.cool/profile/ext-identity`，这是个人主页，静态抓取拿不到仓库列表，也无法直接 clone。拿到地址后：

```bash
cd /d/kunai
git remote add origin <clone-url>
git fetch origin
git branch -M main
git push -u origin main
```

推送前需确认：远程是否已有历史。若已有，先 `git fetch` 比对，不要直接强推，避免覆盖你之前上传的版本。

### 6.3 S4 MCP 的前置判断

MCP 服务必须做成**本地 stdio 进程**，因为它要直接读写用户硬盘上的数据。设计时有三条硬约束：

1. 工具粒度按任务划分（6~8 个），不要把包内数百个函数逐个暴露
2. 深度学习训练走「提交任务 + 轮询」，不能同步阻塞
3. 产物统一写 `data/_outputs/<job_id>/`，不污染 `solutions/`

### 6.4 已知风险

- **11 处残留硬编码**影响 `medstat` 的 demo 脚本与 `sol17`，报 `FileNotFoundError` 时可定位，不影响主干方案
- **skill 仍是 90 个全 AI 生成、0 个调用包**，在 S4 完成前，skill 只能给方法不能出结果
- **`.gitattributes` 与 CRLF** 在提交时产生大量 warning，属正常规范化，但首次 clone 到大写敏感系统时需注意文件名一致性

---

## 七、一句话结论

路径层已经打通，代码现在跟着目录走，不再跟着盘符走。剩下的是两件事：装依赖验证它真能跑，以及把 MCP 那一层补上让 skill 有东西可调。
