#!/usr/bin/env bash
# kunai-web —— 门户启停（优先走 systemd，未装服务时前台/后台兜底）
#
#   kunai-web start | stop | status | restart | log
#
# 生产环境建议用 systemd（README §4.8），本脚本只是给医生/临时排障用。
set -euo pipefail

KUNAI_HOME="${KUNAI_HOME:-/opt/kunai}"
PY="${KUNAI_PYTHON_EXECUTABLE:-/opt/kunai-envs/train/bin/python}"
APP_DIR="$KUNAI_HOME/webapp"
PID_FILE="${KUNAI_RUN_DIR:-/run}/kunai-web.pid"
LOG_FILE="${KUNAI_LOG_DIR:-/var/log/kunai}/web.log"
UNIT="kunai-web.service"

C_OK=$'\033[32m'; C_ERR=$'\033[31m'; C_0=$'\033[0m'
die() { echo "${C_ERR}[错误]${C_0} $*" >&2; exit 1; }
has_systemd() { command -v systemctl >/dev/null 2>&1 && systemctl list-unit-files 2>/dev/null | grep -q "^$UNIT"; }
port_of() { [[ -f "$APP_DIR/config.yaml" ]] && grep -E '^\s*port:' "$APP_DIR/config.yaml" | head -1 | tr -dc '0-9' || echo 8000; }
host_of() { [[ -f "$APP_DIR/config.yaml" ]] && grep -E '^\s*host:' "$APP_DIR/config.yaml" | head -1 | awk '{print $2}' | tr -d '"' || echo 127.0.0.1; }

start() {
  [[ -d "$APP_DIR" ]] || die "找不到 $APP_DIR"
  [[ -n "${KUNAI_CLINICAL_API_KEY:-}" ]] || echo "警告：未设置 KUNAI_CLINICAL_API_KEY，临床接口会返回 503（见 README §4.8）"
  if has_systemd; then
    sudo systemctl start "$UNIT" && echo "${C_OK}已通过 systemd 启动${C_0}  $(status_line)"
    return
  fi
  mkdir -p "$(dirname "$PID_FILE")" "$(dirname "$LOG_FILE")" 2>/dev/null || true
  cd "$APP_DIR"
  setsid "$PY" run.py >>"$LOG_FILE" 2>&1 &
  echo $! > "$PID_FILE"
  sleep 2
  echo "${C_OK}已启动${C_0}  $(status_line)  日志：$LOG_FILE"
}

stop() {
  if has_systemd; then sudo systemctl stop "$UNIT"; echo "已停止（systemd）"; return; fi
  [[ -f "$PID_FILE" ]] || { echo "没有 pid 文件，可能未启动"; return; }
  kill "$(cat "$PID_FILE")" 2>/dev/null || true
  rm -f "$PID_FILE"
  echo "已停止"
}

status_line() {
  local h p; h="$(host_of)"; p="$(port_of)"
  [[ "$h" == "0.0.0.0" ]] && h="$(hostname -I 2>/dev/null | awk '{print $1}')"
  echo "http://${h}:${p}"
}

status() {
  if has_systemd; then
    systemctl is-active "$UNIT" >/dev/null 2>&1 && echo "运行中  $(status_line)" || echo "未运行"
    return
  fi
  if [[ -f "$PID_FILE" ]] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
    echo "运行中  $(status_line)  pid=$(cat "$PID_FILE")"
  else
    echo "未运行"
  fi
}

case "${1:-status}" in
  start)   start ;;
  stop)    stop ;;
  restart) stop || true; sleep 1; start ;;
  status)  status ;;
  log)     tail -n "${2:-80}" "$LOG_FILE" 2>/dev/null || echo "无日志：$LOG_FILE" ;;
  *)       sed -n '2,10p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//' ;;
esac
