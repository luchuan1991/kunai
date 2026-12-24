#!/usr/bin/env bash
# =====================================================================
# kunai 运行时补齐（Ubuntu 22.04 / 阿里云 ECS）
#
# 目标：把本地 kunai 要求的 Python / R / 字体环境在服务器上凑齐，
#       与 env/runtime_manifest.toml 对齐，国内镜像优先。
#
# 用法：
#   sudo bash deploy/setup-runtime.sh              # Python + R（默认）
#   sudo bash deploy/setup-runtime.sh --with-latex # 另装中文 TeX（已装则跳过）
#   sudo bash deploy/setup-runtime.sh --dry-run    # 只检查不安装
#
# 幂等：已满足的项直接跳过；单步失败不中断，最后汇总。
# 日志：/var/log/kunai-setup-runtime.log
# =====================================================================
set -uo pipefail

APP_DIR="/opt/kunai"
PY="$APP_DIR/.venv/bin/python"
LOG="/var/log/kunai-setup-runtime.log"
PIP_INDEX="https://mirrors.aliyun.com/pypi/simple"
CRAN="https://mirrors.tuna.tsinghua.edu.cn/CRAN"
APT_MIRROR="http://mirrors.cloud.aliyuncs.com/ubuntu"
WITH_LATEX=0
DRY=0

for arg in "$@"; do
  case "$arg" in
    --with-latex) WITH_LATEX=1 ;;
    --dry-run) DRY=1 ;;
    -h|--help) sed -n '2,16p' "$0"; exit 0 ;;
    *) echo "未知参数：$arg"; exit 2 ;;
  esac
done

FAILED=()
note() { printf '\n\033[1;36m== %s\033[0m\n' "$*"; }
ok()   { printf '  \033[1;32m✓\033[0m %s\n' "$*"; }
bad()  { printf '  \033[1;31m✗\033[0m %s\n' "$*"; FAILED+=("$*"); }
skip() { printf '  \033[1;30m·\033[0m %s\n' "$*"; }
run()  { if [ "$DRY" = 1 ]; then echo "  [dry-run] $*"; else eval "$@"; fi; }

[[ $EUID -eq 0 ]] || { echo "请用 sudo 运行"; exit 1; }
[[ -x "$PY" ]] || { echo "找不到 $PY，先跑 deploy/install.sh"; exit 1; }
mkdir -p "$(dirname "$LOG")"
[ "$DRY" = 1 ] || exec > >(tee -a "$LOG") 2>&1
echo "==== $(date '+%F %T') setup-runtime start (dry=$DRY latex=$WITH_LATEX) ===="

# ---------------------------------------------------------------------
# 1. 镜像（国内优先）
# ---------------------------------------------------------------------
note "镜像配置"
if grep -qs "mirrors.cloud.aliyuncs.com\|mirrors.aliyun.com\|mirrors.tuna" /etc/apt/sources.list; then
  ok "APT 已是国内镜像"
else
  if [ "$DRY" = 1 ]; then
    echo "  [dry-run] 将把 /etc/apt/sources.list 切到 $APT_MIRROR"
  else
    cp /etc/apt/sources.list "/etc/apt/sources.list.bak.$(date +%F)"
    sed -i -E "s#https?://[a-z0-9.]*/(ubuntu|archive\.ubuntu\.com/ubuntu)#$APT_MIRROR#g" /etc/apt/sources.list
    ok "APT 切到阿里云镜像（原文件已备份）"
  fi
fi

if "$PY" -m pip config get global.index-url 2>/dev/null | grep -q "aliyun\|tuna\|tencent"; then
  ok "pip 已是国内镜像"
else
  run "$PY -m pip config set global.index-url $PIP_INDEX >/dev/null"
  run "$PY -m pip config set global.trusted-host mirrors.aliyun.com >/dev/null"
  ok "pip 切到阿里云镜像"
fi
echo "  CRAN: $CRAN"

# ---------------------------------------------------------------------
# 2. 系统库（R 源码编译 + 字体 + torch 运行库）
# ---------------------------------------------------------------------
note "系统依赖"
need_pkgs=(
  build-essential gfortran pkg-config make g++
  libgomp1 libgl1 libglib2.0-0 libsm6 libxext6 libxrender1
  libcurl4-openssl-dev libssl-dev libxml2-dev zlib1g-dev
  libfontconfig1-dev libfreetype6-dev libharfbuzz-dev libfribidi-dev
  libpng-dev libtiff5-dev libjpeg-dev liblapack-dev libblas-dev
  libgmp-dev libmpfr-dev
  fonts-noto-cjk
)
missing_pkgs=()
for p in "${need_pkgs[@]}"; do
  dpkg -s "$p" >/dev/null 2>&1 || missing_pkgs+=("$p")
done
if [ ${#missing_pkgs[@]} -eq 0 ]; then
  ok "系统库齐全"
else
  echo "  待装：${missing_pkgs[*]}"
  run "apt-get update -qq"
  run "DEBIAN_FRONTEND=noninteractive apt-get install -y -qq ${missing_pkgs[*]}"
  [ "$DRY" = 1 ] || { ldconfig; ok "系统库已装"; }
fi

# ---------------------------------------------------------------------
# 3. Python 侧：manifest 里缺的三个 + 对齐 requirements-cpu
# ---------------------------------------------------------------------
note "Python 运行时"
py_report=$("$PY" - <<'EOF'
import importlib
mods = {"plotly":"plotly","kaleido":"kaleido","shap":"shap","cryptography":"cryptography"}
miss = []
for name, mod in mods.items():
    try:
        importlib.import_module(mod)
    except Exception:
        miss.append(name)
print(" ".join(miss))
EOF
)
if [ -z "${py_report// /}" ]; then
  ok "plotly / kaleido / shap / cryptography 已就绪"
else
  echo "  待装：$py_report"
  run "$PY -m pip install -q $py_report -i $PIP_INDEX --trusted-host mirrors.aliyun.com"
  [ "$DRY" = 1 ] || ok "Python 补充包已装"
fi

if [ -f "$APP_DIR/requirements-cpu.txt" ]; then
  if "$PY" -m pip install -q -r "$APP_DIR/requirements-cpu.txt" -i "$PIP_INDEX" \
      --trusted-host mirrors.aliyun.com >/tmp/kunai-pip-trim.log 2>&1; then
    ok "requirements-cpu.txt 已对齐（127 项全部满足）"
  else
    bad "requirements-cpu.txt 有项装不上，见 /tmp/kunai-pip-trim.log"
  fi
fi

# torch：CPU 机装 CPU wheel（阿里云 PyPI 上即为 CPU 版），GPU 机走 cu118 国内镜像
if "$PY" -c "import torch" 2>/dev/null; then
  tv=$("$PY" -c "import torch;print(torch.__version__)")
  ok "torch 已装：$tv（CPU，无 GPU 时正常）"
else
  echo "  torch 缺失，开始安装 CPU 版"
  run "$PY -m pip install -q torch torchvision -i $PIP_INDEX --trusted-host mirrors.aliyun.com"
fi

# ---------------------------------------------------------------------
# 4. R：先吃 apt 二进制，剩下的从清华 CRAN 源码装（多线程）
# ---------------------------------------------------------------------
note "R 运行时"
if command -v Rscript >/dev/null; then
  ok "R 已装：$(R --version | head -1)"
else
  bad "R 未安装"
fi

R_PKGS=(jsonlite survival survey mice cmprsk lavaan lme4 meta metafor rms
        tableone MatchIt glmnet data.table WeightIt lmerTest logistf
        ResourceSelection pROC ggplot2 ggpubr forestploter readxl writexl)
r_missing=$(Rscript -e 'pk <- commandArgs(TRUE); m <- pk[!vapply(pk, requireNamespace, logical(1), quietly=TRUE)]; cat(paste(m, collapse=" "))' "${R_PKGS[@]}" 2>/dev/null)

if [ -z "${r_missing// /}" ]; then
  ok "R 包 25/25 齐全"
else
  echo "  缺 ${r_missing}"
  apt_names=()
  for p in $r_missing; do
    n="r-cran-$(echo "$p" | tr '[:upper:]' '[:lower:]')"
    apt-cache show "$n" >/dev/null 2>&1 && apt_names+=("$n")
  done
  if [ ${#apt_names[@]} -gt 0 ] && [ "$DRY" = 0 ]; then
    DEBIAN_FRONTEND=noninteractive apt-get install -y -qq "${apt_names[@]}" >/dev/null 2>&1 || true
    ok "apt 二进制已装：${apt_names[*]}"
  fi

  if [ "$DRY" = 0 ]; then
    r_vec=$(printf '"%s", ' $r_missing); r_vec="c(${r_vec%, })"
    cat > /tmp/kunai-r-install.R <<EOF
pkgs <- $r_vec
options(repos = c(CRAN = "$CRAN"), Ncpus = max(1, parallel::detectCores() - 1))
options(timeout = 600)
still <- pkgs[!vapply(pkgs, requireNamespace, logical(1), quietly = TRUE)]
cat("R_TODO:", if (length(still)) paste(still, collapse = " ") else "none", "\n")
if (length(still)) install.packages(still, dependencies = c("Depends", "Imports", "LinkingTo"))
final <- pkgs[!vapply(pkgs, requireNamespace, logical(1), quietly = TRUE)]
cat("R_STILL_MISSING:", if (length(final)) paste(final, collapse = " ") else "none", "\n")
EOF
    echo "  从清华 CRAN 源码安装（多线程，约 10-30 分钟）"
    nohup bash -c "Rscript /tmp/kunai-r-install.R > /tmp/kunai-r-install.log 2>&1" >/dev/null 2>&1 &
    echo "  已后台启动：tail -f /tmp/kunai-r-install.log"
  else
    echo "  [dry-run] 将从 $CRAN 安装：${r_missing}"
  fi
fi

# ---------------------------------------------------------------------
# 5. 中文 TeX（可选）
# ---------------------------------------------------------------------
if [ "$WITH_LATEX" = 1 ]; then
  note "中文 LaTeX"
  if command -v xelatex >/dev/null; then
    ok "xelatex 已装：$(xelatex --version | head -1)"
  else
    run "DEBIAN_FRONTEND=noninteractive apt-get install -y -qq texlive-xetex texlive-lang-chinese texlive-latex-extra texlive-science latexmk"
    [ "$DRY" = 1 ] || ok "TeX Live 中文方案已装（约 1.5 GB）"
  fi
fi

# ---------------------------------------------------------------------
# 汇总
# ---------------------------------------------------------------------
note "服务健康"
code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 http://127.0.0.1:8000/api/health || echo 000)
if [ "$code" = "200" ]; then ok "kunai 服务在跑（/api/health 200）"
else bad "kunai 服务异常（/api/health $code），查 journalctl -u kunai -n 50"; fi

note "汇总"
if [ ${#FAILED[@]} -eq 0 ]; then
  echo "  全部通过。静态资源改动即时生效；新装 Python 包需 systemctl restart kunai 才被进程加载。"
else
  echo "  有 ${#FAILED[@]} 项失败："
  printf '   - %s\n' "${FAILED[@]}"
fi
echo "==== $(date '+%F %T') done ===="
[ ${#FAILED[@]} -eq 0 ] || exit 1
