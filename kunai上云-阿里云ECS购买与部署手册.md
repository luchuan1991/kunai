# kunai 平台上阿里云 ECS + AutoDL：多用户版购买与部署手册

> 面向场景：**给别人用**——多人注册、各自独立的任务与数据、按套餐算力配额。
> Web 服务放**阿里云大陆节点走 ICP 备案**，重算力（训练 / 批量推理）放
> **AutoDL 按量 GPU**，两边用 kunai 已有的 `medcompute.autodl` 通道对接。
> 编写日期：2026-12-09。价格以官网当日为准，文中为当时检索到的活动价。

> **阅读顺序建议**：先看第 0 节（多用户现状诊断），再决定买什么规格。
> 多用户不是把服务挂上公网就行，有几个地方现在还不满足，买完再改会返工。

---

## 第 0 节：多用户现状诊断（决定配置的关键）

我把多用户相关的代码逐项查了一遍。结论分三类：

### 已经做好的（不用改）

| 能力 | 现状 | 位置 |
|---|---|---|
| 账号体系 | 手机号/邮箱注册、PBKDF2 加盐、角色（user/admin/disabled）、停用 | `accounts.py` |
| 会话 | 7 天 TTL、可吊销、SSO 一次性票据 | `accounts.py`、`api/account.py` |
| 任务数据隔离 | 任务表带 `user_id`，列表**只返回自己的**，详情做 `_assert_owner` 校验 | `api/agent.py`、`agent_store.py` |
| 算力配额 | 每个账号有 `compute` 余额，任务创建前校验 ≤0 直接 402 | `api/agent.py` |
| 套餐定义 | Free / Plus 19.9 / Pro 59.9 / Max 199.9 / Ultra 599.9，含算力、GPU 小时、并发数、磁盘 | `accounts.py` |
| 管理员重置密码 | 后台按钮 + 接口，重置即吊销旧会话 | 上一轮刚做 |
| 鉴权中间件 | 默认拒绝，白名单显式放行，501 个路由里 177 个已带 `Depends(current_user)` | `security.py` |

### 必须在上线前补的（否则多用户会出事）

| # | 问题 | 后果 | 严重度 |
|---|---|---|---|
| **1** | **项目（projects）没有 `user_id`**：`project_store` 里查不到任何用户字段，`list_projects` 直接 `store.list()` 返回全部 | **A 看到 B 的全部研究方案、患者去标识数据、进度** | 高 |
| **2** | **并发上限没生效**：套餐里定义了 `parallel`（2–50），但 `agent_runner.launch()` 是无限制起线程，任何人的任务都会立刻开跑 | 10 个人同时点“开始”，ECS 上 10 个 Python 任务抢 CPU；2核4G 会直接卡死 | 高 |
| **3** | **免费用户可无限注册**：注册只校验手机号/邮箱，无短信验证 | 外部人批量注册，即使算力为 0 也能匿名刷读接口 | 中 |
| **4** | **GPU 小时只定义未扣减**：套餐里有 `gpu_hours`，但提交 AutoDL 任务时没有扣减逻辑 | 有 token 的用户可以把 AutoDL 账单刷爆 | 高 |
| **5** | **磁盘配额未隔离**：`disk_gb` 只是套餐字段，上传文件不按用户分目录、不校验总量 | 一个人传满 80 G 系统盘，所有人一起挂 | 中 |
| **6** | 上传文件与产物落在 `var/uploads`，全部用户共享一个目录 | 文件名可猜的话，可能越权下载 | 中 |

### 上云前必须配的开关

| 环境变量 | 值 | 不设的后果 |
|---|---|---|
| `KUNAI_SECURITY` | **strict** | 所有 GET 接口匿名放行，论文库、任务列表、临床数据浏览器全部公开 |
| `KUNAI_REQUIRE_LOGIN` | **1** | 未登录直接能进首页 |
| `KUNAI_LLM_BASE_URL` | 外部 API | `chat.py` 写死 `127.0.0.1:11434`，服务器无 Ollama，对话功能全挂 |
| `KUNAI_AUTODL_TOKEN` | 你的 token | GPU 任务无法提交 |
| `KUNAI_ADMIN_USERS` | `1` | 第一个注册的账号即管理员，务必确认是你自己 |

**建议的推进顺序**：先按第 1 节买机器 → 我补掉上面 6 个问题 → 再开给别人注册。
现在就把注册入口开放出去，第 1、2、4 条会在一天内出问题。

---

## 一、阿里云 ECS 推荐（多用户版，和你截图那台不同）

**多用户和单人自用的规格要求不一样。** 自用 2核4G 够，给别人用要考虑并发任务的 CPU 争抢。

### 你截图里的三处必须改

你选的是 **通用算力型 u2i · 2 vCPU 4 GiB**，方向对，但：

| 截图项 | 你现在 | 改成 | 为什么 |
|---|---|---|---|
| 实例规格 | 2 vCPU 4 GiB | **4 vCPU 8 GiB**（见下表） | 多用户时 2 核会被 2–3 个并发任务吃满；4G 内存在同时跑 2 个 pandas 任务时开始换页 |
| 系统盘 | ESSD 40 GiB | **100 GiB** | `static/draw` 377 MB + 依赖 2.7 GB + 每个用户的分析产物，40 G 一周就会满 |
| 公网带宽 | 固定 1 Mbps | **5 Mbps 起**（10 M 更好） | 1 Mbps ≈ 128 KB/s，多人同时开页面会互相拖慢 |

镜像仍然要选 **Ubuntu 24.04 LTS 64 位**（你截图显示“镜像选项不能为空”，不选无法下单）。

### 三个档位的对比，按用户数选

| 方案 | 配置 | 年价（检索价） | 能支撑 | 建议 |
|---|---|---|---|---|
| **C. u1 4核8G 特价** | 4核8G / 5M / 80G ESSD Entry | 约 **955 元** | **5–10 人**日常用，2–3 人同时跑任务 | **多用户起步推荐**，独享 CPU、续费同价 |
| **D. u2i 4核8G**（你截图升级版） | 4核8G / 5M / 100G | 年付 3 折，约 1042 元 | 5–10 人，配置可弹性升降 | 不锁续费价；要灵活调配置就选它 |
| E. u1 2核4G 特价 | 2核4G / 5M / 80G | **199 元** | **你 + 1–2 个同事** | 人少先起步，后面在线升配到 4核8G |
| F. 经济型 e 2核2G | 2核2G / 3M / 40G | 99 元 | 只能挂展示页 | **多用户绝对不要选**，2 人同时用就会 OOM |

**我的推荐：C（u1 4核8G，约 955 元/年）。**
理由：多用户场景下 CPU 争抢是真实痛点——你的平台每跑一个分析任务就是一个 Python 进程，2 核放两个就开始排队。4核8G 是“5–10 人能用得舒服”的最低线，再往上是 Max 套餐用户才需要。

如果只想先给自己和两三个同事用（第 1–2 个月），**先买 E（199 元 2核4G）**，阿里云支持在线升配到 4核8G，差价按剩余时长折算，不会浪费。

> **备案提醒**：给别人用就必须有**域名 + ICP 备案**。备案是主体资质，个人备案不能用于经营性网站；如果你要收订阅费（Plus/Pro/Max 都是付费套餐），**需要企业备案 + 可能还要 ICP 经营许可证**。这一点比配置重要，见第 2 节。

### 还要买的东西（多用户必需）

| 项 | 规格 | 价格 | 必要性 |
|---|---|---|---|
| 数据盘 | 100 GB ESSD | 30–60 元/年 | **强烈建议**：多用户产物增长快，系统盘留干净便于重装 |
| 域名 | .com 83 元/首年 | — | 多用户必须，IP 访问无法建站备案 |
| 对象存储 OSS | 按量，约 0.12 元/GB/月 | 用多少算多少 | 可选：把用户上传文件放 OSS，减轻 ECS 磁盘压力 |
| 短信服务 | 约 0.045 元/条 | — | 如果要做手机号验证（防批量注册） |

---

## 二、AutoDL GPU 推荐（多用户版的关键变化）

单用户时你只要管自己跑什么；多用户时**你要防的是别人把你的 AutoDL 账单刷爆**。选卡原则不变，但多两件事要设计。

### 选卡：仍然 4090 为主

| 场景 | 推荐卡 | 显存 | 时价（2026-12 检索） | 理由 |
|---|---|---|---|---|
| **主力：论文复现、7B LoRA 微调、影像分割、批量推理** | **RTX 4090 24G** | 24 GB | **约 1.88 元/时** | 覆盖 80% 的用户需求；24 G 是当前性价比拐点 |
| 省钱：跑通宵的批处理 | RTX 3090 24G | 24 GB | 约 1.32 元/时 | 同显存便宜 30%，慢一点但便宜 |
| 显存吃紧：13B 模型、多模态融合 | RTX 5090 32G | 32 GB | 约 2.78 元/时 | 只在 24 G 确实 OOM 时上 |
| 全参微调（少数人用） | A800/H800 80G | 80 GB | 5.6–10 元/时 | **必须单独审批**，别让人随便开 |
| 不建议 | V100 32G、RTX 6000 24G | — | 1.88 / 10.8 | V100 老架构；RTX 6000 单价虚高 |

### 多用户必须做的三件事

**1. 卡死单次任务时长上限。** 已支持 `KUNAI_AGENT_MAX_MINUTES`，在 `.env.prod` 里设：

```ini
KUNAI_AGENT_MAX_MINUTES=120     # 单个任务最长 2 小时，超时自动停
```

不设的话，一个人提交一个“训练到收敛”的任务，4090 会连跑 48 小时 —— 90 元。

**2. 扣减 `gpu_hours`。** 这是当前最大的漏洞：套餐定义了 `gpu_hours`（Plus 10 / Pro 40 / Max 160 / Ultra 600），但提交 AutoDL 任务时**没有扣减**。有 token 的用户理论上能无限用。上线前必须补上：任务提交时校验余额、运行中按分钟扣、结束结算。

**3. 套餐与规格挂钩。** 建议做成：Free 只能用 3090 且单次 ≤ 30 分钟；Plus 用 4090；Pro 可开 5090；Max/Ultra 才允许 A800/H800。这样成本随收入增长，不会倒挂。

### AutoDL 使用要点（多用户尤其注意）

1. **按量计费**，不要包月。多用户用量是波动的，包月在没有任务时纯浪费。
2. **关机 ≠ 停费**：关机后仍收数据盘存储费（约 0.02–0.05 元/GB/天）。**每个用户的实例必须用完即「释放」**，但释放会清空数据盘 —— 结果要先同步回 ECS。
3. **地域**：西北B区 / 北京B区 卡多，4090 常有空闲。
4. **镜像**：统一用 PyTorch 2.x + CUDA 11.8 基础镜像，不要每个用户自己装环境 —— 你的人力会被“帮我配环境”吃掉。
5. **规格 ID 会变**：`packages/medcompute/autodl.py` 的 `GPU_SPECS` 映射要定期核对官方附录。
6. **结果回收**：AutoDL 实例释放后数据消失。任务完成后必须把产物传回 ECS 或 OSS，这一步要在任务流程里自动化，不能靠用户手动下载。

### 多用户的月度真实成本

假设 8 个活跃用户，各自不同的付费档：

| 项目 | 用量 | 月成本 |
|---|---|---|
| ECS u1 4核8G（年付 955 摊月） | 常开 | ≈ 80 元 |
| 数据盘 100 GB | — | ≈ 4 元 |
| AutoDL 4090 | 合计 120 小时/月（8 人分摊，人均 15h） | ≈ 226 元 |
| AutoDL 存储（多实例数据盘） | 8 × 50 GB | ≈ 12 元 |
| 域名 + OSS | — | ≈ 20 元 |
| **合计** | | **≈ 342 元/月** |

对照套餐定价（Pro 59.9/月 × 8 = 479 元）：**有毛利但要控量**。如果不管 `gpu_hours`，一个人就能把这个毛利吃光——这就是为什么第 2 件事必须做。

---

## 三、两边怎么对接（平台已有代码，只需配 token）

你平台上已经写好了 AutoDL 通道，不用新写代码：

```
app/compute_service.py   → 从 provider_creds().get("autodl") 取凭据
app/compute_source.py    → 读环境变量 KUNAI_AUTODL_TOKEN
packages/medcompute/autodl.py → AutoDLClient / GPU 规格映射
```

**要做的只有三步**：

1. AutoDL 控制台 → 个人中心 → **API 令牌**，复制。
2. 在 ECS 的 `.env.prod` 里加：
   ```ini
   KUNAI_AUTODL_TOKEN=你的token
   KUNAI_AUTODL_BASE=https://api.autodl.com
   ```
3. 重启服务，平台里的 GPU 任务就会自己开到 AutoDL 上，跑完自动关机。

**要注意一处**：`autodl.py` 里的 `GPU_SPECS` 是「展示名 → 规格 ID」的映射（如 `4090` → `v-48g`），这个 ID 会随平台更新变化。第一次用之前，去 https://www.autodl.com/docs/instance_pro_api/ 文末核对一遍现行 ID，对不上要改这个字典，否则会创建失败。

---

## 四、部署步骤（ECS 侧）

以下步骤与前面的 Web 部署完全一致，只列要点；完整命令见本文件后续章节。

```bash
# 1. 系统初始化（Ubuntu 24.04）
sudo apt update && sudo apt upgrade -y
sudo apt install -y python3.12 python3.12-venv git nginx ufw build-essential

# 2. 上传代码（排除 Windows 的 .venv 与本地测试数据）
cd /d/kunai/BaiduSyncdisk
tar --exclude='webapp/.venv' --exclude='webapp/var' --exclude='**/__pycache__' \
    -czf /tmp/kunai.tgz webapp skills packages data
scp /tmp/kunai.tgz kunai@<公网IP>:/tmp/

# 3. 装依赖（torch 用 CPU 源，别拉 CUDA 版白占 2 GB）
cd /srv/kunai/webapp && python3.12 -m venv .venv && source .venv/bin/activate
pip install -e . && pip install -e ".[stat]" && pip install -e ".[imaging]"
# 真的需要 torch 时：
# pip install torch --index-url https://download.pytorch.org/whl/cpu

# 4. 写 .env.prod（多用户必须的六项）
KUNAI_SECURITY=strict              # 不开这个，200+ 接口全部匿名可读
KUNAI_REQUIRE_LOGIN=1              # 未登录不能进首页
KUNAI_ADMIN_USERS=1                # 确认第一个管理员是你
KUNAI_VAR_DIR=/srv/kunai/data/var  # 数据集中一处，便于备份
KUNAI_AGENT_MAX_MINUTES=120        # 单任务上限，防止 GPU 账单失控
KUNAI_LLM_BASE_URL=https://api.deepseek.com/v1
KUNAI_LLM_API_KEY=sk-...
KUNAI_AUTODL_TOKEN=...

# 5. 跑通 → systemd 常驻（4 worker）→ Nginx 反代 → 备案通过后开 80/443
```

---

# 附：原部署手册（完整命令版）

以下为详细步骤，可作为操作时的逐条对照。

---

## 第 0 步：先确认三件事，否则买了也用不上

| 前置条件 | 为什么必须先有 |
|---|---|
| **企业实名**（或已实名的个人账号） | 199 元的 u1 2核4G 是「企业专享」，个人实名买不到这档；个人能买的是 99 元经济型 e（2核2G/40G），内存和磁盘对你都不够 |
| **域名**（.com 或 .cn，已在阿里云完成实名） | 备案的前置条件：域名后缀须在工信部名单内、持有人与备案主体一致 |
| **备案主体材料** | 企业：营业执照、法人身份证、网站负责人身份证（非法人时还要授权书）；个人：身份证。全流程线上，手机拍照上传 |

**备案周期是 7–20 个工作日，这段时间域名不能对外访问**（管局审核期间若被发现能访问会被驳回，更慢）。
所以正确顺序是：**买服务器 → 立刻提交备案 → 备案期间先用 IP + 非 80 端口自己用 → 备案通过再切域名。**

---

## 第 1 步：买哪台

### 推荐下单参数（直接照着填）

| 配置项 | 选择 | 理由 |
|---|---|---|
| 产品 | **云服务器 ECS**（不是轻量） | 你需要挂 400 MB+ 的素材库、跑 Python 长任务、后续可能要挂数据盘；轻量不支持弹性升降配与多块数据盘 |
| 实例规格 | **通用算力型 u1 · ecs.u1-c1m2.large · 2核4G** | 独享 CPU，比共享型 e 稳定；你的服务常驻内存约 600 MB–1.2 GB，4G 有余量 |
| 地域 | **华东1（杭州）** 或 **华北2（北京）** | 你在广东/横琴，杭州延迟更低；备案接入商与地域一致即可 |
| 镜像 | **Ubuntu 24.04 LTS 64位** | 你现有代码在 Windows 上跑，Linux 迁移成本最低的选择；不要选 CentOS（已停更） |
| 系统盘 | **ESSD Entry 80 GB**（活动档自带） | 你的 `static/draw` 377 MB + 依赖约 2 GB + 数据，80 GB 够用但不宽裕 |
| 数据盘 | **另加 100 GB ESSD Entry**（可选，约 30–60 元/年） | 如果你的素材库还要继续增长，或要存分析产物，加一块更安全；不加也能起步 |
| 带宽 | **5 M 固定带宽**（活动档自带） | 5 M ≈ 640 KB/s，约支撑 20–30 人轻量并发；你的用户少，够 |
| 计费 | **包年包月 1 年** | 199 元档续费同价锁至 2029-03-31，每年可按 199 续，长期成本最低 |
| 安全组 | 先只放 **22**（SSH）和 **8000**（临时自测） | 80/443 等备案通过后再开 |

### 价格对照（2026-12 检索）

| 档位 | 配置 | 年价 | 给你的判断 |
|---|---|---|---|
| **u1 2核4G**（推荐） | 2核4G / 5M / 80G | **199 元** | 企业实名专享，续费同价，性价比最高 |
| u1 4核8G | 4核8G / 5M / 80G | 约 955 元 | 以后多人并发再升，账号内可升降配 |
| 经济型 e 2核2G | 2核2G / 3M / 40G | 99 元 | **不建议**：2G 跑 torch 会 OOM，40G 装不下你的 static |
| u2i 4核8G | 年付 3 折 | 约 1042 元 | 不锁续费价，第二年可能涨 |
| 中国香港轻量 | 2核2G / 免备案 | 288 元起 | 想立刻能用、不等备案的过渡方案 |

**额外必花**：域名 .com 83 元/首年（续费 90）、.cn 35 元/首年（续费 39）。
特价档（199 元）**不可叠加优惠券**，别浪费时间领券。

---

## 第 2 步：备案怎么走

1. **域名实名**（1–2 天）：阿里云控制台 → 域名 → 信息模板，实名通过后才能备案。
2. **提交备案**：控制台 → 备案 → 首次备案，选「ECS」作为接入方式，填主体信息 + 网站信息。
   - 网站名称不要写「XX 医疗平台」「XX 医院」这类需要前置审批的词，个人主体尤其容易被驳回。建议写「个人技术博客」「科研工具站」这类中性名称。
   - **医疗健康类内容有前置审批风险**：如果站名/内容被判定为「医疗保健信息服务」，需要《互联网医疗保健信息服务审核同意书》。你现在的用途是自己远程用，网站名称与描述务必避开诊疗服务表述。
3. **阿里云初审**（1–3 个工作日）：常见退回原因是照片模糊、主体与域名持有人不一致。
4. **管局审核**（1–3 周）：期间**网站必须关闭或不能通过域名访问**，安心等。
5. **下发备案号**：拿到后到阿里云「备案 → 我的备案」里操作「添加网站」，然后才能在安全组开放 80/443，并在页脚挂备案号。

> 若你不想等：先开一台**香港轻量（288 元起）** 做过渡，备案通过后再把正式业务迁到大陆 ECS。两边代码完全一样，迁的时候只需改 DNS。

---

## 第 3 步：服务器初始化（拿到 SSH 密码后照抄）

```bash
# 1) 更新系统 + 装基础工具
sudo apt update && sudo apt upgrade -y
sudo apt install -y python3.12 python3.12-venv python3-pip git nginx ufw \
    build-essential libgl1 libglib2.0-0

# 2) 建专用用户（不要用 root 跑服务）
sudo adduser --disabled-password --gecos "" kunai
sudo mkdir -p /srv/kunai && sudo chown -R kunai:kunai /srv

# 3) 防火墙：只开 SSH，80/443 等备案通过后再开
sudo ufw allow 22/tcp
sudo ufw allow 8000/tcp     # 备案期间用 IP:8000 自测，通过后删掉
sudo ufw enable
```

---

## 第 4 步：上传代码

服务器磁盘只有 80 GB，**不要把 `.venv` 传上去**（Windows 的 venv 在 Linux 上不能用），也不要把 `var/` 传上去（本地测试数据）。

```bash
# 在你本机（Git Bash / PowerShell）执行，把代码打包上传
cd /d/kunai/BaiduSyncdisk
tar --exclude='webapp/.venv' --exclude='webapp/var' --exclude='**/__pycache__' \
    --exclude='**/.git' -czf /tmp/kunai.tgz webapp skills packages data

# 上传（把 <IP> 换成你的公网 IP）
scp /tmp/kunai.tgz kunai@<IP>:/tmp/

# 在服务器上解包
ssh kunai@<IP>
cd /srv/kunai && tar -xzf /tmp/kunai.tgz
```

`webapp/static/draw` 有 377 MB，首次上传会比较慢。**如果你想快**：把 `static/draw` 单独走阿里云 OSS + CDN，代码里改成 OSS 地址；短期先用 scp 传，别为这个再折腾。

---

## 第 5 步：装依赖

```bash
cd /srv/kunai/webapp
python3.12 -m venv .venv
source .venv/bin/activate
pip install -U pip
pip install -e .

# 按需装（只装你实际用到的组，别全装）
pip install -e ".[stat]"       # 统计、作图（scipy/statsmodels/lifelines/matplotlib/seaborn）
pip install -e ".[ml]"         # 机器学习
# pip install -e ".[dl]"       # torch：CPU 版约 200 MB，装了会占空间，按需
pip install -e ".[imaging]"    # 影像工具（SimpleITK/pydicom/opencv-headless）
```

> **torch 在服务器上装 CPU 版**：`pip install torch --index-url https://download.pytorch.org/whl/cpu`。默认源会拉 CUDA 版（2 GB+），你的服务器没有 GPU，白白占盘。

---

## 第 6 步：配置环境变量（关键，别跳过）

新建 `/srv/kunai/webapp/.env.prod`：

```ini
# ---- 安全：上公网必须开 strict，否则读接口全部匿名可访问 ----
KUNAI_SECURITY=strict
KUNAI_REQUIRE_LOGIN=1

# ---- 管理员：第一个注册的账号会自动成为管理员；也可以在这里指定 ----
KUNAI_ADMIN_USERS=1

# ---- 数据目录：所有可变数据集中到一处，方便备份 ----
KUNAI_VAR_DIR=/srv/kunai/data/var

# ---- 会话有效期：7 天（默认），按需调整 ----
KUNAI_SESSION_TTL=604800

# ---- 上传上限：20 MB ----
KUNAI_MAX_UPLOAD_MB=20

# ---- 大模型：服务器上没有 Ollama，必须配外部 OpenAI 兼容接口 ----
KUNAI_LLM_BASE_URL=https://api.deepseek.com/v1
KUNAI_LLM_MODEL=deepseek-chat
KUNAI_LLM_API_KEY=sk-填你自己的

# ---- 沙箱：服务器上没装 Docker 就关掉，否则相关页面会报错 ----
# KUNAI_SANDBOX=docker
```

**为什么要 `KUNAI_SECURITY=strict`**：默认的 `normal` 模式下所有 GET 接口匿名放行。你的平台有 200 多个接口，其中包含论文库、临床数据浏览、任务列表——放在公网上等于全部公开。`strict` 会要求除登录/注册/健康检查外的所有请求都带会话。

**关于 Ollama**：`app/api/chat.py` 里默认 `base_url=http://127.0.0.1:11434/v1`。服务器上跑不了 32B 模型，必须改成外部 API，否则对话功能全部失败。

---

## 第 7 步：先手工跑一遍，确认能起来

```bash
cd /srv/kunai/webapp
set -a && source .env.prod && set +a
.venv/bin/python run.py --host 0.0.0.0 --port 8000
```

浏览器访问 `http://<公网IP>:8000/portal.html`，注册第一个账号（会自动成为管理员）。
登录后逐个点：技能市场、实验室、管理后台、科研工作台，确认没有 500。

**这一步必须通过再往下做**，否则 systemd 起来后日志里全是报错，排查更难。

---

## 第 8 步：systemd 常驻（开机自启）

`/etc/systemd/system/kunai.service`：

```ini
[Unit]
Description=kunai medical AI platform
After=network.target

[Service]
Type=simple
User=kunai
Group=kunai
WorkingDirectory=/srv/kunai/webapp
EnvironmentFile=/srv/kunai/webapp/.env.prod
ExecStart=/srv/kunai/webapp/.venv/bin/python run.py --host 127.0.0.1 --port 8000
Restart=always
RestartSec=5
# 日志走 journald，用 journalctl -u kunai -f 看
StandardOutput=journal
StandardError=journal
# 上传文件与产物可能较大，放宽文件句柄
LimitNOFILE=65535

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now kunai
sudo systemctl status kunai
journalctl -u kunai -f        # 看实时日志
```

注意 `--host 127.0.0.1`：**只监听本地**，外部流量统一走 Nginx。这样服务本身不直接暴露。

---

## 第 9 步：Nginx 反代 + HTTPS（备案通过后）

`/etc/nginx/sites-available/kunai`：

```nginx
server {
    listen 80;
    server_name your-domain.com;
    # 备案未通过时把 80 让出去，避免被驳回；通过后换成下面这段
    return 301 https://$host$request_uri;
}

server {
    listen 443 ssl http2;
    server_name your-domain.com;

    ssl_certificate     /etc/letsencrypt/live/your-domain.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/your-domain.com/privkey.pem;

    # 你的 static/draw 有 377 MB 素材，开 gzip 能省不少带宽
    gzip on;
    gzip_types text/css application/javascript application/json image/svg+xml;
    gzip_min_length 1024;

    # 上传与分析产物可能较大，与 KUNAI_MAX_UPLOAD_MB 对齐
    client_max_body_size 25m;

    # 长任务（论文复现、统计跑批）需要长超时，默认 60s 会断
    proxy_read_timeout 3600s;
    proxy_send_timeout 3600s;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

```bash
sudo ln -s /etc/nginx/sites-available/kunai /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx

# 免费证书
sudo apt install -y certbot python3-certbot-nginx
sudo certbot --nginx -d your-domain.com
```

**备案通过后再做这几步**：安全组开 80/443、`ufw allow 80,443/tcp`、`ufw delete allow 8000/tcp`。

---

## 第 10 步：备份

你最怕丢的是两类东西：**账号与会话库**（`var/accounts/account.db`）和**分析产物**（`var/uploads`、`var/analysis`）。

```bash
# 每天凌晨 3 点备份到 /srv/backup，保留 14 天
sudo tee /etc/cron.d/kunai-backup >/dev/null <<'EOF'
0 3 * * * kunai cd /srv/kunai && tar -czf /srv/backup/kunai-$(date +\%F).tgz data/var/accounts data/var/projects 2>/dev/null; find /srv/backup -name 'kunai-*.tgz' -mtime +14 -delete
EOF
sudo mkdir -p /srv/backup && sudo chown kunai:kunai /srv/backup
```

进阶：把 `/srv/backup` 同步到阿里云 OSS（`ossutil cp -r`），避免服务器本身故障导致备份一起丢。

---

## 上云前需要改的代码（我已核查）

| 项 | 现状 | 是否需要改 |
|---|---|---|
| 硬编码 Windows 路径 | **没有**。`config.py` 全部基于 `BASE_DIR` 推导，`KUNAI_VAR_DIR` 可覆盖 | 不用改 |
| 平台分支 | `agent_catalog.py` / `sandbox.py` 有 `os.name == "nt"` 判断，非 Windows 走另一条分支 | 不用改，但要实测实验室页在 Linux 下是否正常显示 |
| 技能目录 | `skill_market.py` 用 `ROOT = parents[2]`，即 `/srv/kunai/skills` | 保持目录结构与本地一致即可 |
| Ollama 默认地址 | `chat.py` 硬编码 `127.0.0.1:11434` | **必须**用 `KUNAI_LLM_BASE_URL` 覆盖 |
| 安全模式 | 默认 `normal`（读接口匿名） | **必须**设 `KUNAI_SECURITY=strict` |
| `torch` | 本地是 CUDA 版 1.16 GB | 服务器装 CPU 版 |

---

## 一次性检查清单

- [ ] 账号已完成企业实名
- [ ] 域名已注册并实名
- [ ] 下单：u1 2核4G / Ubuntu 24.04 / 80G ESSD / 5M（199 元）
- [ ] 安全组只开 22（+ 临时 8000）
- [ ] 提交 ICP 备案，记下受理号
- [ ] 上传代码（排除 .venv / var）
- [ ] 装依赖（torch 用 CPU 源）
- [ ] 写 `.env.prod`：`KUNAI_SECURITY=strict`、LLM 地址、`KUNAI_VAR_DIR`
- [ ] 手工 `run.py` 跑通，注册管理员账号
- [ ] systemd 常驻，`journalctl` 无报错
- [ ] 备案通过 → Nginx + HTTPS → 关掉 8000 端口
- [ ] 备份 cron 生效，测试一次恢复
