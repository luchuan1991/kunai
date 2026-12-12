# 远程 2 号机部署指南：kunai 平台 + pretrain 权重大本营

> 目标：把本机（Windows）的 kunai 仓库与 5.7GB 预训练权重大本营同步到远程 2 号机
> （GPU 环境），完成"彻底离线化 + 全量 load() 实测"验证。
> 约定：**本机只做编辑/轻量调试，所有 GPU 训练/推理/权重加载验证在远程 2 号机执行**。

---

## 0. 已实测的远程环境（2026-08-14 探测）

| 项 | 实测值 | 影响 |
|----|--------|------|
| SSH 别名 | `2haoji`（~/.ssh/config 已配置：dell@100.77.176.91，ed25519） | 直接用 `ssh 2haoji`，无需再配 |
| 系统 | Windows（DESKTOP-SVO3KOS），**默认 shell 是 cmd** | 远程命令必须 cmd/PowerShell 语法，不能用 bash 语法 |
| Python | `C:\ProgramData\Anaconda3\python.exe`（3.9.7，PATH 首个） | 直接用 `python` |
| torch | **2.7.1+cu118，`torch.cuda.is_available()=True`** | GPU 可用，无需重装 |
| GPU | **RTX 4090，49,140 MiB** | 全量加载无压力 |
| git / tar | `D:\Program Files\Git`、`C:\Windows\System32\tar.exe`（bsdtar） | 传输可用 tar 管道 |
| rsync | 未安装 | 传输用 **tar+ssh 管道**（推荐）或 scp |
| kunai 目录 | 远程不存在，需全新部署 | 首次全量同步 |
| 磁盘 | C: 42G 空闲 / D: 140G / **E: 2TB 空闲**（另有 F:1.5T、G:4.1T） | **部署到 E:\kunai** |

> SSH 连接时出现的 "post-quantum key exchange" 警告为本机 OpenSSH 9.x 客户端对旧服务端的提示，**无害**，可忽略。

---

## 1. 部署前确认（3 个选项）

| # | 选项 | 建议 |
|---|------|------|
| A | 部署路径 | **E:\kunai**（2TB 空闲，容纳 data 11G + pretrain 5.7G 后仍宽裕） |
| B | data/（11G 科研数据）是否同步 | **首次不传**（验证只需代码+权重）；需要跑真实数据实验时再同步 |
| C | 远程是否新建 conda 环境 | **不新建**，直接用 Anaconda 3.9.7（torch 已就绪），仅补装 einops |

---

## 2. 步骤一：传输代码（tar+ssh 管道，排除重型目录）

在本机 Git Bash 执行（`cd /e/kunai`）：

```bash
cd /e/kunai

# 代码包（排除 .git / 数据 / 权重 / 归档 / 训练产物 / 缓存）
tar --exclude=.git --exclude=.workbuddy --exclude=data --exclude=pretrain \
    --exclude=_archive --exclude=zkey_envs --exclude='*/outputs' \
    --exclude='*/checkpoints' --exclude='*.pth' --exclude='*.pt' \
    --exclude='__pycache__' --exclude='.venv' --exclude='site' \
    -cf - . \
  | ssh 2haoji "mkdir \"E:\kunai\" 2>nul & tar -xf - -C E:\kunai"

# 远端校验（应看到 packages / scripts / tests / pretrain 等之外的文件）
ssh 2haoji "dir /b E:\kunai"
```

**备选（scp，慢但直观）**：
```bash
scp -r -C /e/kunai/packages /e/kunai/scripts /e/kunai/tests /e/kunai/docs \
    /e/kunai/README.md /e/kunai/pyproject.toml 2haoji:/e/kunai/
```

---

## 3. 步骤二：传输权重 pretrain/（5.7GB）

```bash
cd /e/kunai

tar -C pretrain -cf - . \
  | ssh 2haoji "mkdir \"E:\kunai\pretrain\" 2>nul & tar -xf - -C E:\kunai\pretrain"

# 校验：权重文件数应为 26，MANIFEST/README/load_pretrained.py 同步在内
ssh 2haoji "dir /b /s E:\kunai\pretrain\*.pth E:\kunai\pretrain\*.pt | find /c /v \"\""
```

> 说明：
> - 大文件传输建议放在**同一局域网的稳定时段**（100.77.x.x 为 Tailscale 类组网地址，速度取决于实际链路）。
> - tar 管道**不支持断点续传**；若中断，重跑同一条命令即可（覆盖式，幂等）。
> - 需要断点续传时可改用 `scp -r -C`（按文件粒度，重传只覆盖已损坏/未完成文件）。

---

## 4. 步骤三：远程环境准备

```bash
ssh 2haoji "python -m pip install einops -q"
# einops 为 meddl/backbones vits/vit_3d.py 的依赖（vit3d 自动建模需要）
# monai 可选（部分 backbones 用到）；pytest 通常已随 Anaconda 安装
ssh 2haoji "python -m pytest --version"
```

---

## 5. 步骤四：部署验证（核心）

### 5.1 全量 load() 实测（GPU）

```bash
ssh 2haoji "cd /d E:\kunai && python scripts\verify_hub_loads.py"
```

预期：torchvision 14 个 + meddl 2 个（unet_basic / vit3d）逐项 `✅ PASS`，manual 权重 `⏭ SKIP`，
`PASS=16  FAIL=0  SKIP=10`，退出码 0。

- 若 `vit3d` FAIL：state_dict 键名与示例参数不符（`--vit3d-depth` 等 9 个参数可调），按报错调整后重跑：
  `python scripts\verify_hub_loads.py --vit3d-depth 16 --vit3d-dim 256`
- 若 `unet_basic` FAIL：`in_ch/num_classes` 与训练时不一致，改为 `--keys unet_basic` 单独排查。

### 5.2 彻底离线化冒烟（patch_offline）

```bash
ssh 2haoji "cd /d E:\kunai && python -c \"import sys; sys.path.insert(0,'pretrain'); sys.path.insert(0,'packages/meddl'); import meddl; meddl.pretrained.patch_offline(); from backbones.models import alexnet; m=alexnet.alexnet(pretrained=True); print('OFFLINE_OK', sum(p.numel() for p in m.parameters())/1e6, 'M params')\""
```

预期输出：`OFFLINE_OK 61.1 M params`（AlexNet 本地加载成功，全程 0 联网）。

### 5.3 测试套件

```bash
ssh 2haoji "cd /d E:\kunai && python -m pytest tests\test_pretrain_hub.py -q"
```

预期：`19 passed`（真实 torch 下，fake-torch 用例仍通过——monkeypatch 覆盖 sys.modules）。

---

## 6. 更新与回滚

**增量更新**（代码或权重变动后，重跑对应步骤的同一条 tar 命令即可，覆盖式幂等）：
- 仅代码：重跑步骤二的 tar（排除项不变）
- 仅权重：重跑步骤三的 tar（或只传变动文件：`scp -C pretrain/classification/cnn/resnet/resnet50.pth 2haoji:/e/kunai/pretrain/classification/cnn/resnet/`）

**回滚**：
- 代码：远程 `git init && git checkout <commit>` 不可用（无 git remote）；用本机历史快照覆盖即可。
- 权重：以 MANIFEST.json 的 sha256 为准，远程执行 `python -m pretrain.load_pretrained` 的
  `verify("resnet50")` 等校验；不一致说明传输损坏，重传该文件。

---

## 7. 常见问题

| 现象 | 原因 / 处理 |
|------|------------|
| ssh 提示 post-quantum 警告 | OpenSSH 客户端对新协议提示，**无害**，忽略 |
| 远程命令报「不是内部或外部命令」 | 远程默认 shell 是 cmd，必须用 cmd 语法（`&` 分隔、`\` 路径、`2>nul`），不要用 `&&`/`/`/`2>/dev/null` |
| tar 管道传输中断 | 重跑同命令（覆盖式）；或改 scp -r -C 获得文件级续传 |
| verify_hub_loads 里 vit3d FAIL | 权重训练参数与示例不同，用 `--vit3d-*` 调整重跑 |
| 远程 python 不是 Anaconda | `where python` 确认；或改用绝对路径 `C:\ProgramData\Anaconda3\python.exe` |
| einops 缺失导致 vit3d 构建失败 | `python -m pip install einops`（步骤四） |

---

## 8. 检查清单（部署完成判定）

- [ ] `ssh 2haoji "dir /b E:\kunai"` 看到 packages / scripts / tests / docs
- [ ] 远程 `pretrain` 下 26 个权重 + MANIFEST.json + README.md + load_pretrained.py 齐全
- [ ] `python scripts\verify_hub_loads.py` → PASS=16 FAIL=0（vit3d/unet 含在内）
- [ ] patch_offline 冒烟 → `OFFLINE_OK 61.1 M params`
- [ ] `python -m pytest tests\test_pretrain_hub.py` → 19 passed
- [ ] 权重 sha256 抽查：`python -c "import sys; sys.path.insert(0,'pretrain'); import load_pretrained as L; print(L.verify('resnet50'))"` → True

> 部署完成后，远程 2 号机的 GPU 训练/推理统一走 `ssh 2haoji` 执行，本机保持"编辑 + 轻量调试"的职责边界。
