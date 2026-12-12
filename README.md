# kunai · 医学 AI 研究平台

供临床研究者使用的科研工作台，支持文献整理、统计分析、制图和研究记录。网站由 FastAPI 提供，浏览器端使用原生 JavaScript。

[主程序](webapp/README.md) · [前端开发](frontend/README.md) · [贡献指南](CONTRIBUTING.md) · [文档索引](docs/DOC_MAP.md)

---

## 一、30 秒上手

| 步骤 | 做什么 | 大概多久 |
|---|---|---|
| 1 | 双击 **`一键部署环境.bat`** | 首次 5–15 分钟（看网速） |
| 2 | 双击 **`更新并启动系统.bat`** | 10–30 秒 |
| 3 | 浏览器打开 `http://127.0.0.1:8000/` | 自动打开，不用手输 |

之后每次用，只需要第 2 步。默认端口为 8000。网站门户在 /portal.html，工作台在 /，启用强制登录时会先跳转门户。

**装在哪、装了什么都不用管**：部署脚本会在项目下建独立虚拟环境（`webapp\.venv`），不碰系统 Python，也不改注册表。卸载就是删目录。

---

## 二、它替你做什么

一条从数据到论文的完整链路，每一步都有对应的功能页：

| 你要做的事 | 平台里在哪 | 出来什么 |
|---|---|---|
| 数据检查与画像 | 科研工作台（传 CSV/Excel 自动跑） | 样本量、缺失、结局列识别、可选方案 |
| 统计分析与建模 | 临床统计（106 法）、机器学习 | 三线表、KM 曲线、Cox/logistic、ROC 与校准 |
| 影像组学 / 病理 | 影像组学、组学 | 特征提取、建模、影像-机制关联 |
| 机制解释 | 网络药理、靶点计算、富集、分子对接 | PPI 网络、通路富集、对接构象 |
| 出图 | 科研作图（217 张）、Figure 工作台 | 期刊规格图、示意图、投稿前图表体检 |
| 写作与复现 | 科研工作台、论文复现 | 方法段、结果段、审稿意见回应 |

**首页就是科研工作台**，不是目录页。你只要说清楚「手上有什么、想做出什么」，它会给出可执行的路线，你再决定走哪条。

---

## 三、科研工作台怎么用

**直接说话就行。** 下面的模式按钮（研究框架生成 / 机制分析 / 影像组学 …）是可选的，不选也能问；选中只是让输出更贴某个骨架，再点一次可以取消。

**传了数据会自动推荐。** 上传 CSV / Excel 后，平台先做一次确定性画像（样本量、数值列、缺失、随访时间与结局列），再给出可达标的方案：

```
这批数据能做什么        320 行 · 10 列 · 6 个数值列 · 含随访时间与结局
[ 生存分析  匹配 90%  4 步 ]   [ 临床描述统计  匹配 50%  3 步 ]
```

点一张卡片，会展开这条路线具体跑哪些分析、用到哪些工具（分析任务 / 方案 / 课程 / 工具包），以及还缺什么条件。确认后点「用这个方案继续」，链路会带进对话，后续每步都能在「运行记录」里回溯。

**工作流可以改。** 推荐的路线不是死的：链路里每一步都能删除、调整顺序、改名称，也能自己加步骤，存成「我的工作流」下次在首页直接点。存在浏览器本地，换机器用「导出全部」一次性带走，不传服务器。

---

## 四、环境要求

| 项 | 要求 | 说明 |
|---|---|---|
| 系统 | Windows 10 / 11（64 位） | 脚本是 `.bat` + PowerShell |
| Python | 3.10 及以上 | 没有也能装，部署脚本会提示下载地址 |
| 磁盘 | 8 GB 空闲 | 含依赖与中间结果；影像数据另算 |
| 网络 | 首次部署需联网 | 用国内镜像源，装完可离线跑 |
| 内存 | 8 GB 起 | 表格类分析够用；深度学习建议 16 GB + 独立显卡 |

Linux / macOS 用户：Python 部分跨平台，按第五节手动步骤操作即可（`.bat` 只服务 Windows）。

---

## 五、手动部署（开发者 / 服务器）

```bash
cd webapp
python -m venv .venv
.venv\Scripts\activate          # Linux/macOS: source .venv/bin/activate
pip install -U pip
pip install -e ".[stat,ml,imaging]"    # 按需加 dl / llm / chemistry
python run.py --port 8000
```

可选依赖组：

| 组 | 装什么 | 什么时候要 |
|---|---|---|
| `stat` | scipy / statsmodels / lifelines / matplotlib | 临床统计、生存分析 |
| `ml` | scikit-learn / xgboost / lightgbm | 机器学习建模 |
| `imaging` | SimpleITK / pydicom / opencv / scikit-image | 影像组学、DICOM 处理 |
| `dl` | torch / torchvision | 深度学习（CPU 版也能跑小模型） |
| `llm` | transformers | 本地大模型 |
| `chemistry` | rdkit / meeko / gemmi | 分子对接、ADMET |

昇腾 NPU（Linux 服务器）部署另见 [`docs/NPU_Linux复现手册.md`](docs/ops/NPU_Linux复现手册.md)。

---

## 六、目录结构

```
kunai/
├─ 一键部署环境.bat          ← 首次运行
├─ 更新并启动系统.bat        ← 每次运行
├─ env/                      ← 两个脚本的实现（PowerShell）
├─ backend/                  ← 后端入口（run.py 转发到 webapp）
├─ frontend/                 ← 前端壳与接口示例（desktop/，可被 Tauri 打包）
├─ webapp/                   ← 主程序：FastAPI 后端 + 无构建前端（同包分区，不物理拆）
│  ├─ app/                   ←   服务层：分析能力（统计/影像/组学/对接…）
│  ├─ static/                ←   界面层：前端（原生 JS，无 node 依赖）
│  ├─ content/tutorials/     ←   内容层：运行时读取的教学教程
│  ├─ scripts/               ←   教学脚本（按 6 模块组织）
│  ├─ var/                   ←   运行产物：上传、任务、日志（不进版本库）
│  └─ run.py                 ←   启动入口
├─ packages/                 ← 可复用算法包（medstat / medml / meddl …）
├─ release/                  ← 四端发布：web/ win/ mac/ linux/ + common/
├─ skills/                   ← 技能定义
├─ docs/                     ← 六类文档：user/ arch/ methods/ acceptance/ ops/ delivery/
│  └─ DOC_MAP.md             ←   唯一入口：按用途找文档
├─ tools/                    ← 开发期工具（文档迁移、路径检查、产物体检）
├─ _archive/                 ← 归档（每批带 MANIFEST.md，可回溯）
└─ licensing/                ← 授权与分发（商用版）
```

**为什么 `webapp/` 里有前端又有后端**：它是个可 `pip` 安装的完整包，拆成两个物理目录会打断
`app.main` 的导入链与 40+ 个相对导入。改用「分区」隔离（服务层 / 界面层 / 内容层 / 教学脚本 /
测试 / 产物），四端发布（Windows / macOS / Linux / Web）的差异由 `release/` 的构建配置表达，
不动目录。详见 [`docs/arch/index.md`](docs/arch/index.md) 与 [`release/README.md`](release/README.md)。


---

## 七、常见问题

**双击 bat 一闪而过**
用「命令提示符」进入目录手动运行看报错：`cd /d 项目路径 && 一键部署环境.bat`。日志在 `env\logs\` 与 `webapp\var\`。

**提示找不到 Python**
装 3.10+ 时勾上「Add python.exe to PATH」。没勾也能救：部署脚本会依次找 `.venv_pnp`、`webapp\.venv`、`py -3`、PATH 里的 `python`。

**8000 端口被占**
启动脚本会自动往后找空闲端口，并打开正确地址。也可以手动：`python run.py --port 8010`。

**依赖装到一半失败**
多为网络问题。重跑 `一键部署环境.bat` 即可（已装好的不会重装）。企业内网可用离线包：把 wheels 放进 `offline-assets\wheels\`，脚本会优先从本地装。

**打开是白屏**
按 `Ctrl+F5` 强刷。前端改了 CSS/JS 后需要刷一次缓存；页面右上角有「刷新」按钮，会清 Cache API 后重载。

**pytest 收集报 `ModuleNotFoundError: medstat` 之类的错**
不是测试坏了，是 17 个算法包还没装进当前解释器。装上就好：

```bash
pip install hatchling          # 构建后端，第一次需要
for d in packages/*/; do [ -f "$d/pyproject.toml" ] && pip install -e "$d"; done
```

只想跑某一个包时单独装即可：`pip install -e packages/meduncertainty`。
平台本体（webapp）的测试不依赖这些包，`cd webapp && python tests/test_cleanup.py` 可直接跑。

**`figures/` 和 `_data/` 为什么不放进 `data/`**
两者都被代码引用（`kunai_std/viz/layout.py`、`webapp/app/chart_catalog.py`、
`fig4sci/_runner.py` 等 6 处），移动要同步改路径且容易漏。`figures/` 是图表素材库，
`_data/` 是历史分析的派生中间结果，都已进 `.gitignore`，留在根目录不影响分层。

**数据安全吗**
分析全在本机跑，默认不上传任何数据。云端算力与在线大模型是可选功能，启用前会先过脱敏网关并把替换详情告知你。

---

## 八、版本与许可

- 当前版本见 `webapp/pyproject.toml` 的 `version`
- 已登记软件著作权，商用授权见 `licensing/README.md`
- 定位为科研分析工具，不输出诊断结论；宣传与销售材料中不使用「辅助诊断」表述

---

出问题时，把 `env\logs\` 下最新的日志和出问题页面的截图一起发来，比描述「它坏了」快得多。
