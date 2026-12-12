#!/usr/bin/env bash
# ============================================================================
# kunai · macOS 构建脚本（骨架）
#
#   用法：bash release/mac/build.sh            # 完整：编译 → 打壳 → 签名 → dmg
#         SKIP_SHELL=1 bash release/mac/build.sh   # 只编译，不打壳
#
#   环境变量（签名相关，缺省则跳过签名并告警）：
#     APPLE_SIGN_ID       "Developer ID Application: 名字 (TEAMID)"
#     APPLE_ID            公证用 Apple ID
#     TEAM_ID             开发者团队 ID
#     APP_SPECIFIC_PASSWORD   app-specific password
#     KUNAI_RELEASE_KEY   完整性清单 HMAC 密钥
#
#   未在真机端到端验证。先读 release/mac/README.md。
# ============================================================================
set -euo pipefail

cd "$(dirname "$0")/../.."
ROOT="$(pwd)"
OUT="build"
APP="dist/kunai.app"

echo "== kunai mac build @ $ROOT =="
VER="$(python3 release/common/version.py)"
echo "version = $VER"

# ---- 1) 体检 ----
python3 release/common/assets_manifest.py   # 资源清单校验（缺路径/红线/版本漂移）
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
  echo "Tauri 壳工程尚未创建（frontend/tauri/ 不存在），见 release/mac/README.md" >&2
  exit 0
fi

# ---- 6) 签名（缺证书则告警不中断，便于本机调试） ----
if [[ -n "${APPLE_SIGN_ID:-}" ]]; then
  codesign --deep --force --options runtime \
    --entitlements release/mac/entitlements.plist \
    --sign "$APPLE_SIGN_ID" "$APP"
  echo "signed ok"
else
  echo "WARN: 未设 APPLE_SIGN_ID，跳过签名（用户打开会被 Gatekeeper 拦）" >&2
fi

# ---- 7) dmg + 公证 + 装订 ----
hdiutil create -volname kunai -srcfolder "$APP" -ov -format UDZO "dist/kunai-${VER}.dmg"
if [[ -n "${APPLE_ID:-}" && -n "${TEAM_ID:-}" && -n "${APP_SPECIFIC_PASSWORD:-}" ]]; then
  xcrun notarytool submit "dist/kunai-${VER}.dmg" \
    --apple-id "$APPLE_ID" --team-id "$TEAM_ID" \
    --password "$APP_SPECIFIC_PASSWORD" --wait
  xcrun stapler staple "dist/kunai-${VER}.dmg"
  echo "notarized + stapled"
else
  echo "WARN: 缺公证凭据，跳过 notarytool（仅本机自用可接受）" >&2
fi

echo "== done: dist/kunai-${VER}.dmg =="
