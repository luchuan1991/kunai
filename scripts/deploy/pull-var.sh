#!/usr/bin/env bash
# 从服务器把运行态拉回本地（备份方向与 push.sh 相反）。
#
# 用法：bash scripts/deploy/pull-var.sh root@IP
#
# 为什么需要它：账号库、任务记录、导出审计只在服务器上，本机不存副本。
# 万一服务器盘坏了，这些是唯一副本——要定期拉一份到本地。
# 反过来（本地推 var/ 到服务器）是禁止的，见 push.sh 的说明。

set -uo pipefail

REMOTE="${1:-}"
if [ -z "$REMOTE" ]; then
  echo "用法：bash scripts/deploy/pull-var.sh root@IP" >&2
  exit 2
fi

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
REMOTE_DIR="${KUNAI_REMOTE_DIR:-/srv/kunai}"
STAMP="$(date +%Y%m%d_%H%M%S)"
DEST="$ROOT/_data/server_backup/$STAMP"

mkdir -p "$DEST"
echo "拉取服务器运行态 → $DEST"

# 先停一下写操作再拉，避免拷到写了一半的 sqlite（sqlite 有 -wal 文件，
# 直接用 rsync 拷主库可能拿到不一致快照）。用 sqlite3 .backup 做一致性备份。
ssh "$REMOTE" bash -s <<REMOTE_SCRIPT
set -uo pipefail
cd "$REMOTE_DIR" || exit 1
mkdir -p /tmp/kunai_bak
for db in webapp/var/accounts/account.db webapp/var/agent/agent.db; do
  if [ -f "\$db" ]; then
    name=\$(basename "\$db")
    if command -v sqlite3 >/dev/null 2>&1; then
      sqlite3 "\$db" ".backup /tmp/kunai_bak/\$name" && echo "  一致备份 \$name"
    else
      cp "\$db" "/tmp/kunai_bak/\$name" && echo "  普通拷贝 \$name（未装 sqlite3）"
    fi
  fi
done
REMOTE_SCRIPT

rsync -az -e "ssh -o ConnectTimeout=15" \
  "$REMOTE:/tmp/kunai_bak/" "$DEST/" || { echo "拉取失败" >&2; exit 1; }

ssh "$REMOTE" "rm -rf /tmp/kunai_bak"

ls -la "$DEST"
echo
echo "备份完成。恢复方法：把 .db 拷回服务器 webapp/var/ 对应位置后重启服务。"
