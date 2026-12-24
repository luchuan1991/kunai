#!/usr/bin/env bash
# =====================================================================
# kunai 一键恢复（灾难恢复用）
#
# 用法：
#   sudo bash deploy/restore_kunai.sh /data/kunai/backup/kunai-YYYYmmdd-HHMM.tar.gz          # 演练：只检查
#   sudo bash deploy/restore_kunai.sh <备份包> --apply                                        # 真恢复
#   sudo bash deploy/restore_kunai.sh <备份包> --apply --with-env                             # 连环境一起重装
#
# 做的事：校验 sha256 → 停服务 → 现有数据另存 → 解包覆盖 /data/kunai → 还原 systemd/nginx/deploy
#        → 解密密钥（.env.prod + 模型主密钥）→ [--with-env] 按清单重装 pip/R/apt
#        → 起服务 → 健康检查 → 打印结果
# 默认不改任何东西（演练模式），必须显式 --apply。
# =====================================================================
set -uo pipefail

PKG="${1:-}"
MODE="dry"
WITH_ENV=0
for a in "${@:2}"; do
  case "$a" in
    --apply) MODE="apply" ;;
    --with-env) WITH_ENV=1 ;;
    *) echo "未知参数：$a"; exit 2 ;;
  esac
done

DATA=/data/kunai
APP=/opt/kunai
PASS_FILE=/root/.kunai-backup.pass
WORK=/tmp/kunai-restore-$$

log() { printf '\n\033[1;36m== %s\033[0m\n' "$*"; }
ok()  { printf '  \033[1;32m✓\033[0m %s\n' "$*"; }
die() { printf '  \033[1;31m✗ %s\033[0m\n' "$*" >&2; exit 1; }

[[ $EUID -eq 0 ]] || die "请用 sudo 运行"
[[ -f "$PKG" ]] || die "找不到备份包：$PKG"
mkdir -p "$WORK"; trap 'rm -rf "$WORK"' EXIT

log "1. 校验"
if [ -f "$PKG.sha256" ]; then
  (cd "$(dirname "$PKG")" && sha256sum -c "$(basename "$PKG").sha256" >/dev/null) \
    && ok "sha256 一致" || die "sha256 不一致，拒绝恢复"
else
  echo "  （没有 .sha256，跳过校验）"
fi
tar -xzf "$PKG" -C "$WORK" || die "解包失败"
[ -f "$WORK/MANIFEST.json" ] && cat "$WORK/MANIFEST.json" | head -12
for d in data config env; do [ -d "$WORK/$d" ] || die "备份包缺 $d/"; done
ok "结构完整（data / config / env$( [ -f "$WORK/secrets.gpg" ] && echo ' / secrets.gpg' )）"

log "2. 计划"
echo "  数据目录：$DATA（现有数据会另存为 ${DATA}.bak.<时间>）"
echo "  配置：systemd / nginx / $APP/deploy"
echo "  密钥：$([ -f "$WORK/secrets.gpg" ] && echo '解密 .env.prod + llm-master.key' || echo '包内无密钥，需手工填')"
echo "  环境：$([ $WITH_ENV = 1 ] && echo '按清单重装 pip / R / apt' || echo '不重装（加 --with-env 才装）')"

if [ "$MODE" = "dry" ]; then
  echo
  echo "  演练模式，未改动任何文件。确认后执行："
  echo "    sudo bash $0 $PKG --apply$([ $WITH_ENV = 1 ] && echo ' --with-env')"
  exit 0
fi

log "3. 停服务并另存现状"
systemctl stop kunai
BAK="${DATA}.bak.$(date +%F-%H%M%S)"
[ -d "$DATA" ] && mv "$DATA" "$BAK" && ok "旧数据另存：$BAK"
mkdir -p "$DATA"
cp -a "$WORK/data/." "$DATA/" || die "数据恢复失败（旧数据在 $BAK）"
chown -R kunai:kunai "$DATA" 2>/dev/null
ok "数据已恢复"

log "4. 配置"
cp -a "$WORK/config/systemd/." /etc/systemd/system/ 2>/dev/null
cp -a "$WORK/config/nginx/kunai" /etc/nginx/sites-enabled/kunai 2>/dev/null
mkdir -p "$APP/deploy" && cp -a "$WORK/config/deploy/." "$APP/deploy/" 2>/dev/null
systemctl daemon-reload
nginx -t >/dev/null 2>&1 && systemctl reload nginx 2>/dev/null
ok "systemd / nginx / deploy 已还原"

log "5. 密钥"
if [ -f "$WORK/secrets.gpg" ]; then
  [ -f "$PASS_FILE" ] || die "缺少解密密码 $PASS_FILE（备份时生成，务必另存）"
  gpg --batch --yes --passphrase-file "$PASS_FILE" -d -o "$WORK/secrets.tgz" "$WORK/secrets.gpg" \
    || die "解密失败"
  tar -xzf "$WORK/secrets.tgz" -C "$WORK"
  [ -f "$WORK/.secrets/env.prod" ] && cp -a "$WORK/.secrets/env.prod" "$APP/.env.prod" \
    && chown root:kunai "$APP/.env.prod" && chmod 640 "$APP/.env.prod"
  if [ -f "$WORK/.secrets/llm-master.key" ]; then
    mkdir -p "$DATA/.secrets"
    cp -a "$WORK/.secrets/llm-master.key" "$DATA/.secrets/"
    chown kunai:kunai "$DATA/.secrets/llm-master.key"; chmod 600 "$DATA/.secrets/llm-master.key"
  fi
  ok "密钥已还原（.env.prod + llm-master.key）"
else
  echo "  包内无密钥：请手工补 $APP/.env.prod 与模型主密钥"
fi

if [ $WITH_ENV = 1 ]; then
  log "6. 按清单重装环境（耗时较长）"
  if [ -f "$WORK/env/apt-selections.txt" ]; then
    dpkg --set-selections < "$WORK/env/apt-selections.txt" 2>/dev/null
    DEBIAN_FRONTEND=noninteractive apt-get -y -qq dselect-upgrade 2>/dev/null || true
  fi
  if [ -f "$WORK/env/pip-freeze.txt" ] && [ -x "$APP/.venv/bin/pip" ]; then
    "$APP/.venv/bin/pip" install -q -r "$WORK/env/pip-freeze.txt" \
      -i https://mirrors.aliyun.com/pypi/simple --trusted-host mirrors.aliyun.com || true
  fi
  if [ -f "$WORK/env/r-packages.txt" ]; then
    Rscript -e 'options(repos=c(CRAN="https://mirrors.tuna.tsinghua.edu.cn/CRAN"), Ncpus=4);
      pk <- readLines("'"$WORK"'/env/r-packages.txt"); pk <- pk[nzchar(pk)];
      miss <- pk[!vapply(pk, requireNamespace, logical(1), quietly=TRUE)];
      if (length(miss)) install.packages(miss)' 2>&1 | tail -3
  fi
  ok "环境重装完成（失败的包见上方输出）"
fi

log "7. 起服务 + 健康检查"
systemctl enable kunai >/dev/null 2>&1
systemctl start kunai
code=000
for i in $(seq 1 30); do
  sleep 5
  code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 5 http://127.0.0.1:8000/api/health || echo 000)
  [ "$code" = "200" ] && break
done
[ "$code" = "200" ] && ok "服务健康 200" || die "服务未起来（/api/health=$code），查 journalctl -u kunai -n 80"

echo
echo "恢复完成。旧数据在 $BAK，确认无误后可删。"
