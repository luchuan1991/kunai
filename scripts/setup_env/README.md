# 昆布园环境安装脚本

把目录里的 114 个环境条目装到一台新机器上。

## 为什么有这套脚本

目录（`webapp/app/agent_catalog.py`）记录的是**应该有什么**：版本号、简介、示例任务。
但一台新机器上，这些条目绝大多数是灰的——点「使用」会失败。

这套脚本负责把它变成**真的有什么**。

## 用法

```bash
cd scripts/setup_env

# 生成清单（目录改了就要重跑一次）
python3 build_manifest.py

# 全部安装
./install.sh

# 只装某几段
./install.sh python
./install.sh system python
```

段名：`system` / `python` / `r` / `julia`。

指定解释器：

```bash
PYTHON=/opt/conda/bin/python ./install.sh python
```

## 为什么分四段

| 段 | 装什么 | 特点 |
|---|---|---|
| system | Pandoc、Quarto、Typst、FFmpeg、ImageMagick、Tesseract、LibreOffice、GIMP、Inkscape、PSPP、TeX Live | 需要 sudo |
| python | 133 个包 | 量最大，分批装 |
| r | 76 个包（CRAN + Bioconductor） | 编译慢 |
| julia | Turing、MLJ、Flux 等 14 个 | 首次预编译很久 |

分开的原因是**失败不该连坐**：TeX Live 装不上不该阻止 Python 包装好。

## 三个设计决定

### ① 不用 `set -e`

一个包装不上就中断整批，是更糟的选择。脚本会跑完所有能跑的，最后统一打印失败清单。

### ② 装完必须校验 import

`pip install` 返回 0 不等于能 import——常见于缺 `libgomp.so.1` 这类系统库。
所以 Python 段跑完会逐个 `find_spec` 复核，把"装了但用不了"的抓出来。

### ③ 0 成功 0 失败 = 报错退出

这条是踩出来的：最初计数写在变量里，bash 的子 shell 改不了父进程变量，
结果 20 批全部装完后打印的是「成功 0 项，失败 0 项 —— 全部完成」。

**那是最坏的一种错：实际装好了，报告说没装；或者实际什么都没装，报告说完成了。**

现在计数写文件，并且加了一条：
`ok == 0 && fail == 0` 时直接 `exit 1`，提示"没有产生任何安装动作"。

## 已知限制

### 单批可能很慢

包里含 torch（约 800 MB）、tensorflow、autogluon 时，单批 10 个包也可能跑十几分钟。
批大小在脚本里是 `BATCH_SIZE=10`，网络慢可以调到 5。

### 无系统包可装的几项

这几个在任何 Linux 发行版都没有现成包，需要手动：

| 条目 | 获取方式 |
|---|---|
| Quarto | 官网 .deb / .rpm，或 conda |
| Typst | cargo install typst-cli，或 GitHub release |
| VOSviewer | 官网下载 zip，解压即用 |
| CmdStan | `python -c "import cmdstanpy; cmdstanpy.install_cmdstan()"` |
| Intel oneAPI | Intel 官方 apt 源，体积大 |

脚本遇到这些会明确标"需手动安装"，不会假装成功。

### R 包在 conda 环境下可能冲突

如果 R 由 conda 提供，`install.packages()` 装到的是 conda 的库路径，
升级系统 R 时可能失效。生产环境建议用系统 R 或 renv。

### Windows

脚本是 bash，Windows 下用 WSL 或 Git Bash。
但 `system` 段依赖 apt/dnf/brew，Windows 原生没有——这种情况下只跑 `python` 段。

## 与目录的关系

`build_manifest.py` 直接 import `agent_catalog`，读的是同一份数据。

目录里加一条 Python 包，重跑 `build_manifest.py` 就会出现在安装清单里。
**两边不会漂移**，这是不手写清单的原因。

## 校验

装完回到昆布园的工具页，卡片应该从灰色变亮。

也可以用脚本自带的校验：

```bash
python3 - <<'EOF'
import json, importlib.util
d = json.load(open("manifest.json", encoding="utf-8"))
miss = [m for v in d["python"].values() for m in v["import"]
        if importlib.util.find_spec(m) is None]
print(f"仍缺 {len(miss)} 个：{miss[:20]}")
EOF
```
