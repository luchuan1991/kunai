# release/win · Windows 安装包

## Windows x64 联网工作台

在仓库根目录运行 `pwsh -File release/win/build-studio.ps1 -PythonExe python`，
产物为 `release/dist/<版本>/kunai-<版本>-win-x64-setup.exe`（安装程序）和
`kunai-<版本>-win-x64.zip`（免安装版）。构建脚本校验 WebView2 SDK 并运行发布审计。

双击 `setup.exe` 即安装到 `%LOCALAPPDATA%\Programs\Kunai`（当前用户，无需管理员权限），
自动创建桌面和开始菜单快捷方式，并在「设置 → 应用」里登记卸载项（`Uninstall Kunai.exe --uninstall`）。
静默安装/卸载可加 `--silent`。免安装 zip 解压后双击 `Kunai.exe` 亦可，
需要 Windows 10/11 x64 和 Edge WebView2 运行时。
首次连接默认填写运营方地址 `https://kunai.gz.cn`（可用环境变量 `KUNAI_SERVER_URL` 覆盖，也可手动改成
本机 Kunai 服务 `http://127.0.0.1:8000`）。登录后通过「选择工作目录」设置下载路径。
客户端按 Windows 用户记住服务地址与目录，上传的资料、任务、分析和购买记录由所连接的 Kunai 服务管理。

### 用 GitHub Actions 构建

`.github/workflows/desktop.yml` 同时构建 Windows x64、macOS Apple 芯片和 macOS Intel 三个客户端。
在 GitHub 仓库的 Actions 页选择 `desktop` → Run workflow，或推送 `v*` 标签（如 `v0.2.0`）。
推标签时会自动创建 GitHub Release 并附上全部安装包和 `SHA256SUMS.txt`。
每个包都会经过 `release/common/scan_secrets.py` 门禁，包内出现 `sk-` Key、`api_key`、
`KUNAI_LLM_*` 或私钥字样即构建失败。工作流不注入任何模型 Key。

## 平台 AI 和密钥

- 桌面端使用所连接服务的账号与会员记录。对外分发时连接运营方的 HTTPS 服务；
  本机 127.0.0.1 上的独立实例不自动同步线上 VIP。客户端不含服务商密钥。
- 有效月卡、季卡和年卡用户使用平台 AI 不另扣模型次数。到期后按剩余有效次数判断。
  算力、图像计价限制、平台模型价格和预算仍独立生效。用户启用自带 Key 时优先使用它。
- 平台服务端设置 KUNAI_REQUIRE_LOGIN=1、KUNAI_SECURITY=strict。通过管理员平台模型页设置
  服务商、地址、默认模型和 Key，或通过部署系统注入 KUNAI_LLM_PROVIDER、KUNAI_LLM_MODEL、
  KUNAI_LLM_BASE_URL 和 KUNAI_LLM_API_KEY。不要把运营方 Key 写进客户机或发布包。
  服务端还需按真实费率和预算设置 KUNAI_LLM_PRICES_JSON、KUNAI_LLM_MAX_CALL_YUAN、
  KUNAI_LLM_MONTHLY_BUDGET_YUAN。缺少价格或预算时，平台远程付费调用会被拒绝。
- 升级前先关闭旧版后端，确认使用原运行账户，并对数据库、旧配置和密钥做加密备份。
  首次启动会迁移旧模型配置。Windows 的密钥绑定运行账户；非 Windows 后端需安装
  cryptography 并保管独立的 32 字节 KUNAI_LLM_MASTER_FILE（绝对路径，权限 0600；
  未指定时默认生成在服务账户的 ~/.kunai/llm-master.key）。多实例使用相同的受控密钥存储。
  已经分发、进入旧备份或曾以明文存储的密钥建议在服务商处轮换。不要混跑新旧版本。
- 管理员可以按需查看用户个人 Key，必须成功记录审计，页面 15 秒后遮回。
  平台 Key 不提供查看接口。本机管理员或控制同一 Windows 登录账户的人不在本机加密防护范围内。

## 内置后端的安装包构建规划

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
