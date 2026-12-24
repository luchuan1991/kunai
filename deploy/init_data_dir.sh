#!/usr/bin/env bash
# =====================================================================
# /data 数据目录初始化（幂等）
#
# 现状：数据盘还没买，/data 落在系统盘上（/ 同一块 100G NVMe）。
# 本脚本只做「结构 + 归属 + 变量对齐」，不碰挂载，随时可重复执行。
# 真挂盘后跑 deploy/attach_data_disk.sh 把数据搬过去。
#
# 用法：sudo bash deploy/init_data_dir.sh
# =====================================================================
set -uo pipefail

DATA_DIR="/data/kunai"
APP_USER="kunai"
ENV_FILE="/opt/kunai/.env.prod"

log() { printf '\n\033[1;36m== %s\033[0m\n' "$*"; }
ok()  { printf '  \033[1;32m✓\033[0m %s\n' "$*"; }
warn(){ printf '  \033[1;33m!\033[0m %s\n' "$*"; }

[[ $EUID -eq 0 ]] || { echo "请用 sudo 运行"; exit 1; }

log "数据盘状态"
if mountpoint -q /data; then
  ok "/data 已是独立挂载点：$(findmnt -no SOURCE,SIZE,FSTYPE /data)"
else
  warn "/data 仍在系统盘上（与 / 同一块盘），挂盘后执行 deploy/attach_data_disk.sh 迁移"
fi
df -h / /data 2>/dev/null | awk 'NR==1 || /kunai|\/$/'

log "目录结构"
mkdir -p "$DATA_DIR"/{var/uploads,var/analysis,var/projects,var/accounts,var/agent,db,raw,backup,logs}
chown -R "$APP_USER:$APP_USER" "$DATA_DIR"
chmod 750 "$DATA_DIR"
find "$DATA_DIR" -maxdepth 2 -type d -exec chmod 750 {} +
ok "$DATA_DIR 就绪（uploads / analysis / projects / accounts / agent / db / raw / backup / logs）"

# 代码里有些模块按「仓库内相对路径 var/」写文件，靠软链兜住，别删
if [ -L /opt/kunai/webapp/var ]; then
  ok "webapp/var → $(readlink /opt/kunai/webapp/var)"
elif [ -d /opt/kunai/webapp/var ]; then
  warn "/opt/kunai/webapp/var 是真实目录，存在数据写到系统盘的风险"
  ls -la /opt/kunai/webapp/var | head -5
fi

log "环境变量核对（.env.prod）"
if [ -f "$ENV_FILE" ]; then
  for k in KUNAI_VAR_DIR KUNAI_CLINICAL_DB_PATH; do
    v=$(grep -E "^${k}=" "$ENV_FILE" | head -1 | cut -d= -f2-)
    case "${v:-}" in
      /data/*) ok "$k=$v" ;;
      "")      warn "$k 未设置（走代码默认值，默认值可能指向仓库内 var/）" ;;
      *)       warn "$k=$v 不在 /data 下，建议改成 /data/kunai/..." ;;
    esac
  done
  # KUNAI_HOME 是代码目录，本来就该在 /opt；只确认它不是数据目录
  home=$(grep -E '^KUNAI_HOME=' "$ENV_FILE" | head -1 | cut -d= -f2-)
  [ "$home" = "/opt/kunai" ] && ok "KUNAI_HOME=/opt/kunai（代码目录，正确）" \
    || warn "KUNAI_HOME=$home，预期 /opt/kunai"
else
  warn "$ENV_FILE 不存在"
fi

log "服务可写路径（systemd）"
grep -E "^ReadWritePaths" /etc/systemd/system/kunai.service 2>/dev/null | sed 's/^/  /' || warn "未找到 ReadWritePaths"

log "当前占用"
du -sh "$DATA_DIR"/* 2>/dev/null | sort -h | tail -6
echo "  合计：$(du -sh "$DATA_DIR" 2>/dev/null | cut -f1)　剩余：$(df -h /data | awk 'NR==2{print $4}')"

code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 8 http://127.0.0.1:8000/api/health || echo 000)
[ "$code" = "200" ] && ok "服务健康 200" || warn "服务 /api/health 返回 $code"
