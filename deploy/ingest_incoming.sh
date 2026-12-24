#!/usr/bin/env bash
# =====================================================================
# 桌面端上行包入库（只增不覆盖，数据库以服务端为准）
#
# 桌面端 sync_up.ps1 把 uploads/analysis/projects 打成 tgz 传到
# /data/kunai/incoming/，本脚本负责入库：
#   - 只新增服务端没有的文件（rsync --ignore-existing），绝不覆盖云端已有数据
#   - 不碰任何数据库（账号、订单、额度以服务端为准）
#   - 处理完的包移到 incoming/processed/，保留最近 10 个
#
# 用法：sudo bash deploy/ingest_incoming.sh [--dry-run]
# =====================================================================
set -uo pipefail

INC=/data/kunai/incoming
VAR=/data/kunai/var
DRY=0
[[ "${1:-}" == "--dry-run" ]] && DRY=1

mkdir -p "$INC/processed"
shopt -s nullglob
pkgs=("$INC"/*.tgz)
if [ ${#pkgs[@]} -eq 0 ]; then
  echo "没有待入库的上行包（$INC/*.tgz）"
  exit 0
fi

for pkg in "${pkgs[@]}"; do
  echo "== $(basename "$pkg")"
  tmp=$(mktemp -d /tmp/kunai-ingest-XXXXXX)
  tar -xzf "$pkg" -C "$tmp" || { echo "  解包失败，跳过"; rm -rf "$tmp"; continue; }
  added=0; skipped=0
  for sub in uploads analysis projects; do
    [ -d "$tmp/$sub" ] || continue
    if [ $DRY = 1 ]; then
      n=$(rsync -a --ignore-existing --dry-run --stats "$tmp/$sub/" "$VAR/$sub/" 2>/dev/null \
          | awk '/Number of regular files transferred/{print $NF}')
      echo "  [dry-run] $sub 将新增 ${n:-0} 个文件"
      continue
    fi
    mkdir -p "$VAR/$sub"
    out=$(rsync -a --ignore-existing --stats "$tmp/$sub/" "$VAR/$sub/" 2>/dev/null)
    n=$(echo "$out" | awk '/Number of regular files transferred/{print $NF}')
    added=$((added + ${n:-0}))
  done
  rm -rf "$tmp"
  if [ $DRY = 1 ]; then
    continue
  fi
  chown -R kunai:kunai "$VAR" 2>/dev/null
  echo "  新增 $added 个文件（已存在的同名文件一律不覆盖）"
  mv "$pkg" "$INC/processed/"
done

# 清理旧包
ls -1t "$INC/processed"/*.tgz 2>/dev/null | tail -n +11 | xargs -r rm -f
echo "完成。"
