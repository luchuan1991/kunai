#!/usr/bin/env bash
# ============================================================================
# kunai · web 端镜像构建（在仓库根执行：bash release/web/build.sh）
#
# 为什么需要这个脚本：版本号只写在 webapp/pyproject.toml 一处，
# 镜像 tag、镜像 label、compose 的 image 名都由它派生。
# 手抄版本号的结果是「容器里跑的是哪版」说不清——这正是四端最容易漂的地方。
# ============================================================================
set -euo pipefail

cd "$(dirname "$0")/../.."
ROOT="$(pwd)"
VER="$(python3 release/common/version.py 2>/dev/null || python release/common/version.py)"

[ -n "$VER" ] || { echo "读不到版本号：webapp/pyproject.toml 的 project.version" >&2; exit 1; }

echo "== kunai web build =="
echo "version = $VER"
echo "tag     = kunai-web:$VER"

# 与三个桌面端同一条体检：缺路径 / 红线目录失效 / 版本漂移都在进 docker 之前拦住
python3 release/common/assets_manifest.py

docker build \
  -f release/web/Dockerfile \
  --build-arg KUNAI_VERSION="$VER" \
  -t "kunai-web:$VER" \
  -t "kunai-web:latest" \
  "$ROOT"

echo
echo "起服务：KUNAI_VERSION=$VER docker compose -f release/web/docker-compose.yml up -d"
echo "查版本：docker inspect --format '{{ index .Config.Labels \"org.opencontainers.image.version\" }}' kunai-web:$VER"
