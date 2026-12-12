# release · 四端发布

同一份源码，四个客户端形态。**差异只允许出现在本目录**——构建脚本、壳工程、原生依赖清单、
数据目录约定。`packages/`、`webapp/` 里的代码不因端而异。

## 目标矩阵

| 端 | 交付形态 | 后端 | 前端壳 | 代码保护 | 数据目录 |
|---|---|---|---|---|---|
| **web** | 服务器部署 / Docker 镜像 | uvicorn（服务器） | 浏览器 | 不编译（代码在服务端） | `KUNAI_DATA_DIR` 显式指定 |
| **win** | 安装包（`.exe`/MSI） | 内置 uvicorn `127.0.0.1` | Tauri + WebView2 | Nuitka 编译 + PyArmor | `%APPDATA%\kunai` |
| **mac** | `.app` / `.dmg` | 内置 uvicorn `127.0.0.1` | Tauri + WKWebView | Nuitka 编译 + 签名公证 | `~/Library/Application Support/kunai` |
| **linux** | AppImage / `.deb` | 内置 uvicorn `127.0.0.1` | Tauri + WebKitGTK | Nuitka 编译 | `~/.local/share/kunai` |

## 三条不可绕过的约束

### 1. Nuitka / PyArmor 不能交叉编译

每个平台的编译产物必须在**该平台**上构建。做法只有两个：

- GitHub Actions 矩阵（`.github/workflows/release.yml` 已给骨架）
- 三台构建机（Win / macOS / Linux 各一）

**不存在**"在 Windows 上编出 mac 包"这条路。任何声称能做的工具都在中间套了一层虚拟机或远程构建。

### 2. 原生依赖按平台分清单

| 依赖 | win | mac (arm64) | linux | 备注 |
|---|---|---|---|---|
| `torch` | ✅ | ✅ | ✅ | 按 CUDA / MPS / CPU 分 wheel |
| `rdkit` | ✅ | ⚠️ | ✅ | mac arm64 版本需锁版本，见 `mac/README.md` |
| `SimpleITK` | ✅ | ✅ | ✅ | mac 需 x86_64 与 arm64 双架构 |
| `opencv-python-headless` | ✅ | ✅ | ✅ | 用 headless，避免 GUI 依赖 |
| `meeko` / `gemmi` | ✅ | ⚠️ | ✅ | `gemmi` 在 mac 上需源码编译 |
| Vina（`bin/vina.exe`） | ✅ | ❌ | ❌ | 目前只随 Windows 分发，见各端 README 的缺口说明 |

⚠️ 标记的是**实测易失败**项，不是不支持。构建前先在这三项上跑通再谈打包。

### 3. 前端必须保持原生 JS 无构建

`webapp/static/` 是原生 JS，无 `node_modules`、无打包步骤。这不是技术落后，是四端策略的一部分：

- **web**：FastAPI 直接 `StaticFiles` 托管
- **三端桌面**：Tauri 把同一份 `static/` 打进 WebView

一旦引入 React/Vite，四端构建都要额外装 node 工具链，且桌面端会多出一层构建缓存问题。
`frontend/README.md` 里「不加构建步骤」的约定，就是为这条约束服务的。

## 目录

```
release/
├─ README.md              ← 本文件
├─ common/
│  ├─ version.py          版本号单一来源读取（从 webapp/pyproject.toml）
│  ├─ assets_manifest.json 需随包分发的资源清单（含"绝不入包"的黑名单）
│  └─ assets_manifest.py  清单校验器：四端构建第 1 步都会跑，缺路径/红线失效/版本漂移即拦
├─ web/                   Dockerfile · compose · nginx 片段
├─ win/                   build.ps1
├─ mac/                   build.sh · entitlements.plist
└─ linux/                 build.sh · kunai.desktop
```

## 构建顺序（四端通用）

```
0) 资源清单     python release/common/assets_manifest.py  # 缺路径 / 红线失效 / 版本漂移
1) 体检         python -m medprotect.build plan          # 确认 T0–T3 分层
2) 编译算法层   python -m medprotect.build nuitka packages/medstat --module --out build/protected
3) 完整性清单   python -m medprotect.build integrity build/protected --key <发布密钥>
4) 产物体检     python -m medprotect.build audit build   # 残留 .py 即阻断发布
5) 打包壳       各端 build 脚本
```

版本号**只写在** `webapp/pyproject.toml` 一处。四端都由 `release/common/version.py`
读出来：桌面三端用来命名产物，web 端用来打镜像 tag 与
`org.opencontainers.image.version` 标签（`docker inspect` 即可查在跑的是哪版）。
`assets_manifest.json` 里的 `version` 是冗余字段，由校验器盯着与 pyproject 一致。

第 4 步是**必须过的门禁**：`audit` 报出「残留 .py 源码」时退出码非零，
意思是"忘了编译就发布，等于公开代码"。

## 当前状态（诚实标注）

| 项 | 状态 |
|---|---|
| `web/` Dockerfile 与 compose | 可直接用 |
| `win/` / `mac/` / `linux/` 构建脚本 | **骨架**，命令链正确，但未在目标 OS 上端到端验证 |
| Tauri 壳工程 | **未建**。`frontend/desktop/` 是可运行的参考前端，需按各端 README 包壳 |
| 代码签名 / 公证 | 未配置（需 Apple Developer 账号与 Windows 代码签名证书） |
| CI 矩阵 | 骨架已给，需补密钥与缓存配置 |

**不要**把上面的"骨架"当成已验证可发布。四端打包的坑几乎全在"目标 OS 上的原生依赖 + 签名"，
这两件事必须在真机上跑一遍才算数。详见 `docs/ops/index.md` 的四种部署形态。
