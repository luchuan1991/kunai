# 贡献指南

## 环境准备

```bash
# 安装 uv：https://docs.astral.sh/uv/
uv sync                     # 安装依赖
uv run pre-commit install   # 安装提交钩子
```

## 提交规范

- 提交信息使用 Conventional Commits：`feat:` / `fix:` / `refactor:` / `docs:` / `chore:`
- 提交前运行：`uv run ruff check . && uv run pytest`

## 目录约定

- `packages/<name>/` — 可 pip 安装的标准化库，核心零重依赖（仅 numpy），重依赖可选安装
- `solutions/` — 端到端论文方案，独立可运行
- `examples/` — 教学示例，仅用公开数据集
- `courses/` — 课程资产
- `docs/` — 文档站点 + 技术资产库（`医学AI通用技术资产库.md` 101 章通用技术）
- `scripts/` — 开发辅助脚本（CLI 命令 / 共享库 / 配置），正式脚本入口
- `_archive/` — 归档区（历史遗留与待清理物，永不进 git）

## 临时脚本硬约定

为避免仓库根目录被一次性调试/装机脚本污染，强制执行：

- 临时脚本一律放 `scripts/` 或 `_archive/`，**禁止在仓库根目录创建 `_` 前缀的散落脚本**
- 一次性调试/装机/探测脚本用完即删，或移入 `_archive/` 归档
- 仓库根目录只允许出现正式工程文件（`pyproject.toml`、`README.md`、`mkdocs.yml`、`requirements-*.txt`、`LICENSE`、`CONTRIBUTING.md` 等）
- `.gitignore` 已含 `/_*.py`、`/_*.txt` 兜底（即便生成也不会进 git），但根目录物理整洁仍需人工遵守

> 背景：多 AI 会话并发工作时易在根目录生成 `_xxx.py` 脚本，2026-08-14 已批量归档 22 个至 `_archive/dev_scripts_2026-08-14/`。

## 新增工具包规范

新增 `packages/` 下的工具包须遵循统一规范：

- 独立 `pyproject.toml` + `README.md`
- 模块顶部 docstring 写清「输入 → 输出 → 适用场景」
- 核心零重依赖（仅 numpy），重依赖（torch / sklearn / rdkit 等）放入 `optional-dependencies`
- 每个包提供一个可运行 `demo.py`（`python -m <pkg>.demo` 可跑通）

## 代码规范

### 命名
- 模块/函数/变量：`snake_case`；类：`PascalCase`；常量：`UPPER_SNAKE_CASE`
- 私有成员以单下划线前缀 `_private`；内部工具函数以 `_` 开头
- 方案目录保持 `solNN.domain-*` 约定；包名 `med*` 全小写

### 注释
- 每个公开函数/类写 docstring，说明「输入 → 输出 → 适用场景 / 异常」
- 关键算法、魔数、非显然的边界条件必须注释「为什么」，而非复述「做了什么」

### 错误处理
- 库层抛类型化异常（`ValueError` / `LookupError` / 自定义异常），不带 UI 文案
- 接口层（webapp）统一转 `HTTPException`，参考 `webapp/app/clinical.py`
- 禁止裸 `except:` 吞异常；如需兜底必须记录日志

### 日志
- 统一 `import logging` + `logger = logging.getLogger(__name__)`，禁止散落 `print` 调试
- 脚本/CLI 入口用 `scripts/lib/log_utils.setup_logging()`
- 结果/图件走文件，运行日志走 `logging`；不写根目录 `_*.log`

### 配置
- 硬编码本机路径一律改为环境变量（前缀 `KUNAI_*`），根目录 `.env.example` 声明
- 密钥只经部署密钥管理注入，仓库与 YAML 中不得存放

## 红线

- `data/`、`pretrain/`、`_archive/` 永不进 git
- 真实临床数据不得提交到课程/示例，必须去标识化
- 引入第三方代码/模型前，先确认 License 允许商用（如 MONAI 遵循 Apache 2.0，版权声明须保留）
- 代码中不得出现第三方平台的广告、水印、推广链接或作者联系方式

## 历史归档说明

原 Zkey 平台相关代码（`zkey_algo` / `zkey_core` / `zkey_toolkit` / `zkey_comp`）已完成迁移：

- `zkey_core` 模型库已融合进 `packages/meddl/backbones/`
- `zkey_algo`（空包，核心算法已随 PyArmor 加密剥离丢失）、`zkey_toolkit`、`zkey_comp` 已归档至 `_archive/zkey/`
- meddl 中依赖已丢失核心算法的历史脚本已归档至 `_archive/meddl_broken/`
- 如需重建分类/分割训练能力，请基于 `meddl/backbones` 模型库 + 标准 PyTorch 重写
