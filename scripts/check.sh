#!/usr/bin/env bash
# kunai-check —— 医生用的 10 秒体检（不装任何东西，只读）
#
#   kunai-check
#
# 输出 6 行，每行 OK / WARN / FAIL。全 OK 就能开工。
set -uo pipefail

PY="${KUNAI_PYTHON_EXECUTABLE:-/opt/kunai-envs/train/bin/python}"
KUNAI_HOME="${KUNAI_HOME:-/opt/kunai}"
SELF="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VERIFY="$SELF/verify_npu.py"
[[ -f "$VERIFY" ]] || VERIFY="$KUNAI_HOME/../kunai/verify_npu.py"

G=$'\033[32m'; Y=$'\033[33m'; R=$'\033[31m'; D=$'\033[2m'; Z=$'\033[0m'
ok(){ echo "${G}[OK]${Z}   $*"; }
warn(){ echo "${Y}[WARN]${Z} $*"; }
bad(){ echo "${R}[FAIL]${Z} $*"; }

echo "kunai 环境体检  $(date '+%F %T')"
echo "──────────────────────────────────────────────"

# 1 NPU 硬件
if command -v npu-smi >/dev/null 2>&1 && npu-smi info >/dev/null 2>&1; then
  ok "NPU 硬件   $(npu-smi info 2>/dev/null | grep -ci ascend || echo '?') 片可见"
else
  warn "NPU 硬件   不可见（统计/机器学习仍可用，深度学习会失败）"
fi

# 2 Python 与关键包
if [[ -x "$PY" ]]; then
  ok "Python     $("$PY" -V 2>&1)"
else
  bad "Python     找不到 $PY（联系信息科）"; exit 1
fi

# 3 torch / NPU
if out="$("$PY" - <<'EOF' 2>/dev/null
try:
    import torch, torch_npu
    print(f"{torch.__version__} / {torch_npu.__version__} / npu={torch.npu.is_available()}")
except Exception as e:
    print(f"ERR {type(e).__name__}")
EOF
)"; then
  [[ "$out" == *"npu=True"* ]] && ok "torch      $out" || warn "torch      $out（NPU 不可用）"
else
  bad "torch      未安装或损坏（README §4.3）"
fi

# 4 数据目录
if [[ -d "${KUNAI_DATA_DIR:-/data/kunai}" ]]; then
  n=$(find "${KUNAI_DATA_DIR:-/data/kunai}" -maxdepth 2 -type f 2>/dev/null | wc -l)
  ok "数据目录   ${KUNAI_DATA_DIR:-/data/kunai}（${n} 个文件）"
else
  warn "数据目录   ${KUNAI_DATA_DIR:-/data/kunai} 不存在（把去标识化数据放这里）"
fi

# 5 门户
port=$(grep -E '^\s*port:' "$KUNAI_HOME/webapp/config.yaml" 2>/dev/null | head -1 | tr -dc '0-9')
port=${port:-8000}
if command -v ss >/dev/null 2>&1 && ss -lnt 2>/dev/null | grep -q ":$port "; then
  ok "门户       :$port 已监听"
else
  warn "门户       :$port 未监听（kunai-web start）"
fi

# 6 六线自检（复用 verify_npu.py，只取结论行）
if [[ -f "$VERIFY" ]]; then
  echo "──────────────────────────────────────────────"
  KUNAI_HOME="$KUNAI_HOME" "$PY" "$VERIFY" --offline 2>/dev/null | tail -n 2 | sed "s/^/${D}${Z}/"
else
  warn "找不到 verify_npu.py，跳过六线自检"
fi
