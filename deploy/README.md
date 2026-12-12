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
cd D:/kunai/BaiduSyncdisk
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
