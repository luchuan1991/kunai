# scripts/deploy —— 本地改完，同步到云服务器

四个脚本，各管一件事。完整说明见 `docs/交付/上云同步方案.md`。

| 脚本 | 干什么 | 什么时候用 |
|---|---|---|
| `push.sh` | 推代码 → 重启服务 → 自检 | 每次改完代码 |
| `auto-push.sh` | 只在有改动时推，推前跑测试 | 配了定时任务后自动跑 |
| `rollback.sh` | 回到某个代码快照 | 上线出问题 |
| `pull-var.sh` | 把服务器账号库/任务库拉回本地备份 | 定期备份（方向相反） |

## 最短路径

```bash
cd /d/kunai/BaiduSyncdisk

# 1. 配免密（只需一次）
ssh-keygen -t ed25519 -N '' -f ~/.ssh/id_ed25519
ssh-copy-id root@你的服务器IP

# 2. 首次部署（含数据，很久）
bash scripts/deploy/push.sh root@你的服务器IP --data

# 3. 之后每次改完
bash scripts/deploy/push.sh root@你的服务器IP
```

## 服务器首次准备（Ubuntu 22.04 / 24.04）

```bash
sudo apt update
sudo apt install -y python3.11 python3.11-venv python3-pip nginx git \
                    texlive-xetex texlive-lang-chinese fonts-noto-cjk \
                    libgl1 libglib2.0-0 libgomp1 sqlite3

sudo mkdir -p /srv/kunai && sudo chown -R $USER:$USER /srv/kunai

# 装服务单元
sudo cp /srv/kunai/scripts/deploy/kunai.service /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now kunai
```

### 每个包为什么在

| 包 | 缺了会怎样 |
|---|---|
| `libgl1` | 绘图报 `ImportError: libGL.so.1: cannot open shared object file` |
| `libglib2.0-0` | opencv 导入失败，影像处理全部不可用 |
| `libgomp1` | sklearn 多线程报 `libgomp.so.1` 缺失 |
| `fonts-noto-cjk` | matplotlib 图里中文变成方块（Windows 有宋体，Linux 没有） |
| `texlive-xetex` + `texlive-lang-chinese` | 「编译 PDF」步骤只能记 skipped |
| `sqlite3` | `pull-var.sh` 只能做普通拷贝，可能拿到写了一半的库 |

`fonts-noto-cjk` 这条特别容易漏：本地 Windows 图里中文正常，一上云全是 `□□□`，
而报错信息里什么都不说。

## 常见故障

**`bash: rsync: command not found`**
`push.sh` 会自动退到 tar + scp，不用管。想用增量传输就装一个：
Windows 上 `pacman -S rsync`（Git Bash 内），或者 `scoop install rsync`。

**推完服务起不来，日志里 `ModuleNotFoundError`**
依赖没装全。确认远端用的是 `requirements-cpu.txt`（不是 `ci.txt`，那个只够跑测试）：

```bash
ssh root@IP 'cd /srv/kunai && venv/bin/pip install -r requirements-cpu.txt'
```

**账号全没了**
不该发生。检查是否有人绕过脚本直接 `rsync --delete` 了整目录。
恢复：`pull-var.sh` 拉过的备份在本地 `_data/server_backup/`。

**页面能开但数据为空**
数据目录没传。`bash scripts/deploy/push.sh root@IP --data`，或单独传：
`rsync -avz --exclude 'imaging/' data/ root@IP:/srv/kunai/data/`

## 定时每天自动同步

```bash
# Windows 任务计划，每天早上 8 点
schtasks /create /tn "kunai 每日上云" /sc daily /st 08:00 ^
  /tr "bash D:\kunai\BaiduSyncdisk\scripts\deploy\auto-push.sh root@你的服务器IP"

# 立即看会不会执行（不实际推送）
schtasks /run /tn "kunai 每日上云"
```

`auto-push.sh` 的行为：无改动直接退出；有改动先跑 `test_export.py`，
**测试不通过就不推**。这条设计是刻意的——导出功能直接决定"谁能下载什么数据"，
带着失败的用例上云等于把数据边界交给运气。
