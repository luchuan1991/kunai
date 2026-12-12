#!/usr/bin/env bash
# ============================================================================
# kunai · Linux 桌面构建脚本（骨架）
#
#   用法：bash release/linux/build.sh
#         SKIP_SHELL=1 bash release/linux/build.sh   # 只编译算法层与服务入口
#
#   兼容性铁律：在**最老的**目标发行版上构建（glibc 决定 AppImage 兼容下限）。
#   未在真机端到端验证。先读 release/linux/README.md。
# ============================================================================
set -euo pipefail

cd "$(dirname "$0")/../.."
ROOT="$(pwd)"
OUT="build"

echo "== kunai linux build @ $ROOT =="
VER="$(python3 release/common/version.py)"
echo "version = $VER"

# ---- 1) 体检 ----
python3 release/common/assets_manifest.py   # 资源清单：缺路径/红线失效/版本漂移都在这拦
python3 -m medprotect.build plan
python3 -m medprotect.build audit "$OUT"

# ---- 2) 编译算法层 ----
python3 -m medprotect.build nuitka packages/medstat --module --out "$OUT/protected"
python3 -m medprotect.build nuitka packages/medml   --module --out "$OUT/protected"

# ---- 3) 编译服务入口（standalone，禁 onefile） ----
mkdir -p "$OUT/server"
python3 -m nuitka --standalone --assume-yes-for-downloads \
  --enable-plugin=anti-bloat \
  --include-package=app \
  --include-data-dir=webapp/static=static \
  --include-data-dir=webapp/content=content \
  --output-dir="$OUT/server" \
  webapp/run.py

# ---- 4) 完整性清单 ----
if [[ -n "${KUNAI_RELEASE_KEY:-}" ]]; then
  python3 -m medprotect.build integrity "$OUT/protected" --key "$KUNAI_RELEASE_KEY"
else
  echo "WARN: 未设 KUNAI_RELEASE_KEY，跳过完整性清单（正式发布不可跳过）" >&2
fi

# ---- 5) 打壳 ----
if [[ "${SKIP_SHELL:-0}" == "1" ]]; then
  echo "SKIP_SHELL=1，跳过壳工程" >&2
  exit 0
fi
if [[ ! -d "frontend/tauri" ]]; then
  echo "Tauri 壳工程尚未创建（frontend/tauri/ 不存在），见 release/linux/README.md" >&2
  exit 0
fi

# 壳工程存在时的打包路径（需装 appimagetool 与 cargo-tauri）
# cargo tauri build --bundles appimage,deb
echo "== done =="
