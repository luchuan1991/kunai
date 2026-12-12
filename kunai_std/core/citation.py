"""软件引用：论文里"用什么软件做的统计"该怎么写。

为什么需要它
------------
统计软件是方法学的一部分，但多数论文只写 "SPSS 26.0"，审稿人无法判断用了什么算法、
参数是否可复现。本模块生成**可直接粘贴**的中英文方法学句子、BibTeX 与运行级引用块，
并自动带上真实版本号、Python 与依赖版本、可选运行编号（run_id），做到"写清楚、可追溯"。

三条原则
--------
1. **不夸大**：不写"功能已测试无误、可放心使用"这类无法证实的表述；
   写"核心算法有数值测试，统计结果需研究者复核"。
2. **版本可核**：版本号、依赖版本从运行环境实时读取，不手写。
3. **软件不是作者**：只写在 Methods/Acknowledgements，不能列为作者（ICMJE 规定）。

配置（可选）
------------
* ``KUNAI_CITE_URL``：软件主页/仓库地址（默认留占位符，投稿前务必填写）
* ``KUNAI_CITE_AUTHOR``：BibTeX 作者（默认 "kunai 团队"）
* ``KUNAI_CITE_NAME``：软件中文名（默认 "kunai 医学 AI 标准代码库"）
"""
from __future__ import annotations

import importlib
import os
import platform
from datetime import date
from functools import lru_cache

SOFTWARE_SHORT = "kunai_std"
SOFTWARE_NAME_ZH = os.getenv("KUNAI_CITE_NAME", "kunai 医学 AI 标准代码库")
SOFTWARE_NAME_EN = "kunai medical AI standard library"
URL_PLACEHOLDER = "（内部发行；投稿前请填写软件主页/仓库地址）"


def _pkg_version(name: str) -> str | None:
    try:
        mod = importlib.import_module(name)
    except Exception:
        return None
    return getattr(mod, "__version__", None)


def _kunai_version() -> str:
    try:
        from .. import __version__

        return __version__
    except Exception:  # pragma: no cover
        return "unknown"


@lru_cache(maxsize=1)
def software_info() -> dict:
    """当前环境下的软件与依赖版本（缓存，避免重复导入）。"""
    deps = {k: _pkg_version(k) for k in ("numpy", "pandas", "scipy", "matplotlib")}
    deps = {k: v for k, v in deps.items() if v}
    return {
        "name": SOFTWARE_SHORT,
        "name_zh": SOFTWARE_NAME_ZH,
        "version": _kunai_version(),
        "python": platform.python_version(),
        "platform": f"{platform.system()} {platform.release()}",
        "deps": deps,
        "url": os.getenv("KUNAI_CITE_URL", "").strip() or None,
        "author": os.getenv("KUNAI_CITE_AUTHOR", "kunai 团队"),
        "year": date.today().year,
    }


_MODULE_EN = {
    "临床统计": "clinical statistics",
    "影像组学": "radiomics",
    "机器学习": "machine learning",
    "深度学习": "deep learning",
    "大语言模型": "large language model",
    "知识图谱": "knowledge graph",
    "量表信效度": "scale reliability and validity",
    "数据整理": "data management",
}


def _en_modules(mods: str | None) -> str:
    """把中文模块名翻成英文（用于 Methods 句子）。"""
    if not mods:
        return "clinical statistics"
    parts = [p.strip() for p in mods.replace("、", "与").replace(",", "与").split("与") if p.strip()]
    en = [_MODULE_EN.get(p, p) for p in parts]
    if len(en) <= 1:
        return en[0] if en else "clinical statistics"
    return ", ".join(en[:-1]) + " and " + en[-1]


def _url_or_placeholder(info: dict) -> str:
    return info["url"] or URL_PLACEHOLDER


def cite_text(lang: str = "en", style: str = "full", run_id: str | None = None,
              modules: str | None = None) -> str:
    """生成方法学句子。

    参数
    ----
    lang
        ``zh`` 或 ``en``。
    style
        ``short``：一句话（类似 "…using R along with Zstats v1.0"）。
        ``full``：带依赖版本、模块范围、可复现声明。
    run_id
        本次分析的运行编号；给出后写入句子，便于审稿人追溯。
    modules
        本研究实际用到的模块，如 "临床统计与影像组学"；默认"临床统计"。
    """
    info = software_info()
    mods_zh = modules or "临床统计"
    mods_en = _en_modules(modules)
    deps = ", ".join(f"{k} {v}" for k, v in info["deps"].items())

    if lang == "zh":
        if style == "short":
            return (f"数据处理与统计分析使用 {SOFTWARE_SHORT} v{info['version']}"
                    f"（{info['name_zh']}，Python {info['python']}）完成。")
        run = f"（运行编号 {run_id}）" if run_id else ""
        return (
            f"本研究的数据处理与统计分析使用 {SOFTWARE_SHORT} v{info['version']}"
            f"（{info['name_zh']}）完成，运行环境为 Python {info['python']}"
            + (f"（{deps}）" if deps else "") +
            f"。本研究使用该软件的{mods_zh}模块；分析参数与随机种子随结果一并归档{run}，"
            "以保证结果可复现。软件核心算法附有数值测试，但统计结果的解释与最终结论"
            "仍由研究者负责。"
        )

    if style == "short":
        return (f"Data processing and statistical analyses were performed using "
                f"Python {info['python']} along with {SOFTWARE_SHORT} v{info['version']}.")
    run = f" (run ID {run_id})" if run_id else ""
    deps_en = f" together with {deps}" if deps else ""
    return (
        f"Data processing and statistical analyses were performed using Python "
        f"{info['python']}{deps_en}, along with {SOFTWARE_SHORT} v{info['version']} "
        f"({SOFTWARE_NAME_EN}). The {mods_en} modules of the library were used. "
        f"All analysis parameters and random seeds were archived with the results{run} "
        "to ensure reproducibility. Core algorithms are covered by numerical tests; "
        "interpretation and final conclusions remain the responsibility of the investigators."
    )


def bibtex() -> str:
    """BibTeX 条目（``@software``）。"""
    info = software_info()
    url = info["url"] or ""
    lines = [
        "@software{kunai_std,",
        f"  title        = {{{SOFTWARE_SHORT}: {SOFTWARE_NAME_ZH}}},",
        f"  author       = {{{{{info['author']}}}}},",
        f"  year         = {{{info['year']}}},",
        f"  version      = {{{info['version']}}},",
    ]
    if url:
        lines.append(f"  url          = {{{url}}},")
    lines += [
        "  note         = {Medical AI standard library: clinical statistics, machine "
        "learning, deep learning, LLM, knowledge graph, radiomics}",
        "}",
    ]
    return "\n".join(lines)


def citation_block(run_id: str | None = None, modules: str | None = None) -> str:
    """Markdown 引用块：中文介绍 + 英文 Methods + BibTeX + 使用提醒。"""
    info = software_info()
    url = _url_or_placeholder(info)
    run_line = f"- 运行编号（run_id）：`{run_id}`" if run_id else ""
    return f"""# 如何引用本软件

## 软件信息

- 名称：**{SOFTWARE_SHORT}**（{info['name_zh']}）
- 版本：**v{info['version']}**
- 运行环境：Python {info['python']}（{info['platform']}）
- 依赖：{', '.join(f'{k} {v}' for k, v in info['deps'].items()) or '见 requirements'}
- 地址：{url}
{run_line}

## 中文写法（方法学部分）

> {cite_text('zh', 'full', run_id, modules)}

## 英文写法（Methods）

> {cite_text('en', 'full', run_id, modules)}

## 英文简写（篇幅受限时）

> {cite_text('en', 'short', run_id, modules)}

## BibTeX

```bibtex
{bibtex()}
```

## 使用提醒

1. **软件不能列为作者**：写在 Methods、Acknowledgements 或 Data/Code availability；
   ICMJE 要求作者必须能对研究负责，软件不满足。
2. **版本号必写**：不同版本的默认参数可能不同；本软件每次运行都生成 run_id 与 metrics.json，
   建议在补充材料里给出 run_id。
3. **不要写"软件保证结果正确"**：统计结论由研究者负责；本软件只保证算法实现与参数留痕。
4. 若期刊要求公开代码，请把 {url} 填成实际可访问的仓库地址
   （可用环境变量 `KUNAI_CITE_URL` 设置，避免每次手改）。
"""


def cite_json(run_id: str | None = None, modules: str | None = None) -> dict:
    info = dict(software_info())
    info.update({
        "citation_zh": cite_text("zh", "full", run_id, modules),
        "citation_en": cite_text("en", "full", run_id, modules),
        "citation_en_short": cite_text("en", "short", run_id, modules),
        "bibtex": bibtex(),
        "run_id": run_id,
    })
    return info
