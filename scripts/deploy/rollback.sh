#!/usr/bin/env bash
# 回滚代码到某个快照（push.sh 每次推送会自动留一份）。
#
# 用法：bash scripts/deploy/rollback.sh root@IP 20261207_0130
#       bash scripts/deploy/rollback.sh root@IP --list     看有哪些快照
#
# 只换代码，不动 var/ 与 data/——数据不会因为回滚丢失。

set -uo pipefail

REMOTE="${1:-}"
TARGET="${2:-}"

if [ -z "$REMOTE" ] || [ -z "$TARGET" ]; then
  echo "用法：bash scripts/deploy/rollback.sh root@IP <时间戳> | --list" >&2
  exit 2
fi

REMOTE_DIR="${KUNAI_REMOTE_DIR:-/srv/kunai}"

if [ "$TARGET" = "--list" ]; then
  ssh "$REMOTE" "ls -1t $REMOTE_DIR/releases/code_*.tar.gz 2>/dev/null | head -20"
  exit 0
fi

ssh "$REMOTE" bash -s <<REMOTE_SCRIPT
set -uo pipefail
cd "$REMOTE_DIR" || exit 1
SNAP="releases/code_$TARGET.tar.gz"
if [ ! -f "\$SNAP" ]; then
  echo "快照不存在：\$SNAP" >&2
  echo "可用快照：" >&2
  ls -1t releases/code_*.tar.gz 2>/dev/null | head -10 >&2
  exit 1
fi

# 先把当前状态也存一份，回滚本身也能被回滚（有人回滚错了要能救回来）
tar czf "releases/code_before_rollback_\$(date +%Y%m%d_%H%M%S).tar.gz" \
  --exclude='webapp/var' --exclude='__pycache__' \
  webapp/app webapp/static webapp/tests webapp/run.py packages skills scripts 2>/dev/null || true

echo "  正在恢复到 \$SNAP ..."
# 只解包覆盖代码，不删除 var/ 与 data/
tar xzf "\$SNAP" -C .

if systemctl list-unit-files 2>/dev/null | grep -q '^kunai.service'; then
  sudo systemctl restart kunai && sleep 5
  sudo systemctl is-active kunai && echo "  服务已重启"
fi
echo "  回滚完成。注意：数据（账号、任务、产物）未受影响。"
REMOTE_SCRIPT
