#!/usr/bin/env bash
# Kunai macOS 客户端构建：连接 Kunai 服务的轻客户端，不含后端，也不含任何模型 Key。
#
#   ARCH=arm64  bash release/mac/build-studio.sh    # Apple 芯片
#   ARCH=x86_64 bash release/mac/build-studio.sh    # Intel 芯片
#
# 可选签名与公证（缺省时用 ad-hoc 签名，用户首次需右键「打开」）：
#   APPLE_SIGN_ID          "Developer ID Application: 名字 (TEAMID)"
#   APPLE_ID / TEAM_ID / APP_SPECIFIC_PASSWORD   公证凭据
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
PYTHON="${PYTHON:-python3}"
ARCH="${ARCH:-$(uname -m)}"
MIN_OS="12.0"
case "$ARCH" in
  arm64)  LABEL="mac-arm64" ;;
  x86_64) LABEL="mac-x64" ;;
  *) echo "ARCH 只能是 arm64 或 x86_64，当前为 $ARCH" >&2; exit 2 ;;
esac

VER="$("$PYTHON" release/common/version.py)"
"$PYTHON" release/common/assets_manifest.py
OUT="${OUTPUT_DIR:-$ROOT/release/dist/$VER}"
mkdir -p "$OUT"
BUILD="$(mktemp -d "${TMPDIR:-/tmp}/kunai-studio-XXXXXX")"
trap 'rm -rf "$BUILD"' EXIT
APP="$BUILD/Kunai.app"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"

echo "== Kunai $VER · $LABEL =="
xcrun swiftc -O -parse-as-library \
  -target "$ARCH-apple-macos$MIN_OS" \
  -framework AppKit -framework WebKit -framework Network \
  -o "$APP/Contents/MacOS/Kunai" release/mac/Studio.swift

cat > "$APP/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>Kunai</string>
  <key>CFBundleDisplayName</key><string>Kunai 科研工作台</string>
  <key>CFBundleIdentifier</key><string>com.kunai.studio</string>
  <key>CFBundleExecutable</key><string>Kunai</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>$VER</string>
  <key>CFBundleVersion</key><string>$VER</string>
  <key>CFBundleDevelopmentRegion</key><string>zh_CN</string>
  <key>LSMinimumSystemVersion</key><string>$MIN_OS</string>
  <key>LSApplicationCategoryType</key><string>public.app-category.productivity</string>
  <key>NSHighResolutionCapable</key><true/>
  <key>NSSupportsAutomaticGraphicsSwitching</key><true/>
</dict>
</plist>
PLIST
cp LICENSE "$APP/Contents/Resources/LICENSE.txt"
plutil -lint "$APP/Contents/Info.plist"
lipo -info "$APP/Contents/MacOS/Kunai"

if [[ -n "${APPLE_SIGN_ID:-}" ]]; then
  codesign --force --options runtime --timestamp --sign "$APPLE_SIGN_ID" "$APP"
else
  echo "WARN: 未设 APPLE_SIGN_ID，使用 ad-hoc 签名，用户首次打开需右键选择「打开」" >&2
  codesign --force --sign - "$APP"
fi
codesign --verify --strict --verbose=2 "$APP"

# 发布审计：残留源码、凭据文件、sk- Key 与私钥都会让这一步失败。
"$PYTHON" packages/medprotect/build.py audit "$APP"

NAME="kunai-$VER-$LABEL"
ZIP="$OUT/$NAME.zip"
DMG="$OUT/$NAME.dmg"
rm -f "$ZIP" "$DMG"
ditto -c -k --sequesterRsrc --keepParent "$APP" "$ZIP"
STAGE="$BUILD/dmg"
mkdir -p "$STAGE"
ditto "$APP" "$STAGE/Kunai.app"
ln -s /Applications "$STAGE/Applications"
hdiutil create -volname "Kunai" -srcfolder "$STAGE" -ov -format UDZO "$DMG"
if [[ -n "${APPLE_SIGN_ID:-}" ]]; then
  codesign --force --timestamp --sign "$APPLE_SIGN_ID" "$DMG"
fi

if [[ -n "${APPLE_SIGN_ID:-}" && -n "${APPLE_ID:-}" && -n "${TEAM_ID:-}" && -n "${APP_SPECIFIC_PASSWORD:-}" ]]; then
  xcrun notarytool submit "$DMG" --apple-id "$APPLE_ID" --team-id "$TEAM_ID" \
    --password "$APP_SPECIFIC_PASSWORD" --wait
  xcrun stapler staple "$DMG"
  echo "公证完成：$DMG"
else
  echo "WARN: 缺少签名或公证凭据，跳过公证" >&2
fi

shasum -a 256 "$ZIP" "$DMG"
