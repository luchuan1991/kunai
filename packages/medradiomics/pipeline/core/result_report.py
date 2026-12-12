"""客户可读的「结果报告」策展 + 精简「排查日志」。

Pipeline 的输出目录是一个机器工作区：图是英文机器名、散落在 ``analysis/`` 与
``advanced_validation/`` 子目录，中间产物 JSON/CSV 又和图表混堆在顶层。客户点开
输出文件夹时无从下手，一次运行的原始日志更是高达数万行。

本模块在运行**成功收口后**追加两件产物，全部是**复制/新写、绝不改动机器产物**：

1. ``结果报告/``：把真实产出的图/表**复制**成中文编号命名的整洁视图
   （``图01_ROC曲线.png``、``表01_模型性能对比.csv`` …），再配一份 ``结果导读.md``
   逐条说明每张图表的含义与看法，并抬头给出关键指标。
2. ``排查日志.txt``：只记运行头、各阶段里程碑、全部警告/报错与成败结论——出问题时
   直接发这一份即可，原始完整日志仍保留供深挖。

红线：本模块只做文件/JSON 操作，**不导入 streamlit / frontend**；策展全程 best-effort，
任何异常都不得让一次已成功的运行被判失败。
"""

from __future__ import annotations

import json
import logging
import shutil
import warnings
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

REPORT_DIR_NAME = "结果报告"
FIGURE_DIR_NAME = "图"
TABLE_DIR_NAME = "表"
GUIDE_NAME = "结果导读.md"
FORMAL_REPORT_COPY_NAME = "正式报告.pdf"
TROUBLESHOOT_LOG_NAME = "排查日志.txt"
PROCESS_DIR_NAME = "中间过程文件"
PROCESS_GUIDE_NAME = "过程说明.md"

# 这些客户可读的策展产物**故意不列入** resilience 的派生允许清单：它们在完成
# checkpoint 之后才生成，若列为派生物会被「未登记派生产物」守卫在下次运行时挡住。
# 改由策展步骤每次成功运行时自行重建（rmtree+重写）保持自洽。
CURATED_PRODUCT_NAMES: Tuple[str, ...] = (
    REPORT_DIR_NAME,
    PROCESS_DIR_NAME,
    TROUBLESHOOT_LOG_NAME,
)


# ---------------------------------------------------------------------------
# 图表中央目录：机器文件（相对输出目录的路径）-> (中文名, 一句话说明)。
# 列表顺序即策展编号顺序；build 时只复制磁盘上真实存在的文件。
# ---------------------------------------------------------------------------
FIGURE_CATALOG: List[Tuple[str, str, str]] = [
    ("analysis/roc_curve.png", "ROC曲线", "模型整体区分能力；曲线越靠左上、AUC 越接近 1 越好。"),
    ("analysis/precision_recall_curve.png", "精确率-召回率曲线", "类别不平衡时衡量查准与查全的平衡。"),
    ("analysis/decision_curve.png", "决策曲线(DCA)", "不同决策阈值下的临床净获益，曲线越高越有临床价值。"),
    ("analysis/calibration_curve.png", "校准曲线", "预测概率与实际发生率的吻合度，越贴近对角线越准。"),
    ("analysis/confusion_matrix.png", "混淆矩阵", "预测类别与真实类别的对照，对角线为预测正确的数量。"),
    ("analysis/model_comparison.png", "多模型性能对比", "各候选模型的性能横向对比。"),
    ("analysis/model_comparison_calibration.png", "多模型校准对比", "各候选模型校准曲线的对比。"),
    ("analysis/model_comparison_dca.png", "多模型决策曲线对比", "各候选模型临床净获益的对比。"),
    ("analysis/nomogram.png", "列线图(Nomogram)", "把各变量换算成可读评分、估计结局概率的临床列线图。"),
    ("analysis/lasso_feature_selection.png", "LASSO特征筛选", "LASSO 按重要性收缩系数、筛出关键特征的过程。"),
    ("analysis/lasso_logistic_path.png", "LASSO系数路径", "随正则强度变化，各特征系数的收缩轨迹。"),
    ("analysis/lasso_logistic_cv.png", "LASSO交叉验证曲线", "用交叉验证选择最优正则强度 λ。"),
    ("analysis/lasso_cox_path.png", "LASSO-Cox系数路径", "生存模型下 LASSO 各特征系数的收缩轨迹。"),
    ("analysis/feature_selection_top_features.png", "关键特征排序", "对预测贡献最大的若干特征排序。"),
    ("analysis/feature_type_distribution.png", "特征类型分布", "入选特征按类别（形状/纹理/一阶等）的构成。"),
    ("analysis/feature_correlation_heatmap.png", "特征相关性热图", "特征两两相关程度，颜色越深相关越强。"),
    ("analysis/annotated_feature_cluster_heatmap.png", "特征聚类热图", "特征按相似度聚类后的表达模式。"),
    ("analysis/feature_matrix_heatmap.png", "特征矩阵热图", "样本×特征的整体数值分布概览。"),
    ("analysis/shap_summary.png", "SHAP特征重要性总览", "每个特征对预测的整体贡献与方向。"),
    ("analysis/shap_force.png", "SHAP单例力图", "单个样本各特征如何推高/拉低预测。"),
    ("analysis/shap_waterfall.png", "SHAP瀑布图", "单个样本预测的逐特征累积分解。"),
    ("analysis/radiomics_score_distribution.png", "影像组学评分分布", "不同结局组的 Radiomics 评分分布差异。"),
    ("analysis/radiomics_holdout_probability_distribution.png", "验证集预测概率分布", "留出验证集上各组的预测概率分布。"),
    ("analysis/km_curve.png", "KM生存曲线", "不同风险组的 Kaplan-Meier 生存曲线。"),
    ("analysis/km_risk_stratification.png", "风险分层生存曲线", "按风险评分分层后的生存差异。"),
    ("analysis/table_one.png", "基线特征表(图)", "两组基线特征对比的图版。"),
    ("analysis/cohort_flow.png", "队列纳排流程图", "样本从纳入到最终分析的筛选流程。"),
    ("advanced_validation/oof_roc_curve.png", "交叉验证ROC曲线", "交叉验证外样本(OOF)上的 ROC，反映真实泛化。"),
    ("advanced_validation/fold_performance.png", "各折性能", "交叉验证每一折的性能波动，看稳定性。"),
    ("advanced_validation/selection_stability.png", "特征选择稳定性", "多折下同一批特征被反复选中的稳定程度。"),
    ("advanced_validation/calibration_curve.png", "交叉验证校准曲线", "交叉验证下的校准表现。"),
    ("advanced_validation/decision_curve.png", "交叉验证决策曲线", "交叉验证下的临床净获益。"),
    ("advanced_validation/conformal_prediction.png", "一致性预测区间", "带覆盖保证的预测不确定性区间。"),
    ("analysis/deep_performance_dashboard.png", "深度模型性能面板", "深度学习分支的综合性能面板。"),
    ("analysis/deep_feature_diagnostics.png", "深度特征诊断", "深度特征的质量与分布诊断。"),
    ("analysis/deep_embedding_projection.png", "深度特征降维投影", "深度特征的二维降维可视化。"),
    ("analysis/deep_shap_explanation.png", "深度模型SHAP解释", "深度模型的特征贡献解释。"),
    ("analysis/pathology_score_distribution.png", "病理组学评分分布", "不同结局组的病理组学评分分布。"),
    ("analysis/pathology_feature_cluster_heatmap.png", "病理特征聚类热图", "病理组学特征的聚类表达模式。"),
]

# 表格：仅收录对客户有意义的汇总/结果表，跳过逐样本原始预测转储。
TABLE_CATALOG: List[Tuple[str, str, str]] = [
    ("analysis/model_comparison.csv", "模型性能对比表", "各候选模型的 AUC/准确率等指标。"),
    ("analysis/model_comparison_delong.csv", "模型显著性检验表(DeLong)", "模型间 AUC 差异的 DeLong 检验。"),
    ("analysis/selected_features.csv", "入选特征清单", "最终进入模型的特征及其系数/权重。"),
    ("analysis/radiomics_score_formula.csv", "影像组学评分公式", "Radiomics 评分的线性组合公式。"),
    ("analysis/calibration_hosmer_lemeshow.csv", "校准检验表(Hosmer-Lemeshow)", "校准优度的统计检验结果。"),
    ("analysis/cox_coefficients.csv", "Cox回归系数表", "生存模型各变量的风险比与系数。"),
    ("analysis/cox_ph_assumption.csv", "比例风险假设检验表", "Cox 模型 PH 假设的检验结果。"),
    ("analysis/km_risk_stratification.csv", "风险分层表", "各风险组的样本量与生存指标。"),
    ("analysis/risk_scores.csv", "风险评分表", "每个样本的风险评分。"),
    ("analysis/roc_curve.csv", "ROC曲线数据表", "ROC 曲线的坐标数据。"),
    ("analysis/decision_curve.csv", "决策曲线数据表", "DCA 曲线的坐标数据。"),
    ("analysis/calibration_curve.csv", "校准曲线数据表", "校准曲线的坐标数据。"),
    ("advanced_validation/fold_metrics.csv", "各折指标表", "交叉验证每一折的详细指标。"),
    ("advanced_validation/center_metrics.csv", "分中心指标表", "按中心/分组统计的性能指标。"),
    ("fusion_table.csv", "融合特征表", "临床与影像/深度特征融合后的建模输入表。"),
    ("features.csv", "全部影像组学特征矩阵", "提取到的全部影像组学特征（原始，体量较大）。"),
]

_FIGURE_KNOWN = {rel for rel, _, _ in FIGURE_CATALOG}
_FIGURE_SWEEP_DIRS = ("analysis", "advanced_validation")

# ---------------------------------------------------------------------------
# 中间过程文件：按流程阶段有序归档「能复现方法」的关键中间产物（复制、非破坏）。
# 每条 = (相对输出目录的机器文件, 阶段子目录, 复制后的中文名(含扩展名), 说明)。
# 大体积数据（预处理后影像等）**不**复制，只在过程说明里注明其在原目录的位置。
# ---------------------------------------------------------------------------
PROCESS_CATALOG: List[Tuple[str, str, str, str]] = [
    ("research_protocol.json", "01_研究方案", "研究方案.json", "本次运行锁定的研究方案与固定参数，是方法复现的总纲。"),
    ("pipeline_file_contracts.json", "01_研究方案", "产物文件契约.json", "本次运行声明的产物文件契约（用于校验完整性）。"),
    ("preflight_report.json", "02_数据预检", "数据预检报告.json", "输入质量预检：ID 对应、格式、几何、有限值与 ROI 的逐项核验。"),
    ("queue_manifest.json", "03_队列匹配", "队列匹配清单.json", "患者 ID × 影像 × ROI × 临床终点的匹配清单与统计。"),
    ("imaging_profile.json", "04_影像预处理", "影像模态画像.json", "自动识别的模态/序列画像与处理路由。"),
    ("channel_registry.json", "04_影像预处理", "序列通道登记表.json", "多序列/多通道的登记与对应关系。"),
    ("image_preprocess_config.json", "04_影像预处理", "预处理参数.json", "重采样/离散化/标准化等预处理参数。"),
    ("image_preprocess_request.json", "04_影像预处理", "预处理请求快照.json", "预处理执行请求的完整快照。"),
    ("feature_extraction_parameters.json", "05_特征提取", "特征提取参数.json", "影像组学特征提取参数（IBSI 对齐）。"),
    ("feature_extraction_summary.json", "05_特征提取", "特征提取摘要.json", "特征提取过程与产出的摘要。"),
    ("features.csv", "05_特征提取", "影像组学特征矩阵.csv", "提取到的全部影像组学特征（样本×特征）。"),
    ("deep_feature_summary.json", "05_特征提取", "深度特征摘要.json", "深度学习特征提取摘要（深度路线）。"),
    ("deep_features.csv", "05_特征提取", "深度特征矩阵.csv", "深度学习特征矩阵（深度路线）。"),
    ("habitat_feature_summary.json", "05_特征提取", "生境特征摘要.json", "生境特征提取摘要（生境路线）。"),
    ("habitat_features.csv", "05_特征提取", "生境特征矩阵.csv", "生境特征矩阵（生境路线）。"),
    ("he_feature_summary.json", "05_特征提取", "病理特征摘要.json", "HE 病理组学特征摘要（病理路线）。"),
    ("report_feature_summary.json", "05_特征提取", "报告特征摘要.json", "结构化报告特征摘要（报告路线）。"),
    ("fusion_summary.json", "06_特征融合", "特征融合摘要.json", "临床与影像/深度特征融合过程的摘要。"),
    ("fusion_table.csv", "06_特征融合", "融合特征表.csv", "融合后的建模输入表（进入建模的最终特征）。"),
    ("analysis/analysis_summary.json", "07_建模与验证", "建模评估摘要.json", "建模、内部验证与评估结果的结构化摘要。"),
    ("advanced_validation/advanced_validation_summary.json", "07_建模与验证", "交叉验证摘要.json", "交叉验证/稳定性评估的结构化摘要。"),
    ("formal_report/formal_report_summary.json", "07_建模与验证", "正式报告摘要.json", "正式报告的结构化摘要。"),
]

# 大体积、非「单文件方法说明」的中间数据：只在过程说明里指路，不复制。
_PROCESS_BULK_NOTES: List[Tuple[str, str]] = [
    ("image_preprocess/", "预处理后的逐例标准化影像（体量大，保留在原目录未复制）。"),
    ("queue_match/", "队列匹配的逐例中间产物（保留在原目录未复制）。"),
    ("analysis/", "建模阶段的全部图与数据表（客户可读版本已在 `结果报告/`）。"),
    ("advanced_validation/", "交叉验证阶段的全部逐折产物（保留在原目录）。"),
]

# 结果导读抬头想突出的关键指标（在 summary JSON 里浅层递归搜这些键）。
_HEADLINE_KEYS = {
    "auc": "AUC",
    "aucCi": "AUC 95%CI",
    "cIndex": "C-index",
    "c_index": "C-index",
    "accuracy": "准确率",
    "sensitivity": "敏感度",
    "specificity": "特异度",
    "sampleSize": "样本量",
    "matched": "匹配样本数",
    "positiveClass": "正类",
}


def _safe_read_json(path: Path) -> Dict[str, object]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _shallow_find(payload: object, keys: Dict[str, str], out: Dict[str, str], depth: int = 0) -> None:
    """在嵌套 dict 里浅层（<=3 层）找一批关键指标，只取第一次出现。"""

    if depth > 3 or not isinstance(payload, dict):
        return
    for key, value in payload.items():
        if key in keys and keys[key] not in out:
            if isinstance(value, (str, int, float)):
                out[keys[key]] = str(value)
        if isinstance(value, dict):
            _shallow_find(value, keys, out, depth + 1)


def _fmt_metric(value: str) -> str:
    """Round noisy float metrics (0.9135802469135802 -> 0.914) for readability."""

    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if number != number:  # NaN
        return str(value)
    if abs(number) < 1:
        return ("%.3f" % number).rstrip("0").rstrip(".")
    return ("%.4g" % number)


def _headline_metrics(output_dir: Path) -> Dict[str, str]:
    metrics: Dict[str, str] = {}
    for rel in (
        "analysis/analysis_summary.json",
        "formal_report/formal_report_summary.json",
        "fusion_summary.json",
    ):
        _shallow_find(_safe_read_json(output_dir / rel), _HEADLINE_KEYS, metrics)
    return metrics


def _copy_into(src: Path, dest_dir: Path, dest_name: str) -> bool:
    try:
        dest_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(str(src), str(dest_dir / dest_name))
        return True
    except OSError:
        return False


def _curate_figures(output_dir: Path, figure_dir: Path) -> List[Tuple[str, str]]:
    """把真实产出的图复制成中文编号名；返回 [(中文名, 说明)] 供导读。"""

    entries: List[Tuple[str, str]] = []
    index = 0
    for rel, name_zh, desc in FIGURE_CATALOG:
        src = output_dir / rel
        if not src.is_file():
            continue
        index += 1
        if _copy_into(src, figure_dir, "图%02d_%s.png" % (index, name_zh)):
            entries.append((name_zh, desc))
    # 兜底：任何已产出但未编目的图也一并收录，避免客户漏看。
    for sub in _FIGURE_SWEEP_DIRS:
        sub_dir = output_dir / sub
        if not sub_dir.is_dir():
            continue
        for png in sorted(sub_dir.glob("*.png")):
            rel = "%s/%s" % (sub, png.name)
            if rel in _FIGURE_KNOWN:
                continue
            index += 1
            stem = png.stem
            if _copy_into(png, figure_dir, "图%02d_%s.png" % (index, stem)):
                entries.append((stem, "（自动收录的产出图，未单独编写说明）"))
    return entries


def _curate_tables(output_dir: Path, table_dir: Path) -> List[Tuple[str, str]]:
    entries: List[Tuple[str, str]] = []
    index = 0
    for rel, name_zh, desc in TABLE_CATALOG:
        src = output_dir / rel
        if not src.is_file():
            continue
        index += 1
        if _copy_into(src, table_dir, "表%02d_%s.csv" % (index, name_zh)):
            entries.append((name_zh, desc))
    return entries


def _write_guide(
    guide_path: Path,
    header: Dict[str, str],
    metrics: Dict[str, str],
    figures: Sequence[Tuple[str, str]],
    tables: Sequence[Tuple[str, str]],
    has_pdf: bool,
) -> None:
    lines: List[str] = ["# 结果导读", ""]
    lines.append("> 这个文件夹是给你看的整洁结果。图在 `图/`、表在 `表/`，机器中间文件在上级目录，正常无需查看。")
    lines.append("")
    lines.append("## 本次分析")
    for label in ("任务", "工作流", "生成时间"):
        if header.get(label):
            lines.append("- %s：%s" % (label, header[label]))
    if metrics:
        lines.append("")
        lines.append("## 关键指标")
        for label, value in metrics.items():
            lines.append("- %s：%s" % (label, _fmt_metric(value)))
    if has_pdf:
        lines.append("")
        lines.append("完整正式报告见本文件夹内 `%s`。" % FORMAL_REPORT_COPY_NAME)
    lines.append("")
    lines.append("## 图清单（在 `图/` 目录）")
    if figures:
        lines.append("")
        lines.append("| 图 | 说明 |")
        lines.append("| --- | --- |")
        for idx, (name_zh, desc) in enumerate(figures, start=1):
            lines.append("| 图%02d_%s | %s |" % (idx, name_zh, desc))
    else:
        lines.append("")
        lines.append("（本次运行未产出图）")
    lines.append("")
    lines.append("## 表清单（在 `表/` 目录）")
    if tables:
        lines.append("")
        lines.append("| 表 | 说明 |")
        lines.append("| --- | --- |")
        for idx, (name_zh, desc) in enumerate(tables, start=1):
            lines.append("| 表%02d_%s | %s |" % (idx, name_zh, desc))
    else:
        lines.append("")
        lines.append("（本次运行未产出表）")
    lines.append("")
    lines.append("---")
    lines.append("运行若出问题，请把上级目录的 `%s` 发给技术支持排查。" % TROUBLESHOOT_LOG_NAME)
    lines.append("")
    guide_path.write_text("\n".join(lines), encoding="utf-8")


def build_result_report(
    output_dir: object,
    task_label: str = "",
    experiment_label: str = "",
) -> Dict[str, object]:
    """在 ``output_dir`` 下生成 ``结果报告/`` 客户可读视图（复制、非破坏）。

    全程 best-effort：任何一步失败都返回一个带 ``error`` 的结果，绝不抛出，
    以免让一次已成功的运行被判失败。
    """

    result: Dict[str, object] = {"created": False, "figures": 0, "tables": 0}
    try:
        root = Path(str(output_dir))
        report_dir = root / REPORT_DIR_NAME
        figure_dir = report_dir / FIGURE_DIR_NAME
        table_dir = report_dir / TABLE_DIR_NAME
        # Rebuild the curated view from scratch each successful run so a shorter
        # run never leaves a longer prior run's stale figures behind.  This folder
        # is deliberately NOT in the derived allow-list (it is written after the
        # completion checkpoint), so nothing else purges it — curation owns it.
        if report_dir.exists():
            shutil.rmtree(report_dir, ignore_errors=True)
        report_dir.mkdir(parents=True, exist_ok=True)

        figures = _curate_figures(root, figure_dir)
        tables = _curate_tables(root, table_dir)

        pdf_src = root / "formal_report" / "formal_report.pdf"
        has_pdf = pdf_src.is_file() and _copy_into(pdf_src, report_dir, FORMAL_REPORT_COPY_NAME)

        header = {
            "任务": str(task_label or ""),
            "工作流": str(experiment_label or ""),
            "生成时间": datetime.now().strftime("%Y-%m-%d %H:%M"),
        }
        _write_guide(
            report_dir / GUIDE_NAME,
            header,
            _headline_metrics(root),
            figures,
            tables,
            bool(has_pdf),
        )
        result.update(
            {
                "created": True,
                "figures": len(figures),
                "tables": len(tables),
                "hasPdf": bool(has_pdf),
                "reportDir": str(report_dir),
            }
        )
    except Exception as exc:  # noqa: BLE001 - 策展绝不能让成功的运行失败
        result["error"] = "%s: %s" % (exc.__class__.__name__, exc)
    return result


def _write_process_guide(
    guide_path: Path,
    grouped: "Dict[str, List[Tuple[str, str, str]]]",
    stage_order: Sequence[str],
) -> None:
    lines: List[str] = ["# 中间过程文件说明", ""]
    lines.append(
        "> 为符合科研严谨性，这里按流程阶段有序归档了「能复现方法」的关键中间文件"
        "（复制自机器产物，原始文件仍在上级目录，未改动）。每个文件都注明了它属于"
        "哪一步、代表什么。"
    )
    lines.append("")
    for stage in stage_order:
        entries = grouped.get(stage)
        if not entries:
            continue
        lines.append("## %s" % stage.split("_", 1)[-1])
        lines.append("")
        lines.append("| 文件 | 说明 |")
        lines.append("| --- | --- |")
        for copied_name, _src_name, desc in entries:
            lines.append("| %s/%s | %s |" % (stage, copied_name, desc))
        lines.append("")
    lines.append("## 未复制的大体积中间数据（在上级目录）")
    lines.append("")
    lines.append("| 位置 | 说明 |")
    lines.append("| --- | --- |")
    for rel, desc in _PROCESS_BULK_NOTES:
        lines.append("| ../%s | %s |" % (rel, desc))
    lines.append("")
    guide_path.write_text("\n".join(lines), encoding="utf-8")


def build_process_archive(output_dir: object) -> Dict[str, object]:
    """在 ``output_dir`` 下生成 ``中间过程文件/`` 有序归档（复制、非破坏、best-effort）。

    只复制「能复现方法」的关键中间文件，按流程阶段分子目录，并写一份过程说明。
    大体积数据不复制，只在说明里指路。任何异常都不抛出。
    """

    result: Dict[str, object] = {"created": False, "files": 0}
    try:
        root = Path(str(output_dir))
        process_dir = root / PROCESS_DIR_NAME
        # 与 结果报告/ 同理：写在完成 checkpoint 之后、不入派生白名单，故每次成功
        # 运行时整体重建，避免上一轮的陈旧中间文件残留。
        if process_dir.exists():
            shutil.rmtree(process_dir, ignore_errors=True)

        grouped: Dict[str, List[Tuple[str, str, str]]] = {}
        stage_order: List[str] = []
        copied = 0
        for rel, stage, copied_name, desc in PROCESS_CATALOG:
            src = root / rel
            if not src.is_file():
                continue
            if _copy_into(src, process_dir / stage, copied_name):
                grouped.setdefault(stage, [])
                if stage not in stage_order:
                    stage_order.append(stage)
                grouped[stage].append((copied_name, Path(rel).name, desc))
                copied += 1

        if copied == 0:
            # Nothing to archive (e.g. a route with no method files present).
            return result

        _write_process_guide(process_dir / PROCESS_GUIDE_NAME, grouped, stage_order)
        result.update({"created": True, "files": copied, "processDir": str(process_dir)})
    except Exception as exc:  # noqa: BLE001 - 归档绝不能让成功的运行失败
        result["error"] = "%s: %s" % (exc.__class__.__name__, exc)
    return result


# ---------------------------------------------------------------------------
# 精简排查日志
# ---------------------------------------------------------------------------
class RunJournal:
    """收集运行头/里程碑/警告/错误，最后写成一份几十行级的排查日志。"""

    _MAX_WARNINGS = 200
    _MAX_MILESTONES = 40

    def __init__(self, task_id: str = "", experiment_id: str = "") -> None:
        self.task_id = str(task_id or "")
        self.experiment_id = str(experiment_id or "")
        self.started_at = datetime.now()
        self.header: Dict[str, str] = {}
        self.milestones: List[Tuple[str, str]] = []
        self._last_phase: str = ""
        self._warnings: List[str] = []
        self._warning_seen: set = set()
        self.errors: List[str] = []
        self._log_handler: Optional[logging.Handler] = None
        self._prev_showwarning = None

    def set_header(self, **fields: object) -> None:
        for key, value in fields.items():
            if value not in (None, ""):
                self.header[str(key)] = str(value)

    def milestone(self, phase: str, message: str) -> None:
        # Collapse per-file progress spam: preflight calls this once per input
        # file (hundreds of "fingerprint (N/647)"). Only record a phase the first
        # time it appears in a consecutive run, and cap the total so the log stays
        # a concise "how far did it get" trace rather than a firehose.
        phase = str(phase)
        if phase == self._last_phase:
            return
        self._last_phase = phase
        if len(self.milestones) >= self._MAX_MILESTONES:
            return
        stamp = datetime.now().strftime("%H:%M:%S")
        self.milestones.append((stamp, "[%s] %s" % (phase, str(message))))

    def warn(self, message: str) -> None:
        text = " ".join(str(message).split())
        if not text or text in self._warning_seen:
            return
        if len(self._warnings) >= self._MAX_WARNINGS:
            return
        self._warning_seen.add(text)
        self._warnings.append(text)

    def error(self, message: str) -> None:
        text = str(message).strip()
        if text:
            self.errors.append(text)

    # -- 捕获 logging(WARNING+) 与 Python warnings，收进 journal --------------
    def install_capture(self) -> None:
        journal = self

        class _Handler(logging.Handler):
            def emit(self, record: logging.LogRecord) -> None:
                try:
                    journal.warn(record.getMessage())
                except Exception:  # noqa: BLE001
                    pass

        handler = _Handler(level=logging.WARNING)
        logging.getLogger().addHandler(handler)
        self._log_handler = handler

        self._prev_showwarning = warnings.showwarning

        def _show(message, category, filename, lineno, file=None, line=None):  # noqa: ANN001
            journal.warn("%s: %s" % (getattr(category, "__name__", "Warning"), message))

        warnings.showwarning = _show

    def remove_capture(self) -> None:
        if self._log_handler is not None:
            try:
                logging.getLogger().removeHandler(self._log_handler)
            except Exception:  # noqa: BLE001
                pass
            self._log_handler = None
        if self._prev_showwarning is not None:
            warnings.showwarning = self._prev_showwarning
            self._prev_showwarning = None

    def render(self, succeeded: bool) -> str:
        lines: List[str] = ["==== 运行排查日志 ===="]
        lines.append("开始时间：%s" % self.started_at.strftime("%Y-%m-%d %H:%M:%S"))
        lines.append("结束时间：%s" % datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        if self.task_id or self.experiment_id:
            lines.append("任务/工作流：%s / %s" % (self.task_id, self.experiment_id))
        for key, value in self.header.items():
            lines.append("%s：%s" % (key, value))
        lines.append("最终结果：%s" % ("成功" if succeeded else "失败"))
        lines.append("")
        lines.append("---- 各阶段里程碑 ----")
        if self.milestones:
            for stamp, text in self.milestones:
                lines.append("%s  %s" % (stamp, text))
        else:
            lines.append("（无）")
        lines.append("")
        lines.append("---- 警告 (%d) ----" % len(self._warnings))
        if self._warnings:
            lines.extend(self._warnings)
        else:
            lines.append("（无）")
        lines.append("")
        lines.append("---- 错误 ----")
        if self.errors:
            lines.extend(self.errors)
        else:
            lines.append("（无）")
        lines.append("")
        if succeeded:
            lines.append("运行成功。若结果异常，请连同本文件与 `%s/` 一起反馈。" % REPORT_DIR_NAME)
        else:
            lines.append("运行失败。请把本文件发给技术支持排查——上面的「错误」与「警告」即定位重点。")
        lines.append("")
        return "\n".join(lines)


def write_troubleshooting_log(output_dir: object, journal: RunJournal, succeeded: bool) -> Optional[str]:
    """把精简排查日志写到 ``<output>/排查日志.txt``。best-effort，失败返回 None。"""

    try:
        root = Path(str(output_dir))
        root.mkdir(parents=True, exist_ok=True)
        log_path = root / TROUBLESHOOT_LOG_NAME
        log_path.write_text(journal.render(bool(succeeded)), encoding="utf-8")
        return str(log_path)
    except Exception:  # noqa: BLE001
        return None
