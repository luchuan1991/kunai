"""报告导出（medreport：ReportModel → HTML / Word）测试。"""

import json
import sys
from pathlib import Path

import pandas as pd
import pytest

from app.config import package_paths

# 注入 packages 入口，使 medreport 可 import（与 report_service 同源）
for _p in package_paths():
    if _p not in sys.path:
        sys.path.insert(0, _p)

from medreport import assemble_report, render_docx, render_html  # noqa: E402


def _make_run(out_dir: Path, task_id: str = "logistic") -> tuple[dict, dict]:
    out_dir.mkdir(parents=True, exist_ok=True)
    pd.DataFrame({
        "variable": ["age", "bmi"],
        "OR": [1.25, 0.91],
        "p": [0.01, 0.03],
    }).to_excel(out_dir / "logistic_or.xlsx", index=False, engine="openpyxl")
    (out_dir / "forest_plot.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 40)

    manifest = {
        "status": "completed", "task_id": "run123", "analysis_task": task_id,
        "created_at": 1700000000.0, "elapsed": 1.2,
        "params": {"outcome": "label", "features": ["age", "bmi"]},
        "artifacts": [
            {"name": "forest_plot.png", "kind": "image", "url": "/x", "size": 48},
            {"name": "logistic_or.xlsx", "kind": "table", "url": "/x", "size": 100},
        ],
    }
    prov = {
        "schema": "kunai.analysis.provenance.v1",
        "input": {"rows": 200, "fingerprint": "f" * 64, "sha256": "d" * 64},
        "runtime": {"python": "3.13.12", "libs": {"pandas": "2.0.0"}},
        "artifacts": [{"name": "forest_plot.png", "sha256": "a" * 64}],
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
    (out_dir / "provenance.json").write_text(json.dumps(prov, ensure_ascii=False), encoding="utf-8")
    return manifest, prov


def test_assemble_six_sections(tmp_path):
    manifest, prov = _make_run(tmp_path)
    task_meta = {"label": "逻辑回归 OR", "desc": "单因素+多因素逻辑回归"}
    model = assemble_report(manifest, tmp_path, task_meta, prov)
    kinds = [s.kind for s in model.sections]
    assert kinds == ["meta", "method", "figures", "tables", "conclusion", "reproducibility"]
    assert model.sections[2].figures, "结果图段应有图"
    assert model.sections[3].tables, "结果表段应有表"
    # 结论为纯模板拼装（含样本量 + 图表数）
    assert "N=200" in model.sections[4].paragraphs[0]


def test_render_html(tmp_path):
    manifest, prov = _make_run(tmp_path)
    model = assemble_report(manifest, tmp_path, {"label": "逻辑回归 OR"}, prov)
    html = render_html(model)
    assert "<table" in html
    assert "复现信息" in html
    assert "数据指纹" in html


def test_render_docx(tmp_path):
    pytest.importorskip("docx")
    from docx import Document

    manifest, prov = _make_run(tmp_path)
    model = assemble_report(manifest, tmp_path, {"label": "逻辑回归 OR"}, prov)
    path = render_docx(model, tmp_path / "report.docx")
    assert Path(path).is_file() and Path(path).stat().st_size > 0
    doc = Document(path)
    assert len(doc.paragraphs) > 0
    assert len(doc.tables) >= 1


def test_report_theme_fallback():
    from medreport.assemble import resolve_theme

    theme = resolve_theme("not_a_real_style", "not_a_real_palette")
    assert theme["styleId"]
    assert "profile" in theme and "fontFamily" in theme["profile"]
