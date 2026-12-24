"""其他工具（2 个）：SVG 转投稿图片、论文草稿生成。

这两个不属于影像处理，但都在「出成果」的最后一公里：
期刊要 PDF/TIFF 且 DPI 达标（在线投稿系统会直接拒 72dpi 的 PNG），
而把散落的表和图整理成一篇可编辑的 Markdown 草稿，是每次投稿都要重做一遍的事。
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from .registry import ToolRun, iter_files, mirror_path, register, require, stem_of


# ---------------------------------------------------------------------------
# 1. SVG 转论文图片
# ---------------------------------------------------------------------------
@register(
    "convert_svg4paper", "SVG 转论文图片", "misc",
    "递归扫描输入目录中的 svg 文件，按指定 DPI 转换为 pdf、png、tiff 等格式，"
    "并尽量保持原始目录结构输出。",
    params=[
        {"key": "input_dir", "label": "SVG 目录", "type": "dir", "required": True},
        {"key": "output_dir", "label": "输出目录", "type": "dir", "required": True},
        {"key": "formats", "label": "输出格式", "type": "list", "default": ["pdf", "png"],
         "help": "期刊常要 pdf（矢量）或 tiff（≥300dpi）"},
        {"key": "dpi", "label": "DPI", "type": "int", "default": 300},
    ],
    needs=(),
    note="优先用 cairosvg（矢量保真）；没有时退 svglib+reportlab，再没有就明确报错。",
)
def convert_svg4paper(input_dir: str, output_dir: str, formats=None, dpi: int = 300,
                      run=None):
    src_root, out_root = Path(input_dir), Path(output_dir)
    t = ToolRun("SVG 转投稿图", run, tool="convert_svg4paper")
    fmts = formats or ["pdf", "png"]
    if isinstance(fmts, str):
        fmts = [s.strip().lower() for s in fmts.replace("，", ",").split(",") if s.strip()]

    # cairosvg 的 import 成功不代表能用：Windows 上常见缺 cairo-2.dll，
    # 直到调用时才抛 OSError。这里实际渲染一次小图做探针，失败就退到 svglib。
    backend = None
    try:
        import cairosvg

        cairosvg.svg2png(bytestring=b'<svg xmlns="http://www.w3.org/2000/svg" width="8" height="8"/>')
        backend = "cairosvg"
    except Exception:  # noqa: BLE001 - 缺 DLL / 缺包都走同一条退路
        try:
            import resvg_py  # noqa: F401

            backend = "resvg"
        except ImportError:
            try:
                from svglib.svglib import svg2rlg  # noqa: F401

                backend = "svglib"
            except ImportError as exc:
                raise ImportError(
                    "SVG 转图需要 cairosvg / resvg-py / svglib 之一："
                    "pip install resvg-py（纯 wheel，不依赖系统 cairo）"
                ) from exc

    def _render(p: Path, dst: Path, fmt: str) -> None:
        if backend == "cairosvg":
            import cairosvg

            if fmt == "pdf":
                cairosvg.svg2pdf(url=str(p), write_to=str(dst))
                return
            cairosvg.svg2png(url=str(p), write_to=str(dst), dpi=int(dpi))
            if fmt in ("tiff", "tif", "jpg", "jpeg"):
                from PIL import Image

                Image.open(dst).convert("RGB").save(dst, dpi=(int(dpi), int(dpi)))
            return

        # PDF 走 reportlab 的矢量后端，不需要 cairo；位图用 resvg 渲染
        # （Windows 上 cairosvg 常缺 DLL，reportlab 4 的 PM 后端又要 rlPyCairo，
        #  两者都依赖系统 cairo，故 PNG/TIFF 单独走 resvg）。
        if fmt == "pdf":
            from reportlab.graphics import renderPDF
            from svglib.svglib import svg2rlg

            drawing = svg2rlg(str(p))
            if drawing is None:
                raise ValueError("svglib 解析失败")
            renderPDF.drawToFile(drawing, str(dst))
            return

        if backend != "resvg":
            raise RuntimeError(
                "当前只有 svglib，能出 PDF 但不能出位图；请 pip install resvg-py")

        import resvg_py

        png = resvg_py.svg_to_bytes(svg_path=str(p), dpi=float(dpi))
        if fmt in ("png",):
            dst.write_bytes(png)
        else:
            from PIL import Image

            import io as _io

            img = Image.open(_io.BytesIO(png)).convert("RGB")
            img.save(dst, dpi=(int(dpi), int(dpi)))

    for p in iter_files(src_root, {".svg"}):
        try:
            base = mirror_path(p, src_root, out_root).with_suffix("")
            base.parent.mkdir(parents=True, exist_ok=True)
            for fmt in fmts:
                dst = base.with_suffix(f".{fmt}")
                _render(p, dst, fmt)
                t.ok(p, dst)
        except Exception as exc:  # noqa: BLE001
            t.fail(p, exc)
    return t.finish(note=f"后端 {backend}；DPI {dpi}；格式 {fmts}。")


# ---------------------------------------------------------------------------
# 2. 论文草稿
# ---------------------------------------------------------------------------
@register(
    "gen_paper", "生成论文草稿", "misc",
    "读取方案目录下的 config.yaml、结果表格和图片，结合模板自动生成 Paper.md 草稿。",
    params=[
        {"key": "project_dir", "label": "方案目录", "type": "dir", "required": True},
        {"key": "output_dir", "label": "输出目录", "type": "dir", "required": True},
        {"key": "title", "label": "标题(空=取目录名)", "type": "text", "default": ""},
        {"key": "journal", "label": "目标期刊(可空)", "type": "text", "default": ""},
    ],
    needs=("tabulate",),
    note="只做「结构 + 已有结果」的拼装：方法与结论留显式 TODO，不自动编造论断。",
)
def gen_paper(project_dir: str, output_dir: str, title: str = "", journal: str = "",
              run=None):
    proj, out_root = Path(project_dir), Path(output_dir)
    if not proj.exists():
        raise FileNotFoundError(f"方案目录不存在：{proj}")
    out_root.mkdir(parents=True, exist_ok=True)
    t = ToolRun("生成论文草稿", run, tool="gen_paper")

    meta: dict = {}
    for name in ("config.yaml", "config.yml"):
        cfg = proj / name
        if cfg.exists():
            try:
                import yaml

                meta = yaml.safe_load(cfg.read_text(encoding="utf-8")) or {}
                t.ok(cfg, out_root)
            except Exception as exc:  # noqa: BLE001
                t.fail(cfg, exc)

    tables = iter_files(proj, {".csv", ".xlsx"})
    # 旧版工作台将本地演示的训练集、验证集保存在方案内。
    tables = [p for p in tables if p.parent != proj / "demo_split"]
    figures = iter_files(proj, {".png", ".jpg", ".jpeg", ".pdf", ".svg"})
    metrics_files = [p for p in proj.rglob("metrics.json")]

    title = title or meta.get("title") or proj.name
    lines = [f"# {title}", ""]
    if journal:
        lines += [f"> 目标期刊：{journal}", ""]
    lines += ["## Abstract", "",
              "**Background** TODO：一句话说明临床缺口。", "",
              "**Methods** TODO：设计、样本量、主要终点。", "",
              "**Results** TODO：主要指标与 95%CI。", "",
              "**Conclusions** TODO：与现有证据的关系。", ""]

    lines += ["## 1 Introduction", "", "TODO：三段漏斗（临床问题 → 现有方法局限 → 本研究）。", ""]
    lines += ["## 2 Methods", ""]
    if meta:
        lines.append("```yaml")
        lines.append(str(meta)[:1200])
        lines.append("```")
        lines.append("")
    lines += ["TODO：纳排标准、影像采集参数、分割与特征提取、统计方法与软件版本。", ""]

    lines += ["## 3 Results", ""]
    if tables:
        lines += ["### 3.1 结果表", ""]
        for p in tables[:8]:
            lines.append(f"- `{p.relative_to(proj)}`")
            if p.suffix == ".csv":
                try:
                    df = pd.read_csv(p, nrows=6)
                    lines += ["", df.to_markdown(index=False), ""]
                except Exception:  # noqa: BLE001
                    lines.append("")
        lines.append("")
    if figures:
        lines += ["### 3.2 图", ""]
        for p in figures[:8]:
            lines.append(f"![{stem_of(p)}]({p.relative_to(proj)})")
            lines.append("")
    else:
        lines += ["TODO：补充主图与补充图。", ""]

    if metrics_files:
        rows = []
        import json as _json

        for p in metrics_files[:20]:
            try:
                blob = _json.loads(p.read_text(encoding="utf-8"))
                met = {k: v for k, v in (blob.get("metrics") or {}).items()
                       if isinstance(v, (int, float))}
                if met:
                    rows.append({"run": blob.get("name", p.parent.name), **met})
            except Exception:  # noqa: BLE001
                continue
        if rows:
            lines += ["### 3.3 关键指标", "", pd.DataFrame(rows).to_markdown(index=False), ""]

    lines += ["## 4 Discussion", "",
              "TODO：主要发现 → 与文献比较 → 机制解释 → 局限性（必须写）。", "",
              "## 5 Conclusion", "", "TODO：一句话结论，避免超出数据支持范围。", "",
              "## References", "", "TODO：按目标期刊格式补齐，标注 PMID/DOI。", ""]

    dst = out_root / "Paper.md"
    dst.write_text("\n".join(lines), encoding="utf-8")
    t.res.add_metric("引用表格", len(tables))
    t.res.add_metric("引用图", len(figures))
    t.res.add_metric("TODO 数", sum(1 for ln in lines if "TODO" in ln))
    t.ok(proj, dst)
    return t.finish(note="草稿只拼装已有材料；方法与结论需人工撰写，禁止直接投稿。")
