#!/usr/bin/env bash
# 每天定时把本地改动推到云服务器（"本地改完，当天上云"的自动化版本）。
#
# 两种用法，选一种：
#
# A. 本地定时（推荐，Windows 用任务计划程序）
#    让本机每天早上 8 点跑这份脚本：只在**有代码改动**时才推，没改动就什么都不做。
#    优点：改动从哪台机器来都行，不依赖中转仓。
#    缺点：本机必须开着。
#
# B. 服务器定时拉（需要中转仓）
#    代码先 push 到 GitHub 私有库，服务器每天 git pull 再重启。
#    优点：本机可以关机。
#    缺点：多一步提交；本项目把 BaiduSyncdisk 当工作区，git 历史可能不干净。
#
# 这里实现 A。配 Windows 任务计划：
#   schtasks /create /tn "kunai 每日上云" /tr "bash D:\kunai\BaiduSyncdisk\scripts\deploy\auto-push.sh root@IP" /sc daily /st 08:00

set -uo pipefail

REMOTE="${1:-}"
if [ -z "$REMOTE" ]; then
  echo "用法：bash scripts/deploy/auto-push.sh root@服务器IP" >&2
  exit 2
fi

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT" || exit 1
LOG="$ROOT/_data/deploy/auto-push.log"
mkdir -p "$(dirname "$LOG")"

say() { echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*" | tee -a "$LOG"; }

# ---------------------------------------------------------------------------
# 判断"有没有值得推的改动"
#
# 用文件 mtime 与上次成功推送的时间戳比较，而不是 git diff：
# 这个仓库放在网盘同步目录里，git 状态常常是脏的（同步客户端会改 mtime），
# 用 git 判断会天天"有改动"然后白推一遍。
# ---------------------------------------------------------------------------
STAMP_FILE="$ROOT/_data/deploy/.last_push"
WATCH_DIRS=(webapp/app webapp/static webapp/tests packages skills scripts docs)

changed=""
for d in "${WATCH_DIRS[@]}"; do
  [ -d "$d" ] || continue
  newer=$(find "$d" -type f \( -name '*.py' -o -name '*.js' -o -name '*.css' \
            -o -name '*.html' -o -name '*.md' -o -name '*.sh' -o -name '*.json' \) \
            -newer "$STAMP_FILE" 2>/dev/null | head -5)
  if [ -n "$newer" ]; then
    changed="$newer"
    break
  fi
done

if [ -z "$changed" ]; then
  say "无代码改动，跳过。"
  exit 0
fi

say "检测到改动，开始推送："
echo "$changed" | sed 's/^/    /' | tee -a "$LOG"

# 推之前先跑一遍导出测试：它是本项目对"数据边界"最敏感的一组用例。
# 跳过它不是省时间，是把一次可能的数据库口径错误直接推到线上。
if [ -x venv/bin/python ]; then PY=venv/bin/python
elif [ -x .venv_pnp/Scripts/python.exe ]; then PY=.venv_pnp/Scripts/python.exe
else PY=""; fi

if [ -n "$PY" ]; then
  say "本地跑导出测试（30 秒左右）..."
  if ! "$PY" -m pytest webapp/tests/test_export.py -q --no-header >>"$LOG" 2>&1; then
    say "❌ 导出测试未通过，本次不推送。看日志：$LOG"
    exit 1
  fi
fi

# 真正推送
if bash "$ROOT/scripts/deploy/push.sh" "$REMOTE" >>"$LOG" 2>&1; then
  touch "$STAMP_FILE"
  say "✅ 推送成功。"
else
  say "❌ 推送失败，详见 $LOG"
  exit 1
fi
