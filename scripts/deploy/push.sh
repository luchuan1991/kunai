#!/usr/bin/env bash
# kunai 上云：本地改完，把代码推到云服务器并重启。
#
# 用法（Windows 上用 Git Bash，仓库根目录）：
#   bash scripts/deploy/push.sh root@1.2.3.4
#   bash scripts/deploy/push.sh root@1.2.3.4 --dry-run     只看会传什么，不动远端
#   bash scripts/deploy/push.sh root@1.2.3.4 --data        首次部署，连数据一起传
#
# 三条铁律，逐条落实在代码里：
#   1. 绝不推 var/（账号库、任务记录、导出审计都在里面，盖掉就是事故）；
#   2. 绝不推 .venv / .venv_pnp（Windows 的虚拟环境在 Linux 上不能用，服务器自己建）；
#   3. 备份方向相反：服务器数据用 pull-var.sh 拉回本地，不用这个脚本。
#
# 传输方式自动选：有 rsync 用 rsync（增量最快）；没有就用 tar + scp。
# Windows 的 Git Bash 默认没装 rsync，所以这条兜底路径是必需的，不是可选。

set -uo pipefail

REMOTE="${1:-}"
shift || true
DRY=""
WITH_DATA=""

for arg in "$@"; do
  case "$arg" in
    --dry-run) DRY="1" ;;
    --data)    WITH_DATA="1" ;;
    -h|--help) sed -n '2,22p' "$0"; exit 0 ;;
    *) echo "未知参数：$arg（可用 --dry-run / --data）" >&2; exit 2 ;;
  esac
done

if [ -z "$REMOTE" ]; then
  echo "用法：bash scripts/deploy/push.sh root@服务器IP [--dry-run] [--data]" >&2
  exit 2
fi

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT" || exit 1

REMOTE_DIR="${KUNAI_REMOTE_DIR:-/srv/kunai}"
STAMP="$(date +%Y%m%d_%H%M%S)"
SSH_OPTS="-o ConnectTimeout=15"

echo "============================================================"
echo "  kunai 上云"
echo "  本地：$ROOT"
echo "  远端：$REMOTE:$REMOTE_DIR"
echo "  时间：$STAMP"
echo "============================================================"

# ---------------------------------------------------------------------------
# 排除清单：本脚本最重要的一段。改错一条就可能丢数据。
# ---------------------------------------------------------------------------
EXCLUDES=(
  # —— 运行态：绝不能从本地覆盖 ——
  "webapp/var"
  "var"
  # —— 虚拟环境：平台不兼容 ——
  ".venv"
  ".venv_pnp"
  "venv"
  "__pycache__"
  "*.pyc"
  ".pytest_cache"
  "node_modules"
  # —— 大体积数据：首次用 --data 单独传，日常不同步 ——
  "data"
  "pretrain"
  "solutions"
  "_data"
  "_archive"
  # —— 本地产物与临时目录 ——
  "output"
  "outputs"
  "tmp_fig"
  "release"
  "tmp_edge_profile*"
  ".git"
  "*.log"
  "desktop.ini"
  # Windows 专用脚本，Linux 上用不到
  "*.bat"
  "*.xlsm"
  "*.zip"
)

RSYNC_EXCLUDES=()
for e in "${EXCLUDES[@]}"; do RSYNC_EXCLUDES+=("--exclude=$e"); done

# ---------------------------------------------------------------------------
# 通道自检
# ---------------------------------------------------------------------------
if ! ssh $SSH_OPTS -o BatchMode=yes "$REMOTE" "echo ok" >/dev/null 2>&1; then
  echo
  echo "无法免密登录 $REMOTE。" >&2
  echo "先配 SSH 公钥（Windows 上一条命令）：" >&2
  echo "  ssh-keygen -t ed25519 -N '' -f ~/.ssh/id_ed25519   # 已有则跳过" >&2
  echo "  ssh-copy-id $REMOTE" >&2
  echo "或者临时用密码：把脚本里的 BatchMode=yes 去掉。" >&2
  exit 1
fi

ssh $SSH_OPTS "$REMOTE" "mkdir -p '$REMOTE_DIR'" || { echo "远端目录创建失败" >&2; exit 1; }

# 检测远端有没有 rsync（决定用哪条通道）
HAS_RSYNC=""
if command -v rsync >/dev/null 2>&1 && ssh $SSH_OPTS "$REMOTE" "command -v rsync" >/dev/null 2>&1; then
  HAS_RSYNC="1"
fi

echo
if [ -n "$HAS_RSYNC" ]; then
  echo "[通道] rsync（增量传输）"
else
  echo "[通道] tar + scp（本机或远端没有 rsync，用等价方案）"
fi

# ---------------------------------------------------------------------------
# 1) 推代码
# ---------------------------------------------------------------------------
echo
echo "[1/4] 推送代码层..."

if [ -n "$DRY" ]; then
  echo "  （预览：以下文件会被推送，var/ 与 venv 与 data 不在列表里）"
  # 预览用本地 find + 排除判断，不需要真的连远端
  PY_SNIP='
import os, sys
EX = {"webapp/var","var",".venv",".venv_pnp","venv","__pycache__",".pytest_cache",
      "node_modules","data","pretrain","solutions","_data","_archive","output",
      "outputs","tmp_fig","release",".git"}
# 只列"危险"后缀：.pyc/.log/.zip 是产物，.bat/.xlsm 是 Windows 专用（云端无用但不危险）
EXT = (".pyc",".log",".zip")
n = 0
for r, ds, fs in os.walk("."):
    rel = os.path.relpath(r, ".")
    rel = "" if rel == "." else rel
    parts = rel.split(os.sep) if rel else []
    if any(p in EX for p in parts) or any(p.startswith("tmp_edge_profile") for p in parts):
        ds[:] = []
        continue
    ds[:] = [d for d in ds if d not in EX and not d.startswith("tmp_edge_profile")]
    for f in fs:
        if f.endswith(EXT) or f.endswith((".bat", ".xlsm")):
            continue
        print(os.path.join(rel, f) if rel else f)
        n += 1
        if n >= 40:
            print("  …（仅列前 40 项）")
            sys.exit(0)
'
  if command -v python >/dev/null 2>&1; then python -c "$PY_SNIP"; else python3 -c "$PY_SNIP"; fi
  echo
  echo "（--dry-run：未改动远端）"
  exit 0
fi

if [ -n "$HAS_RSYNC" ]; then
  # --delete 只作用于被同步的路径；var/ 与 data/ 已在排除列表里，不会被删。
  rsync -az --info=stats1 "${RSYNC_EXCLUDES[@]}" \
    -e "ssh $SSH_OPTS" --delete ./ "$REMOTE:$REMOTE_DIR/"
  RC=$?
else
  # tar + scp：本地打一个只含代码的包，远端解开覆盖。
  # 用 tar 的 --exclude 保证 var/ 与 venv 不进包——这是不丢数据的根本保证。
  TAR_EXCLUDES=""
  for e in "${EXCLUDES[@]}"; do TAR_EXCLUDES="$TAR_EXCLUDES --exclude=./$e"; done
  TMPBALL="$(mktemp -d)/kunai_code_$STAMP.tar.gz"
  echo "  打包中（只含代码）..."
  # shellcheck disable=SC2086
  tar czf "$TMPBALL" $TAR_EXCLUDES -C "$ROOT" . 2>/dev/null
  RC=$?
  if [ $RC -eq 0 ]; then
    SIZE=$(du -h "$TMPBALL" | cut -f1)
    echo "  包大小 $SIZE，上传中..."
    scp $SSH_OPTS "$TMPBALL" "$REMOTE:/tmp/" && \
      ssh $SSH_OPTS "$REMOTE" "cd '$REMOTE_DIR' && tar xzf /tmp/$(basename "$TMPBALL") && rm -f /tmp/$(basename "$TMPBALL")"
    RC=$?
  fi
  rm -rf "$(dirname "$TMPBALL")"
fi

if [ ${RC:-1} -ne 0 ]; then
  echo "传输失败（返回 ${RC}）。常见原因：网络中断、磁盘满、SSH 密钥未配。" >&2
  exit ${RC}
fi

# ---------------------------------------------------------------------------
# 2) 首次：传数据
# ---------------------------------------------------------------------------
echo
if [ -n "$WITH_DATA" ]; then
  echo "[2/4] 首次部署：传数据（这次很久，看带宽；中断可重跑续传）..."
  for d in data pretrain solutions; do
    [ -d "$d" ] || continue
    echo "  → $d"
    if [ -n "$HAS_RSYNC" ]; then
      rsync -az --info=progress2 -e "ssh $SSH_OPTS" "./$d/" "$REMOTE:$REMOTE_DIR/$d/" \
        || echo "  ! $d 中断，可重跑本脚本续传"
    else
      tar czf - -C "$ROOT" "$d" | ssh $SSH_OPTS "$REMOTE" "cd '$REMOTE_DIR' && tar xzf -" \
        || echo "  ! $d 中断，可重跑"
    fi
  done
else
  echo "[2/4] 跳过数据目录（日常不同步）。首次部署请加 --data。"
fi

# ---------------------------------------------------------------------------
# 3) 远端准备环境
# ---------------------------------------------------------------------------
echo
echo "[3/4] 远端准备运行环境..."

ssh $SSH_OPTS "$REMOTE" bash -s <<REMOTE_SCRIPT
set -uo pipefail
cd "$REMOTE_DIR" || exit 1

# 留一份可回滚快照（只含代码）
mkdir -p releases
if [ -d webapp/app ]; then
  tar czf "releases/code_$STAMP.tar.gz" \
    --exclude='webapp/var' --exclude='__pycache__' \
    webapp/app webapp/static webapp/tests webapp/run.py packages skills scripts 2>/dev/null \
    && echo "  快照：releases/code_$STAMP.tar.gz"
fi

# venv 不存在才建（重建一次几分钟，没必要每次做）
if [ ! -x venv/bin/python ]; then
  echo "  创建 venv..."
  python3 -m venv venv || { echo "  ! venv 失败，检查 python3-venv"; exit 1; }
  venv/bin/pip install -q --upgrade pip
fi

# 依赖只在清单变化时重装。
# 用 requirements-cpu.txt 而不是 ci 版：ci 版是精简的（34 行，只够跑测试），
# 拿它装出来的环境能过 pytest 但起不了服务——这是上云最容易踩的坑。
REQ=requirements-cpu.txt
if [ -f "\$REQ" ]; then
  HASH=\$(md5sum "\$REQ" | cut -d' ' -f1)
  OLD=\$(cat .req_hash 2>/dev/null || echo "")
  if [ "\$HASH" != "\$OLD" ]; then
    echo "  依赖有变化，安装中（几分钟）..."
    venv/bin/pip install -q -r "\$REQ" && echo "\$HASH" > .req_hash
  else
    echo "  依赖未变化，跳过"
  fi
fi

mkdir -p webapp/var
REMOTE_SCRIPT

# ---------------------------------------------------------------------------
# 4) 重启并自检
# ---------------------------------------------------------------------------
echo
echo "[4/4] 重启服务并自检..."

ssh $SSH_OPTS "$REMOTE" bash -s <<REMOTE_SCRIPT
set -uo pipefail
cd "$REMOTE_DIR" || exit 1

if systemctl list-unit-files 2>/dev/null | grep -q '^kunai.service'; then
  sudo systemctl restart kunai && sleep 6
  sudo systemctl is-active kunai && echo "  服务：active"
else
  echo "  未安装 kunai.service（首次请先跑 scripts/deploy/install-service.sh）"
fi

for i in 1 2 3 4 5; do
  if curl -sf --max-time 5 http://127.0.0.1:8000/api/health > /tmp/k_h.json 2>/dev/null; then
    echo "  健康：\$(head -c 110 /tmp/k_h.json)"
    break
  fi
  sleep 4
done

venv/bin/python - <<PY 2>/dev/null || echo "  （数据自检跳过）"
import sys
sys.path.insert(0, "webapp")
try:
    from app import local_case, formula_db
    print("  医案:", local_case.stats().get("cases"))
    print("  方剂:", formula_db.search("", size=1).get("total"))
except Exception as exc:
    print("  数据自检:", type(exc).__name__, str(exc)[:70])
PY
REMOTE_SCRIPT

echo
echo "============================================================"
echo "  完成。"
echo "  看日志：ssh $REMOTE 'journalctl -u kunai -n 80 --no-pager'"
echo "  回滚：  bash scripts/deploy/rollback.sh $REMOTE $STAMP"
echo "============================================================"
