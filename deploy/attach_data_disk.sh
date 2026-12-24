#!/usr/bin/env bash
# =====================================================================
# 把新买的云盘挂成 /data 并迁移现有数据（买盘后执行一次）
#
# 用法：
#   sudo bash deploy/attach_data_disk.sh            # 只探测，不写任何东西
#   sudo bash deploy/attach_data_disk.sh --yes      # 真格式化 + 迁移 + 改 fstab
#
# 做的事：找一块未使用的空盘 → mkfs.ext4 -L kunai-data → 临时挂到 /mnt/kunai-new
#        → 停服务 → rsync /data 过去 → 换挂到 /data → 写 fstab(UUID) → 起服务 → 体检
# 拒绝执行的情况：/data 已是挂载点、找不到候选盘、候选盘上已有文件系统或数据。
# =====================================================================
set -uo pipefail

DATA_DIR="/data"
STAGE="/mnt/kunai-new"
LABEL="kunai-data"
APPLY=0
[[ "${1:-}" == "--yes" ]] && APPLY=1

log() { printf '\n\033[1;36m== %s\033[0m\n' "$*"; }
ok()  { printf '  \033[1;32m✓\033[0m %s\n' "$*"; }
die() { printf '  \033[1;31m✗ %s\033[0m\n' "$*" >&2; exit 1; }

[[ $EUID -eq 0 ]] || die "请用 sudo 运行"

log "1. 前置检查"
mountpoint -q "$DATA_DIR" && die "/data 已经是挂载点，无需重复迁移"
ROOT_SRC=$(findmnt -no SOURCE /)
ok "当前根分区：$ROOT_SRC"
echo "  现有数据：$(du -sh "$DATA_DIR" 2>/dev/null | cut -f1)"

log "2. 找候选盘（整盘、无分区、≥50G、非根盘）"
CAND=""
while read -r name size type; do
  [ "$type" = "disk" ] || continue
  [ "$size" -ge 50 ] || continue
  # 跳过承载 / 的盘
  case "$(basename "$ROOT_SRC")" in
    "$(basename "$name")"*) continue ;;
  esac
  # 已有分区或已有文件系统则跳过（保护有数据的盘）
  [ -n "$(lsblk -no NAME "$name" | tail -n +2)" ] && continue
  [ -n "$(blkid -o value -s TYPE "$name" 2>/dev/null)" ] && continue
  CAND="$name"; CAND_SIZE=$size
done < <(lsblk -dbnpo NAME,SIZE,TYPE)

[ -n "$CAND" ] || die "没找到可用空盘。确认已在控制台把云盘「挂载」到本实例，且未格式化"
ok "候选盘：$CAND（${CAND_SIZE}G）"

if [ "$APPLY" = 0 ]; then
  echo
  echo "  探测模式：什么都没改。确认无误后执行："
  echo "    sudo bash deploy/attach_data_disk.sh --yes"
  exit 0
fi

log "3. 格式化 $CAND（ext4，卷标 $LABEL）"
mkfs.ext4 -F -L "$LABEL" "$CAND" || die "mkfs 失败"
UUID=$(blkid -o value -s UUID "$CAND")
[ -n "$UUID" ] || die "取不到 UUID"
ok "UUID=$UUID"

log "4. 临时挂载 + 迁移数据"
mkdir -p "$STAGE"
mount "$CAND" "$STAGE" || die "临时挂载失败"
systemctl stop kunai && ok "服务已停"
if rsync -aHAX --info=stats1 "$DATA_DIR/" "$STAGE/" >/tmp/kunai-rsync.log 2>&1; then
  ok "已同步 $(du -sh "$STAGE" | cut -f1)"
else
  tail -5 /tmp/kunai-rsync.log
  umount "$STAGE"; systemctl start kunai
  die "rsync 失败，已回滚，服务已恢复"
fi

log "5. 换挂到 /data"
umount "$STAGE"
OLD_BAK="/data.bak.$(date +%F-%H%M)"
[ -e "$OLD_BAK" ] && die "备份目录 $OLD_BAK 已存在，先清理再跑"
mv "$DATA_DIR" "$OLD_BAK" && ok "旧目录留底：$OLD_BAK（确认无误后可删）"
mkdir -p "$DATA_DIR"
mount "$CAND" "$DATA_DIR" || die "挂载失败，旧目录在 $OLD_BAK"

log "6. 写 fstab（按 UUID，重启后自动挂载）"
if grep -q "$UUID" /etc/fstab; then
  ok "fstab 已有该 UUID"
else
  cp /etc/fstab "/etc/fstab.bak.$(date +%F)"
  echo "UUID=$UUID  $DATA_DIR  ext4  defaults,noatime  0 2" >> /etc/fstab
  ok "已追加 fstab 条目（原文件已备份）"
fi
mount -a && ok "mount -a 通过"

log "7. 恢复服务 + 体检"
chown -R kunai:kunai "$DATA_DIR"
systemctl start kunai
for i in $(seq 1 30); do
  sleep 5
  code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 5 http://127.0.0.1:8000/api/health || echo 000)
  [ "$code" = "200" ] && break
done
[ "$code" = "200" ] && ok "服务健康 200" || printf '  \033[1;31m✗ 服务未起来，查 journalctl -u kunai -n 80\033[0m\n'

df -h "$DATA_DIR"
echo
echo "  迁移完成。旧数据备份在 $OLD_BAK，观察 1-2 天没问题后执行："
echo "    rm -rf $OLD_BAK"
