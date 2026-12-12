"""功能对照（parity）：HuangSir 212 条功能账本 → kunai_std 的处置结论。

为什么需要这张表
--------------
"把 HuangSir 的功能迁移过来"最常见的失败是"看起来都迁了，一问哪个能用说不清"。
本模块把 HuangSir 官方账本（``docs/LINUX_FUNCTION_LEDGER.md``，212 条）逐条映射到
kunai_std 的具体入口，并给出四种处置之一：

| 处置 | 含义 |
|------|------|
| 已迁移 | 本库有等价实现，可直接用 |
| 等价替代 | 用 kunai_std 的其他能力线实现（如统计走 stats） |
| 部分迁移 | 核心可用，但有关键子能力缺（写明缺什么） |
| 不迁移 | 与影像组学无关或依赖外部商业/授权组件（写明原因） |

账本本身来自 HuangSir 的 Linux 发行包，其状态（未实现/已合并/已验证）原样保留，
便于对照"对方也没做"的部分——那不是迁移缺口，是对方的能力缺口。
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path

LEDGER = Path(__file__).parent / "data" / "huangsir_ledger.json"

#: 处置取值
MIGRATED = "已迁移"
EQUIVALENT = "等价替代"
PARTIAL = "部分迁移"
NOT_MIGRATED = "不迁移"

#: 精确到条目的处置（优先于族级规则）
EXPLICIT: dict[str, tuple[str, str, str]] = {
    "toolbox.image_convert": (MIGRATED, "radiomics.datasets.load_any/write_nifti",
                             "NIfTI/DICOM/图片读写自实现，无需 SimpleITK"),
    "toolbox.stats_workbench": (EQUIVALENT, "kunai_std.stats", "11 个统计方法 + 三线表 + Word/HTML"),
    "toolbox.tabular_ml": (EQUIVALENT, "kunai_std.ml", "划分/编码/筛选/建模/评价/解释全链"),
    "toolbox.research_plotting": (EQUIVALENT, "kunai_std.core.io.style + radiomics.tools",
                                  "期刊图风格（300dpi/无上右框）+ 特征热图/纹理图"),
    "toolbox.roi_regions": (MIGRATED, "radiomics.roi.multi_region", "按毫米定义瘤内/瘤周环，距离变换实现"),
    "toolbox.radiomics_texture_maps": (MIGRATED, "radiomics.tools.texture_map", "局部熵/对比度/均值三种纹理图"),
    "toolbox.image_batch_preprocess": (MIGRATED, "radiomics.preprocess.preprocess_case",
                                       "裁剪→重采样→归一化→去噪，顺序与 HuangSir 一致"),
    "toolbox.jpg_crop_anonymizer": (MIGRATED, "radiomics.tools.anonymize_file", "四角遮盖 + NIfTI/JPG 双通道"),
    "toolbox.multimodal_image_registration": (PARTIAL, "radiomics.preprocess.resample_like",
                                              "网格对齐已实现；刚性/形变配准需 SimpleITK，未迁移"),
    "toolbox.image_super_resolution": (PARTIAL, "radiomics.preprocess.super_resample",
                                       "bicubic 插值基线；AI 超分需其模型资源，未迁移"),
    "toolbox.itksnap_compatibility": (NOT_MIGRATED, "-", "外部软件（ITK-SNAP）兼容说明，非算法能力"),
    "toolbox.ctp_workbench": (NOT_MIGRATED, "-", "CTP 4D 灌注专用解析与动态 NIfTI，需其专用采集链"),
    "toolbox.public_database_hub": (EQUIVALENT, "kunai_std.llm.rag", "公共数据库资料检索走本地 RAG"),
    "toolbox.open_literature_assistant": (EQUIVALENT, "kunai_std.llm + agent", "文献问答走 RAG + 工具智能体"),
    "toolbox.literature_compilation": (EQUIVALENT, "kunai_std.llm.rag", "文献汇编=检索+摘要+引用"),
    "toolbox.protocol_planner": (EQUIVALENT, "kunai_std.agent.plan", "研究路线建议由提示模板+工具规划给出"),
    "workflow.survival.clinical_radiomics.beginner": (MIGRATED, "radiomics.pipeline.run_pipeline", "生存流水线（Cox+KM 分层+C-index）"),
    "workflow.classification.clinical_radiomics.beginner": (MIGRATED, "radiomics.pipeline.run_pipeline", "分类流水线（筛选→建模→校准/DCA）"),
}

FAMILY_RULES: dict[str, tuple[str, str, str]] = {
    "传统影像主流程": (MIGRATED, "radiomics.pipeline", "一键/引导/专家三种模式由 CLI 参数与配置替代"),
    "临床研究": (EQUIVALENT, "kunai_std.stats", "基线表/PSM/生存/预测模型均有实现"),
    "写作与 AI": (EQUIVALENT, "kunai_std.llm + prompts", "写作辅助走模板+RAG，需人工终审"),
    "机制与组学": (NOT_MIGRATED, "kunai 主仓 medbio/meddrug",
                   "单细胞/表观/代谢/网络药理超出影像组学范围，且需 WSI 与组学运行时；由主仓承接"),
    "身份与授权": (NOT_MIGRATED, "-", "商业授权与会员链，kunai 走开源+院内 API Key"),
    "安装与发布": (NOT_MIGRATED, "kunai 自有部署", "签名安装器/离线更新链不迁移，改用 sync+venv+systemd"),
    "数据交换与项目": (PARTIAL, "radiomics.table + Result.run_dir",
                       "项目=目录、结果=run 目录；接续码/跨机迁移未实现"),
}

#: 高级影像按关键词细分
ADVANCED_RULES: list[tuple[str, tuple[str, str, str]]] = [
    ("clinical_habitat", (MIGRATED, "radiomics.roi.habitat_partition", "ROI 内强度 k-means 生境分区 + 体积/占比统计")),
    ("clinical_radiomics_dl", (PARTIAL, "kunai_std.dl", "DL 训练/特征/推理已具备；与组学的特征级融合需按方案接线")),
    ("multimodal_fusion", (PARTIAL, "kunai_std.dl.extract_features + radiomics.table",
                           "特征级融合可用；影像级融合依赖配准（未迁移）")),
    ("clinical_he", (NOT_MIGRATED, "-", "HE/WSI 需切片读取器与病理基础模型，属主仓 meddl/病理线")),
    ("clinical_report", (PARTIAL, "kunai_std.llm.rag", "报告文本结构化走 RAG；transformer 报告抽取未迁移")),
    ("digital_twin", (NOT_MIGRATED, "-", "数字孪生需时序随访建模与专用数据，未迁移")),
    ("model.", (PARTIAL, "kunai_std.dl.build_model", "resnet/densenet 等骨干已支持；官方权重与许可需自备")),
]


def load_ledger(path: str | Path | None = None) -> dict:
    p = Path(path) if path else LEDGER
    if not p.is_file():
        raise FileNotFoundError(f"功能账本不存在：{p}")
    return json.loads(p.read_text(encoding="utf-8"))


def classify(item: dict) -> tuple[str, str, str]:
    """返回 (处置, kunai_std 入口, 说明)。"""
    ident = item["id"]
    if ident in EXPLICIT:
        return EXPLICIT[ident]
    family = item.get("family") or ""
    if family == "普通工具箱":
        if ident.startswith("format."):
            return MIGRATED, "radiomics.datasets", "图像格式转换：NIfTI/NRRD/DICOM/JPG 读写"
        if item.get("status") == "未实现":
            return PARTIAL, "-", "HuangSir Linux 版本身未实现，kunai 侧亦未提供该格式的专门解析"
    if family == "高级影像":
        for key, rule in ADVANCED_RULES:
            if key in ident:
                return rule
        return PARTIAL, "kunai_std.dl", "高级影像路线：DL 能力具备，具体路线待接线"
    if family in FAMILY_RULES:
        return FAMILY_RULES[family]
    return NOT_MIGRATED, "-", "未分类条目"


def table() -> list[dict]:
    """逐条结果（供 Markdown 与 JSON 输出）。"""
    out = []
    for item in load_ledger()["items"]:
        disp, entry, note = classify(item)
        out.append({**item, "disposition": disp, "entry": entry, "note": note})
    return out


def coverage() -> dict:
    """按功能族统计处置分布，并给总体覆盖率。"""
    rows = table()
    by_family: dict[str, Counter] = defaultdict(Counter)
    for r in rows:
        by_family[r["family"]][r["disposition"]] += 1
    total = len(rows)
    usable = sum(1 for r in rows if r["disposition"] in (MIGRATED, EQUIVALENT))
    # HuangSir 自己在 Linux 版"已实现"的条目（已合并/已实现待验/已验证）才算真实基线。
    # 身份授权与安装发布属商业基础设施，不计入"功能迁移"分母（单列说明）。
    non_functional = {"身份与授权", "安装与发布"}
    implemented_all = [r for r in rows if r["status"] in {"已合并", "已实现待验", "已验证"}]
    implemented = [r for r in implemented_all if r["family"] not in non_functional]
    usable_impl = sum(1 for r in implemented if r["disposition"] in (MIGRATED, EQUIVALENT))
    summary = {
        "total": total,
        "by_family": {k: dict(v) for k, v in by_family.items()},
        "disposition_total": dict(Counter(r["disposition"] for r in rows)),
        "usable_ratio": round(usable / total, 3) if total else 0.0,
        "huangsir_implemented": len(implemented),
        "huangsir_implemented_infra": len(implemented_all) - len(implemented),
        "usable_of_implemented": round(usable_impl / len(implemented), 3) if implemented else 0.0,
        "not_migrated_unimplemented": sum(
            1 for r in rows if r["status"] == "未实现" and r["disposition"] == NOT_MIGRATED
        ),
        "huangsir_status": dict(Counter(r["status"] for r in rows)),
    }
    return summary


def write_markdown(path: str | Path | None = None) -> Path:
    """生成对照表 Markdown（按功能族分组）。"""
    rows = table()
    cov = coverage()
    out = Path(path) if path else Path(__file__).parent.parent / "docs" / "PARITY_HUANGSIR.md"
    out.parent.mkdir(parents=True, exist_ok=True)

    lines = [
        "# HuangSir 功能迁移对照表",
        "",
        f"来源：`{load_ledger().get('source', 'HuangSir Linux 0.6.21-r41')}`（212 条）",
        "",
        "处置说明：**已迁移**=本库有等价实现；**等价替代**=用其他能力线实现；"
        "**部分迁移**=核心可用但有缺口；**不迁移**=无关或依赖外部商业组件。",
        "",
        "## 总体",
        "",
        f"- 条目总数：{cov['total']}",
        f"- 可直接使用（已迁移+等价替代）：{cov['disposition_total'].get(MIGRATED, 0) + cov['disposition_total'].get(EQUIVALENT, 0)}"
        f"（占全部 {cov['usable_ratio']:.0%}）",
        f"- **HuangSir Linux 版已实现的 {cov['huangsir_implemented']} 条中，本库可直接使用 "
        f"{cov['usable_of_implemented']:.0%}**（其余为部分迁移：写明缺口）",
        f"- 另有 {cov['huangsir_implemented_infra']} 条属身份授权/安装发布（商业基础设施，不属算法迁移）",
        f"- 未迁移且 HuangSir 本身亦未实现：{cov['not_migrated_unimplemented']} 条（不是迁移缺口）",
        f"- 处置分布：{cov['disposition_total']}",
        f"- HuangSir 原状态：{cov['huangsir_status']}",
        "",
    ]
    for family, counts in cov["by_family"].items():
        sub = [r for r in rows if r["family"] == family]
        lines += [f"## {family}（{len(sub)} 条）", "", f"处置分布：{counts}", "",
                  "| 条目 | 名称 | 原状态 | 处置 | kunai_std 入口 | 说明 |",
                  "|---|---|---|---|---|---|"]
        for r in sub:
            lines.append(
                f"| `{r['id']}` | {r['name']} | {r['status']} | {r['disposition']} | "
                f"`{r['entry']}` | {r['note']} |"
            )
        lines.append("")
    out.write_text("\n".join(lines), encoding="utf-8")
    return out


def summary_text() -> str:
    cov = coverage()
    parts = [f"{cov['total']} 条功能："]
    for k, v in cov["disposition_total"].items():
        parts.append(f"{k} {v}")
    parts.append(
        f"全部条目可直接使用 {cov['usable_ratio']:.0%}；"
        f"HuangSir 已实现的 {cov['huangsir_implemented']} 条中可用 "
        f"{cov['usable_of_implemented']:.0%}"
    )
    return "，".join(parts)
