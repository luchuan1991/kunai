#!/usr/bin/env bash
# kunai 健康探针（systemd timer 每 2 分钟跑一次）
# 进程活着但 HTTP 不响应（死锁/卡死）时，systemd 的 Restart=on-failure 不会触发，
# 所以需要外部探针：连续 3 次失败才重启，避免瞬时抖动误杀。
set -uo pipefail
URL="http://127.0.0.1:8000/api/health"
STATE="/var/tmp/kunai-health-fails"

code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 "$URL" || echo 000)
if [ "$code" = "200" ]; then
  echo 0 > "$STATE"
  exit 0
fi

fails=$(( $(cat "$STATE" 2>/dev/null || echo 0) + 1 ))
echo "$fails" > "$STATE"
echo "health=$code fails=$fails" >&2

if [ "$fails" -ge 3 ]; then
  echo "连续 3 次探针失败，重启 kunai" >&2
  systemctl restart kunai
  echo 0 > "$STATE"
fi
