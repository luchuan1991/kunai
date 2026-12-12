"""kunai_std · 医学 AI 标准代码库（六线一体）

    import kunai_std as ks

    # 1 临床统计
    ks.stats.table1(df, by="group")

    # 2 机器学习
    ks.ml.train_classifier(df, outcome="label", features=[...])

    # 3 深度学习（需 torch；自动识别 NPU/CUDA/CPU）
    ks.dl.train_image_classifier(data_dir="...", epochs=5)

    # 4 大模型（OpenAI 兼容端点，默认本地）
    ks.llm.ask("总结这份病历的转归")

    # 5 知识图谱
    g = ks.kg.build_graph("triples.csv"); ks.kg.query(g, "四君子汤", hops=2)

    # 6 智能体
    ks.agent.run_agent("帮我比较两组术后并发症发生率")

    # 7 影像组学（HuangSir 功能迁移）
    ks.radiomics.run_pipeline(ks.radiomics.RadiomicsConfig(root="data/lung", outcome="label"))

设计原则
--------
* **统一的 Result**：任何函数都返回 ``Result``，产物落 ``<out>/runs/<run_id>/``。
* **懒加载**：只有真正用到 torch / sklearn 时才导入，统计线在裸环境也能跑。
* **设备无关**：NPU/CUDA/CPU 只在 :mod:`kunai_std.core.device` 判断一次。
* **不静默降级**：显式指定 NPU 却不可用时抛错，不偷偷跑 CPU。
"""
from __future__ import annotations

__version__ = "0.1.0"

# 字体与语言：一张图里中英文都不缺字（详见 core/fonts.py）
from .core.fonts import (  # noqa: E402
    L, available_fonts, bilingual, font_stack, get_language, set_font, set_language,
)

# 六条能力线以子模块形式暴露；子模块内部再懒加载重依赖
from . import (  # noqa: E402
    agent,
    datasets,
    dynamic,
    causal,
    dl,
    drug,
    inventory,  # noqa: E402
    kg,
    llm,
    longitudinal,
    ml,
    omics,
    radiomics,
    serving,
    solutions,
    spectra,
    stats,
    tcm,
    uncertainty,
    viz,
)
from .core import (  # noqa: E402
    CAPABILITIES,
    LINES,
    KuaiConfig,
    Result,
    RunContext,
    amprec,
    bibtex,
    by_line,
    ci_text,
    citation_block,
    cite_text,
    find,
    fmt_p,
    load,
    p_stars,
    read_table,
    reset,
    resolve,
    scan_phi,
    style,
    summary,
)

__all__ = [
    "__version__",
    "agent", "causal", "dl", "drug", "kg", "llm", "longitudinal", "ml",
    "inventory", "omics", "radiomics", "serving", "solutions", "spectra", "stats",
    "tcm", "uncertainty", "viz",
    "CAPABILITIES", "LINES", "KuaiConfig", "Result", "RunContext",
    "amprec", "bibtex", "by_line", "ci_text", "citation_block", "cite_text",
    "find", "fmt_p", "load", "p_stars", "software_info",
    "read_table", "reset", "resolve", "scan_phi", "style", "summary",
]


def doctor() -> dict:
    """一行命令看清这个库能不能跑：设备、依赖、六线就绪度。"""
    from .core import device_report

    deps = {}
    for pkg in ("numpy", "pandas", "scipy", "sklearn", "matplotlib", "torch", "torch_npu"):
        try:
            mod = __import__(pkg)
            deps[pkg] = getattr(mod, "__version__", "?")
        except Exception:
            deps[pkg] = None
    lines = {}
    for line, cn in LINES.items():
        caps = by_line(line)
        ready = sum(1 for c in caps if c.available()[0])
        lines[cn] = f"{ready}/{len(caps)}"
    try:
        from .rbridge import doctor_report as _r_report

        r_info = _r_report()
    except Exception as exc:  # pragma: no cover - rbridge 自身不应让自检失败
        r_info = {"available": False, "hint": f"{type(exc).__name__}: {exc}"}
    return {"version": __version__, "deps": deps, "lines": lines,
            "device": device_report(), "r": r_info}
