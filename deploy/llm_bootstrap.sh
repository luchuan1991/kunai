#!/usr/bin/env bash
# =====================================================================
# 平台大模型：后端底座修复（幂等）
#
# 解决「填了 Key 也保存不了」的根因：
#   1) kunai 用户 HOME=/opt/kunai 不可写 → 默认主密钥 ~/.kunai/llm-master.key 建不出来
#   2) 没有 KUNAI_LLM_MASTER_FILE，多用户环境下也无处安放主密钥
#
# 做完：主密钥落在 /data/kunai/.secrets/llm-master.key(0600)，HOME 指到 /data/kunai/home，
#       matplotlib 缓存也挪出系统盘。之后在「平台模型」页填 Key 即可保存并生效。
#
# 用法：sudo bash deploy/llm_bootstrap.sh
# =====================================================================
set -uo pipefail

DATA=/data/kunai
KEY_DIR="$DATA/.secrets"
KEY_FILE="$KEY_DIR/llm-master.key"
HOME_DIR="$DATA/home"
ENV_FILE=/opt/kunai/.env.prod
UNIT=/etc/systemd/system/kunai.service

log() { printf '\n\033[1;36m== %s\033[0m\n' "$*"; }
ok()  { printf '  \033[1;32m✓\033[0m %s\n' "$*"; }
warn(){ printf '  \033[1;33m!\033[0m %s\n' "$*"; }
die() { printf '  \033[1;31m✗ %s\033[0m\n' "$*" >&2; exit 1; }

[[ $EUID -eq 0 ]] || die "请用 sudo 运行"

log "1. 目录"
mkdir -p "$KEY_DIR" "$HOME_DIR" "$HOME_DIR/.cache"
chown -R kunai:kunai "$HOME_DIR" "$KEY_DIR"
chmod 750 "$KEY_DIR" "$HOME_DIR"
ok "$KEY_DIR、$HOME_DIR 就绪（kunai:kunai，750）"

log "2. 主密钥（32 字节，0600）"
if [ -f "$KEY_FILE" ]; then
  ok "已存在，不覆盖：$KEY_FILE"
else
  python3 -c "import os,sys;sys.stdout.buffer.write(os.urandom(32))" > "$KEY_FILE" || die "生成失败"
  ok "已生成：$KEY_FILE"
fi
chown kunai:kunai "$KEY_FILE"
chmod 600 "$KEY_FILE"
# vault 要求：绝对路径、非软链、group/other 无权限位、恰好 32 字节
[ -L "$KEY_FILE" ] && die "$KEY_FILE 是软链，vault 会拒绝"
[ "$(stat -c '%s' "$KEY_FILE")" = "32" ] || die "长度不是 32 字节"
[ "$(stat -c '%a' "$KEY_FILE")" = "600" ] || die "权限不是 600"
ok "校验通过（绝对路径 / 非软链 / 32B / 600）"

log "3. .env.prod"
[ -f "$ENV_FILE" ] || die "找不到 $ENV_FILE"
if grep -q '^KUNAI_LLM_MASTER_FILE=' "$ENV_FILE"; then
  ok "KUNAI_LLM_MASTER_FILE 已配置"
else
  sed -i '/^# *KUNAI_LLM_MASTER_FILE=/d' "$ENV_FILE"
  printf '\n# 模型密钥主密钥（vault 用；必须在 /data 下且 0600）\nKUNAI_LLM_MASTER_FILE=%s\n' "$KEY_FILE" >> "$ENV_FILE"
  ok "已写入 KUNAI_LLM_MASTER_FILE=$KEY_FILE"
fi

log "4. systemd 环境（HOME / matplotlib 缓存）"
if grep -q '^Environment=HOME=' "$UNIT"; then
  ok "HOME 已设置"
else
  cp "$UNIT" "$UNIT.bak.$(date +%F-%H%M)"
  sed -i "/^EnvironmentFile=/a Environment=HOME=$HOME_DIR\nEnvironment=MPLCONFIGDIR=$HOME_DIR/.cache/matplotlib\nEnvironment=KUNAI_RSCRIPT=/usr/bin/Rscript" "$UNIT"
  ok "已注入 HOME / MPLCONFIGDIR / KUNAI_RSCRIPT（原文件已备份）"
fi
mkdir -p "$HOME_DIR/.cache/matplotlib" && chown -R kunai:kunai "$HOME_DIR/.cache"
systemctl daemon-reload
systemctl restart kunai
ok "服务已重启"

log "5. 主密钥可用性自检（以 kunai 身份跑 vault）"
sleep 3
probe=$(cd "$HOME_DIR" && sudo -u kunai env HOME="$HOME_DIR" KUNAI_LLM_MASTER_FILE="$KEY_FILE" \
  /opt/kunai/.venv/bin/python -c "
import sys; sys.path.insert(0,'/opt/kunai')
from kunai_std.llm import vault
b = vault.seal('probe-key','platform','codex','https://example.com/v1')
print('seal-ok' if vault.unseal(b,'platform','codex','https://example.com/v1') == 'probe-key' else 'seal-bad')
" 2>&1 | tail -1)
[ "$probe" = "seal-ok" ] && ok "vault 加密/解密往返正常" || warn "vault 自检异常：$probe"

log "6. 服务健康"
for i in $(seq 1 20); do
  sleep 5
  code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 5 http://127.0.0.1:8000/api/health || echo 000)
  [ "$code" = "200" ] && break
done
[ "$code" = "200" ] && ok "/api/health 200" || warn "/api/health 返回 $code，看 journalctl -u kunai -n 50"

echo
echo "下一步：在平台里填各家的 API Key（不要写进聊天/文档）："
echo "  方式A 浏览器：http://8.163.96.108/index.html → 平台模型 → 选服务商 → 粘贴 Key → 测试连接 → 保存并启用"
echo "  方式B 终端：sudo -u kunai /opt/kunai/deploy/set_llm_key.sh deepseek"
