#!/usr/bin/env bash
# =====================================================================
# kunai 平台 ECS 一键部署脚本（Ubuntu 24.04）
#
# 用法（把代码放到 /opt/kunai 之后）：
#   cd /opt/kunai
#   sudo bash deploy/install.sh
#
# 幂等：重复执行不会重复装包、不会覆盖已有 .env.prod、不会丢数据。
# 每一步失败即退出（set -e），不会留下半截状态。
# =====================================================================
set -euo pipefail

APP_DIR="/opt/kunai"
DATA_DIR="/data/kunai"
APP_USER="kunai"
PY_VERSION="3.12"

log()  { printf '\n\033[1;36m==> %s\033[0m\n' "$*"; }
warn() { printf '\033[1;33m[注意] %s\033[0m\n' "$*"; }
die()  { printf '\033[1;31m[失败] %s\033[0m\n' "$*" >&2; exit 1; }

[[ $EUID -eq 0 ]] || die "请用 sudo 运行：sudo bash deploy/install.sh"
[[ -d "$APP_DIR/webapp" ]] || die "找不到 $APP_DIR/webapp，请先把代码放到 $APP_DIR"

# ---------------------------------------------------------------------
# 1. 系统依赖
# ---------------------------------------------------------------------
log "安装系统依赖"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq python${PY_VERSION} python${PY_VERSION}-venv python3-pip \
    build-essential libgomp1 nginx curl ca-certificates

# 显存/科学计算常用库（torch 依赖 libgomp，缺了会 ImportError 报找不到 .so）
ldconfig

# ---------------------------------------------------------------------
# 2. 运行用户
# ---------------------------------------------------------------------
if ! id "$APP_USER" &>/dev/null; then
    log "创建运行用户 $APP_USER（无登录 shell）"
    useradd --system --home "$APP_DIR" --shell /usr/sbin/nologin "$APP_USER"
else
    log "用户 $APP_USER 已存在，跳过"
fi

# ---------------------------------------------------------------------
# 3. 数据目录（挂载数据盘后指向这里，重装不丢数据）
# ---------------------------------------------------------------------
log "准备数据目录 $DATA_DIR"
mkdir -p "$DATA_DIR"/{var/uploads,var/analysis,var/projects,db,raw}
chown -R "$APP_USER:$APP_USER" "$DATA_DIR"
chmod 750 "$DATA_DIR"

# 提示：如果 /data 不是独立数据盘，建议另挂一块
if ! mountpoint -q /data; then
    warn "/data 不是独立挂载点。强烈建议挂一块数据盘到 /data，"
    warn "否则系统盘损坏时所有用户数据与数据库一起丢。"
fi

# ---------------------------------------------------------------------
# 4. Python 虚拟环境
# ---------------------------------------------------------------------
if [[ ! -x "$APP_DIR/.venv/bin/python" ]]; then
    log "创建虚拟环境"
    python${PY_VERSION} -m venv "$APP_DIR/.venv"
else
    log "虚拟环境已存在，复用"
fi

log "安装 Python 依赖（CPU 版，约 3-5 分钟）"
"$APP_DIR/.venv/bin/pip" install --upgrade pip -q
if [[ -f "$APP_DIR/requirements-cpu.txt" ]]; then
    "$APP_DIR/.venv/bin/pip" install -q -r "$APP_DIR/requirements-cpu.txt"
else
    "$APP_DIR/.venv/bin/pip" install -q -e "$APP_DIR/webapp"
fi

# 4.5 运行时补齐：R 统计栈 + plotly/shap + 中文字体，全部走国内镜像。
# 不用 set -e 保护——这一步失败不该阻断 Web 服务上线，最后体检会报出来。
if [[ -f "$APP_DIR/deploy/setup-runtime.sh" ]]; then
    log "补齐运行时（R 包 / 可视化 / 中文字体，国内镜像）"
    bash "$APP_DIR/deploy/setup-runtime.sh" || warn "运行时补齐未全部成功，见 /var/log/kunai-setup-runtime.log"
else
    warn "缺少 deploy/setup-runtime.sh，跳过 R 与可视化依赖补齐"
fi

# ---------------------------------------------------------------------
# 5. 环境变量
# ---------------------------------------------------------------------
ENV_FILE="$APP_DIR/.env.prod"
if [[ ! -f "$ENV_FILE" ]]; then
    log "从模板生成 .env.prod"
    cp "$APP_DIR/deploy/.env.prod.template" "$ENV_FILE"

    # 自动生成随机密钥，省得用户自己算
    SECRET=$(openssl rand -hex 32)
    sed -i "s|<<<openssl-rand-hex-32>>>|$SECRET|" "$ENV_FILE"

    chown root:"$APP_USER" "$ENV_FILE"
    chmod 640 "$ENV_FILE"
    warn "已生成 $ENV_FILE，但里面仍有占位符需要你手工填："
    grep -n '<<<' "$ENV_FILE" || true
    echo
    warn "填完再执行：sudo systemctl restart kunai"
else
    log "$ENV_FILE 已存在，不覆盖（保护已有密钥）"
fi

# 检查是否还有没替换的占位符
if grep -q '<<<' "$ENV_FILE"; then
    warn "警告：$ENV_FILE 仍有未替换的占位符，服务可能启动异常"
fi

# ---------------------------------------------------------------------
# 6. systemd
# ---------------------------------------------------------------------
log "安装 systemd 服务"
cp "$APP_DIR/deploy/kunai.service" /etc/systemd/system/kunai.service
systemctl daemon-reload
systemctl enable kunai

# 首次启动前先跑一次导入检查，避免起得来但一访问就 500
log "预检：导入应用（首次约 2-3 分钟，torch/pandas 很慢）"
# 用 set -a 让整份文件自动 export，比 grep|xargs 稳（值里有空格/引号也不会断）
sudo -u "$APP_USER" bash -c "
set -a
. '$ENV_FILE'
set +a
cd '$APP_DIR/webapp'
'$APP_DIR/.venv/bin/python' -c \"
from app.main import app
print(f'  导入成功，路由数 {len(app.routes)}')
\"
"

log "启动服务"
systemctl restart kunai

# ---------------------------------------------------------------------
# 7. 健康检查（后端导入慢，最多等 4 分钟）
# ---------------------------------------------------------------------
log "健康检查（最多等 240 秒）"
ok=0
for i in $(seq 1 48); do
    if curl -sf --max-time 3 http://127.0.0.1:8000/api/health >/dev/null 2>&1; then
        ok=1; echo "  第 $((i*5)) 秒就绪"; break
    fi
    sleep 5
done

if [[ $ok -eq 1 ]]; then
    echo
    echo "======================================================"
    echo "  部署完成"
    echo "  本机访问：http://127.0.0.1:8000/portal.html"
    echo "  查日志：  journalctl -u kunai -f"
    echo "  重启：    sudo systemctl restart kunai"
    echo "======================================================"
    echo
    echo "下一步（必做）："
    echo "  1. 配 Nginx：cp deploy/nginx-kunai.conf /etc/nginx/sites-available/kunai"
    echo "     改掉里面的 kunai.example.com，然后 nginx -t && systemctl reload nginx"
    echo "  2. 申请证书：certbot --nginx -d 你的域名"
    echo "  3. 浏览器打开站点，第一个注册的账号即管理员（确认是你自己）"
else
    die "健康检查未通过。查看日志：journalctl -u kunai -n 100 --no-pager"
fi
