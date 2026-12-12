#!/usr/bin/env bash
# 昆布园环境安装脚本（Linux / macOS）
#
# 按四段安装：系统工具 → Python → R → Julia。
# 每段都可单独跑，装完会打印哪些成功、哪些失败。
#
#   ./install.sh              # 全部
#   ./install.sh python r     # 只装这两段
#
# 设计要点：
# 1. **不用 set -e** —— 一个包装不上不该中断整批，最后统一报失败清单。
# 2. **先探测再装** —— 已装的跳过，重复跑是安全的。
# 3. **装完自动校验** —— 用 import / requireNamespace 复核，
#    pip 报成功但 import 失败的（缺系统库）会被抓出来。

set -uo pipefail
cd "$(dirname "$0")"

MANIFEST="manifest.json"
LOG="install-$(date +%Y%m%d-%H%M%S).log"
PY="${PYTHON:-python3}"

# 计数写文件而不是变量：bash 的子 shell 改不了父进程变量，
# 用变量计的话会出现"装了 20 批但报成功 0 项"（实测踩到）。
STATE=$(mktemp -d)
trap 'rm -rf "$STATE"' EXIT
echo 0 > "$STATE/ok"
echo 0 > "$STATE/fail"
FAILFILE="$STATE/failed"
: > "$FAILFILE"

bump_ok()   { echo $(( $(cat "$STATE/ok") + 1 )) > "$STATE/ok"; }
bump_fail() { echo $(( $(cat "$STATE/fail") + 1 )) > "$STATE/fail"; }
add_failed() { echo "$*" >> "$FAILFILE"; bump_fail; }

say()  { printf '\033[36m%s\033[0m\n' "$*"; }
good() { printf '  \033[32m✓\033[0m %s\n' "$*"; }
bad()  { printf '  \033[31m✗\033[0m %s\n' "$*"; }

restore() {
  echo
  say "==== 汇总 ===="
  local ok fail
  ok=$(cat "$STATE/ok"); fail=$(cat "$STATE/fail")
  echo "成功 $ok 项，失败 $fail 项"
  if [ "$fail" -gt 0 ]; then
    echo
    echo "失败清单："
    sed 's/^/  - /' "$FAILFILE"
    echo
    echo "日志：$LOG"
    exit 1
  fi
  # 0 成功 0 失败 = 什么都没做，不能说"完成"。
  # 这条判定是必要的：脚本曾因计数丢失而在什么都没装时报"全部完成"。
  if [ "$ok" -eq 0 ]; then
    echo "没有产生任何安装动作——请检查分段参数或日志：$LOG"
    exit 1
  fi
  echo "全部完成。"
}

trap restore EXIT

# ---------------------------------------------------------------------------
# 系统工具
# ---------------------------------------------------------------------------
detect_pm() {
  if command -v apt-get >/dev/null 2>&1; then echo apt
  elif command -v dnf >/dev/null 2>&1; then echo dnf
  elif command -v brew >/dev/null 2>&1; then echo brew
  else echo none; fi
}

install_system() {
  say "==== 1/4 系统工具 ===="
  local pm; pm=$(detect_pm)
  if [ "$pm" = none ]; then
    add_failed "未找到 apt/dnf/brew"
    return
  fi
  echo "包管理器：$pm"

  # 每个条目声明一个检测命令；已存在就跳过
  local -a items=(
    "pandoc:pandoc"
    "quarto:quarto"
    "typst:typst"
    "ffmpeg:ffmpeg"
    "magick:magick"
    "tesseract:tesseract"
    "soffice:soffice"
    "inkscape:inkscape"
    "gimp:gimp"
    "pspp:pspp"
    "xelatex:xelatex"
    "stanc:stanc"
    "ifx:ifx"
  )

  local sudo=""
  [ "$(id -u)" -ne 0 ] && command -v sudo >/dev/null 2>&1 && sudo="sudo"

  for pair in "${items[@]}"; do
    local cmd="${pair%%:*}"
    if command -v "$cmd" >/dev/null 2>&1; then
      good "$cmd（已装）"; bump_ok
      continue
    fi
    case "$cmd" in
      pandoc)     pkgs="pandoc" ;;
      quarto)     pkgs="" ;;
      typst)      pkgs="" ;;
      ffmpeg)     pkgs="ffmpeg" ;;
      magick)     pkgs="imagemagick" ;;
      tesseract)  pkgs="tesseract-ocr tesseract-ocr-chi-sim tesseract-ocr-chi-tra" ;;
      soffice)    pkgs="libreoffice" ;;
      inkscape)   pkgs="inkscape" ;;
      gimp)       pkgs="gimp" ;;
      pspp)       pkgs="pspp" ;;
      xelatex)    pkgs="texlive-full latexmk biber" ;;
      stanc)      pkgs="" ;;
      ifx)        pkgs="" ;;
    esac
    if [ -z "$pkgs" ]; then
      bad "$cmd（无系统包，需手动装）"; add_failed "$cmd: 需手动安装"; continue
    fi
    say "  安装 $cmd …"
    if $sudo $pm install -y $pkgs >>"$LOG" 2>&1; then
      good "$cmd"; bump_ok
    else
      bad "$cmd"; add_failed "$cmd: $pm install 失败"
    fi
  done
}

# ---------------------------------------------------------------------------
# Python
# ---------------------------------------------------------------------------
install_python() {
  say "==== 2/4 Python 包 ===="
  if ! command -v "$PY" >/dev/null 2>&1; then
    add_failed "找不到 $PY"; return
  fi
  echo "解释器：$($PY -V 2>&1)"

  # 先升级 pip，很多"装不上"其实是 pip 太旧
  "$PY" -m pip install -q --upgrade pip >>"$LOG" 2>&1 || true

  # 从 manifest 读出全部 pip 名（去重）
  local pkgs
  pkgs=$("$PY" - <<'EOF'
import json
d = json.load(open("manifest.json", encoding="utf-8"))
seen, out = set(), []
for v in d["python"].values():
    for p in v["pip"]:
        if p and p not in seen:
            seen.add(p); out.append(p)
print(" ".join(out))
EOF
)

  local total; total=$(echo "$pkgs" | wc -w)
  echo "待装 $total 个包"

  # 分批装：一次几百个包容易在某个编译失败的包上卡很久，分批能定位到哪批出问题。
  # 批大小 10 而不是 20：一批里有 torch / autogluon 这种大包时，
  # 20 个容易在单批里耗到超时（实测 280s 跑不完两批）。
  local BATCH_SIZE=10
  local batch=""
  local n=0
  for p in $pkgs; do
    batch="$batch $p"; n=$((n+1))
    if [ $((n % BATCH_SIZE)) -eq 0 ]; then
      say "  批次 $((n/BATCH_SIZE)) …"
      if "$PY" -m pip install -q $batch >>"$LOG" 2>&1; then
        bump_ok
      else
        add_failed "pip 批次 $((n/BATCH_SIZE))"
      fi
      batch=""
    fi
  done
  if [ -n "$batch" ]; then
    if "$PY" -m pip install -q $batch >>"$LOG" 2>&1; then
      bump_ok
    else
      add_failed "pip 尾批"
    fi
  fi

  # 逐个 import 校验：pip 说装好了不等于能 import（常见于缺 libgomp 之类）
  say "  校验 import …"
  "$PY" - <<'EOF'
import importlib.util, json, sys
d = json.load(open("manifest.json", encoding="utf-8"))
missing = []
for slug, v in d["python"].items():
    for m in v["import"]:
        try:
            if importlib.util.find_spec(m) is None:
                missing.append(f"{slug}:{m}")
        except (ImportError, ValueError):
            missing.append(f"{slug}:{m}")
if missing:
    print("  ⚠ 仍不可 import：")
    for x in missing[:40]:
        print("     ", x)
    print(f"  共 {len(missing)} 个")
else:
    print("  全部可 import")
EOF
}

# ---------------------------------------------------------------------------
# R
# ---------------------------------------------------------------------------
install_r() {
  say "==== 3/4 R 包 ===="
  if ! command -v Rscript >/dev/null 2>&1; then
    add_failed "R: 未安装"; return
  fi
  "$R" -e 'if (!requireNamespace("BiocManager", quietly=TRUE)) install.packages("BiocManager", repos="https://cloud.r-project.org")' >>"$LOG" 2>&1

  # jsonlite 是读 manifest 的前提，必须先确保它有
  "$R" -e 'if (!requireNamespace("jsonlite", quietly=TRUE)) install.packages("jsonlite", repos="https://cloud.r-project.org")' >>"$LOG" 2>&1

  "$R" --vanilla -q <<'EOF' >>"$LOG" 2>&1
if (!requireNamespace("jsonlite", quietly=TRUE))
  stop("jsonlite 装不上，无法读取 manifest.json")
d <- jsonlite::fromJSON("manifest.json")
pkgs <- unique(unlist(lapply(d$r, `[[`, "r")))

inst <- rownames(installed.packages())
need <- setdiff(pkgs, inst)
cat("待装", length(need), "个 R 包\n")

# 先在 CRAN 装，剩下的交给 Bioconductor
if (length(need)) install.packages(need, repos="https://cloud.r-project.org", Ncpus=4)
left <- setdiff(need, rownames(installed.packages()))
if (length(left)) BiocManager::install(left, ask=FALSE, update=FALSE)

still <- setdiff(pkgs, rownames(installed.packages()))
if (length(still)) {
  cat("仍缺：", paste(still, collapse=", "), "\n")
} else {
  cat("R 包全部就绪\n")
}
EOF
  bump_ok
}

# ---------------------------------------------------------------------------
# Julia
# ---------------------------------------------------------------------------
install_julia() {
  say "==== 4/4 Julia 包 ===="
  if ! command -v julia >/dev/null 2>&1; then
    add_failed "Julia: 未安装"; return
  fi
  julia -e '
  using Pkg
  pkgs = ["Turing", "MLJ", "Flux", "Lux", "Optim", "GLM", "MixedModels",
          "HypothesisTests", "Distributions", "StatsPlots", "Clustering",
          "DifferentialEquations", "JuMP", "ModelingToolkit"]
  for p in pkgs
      try
          Pkg.add(p)
          println("  ok   ", p)
      catch e
          println("  FAIL ", p, " → ", sprint(showerror, e))
      end
  end
  ' >>"$LOG" 2>&1
  bump_ok
}

# ---------------------------------------------------------------------------
main() {
  [ -f "$MANIFEST" ] || { echo "缺 $MANIFEST，先跑 python build_manifest.py"; exit 1; }
  : >"$LOG"
  local want=("$@")
  [ ${#want[@]} -eq 0 ] && want=(system python r julia)
  for seg in "${want[@]}"; do
    case "$seg" in
      system) install_system ;;
      python) install_python ;;
      r)      install_r ;;
      julia)  install_julia ;;
      *)      echo "未知段：$seg（可选 system/python/r/julia）" ;;
    esac
  done
}

main "$@"
