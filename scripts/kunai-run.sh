#!/usr/bin/env bash
# kunai-run —— 临床医生用的统一运行入口（不用记 python 命令）
#
#   kunai-run sol14                    跑方案（data → train → eval）
#   kunai-run sol12 train              只跑某一阶段
#   kunai-run medstat 10_survival_analysis
#   kunai-run llm-demo                 大模型 RAG 连通性演示
#   kunai-run kg-demo                  知识图谱最小演示
#   kunai-run agent "帮我设计一个预后研究方案"
#   kunai-run list                     列出可用方案与统计模块
#
# 约定：所有输出落到 $KUNAI_DATA_DIR/_outputs/<名称>-<时间戳>/ 下的日志，
#       终端只显示最后 40 行，避免刷屏。
set -euo pipefail

KUNAI_HOME="${KUNAI_HOME:-/opt/kunai}"
PY="${KUNAI_PYTHON_EXECUTABLE:-/opt/kunai-envs/train/bin/python}"
DATA_DIR="${KUNAI_DATA_DIR:-/data/kunai}"
LOG_DIR="${KUNAI_LOG_DIR:-/var/log/kunai}"
STAMP="$(date +%Y%m%d-%H%M%S)"

C_OK=$'\033[32m'; C_ERR=$'\033[31m'; C_DIM=$'\033[2m'; C_0=$'\033[0m'

die() { echo "${C_ERR}[错误]${C_0} $*" >&2; exit 1; }
note() { echo "${C_DIM}$*${C_0}"; }

[[ -x "$PY" ]] || die "找不到解释器 $PY（先跑 install_npu.sh，或设 KUNAI_PYTHON_EXECUTABLE）"
[[ -d "$KUNAI_HOME/packages" ]] || die "KUNAI_HOME=$KUNAI_HOME 下没有 packages/"

mkdir -p "$LOG_DIR" 2>/dev/null || LOG_DIR="$HOME/.kunai-logs"
mkdir -p "$LOG_DIR"

export MPLBACKEND="${MPLBACKEND:-Agg}"
export LANG="${LANG:-C.UTF-8}"
export DISABLE_VIDEO="${DISABLE_VIDEO:-true}"

run_logged() {  # run_logged <日志名> <命令...>
  local name="$1"; shift
  local log="$LOG_DIR/${name}-${STAMP}.log"
  echo "${C_DIM}日志：$log${C_0}"
  set +e
  "$@" 2>&1 | tee "$log" | tail -n 40
  local rc=${PIPESTATUS[0]}
  set -e
  if [[ $rc -ne 0 ]]; then
    echo "${C_ERR}失败（退出码 $rc）${C_0}  完整日志：$log"
    echo "常见原因：数据路径不对 / 缺列 / 显存不足。先看日志最后 20 行。"
    return $rc
  fi
  echo "${C_OK}完成${C_0}  完整日志：$log"
}

cmd="${1:-help}"; shift || true

case "$cmd" in
  list)
    echo "可用方案（solutions/）："
    ls -d "$KUNAI_HOME"/solutions/sol* 2>/dev/null | xargs -n1 basename | sed 's/^/  /'
    echo
    echo "可用统计模块（medstat/）："
    ls -d "$KUNAI_HOME"/packages/medstat/[0-9][0-9]_* 2>/dev/null | xargs -n1 basename | sed 's/^/  /'
    ;;

  sol*)
    mode="${1:-all}"
    dir="$(ls -d "$KUNAI_HOME"/solutions/"$cmd".* 2>/dev/null | head -1 || true)"
    [[ -n "$dir" ]] || die "找不到方案 $cmd，先跑 kunai-run list 看编号"
    cd "$dir"
    note "方案目录：$dir"
    if [[ -f main.py ]]; then
      if [[ "$mode" == "all" ]]; then
        for m in data train eval; do
          echo "── 阶段：$m ──"
          run_logged "$cmd-$m" "$PY" main.py --mode "$m"
        done
      else
        run_logged "$cmd-$mode" "$PY" main.py --mode "$mode"
      fi
    else
      # step 型方案（sol36~sol39）：按文件名排序顺序执行 Step*.py
      mapfile -t steps < <(ls Step*.py 2>/dev/null | sort -V)
      [[ ${#steps[@]} -gt 0 ]] || die "$cmd 既没有 main.py 也没有 Step*.py"
      for s in "${steps[@]}"; do
        echo "── 步骤：$s ──"
        run_logged "$cmd-${s%% *}" "$PY" "$s"
      done
    fi
    ;;

  medstat)
    mod="${1:-}"
    [[ -n "$mod" ]] || die "用法：kunai-run medstat <模块名>，例如 10_survival_analysis"
    dir="$KUNAI_HOME/packages/medstat/$mod"
    [[ -d "$dir" ]] || die "找不到模块 $mod（先跑 kunai-run list）"
    cd "$dir"
    export PYTHONPATH="$dir/src:$KUNAI_HOME/packages/medstat:$KUNAI_HOME/packages/medml:${PYTHONPATH:-}"
    case "$mod" in
      18_*)
        # 样本量计算是"单文件工具"，没有 run_analysis.py
        run_logged "medstat-$mod" "$PY" enhanced_sample_size_calculator.py
        ;;
      *)
        [[ -f run_analysis.py ]] || die "$mod 缺少 run_analysis.py（可查看 $dir 下的其他入口）"
        run_logged "medstat-$mod" "$PY" run_analysis.py
        ;;
    esac
    ;;

  llm-demo)
    export PYTHONPATH="$KUNAI_HOME/packages/medllm:$KUNAI_HOME/packages/medml:${PYTHONPATH:-}"
    note "需要先起 vLLM-Ascend 服务并设置 KUNAI_LLM_BASE_URL（README §4.9）"
    run_logged "llm-demo" "$PY" -m medllm.demo
    ;;

  kg-demo)
    export PYTHONPATH="$KUNAI_HOME/packages/medkg:${PYTHONPATH:-}"
    run_logged "kg-demo" "$PY" -m medkg.demo
    ;;

  kg-graphrag)
    export PYTHONPATH="$KUNAI_HOME/packages/medkg:${PYTHONPATH:-}"
    run_logged "kg-graphrag" "$PY" -m medkg.graphrag
    ;;

  agent)
    q="${*:-}"
    [[ -n "$q" ]] || die '用法：kunai-run agent "你的问题"'
    export PYTHONPATH="$KUNAI_HOME/packages/medllm:${PYTHONPATH:-}"
    echo "提示：智能体需要大模型服务（KUNAI_LLM_BASE_URL）。"
    echo "      日常使用建议走门户 http://<服务器IP>:8000 → 研究顾问。"
    run_logged "agent" "$PY" - <<PYEOF
import os
from medllm import skill_loader
skills = skill_loader.list_skills() if hasattr(skill_loader, "list_skills") else []
print(f"已发现技能：{len(skills)}")
print("问题：$q")
print("请在门户中使用完整智能体；此处仅验证技能加载与大模型连通性。")
PYEOF
    ;;

  help|-h|--help|*)
    sed -n '2,20p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
    ;;
esac
