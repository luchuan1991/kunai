"""报告组装：manifest + 分析产物 + provenance + 结论模板 → ReportModel。

纯确定性组装，无 LLM、无随机、无网络。复用 ``medtools/journal_style`` 的期刊主题
（style_by_id / palette_by_id）做 HTML CSS 与 Word 样式的统一来源；journal_style
不可用时回退到内置等价主题，保证报告导出永不因主题库缺失而失败。
"""

from __future__ import annotations

import importlib
import re
from pathlib import Path
from typing import Any, Optional

from .model import ReportFigure, ReportModel, ReportSection, ReportTable

# 与 webapp/app/config.py 的 REPORT_* 常量保持一致（medreport 保持零 webapp 依赖）。
DEFAULT_STYLE_ID = "clinical_report"
DEFAULT_PALETTE_ID = "rpt_word_report"
_MAX_TABLE_ROWS = 30

# 常见产物文件名 → 中文标签（best-effort 兜底；未命中则用文件名本身）。
_FIGURE_LABELS: dict[str, str] = {
    "forest_plot": "森林图",
    "roc_curve": "ROC 曲线",
    "calibration_curve": "校准曲线",
    "km_curve": "KM 生存曲线",
    "nomogram": "列线图（Nomogram）",
    "love_plot": "PSM Love 平衡图",
    "subgroup_forest": "亚组森林图",
    "pvalue_bar": "P 值条形图",
    "table_one": "基线特征图",
    "distribution_plot": "连续变量分布图",
    "qq_plot": "Q-Q 图",
    "feature_importance": "特征重要性图",
}
_TABLE_LABELS: dict[str, str] = {
    "logistic_or": "逻辑回归 OR 表",
    "cox_hr": "Cox 回归 HR 表",
    "km_results": "KM 生存结果表",
    "psm_balance": "PSM 平衡性检验表",
    "subgroup": "亚组分析表",
    "table1": "三线表 Table1",
    "descriptive_summary": "描述统计表",
    "hypothesis_results": "假设检验结果表",
    "feature_selection": "特征筛选结果表",
    "model_performance": "模型性能对比表",
    "predictions": "预测结果表",
    "evaluation_metrics": "模型评估指标表",
    "feature_importance_rank": "特征重要性排序表",
}

# 结论里想突出的关键指标：列名（归一化）→ 展示名。
_METRIC_KEYS = {
    "auc": "AUC", "c_index": "C-index", "cindex": "C-index",
    "or": "OR", "hr": "HR", "accuracy": "准确率",
    "sensitivity": "敏感度", "specificity": "特异度",
    "p": "P 值", "p_value": "P 值", "pvalue": "P 值", "p-value": "P 值",
}

_FALLBACK_THEME = {
    "styleId": DEFAULT_STYLE_ID, "styleLabel": "临床报告", "styleCode": "RPT",
    "paletteId": DEFAULT_PALETTE_ID, "paletteLabel": "报告蓝金", "paletteCode": "WRD",
    "colors": ["#274E70", "#5F8FAF", "#72946A", "#C7A247", "#A8545B"],
    "profile": {
        "fontFamily": "Microsoft YaHei", "fallbackFonts": ["Arial", "DejaVu Sans"],
        "baseFontSize": 10.5, "titleSize": 13.0, "ink": "#202728", "muted": "#6D7574",
        "background": "#FFFFFF", "accent": "#274E70",
    },
}


def _load_journal_style():
    """按候选导入路径加载 journal_style.presets（best-effort，失败返回 None）。"""
    for module_name in ("journal_style.presets", "medtools.journal_style.presets"):
        try:
            return importlib.import_module(module_name)
        except ImportError:
            continue
    return None


def resolve_theme(style_id: str = DEFAULT_STYLE_ID,
                  palette_id: str = DEFAULT_PALETTE_ID) -> dict[str, Any]:
    """解析期刊主题为渲染器可直接消费的 dict（style + palette + colors + profile）。"""
    presets = _load_journal_style()
    if presets is None:
        theme = dict(_FALLBACK_THEME)
        theme["styleId"] = style_id or DEFAULT_STYLE_ID
        theme["paletteId"] = palette_id or DEFAULT_PALETTE_ID
        return theme

    try:
        style = presets.style_by_id(style_id or DEFAULT_STYLE_ID)
        palette = presets.palette_by_id(style["id"], palette_id or "")
        profile = dict(style.get("profile", {}))
        # 保证渲染器依赖的关键 profile 键存在
        profile.setdefault("fontFamily", "Arial")
        profile.setdefault("titleSize", profile.get("baseFontSize", 10.5))
        profile.setdefault("ink", "#202728")
        profile.setdefault("muted", "#6D7574")
        profile.setdefault("background", "#FFFFFF")
        return {
            "styleId": style.get("id", DEFAULT_STYLE_ID),
            "styleLabel": style.get("label", ""),
            "styleCode": style.get("code", ""),
            "paletteId": palette.get("id", palette_id),
            "paletteLabel": palette.get("label", ""),
            "paletteCode": palette.get("code", ""),
            "colors": [str(c) for c in palette.get("colors", []) if str(c).strip()],
            "profile": profile,
        }
    except Exception:  # noqa: BLE001 - 主题解析失败时回退内置主题
        return dict(_FALLBACK_THEME)


def _humanize(stem: str) -> str:
    """把 snake_case 文件名转成可读中文（先查表，未命中回退原词）。"""
    return stem.replace("_", " ").strip() or stem


def _figure_caption(name: str) -> str:
    stem = Path(name).stem
    return _FIGURE_LABELS.get(stem, _humanize(stem))


def _table_caption(name: str) -> str:
    stem = Path(name).stem
    return _TABLE_LABELS.get(stem, _humanize(stem))


def _read_table(path: Path) -> tuple[list[str], list[list[Any]]]:
    """读 .xlsx/.csv 为 (columns, rows)，截断行数并清洗 NaN/None。"""
    columns: list[str] = []
    rows: list[list[Any]] = []
    try:
        import pandas as pd

        if path.suffix.lower() == ".csv":
            try:
                df = pd.read_csv(path, encoding="utf-8")
            except UnicodeDecodeError:
                df = pd.read_csv(path, encoding="gbk")
        else:
            df = pd.read_excel(path, engine="openpyxl")
        columns = [str(c) for c in df.columns]
        for _, row in df.head(_MAX_TABLE_ROWS).iterrows():
            cells: list[Any] = []
            for v in row.tolist():
                if pd.isna(v):
                    cells.append("")
                elif isinstance(v, (float, int)):
                    cells.append(v)
                else:
                    cells.append(str(v))
            rows.append(cells)
    except Exception:  # noqa: BLE001 - 单表读取失败不阻断整份报告
        columns, rows = [], []
    return columns, rows


def _extract_metrics(tables: list[ReportTable]) -> dict[str, str]:
    """从结果表里 best-effort 抽取 AUC/OR/HR/P 等关键指标（只取首个命中）。"""
    metrics: dict[str, str] = {}
    for table in tables:
        for col_idx, col in enumerate(table.columns):
            norm = re.sub(r"[\s_.\-()%/]+", "", str(col).lower())
            for key, label in _METRIC_KEYS.items():
                if label in metrics:
                    continue
                key_norm = re.sub(r"[\s_.\-]+", "", key)
                if key_norm and key_norm in norm:
                    for row in table.rows:
                        if col_idx < len(row) and row[col_idx] not in (None, ""):
                            metrics[label] = _fmt_metric(row[col_idx])
                            break
    return metrics


def _fmt_metric(value: Any) -> str:
    """把浮点指标格式化成可读短字符串（0.91358 → 0.914）。"""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if number != number:  # NaN
        return str(value)
    if abs(number) < 1 and abs(number) > 0:
        return ("%.3f" % number).rstrip("0").rstrip(".")
    return "%.4g" % number


def _format_param_value(value: Any) -> str:
    if isinstance(value, (list, tuple)):
        return "、".join(str(v) for v in value)
    return str(value)


class ReportAssembler:
    """把 manifest + 产物 + provenance 组装为 ReportModel。"""

    def assemble(
        self,
        manifest: dict[str, Any],
        out_dir: str | Path,
        task_meta: dict[str, Any],
        provenance: Optional[dict[str, Any]] = None,
        theme: Optional[dict[str, Any]] = None,
    ) -> ReportModel:
        out_dir = Path(out_dir)
        manifest = dict(manifest or {})
        provenance = dict(provenance or {})
        task_meta = dict(task_meta or {})

        style_id = str((theme or {}).get("styleId", DEFAULT_STYLE_ID) or DEFAULT_STYLE_ID)
        palette_id = str((theme or {}).get("paletteId", DEFAULT_PALETTE_ID) or DEFAULT_PALETTE_ID)
        resolved_theme = resolve_theme(style_id, palette_id)

        task_id = str(manifest.get("analysis_task") or manifest.get("task_id") or "")
        task_label = str(task_meta.get("label") or task_id or "分析任务")
        params = dict(manifest.get("params") or {})
        artifacts = list(manifest.get("artifacts") or [])
        run_id = str(manifest.get("task_id") or out_dir.name)
        created_at = _fmt_created(manifest.get("created_at"))
        elapsed = manifest.get("elapsed", 0.0)

        title = f"{task_label} · 分析报告"

        sections = [
            self._meta_section(task_label, run_id, created_at, elapsed),
            self._method_section(task_id, task_meta, params),
            self._figures_section(artifacts, out_dir),
            self._tables_section(artifacts, out_dir),
        ]

        tables = sections[3].tables
        metrics = _extract_metrics(tables)
        sections.append(self._conclusion_section(task_label, provenance, metrics,
                                                 len(sections[2].figures), len(tables)))
        sections.append(self._reproducibility_section(provenance, artifacts, out_dir))

        return ReportModel(
            title=title,
            meta={
                "task_id": task_id, "task_label": task_label, "run_id": run_id,
                "created_at": created_at, "elapsed": elapsed, "rows": _input_rows(provenance),
            },
            sections=sections,
            theme=resolved_theme,
        )

    # -- 六段结构 ----------------------------------------------------------
    def _meta_section(self, task_label: str, run_id: str, created_at: str,
                      elapsed: Any) -> ReportSection:
        paragraphs = [
            f"分析任务：{task_label}",
            f"运行编号：{run_id}",
            f"生成时间：{created_at}",
            f"耗时：{elapsed} 秒",
        ]
        return ReportSection(kind="meta", heading="一、报告信息", paragraphs=paragraphs)

    def _method_section(self, task_id: str, task_meta: dict[str, Any],
                        params: dict[str, Any]) -> ReportSection:
        desc = str(task_meta.get("desc") or "").strip()
        paragraphs = [desc] if desc else []
        if params:
            param_lines = [f"· {k}：{_format_param_value(v)}" for k, v in params.items()]
            paragraphs.append("分析参数：\n" + "\n".join(param_lines))
        else:
            paragraphs.append("分析参数：（未提供）")
        return ReportSection(kind="method", heading="二、分析方法", paragraphs=paragraphs)

    def _figures_section(self, artifacts: list[dict], out_dir: Path) -> ReportSection:
        figures: list[ReportFigure] = []
        index = 0
        for a in artifacts:
            if a.get("kind") != "image":
                continue
            name = str(a.get("name", ""))
            path = out_dir / name
            if not path.is_file():
                continue
            index += 1
            figures.append(ReportFigure(
                name=f"图{index:02d}_{_figure_caption(name)}",
                path=str(path), caption=_figure_caption(name),
            ))
        paragraphs = [] if figures else ["（本次运行未产出结果图）"]
        return ReportSection(kind="figures", heading="三、结果图",
                             paragraphs=paragraphs, figures=figures)

    def _tables_section(self, artifacts: list[dict], out_dir: Path) -> ReportSection:
        tables: list[ReportTable] = []
        index = 0
        for a in artifacts:
            if a.get("kind") != "table":
                continue
            name = str(a.get("name", ""))
            path = out_dir / name
            if not path.is_file():
                continue
            index += 1
            columns, rows = _read_table(path)
            tables.append(ReportTable(
                name=f"表{index:02d}_{_table_caption(name)}",
                columns=columns, rows=rows,
            ))
        paragraphs = [] if tables else ["（本次运行未产出结果表）"]
        return ReportSection(kind="tables", heading="四、结果表",
                             paragraphs=paragraphs, tables=tables)

    def _conclusion_section(self, task_label: str, provenance: dict[str, Any],
                            metrics: dict[str, str], n_figures: int,
                            n_tables: int) -> ReportSection:
        rows = _input_rows(provenance)
        base = f"本次 {task_label} 分析完成，样本量 N={rows}，共产出 {n_figures} 张图、{n_tables} 张表。"
        if metrics:
            metric_parts = [f"{k}={v}" for k, v in metrics.items()]
            base += "关键指标：" + "，".join(metric_parts) + "。"
        return ReportSection(kind="conclusion", heading="五、结论", paragraphs=[base])

    def _reproducibility_section(self, provenance: dict[str, Any],
                                 artifacts: list[dict], out_dir: Path) -> ReportSection:
        paragraphs: list[str] = []
        inp = provenance.get("input") or {}
        runtime = provenance.get("runtime") or {}
        if inp.get("fingerprint"):
            paragraphs.append(f"数据指纹：{inp['fingerprint']}")
        if inp.get("sha256"):
            paragraphs.append(f"输入文件 SHA-256：{inp['sha256']}")
        if runtime.get("python"):
            paragraphs.append(f"运行 Python：{runtime['python']}")
        libs = runtime.get("libs") or {}
        if libs:
            paragraphs.append("依赖版本：" + "，".join(f"{k} {v}" for k, v in sorted(libs.items())))

        # 产物校验：列出每个产物的 SHA-256（前 12 位）用于复核
        prov_artifacts = provenance.get("artifacts") or []
        hash_by_name = {a.get("name"): a.get("sha256", "") for a in prov_artifacts}
        hash_lines = []
        for a in artifacts:
            name = str(a.get("name", ""))
            digest = hash_by_name.get(name, "")
            hash_lines.append(f"· {name}：{digest[:12] if digest else '—'}")
        if hash_lines:
            paragraphs.append("产物校验（SHA-256 前 12 位）：\n" + "\n".join(hash_lines))
        if not paragraphs:
            paragraphs = ["（无可复现信息）"]
        return ReportSection(kind="reproducibility", heading="六、复现信息",
                             paragraphs=paragraphs)


def _fmt_created(created_at: Any) -> str:
    if not created_at:
        return ""
    try:
        import datetime as _dt
        return _dt.datetime.fromtimestamp(float(created_at)).strftime("%Y-%m-%d %H:%M:%S")
    except (TypeError, ValueError, OSError):
        return str(created_at)


def _input_rows(provenance: dict[str, Any]) -> Any:
    inp = provenance.get("input") or {}
    return inp.get("rows", "—")


def assemble_report(
    manifest: dict[str, Any],
    out_dir: str | Path,
    task_meta: dict[str, Any],
    provenance: Optional[dict[str, Any]] = None,
    theme: Optional[dict[str, Any]] = None,
) -> ReportModel:
    """便捷入口：等价于 ``ReportAssembler().assemble(...)``。"""
    return ReportAssembler().assemble(manifest, out_dir, task_meta, provenance, theme)
