# release · 四端发布配置

本目录只放**构建与打包**相关内容，不放业务代码。

| 子目录 | 目标端 | 交付形态 |
|---|---|---|
| [`web/`](web/README.md) | 服务器 / 内网 | Docker 镜像、compose、nginx 片段 |
| [`win/`](win/README.md) | Windows 10/11 桌面 | 安装包（内置 uvicorn + Tauri） |
| [`mac/`](mac/README.md) | macOS 12+（arm64 / x86_64） | `.app` / `.dmg`（含签名公证） |
| [`linux/`](linux/README.md) | Linux 桌面 | AppImage / `.deb` |
| [`common/`](common/) | 四端共用 | 版本号来源、资源清单、黑名单 |

## 设计原则

**四端差异收敛在本目录。** `packages/` 与 `webapp/` 中的代码不因端而异。
判断标准一句话：当两个端的差异可以写成"构建配置"时，就不要用"目录"去表达。

## 快速索引

- 四端总览与构建顺序 → [`README.md`](../release/README.md)
- 代码保护四层与实测结论 → [`../docs/arch/前后端分离与代码保护方案.md`](../docs/arch/前后端分离与代码保护方案.md)
- 部署与排障 → [`../docs/ops/index.md`](../docs/ops/index.md)
- 前端壳与主界面关系 → [`../frontend/README.md`](../frontend/README.md)

> **状态提醒**：`web/` 可直接用；`win/`、`mac/`、`linux/` 为骨架，命令链正确但未在目标 OS 端到端验证。
> Tauri 壳工程尚未创建，`frontend/desktop/` 是可运行的参考前端。
