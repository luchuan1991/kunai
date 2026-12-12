# release/linux · Linux 桌面与服务器

Linux 有两种用法，别混在一起：

| 形态 | 目标 | 交付 | 详见 |
|---|---|---|---|
| **桌面单机** | 医生/研究生自己的 Linux 工作站 | AppImage / `.deb` | 本文件 |
| **服务器** | 课题组 GPU 机、医院内网 | 直接 `python backend/run.py` 或 Docker | [`../web/README.md`](../web/README.md) |

GPU 服务器（含昇腾 NPU）的部署不在本文件，见 [`../../docs/ops/`](../../docs/ops/index.md)。

## 前置（桌面构建机）

| 项 | 要求 |
|---|---|
| 发行版 | Ubuntu 20.04+ / Debian 11+（glibc 决定 AppImage 兼容下限，越老越通用） |
| Python | 3.11 |
| 系统库 | `libgl1`、`libglib2.0-0`、`libgomp1`、`fonts-dejavu-core`、`libwebkit2gtk-4.1-dev` |
| Rust | 1.75+（Tauri 壳） |

**兼容性铁律**：AppImage 要在**最老的**目标发行版上构建。在 Ubuntu 24.04 上编的包，
在 20.04 上必然因 glibc 版本报错。

## 构建

```bash
VER=$(python3 ../../release/common/version.py)

python3.11 -m venv .venv-build && source .venv-build/bin/activate
pip install -U pip && pip install -e "../../webapp[stat,ml,imaging]" nuitka

python -m medprotect.build plan
bash release/linux/build.sh          # 编译 → 打壳 → AppImage/deb
```

## 数据目录

按 XDG 规范：`~/.local/share/kunai/`，配置在 `~/.config/kunai/`。
不要写进 `/opt/kunai` 或安装目录——那些位置普通用户无写权限。

## 桌面集成

`kunai.desktop` 是 `.desktop` 入口文件模板，安装时替换 `Exec` 与 `Icon` 的实际路径：

```bash
sed -e "s|@EXEC@|/opt/kunai/kunai|g" -e "s|@ICON@|/opt/kunai/icon.png|g" \
  release/linux/kunai.desktop > ~/.local/share/applications/kunai.desktop
update-desktop-database ~/.local/share/applications 2>/dev/null || true
```

## 当前缺口

- Tauri 壳工程**未创建**
- WebKitGTK 版本在 Ubuntu 20.04（4.0）与 22.04+（4.1）不一致，需按目标发行版分别构建
- Vina 无现成 Linux 二进制，需 `apt install autodock-vina` 或源码编译
- 未在多个发行版上验证
