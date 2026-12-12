"""为 kunai_std 每个一级模块目录生成 readme.md。

只读源码、不改代码：用 AST 取模块 docstring 与顶层函数/类，按目录汇总成
「这个文件夹里有什么、每个文件干什么、对外接口在哪」。

用法::

    python tools/gen_module_readmes.py            # 全部目录
    python tools/gen_module_readmes.py stats ml   # 指定目录
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP = {"__pycache__", "docs", "examples", "tests", "tools", "_archive"}

MODULE_HINT = {
    "core": "公共基础设施：运行上下文、结果对象、绘图样式、字体与国际化、校验。",
    "stats": "临床统计主线（Zstats 迁移）：描述、假设检验、回归、生存、诊断、预测模型等。",
    "ml": "传统机器学习：切分、训练、调参、评估、解释、不平衡处理、队列。",
    "dl": "深度学习：影像分类/分割、迁移学习、NPU/CUDA/CPU 设备调度。",
    "llm": "大模型能力：本地/云端 OpenAI 兼容端点、提示与结构化抽取。",
    "kg": "知识图谱：三元组构建、查询与推理。",
    "agent": "智能体：把统计与模型能力编排成可对话的工作流。",
    "radiomics": "影像组学：ROI 提取、特征筛选、建模与报告。",
    "omics": "组学分析：差异表达、富集、WGCNA、免疫浸润。",
    "spectra": "光谱分析：预处理、建模与峰识别。",
    "drug": "药物研究：靶点网络与成药性分析。",
    "tcm": "中医特色：证候、四诊与辨证相关分析。",
    "causal": "因果推断：孟德尔随机化等。",
    "longitudinal": "纵向数据：GEE、线性混合模型、轨迹聚类、中断时间序列。",
    "dynamic": "动态预测：患者—次面板、时间验证与滚动更新、多定义稳健性、联合建模。",
    "uncertainty": "不确定性量化：区间预测与校准。",
    "serving": "服务化：模型/结果持久化与 HTTP 接口。",
    "solutions": "方案库：声明式方案与运行器。",
    "rbridge": "R 桥接：需要 R 包的高级方法（survey/mice/cmprsk/lavaan 等）。",
    "datasets": "公共数据库：NHANES / CHARLS / GBD 的读取、合并与设计构造。",
    "rbridge": "R 桥接：把需要专门 R 包的方法转交给 Rscript。",
    "viz": "出版级图表：多面板、桑基、聚类热图、KM 风险表等。",
}


def _doc_head(node: ast.AST, max_chars: int = 160) -> str:
    doc = ast.get_docstring(node) or ""
    if not doc:
        return ""
    lines = [ln.strip() for ln in doc.strip().splitlines() if ln.strip()]
    if not lines:
        return ""
    # 取第一段（到空行为止），压成一句
    first = lines[0]
    for ln in lines[1:]:
        if len(first) >= 60:
            break
        if ln.startswith((":", "参数", "返回", "``", "-", "*", "#")):
            break
        first += ln
    return first[:max_chars]


def _imports(tree: ast.Module) -> set[str]:
    out: set[str] = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            for a in n.names:
                out.add(a.name.split(".")[0])
        elif isinstance(n, ast.ImportFrom) and n.module and n.level == 0:
            out.add(n.module.split(".")[0])
    return out


def _scan_file(py: Path) -> dict:
    src = py.read_text(encoding="utf-8", errors="ignore")
    lines = src.count("\n") + 1
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return {"name": py.name, "lines": lines, "doc": "（解析失败，可能是语法错误）",
                "api": [], "deps": set()}
    api = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if node.name.startswith("_"):
                continue
            kind = "类" if isinstance(node, ast.ClassDef) else "函数"
            api.append((node.name, kind, _doc_head(node, 100)))
    return {"name": py.name, "lines": lines, "doc": _doc_head(tree) or "（未写模块说明）",
            "api": api, "deps": _imports(tree)}


def _all_names(init: Path) -> list[str]:
    if not init.exists():
        return []
    try:
        tree = ast.parse(init.read_text(encoding="utf-8", errors="ignore"))
    except SyntaxError:
        return []
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
                getattr(t, "id", "") == "__all__" for t in node.targets):
            try:
                return [str(x) for x in ast.literal_eval(node.value)]
            except Exception:
                return []
    return []


def build(dirpath: Path) -> str:
    files = sorted(p for p in dirpath.glob("*.py") if p.name != "__init__.py")
    init = dirpath / "init.py"
    init = dirpath / "__init__.py"
    scanned = [_scan_file(f) for f in files]
    init_scan = _scan_file(init) if init.exists() else None

    name = dirpath.name
    head = ""
    if init_scan:
        head = init_scan["doc"] if init_scan["doc"] != "（未写模块说明）" else ""
    if not head:
        head = MODULE_HINT.get(name, "")

    total = sum(s["lines"] for s in scanned) + (init_scan["lines"] if init_scan else 0)
    api_all = _all_names(init)

    out = [f"# `{name}`", ""]
    if head:
        out += [head, ""]
    out += [f"- 文件数：{len(scanned) + (1 if init_scan else 0)}，代码行数约 {total}", ""]

    out += ["## 文件与职责", "", "| 文件 | 行数 | 职责 |", "|---|---|---|"]
    if init_scan:
        out.append(f"| `__init__.py` | {init_scan['lines']} | "
                   f"{init_scan['doc']} |")
    for s in scanned:
        out.append(f"| `{s['name']}` | {s['lines']} | {s['doc']} |")
    out.append("")

    rows = []
    for s in scanned:
        for fn, kind, doc in s["api"]:
            rows.append((fn, kind, s["name"], doc))
    if rows:
        out += ["## 主要接口", "", "| 接口 | 类型 | 所在文件 | 用途 |", "|---|---|---|---|"]
        for fn, kind, fname, doc in rows:
            out.append(f"| `{fn}` | {kind} | `{fname}` | {doc or '—'} |")
        out.append("")

    deps: set[str] = set()
    for s in scanned:
        deps |= s["deps"]
    third = sorted(d for d in deps if d in {
        "numpy", "pandas", "scipy", "sklearn", "torch", "matplotlib", "seaborn",
        "statsmodels", "xgboost", "lightgbm", "lifelines", "nibabel", "requests"})
    if third:
        out += ["## 依赖", "", "、".join(f"`{d}`" for d in third), ""]

    if api_all:
        out += ["## 对外导出（`__init__.__all__`）", "",
                "、".join(f"`{a}`" for a in api_all[:60])
                + ("…" if len(api_all) > 60 else ""), ""]

    out += ["## 使用约定", "",
            "- 所有分析函数返回统一的 `Result`，产物落在 `<out>/runs/<run_id>/`"
            "（tables / figures / summary.md / metrics.json）。",
            "- 统计与机器学习模块默认不引入重依赖；需要 torch / R 的能力会显式提示。",
            "- 图表语言用 `ks.set_language('zh'|'en')` 切换，字体由 `core/fonts.py` 统一。", ""]
    return "\n".join(out)


def main(argv: list[str]) -> int:
    targets = [ROOT / a for a in argv[1:]] if len(argv) > 1 else [
        p for p in sorted(ROOT.iterdir()) if p.is_dir() and p.name not in SKIP
        and not p.name.startswith((".", "_"))]
    n = 0
    for d in targets:
        if not d.is_dir():
            print(f"跳过（不是目录）：{d}")
            continue
        text = build(d)
        (d / "readme.md").write_text(text, encoding="utf-8")
        print(f"写出 {d.name}/readme.md（{len(text.splitlines())} 行）")
        n += 1
    print(f"完成 {n} 个目录")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
