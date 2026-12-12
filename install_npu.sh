#!/usr/bin/env bash
# =============================================================================
# kunai-npu 安装脚本（幂等，可重复执行）
#
# 用法：
#   sudo bash install_npu.sh --dry-run                 # 先看会做什么
#   sudo bash install_npu.sh --torch-npu 2.7.1.post10  # 实际安装
#   bash install_npu.sh --help
#
# 它只做 7 件事：预检 → 建 venv → 装 torch+torch_npu → 装依赖 → 装垫片
#               → 生成 kunai-run / kunai-web 命令 → 跑自检
# 不碰驱动、不碰 CANN（那是信息科的活），不改 kunai 仓库里的算法代码。
# =============================================================================
set -euo pipefail

# ---------------------------------------------------------------- 默认参数
PY_VER="3.11"
TORCH_VER="2.7.1"
TORCH_NPU_VER=""                 # 必填或交互选择；见 README §4.3 矩阵
VENV_DIR="/opt/kunai-envs/train"
REPO_DIR="/opt/kunai"
SELF_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WHEEL_DIR="${SELF_DIR}/wheelhouse"
DRY_RUN=0
SKIP_DEPS=0
NO_SHIM=0
BIN_DIR="/usr/local/bin"

usage() {
  sed -n '2,16p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
  cat <<'EOF'

可选参数：
  --torch-npu VER    torch_npu 版本（如 2.7.1.post10 / 2.7.1.post4 / 2.7.1.post2）
  --torch VER        torch 版本（默认 2.7.1）
  --py VER           Python 版本（默认 3.11）
  --venv DIR         虚拟环境目录（默认 /opt/kunai-envs/train）
  --repo DIR         kunai 仓库目录（默认 /opt/kunai）
  --wheel-dir DIR    离线 wheel 目录（默认 ./wheelhouse）
  --bin DIR          命令安装目录（默认 /usr/local/bin）
  --skip-deps        只装 torch 与垫片，不装 requirements
  --no-shim          不装 npu_compat 垫片（纯手工调试用）
  --dry-run          只打印命令，不执行
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --torch-npu) TORCH_NPU_VER="${2:?}"; shift 2 ;;
    --torch)     TORCH_VER="${2:?}";     shift 2 ;;
    --py)        PY_VER="${2:?}";        shift 2 ;;
    --venv)      VENV_DIR="${2:?}";      shift 2 ;;
    --repo)      REPO_DIR="${2:?}";      shift 2 ;;
    --wheel-dir) WHEEL_DIR="${2:?}";     shift 2 ;;
    --bin)       BIN_DIR="${2:?}";       shift 2 ;;
    --skip-deps) SKIP_DEPS=1;            shift ;;
    --no-shim)   NO_SHIM=1;              shift ;;
    --dry-run)   DRY_RUN=1;              shift ;;
    -h|--help)   usage; exit 0 ;;
    *) echo "未知参数：$1（--help 看用法）" >&2; exit 2 ;;
  esac
done

# ---------------------------------------------------------------- 工具函数
C_OK=$'\033[32m'; C_WARN=$'\033[33m'; C_ERR=$'\033[31m'; C_DIM=$'\033[2m'; C_0=$'\033[0m'
step()  { echo; echo "${C_OK}==> $*${C_0}"; }
info()  { echo "    $*"; }
warn()  { echo "${C_WARN}[WARN]${C_0} $*"; }
die()   { echo "${C_ERR}[FAIL]${C_0} $*" >&2; exit 1; }
run() {
  printf '%s$ %s%s\n' "$C_DIM" "$*" "$C_0"
  [[ $DRY_RUN -eq 1 ]] || "$@"
}

need_root() {
  if [[ $DRY_RUN -eq 0 && $EUID -ne 0 ]]; then
    die "需要 root（写 /opt 与 $BIN_DIR）。或改 --venv/--bin 到有权限的目录。"
  fi
}

# ---------------------------------------------------------------- 0. 预检
step "0/7 预检"
ARCH="$(uname -m)"
info "架构        : $ARCH"
info "系统        : $(. /etc/os-release 2>/dev/null && echo "${PRETTY_NAME:-unknown}" || uname -s)"
[[ "$ARCH" == "aarch64" || "$ARCH" == "x86_64" ]] || die "不支持的架构 $ARCH（仅 aarch64 / x86_64）"

if command -v npu-smi >/dev/null 2>&1; then
  if npu-smi info >/dev/null 2>&1; then
    info "NPU         : $(npu-smi info 2>/dev/null | grep -ci ascend || echo '?') 片，Health OK"
  else
    warn "npu-smi 存在但执行失败——驱动可能未加载。统计/机器学习可继续，深度学习会失败。"
  fi
else
  warn "未找到 npu-smi：本机可能不是昇腾环境。装完只能跑 CPU 线。"
fi

[[ -f /usr/local/Ascend/ascend-toolkit/set_env.sh ]] \
  && info "CANN        : 已安装（set_env.sh 存在）" \
  || warn "未找到 CANN set_env.sh：torch_npu 将无法工作，请先让信息科装 CANN。"

command -v "python${PY_VER}" >/dev/null 2>&1 \
  || die "未找到 python${PY_VER}。Ubuntu: apt install python${PY_VER} python${PY_VER}-venv；openEuler: dnf install python3.11"
info "Python      : $(python${PY_VER} -V 2>&1)"

[[ -d "$REPO_DIR/packages" ]] || die "在 $REPO_DIR 找不到 packages/，请先同步 kunai 代码或用 --repo 指定。"

if [[ -z "$TORCH_NPU_VER" ]]; then
  echo
  echo "请选择 torch_npu 版本（按宿主机 CANN 选，规则见 README §4.3）："
  echo "  1) 2.7.1.post10   CANN 9.1.x   ← 推荐"
  echo "  2) 2.7.1.post4    CANN 9.0.0"
  echo "  3) 2.7.1.post2    CANN 8.5.0"
  read -rp "输入 1/2/3（或直接填版本号）： " ans
  case "$ans" in
    1|"") TORCH_NPU_VER="2.7.1.post10" ;;
    2)    TORCH_NPU_VER="2.7.1.post4" ;;
    3)    TORCH_NPU_VER="2.7.1.post2" ;;
    *)    TORCH_NPU_VER="$ans" ;;
  esac
fi
info "torch       : $TORCH_VER"
info "torch_npu   : $TORCH_NPU_VER"
need_root

# ---------------------------------------------------------------- 1. venv
step "1/7 创建虚拟环境"
if [[ -x "$VENV_DIR/bin/python" ]]; then
  info "已存在：$("$VENV_DIR/bin/python" -V 2>&1)（复用）"
else
  run mkdir -p "$(dirname "$VENV_DIR")"
  run "python${PY_VER}" -m venv "$VENV_DIR"
fi
PY="$VENV_DIR/bin/python"
run "$PY" -m pip install -q --upgrade pip wheel

# ---------------------------------------------------------------- 2. torch
step "2/7 安装 torch $TORCH_VER（CPU wheel）+ torch_npu $TORCH_NPU_VER"
if "$PY" -c "import torch, torch_npu" >/dev/null 2>&1; then
  info "已装：$("$PY" -c 'import torch,torch_npu;print(torch.__version__, torch_npu.__version__)')（跳过）"
else
  if compgen -G "$WHEEL_DIR/*.whl" >/dev/null; then
    info "离线安装（$WHEEL_DIR）"
    run "$PY" -m pip install --no-index --find-links "$WHEEL_DIR" \
        "torch==${TORCH_VER}" "torchvision" "torch_npu==${TORCH_NPU_VER}"
  else
    warn "无 wheelhouse，尝试联网（医院内网通常不可用，建议先准备离线包，见 README §4.3）"
    run "$PY" -m pip install "torch==${TORCH_VER}" "torchvision" \
        --index-url https://download.pytorch.org/whl/cpu
    run "$PY" -m pip install --no-deps "torch_npu==${TORCH_NPU_VER}"
  fi
fi

step "2b/7 验证 NPU 是否真的可用"
if [[ $DRY_RUN -eq 0 ]]; then
  "$PY" - <<'PYEOF' || warn "NPU 不可用：检查 /dev/davinci*、CANN set_env.sh、容器设备映射"
import sys
try:
    import torch, torch_npu
    ok = torch.npu.is_available()
    print(f"    torch={torch.__version__}  torch_npu={torch_npu.__version__}  npu={ok}")
    sys.exit(0 if ok else 1)
except Exception as exc:
    print(f"    导入失败：{type(exc).__name__}: {exc}")
    sys.exit(1)
PYEOF
fi

# ---------------------------------------------------------------- 3. deps
step "3/7 安装 kunai 依赖（requirements-npu.txt）"
if [[ $SKIP_DEPS -eq 1 ]]; then
  info "--skip-deps：跳过"
else
  REQ="$SELF_DIR/requirements-npu.txt"
  [[ -f "$REQ" ]] || die "缺少 $REQ"
  if compgen -G "$WHEEL_DIR/*.whl" >/dev/null; then
    run "$PY" -m pip install --no-index --find-links "$WHEEL_DIR" -r "$REQ"
  else
    run "$PY" -m pip install -r "$REQ"
  fi
fi

# ---------------------------------------------------------------- 4. shim
step "4/7 安装 NPU 适配垫片"
if [[ $NO_SHIM -eq 1 ]]; then
  info "--no-shim：跳过（kunai 里 torch.cuda.* 将回退 CPU，深度学习会跑在 CPU 上）"
else
  SP="$("$PY" -c 'import site;print(site.getsitepackages()[0])')"
  run cp "$SELF_DIR/npu_compat.py" "$SP/npu_compat.py"
  run bash -c "echo 'import npu_compat' > '$SP/npu_boot.pth'"
  info "已写入 $SP/npu_boot.pth（卸载：删除该文件即可）"
fi

# ---------------------------------------------------------------- 5. 自检
step "5/7 运行自检"
if [[ $DRY_RUN -eq 0 ]]; then
  KUNAI_HOME="$REPO_DIR" "$PY" "$SELF_DIR/verify_npu.py" --offline || warn "自检存在 FAIL，按 README §8 处理"
fi

# ---------------------------------------------------------------- 6. 命令
step "6/7 生成命令 kunai-run / kunai-web / kunai-check"
run mkdir -p "$BIN_DIR"
declare -A WRAPPERS=([kunai-run]="kunai-run.sh" [kunai-web]="kunai-web.sh" [kunai-check]="check.sh")
for name in "${!WRAPPERS[@]}"; do
  src="$SELF_DIR/scripts/${WRAPPERS[$name]}"
  [[ -f "$src" ]] || { warn "缺少 $src，跳过 $name"; continue; }
  run cp "$src" "$BIN_DIR/$name"
  run chmod +x "$BIN_DIR/$name"
  info "已安装 $BIN_DIR/$name"
done

# ---------------------------------------------------------------- 7. 环境变量
step "7/7 写入环境变量（/etc/profile.d/kunai.sh）"
PROFILE=/etc/profile.d/kunai.sh
if [[ -f "$PROFILE" ]]; then
  info "已存在，保留原内容（如需更新请手动合并）"
else
  run tee "$PROFILE" >/dev/null <<EOF
# kunai-npu 环境（由 install_npu.sh 生成）
export KUNAI_HOME=$REPO_DIR
export KUNAI_DATA_DIR=\${KUNAI_DATA_DIR:-/data/kunai}
export KUNAI_PYTHON_EXECUTABLE=$VENV_DIR/bin/python
export KUNAI_DEVICE=npu:0
export KUNAI_NPU_STRICT=1
export MPLBACKEND=Agg
export OMP_NUM_THREADS=\${OMP_NUM_THREADS:-8}
export LANG=C.UTF-8
export DISABLE_VIDEO=true
EOF
  info "已写 $PROFILE（新开会话生效，或 source 它）"
fi

echo
echo "${C_OK}安装完成${C_0}"
cat <<EOF

下一步：
  1) 新开一个终端，或：source $PROFILE
  2) 自检：kunai-check
  3) 起门户：kunai-web start   →  http://<服务器IP>:8000
  4) 医生跑方案：kunai-run sol14

别忘了（README §9）：设置 KUNAI_CLINICAL_API_KEY，并让信息科开 8000 端口。
EOF
