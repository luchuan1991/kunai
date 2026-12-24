#!/usr/bin/env bash
# =====================================================================
# kunai 服务器备份（在线一致性备份，可放进 systemd timer 每天跑）
#
# 产物：/data/kunai/backup/kunai-<时间戳>.tar.gz  +  .sha256
# 包内结构：
#   data/                 /data/kunai 全量（数据库用 sqlite backup API 在线导出，保证一致）
#   config/               systemd 单元、nginx 站点、deploy/ 脚本
#   env/                  pip freeze、R 包清单、apt 已装清单、/opt/refdata 清单（只记清单不拷权重）
#   secrets.gpg           .env.prod + 模型主密钥（gpg 对称加密，密码在 /root/.kunai-backup.pass）
#   MANIFEST.json         版本、主机、时间、文件数
#
# 用法：sudo bash deploy/backup_kunai.sh [--keep 7]
# =====================================================================
set -uo pipefail

DATA=/data/kunai
BACKUP_DIR="$DATA/backup"
KEEP=7
[[ "${1:-}" == "--keep" ]] && KEEP="${2:-7}"

TS=$(date +%Y%m%d-%H%M%S)
NAME="kunai-$TS"
WORK="$BACKUP_DIR/.work-$TS"
OUT="$BACKUP_DIR/$NAME.tar.gz"
PASS_FILE=/root/.kunai-backup.pass

log() { printf '\n\033[1;36m== %s\033[0m\n' "$*"; }
die() { printf '\033[1;31m✗ %s\033[0m\n' "$*" >&2; exit 1; }

[[ $EUID -eq 0 ]] || die "请用 sudo 运行"
mkdir -p "$BACKUP_DIR" "$WORK"/{data,config/systemd,config/nginx,config/deploy,env}
trap 'rm -rf "$WORK"' EXIT

log "1. 数据目录（不含 backup/incoming/logs/.staging 与数据库文件）"
if command -v rsync >/dev/null; then
  rsync -a --exclude 'backup/' --exclude 'incoming/' --exclude 'logs/' --exclude '.staging/' \
        --exclude '*.db' --exclude '*.db-wal' --exclude '*.db-shm' \
        --exclude '*.sqlite3' --exclude '*.sqlite3-wal' --exclude '*.sqlite3-shm' \
        "$DATA/" "$WORK/data/"
else
  cp -a "$DATA/." "$WORK/data/"
  rm -rf "$WORK/data/backup" "$WORK/data/incoming" "$WORK/data/logs" "$WORK/data/.staging"
  find "$WORK/data" -name '*.db*' -o -name '*.sqlite3*' | xargs -r rm -f
fi

log "2. 数据库在线一致性导出"
python3 - "$DATA" "$WORK/data" <<'PY'
import sqlite3, sys, pathlib
src_root, dst_root = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
n = 0
for p in list(src_root.rglob('*.db')) + list(src_root.rglob('*.sqlite3')):
    if any(part in {'backup', 'incoming', 'logs', '.staging'} for part in p.parts):
        continue
    rel = p.relative_to(src_root)
    dst = dst_root / rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    s = sqlite3.connect(f'file:{p}?mode=ro', uri=True)
    d = sqlite3.connect(str(dst))
    s.backup(d)
    d.close(); s.close(); n += 1
print(f'  导出 {n} 个数据库')
PY

log "3. 配置"
cp -a /etc/systemd/system/kunai*.service /etc/systemd/system/kunai*.timer "$WORK/config/systemd/" 2>/dev/null
cp -a /etc/nginx/sites-enabled/kunai "$WORK/config/nginx/" 2>/dev/null
cp -a /opt/kunai/deploy/. "$WORK/config/deploy/" 2>/dev/null

log "4. 环境清单（用于一键重建）"
/opt/kunai/.venv/bin/pip freeze > "$WORK/env/pip-freeze.txt" 2>/dev/null
Rscript -e 'ip <- rownames(installed.packages()); cat(paste(ip, collapse="\n"))' \
  > "$WORK/env/r-packages.txt" 2>/dev/null
dpkg --get-selections > "$WORK/env/apt-selections.txt" 2>/dev/null
if [ -d /opt/refdata ]; then
  (cd /opt/refdata && find . -maxdepth 3 -type f -printf '%p\t%s\n' 2>/dev/null) \
    > "$WORK/env/refdata-manifest.tsv"
fi

log "5. 密钥（gpg 对称加密）"
if [ ! -f "$PASS_FILE" ]; then
  python3 -c "import secrets,sys;sys.stdout.write(secrets.token_urlsafe(32))" > "$PASS_FILE"
  chmod 600 "$PASS_FILE"
  echo "  已生成备份密码：$PASS_FILE（务必另存一份，丢了无法解出密钥）"
fi
SEC="$WORK/.secrets"
mkdir -p "$SEC"
cp -a /opt/kunai/.env.prod "$SEC/env.prod" 2>/dev/null
[ -f /data/kunai/.secrets/llm-master.key ] && cp -a /data/kunai/.secrets/llm-master.key "$SEC/"
tar -czf "$WORK/.secrets.tgz" -C "$WORK" .secrets
gpg --batch --yes --passphrase-file "$PASS_FILE" -c -o "$WORK/secrets.gpg" "$WORK/.secrets.tgz" \
  || die "gpg 加密失败（服务器需要 gpg）"
rm -rf "$SEC" "$WORK/.secrets.tgz"

log "6. 清单与打包"
python3 - "$WORK" "$NAME" <<'PY'
import json, os, platform, sys, time, pathlib
work, name = pathlib.Path(sys.argv[1]), sys.argv[2]
files = sum(1 for _ in work.rglob('*') if _.is_file())
size = sum(p.stat().st_size for p in work.rglob('*') if p.is_file())
json.dump({"name": name, "created_at": time.strftime('%F %T'),
           "host": platform.node(), "python": platform.python_version(),
           "files": files, "bytes": size,
           "note": "secrets.gpg 需 /root/.kunai-backup.pass 解密"},
          open(work / 'MANIFEST.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print(f'  文件 {files} 个，未压缩 {size/1e6:.1f} MB')
PY
tar -czf "$OUT" -C "$WORK" . || die "打包失败"
sha256sum "$OUT" | awk '{print $1"  '"$(basename "$OUT")"'"}' > "$OUT.sha256"
chmod 600 "$OUT" "$OUT.sha256"
echo "  备份：$OUT（$(du -h "$OUT" | cut -f1)）"

log "7. 保留最近 $KEEP 份"
ls -1t "$BACKUP_DIR"/kunai-*.tar.gz 2>/dev/null | tail -n +$((KEEP + 1)) | while read -r old; do
  rm -f "$old" "$old.sha256"; echo "  删除旧备份 $(basename "$old")"
done
echo
echo "完成。拉取到本机：见 scripts/pull_backup.ps1"
