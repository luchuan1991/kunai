#!/usr/bin/env bash
# =====================================================================
# 平台大模型：交互式填入某家的 API Key（Key 只在本机输入，不进命令行、不落日志）
#
# 用法（在服务器终端里跑，二选一）：
#   sudo -u kunai /opt/kunai/deploy/set_llm_key.sh deepseek
#   sudo bash /opt/kunai/deploy/set_llm_key.sh codex --model gpt-6.1-sol
#
# 可选：--base-url / --model 覆盖预设；--no-activate 只保存不切换
# =====================================================================
set -uo pipefail

PID="${1:-}"; shift || true
BASE=""; MODEL=""; ACTIVATE=1; KEY_FILE=""
while [ $# -gt 0 ]; do
  case "$1" in
    --base-url) BASE="$2"; shift 2 ;;
    --model)    MODEL="$2"; shift 2 ;;
    --key-file) KEY_FILE="$2"; shift 2 ;;
    --no-activate) ACTIVATE=0; shift ;;
    *) echo "未知参数：$1"; exit 2 ;;
  esac
done
[ -n "$PID" ] || { echo "用法：set_llm_key.sh <provider-id> [--model xx] [--base-url xx]"; exit 2; }

APP=/opt/kunai
PY="$APP/.venv/bin/python"
ENV_FILE="$APP/.env.prod"
[ -x "$PY" ] || { echo "找不到 $PY"; exit 1; }

# 必须和 systemd 用同一份环境：KUNAI_VAR_DIR / KUNAI_LLM_MASTER_FILE 都在里面。
# 不载入的话，配置会写到默认的 webapp/var，用另一把主密钥加密，服务读不到。
if [ -r "$ENV_FILE" ]; then
  set -a
  # shellcheck disable=SC1090
  . "$ENV_FILE"
  set +a
else
  echo "读不到 $ENV_FILE，拒绝继续：会和服务的密钥路径不一致"; exit 1
fi
echo "VAR_DIR=${KUNAI_VAR_DIR:-未设置}　MASTER_FILE=${KUNAI_LLM_MASTER_FILE:-未设置}"

echo "服务商：$PID"
case "$PID" in
  codex)     echo "  预设：https://api.kakouai.top/v1（首选模型 gpt-6.1-sol）" ;;
  deepseek)  echo "  预设：https://api.deepseek.com/v1（模型 deepseek-flash / deepseek-v4-pro）" ;;
  dashscope) echo "  预设：https://dashscope.aliyuncs.com/compatible-mode/v1" ;;
  custom)    echo "  自定义：需要给 --base-url 和 --model" ;;
esac
if [ -n "$KEY_FILE" ]; then
  [ -r "$KEY_FILE" ] || { echo "读不到 --key-file：$KEY_FILE"; exit 1; }
  KEY=$(tr -d '\r\n' < "$KEY_FILE")
  # 读完立即销毁临时文件（有 shred 用 shred，没有就覆盖后删）
  if command -v shred >/dev/null; then shred -u "$KEY_FILE" 2>/dev/null || rm -f "$KEY_FILE"
  else rm -f "$KEY_FILE"; fi
  echo "已从 $KEY_FILE 读取并销毁（长度 ${#KEY}）"
else
  printf '粘贴 API Key（输入不回显，回车确认）：'
  IFS= read -rs KEY
  echo
fi
[ -n "${KEY:-}" ] || { echo "Key 为空，取消"; exit 1; }

# Key 走 stdin 给 Python（程序从临时文件读，不占 stdin，也不进 argv、不写日志）
TMPPY=$(mktemp /tmp/kunai-llm-save.XXXXXX.py)
trap 'rm -f "$TMPPY"' EXIT
cat > "$TMPPY" <<'PYEOF'
import os, sys, json
sys.path.insert(0, "/opt/kunai/webapp")
key = sys.stdin.read().strip()
pid = os.environ["PID"]
base = os.environ.get("BASE") or ""
model = os.environ.get("MODEL") or ""
activate = os.environ.get("ACTIVATE") == "1"

from app import llm_config, llm_providers

preset = llm_providers.get(pid) or {}
base = base or preset.get("base_url", "")
model = model or (preset.get("models") or [""])[0]
if not base:
    print("缺少 base_url，请用 --base-url 指定")
    sys.exit(2)
if not key:
    print("没有读到 Key（stdin 为空）")
    sys.exit(2)

try:
    state = llm_config.save_profile(pid, {"base_url": base, "model": model, "api_key": key},
                                    activate=activate)
except Exception as exc:
    print("保存失败：", type(exc).__name__, str(exc)[:120])
    sys.exit(3)

print("已保存：provider=%s model=%s base=%s has_key=%s" % (
    state.get("provider"), state.get("model"), state.get("base_url"), state.get("has_key")))
print("已保存列表：", ",".join(state.get("saved") or []) or "(空)")
if not state.get("has_key"):
    print("注意：密钥没写进去，后面测试会跳过")
    sys.exit(4)

# 真实调用一次，确认 Key 可用（失败不影响已保存的配置）
cfg = llm_config.credentials(pid)
if cfg.get("api_key") in ("", "EMPTY"):
    print("测试：跳过（未取到密钥）")
    sys.exit(0)
import urllib.request, urllib.error
url = cfg["base_url"].rstrip("/") + "/chat/completions"
body = json.dumps({"model": model or "gpt-6.1-sol",
                   "messages": [{"role": "user", "content": "ping"}],
                   "max_tokens": 8}).encode()
req = urllib.request.Request(url, data=body, method="POST",
                             headers={"Content-Type": "application/json",
                                      "Authorization": "Bearer " + cfg["api_key"]})
try:
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.loads(r.read().decode("utf-8", "replace"))
    content = (data.get("choices") or [{}])[0].get("message", {}).get("content", "")
    print("测试：HTTP %s，返回 %r" % (r.status, content[:40]))
except urllib.error.HTTPError as e:
    detail = e.read().decode("utf-8", "replace")[:160]
    print("测试：HTTP %s %s" % (e.code, detail))
    print("     401/403 多为 Key 不对；404 多为 base_url 或模型名不对")
except Exception as e:
    print("测试：网络异常", type(e).__name__, str(e)[:100])
PYEOF

printf '%s' "$KEY" | PID="$PID" BASE="$BASE" MODEL="$MODEL" ACTIVATE="$ACTIVATE" \
  HOME=/data/kunai/home MPLCONFIGDIR=/data/kunai/home/.cache/matplotlib \
  "$PY" "$TMPPY"
