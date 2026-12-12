# kunai-npu · 华为昇腾（Ascend）Linux 版复现手册

> 目标：把 kunai 从 **NVIDIA CUDA（Windows）** 迁到 **华为昇腾 NPU（Linux）**，部署在医院内网服务器上，让**临床医生不需要写代码**就能跑通六条能力线：临床统计、机器学习、深度学习、大模型、知识图谱、智能体。
>
> 本目录是 kunai 的 **NPU 发行版**，不含算法代码：所有算法仍来自 `D:\kunai`（Linux 上为 `/opt/kunai`）。这里只放**环境构建 + 设备适配 + 自检 + 操作手册**。
>
> 版本：v1 · 2026-11-22 · 对应 kunai 主仓（17 包 / 40 方案 / 264+89 skills）

---

## 0. 这份文档给三种人看

| 你是 | 只看这几节 | 你要做的事 |
|------|-----------|-----------|
| **信息科 / 运维** | §2、§4、§7、§9、§10 | 装驱动+CANN、建 venv、跑安装脚本、配 systemd、开端口 |
| **科研医生 / 研究生** | §3、§6、§7、§8 | 放数据、点门户、跑方案、看结果 |
| **开发 / 方法学** | §4.3–§4.6、§5、§11、附录 C | 改设备适配、扩模块、评估哪些模型跑不动 |

**给医生的最短路径**：如果你的服务器已经由信息科装好，你只需要 §3 的三条命令。其余章节是给运维和开发的。

---

## 1. 你会得到什么

```mermaid
flowchart LR
    subgraph S["医院内网 Linux 服务器（Atlas 800 / 300I Duo）"]
        direction TB
        E1["环境A · kunai 训练/统计<br/>torch 2.7.1 + torch_npu<br/>Python 3.11"]
        E2["环境B · 大模型推理<br/>vLLM-Ascend 镜像<br/>OpenAI 兼容 :8100"]
        P["kunai 门户 :8000<br/>（医生唯一入口）"]
        N["Neo4j :7687<br/>（知识图谱）"]
    end
    D["医生浏览器"] --> P
    P --> E1
    P --> E2
    E1 --> N
    E1 -.->|"影像/表格"| FS["/data/kunai（数据不出院）"]
```

能力线与对应包、算力需求（前 7 条来自 kunai 主仓，8–15 是标准库补齐的线）：

| # | 能力线 | kunai 包 | 算力 | 医生看到的产出 |
|---|--------|---------|------|--------------|
| 1 | 临床统计 | `medstat`（18 模块） | 纯 CPU | 三线表、森林图、KM 曲线、RCS、Nomogram |
| 2 | 机器学习 | `medml`（含 zkey_algo） | CPU（特征多时吃内存） | ROC/DCA/校准、特征重要性、SHAP |
| 3 | 深度学习 | `meddl`（10 条流水线，含 2D U-Net 分割） | **NPU** | 分割掩膜、Grad-CAM、C-index |
| 4 | 大模型 | `medllm` | **NPU 推理服务** | 病历摘要、RAG 问答、报告生成 |
| 5 | 知识图谱 | `medkg` | CPU + Neo4j | 证候-方剂-靶点网络图、GraphRAG 溯源 |
| 6 | 智能体 | `medllm.skill_loader` + `webapp` | CPU + 大模型 | 13 个临床研究工作台（选题→成稿） |
| 7 | 影像组学 | `kunai_std.radiomics`（迁自 HuangSir） | CPU | 特征表、筛选、ROC/校准/DCA、Word 报告 |
| 8 | 因果推断 | `medcausal` → `kunai_std.causal` | CPU | E-value、IPTW、DiD、IV、中介、孟德尔随机化 |
| 9 | 不确定性 | `meduncertainty` → `uncertainty` | CPU | ECE、温度校准、保形预测集 |
| 10 | 纵向数据 | `medlongitudinal` → `longitudinal` | CPU | LMM、GEE、轨迹分组、ITS |
| 11 | 组学 | `medbio` → `omics`（含富集） | CPU | 差异基因、火山图、WGCNA、GO/KEGG/GSEA |
| 12 | 光谱 | `medspectra` → `spectra` | CPU | SG/SNV/MSC、PLSR+VIP、CIELAB |
| 13 | 药物 | `meddrug` → `drug` | CPU | 指纹、网络药理、十八反十九畏、QSAR |
| 14 | 中医客观化 | `medtcm` → `tcm` | CPU | 舌象 Lab、脉波、证候、九种体质 |
| 15 | 出版图表 | `fig4sci` → `viz` | CPU | 多面板拼图、桑基、瀑布、网络、热图、KM 风险表 |

### 1.1 标准代码库 `kunai_std/`（本发行版的核心件）

kunai 主仓的 17 个包在 kunai_std 里被归并为 **15 条能力线**（统计/ML/DL/LLM/KG/智能体/影像组学/因果/不确定性/纵向/组学/光谱/药物/中医/出版图表），接口统一。本发行版把"高频、标准化、
口径必须一致"的部分收成一个包，让医生用一条命令、方法学同事用一套接口：

```bash
kunai-std list                     # 看六线能力与就绪度
kunai-std doctor                   # 依赖 / 设备 / 六线自检
kunai-std stats table1 --data 数据.csv --by 分组
kunai-std ml train --data 数据.csv --outcome 结局 --features 年龄,性别,CRP
kunai-std kg answer "四君子汤为什么能治脾胃气虚" --graph <run>/graph.jsonl
python -m kunai_std.examples.quickstart      # 六线端到端演示（自带模拟数据）
```

| 特性 | 说明 |
|------|------|
| 依赖 | 核心只有 numpy/pandas/scipy/matplotlib；ML 默认模型 `logit_np` **零依赖**；torch 仅 DL 线需要 |
| 统一产物 | 每次运行 → `runs/<run_id>/`（`tables/` `figures/` `metrics.json` `summary.md`），可追溯、不覆盖 |
| 设备无关 | NPU/CUDA/CPU 只在 `core/device.py` 判断一次，业务代码不出现 `cuda` 字样 |
| 数值可信 | `tests/` 用已知真值的模拟数据验证实现（Logistic β、Cox HR、样本量公式） |
| 与主仓关系 | 薄层统一入口；影像组学/多模态融合等重活仍调 `medradiomics` / `meddl` |
| 迁移对照 | `kunai_std/docs/PARITY_KUNAI.md`（主仓 17 包/40 方案/89 技能）与 `PARITY_HUANGSIR.md`（黄Sir 212 条） |

详见 [`kunai_std/README.md`](../../kunai_std/README.md) 与迁移对照
[`PARITY_KUNAI.md`](../../kunai_std/docs/PARITY_KUNAI.md)。**医生只需要记住三个命令**：
`kunai-std doctor`、`kunai-std list`、`kunai-std <线> <动作>`。

### 1.2 两本方法学专著已并入标准库

《临床预测模型构建方法学》与《R语言医学数据分析实战》两本共 38 章，**没有另建复现包**，
全部按主题并入 `kunai_std.stats` 现有组件（46 项统计能力），统一 Result 产物与 CLI：

| 书上内容 | kunai-std 入口 |
|----------|----------------|
| 变量筛选（单因素→VIF→逐步→LASSO） | `stats vselect` |
| 岭回归 / LASSO / 弹性网（线性、Logistic、Cox） | `stats penalized` |
| NRI / IDI（含生存 IPW 版本） | `stats nri` |
| Hosmer-Lemeshow / Brier / 生存校准 | `stats calibration` / `stats surveval` |
| Fine-Gray 竞争风险 + 竞争风险列线图 | `stats competing` |
| 增强列线图（逐水平得分 + 公式）与 Cox 列线图 | `stats nomogram_ex` |
| 多分类 Logistic、Poisson/负二项 | `stats multinom` / `stats poisson` |
| 聚类、判别、PCA/因子分析 | `stats cluster` / `stats discriminant` / `stats pca` |
| 诊断试验（DeLong）与一致性（Kappa） | `stats diagnostic` / `stats agreement` |
| 缺失模式 + MICE、异常值、数据整形、出版级图形 | `stats missing` / `stats outlier` / `stats dataops` / `stats viz` |

**R 与 Python 分工**：mice 多重插补、glmnet 惩罚回归、cmprsk 竞争风险三处 R 更权威，
`--engine auto` 有 R 用 R、无 R 自动回退 Python（实际引擎记入 `metrics.engine`）；
其余方法 Python 已足够且零依赖。服务器装 `mice/glmnet/survival/cmprsk` 后即自动启用。

逐章对照（含与 R 包的差异、双引擎说明、报告自检清单、已知边界）见
[`kunai_std/docs/BOOK_MIGRATION.md`](../../kunai_std/docs/BOOK_MIGRATION.md)；
验真测试：`pytest kunai_std/tests/test_books.py -q`（19 项）+
`pytest kunai_std/tests/test_rbridge.py -q`（引擎契约，装 R 后自动加测一致性）。

---

## 2. 前置条件与不支持清单

### 2.1 硬件（必须）

| 项 | 最低 | 推荐 | 说明 |
|----|------|------|------|
| NPU | 1× Ascend 910B（32GB） | 8× 910B（64GB） | 深度学习必需；统计/ML 不需要 NPU |
| CPU 架构 | aarch64（鲲鹏）或 x86_64 | 与 NPU 机型一致 | **决定 pip wheel 的架构，装错必失败** |
| 内存 | 64 GB | 256 GB | 3D 影像组学特征提取吃内存 |
| 系统盘 | 200 GB | 500 GB | 模型权重 + 影像数据另挂大盘 |
| 数据盘 | 1 TB | 4 TB+ | `/data/kunai`，DICOM/NIfTI/WSI |
| 推理卡（可选） | Atlas 300I Duo 96GB | 910B | 只做大模型问答时用 300I Duo 更省 |

### 2.2 软件（由信息科提供）

| 组件 | 版本要求 | 谁装 |
|------|---------|------|
| OS | Ubuntu 22.04 / openEuler 22.03 | 信息科 |
| NPU 驱动 + 固件 | HDK 25.x / 26.x（与 CANN 配套） | **信息科（需 root）** |
| CANN Toolkit + Kernels + NNAL | 9.0.0 / 9.1.x / 9.2.x（三选一，与驱动配套） | 信息科 |
| Python | **3.11**（3.10 亦可；**不建议 3.13**） | 本手册 §4.2 |
| Docker（可选） | 20.10+ | 用于大模型推理容器 |

### 2.3 明确不支持（避免踩坑）

| 不支持 | 原因 | 替代 |
|--------|------|------|
| **Python 3.13** | torch_npu 无 3.13 wheel；kunai `doctor.py` 的 3.13 检查需放宽 | 用 3.11，见 §4.2 |
| **NVIDIA GPU + CUDA** | 本发行版不装 CUDA | 要 GPU 请用 `D:\kunai` 原版 |
| **Windows** | torch_npu 仅 Linux | 本发行版仅 Linux |
| `packages/meddl/backbones` 里的 `flash-attn` | 依赖 CUDA 内核 | 自动回退普通 attention，见 §5.3 |
| `torch.cuda.*` 的 `amp.GradScaler` | NPU 用 `torch.npu.amp` | 已由 `npu_compat.py` 兜住 |
| 视频教程（`onekey_show`） | 需外网 | 内网设 `DISABLE_VIDEO=true` |

---

## 3. 医生最短路径（服务器已装好时）

只记这三条：

```bash
# 1) 看环境是否正常（10 秒，出 6 行 PASS 就能用）
bash /opt/kunai/scripts/check.sh

# 2) 打开门户（已由 systemd 常驻的话跳过）
kunai-web start        # 浏览器访问 http://<服务器IP>:8000

# 3) 跑一个方案（以生存分析 sol14 为例）
kunai-run sol14        # 等价于 data → train → eval 三步
```

> 不知道方案编号？在门户首页"论文方案"里按疾病/模态筛选，页面会显示 `sol14` 这样的编号。

---

## 4. 详细安装步骤（运维执行）

### 4.0 第 0 步：硬件与驱动自检（5 分钟，必须先做）

```bash
# 1) NPU 是否被识别（最关键的一条）
npu-smi info
#   期望：列出 Ascend910B / 910B3 / 310P，Health 为 OK

# 2) 架构（决定后面装哪个 wheel）
uname -m            # aarch64（鲲鹏）或 x86_64

# 3) 驱动与 CANN 版本（决定 torch_npu 能装哪一版）
cat /usr/local/Ascend/driver/version.info
cat /usr/local/Ascend/ascend-toolkit/latest/version.cfg 2>/dev/null | head -5

# 4) CANN 环境变量是否已生效
echo $ASCEND_HOME_PATH          # 期望 /usr/local/Ascend/ascend-toolkit/latest
```

**判断规则（装机 90% 的坑都在这一步）**：

```
驱动版本  →  只能配对应 CANN  →  CANN 决定 torch_npu 安装包版本  →  torch_npu 决定 torch 版本  →  torch 决定 Python 版本
```

把第 3 步的输出对照 §4.3 的矩阵选行，**不要跳步**。如果 `npu-smi info` 报错，先找信息科装驱动，后面全部做不了。

### 4.1 第 1 步：CANN 环境变量（信息科可能已配）

`~/.bashrc` 末尾确认存在（版本号按实际）：

```bash
source /usr/local/Ascend/ascend-toolkit/set_env.sh
export ASCEND_HOME_PATH=/usr/local/Ascend/ascend-toolkit/latest
export LD_LIBRARY_PATH=/usr/local/Ascend/ascend-toolkit/latest/lib64:$LD_LIBRARY_PATH
```

验证：`python3 -c "import acl; print('acl ok')"`（装了 CANN 的 python 接口后）。

### 4.2 第 2 步：Python 3.11 与虚拟环境

```bash
# 用系统包管理器（内网无网时用离线 deb/rpm，或 conda 离线包）
sudo apt install -y python3.11 python3.11-venv python3.11-dev build-essential   # Ubuntu
# sudo dnf install -y python3.11 python3.11-devel gcc gcc-c++                  # openEuler

# 建两个独立环境（强烈建议分开，原因见 §4.3）
sudo mkdir -p /opt/kunai-envs && sudo chown -R $USER /opt/kunai-envs
python3.11 -m venv /opt/kunai-envs/train        # 环境A：统计/ML/DL
source /opt/kunai-envs/train/bin/activate
python -V                                        # 必须 3.11.x
```

### 4.3 第 3 步：torch + torch_npu（唯一容易装错的一步）

**版本矩阵（2026-11 核对，按驱动/CANN 选一行）**：

| 宿主机 CANN | torch_npu 安装包 | torch | Python | 备注 |
|------------|-----------------|-------|--------|------|
| 9.2.x | `2.10.0.post7` | 2.10.0 | 3.10–3.12 | vLLM-Ascend 0.30.0 配套线 |
| 9.1.x | **`2.7.1.post10`** | **2.7.1** | 3.10–3.13 | **推荐：与 kunai 的 torch 2.7.1 完全同版** |
| 9.0.0 | `2.7.1.post4` | 2.7.1 | 3.10–3.13 | 次选 |
| 8.5.0 | `2.7.1.post2` | 2.7.1 | 3.10–3.12 | 老驱动兜底 |

> **为什么坚持 torch 2.7.1**：kunai 的 `requirements-gpu.txt` 锁定 `torch==2.7.1+cu118`，全部 40 个方案与 10 条 DL 流水线都在这个版本下验证过。选 `2.7.1.postN` 意味着**只换后端、不换 API**，代码零改动；选 2.10 会引入 API 差异与二次回归测试成本。

**安装（内网离线方式，推荐）**：

```bash
# 在能上网的机器上下载（架构要与服务器一致：aarch64 / x86_64）
# 1) torch 2.7.1 CPU 版（注意：NPU 版用 CPU wheel 打底，不是 cu118！）
pip download torch==2.7.1 --index-url https://download.pytorch.org/whl/cpu -d wheelhouse
pip download torchvision==0.22.1 --index-url https://download.pytorch.org/whl/cpu -d wheelhouse
# 2) torch_npu wheel：从昇腾社区 / gitcode Ascend/pytorch releases 下载对应版本
#    文件名形如 torch_npu-2.7.1.post10-cp311-cp311-manylinux_2_28_aarch64.whl
#    放进 wheelhouse/

# 拷到服务器后
source /opt/kunai-envs/train/bin/activate
pip install --no-index --find-links wheelhouse \
    torch==2.7.1 torchvision==0.22.1 torch_npu==2.7.1.post10
```

**关键三条纪律**（违反必崩）：

1. **必须是 CPU 版 torch**，不能用 `+cu118`，也不能让 pip 从默认源拉到别的版本；
2. 装 `torch_npu` 加 `--no-deps`（或如上锁死 torch 版本），否则 pip 会把 torch 升到别的版本，`torch_npu` 立刻失效；
3. 装完立刻验证，不要继续装别的：

```bash
python -c "import torch, torch_npu; print(torch.__version__, torch_npu.__version__); print('npu:', torch.npu.is_available(), torch.npu.device_count())"
# 期望：2.7.1 2.7.1.post10  /  npu: True 8
```

### 4.4 第 4 步：kunai 代码与依赖

```bash
# 代码只有一份：用同步脚本生成"Linux 可跑"的副本（不复制 12GB 的 data/zip/.git）
sudo mkdir -p /opt/kunai && sudo chown -R $USER /opt/kunai

# 本机 Git Bash 执行，推到医院服务器：
bash /d/kunai/scripts/sync_kunai.sh /d/kunai kunai@<医院服务器IP>:/opt/kunai

# 若服务器上已有 git 与内网 Git 服务，也可以直接 clone：
#   git clone <内网git>/kunai.git /opt/kunai

cd /opt/kunai
```

> **为什么不在这里放一份 kunai 源码副本**：`data.zip`（10GB）、`packages.zip`、`solutions.zip`、`.git` 合计超过 12GB，复制两份既浪费空间，也会让"以哪份为准"变得说不清。本发行版只承担**环境 + 设备适配 + 自检 + 手册**，代码始终只有一个事实源（`D:\kunai` 或 git 远端）。需要真正的独立副本时，执行 `sync_kunai.sh` 产出的 `/opt/kunai` 就是那份副本。
source /opt/kunai-envs/train/bin/activate

# 装依赖（不含 torch 与 CUDA 组件）
pip install --no-index --find-links wheelhouse -r /opt/kunai/requirements-npu.txt
# 有内网镜像时：
# pip install -r /opt/kunai/requirements-npu.txt -i https://<内网pypi>/simple
```

### 4.5 第 5 步：装 NPU 设备适配垫片（本发行版核心）

kunai 的 70 个文件里存在 `torch.cuda.is_available()` / `.cuda()` / `torch.cuda.FloatTensor` 这类写法。**不改这些文件**，改用运行时垫片：

```bash
# 方式 A（推荐，全局生效，一次装好，所有脚本/门户/solution 都受益）
cp /opt/kunai/npu_compat.py /opt/kunai-envs/train/lib/python3.11/site-packages/
echo "import npu_compat" > /opt/kunai-envs/train/lib/python3.11/site-packages/npu_boot.pth

# 方式 B（只对单个脚本生效，开发调试用）
KUNAI_DEVICE=npu:0 python -c "import npu_compat; ..."

# 方式 C（关闭垫片，回归 CPU 复现）
rm /opt/kunai-envs/train/lib/python3.11/site-packages/npu_boot.pth
```

垫片做的事（`npu_compat.py` 头注释有完整清单）：

| 原写法 | 垫片后 |
|--------|--------|
| `torch.cuda.is_available()` | → `torch.npu.is_available()` |
| `torch.cuda.device_count()` | → `torch.npu.device_count()` |
| `model.cuda()` / `tensor.cuda()` | → `.npu()` |
| `torch.cuda.synchronize/empty_cache/manual_seed` | → `torch.npu.*` |
| `torch.cuda.amp.autocast/GradScaler` | → `torch.npu.amp.*`（不可用时退化为 no-op） |
| `torch.load(..., map_location="cuda")` | → 自动改写为 `"npu"` |
| `DataLoader(pin_memory=True)` | → 强制 `False`（NPU 不支持锁页内存） |
| `torch.cuda.get_device_properties()` | → 返回最小可用对象（关闭 flash-attn 分支） |

> **不做的事**：不转换已保存的 `.pth` 权重（权重与设备无关，`map_location` 已处理）；不保证第三方 CUDA 扩展（如 `flash-attn`、`apex`）可用。

### 4.6 第 6 步：自检（必须全部 PASS 才继续）

```bash
python /opt/kunai/verify_npu.py
```

期望输出（示例）：

```
kunai-npu 自检  2026-11-22 19:05:12
[OK  ] 系统/架构        Linux aarch64
[OK  ] NPU 设备         8 × Ascend910B, Health OK
[OK  ] torch/torch_npu  2.7.1 / 2.7.1.post10
[OK  ] NPU 可用         True  (npu:0 → 64.0 GB)
[OK  ] 统计线 medstat   18 模块可导入
[OK  ] 机器学习 medml   sklearn 1.7.2 / xgboost 3.0.5
[OK  ] 深度学习 meddl   NPU 前向+反向 通过（0.42 s）
[OK  ] 大模型 medllm    包可导入；服务端点 http://127.0.0.1:8100/v1 未启动（SKIP）
[OK  ] 知识图谱 medkg   graphrag 可导入；Neo4j 未连接（SKIP）
[OK  ] 智能体           skill_loader 可导入，发现 24 个技能
结论：6/6 线可运行（2 项外部依赖待启动）
```

有 FAIL 先查 §8 故障表，不要带着 FAIL 往下装。

### 4.7 第 7 步：放宽 `doctor.py` 的 Python 检查（一行）

kunai 原版 `doctor.py` 硬编码要求 Python 3.13。Linux/NPU 用 3.11，需改一处：

```bash
cd /opt/kunai
sed -i 's/if (v.major, v.minor) != (3, 13):/if (v.major, v.minor) not in [(3, 11), (3, 12), (3, 13)]:/' doctor.py
sed -i 's/f"需要 Python 3.13，当前/f"需要 Python 3.11–3.13，当前/' doctor.py
python doctor.py     # 期望：仅"运行平台"为 WARN（Linux），其余 OK
```

### 4.8 第 8 步：起门户（医生入口）

```bash
cd /opt/kunai/webapp
# 内网多医生访问需改 config.yaml：host: "0.0.0.0"（默认 127.0.0.1 只允许本机）
export KUNAI_CLINICAL_API_KEY=$(openssl rand -hex 32)   # 临床接口密钥，必须设
python run.py        # http://<服务器IP>:8000
```

**systemd 常驻**（`/etc/systemd/system/kunai-web.service`）：

```ini
[Unit]
Description=kunai medical AI portal
After=network.target

[Service]
Type=simple
User=kunai
WorkingDirectory=/opt/kunai/webapp
Environment="KUNAI_CLINICAL_API_KEY=请替换为真实密钥"
Environment="KUNAI_PYTHON_EXECUTABLE=/opt/kunai-envs/train/bin/python"
ExecStart=/opt/kunai-envs/train/bin/python run.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload && sudo systemctl enable --now kunai-web
sudo systemctl status kunai-web --no-pager
```

### 4.9 第 9 步：大模型服务（独立环境 B，可选但推荐）

**大模型必须单独一个环境**：vLLM-Ascend 绑定的 torch（2.10.0 线）与你训练环境的 torch 2.7.1 不兼容，混装必崩。

```bash
# 用官方镜像（自带 CANN + torch + torch_npu + vllm，不要自己拼）
docker run -d --name vllm-ascend --restart=always \
  --device=/dev/davinci0 --device=/dev/davinci_manager --device=/dev/hisi_hdc \
  --shm-size=64g -p 8100:8000 \
  -v /data/models:/models:ro \
  quay.io/ascend/vllm-ascend:<与你的CANN匹配的tag> \
  vllm serve /models/Qwen2.5-14B-Instruct \
    --served-model-name qwen2.5-14b --max-model-len 8192 --port 8000
```

kunai 侧用环境变量对接（**不要改代码**）：

```bash
export KUNAI_LLM_BASE_URL=http://127.0.0.1:8100/v1
export KUNAI_LLM_MODEL=qwen2.5-14b
export KUNAI_LLM_API_KEY=EMPTY
```

验证：`curl http://127.0.0.1:8100/v1/models` 能返回模型列表即可。

---

## 5. 六条能力线逐条复现

> 每条线都同时存在两种用法：**`kunai_std` 标准接口**（推荐医生使用，见 §1.1）与
> **kunai 主仓的深度包**（推荐方法学定制）。下面按"标准接口优先"给命令。

### 5.1 临床统计（参考 medsta.cn/software 的 Zstats）

**为什么参考它**：风暴统计 Zstats 是国内临床医生最熟的零代码统计平台（R 实现，32 篇方法文档，普通版/高级版）。kunai 的 `medstat` **18 个模块与它几乎一一对应**，但 kunai 是 Python + 命令行，可离线、可审计、可嵌进方案流水线。

**当前状态：22/22 全部落地**。标准接口在 `kunai_std.stats`（Python，零 statsmodels/lifelines 依赖，可离线），
旧路径 `kunai-run medstat` 的 18 个脚本仍保留，二者算法口径一致。

| Zstats 模块 | `kunai_std.stats` 入口 | CLI |
|------------|------------------------|-----|
| 统计描述与正态性检验 | `describe_data`（Shapiro/Lilliefors/AD + 直方图/箱式图/QQ + 分组表） | `stats describe` |
| 一键生成规范三线表 | `three_line_table`（自带 OOXML 写出器，出 .docx/.html/.csv） | `stats three_line` |
| 定量资料批量差异性分析 | `batch_compare`（自动选检验 + FDR） | `stats batch` |
| 基本假设检验方法 | `hypothesis_test`（α/单双侧/非劣效/分层/精确法/多重比较） | `stats test` |
| 率的估计与比较 | `one_proportion_ci` / `two_proportion_test` / `multi_proportion_test` | `stats prop` |
| 多样本秩和检验与多重比较 | `multi_rank_test`（数据探索 + KW + Dunn/Wilcoxon） | `stats rank` |
| 前后差值差异性分析 | `prepost_analysis`（多组基线/随访/差值 + 两两比较） | `stats prepost` |
| 线性回归基本方法（含逐步） | `uni_multivar`（不限制/逐步/R 复现/森林图） | `stats uni` |
| 线性回归多模型策略 | `multi_model_strategy`（递增校正 + ΔR² + 效应变化%） | `stats multimodel` |
| Logistic 回归基本方法 | `logistic_regression`（二元/多分类/有序） | `stats logistic` |
| 回归调整协变量 | `adjust_covariates`（焦点暴露 + 指定协变量） | `stats adjust` |
| 线性回归森林图 | `forest_plot` / `forest_from_table` | `stats forest` |
| 相关分析（散点图） | `scatter_correlation`（Pearson/Spearman/Kendall） | `stats scatter` |
| 临床试验差值分析 | `change_analysis`（组内/组间/ANCOVA/反应率） | `stats change` |
| 相关与线性回归 | `corr_matrix` / `ols` | `stats corr` / `stats ols` |
| 线性回归控制混杂 | `linear_adjusted`（三模型 + P trend） | `stats linear_adjust` |
| logistic 回归 | `logit`（OR/CI/AUC/HL） | `stats logit` |
| logistic 控制混杂 | `logistic_adjusted` | `stats logistic_adjust` |
| 生存分析 | `survival_analysis`（KM + Log-rank + Cox） | `stats survival` |
| KM 曲线与中位生存时间 | `km_analysis`（5 种 CI 变换 + 风险表） | `stats km` |
| Cox 比例风险模型基本方法 | `cox_regression`（单因素+多因素+森林图） | `stats cox` |
| PH 假设检验与时依协变量 | `cox_zph` / `cox_timevarying` / `cox_stratified` / `cox_counting` | `stats zph` / `cox_tv` / `strata` / `cox_count` |
| Cox 控制混杂 | `cox_adjusted` | `stats cox_adjust` |
| 倾向性得分匹配 | `psm` / `psm_analysis`（六页签 + SMD + 密度图） | `stats psm` / `stats psmflow` |
| PSM 后回归 / 生存 / 前后 KM | `psm_regression` / `psm_survival` / `psm_km` | `stats psmreg` / `psmsurv` / `psmkm` |
| 临床预测模型 | `prediction_model`（ROC/校准/DCA） | `stats predict` |
| 亚组分析与森林图 | `subgroup_analysis`（交互作用 LRT） | `stats subgroup` |
| 线性趋势与 RCS 曲线 | `linear_trend` / `rcs_analysis` | `stats trend` |
| 阈值效应分析 | `threshold_analysis`（分段线性 + Bootstrap 切点） | `stats threshold` |
| 中介分析 | `mediation_analysis`（Sobel + Bootstrap） | `stats mediation` |
| 在线样本量计算 | `sample_size`（9 类设计） | `stats samplesize` |
| 信效度分析 | `reliability` / `scale_analysis`（α/EFA/CFA/ICC） | `stats reliability` |
| 数据集合并 | `merge_datasets`（列对齐/匹配率/去重报告） | `stats merge` |
| 率的标准化 | `rate_standardization`（直接法 + SMR） | `stats standardize` |
| meta 分析 | `meta_analysis`（固定/随机效应 + 森林图） | `stats meta` |
| 定量数据批量差异（高级版模块） | `quant_compare`（正态/偏态/软件检验） | `stats quant` |
| 单因素+多因素一键回归（高级版） | `uni_multivar`（同一样本 + 整体 LRT） | `stats uni` |
| 混合效应模型（高级版） | `mixed_model`（随机截距/斜率、ICC、R²） | `stats mixed` |
| 复杂抽样加权 | `survey_*`（权重/分层/PSU，R survey 优先） | `stats survey` |
| R 先进方法 | `r_*`（mice/Fine-Gray/IPTW/lavaan/GLMM） | `stats radv` |

> 逐项方法学要点、与 Zstats 的差异与边界，见 [`kunai_std/docs/CLINICAL_STATS_22.md`](../../kunai_std/docs/CLINICAL_STATS_22.md)；
> 一键跑完 22 项：`python -m kunai_std.examples.stats22_demo`。

**跑法（两条路都保留）**：

```bash
# 新：标准接口（推荐，产物统一落 runs/<run_id>/）
kunai-std stats table1 --data 数据.csv --by 分组
kunai-std stats three_line --data 数据.csv --by 分组 --title "表1 基线特征"

# 旧：脚本路径
kunai-run medstat 02_three_line_table
kunai-run medstat 13_clinical_prediction_model
```

> 旧脚本路径：18 个模块中 17 个入口是 `run_analysis.py`，`18_sample_size_calculation` 是单文件工具
> （`enhanced_sample_size_calculator.py`），`kunai-run` 已分别处理。

或在门户 → 脚本 → `1_clinical_statistics` → 选模块 → 上传 CSV → 运行。

> **与 Zstats 的差异要提前告知医生**：三线表字号/边框/星号标注风格、P 值保留位数、图字体（kunai 走 `Onekey Style`：300 dpi、`figsize 10×8`、`font.size 16`）。投稿前按目标期刊微调一次模板即可，属一次性成本。

### 5.2 机器学习

```bash
kunai-run sol1        # 影像组学单中心基线（传统 ML 全流程）
kunai-run sol2        # 多中心 + 自动调参
```

- 纯 CPU，**不需要 NPU**，可以多医生并发；
- 依赖：`medml`（sklearn 1.7.2 / xgboost 3.0.5 / lightgbm 4.6.0）；
- 注意：`zkey_algo` 里 sklearn 1.9 的 `penalty='none'` 已改为 `None`（kunai 已修），Linux 下无差异。

### 5.3 深度学习（NPU 适配的重点）

```bash
kunai-run sol12       # 3D 迁移学习 + 组学 + 临床融合
kunai-run sol22       # 3D 自动分割
kunai-run sol36       # 自动勾画 + 3D DL + 融合
```

**NPU 上已验证可行的**：ResNet/DenseNet/ViT 系列 backbone、3D 分类、分割（UNet 系）、特征提取、Grad-CAM。

**即插即用模块（13 个）已在 `kunai_std/dl/pnp/` 落地**：GAM、STN、SE、ODConv、FAN、CA、
ASFF、CEDNet、SimAM、Triplet、SQR、MedAugment、SAN-SAW。一行装配、checkpoint 自动记录装配配置：

```bash
python -c "import kunai_std as ks; print(ks.dl.pnp.table())"   # 看清单（13 行）
```

```python
import kunai_std as ks
model = ks.dl.pnp.enhance(backbone, attn="ca")      # 挂注意力
cfg = ks.dl.TrainConfig(attn="simam", augment="medaugment")   # 训练时开
```

论文与源码逐条核对过，**两份二手清单的错误已更正**（arXiv:2302.06052 是 CEDNet 不是 CFNet；
arXiv:2204.12451 是 FANs 的鲁棒性研究）——写作时别顺着转发稿抄题目，这是投稿被审稿人抓的常见硬伤。
细节见 [`kunai_std/docs/PNP_MODULES.md`](../../kunai_std/docs/PNP_MODULES.md)。

**上游整库也已迁入（82 个）**：`kunai_std/dl/pnp/zoo/` 收了 External-Attention-pytorch（MIT）的
全部模块——注意力 38、骨干 29、卷积 6、MLP 6、重参数 3。61 个只需 torch（`zoo/_compat.py` 垫平了
timm 工具函数）、9 个需 einops、13 个需 timm。迁移时修掉 4 处上游缺陷（PSA 反传 inplace、
MobileViT 下采样失效与池化硬编码、VOLO 的 `np.int`），逐条记录在 `zoo/NOTICE.md`。

```bash
python -c "import kunai_std as ks; print(ks.dl.pnp.catalog())"        # 合并清单 95 行
python -m kunai_std.dl.pnp.zoo._check --jobs 3                        # 逐模块真跑，出 PASS/FAIL 报告
```

**需要注意的 4 点**：

| 问题 | 现象 | 处理 |
|------|------|------|
| `flash-attn` | ViT 类模型报算子缺失 | `npu_compat` 自动关闭 flash 分支，走普通 attention，速度降 10–25% |
| `pin_memory=True` | `RuntimeError: pin_memory is not supported` | 垫片已强制 `False` |
| `torch.cuda.FloatTensor` 类型判断 | 静默走 else 分支 | 结果正确，仅日志可能少提示 |
| 混合精度 | 部分算子不支持 fp16 | 用 `torch.npu.amp.autocast(dtype=torch.bfloat16)`，910B 对 bf16 支持最好 |

**性能预期（单卡 910B vs 单卡 4090，同一 sol12 配置，仅作量级参考）**：训练吞吐约为 4090 的 0.6–1.0 倍；显存更大（64GB）使 batch 可开更大，端到端时间常持平或略优。**上线前用真实数据跑一次 3 epoch 基线压测，不要用论文数字做容量规划。**

**方案入口形态（决定 `kunai-run` 怎么跑，实测）**：40 个方案中 36 个是 `main.py --mode data/train/eval`；3 个是步骤式（sol37 / sol38 / sol39，按 `Step*.py` 顺序执行）；1 个仅文档（sol40，无入口，跑了会明确报错）。

### 5.4 大模型

```bash
# 服务已在 §4.9 起好，这里验证 kunai 侧能否调通
kunai-run llm-demo      # RAG 问答：检索本地知识库 → 调 vLLM → 带引用回答
```

- `medllm` 提供：`rag.py`（检索增强）、`skill_loader.py`（技能加载）、`semantic_entropy.py`（不确定性）、`finetune.py`（微调）；
- **模型选型**（医院内网、单机 8×910B）：Qwen2.5-14B-Instruct（通用首选）、Qwen2.5-32B（更强，需 4 卡以上）、7B（300I Duo 单卡可行）；
- **红线**：病历原文不出院 → 模型必须本地部署；`medllm` 默认不联网，若配了外网 API 必须在配置里显式关闭。

### 5.5 知识图谱

```bash
# 1) Neo4j（内网 docker，数据不落公网）
docker run -d --name neo4j -p 7474:7474 -p 7687:7687 \
  -v /data/neo4j:/data -e NEO4J_AUTH=neo4j/<强密码> neo4j:5

# 2) 构建与查询
kunai-run kg-build      # 本体 + NER + 关系抽取 → 写入 Neo4j
kunai-run kg-graphrag   # 多跳检索 + 证据链
```

- `medkg` 模块：`ontology.py`（中医本体）、`ner.py`、`relation_extraction.py`、`kg_build.py`、`graphrag.py`；
- CPU 足够；图谱规模 >100 万节点时再考虑分布式；
- 医生侧看到的是"证候—方剂—靶点—结局"四层网络图 + 每条推理的证据出处。

### 5.8 影像组学（迁自 HuangSir 0.6.21）

HuangSir 的 Linux 发行版把功能分为九族 212 条，其中**高级影像 96 条、机制与组学 50 条在 Linux 上其自身标为"未实现"**。
本库按"能落地、可验证"的原则迁移其主链路与工具箱，并把缺口写进对照表：

```bash
kunai-std radiomics run     --root data/lung --clinical data/clinical.csv --outcome label
kunai-std radiomics parity                     # 212 条逐项处置
```

| HuangSir | kunai_std.radiomics | 状态 |
|----------|---------------------|------|
| step0 预处理 | `preprocess_case` | 一致（裁剪→重采样→归一化→去噪） |
| step1 提取 | `extract_case` | 内置 59 维；装 pyradiomics 自动切全量 |
| step2 特征表 | `build_feature_table` | 含 ID 对齐审计 |
| step3 筛选 | `select_features` | ICC→方差→相关→单变量→Lasso |
| step4 建模 | `train_classification` / `train_survival` | 分类走 ml；生存 Cox + C-index |
| step5 验证 | `stats.prediction_model` | 校准/DCA |
| step6 报告 | `radiomics_report` | MD/HTML/Word |
| 工具箱 | `tools` / `roi` | 40 个批处理工具（含脱敏与多模态配准）、纹理图、瘤周环、生境 |

**覆盖率口径**：212 条中可直接使用 49 条（23%）；但**HuangSir 自己在 Linux 版已实现的 39 条功能中，
本库可用 85%**，其余 10 条为身份授权/安装发布（商业基础设施，不属算法迁移）。
完整对照见 [`kunai_std/docs/PARITY_HUANGSIR.md`](../../kunai_std/docs/PARITY_HUANGSIR.md)。

**必须知道的边界**：内置引擎不含 GLRLM/GLSZM/GLDM/NGTDM 与 LoG/Wavelet；形状是体素近似
（体积偏差 <6%）。要发论文的全量特征，装 `pyradiomics==3.1.0 + SimpleITK` 后加 `--engine pyradiomics`。

### 5.6 智能体

```bash
kunai-run agent "帮我设计一个血透通路失功的预后研究方案"
```

- 底座：`medllm.skill_loader` + `skills/`（24 个平台技能，其中 1 个临床研究全流程工作台 clinical-research-workbench，内含 13 阶段 SOP：选题→设计→伦理→统计→写作→投稿）；
- 门户 → "研究顾问" 入口即同一能力；
- **必须保留人工终审**：涉及方剂、剂量、机制的内容一律人工核对后使用（kunai 既有约定：付费内容人工终审铁律）。

### 5.7 缺口复现线（G1–G13）

《kunai_能力缺口与论文复现路线图》里的 13 个「做不了」，已全部补成可执行命令。统一入口：

```bash
kunai-std gap list          # 13 条缺口：能力 / 通用问题 / 代码位置 / 验收线
kunai-std gap verify        # 全部跑一遍（合成数据、CPU、约 4 分钟），产出 _data/gap_verify.csv
kunai-std gap g10 --demo    # 单条跑，产物落 runs/<run_id>/
```

| 缺口 | 能力 | 代码 | 关键产出 |
|---|---|---|---|
| G1 | 自监督预训练（Q01） | `dl/pretrain.py` | 线性探测 AUC vs 随机初始化 |
| G2 | 影像报告生成（Q02） | `vl/finetune.py` | BLEU-4/ROUGE-L/CIDEr + 幻觉率 + 医师盲评表 |
| G3 | 条件扩散合成（Q03） | `gen/train.py` | FID-lite + 下游增广增益 + 真假判别 |
| G4 | 图神经网络冷启动（Q04） | `gnn/train.py` | 冷启动/同分布双场景 AUPRC + 推理路径 |
| G5 | 联邦学习（Q05） | `fed/run.py` | 留一中心泛化、通信量、三种聚合算法 |
| G6 | bulk 反卷积（Q06） | `omics/deconv.py` | PCC/RMSE、跨平台一致性 |
| G7 | 分子图表示（Q07） | `drug/graph.py` | 骨架切分 AUROC + ECE + Top-K 富集 |
| G8 | 可训练智能体（Q08） | `agent/train.py` | 路由 vs 单 Agent vs 固定流水线 + 归因 |
| G9 | 证候层级评测（Q09） | `tcm/syndrome_bench.py` | macro-F1 + 层级一致率 + 混淆矩阵 |
| G10 | 舌面三路融合（Q10） | `tcm/tongue_fusion.py` | AUC + 区域归因 + 跨设备 ICC |
| G11 | 分割-组学一致性（Q11） | `dl/seg_nnunet.py` | Dice + 自动/人工掩膜 AUC 差 + 95%CI |
| G12 | DDP 等价性（Q12） | `dl/distributed.py` | 多进程 vs 单进程 MSE 差、加速比 |
| G13 | 前瞻性验证设计（Q13） | `stats/rct_plan.py` | 样本量 + 序贯监测边界 + 报告清单（不执行试验） |

设计原则：**先跑通、再谈精度**。默认 `--demo` 用内置合成数据把整条链路走通（有指标、有图、有 summary.md），换真实数据只改 `--data`；每条线的验收线都写在 `kunai-std gap list` 里，达不到会显式告警而不是静默出数。

### 5.9 接入外部真实数据源（示例：D:/kunai_data）

kunai 默认只读 `_data/`。要把项目外的真实数据接进来，走三步：

```bash
# 1) 探查（只看列名/形状/缺失率，不输出个体取值）
python scripts/profile_external.py --root D:/kunai_data

# 2) 合并成可分析的主表（按 ID 对齐，对不上的会逐表报出来）
python scripts/external_setup.py

# 3) 用真实数据跑 26 条分析并出图
python scripts/external_pipeline.py
python scripts/stats_report_html.py --out _data/external_out
```

第 2 步的产物：

| 文件 | 内容 |
|---|---|
| `_data/external/master.csv` | 237 例 × 128 列：临床 8 变量 + 107 个影像组学特征 + 二分类/四分类/连续/生存四种结局 |
| `_data/external/cohort_ext.csv` | 1832 例扩展队列（维生素 D 暴露、随访时间、炎症指数） |
| `_data/external/raters.csv` | 63 例 × 11 位评分者（6 高年资 + 5 低年资） |
| `_data/external/tcm_grade.csv` | 237 例 × 16 个四分级中医症状 + B 超诊断阳性 |
| `_data/external/datasource.json` | 数据字典（列名/类型/水平数/缺失率，不含个体值） |

**网页端也会自动列出这些表**：启动时若 `D:/kunai_data` 存在，会自动设为 `KUNAI_EXTERNAL_DATA`
（只读白名单）；运行详情页的数据下拉按「内置示例 / 外部数据·已整理 / 原始·clinical /
原始·structured」分组。换机器时用环境变量覆盖：`KUNAI_EXTERNAL_DATA=/path/to/data`。

**真实数据实测结果（26/26 通过，44 张图）**：

| 分析 | 关键结果 | 说明 |
|---|---|---|
| 临床变量 → 结局 | AUC 0.609 | 8 个常规临床变量区分度弱，符合预期 |
| 临床 + 3 个影像组学特征 | AUC 0.747 | 影像组学带来 **+14 个点** |
| 训练/验证外验证 | 0.746 / **0.767** | 用数据自带的 train/val 划分，验证集不降 |
| 中医 16 症状 → B 超阳性 | AUC **0.907** | 下肢乏力 OR 2.54、舌质 OR 2.19（均 P<0.01） |
| 维生素 D → 结局（1832 例） | AUC 0.739 | 大队列，含 RCS 非线性检验 |
| 11 位评分者一致性 | Cronbach α **0.955** | 多中心标注可靠性支持后续建模 |
| 四分类 / 连续结局 | macro AUC 0.568 / R² 0.098 | 如实报告：这两类结局当前变量解释力弱 |

**两个必须说明的点**：

1. `m_diag`（单特征诊断）AUC 0.321，低于 0.5 不代表代码错 —— 该特征值越高结局越少，
   方向相反；临床报告里应取反或改用 `direction='less'`。
2. 主表含 `ID` 列，所有分析都显式排除了它；PHI 仍应在入库前完成去标识化（IRB 要求）。

### 5.8 临床统计 84 条全量验收（用 kunai 自带数据）

```bash
python scripts/stats_smoke.py                  # 84 条全跑，约 70 秒
python scripts/stats_smoke.py --only km,psm    # 抽查
python scripts/stats_report_html.py            # 生成可翻阅的 index.html
```

数据全部来自 `kunai_std/examples/`（9 张自带的示例表），不另外造主数据：

| 数据集 | 规模 | 承载的命令 |
|---|---|---|
| `clinical_demo.csv` | 180 例 × 14 列 | 基线表、检验、回归、生存、PSM、预测、RCS、中介、诊断、聚类 |
| `trial_demo.csv` | 200 例 RCT | 差值分析、ANCOVA、反应率 |
| `longitudinal_demo.csv` | 90 人 × 4 访视 | 混合效应模型、LCGA 轨迹 |
| `prepost_demo.csv` | 180 例 × 3 方案 | 前后差值、两两比较 |
| `rates_demo.csv` | 2 地区 × 4 年龄组 | 率标准化、SMR |
| `ratings_demo.csv` | 60 受试者 × 2 评价者 | 一致性（Kappa） |
| `scale_demo.csv` / `items_demo.csv` | 400 / 120 × 8 条目 | 信效度、EFA/CFA、PCA |
| 现场构造 | 8 项研究 / 3 臂闭环 | Meta、Meta 偏倚、敏感性、网状 Meta |

**实测结果**：84 条中 **83 通过、0 失败、1 跳过**（`radv` 需要 R + lavaan，本机未装 R），
产出 **126 张图、286 张表**，总耗时 70 秒。逐条结果见 `_data/stats_smoke/report.csv`，
人读版 `summary.md`，可翻阅的画廊 `_data/stats_smoke/index.html`。

**这一轮查出的 4 个真 bug**（都已修）：

1. `core/validate.coerce_binary` 只认「是/否、0/1」词表，遇到「干预/对照」直接报错 —— PSM、亚组、
   条件 logistic 全部不能用。已补两水平语义编码（对照=0、干预=1，未知水平按字典序），多水平仍明确报错。
2. `stats/adjust.adjust_models` 在线性家族下把 95%CI 写成点估计，β 的 CI 宽度恒为 0。
   实测 β=-0.035（95%CI -0.035~-0.035），已改为 b±1.96se。
3. `stats/logistic.logit`、`stats/linear.ols` 只出系数表、不出图；论文最常用的 OR/β 森林图得手工拼。
   已补森林图（自动跳过截距项，否则截距的 OR≈0 会把 x 轴拉到 0.01）。
4. `stats/forest.forest_plot`、`stats/survival.life_table` 返回 Figure / DataFrame，与其余命令的
   `Result` 不一致，网页端点它们拿不到图。已补 `forest_plot_report` / `life_table_report` 包装并
   切换 registry 入口（原函数保留给内部复用）。

**18 条不出图的命令**是表格/纯计算型，本身没有图可出（基线表、三线表、数据合并、数据集拆分、
样本量、率与 CI、SMD 表、GBD 读取等）；`radv` 需 R。这不是漏做，报告里逐条标了原因。

**昇腾 / Linux 上跑这 13 条**（已在代码层做完适配，不需要改代码）：

**网页入口**：`python webapp/run.py` → 左侧按 19 条能力线（临床统计/机器学习/深度学习/大模型/
知识图谱/影像组学/…/缺口复现）组织；统计页是 Zstats 风格的方法树，ML 页带网格搜索，
另有「研究助手」（给数据与问题推荐方法并一键跑）与「代码浏览」（只读看 kunai_std 实现）。

```bash
source /usr/local/Ascend/ascend-toolkit/set_env.sh     # CANN
source .venv/bin/activate
kunai-std gap env                                       # 设备 / 目录 / 可移植性三件事
bash scripts/gap_npu_smoke.sh npu:0 6                   # 冒烟：审计 + 13 条 + 驱动状态
kunai-std gap verify --device npu:0 --amp               # 全量验收（bf16）
```

适配要点（都在 `kunai_std/core/nputil.py` 与 `core/portability.py` 里）：

| 事项 | 做法 |
|---|---|
| 设备选择 | `--device npu:0` 或 `KUNAI_DEVICE=npu:0`，统一走 `core.device.resolve`（npu → cuda → cpu），并 `torch.npu.set_device` 设当前卡 |
| 混合精度 | `--amp` 在 NPU/CUDA 上用 **bfloat16**（910B 首选，fp16 有算子会回落），损失始终在 fp32 算；CPU 上 `--amp` 是空操作 |
| 算子兼容 | `index_reduce(amax)` 在部分昇腾版本不可用 → `nputil.segment_max` 自动兜底（按图循环，可微） |
| 多卡 | G12 自动切 `hccl` + `env://` 初始化 + 每 rank `set_device`；gloo/hccl 都不支持 `ReduceOp.AVG`，改 SUM 再除 |
| 路径 | 一律走 `core.config.load()`（Linux 默认 `/data/kunai`），不依赖 cwd；无写权限自动退 `~/.kunai` |
| 中文图 | `core.fonts` 只选本机已装字体；Linux 上建议 `apt install fonts-noto-cjk`，否则汉字是方框（不报错） |
| 审计 | `python -m kunai_std.core.portability --all --strict`：写死 cuda、fp64、pin_memory、盘符路径、Windows API 等 12 条规则，有一条 high 就非零退出，可进 CI |

---

## 6. 建议的装机目录（照此布局，后面所有命令可直接复制）

```
/opt/
├─ kunai/                    # 代码（来自 D:\kunai）
├─ kunai/                # 本发行版（README + 脚本）
└─ kunai-envs/
   ├─ train/                 # 环境A：3.11 + torch 2.7.1 + torch_npu
   └─ (推理走 docker，不建 venv)
/data/
├─ kunai/                    # KUNAI_DATA_DIR：原始数据（去标识化后）
│  └─ _outputs/              # 分析产物
├─ models/                   # LLM 权重（只读挂载）
└─ neo4j/                    # 图数据库
/var/log/kunai/              # 服务日志
```

环境变量（写进 `/etc/profile.d/kunai.sh`）：

```bash
export KUNAI_HOME=/opt/kunai
export KUNAI_DATA_DIR=/data/kunai
export KUNAI_PYTHON_EXECUTABLE=/opt/kunai-envs/train/bin/python
export KUNAI_CLINICAL_API_KEY=<32字节随机串>
export KUNAI_LLM_BASE_URL=http://127.0.0.1:8100/v1
export KUNAI_LLM_MODEL=qwen2.5-14b
export MPLBACKEND=Agg
export OMP_NUM_THREADS=8
export DISABLE_VIDEO=true
```

> 只走 `kunai_paths.py` 的路径解析，**不要在方案里写死 `/opt/kunai`**——仓库换位置后自动生效。

---

## 7. 医生怎么用（培训材料，可直接发群）

| 场景 | 操作 | 命令/入口 |
|------|------|----------|
| 做一张规范三线表 | 门户 → 脚本 → 临床统计 → 三线表 → 上传 CSV | `kunai-run medstat 02_three_line_table` |
| 做生存分析 + KM 曲线 | 同上，选 10 | `kunai-run medstat 10_survival_analysis` |
| 做临床预测模型（ROC/DCA/Nomogram） | 选 13 | `kunai-run medstat 13_clinical_prediction_model` |
| 跑一篇完整影像组学论文 | 门户 → 论文方案 → 选 sol1/sol2 | `kunai-run sol1` |
| 3D 深度学习（需 NPU） | 选 sol12/sol36 | `kunai-run sol12` |
| 问病历/文献问题 | 门户 → 研究顾问 | 浏览器直接问 |
| 查图谱（证候-方剂-靶点） | 门户 → 知识图谱 | 浏览器直接查 |

**三条使用约定**（写进科室规范）：

1. 数据先经 `webapp` 的"去标识化"入口处理，原始 DICOM 不进 `/data/kunai`；
2. 每次分析都产生 `run_id` 与 SHA-256 审计记录，论文方法学部分可直接引用；
3. AI 生成的医学结论（方剂、剂量、机制）**必须人工核对**，不得直接进病历。

---

## 8. 故障排查（按报错关键词查）

| # | 报错/现象 | 根因 | 处理 |
|---|----------|------|------|
| E01 | `npu-smi info` 无输出/报错 | 驱动未装或未加载 | 找信息科装 HDK；`ls /dev/davinci*` 应存在 |
| E02 | `import torch_npu` 报 `undefined symbol` | torch 与 torch_npu 版本不匹配 | 按 §4.3 矩阵重装，**先卸 torch 再装** |
| E03 | `torch.npu.is_available() == False` | 容器未映射 `/dev/davinci*`，或 CANN 环境未 source | `--device=/dev/davinci0 --device=/dev/davinci_manager --device=/dev/hisi_hdc`；`source set_env.sh` |
| E04 | `pip` 把 torch 升级成别的版本 | 装 torch_npu 未加 `--no-deps` | 重装：`pip install --no-deps --force-reinstall torch_npu-*.whl` |
| E05 | `RuntimeError: pin_memory is not supported` | DataLoader 锁页内存 | 确认 `npu_boot.pth` 已生效；或手动 `pin_memory=False` |
| E06 | `No module named 'acl'` | CANN 的 python 接口未装 | 装 `Ascend-cann-toolkit` 的 python 组件，或忽略（非必需） |
| E07 | 训练速度只有 CPU 水平 | 垫片未生效，走了 `cpu` 分支 | `python -c "import torch;print(torch.cuda.is_available())"` 应为 True（垫片后） |
| E08 | `doctor.py` 报 Python 版本 FAIL | 硬编码 3.13 | 执行 §4.7 的 sed |
| E09 | 门户打不开（外网机器） | `host: 127.0.0.1` | 改 `config.yaml` 为 `0.0.0.0`，并确认防火墙放行 8000 |
| E10 | 门户能开，跑脚本报 `Permission denied` | `KUNAI_ALLOW_SCRIPT_EXECUTION` 默认关闭 | 研究环境显式 `export KUNAI_ALLOW_SCRIPT_EXECUTION=1` |
| E11 | vLLM 容器起不来 | 镜像 tag 与 CANN 不匹配 | 用与宿主机 CANN 对应的 tag，**不要自己拼环境** |
| E12 | 中文路径乱码/找不到文件 | locale 未设 UTF-8 | `export LANG=C.UTF-8`；文件名避免空格 |

---

## 9. 医院合规与安全（上线前必须过这一节）

| 项 | 要求 | kunai 侧落地 |
|----|------|-------------|
| 数据不出院 | 全部计算在本机/内网 | 默认无外联；`KUNAI_LLM_BASE_URL` 指向内网服务 |
| 去标识化 | DICOM 头清 PHI（姓名/ID/生日/机构） | `webapp` 去标识化入口 + `medtools` |
| 访问控制 | 分角色：researcher < clinician < admin | `X-Kunai-Role` + `KUNAI_CLINICAL_API_KEY`（HMAC 比较） |
| 审计留痕 | 每次任务/模型登记有 SHA-256 | `webapp/var/kunai-clinical.sqlite3` 或 PostgreSQL |
| 密钥管理 | 不落代码库 | `.env` / systemd `Environment`，权限 600 |
| 网络 | 仅内网，反向代理终止 TLS | Nginx + 自签/院内 CA |
| 数据备份 | 审计库与产物定期备份 | `/data/kunai/_outputs` + sqlite 每日快照 |
| 伦理 | 人体数据须 IRB 批件 | 批件号登记在项目元数据 |

> 提醒：`OnekeyPlatform` 的做法是 `host=0.0.0.0` + 零鉴权 + 任意路径读写，**不能照搬**。kunai 的 API Key + RBAC + 路径沙箱是必须保留的底线。

---

## 10. 验收清单（逐项打勾，全过才算交付）

**环境层**
- [ ] `npu-smi info` 显示全部卡 Health OK
- [ ] `python -V` = 3.11.x（venv 内）
- [ ] `torch.__version__` = 2.7.1，`torch_npu.__version__` = 2.7.1.postN
- [ ] `torch.npu.is_available()` = True，`device_count()` = 卡数
- [ ] `python /opt/kunai/verify_npu.py` 六线全 OK/SKIP
- [ ] `python doctor.py` 无 FAIL

**缺口线层（G1–G13，2026-11 新增）**
- [ ] `kunai-std gap env` 设备/目录/审计三项全绿
- [ ] `python -m kunai_std.core.portability --all --strict` 退出码 0
- [ ] `bash scripts/gap_npu_smoke.sh npu:0 6` 13/13 通过，`gap_verify_npu_0.csv` 已生成
- [ ] `kunai-std gap verify --device npu:0 --amp` 全量跑完（G12 能看到 hccl 与加速比）

**功能层（每线至少跑通 1 个）**
- [ ] 统计：三线表 + 生存分析出图
- [ ] 机器学习：sol1 出 ROC/校准/DCA
- [ ] 深度学习：sol12 训练 3 epoch 且在 NPU 上（`npu-smi info` 看到进程占用）
- [ ] 大模型：`curl /v1/models` 通 + RAG 问答带引用
- [ ] 知识图谱：写入 ≥100 节点并可视化为网络图
- [ ] 智能体：一个研究工作台从选题跑出提纲

**运维层**
- [ ] systemd 服务开机自启，重启后门户可用
- [ ] 断网状态下全流程可跑（离线 wheelhouse 已验证）
- [ ] 审计库有记录，`run_id` 可追溯到产物
- [ ] 备份脚本已挂 crontab

---

## 11. 已知限制与路线图

| 限制 | 影响 | 计划 |
|------|------|------|
| `torch.cuda` 垫片是"兼容层"而非"原生适配" | 少数第三方 CUDA 扩展不可用 | 逐模型改用 `kunai_device.get_device()` 原生写法（P1） |
| `medstat` 缺 4 个 Zstats 模块 | 信效度/meta/合并/标准化需绕行 | 按 §5.1 优先级补（P1） |
| 仅验证 910B | 300I Duo / 910C 未压测 | 给出机型矩阵后再宣称支持（P2） |
| 未做多卡并行（DDP/HCCL） | 大模型训练受限 | vLLM-Ascend 已支持 TP，训练侧待评估（P2） |
| 门户前端为通用版 | 未针对医生做中文引导 | 复用 WorkBuddy 前端改造（P2） |

---

## 附录 A：一键安装脚本用法

```bash
bash /opt/kunai/install_npu.sh --help
bash /opt/kunai/install_npu.sh --dry-run          # 先看它要做什么
sudo bash /opt/kunai/install_npu.sh --torch-npu 2.7.1.post10 --py 3.11
```

脚本做 7 件事（幂等，可重复执行）：自检架构/NPU → 建 venv → 装 torch+torch_npu → 装 requirements → 装垫片 → 生成 `kunai-run` / `kunai-web` 命令 → 跑自检。

## 附录 B：本目录文件说明

| 文件 | 作用 |
|------|------|
| `README.md` | 本文档（唯一事实源） |
| `requirements-npu.txt` | NPU 环境依赖（不含 torch/CUDA） |
| `npu_compat.py` | CUDA→NPU 运行时垫片（可一键卸载） |
| `verify_npu.py` | 六线自检脚本，输出 PASS/FAIL 表 |
| `install_npu.sh` | 幂等安装脚本（支持 `--dry-run`） |
| `scripts/sync_kunai.sh` | 把 `D:\kunai` 同步成 Linux 可跑副本（排除 12GB 数据/压缩包） |
| `scripts/check.sh` | 医生用的 10 秒体检 |
| `scripts/kunai-run.sh` | 统一运行入口（sol / medstat / llm / kg / agent） |
| `scripts/kunai-web.sh` | 门户启停（systemd 优先，pid 兜底） |
| `医生快速上手卡.md` | 一页纸，打印贴机房 |
| `kunai_std/` | **标准代码库**（六线统一接口 + 测试 + 示例，见其 README） |

## 附录 C：与 CUDA 版的差异清单（迁移时逐条核对）

| 项 | CUDA 版（D:\kunai） | NPU 版（本发行版） |
|----|--------------------|-------------------|
| 系统 | Windows | Linux（Ubuntu 22.04 / openEuler 22.03） |
| Python | 3.13 | 3.11 |
| torch | 2.7.1+cu118 | 2.7.1（CPU wheel）+ torch_npu |
| 设备选择 | `torch.cuda.is_available()` | `npu_compat` 垫片 / `KUNAI_DEVICE` 环境变量 |
| 依赖文件 | `requirements-gpu.txt` | `requirements-npu.txt` |
| 大模型 | 本地直跑 / Ollama | vLLM-Ascend 独立容器（OpenAI 兼容） |
| 路径 | `E:\kunai` 硬编码需清理 | 全部走 `kunai_paths.py` |
| 自检 | `doctor.py`（要求 3.13） | `verify_npu.py` + 放宽后的 `doctor.py` |

## 附录 D：参考来源

- 昇腾 CANN 与 torch_npu 版本对应（2026-11 核对）：torch_npu 2.7.1.post10 ↔ CANN 9.1.x；2.7.1.post4 ↔ CANN 9.0.0；2.7.1.post2 ↔ CANN 8.5.0
- vLLM-Ascend 0.30.0 组合：CANN 9.2.1 + torch 2.10.0 + torch_npu 2.10.0.post7（**与训练环境分离**）
- 风暴统计 Zstats 模块清单：https://www.medsta.cn/software
- kunai 仓库内：`docs/医学AI通用技术资产库.md`、`docs/数据接入与模块衔接规范.md`、`docs/arch/PACKAGES_MAPPING.md`

> 版本号会随昇腾发布变化。**每次装机都以 `cat /usr/local/Ascend/driver/version.info` + 昇腾官方 COMPATIBILITY 表为准**，本文档仅给出经核对的选择规则与验证方法。
