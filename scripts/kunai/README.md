# scripts — 开发辅助脚本（统一 CLI）

kunai 平台的开发/科研辅助工具集合，已从"平铺的孤立脚本"重构为**统一 CLI + 模块化命令 + 共享库 + 测试**的专业结构，对齐平台"标准化、模块化、零重依赖优先"的工程风格。

## 目录结构

```
scripts/
├── cli.py                 # 统一入口：python scripts/cli.py <command>
├── lib/                   # 共享库（零依赖，仅标准库）
│   ├── paths.py           # 仓库根发现 + PY/IPYNB 枚举（自动排除归档/缓存/第三方目录）
│   ├── io_utils.py        # 跨编码健壮读取（utf-8 / gbk / latin-1）
│   └── log_utils.py       # 彩色日志 + 日志级控制
├── commands/              # 子命令（每个含 build_parser + run）
│   ├── fix_syntax.py      # 语法错误检测 + 可配置规则修复（编译回验）
│   ├── nb2py.py           # Jupyter Notebook -> Python 脚本
│   ├── verify_refs.py     # 文献 PMID/DOI 真实性校验（防幻觉引用）
│   ├── inventory.py       # 仓库文件清单（按类型统计 / Top N / JSON）
│   ├── deid.py            # 文稿去标识化（身份证/手机号/邮箱脱敏）
│   ├── dicom_deid.py      # DICOM 影像去标识化（标签剥离，需 pydicom）
│   └── dvc.py             # DVC 数据版本管理轻量封装
├── data/
│   └── fix_rules.toml     # 数据驱动的修复规则（保留原规则，可裁剪）
└── README.md
```

测试位于仓库根 `tests/test_scripts.py`（全部离线，不依赖网络）。

## 快速开始

```bash
# 查看帮助
python scripts/cli.py --help

# 语法检测（仅报告，dry-run）
python scripts/cli.py fix-syntax

# 语法检测并写回修复（谨慎使用）
python scripts/cli.py fix-syntax --apply

# Notebook -> 脚本（默认扫描全仓库，排除 _archive/zkey_envs 等）
python scripts/cli.py nb2py                       # dry-run 预览
python scripts/cli.py nb2py path/to/nb --delete --backup

# 文献真实性校验
python scripts/cli.py verify-refs paper.md
python scripts/cli.py verify-refs paper.md --format json --cache .ref_cache.json
python scripts/cli.py verify-refs --check "PMID:38756291 DOI:10.1038/s41591-020-01234-5" --offline

# 仓库文件清单
python scripts/cli.py inventory --format json
python scripts/cli.py inventory --ext py --ext md --top 20

# 文稿去标识化（默认 dry-run，加 --apply 才写盘）
python scripts/cli.py deid 论文.md
python scripts/cli.py deid 论文.md --apply --out 论文_脱敏.md --names 姓名词典.txt

# DICOM 影像去标识化（需 pydicom，默认 dry-run）
python scripts/cli.py dicom-deid path/to/dicoms --apply --out-dir anonymized --hash-ids

# DVC 数据版本管理（需先 pip install dvc）
python scripts/cli.py dvc status
python scripts/cli.py dvc pull --remote myremote
```

也可用模块方式运行：`python -m scripts.cli --help`。

## 全局选项

| 选项 | 说明 |
|------|------|
| `-v, --verbose` | 输出 DEBUG 级详细日志 |
| `--root PATH` | 覆盖默认扫描根目录（可多次指定）；默认扫描 `packages/ solutions/ scripts/ webapp/` |

默认扫描会**自动排除** `__pycache__`、`.git`、`.ipynb_checkpoints`、`node_modules`、`.venv`、`_archive`、`zkey_envs`、`pretrain`、`data`，避免误扫数万无关文件。

## 子命令详解

### `fix-syntax` — 语法错误检测与修复

两阶段闭环，杜绝"越修越错"：
1. **编译检测**：对每份 `.py` 用 `compile()` 检测语法错误，记录文件名 / 行号 / 偏移 / 消息。
2. **规则修复**：对报错代码应用 `data/fix_rules.toml` 中的字面量替换规则，每条应用后**重新编译验证**。

| 选项 | 说明 |
|------|------|
| `--apply` | 写回修复后的文件（**默认仅 dry-run 报告**，不写盘） |
| `--rules PATH` | 自定义规则 TOML 路径（默认 `data/fix_rules.toml`） |

退出码：`0` 无语法错误（或已全部修复）；`1` 仍有无法修复的文件。

> 规则数据驱动：新增项目特定修复只需在 `fix_rules.toml` 追加 `[[rules]]`，无需改代码。原始脚本中的硬编码替换串已全部迁移至此文件，可安全裁剪。

### `nb2py` — Notebook 转脚本

提取 code cell 为可执行代码，markdown cell 转为 `#` 注释，raw cell 忽略。

| 选项 | 说明 |
|------|------|
| `target` | notebook 文件或目录（默认扫描全仓库） |
| `--with-outputs` | 保留 outputs 占位注释 |
| `--backup` | 删除前备份原 `.ipynb` 为 `.bak` |
| `--delete` | 转换成功后删除原 `.ipynb` |
| `--dry-run` | 只报告将生成的文件，不写盘 |

### `verify-refs` — 文献真实性校验（防幻觉引用）

提取文本中的 `PMID` / `DOI`，调用 PubMed E-utilities 与 OpenAlex 校验存在性，输出 `VERIFIED` / `HALLUCINATED` / `SUSPICIOUS` / `PENDING` 报告。

| 选项 | 说明 |
|------|------|
| `input` | 待校验文本/Markdown 文件路径 |
| `--check TEXT` | 直接传入含 PMID/DOI 的文本片段 |
| `--format {pretty,json,md}` | 输出格式（默认 pretty） |
| `--cache PATH` | 缓存 JSON 路径（相同 id 不重复联网） |
| `--offline` | 仅提取不联网（自检/测试，标记 PENDING） |
| `--timeout FLOAT` | 单次请求超时秒数（默认 20） |
| `--api-key` | PubMed API key（或用环境变量 `PUBMED_API_KEY`） |

退出码：`0` 无幻觉引用；`1` 发现幻觉引用（便于 CI 拦截）；`2` 参数/依赖错误。

### `inventory` — 仓库文件清单

统计文件数量与体积（按扩展名归类），可选 Top N 大文件与 JSON 清单，用于资产盘点与定位冗余大文件。

| 选项 | 说明 |
|------|------|
| `--ext EXT` | 限定扩展名（可多次，如 `md py`）；默认全部 |
| `--top N` | 额外列出最大的 N 个文件（0 不列） |
| `--format {text,json}` | 输出格式（默认 text） |

### `deid` — 文稿去标识化（PHI 脱敏）

对文本文件中的**身份证号、手机号、邮箱**做掩码替换；**姓名**需借助词典（`--names` 每行一个姓名）。默认 dry-run 仅统计命中数，`--apply` 才写盘。

| 选项 | 说明 |
|------|------|
| `input` | 待脱敏文本文件（.md/.txt/.csv/.json 等） |
| `--out PATH` | 输出文件路径（默认覆盖原文件，建议显式指定） |
| `--names FILE` | 姓名词典文件（可选） |
| `--no-id / --no-phone / --no-email` | 跳过对应类别的脱敏 |
| `--apply` | 写回（默认 dry-run） |

> 合规提示：正则脱敏是**辅助手段**，不能替代正式去标识化方案；涉及真实患者数据仍需 IRB 审批与完整去标识化流程（见平台 README 合规红线）。

### `dicom-deid` — DICOM 影像去标识化

按 DICOM PS3.15「Basic Application Level Confidentiality Profile」标签子集，清除/伪匿名化患者与机构等可识别信息（pydicom 可选依赖，`pip install pydicom` 或 `uv sync --extra dicom`）。

| 选项 | 说明 |
|------|------|
| `dicom_dir` | DICOM 文件或目录（可多个） |
| `--apply` | 写回（默认 dry-run） |
| `--out-dir DIR` | 输出目录（写匿名化副本，推荐；默认原地覆盖） |
| `--tags LIST` | 自定义标签（十六进制分号分隔，如 `0010,0010;0010,0020`） |
| `--hash-ids` | PatientID 用 SHA-256 伪匿名化（保留队列内关联） |
| `--keep-date` | 保留日期标签（默认清除） |

> 与 `deid`（文本脱敏）同属去标识化能力族；`dicom-deid` 面向影像 DICOM 头信息。

### `dvc` — 数据版本管理封装

透传 DVC 子命令（`status / pull / push / add / checkout`），用于管理不进 git 的 `data/`、`pretrain/`。dvc 未安装时优雅报错并返回 `2`。

| 选项 | 说明 |
|------|------|
| `dvc_cmd` | dvc 子命令（status/pull/push/add/checkout） |
| `args` | 透传给 dvc 的附加参数 |
| `--remote NAME` | 指定 DVC remote 名称 |

## 退出码约定

| 码 | 含义 |
|----|------|
| `0` | 成功（或仅信息性报告） |
| `1` | fix-syntax 仍有无法修复项 / verify-refs 发现幻觉引用 |
| `2` | 参数缺失或依赖缺失（verify-refs / deid / dvc 缺失时） |
| `130` | 用户中断（Ctrl+C） |

## 如何新增一个命令

1. 在 `commands/` 下新建 `my_tool.py`，提供：
   ```python
   def build_parser(subparsers, parents=None):
       p = subparsers.add_parser("my-tool", help="...", parents=parents or [])
       p.set_defaults(func=run)
       return p

   def run(args, logger) -> int:
       ...
       return 0
   ```
2. 在 `cli.py` 的 `build_parser()` 中 `import` 并注册：`my_tool.build_parser(sub, parents=[common])`.
3. 复用 `lib/` 的 `paths`、`io_utils`、`log_utils`，保持零重依赖与统一日志风格。
4. 在 `tests/test_scripts.py` 补冒烟测试（尽量离线）。

## 测试

统一走 uv 入口（pytest 由根 `pyproject.toml` 的 `[dependency-groups] dev` 提供，测试经 `[tool.pytest.ini_options] pythonpath` 定位 `scripts` 包）：

```bash
uv run pytest tests/test_scripts.py -q
```

> 说明：
> - 完整 `uv sync` 会同步 workspace 成员 `packages/*`，其中 `medml` 硬依赖 torch / pyradiomics / shap 等重库，安装较重；`neuroCombat` 已改为可选（`uv sync --extra combat` 按需装），避免其弃用版构建阻塞。
> - DICOM 用例依赖 `pydicom`（可选），缺失时自动 `skip`；用 `uv pip install pydicom` 装上即可完整跑。
> - 仅想跑 scripts 测试、不装 workspace 成员时，可用独立 venv：`uv venv .venv && uv pip install pytest pydicom requests` 后 `uv run --no-sync pytest tests/test_scripts.py -q`。

## 设计原则

- **零重依赖优先**：共享库只用标准库；`verify-refs` 的 `requests` 为可选，缺省时可用 `--offline` 自检。
- **默认安全**：破坏性操作（写回修复、删除 notebook）必须显式 `--apply` / `--delete`，默认 dry-run。
- **可验证闭环**：fix-syntax 的修复必须经编译回验；verify-refs 的结果可被 CI 拦截。
- **数据驱动**：修复规则外置 TOML，逻辑与配置分离。
