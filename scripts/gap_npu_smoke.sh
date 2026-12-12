#!/usr/bin/env bash
# 昇腾 / Linux 上验收 G1–G13（四步：环境 → 审计 → 全量冒烟 → NPU 状态）
#
# 用法：
#   bash scripts/gap_npu_smoke.sh                # 默认 npu:0，冒烟 6 轮
#   bash scripts/gap_npu_smoke.sh npu:1 10       # 指定卡与轮数
#   bash scripts/gap_npu_smoke.sh cpu 6          # 纯 CPU 对照（无 NPU 机器用）
#
# 前置（README §4）：
#   source /usr/local/Ascend/ascend-toolkit/set_env.sh
#   source .venv/bin/activate      # 或直接用 KUNAI_PYTHON_EXECUTABLE 指定
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_DIR"

PY="${KUNAI_PYTHON_EXECUTABLE:-python}"
DEV="${1:-${KUNAI_DEVICE:-npu:0}}"
EPOCHS="${2:-6}"
DATA_DIR="${KUNAI_DATA_DIR:-/data/kunai}"
OUT="${DATA_DIR}/gap_verify_$(echo "$DEV" | tr ':' '_').csv"

echo "== 1/4 设备与环境 =="
"$PY" -m kunai_std gap env

echo
echo "== 2/4 可移植性审计（有 high 直接失败） =="
"$PY" -m kunai_std.core.portability --strict

echo
echo "== 3/4 13 条缺口冒烟：device=$DEV epochs=$EPOCHS =="
AMP_FLAG=""
if [[ "$DEV" == npu* || "$DEV" == cuda* ]]; then
  AMP_FLAG="--amp"     # 910B 用 bf16；CPU 上加了也是空操作
fi
"$PY" -m kunai_std gap verify --device "$DEV" --epochs "$EPOCHS" $AMP_FLAG --out "$OUT"

echo
echo "== 4/4 设备驱动状态 =="
if command -v npu-smi >/dev/null 2>&1; then
  npu-smi info | head -25
else
  echo "未找到 npu-smi（CPU 机器可忽略这一步）"
fi

echo
echo "全部完成。验收表：$OUT"
echo "跑全量精度（不缩轮数）：$PY -m kunai_std gap verify --device $DEV $AMP_FLAG"
