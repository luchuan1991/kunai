"""统计/能力任务的「下载报告」：把 manifest 里的指标、表、图汇成 Word / 独立 HTML。

不依赖外部报告模板，直接读 gap_service 的任务 manifest 与 run_dir：
* Word（.docx）用 python-docx，排版成可直接交差/投稿附件的报告；
* HTML 自带样式、图片内嵌 base64，可离线打开，也可用浏览器打印成 PDF。
"""
from __future__ import annotations

import base64
import csv
import html as _html
import io
import json
import re
import time
from pathlib import Path

_METRIC_EXTRA_SKIP = {"files"}


def _safe_name(text: str) -> str:
    s = re.sub(r'[\\/:*?"<>|\s]+', "_", str(text or "").strip())
    return s.strip("_")[:60] or "分析报告"


def _load_job(job_id: str):
    from . import gap_service

    try:
        job = gap_service.get_job(job_id)
    except KeyError as exc:
        raise FileNotFoundError("任务不存在") from exc
    manifest = job.get("result") or {}
    run_dir = job.get("run_dir") or manifest.get("run_dir")
    if not manifest or not run_dir:
        raise FileNotFoundError("该任务还没有可导出的结果")
    rd = Path(run_dir)
    if not rd.is_dir():
        raise FileNotFoundError("结果目录已不存在或被清理")
    return job, manifest, rd


def _fmt_metric(v) -> str:
    if v is None:
        return "—"
    if isinstance(v, bool):
        return "是" if v else "否"
    if isinstance(v, float):
        return f"{v:.4f}".rstrip("0").rstrip(".") if abs(v) >= 1e-4 else f"{v:.4g}"
    if isinstance(v, (list, tuple)):
        return "、".join(_fmt_metric(x) for x in v)
    if isinstance(v, dict):
        return "；".join(f"{k}：{_fmt_metric(x)}" for k, x in v.items()
                        if not isinstance(x, (dict, list)))[:500]
    return str(v)


def _metrics_rows(manifest: dict) -> list[tuple[str, str]]:
    metrics = manifest.get("metrics") or {}
    return [(str(k), _fmt_metric(v)) for k, v in metrics.items() if k not in _METRIC_EXTRA_SKIP]


def _table_data(rd: Path, name: str, meta: dict) -> tuple[list[str], list[list[str]]]:
    cols = [str(c) for c in (meta.get("columns") or [])]
    rows: list[list[str]] = []
    rel = (meta.get("csv") or "").replace("\\", "/")
    path = None
    if rel:
        try:
            cand = (rd / rel).resolve()
            if str(cand).startswith(str(rd.resolve())) and cand.is_file():
                path = cand
        except OSError:
            path = None
    if path:
        try:
            with path.open("r", encoding="utf-8-sig", newline="") as f:
                reader = csv.reader(f)
                data = list(reader)
            if data:
                if not cols:
                    cols = data[0]
                rows = data[1:] if data[0] == cols else data
                return cols, rows[:2000]
        except (OSError, csv.Error):
            pass
    # 退路：manifest 里的 preview（前 8 行）
    if not cols:
        cols = list((meta.get("preview") or [{}])[0].keys()) if meta.get("preview") else []
    for rec in meta.get("preview") or []:
        rows.append([_fmt_metric(rec.get(c)) for c in cols])
    return cols, rows


def _figures(manifest: dict, rd: Path) -> list[dict]:
    out = []
    for f in manifest.get("figures") or []:
        rel = str(f.get("rel") or "").replace("\\", "/")
        if not rel:
            continue
        p = (rd / rel).resolve()
        if not str(p).startswith(str(rd.resolve())) or not p.is_file():
            continue
        out.append({"name": f.get("name") or p.name, "path": p, "rel": rel})
    return out


def _info_rows(job: dict, manifest: dict) -> list[tuple[str, str]]:
    params = manifest.get("params") or job.get("params") or {}
    rows = [
        ("报告名称", str(manifest.get("name") or job.get("title") or "分析报告")),
        ("运行编号", str(manifest.get("run_id") or job.get("id") or "")),
        ("分析入口", str(job.get("target") or "")),
        ("耗时", f"{float(manifest.get('elapsed') or job.get('elapsed') or 0):.2f} 秒"),
        ("生成时间", time.strftime("%Y-%m-%d %H:%M:%S")),
    ]
    for k, v in params.items():
        if str(k).startswith("__") or str(k) in ("data", "data2"):
            continue
        if isinstance(v, (dict, list)):
            v = json.dumps(v, ensure_ascii=False)
        rows.append((str(k), str(v)))
    return rows


def _report_title(job: dict, manifest: dict) -> str:
    return str(manifest.get("name") or job.get("title") or "分析报告")


# ---------------------------------------------------------------------------
# Word
# ---------------------------------------------------------------------------
def _write_docx(job: dict, manifest: dict, rd: Path, path: Path) -> None:
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt

    doc = Document()
    sec = doc.sections[0]
    sec.left_margin = sec.right_margin = Cm(2.2)
    normal = doc.styles["Normal"]
    normal.font.name = "Microsoft YaHei"
    normal.font.size = Pt(10.5)
    normal.element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    for hname in ("Title", "Heading 1", "Heading 2", "Heading 3"):
        try:
            st = doc.styles[hname]
            st.font.name = "Microsoft YaHei"
            if st.element.get_or_add_rPr().rFonts is not None:
                st.element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
        except KeyError:
            pass

    title = _report_title(job, manifest)
    doc.add_heading(title + " 结果报告", level=1)

    doc.add_heading("一、基本信息", level=2)
    info = _info_rows(job, manifest)
    t = doc.add_table(rows=0, cols=2)
    t.style = "Table Grid"
    for k, v in info:
        cells = t.add_row().cells
        cells[0].text = k
        cells[1].text = v
        for run in cells[0].paragraphs[0].runs:
            run.bold = True

    doc.add_heading("二、关键指标", level=2)
    metrics = _metrics_rows(manifest)
    if metrics:
        t = doc.add_table(rows=1, cols=2)
        t.style = "Table Grid"
        hdr = t.rows[0].cells
        hdr[0].text, hdr[1].text = "指标", "结果"
        for c in hdr:
            for run in c.paragraphs[0].runs:
                run.bold = True
        for k, v in metrics:
            cells = t.add_row().cells
            cells[0].text, cells[1].text = k, v
    else:
        doc.add_paragraph("（本次运行没有关键指标）")

    figures = _figures(manifest, rd)
    if figures:
        doc.add_heading("三、图表", level=2)
        for i, fig in enumerate(figures, 1):
            p = fig["path"]
            if p.suffix.lower() == ".png":
                try:
                    doc.add_picture(str(p), width=Cm(15.5))
                    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
                except Exception as exc:  # noqa: BLE001
                    doc.add_paragraph(f"（图 {fig['name']} 无法嵌入：{exc}）")
            else:
                doc.add_paragraph(f"图 {i}：{fig['name']}（矢量图文件见产物目录 {fig['rel']}）")
            cap = doc.add_paragraph(f"图 {i}  {fig['name']}")
            cap.alignment = WD_ALIGN_PARAGRAPH.CENTER

    tables = manifest.get("tables") or {}
    if tables:
        doc.add_heading("四、结果表", level=2)
        for ti, (name, meta) in enumerate(tables.items(), 1):
            doc.add_heading(f"表 {ti}  {name}", level=3)
            cols, rows = _table_data(rd, name, meta or {})
            if not cols:
                doc.add_paragraph("（空表）")
                continue
            t = doc.add_table(rows=1, cols=len(cols))
            t.style = "Table Grid"
            for j, c in enumerate(cols):
                cell = t.rows[0].cells[j]
                cell.text = str(c)
                for run in cell.paragraphs[0].runs:
                    run.bold = True
            for r in rows:
                cells = t.add_row().cells
                for j in range(len(cols)):
                    cells[j].text = str(r[j] if j < len(r) else "")
            if len(rows) > 0:
                doc.add_paragraph(f"（共 {len(rows)} 行；完整数据见随附 CSV）")

    warnings = manifest.get("warnings") or []
    if warnings:
        doc.add_heading("五、提示与注意事项", level=2)
        for w in warnings:
            doc.add_paragraph(str(w), style="List Bullet")

    doc.add_heading("附：方法学与复现说明", level=2)
    doc.add_paragraph(
        "本报告由 Kunai 统计分析环境自动生成。关键指标、结果表与图均来自同一次运行"
        f"（运行编号 {manifest.get('run_id') or job.get('id') or '-'}），"
        "原始数据、参数、脚本和矢量图保存在对应产物目录，可通过平台结果页的「打包下载」一并获取。"
        "随机效应模型与异质性指标的解释请结合研究设计、临床同质性及方法学规范判断。"
    )
    doc.save(str(path))


# ---------------------------------------------------------------------------
# HTML
# ---------------------------------------------------------------------------
def _write_html(job: dict, manifest: dict, rd: Path, path: Path) -> None:
    e = _html.escape
    title = _report_title(job, manifest)
    info = _info_rows(job, manifest)
    metrics = _metrics_rows(manifest)
    figures = _figures(manifest, rd)
    tables = manifest.get("tables") or {}
    warnings = manifest.get("warnings") or []

    parts = [
        "<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'>",
        f"<title>{e(title)} 结果报告</title>",
        "<style>body{font-family:'Microsoft YaHei','Noto Sans CJK SC',Arial,sans-serif;"
        "max-width:960px;margin:32px auto;padding:0 24px;color:#1f2a37;line-height:1.7;}"
        "h1{border-bottom:3px solid #0f6b5c;padding-bottom:8px;}"
        "h2{margin-top:28px;color:#0f4f45;}h3{margin-top:20px;}"
        "table{border-collapse:collapse;width:100%;margin:10px 0 18px;font-size:13px;}"
        "th,td{border:1px solid #cfd8e3;padding:6px 8px;text-align:left;vertical-align:top;}"
        "th{background:#eef4f8;}figure{margin:16px 0;text-align:center;}figure img{max-width:100%;}"
        "figcaption{font-size:12px;color:#5b6777;margin-top:4px;}"
        ".meta{color:#5b6777;font-size:12px;margin-bottom:18px;}ul{padding-left:22px;}"
        "code{background:#eef2f7;padding:1px 4px;border-radius:4px;}"
        "@media print{body{margin:0;max-width:none;}}</style></head><body>",
        f"<h1>{e(title)} 结果报告</h1>",
        f"<div class='meta'>运行编号 {e(str(manifest.get('run_id') or job.get('id') or ''))} · "
        f"耗时 {float(manifest.get('elapsed') or job.get('elapsed') or 0):.2f}s · 生成于 {time.strftime('%Y-%m-%d %H:%M:%S')}</div>",
        "<h2>一、基本信息</h2><table><tbody>",
    ]
    for k, v in info:
        parts.append(f"<tr><th style='width:180px'>{e(k)}</th><td>{e(v)}</td></tr>")
    parts.append("</tbody></table><h2>二、关键指标</h2>")
    if metrics:
        parts.append("<table><thead><tr><th style='width:180px'>指标</th><th>结果</th></tr></thead><tbody>")
        for k, v in metrics:
            parts.append(f"<tr><td>{e(k)}</td><td>{e(v)}</td></tr>")
        parts.append("</tbody></table>")
    else:
        parts.append("<p>（本次运行没有关键指标）</p>")

    if figures:
        parts.append("<h2>三、图表</h2>")
        for i, fig in enumerate(figures, 1):
            p = fig["path"]
            if p.suffix.lower() == ".png":
                b64 = base64.b64encode(p.read_bytes()).decode("ascii")
                parts.append(f"<figure><img src='data:image/png;base64,{b64}' alt='{e(fig['name'])}'>"
                             f"<figcaption>图 {i}  {e(fig['name'])}</figcaption></figure>")
            else:
                parts.append(f"<p>图 {i}：{e(fig['name'])}（矢量文件 {e(fig['rel'])}）</p>")

    if tables:
        parts.append("<h2>四、结果表</h2>")
        for ti, (name, meta) in enumerate(tables.items(), 1):
            cols, rows = _table_data(rd, name, meta or {})
            parts.append(f"<h3>表 {ti}  {e(name)}</h3>")
            if not cols:
                parts.append("<p>（空表）</p>")
                continue
            parts.append("<table><thead><tr>" + "".join(f"<th>{e(str(c))}</th>" for c in cols)
                         + "</tr></thead><tbody>")
            for r in rows:
                parts.append("<tr>" + "".join(f"<td>{e(str(r[j] if j < len(r) else ''))}</td>"
                                              for j in range(len(cols))) + "</tr>")
            parts.append("</tbody></table>")
            parts.append(f"<p class='meta'>共 {len(rows)} 行；完整数据见随附 CSV。</p>")

    if warnings:
        parts.append("<h2>五、提示与注意事项</h2><ul>"
                     + "".join(f"<li>{e(str(w))}</li>" for w in warnings) + "</ul>")
    parts.append("<h2>附：方法学与复现说明</h2><p>本报告由 Kunai 统计分析环境自动生成。"
                 "关键指标、结果表与图均来自同一次运行；原始数据、参数、脚本和矢量图保存在对应产物目录，"
                 "可通过平台结果页「打包下载」获取。</p>")
    parts.append("</body></html>")
    path.write_text("".join(parts), encoding="utf-8")


# ---------------------------------------------------------------------------
def build_report(job_id: str, fmt: str = "docx") -> tuple[Path, str, str]:
    """生成（或复用）报告文件，返回 (路径, 下载文件名, media_type)。"""
    fmt = (fmt or "docx").lower().strip()
    if fmt not in ("docx", "html"):
        raise ValueError("报告格式只支持 docx 或 html")
    job, manifest, rd = _load_job(job_id)
    from . import gap_service

    out_dir = gap_service._job_dir(job_id)  # noqa: SLF001
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / ("report." + fmt)
    # 每次按当前 manifest 重新生成，避免结果更新后还下载到旧报告
    if fmt == "docx":
        _write_docx(job, manifest, rd, target)
        media = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    else:
        _write_html(job, manifest, rd, target)
        media = "text/html; charset=utf-8"
    base = _safe_name(_report_title(job, manifest))
    filename = f"{base}_报告_{manifest.get('run_id') or job_id}.{fmt}"
    return target, filename, media
