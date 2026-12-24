#!/usr/bin/env bash
# /data 容量哨兵：每天一次，写 journal + /var/log/kunai-disk.log
# 阈值 70% 提示、85% 警告、92% 紧急（不自动做任何破坏性动作）
set -uo pipefail
LOG="/var/log/kunai-disk.log"
use=$(df --output=pcent /data | tail -1 | tr -dc '0-9')
avail=$(df -h --output=avail /data | tail -1 | tr -d ' ')
data_size=$(du -sh /data/kunai 2>/dev/null | cut -f1)

if   [ "$use" -ge 92 ]; then level="紧急"
elif [ "$use" -ge 85 ]; then level="警告"
elif [ "$use" -ge 70 ]; then level="提示"
else level="正常"; fi

line="$(date '+%F %T') /data 使用 ${use}% 剩 ${avail} 数据 ${data_size} [${level}]"
echo "$line"
[ "$level" = "正常" ] || echo "$line" >> "$LOG"

if [ "$use" -ge 85 ]; then
  echo "  处理：sudo bash /opt/kunai/deploy/attach_data_disk.sh（买盘后迁移），或清理 /data/kunai/backup" >&2
fi
exit 0
