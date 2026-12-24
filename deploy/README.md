# kunai 平台上云部署包

> 面向：阿里云 ECS（Ubuntu 24.04），对外开放注册的多用户版。
> 编写日期：2026-12-10。配合 `科研工作台/kunai上云-阿里云ECS购买与部署手册.md` 使用，
> 那份讲**买什么**，这份讲**怎么装**。

## 文件清单

| 文件 | 作用 | 放到哪 |
|---|---|---|
| `.env.prod.template` | 生产环境变量模板，含注释说明 | `/opt/kunai/.env.prod`（改名） |
| `kunai.service` | systemd 服务单元 | `/etc/systemd/system/` |
| `nginx-kunai.conf` | Nginx 反向代理 + TLS | `/etc/nginx/sites-available/kunai` |
| `install.sh` | 一键安装脚本（幂等） | 仓库内直接跑 |
| `setup-runtime.sh` | R 统计栈 / PyTorch / plotly·shap / 中文字体补齐（国内镜像） | 仓库内直接跑 |
| `verify_runtime.sh` | 运行时体检（1.5KB 输出，适合远程 exec） | 仓库内直接跑 |
| `init_data_dir.sh` | `/data/kunai` 结构 + 归属 + 变量核对（幂等） | 仓库内直接跑 |
| `attach_data_disk.sh` | 买盘后一键挂 `/data` + 迁移数据（默认只探测） | 仓库内直接跑 |
| `disk_guard.sh` + `.timer` | `/data` 容量哨兵（70/85/92 三档，每天 09:00） | `/etc/systemd/system/` |
| `llm_bootstrap.sh` | 大模型底座：主密钥 + HOME + matplotlib 缓存（幂等） | 仓库内直接跑 |
| `set_llm_key.sh` | 交互式填某家的 API Key（不回显、不进 argv） | 仓库内直接跑 |

## 平台大模型（必做一次）

不配 Key 时聊天/智能体全线不可用，页面提示「平台模型未连接」。Linux 上还有两个坑，
`llm_bootstrap.sh` 一并解决：

1. `kunai` 用户的 `HOME=/opt/kunai` 不可写 → 默认主密钥 `~/.kunai/llm-master.key`
   建不出来，**填了 Key 也保存失败**（报「无法保护或读取模型密钥」）。
   脚本把主密钥放到 `/data/kunai/.secrets/llm-master.key`（32B、0600、kunai）并写
   `KUNAI_LLM_MASTER_FILE`。
2. `KUNAI_LLM_MASTER_FILE` 一旦显式指定，代码**不会自动创建**该文件，必须脚本先生成。
3. Linux 侧密钥是 AES-GCM，依赖 `cryptography`（Windows 走 DPAPI 不需要）——
   `setup-runtime.sh` 已把它纳入必装清单。

```bash
sudo bash /opt/kunai/deploy/llm_bootstrap.sh                 # 底座（幂等，会重启一次服务）
sudo -u kunai /opt/kunai/deploy/set_llm_key.sh deepseek      # 逐家填 Key，Key 只在本机输入
sudo -u kunai /opt/kunai/deploy/set_llm_key.sh codex --model gpt-6.1-sol
```

多家可同时保存，同一时间只有一家生效（`saved` + `provider` 结构，见 `app/llm_config.py`）。
密钥保存后用「测试连接」或 `set_llm_key.sh` 自带的真实调用确认，不要只看“已保存”。

**一个必踩的不一致（已修）**：`set_llm_key.sh` 早期版本没载入 `.env.prod`，于是
`KUNAI_VAR_DIR` 回落到默认的 `webapp/var`，主密钥回落到 `$HOME/.kunai/llm-master.key`，
配置照样显示“已保存 + 测试 200”，但服务读的是 `/data/kunai/var` + `/data/kunai/.secrets`
——**页面上永远未连接**。现在脚本启动即 `. .env.prod` 并把这两个路径打印出来，
看到 `VAR_DIR=/data/kunai/var MASTER_FILE=/data/kunai/.secrets/llm-master.key` 才是对的。
任何脚本/CLI 只要碰 `llm_config`，都必须先载入这份 env。

浏览器侧入口：工作台聊天区的模型/设置按钮（`static/assets/llm_connect.js`）。

| `kunai-watchdog.sh` + `.timer` | 健康探针：进程活着但 HTTP 卡死时自动重启 | `/etc/systemd/system/` |

## 数据目录（/data）

所有运行期数据都在 `/data/kunai`，代码目录 `/opt/kunai` 只放代码和虚拟环境：

| 路径 | 内容 | 由谁指定 |
|---|---|---|
| `/data/kunai/var` | 平台主数据（uploads / analysis / projects / accounts / agent） | `KUNAI_VAR_DIR` |
| `/data/kunai/db` | 临床库 `kunai-clinical.sqlite3` | `KUNAI_CLINICAL_DB_PATH` |
| `/data/kunai/raw`、`backup`、`logs` | 原始数据、备份、日志 | 约定 |
| `/data/kunai/webapp-var` | `/opt/kunai/webapp/var` 软链目标（兜住按相对路径写文件的模块） | 软链 |
| `/data/kunai/repo-var` | `/opt/kunai/var` 软链目标（同上） | 软链 |

日常只跑 `init_data_dir.sh` 即可（建目录、改归属、核对变量、报占用、探活）。
**未挂独立数据盘时** `/data` 与 `/` 同盘，系统盘坏则数据一起丢 —— 买盘后执行：

```bash
sudo bash /opt/kunai/deploy/attach_data_disk.sh          # 只探测，确认候选盘
sudo bash /opt/kunai/deploy/attach_data_disk.sh --yes    # 格式化 + rsync + 改 fstab，停机 3-5 分钟
```

迁移触发条件：`disk_guard` 报 `/data` ≥ 85%，或用户规模到 30 人。
哨兵只写日志不动数据：`journalctl -u kunai-diskguard` / `/var/log/kunai-disk.log`。

## 运行时环境（与本地对齐）

`env/runtime_manifest.toml` 是唯一权威清单：Python base/stat/viz/ml、R 25 个包、中文 TeX。
服务器上补齐只需一条命令，全部走国内镜像（apt→阿里云、pip→阿里云、CRAN→清华）：

```bash
sudo bash /opt/kunai/deploy/setup-runtime.sh              # Python + R
sudo bash /opt/kunai/deploy/setup-runtime.sh --with-latex  # 另装 TeX Live 中文
bash /opt/kunai/deploy/verify_runtime.sh                  # 体检，看 py-missing / R missing
```

幂等：已满足的项跳过；R 包在后台编译（`tail -f /tmp/kunai-r-install.log`），
不阻塞正在跑的服务。日志：`/var/log/kunai-setup-runtime.log`。

**R 版本约束（2026-12 实测）**：Ubuntu 22.04 自带 R 4.1.2，而最新 `ggplot2 4.x` 依赖 `S7`，
`S7` 只发 R ≥ 4.2 的包 —— 所以脚本里把 `ggplot2` 锁 3.5.2、`cobalt` 4.5.1、`WeightIt` 0.14.2、
`meta` 6.5-0，这四个必须**同时**降级，单独装 `WeightIt` 会把 `ggplot2` 拖到 4.x 然后失败。
要彻底摆脱这个约束，就升级 R（清华 CRAN apt 源 `jammy-cran40`），代价是全套 R 包重编译约 40 分钟。

**GPU**：这代 ECS 是 CPU 机型，`torch 2.x+cpu` 即正确终态，`torch.cuda.is_available()` 为 False
不是故障。换 GPU 机型时按 `requirements-gpu.txt` 头部顺序装 cu118 wheel（国内可用
`https://mirror.sjtu.edu.cn/pytorch-wheels/cu118`），先验 `torch.cuda.is_available()` 再装其余包。


## 下单前确认：3 个价格陷阱

截图上那份 ¥4597.94 的订单**不建议照付**，有三处要改：

| 项 | 截图值 | 改为 | 理由 |
|---|---|---|---|
| 实例规格 | u2i 4核8G（4.7折） | **u1 4核8G 特价** | u2i 的 4.7 折**只是首年**，第二年按原价约 9780 元；u1 特价 ≈955 元且**续费同价** |
| 带宽计费 | 固定带宽 5M | **按使用流量** | 你这种「偶尔传文件、多数时间待机」的场景，固定带宽全天计费，按流量能省一半以上 |
| 购买时长 | 1 年 | **先 1 个月** | 代码已修好但从没在真实公网跑过，1 个月试错约 80 元 |

其他必选项：Ubuntu 24.04 LTS 64 位、独立数据盘 100G 挂到 `/data`、域名（需 ICP 备案）。

## 安装步骤

### 1. 传代码上去

```bash
# 本地打包（排除虚拟环境和大文件）
cd D:/kunai/kunai
tar --exclude='.venv*' --exclude='__pycache__' --exclude='.git' \
    -czf kunai.tar.gz .
scp kunai.tar.gz root@<你的公网IP>:/tmp/

# 服务器上解压
ssh root@<你的公网IP>
mkdir -p /opt/kunai && tar -xzf /tmp/kunai.tar.gz -C /opt/kunai
```

### 2. 挂数据盘（重要，别跳过）

```bash
lsblk                          # 找到新盘，通常是 /dev/vdb
mkfs.ext4 /dev/vdb
mkdir -p /data && mount /dev/vdb /data
echo '/dev/vdb /data ext4 defaults 0 2' >> /etc/fstab   # 开机自动挂载
mount -a && df -h /data
```

> 不挂独立数据盘，系统盘损坏时**所有用户数据和数据库一起丢失**。

### 3. 一键安装

```bash
cd /opt/kunai
sudo bash deploy/install.sh
```

脚本会做：装依赖 → 建 `kunai` 用户 → 建数据目录 → 建虚拟环境 → 装 Python 包
→ 生成 `.env.prod`（自动填随机密钥）→ 装 systemd → 预检导入 → 健康检查。

**中途会停下提示你填占位符**，那些是必须你手工补的：

```bash
sudo nano /opt/kunai/.env.prod
# 需要填的：
#   KUNAI_AUTODL_TOKEN       AutoDL 控制台 → 个人中心 → 开发者 Token
#   KUNAI_LLM_BASE_URL       云端大模型地址，如 https://api.deepseek.com/v1
#   KUNAI_LLM_API_KEY        sk-...
#   KUNAI_LLM_MODEL          deepseek-chat
# 确认无遗留：
grep -n '<<<' /opt/kunai/.env.prod
```

填完重启：

```bash
sudo systemctl restart kunai
sudo journalctl -u kunai -f
```

### 4. 配 Nginx + 证书

```bash
cp /opt/kunai/deploy/nginx-kunai.conf /etc/nginx/sites-available/kunai
sed -i 's/kunai.example.com/你的域名/g' /etc/nginx/sites-available/kunai
ln -s /etc/nginx/sites-available/kunai /etc/nginx/sites-enabled/
rm -f /etc/nginx/sites-enabled/default
nginx -t && systemctl reload nginx

# 证书（需要域名已解析到这台机器）
apt install -y certbot python3-certbot-nginx
certbot --nginx -d 你的域名
```

### 5. 首次登录

浏览器打开 `https://你的域名/portal.html`，**第一个注册的账号自动成为管理员**。
先注册你自己，再在后台用邀请码发给其他人（`KUNAI_OPEN_SIGNUP=0` 时只认邀请码）。

## 部署后必须核对的 4 项

这几项配错，代码修得再对也没用：

| 检查 | 命令 | 期望 |
|---|---|---|
| 安全档位生效 | `curl -s https://域名/api/papers \| head -c 100` | 返回 401/403，不是数据 |
| 数据目录正确 | `ls /data/kunai/var` | 有 uploads/analysis/projects |
| 邀请制生效 | 无邀请码注册一次 | 被拒 |
| GPU 额度拦截 | 用 Free 账号提交 GPU 任务 | 402 额度不足 |

## 已知行为，不是故障

- **首次启动约 2-3 分钟**：`from app.main import app` 在 Windows 实测 145 秒（torch/pandas 导入），
  Linux 会快一些但仍需 1-2 分钟。`systemctl start` 后立刻 curl 连不上是正常的，看 journalctl。
- **`KUNAI_HOST` / `KUNAI_PORT` 不存在**：平台 `config.py` 只从 `webapp/config.yaml` 读监听地址，
  不认环境变量。所以监听参数写在 `kunai.service` 的 `ExecStart` 里。
- **`KUNAI_VAR_DIR` 是最容易漏的一项**：`.env.example` 里没列，但不设的话上传文件和产物
  全落在 `webapp/var/`，重装即丢。模板里已默认设为 `/data/kunai/var`。

## 回滚

```bash
systemctl stop kunai                    # 停服务
cp -r /data/kunai /data/kunai.bak.$(date +%F)   # 备份数据
# 恢复旧代码后
systemctl start kunai
```
