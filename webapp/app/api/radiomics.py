"""影像组学工作台 API 路由。

kunai 影像组学工作台（算法实现在 `packages/medradiomics/`）：
六条研究路线、三工作台模式（一键/引导/专家）、期刊风格选择器、任务配置向导与 CLI 生成。

- GET  /api/radiomics      : 影像组学工作台概览（路线/工作台/期刊风格/参数域）
- POST /api/radiomics/cli  : 根据（任务+路线+工作台+输入+参数）生成可执行 CLI 命令
"""
from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter(prefix="/api", tags=["radiomics"])

# 六条研究路线
ROUTES: list[dict] = [
    {
        "experiment": "clinical_radiomics", "label": "临床 + Radiomics", "code": "SURV-RAD",
        "tiers": ["Free"], "compute": "cpu",
        "summary": "临床变量与影像组学特征融合，完成生存风险分层。",
        "stages": ["队列匹配", "特征提取", "临床 + Radiomics 融合", "Cox 建模", "风险分层", "报告输出"],
        "solutions": [1, 2, 3],
        "sol_labels": ["传统组学-单中心", "多中心验证", "瘤内瘤周"],
    },
    {
        "experiment": "clinical_radiomics_dl", "label": "临床 + Radiomics + Deep Learning", "code": "SURV-FUSION",
        "tiers": ["Free", "VIP"], "compute": "gpu",
        "summary": "临床变量、影像组学特征与深度学习特征融合建模（走 2 号机 GPU）。",
        "stages": ["队列匹配", "双路特征", "深度特征", "特征融合", "生存模型", "报告输出"],
        "solutions": [5, 11, 12],
        "sol_labels": ["深度学习-迁移学习", "组学+DL 融合", "3D 深度组学融合"],
    },
    {
        "experiment": "clinical_habitat", "label": "临床 + 生境", "code": "SURV-HAB",
        "tiers": ["Free", "VIP"], "compute": "cpu",
        "summary": "临床变量与肿瘤生境分区特征融合，完成生存预测。",
        "stages": ["队列匹配", "生境分区", "区域特征", "临床 + 生境融合", "生存建模", "报告输出"],
        "solutions": [17, 21],
        "sol_labels": ["生境分析", "生境区域对比"],
    },
    {
        "experiment": "clinical_he", "label": "临床 + HE 病理组学", "code": "SURV-HE",
        "tiers": ["Free", "VIP"], "compute": "gpu",
        "summary": "HE 全切片病理表征 + 临床融合 + Cox 生存建模（走 2 号机 GPU）。",
        "stages": ["队列与 WSI 质控", "双轨病理表征", "临床 + 病理融合", "生存特征筛选", "Cox 建模", "能力边界"],
        "solutions": [16, 19, 30, 31],
        "sol_labels": ["病理弱监督", "病理多分类", "弱vs有监督", "Transformer 融合"],
    },
    {
        "experiment": "clinical_report", "label": "临床 + 报告", "code": "SURV-RPT",
        "tiers": ["Free", "VIP"], "compute": "gpu",
        "summary": "影像报告、临床病例文本与临床变量结构化融合，完成预后风险研究。",
        "stages": ["报告队列", "文本结构化", "证据特征", "特征融合", "预后模型", "报告输出"],
        "solutions": [33],
        "sol_labels": ["文本-临床"],
    },
    {
        "experiment": "digital_twin", "label": "数字孪生", "code": "SURV-TWIN",
        "tiers": ["VIP"], "compute": "cpu",
        "summary": "缺失感知相似网络 + 纵向轨迹 + 反事实疗效 AIPW。",
        "stages": ["缺失图谱", "患者近邻", "纵向轨迹", "反事实 AIPW", "成熟度门"],
        "solutions": [],
        "sol_labels": ["对应 medcausal(AIPW) + meduncertainty + medbio 能力，无独立 sol"],
    },
]

# 三工作台模式（policy 来自原 product/pipeline_workspaces/*/policy.py）
WORKSPACES: list[dict] = [
    {
        "id": "one_click", "code": "AUTO", "label": "一键工作台", "icon": "⚡",
        "automation_percent": 92, "parameter_policy": "locked",
        "desc": "只填 Clinic / Image / Mask 三个入口路径，一键跑完默认研究方案（K=4 生境、锁定参数）。适合快速出结果。",
        "audience": "零基础 / 快速验证",
    },
    {
        "id": "guided", "code": "GUIDE", "label": "引导工作台", "icon": "🧭",
        "automation_percent": 64, "parameter_policy": "guided",
        "desc": "逐步引导：选路线 → 填输入 → 选期刊风格 → 审阅结果，关键节点（模型/验证策略/图像风格）可调。适合教学与规范流程。",
        "audience": "教学 / 规范科研",
    },
    {
        "id": "expert", "code": "DIY", "label": "专家工作台", "icon": "🎛️",
        "automation_percent": 28, "parameter_policy": "full",
        "desc": "开放真实运行参数（生境 K 值、训练模板、批次策略），并受范围/组合/样本量/资源/因果条件安全墙约束。",
        "audience": "有经验研究者",
    },
]

# 期刊风格（与 packages/medtools/journal_style 一致）
JOURNAL_STYLES: list[dict] = [
    {"id": "radiology_series", "label": "Radiology 系列", "code": "RAD", "caption": "影像诊断 · ROC / KM / 热图"},
    {"id": "nature_series", "label": "Nature 系列", "code": "NTR", "caption": "极简版式 · 多面板 / 机制图"},
    {"id": "npj_series", "label": "npj 系列", "code": "NPJ", "caption": "数字医学 · AI / 模型比较"},
    {"id": "lancet_series", "label": "The Lancet 系列", "code": "LCT", "caption": "临床结局 · KM / 森林图"},
    {"id": "clinical_report", "label": "临床报告", "code": "RPT", "caption": "大字清晰 · 汇报 / 屏幕"},
    {"id": "jama_series", "label": "JAMA 系列", "code": "JMA", "caption": "医学统计 · 校准 / DCA"},
]

# 任务定义：任务 → 路线的输入/结果
TASKS: list[dict] = [
    {
        "id": "survival", "label": "生存任务", "subtitle": "OS / PFS / DFS", "outcome": "Cox · KM · C-index",
        "experiments": {
            "clinical_radiomics": {
                "inputs": [
                    {"key": "clinical", "title": "临床表格", "caption": "Excel / CSV", "mode": "file"},
                    {"key": "image", "title": "Image 路径", "caption": "影像文件夹", "mode": "both"},
                    {"key": "mask", "title": "Mask 路径", "caption": "Mask 文件夹", "mode": "both"},
                    {"key": "output", "title": "输出文件夹", "caption": "特征表 / 模型 / 图表", "mode": "output"},
                ],
                "results": ["features.csv", "fusion_table.csv", "analysis/cox_model.pkl", "analysis/km_risk_stratification.png", "formal_report/formal_report.pdf"],
            },
            "clinical_radiomics_dl": {
                "inputs": [
                    {"key": "clinical", "title": "临床表格", "caption": "Excel / CSV", "mode": "file"},
                    {"key": "image", "title": "Image 路径", "caption": "影像文件夹", "mode": "both"},
                    {"key": "mask", "title": "Mask 路径", "caption": "Mask 文件夹", "mode": "both"},
                    {"key": "deep", "title": "Deep Learning 路径", "caption": "模型或深度特征", "mode": "both"},
                    {"key": "output", "title": "输出文件夹", "caption": "融合结果", "mode": "output"},
                ],
            },
            "clinical_habitat": {
                "inputs": [
                    {"key": "clinical", "title": "临床表格", "caption": "Excel / CSV", "mode": "file"},
                    {"key": "image", "title": "Image 路径", "caption": "多序列影像", "mode": "both"},
                    {"key": "mask", "title": "Mask 路径", "caption": "肿瘤 Mask", "mode": "both"},
                    {"key": "habitat", "title": "生境路径", "caption": "分区图或配置", "mode": "both"},
                    {"key": "output", "title": "输出文件夹", "caption": "生境结果", "mode": "output"},
                ],
            },
            "clinical_he": {
                "inputs": [
                    {"key": "clinical", "title": "临床表格", "caption": "Excel / CSV", "mode": "file"},
                    {"key": "he", "title": "HE 路径", "caption": "WSI 文件夹或 HE 特征表", "mode": "both"},
                    {"key": "output", "title": "输出文件夹", "caption": "HE 融合结果", "mode": "output"},
                ],
            },
            "clinical_report": {
                "inputs": [
                    {"key": "clinical", "title": "临床表格", "caption": "Excel / CSV", "mode": "file"},
                    {"key": "report", "title": "报告路径", "caption": "报告文件夹或报告特征表", "mode": "both"},
                    {"key": "output", "title": "输出文件夹", "caption": "报告 NLP 融合结果", "mode": "output"},
                ],
            },
            "digital_twin": {
                "inputs": [
                    {"key": "clinical", "title": "临床表格", "caption": "Excel / CSV", "mode": "file"},
                    {"key": "multimodal", "title": "多模态路径", "caption": "影像 / 病历 / 基因 / 蛋白特征表目录", "mode": "both"},
                    {"key": "output", "title": "输出文件夹", "caption": "数字孪生结果", "mode": "output"},
                ],
            },
        },
    },
    {
        "id": "classification", "label": "分类任务", "subtitle": "Binary / Multi-class", "outcome": "AUC · ROC · DCA",
        "experiments": {
            "clinical_radiomics": {
                "inputs": [
                    {"key": "clinical", "title": "临床表格", "caption": "含标签列", "mode": "file"},
                    {"key": "image", "title": "Image 路径", "caption": "影像文件夹", "mode": "both"},
                    {"key": "mask", "title": "Mask 路径", "caption": "Mask 文件夹", "mode": "both"},
                    {"key": "output", "title": "输出文件夹", "caption": "模型与图表", "mode": "output"},
                ],
            },
            "clinical_radiomics_dl": {
                "inputs": [
                    {"key": "clinical", "title": "临床表格", "caption": "含标签列", "mode": "file"},
                    {"key": "image", "title": "Image 路径", "caption": "影像文件夹", "mode": "both"},
                    {"key": "mask", "title": "Mask 路径", "caption": "Mask 文件夹", "mode": "both"},
                    {"key": "deep", "title": "Deep Learning 路径", "caption": "模型或深度特征", "mode": "both"},
                    {"key": "output", "title": "输出文件夹", "caption": "融合分类结果", "mode": "output"},
                ],
            },
            "clinical_habitat": {
                "inputs": [
                    {"key": "clinical", "title": "临床表格", "caption": "含标签列", "mode": "file"},
                    {"key": "image", "title": "Image 路径", "caption": "多序列影像", "mode": "both"},
                    {"key": "mask", "title": "Mask 路径", "caption": "肿瘤 Mask", "mode": "both"},
                    {"key": "habitat", "title": "生境路径", "caption": "分区图或配置", "mode": "both"},
                    {"key": "output", "title": "输出文件夹", "caption": "生境分类结果", "mode": "output"},
                ],
            },
            "clinical_he": {
                "inputs": [
                    {"key": "clinical", "title": "临床表格", "caption": "含标签列", "mode": "file"},
                    {"key": "he", "title": "HE 路径", "caption": "WSI 文件夹或 HE 特征表", "mode": "both"},
                    {"key": "output", "title": "输出文件夹", "caption": "HE 分类结果", "mode": "output"},
                ],
            },
            "clinical_report": {
                "inputs": [
                    {"key": "clinical", "title": "临床表格", "caption": "含标签列", "mode": "file"},
                    {"key": "report", "title": "报告路径", "caption": "报告文件夹或报告特征表", "mode": "both"},
                    {"key": "output", "title": "输出文件夹", "caption": "报告分类结果", "mode": "output"},
                ],
            },
            "digital_twin": {
                "inputs": [
                    {"key": "clinical", "title": "临床表格", "caption": "含标签列", "mode": "file"},
                    {"key": "multimodal", "title": "多模态路径", "caption": "影像 / 病历 / 基因 / 蛋白特征表目录", "mode": "both"},
                    {"key": "output", "title": "输出文件夹", "caption": "数字孪生分类结果", "mode": "output"},
                ],
            },
        },
    },
]

# 引导/专家工作台的参数域（来自 policy.py 的 releaseAvailability）
PARAM_OPTIONS: dict = {
    "deep_models": [
        {"id": "resnet18", "label": "ResNet18"},
        {"id": "efficientnet_b0", "label": "EfficientNet-B0"},
    ],
    "habitat_modes": [
        {"id": "single_timepoint_traditional", "label": "单时间点传统生境"},
    ],
    "training_presets": [
        {"id": "survival_free_foundation", "label": "生存 Free 基础训练"},
        {"id": "classification_free_foundation", "label": "分类 Free 基础训练"},
    ],
    "protocols": [
        {"id": "rad_reproducible_holdout", "label": "组学可复现留出"},
        {"id": "fusion_transfer_holdout", "label": "融合迁移留出"},
        {"id": "habitat_multik_reproducible", "label": "生境多 K 可复现"},
        {"id": "he_resnet50_qc", "label": "HE ResNet50 质控"},
    ],
    "pathology_backbones": [
        {"id": "resnet50_imagenet", "label": "ResNet50 (ImageNet)"},
    ],
}

# 输入 key → CLI 参数名映射
_INPUT_CLI_FLAG = {
    "clinical": "--clinic",
    "image": "--images",
    "mask": "--masks",
    "deep": "--deep",
    "habitat": "--habitat",
    "he": "--he",
    "report": "--report",
    "multimodal": "--multimodal",
    "output": "--output",
}

# 参数 key → CLI 参数名映射
_PARAM_CLI_FLAG = {
    "deep_model": "--model",
    "habitat_mode": "--habitat-mode",
    "training_preset": "--training-preset",
    "protocol": "--protocol",
    "pathology_backbone": "--pathology-backbone",
    "journal_style": "--style",
}


class CliRequest(BaseModel):
    task: str
    experiment: str
    workspace: str = "guided"
    inputs: dict[str, str] = {}
    params: dict[str, str] = {}


class RunRequest(BaseModel):
    cli: str


@router.get("/radiomics")
async def api_radiomics():
    return {
        "routes": ROUTES,
        "workspaces": WORKSPACES,
        "journal_styles": JOURNAL_STYLES,
        "tasks": TASKS,
        "param_options": PARAM_OPTIONS,
        "cli": (
            "python -m pipeline.run_pipeline --experiment clinical_radiomics "
            "--task survival --clinic 临床表.xlsx --images images/ --masks masks/"
        ),
        "compute": {
            "cpu": "本机 kunai-sol venv（PyRadiomics / 传统建模 / 生境 / 数字孪生）",
            "gpu": "2 号机 RTX 4090（深度学习 / 病理基础模型 / 报告 Transformer）",
        },
        "dir": "packages/medradiomics/",
        "readme": "packages/medradiomics/README.md",
    }


@router.post("/radiomics/cli")
async def gen_cli(req: CliRequest):
    """根据任务/路线/工作台/输入/参数生成可执行 CLI 命令。

    一键工作台忽略 params（参数锁定）；引导/专家工作台透传 params。
    """
    route = next((r for r in ROUTES if r["experiment"] == req.experiment), None)
    if route is None:
        return {"ok": False, "error": f"未知路线 {req.experiment}"}

    parts = ["python -m pipeline.run_pipeline",
             f"--task {req.task}",
             f"--experiment {req.experiment}"]

    # 输入路径
    for key, value in req.inputs.items():
        flag = _INPUT_CLI_FLAG.get(key)
        if flag and value:
            parts.append(f"{flag} \"{value}\"")

    # 工作台参数（一键锁定，忽略；引导/专家透传）
    if req.workspace != "one_click":
        for key, value in req.params.items():
            flag = _PARAM_CLI_FLAG.get(key)
            if flag and value:
                parts.append(f"{flag} {value}")

    cli = " ".join(parts)

    # 计算路由提示
    compute = route["compute"]
    compute_note = "2 号机 GPU（RTX 4090）" if compute == "gpu" else "本机 CPU（kunai-sol venv）"

    return {
        "ok": True,
        "cli": cli,
        "compute": compute,
        "compute_note": compute_note,
        "workspace": req.workspace,
        "note": "在 medradiomics 环境执行；GPU 路线需先在 2 号机同步数据并切换环境。",
    }


@router.post("/radiomics/run")
async def run_radiomics(req: RunRequest):
    """执行向导生成的 CLI（白名单：仅 pipeline.run_pipeline；CPU 本机执行）。"""
    from ..runner import run_radiomics_cli

    return run_radiomics_cli(req.cli)
