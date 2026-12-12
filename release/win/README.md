# release/win · Windows 安装包

**目标形态**：医生双击 `.exe` 装好，桌面图标双击即用。后端在本机 `127.0.0.1` 随机端口跑，
外壳是 Tauri（WebView2），前端是 `webapp/static/` 那一份原生 JS。

## 前置（构建机）

| 项 | 要求 |
|---|---|
| 系统 | Windows 10/11 x64 |
| Python | 3.11 x64（Nuitka 对 3.12+ 支持滞后，别用太新的） |
| 编译器 | Visual Studio Build Tools（C++ 工作负载），Nuitka 必需 |
| Rust | 1.75+（Tauri 壳） |
| Node | 18+（仅壳工程需要，前端本身无构建） |

## 构建

```powershell
# 0) 版本号
$VER = python ..\..\release\common\version.py

# 1) 建环境
py -3.11 -m venv .venv-build
.\.venv-build\Scripts\Activate.ps1
pip install -U pip
pip install -e "..\..\webapp[stat,ml,imaging]" nuitka

# 2) 分层体检（必须先过）
python -m medprotect.build plan
python -m medprotect.build audit build

# 3) 编译算法层为 .pyd
python -m medprotect.build nuitka ..\..\packages\medstat --module --out build\protected
python -m medprotect.build nuitka ..\..\packages\medml   --module --out build\protected

# 4) 编译服务入口（含 uvicorn 启动逻辑）
python -m nuitka --standalone --assume-yes-for-downloads `
  --enable-plugin=anti-bloat `
  --include-package=app `
  --include-data-dir=..\..\webapp\static=static `
  --include-data-dir=..\..\webapp\content=content `
  --output-dir=build\server `
  ..\..\webapp\run.py

# 5) 完整性清单
python -m medprotect.build integrity build\protected --key $env:KUNAI_RELEASE_KEY

# 6) 打 Tauri 壳（壳工程待建，见下）
# cargo tauri build --target x86_64-pc-windows-msvc
```

## 三条红线

1. **不用 `--onefile`。** 解压到 `%TEMP%` 等于把编译保护白做。
2. **`pretrain/`、`models/`、`weights/` 绝不进包。** 见 `../common/assets_manifest.json` 的 `exclude`。
3. **发布前必过 `audit`。** 残留 `.py` 源码即阻断——这是最常见的泄露方式。

## Windows 特有的三件事

| 事项 | 说明 |
|---|---|
| WebView2 运行时 | Win10 需检测是否已装；未装则安装包内置 bootstrapper |
| 防火墙 | 只绑 `127.0.0.1`，不触发 Windows 防火墙弹窗；不要绑 `0.0.0.0` |
| 代码签名 | 无证书时 SmartScreen 会拦；需 EV/OV 代码签名证书才能免警告 |

## 数据目录

`%APPDATA%\kunai\`——**不是**安装目录。安装目录只读（`Program Files` 默认无写权限），
数据（上传、产物、授权文件）必须落用户可写目录。这需要 `kunai_paths.py` 支持按平台解析，
见 `../../docs/arch/index.md` 关于路径不变量的说明。

## 当前缺口

- Tauri 壳工程**未创建**，`frontend/desktop/` 是可运行的参考前端（含签名与 e2e 校验）
- 尚未在真机跑通端到端安装 → 启动 → 分析 → 导出
- `bin/vina.exe` 随包分发，许可证需确认（AutoDock Vina 为 Apache-2.0）
