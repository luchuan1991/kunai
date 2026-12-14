# release/mac · macOS 应用包

## macOS 联网工作台（Apple 芯片 / Intel）

`Studio.swift` 是与 `release/win/Studio.cs` 功能对等的轻客户端（AppKit + WKWebView）：
填写服务地址（HTTPS，或本机 `http://127.0.0.1`）、选择工作目录、下载落到工作目录、
站外链接用系统浏览器打开。客户端不含后端，也不含任何模型 Key，账号、VIP 和平台模型
都由所连接的服务端判断。设置保存在 `~/Library/Application Support/Kunai/Studio`。

构建需 macOS 12+ 与 Xcode 命令行工具：

```bash
ARCH=arm64  bash release/mac/build-studio.sh   # Apple 芯片 → kunai-<版本>-mac-arm64.zip/.dmg
ARCH=x86_64 bash release/mac/build-studio.sh   # Intel 芯片 → kunai-<版本>-mac-x64.zip/.dmg
```

通常不必本机构建：GitHub Actions 的 `desktop` 工作流在 `macos-14`（arm64）和
`macos-13`（x86_64）上分别出包，见 `release/win/README.md` 的「用 GitHub Actions 构建」。

**签名**：配置仓库 Secrets `APPLE_SIGN_ID`、`APPLE_ID`、`TEAM_ID`、`APP_SPECIFIC_PASSWORD`
后会用 Developer ID 签名并公证。未配置时使用 ad-hoc 签名，用户首次打开会被 Gatekeeper 拦截：
在「应用程序」里右键 Kunai → 打开 → 再点「打开」；或在「系统设置 → 隐私与安全性」里点「仍要打开」。
如果提示「已损坏」，执行 `xattr -dr com.apple.quarantine /Applications/Kunai.app`。

以下是内置后端的 Tauri 方案规划，尚未实现。

**目标形态**：`.app` 拖进「应用程序」即用；`.dmg` 分发。后端本机 `127.0.0.1` 随机端口，
外壳 Tauri（WKWebView），前端仍是 `webapp/static/` 那份原生 JS。

## 前置（构建机）

| 项 | 要求 |
|---|---|
| 系统 | macOS 12+ |
| Python | 3.11（通用二进制建议用 python.org 官方 installer，支持 universal2） |
| Xcode CLI | `xcode-select --install` |
| Rust | 1.75+，且需两个 target：`aarch64-apple-darwin`、`x86_64-apple-darwin` |
| Node | 18+（仅壳工程） |
| 证书 | Apple Developer Program（签名 + 公证必需） |

## 双架构策略

mac 用户 arm64（M 系列）与 x86_64（Intel）并存。两条路：

| 策略 | 做法 | 优劣 |
|---|---|---|
| **分别构建**（推荐） | 各构建机编自己的架构，出两个 `.dmg` | 简单、可靠；分发时让用户选 |
| universal2 | `pip install universal2` wheel + `--target-arch=universal2` | 一个包通吃，但依赖需全部有 universal2 wheel，实际很难凑齐 |

**先走"分别构建"。** 依赖里 `rdkit`、`gemmi`、`SimpleITK` 的 universal2 支持不齐，
强凑会花掉几天且随时被上游更新打回。

## 构建

```bash
# 0) 版本号
VER=$(python3 ../../release/common/version.py)

# 1) 环境
python3.11 -m venv .venv-build && source .venv-build/bin/activate
pip install -U pip
pip install -e "../../webapp[stat,ml,imaging]" nuitka

# 2) 体检
python -m medprotect.build plan
python -m medprotect.build audit build

# 3) 编译算法层
python -m medprotect.build nuitka ../../packages/medstat --module --out build/protected
python -m medprotect.build nuitka ../../packages/medml   --module --out build/protected

# 4) 编译服务入口
python -m nuitka --standalone --assume-yes-for-downloads \
  --enable-plugin=anti-bloat \
  --include-package=app \
  --include-data-dir=../../webapp/static=static \
  --include-data-dir=../../webapp/content=content \
  --output-dir=build/server \
  ../../webapp/run.py

# 5) 打壳 + 签名 + 公证
bash release/mac/build.sh
```

## 签名与公证（不做的话用户打不开）

```bash
# 签名（用 Developer ID Application 证书）
codesign --deep --force --options runtime \
  --entitlements release/mac/entitlements.plist \
  --sign "Developer ID Application: <你的名字> (<TEAMID>)" \
  dist/kunai.app

# 打包
hdiutil create -volname kunai -srcfolder dist/kunai.app -ov -format UDZO dist/kunai-${VER}.dmg

# 公证
xcrun notarytool submit dist/kunai-${VER}.dmg \
  --apple-id "$APPLE_ID" --team-id "$TEAM_ID" --password "$APP_SPECIFIC_PASSWORD" --wait

# 装订票据（离线也能通过 Gatekeeper）
xcrun stapler staple dist/kunai-${VER}.dmg
```

## entitlements 里为什么要那几条

| 权限 | 原因 |
|---|---|
| `com.apple.security.cs.allow-jit` | Nuitka 编译产物与某些数值库需要 JIT |
| `com.apple.security.cs.disable-library-validation` | 加载本地 `.so`（SimpleITK / torch） |
| `com.apple.security.network.client` | 调用云端算力 / 大模型 API（可选功能） |
| `com.apple.security.network.server` | 本机 `127.0.0.1` 起 uvicorn |

## 数据目录

`~/Library/Application Support/kunai/`。mac 上 `.app` 在 `/Applications` 里是只读的，
数据必须落用户目录。

## 当前缺口

- Tauri 壳工程**未创建**
- 未在 M 系列与 Intel 真机验证
- **`gemmi`、`rdkit` 在 arm64 上大概率编译失败**，先跑通再谈打包
- Vina 无 mac 版（`bin/` 只有 `vina.exe`），分子对接功能在 mac 上需走云端或提示不可用
