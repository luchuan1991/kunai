#!/usr/bin/env bash
# sync_kunai.sh —— 把 Windows 上的 kunai 同步成一份"Linux 可跑"的副本
#
# 为什么不在本目录复制一份 kunai：
#   仓库里 data.zip(10GB) / packages.zip / solutions.zip / .git 加起来 >12GB，
#   复制两份既占空间，也会让"哪份是准的"变得不可知。这里用同步而不是复制：
#   代码永远只有一个事实源（D:\kunai 或 git 远端），NPU 目录只放环境与适配层。
#
# 用法（在 Git Bash / WSL 里执行）：
#   bash sync_kunai.sh /d/kunai /opt/kunai            # 本机 → 本地目录
#   bash sync_kunai.sh /d/kunai kunai@医院IP:/opt/kunai  # 本机 → 服务器（走 ssh）
#
# 排除清单（按需改）：.git / data / pretrain / 各类 zip / 缓存 / 训练产物
set -euo pipefail

SRC="${1:-/d/kunai}"
DST="${2:-/opt/kunai}"

[[ -d "$SRC" ]] || { echo "源目录不存在：$SRC" >&2; exit 1; }

EXCLUDES=(
  --exclude=.git
  --exclude=.github
  --exclude=.workbuddy
  --exclude=data
  --exclude=pretrain
  --exclude=_archive
  --exclude='*.zip'
  --exclude='*.rar'
  --exclude='__pycache__'
  --exclude='*.pyc'
  --exclude='.pytest_cache'
  --exclude='*.egg-info'
  --exclude='outputs'
  --exclude='checkpoints'
  --exclude='*.pth'
  --exclude='*.pt'
  --exclude='.venv'
  --exclude='kunai_envs'
  --exclude='pyarmor_runtime_*'
)

echo "源：$SRC"
echo "目标：$DST"
echo "排除：.git / data / pretrain / _archive / *.zip / 缓存 / 权重 / 训练产物"
echo

if [[ "$DST" == *:* ]]; then
  # 远端：tar 管道（不依赖 rsync，服务器一般没装）
  echo "→ 远端模式（tar over ssh）"
  tar -C "$SRC" "${EXCLUDES[@]}" -cf - . \
    | ssh "${DST%%:*}" "mkdir -p '${DST#*:}' && tar -xf - -C '${DST#*:}'"
else
  command -v rsync >/dev/null 2>&1 || { echo "需要 rsync（apt install rsync）" >&2; exit 1; }
  mkdir -p "$DST"
  rsync -a --delete "${EXCLUDES[@]}" "$SRC"/ "$DST"/
fi

echo
echo "完成。服务器上还要做两件事（见 README §4.4 / §4.7）："
echo "  1) 装依赖：pip install -r <本目录>/requirements-npu.txt"
echo "  2) 放宽 doctor.py 的 Python 版本检查（sed 命令在 README §4.7）"
