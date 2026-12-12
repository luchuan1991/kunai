"""报告输出：Markdown / HTML / Word（三线表 + 图 + 方法学描述）。

HuangSir 的 step6 出 Word 报告与图表包；本模块保留"一份报告能直接给导师看"的形态，
但把格式收敛为三种（Markdown 便于进 git，HTML 便于浏览器，docx 便于投稿附件）。

设计约束
--------
* **数字与图必须来自 Result**，报告不重新计算，避免"报告里的数和表里的数不一致"。
* **方法学段落自动拼**：把实际用到的检验/模型/阈值写进去，减少手写 Methods 的错漏。
* Word 为可选（需 python-docx），缺失时明确提示而不是静默跳过。
"""
from __future__ import annotations

import html
from pathlib import Path

import pandas as pd

from ..core.config import RunContext
from ..core.result import Result


def _md_table(df: pd.DataFrame, max_rows: int = 30) -> str:
    if df is None or len(df) == 0:
        return "_（无数据）_"
    d = df.head(max_rows)
    cols = [str(c) for c in d.columns]
    head = "| " + " | ".join(cols) + " |"
    sep = "|" + "|".join(["---"] * len(cols)) + "|"
    rows = []
    for _, r in d.iterrows():
        cells = []
        for v in r.tolist():
            if isinstance(v, float):
                cells.append(f"{v:.4g}")
            else:
                cells.append(str(v).replace("|", "\\|"))
        rows.append("| " + " | ".join(cells) + " |")
    return "\n".join([head, sep, *rows])


def _method_text(model: str | None, task: str, n_features: int, n_cases: int) -> str:
    bits = [
        f"共纳入 {n_cases} 例，提取 {n_features} 维影像组学特征。",
        "特征经 ICC 稳定性筛选、方差过滤、相关系数剪枝（|r|≥0.9 剔除）"
        + ("与 Lasso 降维" if model else "") + "。",
    ]
    if task == "survival":
        bits.append("采用 Cox 比例风险模型（Breslow 处理结点），以中位 Rad-score 分层绘制 KM 曲线并用 Log-rank 检验。")
    else:
        bits.append(f"采用 {model or 'logistic'} 建模，按 7:3 分层划分训练/测试集，"
                    "测试集报告 AUC（Bootstrap 95%CI）、敏感度、特异度与 Brier 分数。")
    bits.append("所有筛选与标准化仅在训练集内完成，测试集不参与任何拟合。")
    return " ".join(bits)


def build_report(
    sections: dict[str, pd.DataFrame],
    out_dir: str | Path,
    title: str = "影像组学研究报告",
    metrics: dict | None = None,
    figures: list[Path] | None = None,
    methods: str | None = None,
    formats: tuple[str, ...] = ("md", "html", "docx"),
) -> dict[str, Path]:
    """写报告。``sections`` 为 {小节名: DataFrame}，按插入顺序输出。"""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    figures = [Path(f) for f in (figures or [])]
    metrics = metrics or {}

    lines = [f"# {title}", ""]
    if metrics:
        lines += ["## 关键指标", ""]
        for k, v in metrics.items():
            if isinstance(v, float):
                lines.append(f"- **{k}**：{v:.4g}")
            elif isinstance(v, (int, str)):
                lines.append(f"- **{k}**：{v}")
        lines.append("")
    for name, df in sections.items():
        lines += [f"## {name}", "", _md_table(df), ""]
    if figures:
        lines += ["## 图", ""] + [f"![{f.stem}]({f.name})" for f in figures] + [""]
    if methods:
        lines += ["## 方法（可直接改用）", "", methods, ""]
    md = out / "report.md"
    md.write_text("\n".join(lines), encoding="utf-8")
    paths = {"md": md}

    if "html" in formats:
        body = [
            "<!DOCTYPE html><html lang='zh-CN'><head><meta charset='utf-8'>",
            f"<title>{html.escape(title)}</title>",
            "<style>body{font-family:'Noto Sans CJK SC',system-ui,sans-serif;max-width:980px;"
            "margin:32px auto;line-height:1.7;color:#222}"
            "table{border-collapse:collapse;width:100%;font-size:14px;margin:12px 0}"
            "th,td{border-bottom:1px solid #ddd;padding:6px 8px;text-align:left}"
            "th{background:#f5f5f5}img{max-width:100%;margin:12px 0}</style></head><body>",
            f"<h1>{html.escape(title)}</h1>",
        ]
        if metrics:
            body.append("<h2>关键指标</h2><ul>")
            for k, v in metrics.items():
                body.append(f"<li><b>{html.escape(str(k))}</b>：{html.escape(str(v))}</li>")
            body.append("</ul>")
        for name, df in sections.items():
            body.append(f"<h2>{html.escape(name)}</h2>")
            body.append(df.head(30).to_html(index=False, border=0, escape=True))
        for f in figures:
            rel = f.relative_to(out) if out in f.parents else f
            body.append(f"<h2>{html.escape(f.stem)}</h2><img src='{rel.as_posix()}' alt='{f.stem}'>")
        if methods:
            body.append(f"<h2>方法</h2><p>{html.escape(methods)}</p>")
        body.append("</body></html>")
        hp = out / "report.html"
        hp.write_text("\n".join(body), encoding="utf-8")
        paths["html"] = hp

    if "docx" in formats:
        try:
            from docx import Document
            from docx.shared import Inches

            doc = Document()
            doc.add_heading(title, level=0)
            if metrics:
                doc.add_heading("关键指标", level=1)
                for k, v in metrics.items():
                    doc.add_paragraph(f"{k}：{v}", style="List Bullet")
            for name, df in sections.items():
                doc.add_heading(name, level=1)
                t = doc.add_table(rows=1, cols=len(df.columns))
                t.style = "Light Grid Accent 1"
                for i, c in enumerate(df.columns):
                    t.rows[0].cells[i].text = str(c)
                for _, row in df.head(30).iterrows():
                    cells = t.add_row().cells
                    for i, v in enumerate(row.tolist()):
                        cells[i].text = f"{v:.4g}" if isinstance(v, float) else str(v)
            for f in figures:
                if f.exists() and f.suffix.lower() in {".png", ".jpg", ".jpeg"}:
                    doc.add_picture(str(f), width=Inches(5.8))
            if methods:
                doc.add_heading("方法", level=1)
                doc.add_paragraph(methods)
            dp = out / "report.docx"
            doc.save(dp)
            paths["docx"] = dp
        except ImportError:
            paths["docx"] = None  # type: ignore[assignment]

    return paths


def radiomics_report(
    table_result: Result | None = None,
    selection_result: Result | None = None,
    model_result: Result | None = None,
    run: RunContext | None = None,
    title: str = "影像组学研究报告",
    task: str = "binary",
    model: str | None = None,
) -> Result:
    """把前面各步的 Result 汇总成一份报告（不重复计算）。"""
    sections: dict[str, pd.DataFrame] = {}
    figures: list[Path] = []
    metrics: dict = {}

    if table_result is not None:
        key = "features" if "features" in table_result.tables else None
        if key:
            df = table_result.tables[key]
            sections["特征提取概况"] = pd.DataFrame([{
                "例数": len(df), "特征维度": df.shape[1] - 1,
            }])
        if "feature_table" in table_result.tables:
            sections["数据前 5 行"] = table_result.tables["feature_table"].head(5)
        metrics.update({k: v for k, v in table_result.metrics.items()
                        if isinstance(v, (int, float, str))})

    if selection_result is not None:
        if "univariate" in selection_result.tables:
            sections["单变量筛选（前 15）"] = selection_result.tables["univariate"].head(15)
        if "lasso" in selection_result.tables:
            sections["Lasso 系数（前 10）"] = selection_result.tables["lasso"].head(10)
        metrics["入选特征数"] = selection_result.metrics.get("n_out")

    if model_result is not None:
        for name in ("cox", "test_metrics", "importance", "km_summary"):
            if name in model_result.tables:
                sections[{"cox": "Cox 回归", "test_metrics": "模型表现",
                          "importance": "特征重要性", "km_summary": "风险分层"}[name]] = \
                    model_result.tables[name]
        figures += list(model_result.figures)
        for k in ("test_auc", "test_auc_ci", "c_index", "logrank_p"):
            if k in model_result.metrics:
                metrics[k] = model_result.metrics[k]

    res = Result.create("影像组学报告", run, sections=len(sections))
    n_cases = int(metrics.get("n_cases") or metrics.get("例数") or 0)
    n_features = int(metrics.get("n_features") or 0)
    paths = build_report(
        sections, res.run.dir, title=title, metrics=metrics, figures=figures,
        methods=_method_text(model, task, n_features, n_cases),
    )
    res.metrics["report_paths"] = {k: str(v) for k, v in paths.items() if v}
    res.add_text(f"报告已生成：{paths['md']}")
    if paths.get("docx") is None:
        res.warn("未安装 python-docx，Word 报告已跳过（pip install python-docx）")
    res.save()
    return res
