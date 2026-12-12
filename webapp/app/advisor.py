"""智能研究顾问 — 规则引擎核心（纯函数，零副作用，确定性）。

本模块是「数据驱动的智能研究顾问」的单一事实来源：
- 输入：``inspect_file`` 产出的 ``columns[]``（name/dtype/n_unique/missing/missing_pct/sample）与 ``rows``；
- 输出：数据画像（Profile）、研究类型评分、步骤链、缺口清单、sol 方案归类与最终推荐。

设计要点：
- **纯规则 / 无随机 / 无 LLM / 无时间戳**：同一 ``columns/rows/overrides`` 必得同一结果（PRD 验收 #5）。
- **零副作用**：所有函数输入 → 输出，不落库、不写文件（除 ``load_sol_catalog`` 的进程内懒加载缓存）。
- **不 import 重模块**：只复用 ``app.api.platform`` 的目录常量与 README 标题提取函数，
  避免与 ``analysis_service`` 等重模块产生循环 import。

依据文档：``docs/advisor-PRD.md``（§4 五张规则表）与 ``docs/advisor-ARCH.md``（§3 数据结构 / §7 共享知识）。
"""

from __future__ import annotations

import re
from typing import Any, Optional

from fastapi import HTTPException

from .api.platform import (
    COURSE_META,
    PACKAGE_META,
    SOLUTIONS_DIR,
    _read_text,
    _solution_title,
)

# ---------------------------------------------------------------------------
# §4.1 列名词表（7 类中英词表，逐字落地；关键词已归一化：lower + 去空白/分隔符）
# ---------------------------------------------------------------------------
LEXICON: dict[str, list[str]] = {
    # 时间词表
    "time": [
        "duration", "time", "surv", "follow", "followup", "os", "dfs",
        "pfs", "rfs", "month", "day", "时间", "生存", "随访", "月", "随访时间",
    ],
    # 事件词表
    "event": [
        "event", "status", "cens", "censor", "death", "dead", "recur",
        "outcome", "事件", "结局", "死亡", "复发", "删失",
    ],
    # 暴露词表（§4.1 原文含 group/分组，此处作为「分组/处理」的完整语义保存；
    # 实际识别时拆分为 GROUP_KEYWORDS（分组）与 TREATMENT_KEYWORDS（处理），见下方说明）
    "exposure": [
        "treatment", "treat", "exposure", "arm", "group", "groupid",
        "处理", "暴露", "干预", "分组",
    ],
    # ID 词表
    "id": ["id", "patientid", "pid", "caseid", "编号", "序号", "患者", "病例"],
    # 影像词表
    "image": [
        "image", "img", "mask", "roi", "dicom", "nii", "nifti", "wsi",
        "he", "slide", "影像", "掩膜", "病理", "切片", "图像",
    ],
    # 报告词表
    "report": [
        "report", "text", "note", "history", "报告", "文本", "病历", "医嘱", "描述",
    ],
    # 组学词表
    "genomic": [
        "gene", "geneexpr", "protein", "mutation", "expr",
        "基因", "蛋白", "表达", "突变",
    ],
}

# 分组变量关键词（table1/hypothesis/km 的 group，§4.1 暴露词表中的「分组」子集）
GROUP_KEYWORDS: list[str] = ["group", "groupid", "分组"]
# 处理/暴露关键词（cox/subgroup/psm 的 treatment，§4.1 暴露词表中的「处理」子集）
TREATMENT_KEYWORDS: list[str] = [
    "treatment", "treat", "exposure", "arm", "处理", "暴露", "干预",
]
# 结局/标签关键词（detect_columns 优先识别的二分类结局列名；「label」为 demo_clinical 关键列）
OUTCOME_KEYWORDS: list[str] = [
    "label", "target", "y", "outcome", "class", "diagnosis", "endpoint",
]
# 数值结局词表（Issue#3 拍板口径）：has_numeric_outcome 仅在这些关键词命中「且 numeric」时成立，
# 避免 group+age+bmi 这类「只有分组无结局」的表被误判为有数值结局而产生幻影 clinical-modeling。
NUMERIC_OUTCOME_KEYWORDS: list[str] = [
    "outcome", "label", "target", "result", "response", "score", "y",
    "终点", "结局", "标签", "目标", "结果",
]
# 非结局关键词（人口学/基线列，不视为结局标签，避免 sex/gender 被误判为二分类结局）
NON_OUTCOME_KEYWORDS: list[str] = ["sex", "gender", "年龄", "性别"]

# ---------------------------------------------------------------------------
# §4.2 研究类型分类体系（12 类型：10 主类型 + 2 仅库/参考）
# sols 取自 §4.7 默认映射（habitat 9/17/21 并入 radiomics；survival 交叉 14/26/27/39）
# ---------------------------------------------------------------------------
RESEARCH_TYPES: list[dict[str, Any]] = [
    {
        "code": "descriptive", "label": "临床描述统计", "executable": True,
        "tasks": ["descriptive", "table1", "hypothesis"],
        "sols": [], "packages": ["medstat"], "courses": ["01-clinical-statistics"],
    },
    {
        "code": "clinical-modeling", "label": "临床预测建模", "executable": True,
        "tasks": ["logistic", "subgroup", "psm"],
        "sols": [], "packages": ["medstat"], "courses": ["01-clinical-statistics"],
    },
    {
        "code": "survival", "label": "生存分析", "executable": True,
        "tasks": ["km", "cox"],
        "sols": [14, 26, 27, 39],
        "packages": ["medstat", "medbio"], "courses": ["01-clinical-statistics"],
    },
    {
        "code": "ml-tabular", "label": "机器学习建模", "executable": True,
        "tasks": ["ml_feature_select", "ml_model", "ml_evaluate", "ml_interpretability"],
        "sols": [15],
        "packages": ["medml"], "courses": ["02-machine-learning"],
    },
    {
        "code": "radiomics", "label": "传统影像组学", "executable": False,
        "tasks": [],
        "sols": [1, 2, 3, 4, 7, 9, 10, 13, 14, 17, 18, 20, 21, 26, 27, 39],
        "packages": ["medradiomics", "medml"], "courses": ["02-machine-learning"],
    },
    {
        "code": "deep-learning", "label": "深度学习（影像）", "executable": False,
        "tasks": [],
        "sols": [5, 8, 11, 12, 15, 25, 28, 29, 34, 35, 37, 38],
        "packages": ["meddl"], "courses": ["03-deep-learning"],
    },
    {
        "code": "pathology", "label": "病理组学", "executable": False,
        "tasks": [],
        "sols": [6, 16, 19, 23, 30, 31],
        "packages": ["medradiomics", "meddl"], "courses": ["03-deep-learning"],
    },
    {
        "code": "segmentation", "label": "影像分割", "executable": False,
        "tasks": [],
        "sols": [22, 36],
        "packages": ["meddl", "medtools"], "courses": ["03-deep-learning"],
    },
    {
        "code": "text-nlp", "label": "文本/报告 NLP", "executable": False,
        "tasks": [],
        "sols": [33],
        "packages": ["medllm"], "courses": ["04-multimodal-llm"],
    },
    {
        "code": "multimodal", "label": "多模态融合", "executable": False,
        "tasks": [],
        "sols": [4, 7, 10, 11, 12, 15, 16, 19, 25, 28, 31, 32, 36, 37, 38],
        "packages": ["medradiomics", "meddl", "medllm"],
        "courses": ["03-deep-learning", "04-multimodal-llm"],
    },
    {
        "code": "knowledge-graph", "label": "知识图谱", "executable": False,
        "tasks": [], "sols": [], "packages": ["medkg"], "courses": ["04-multimodal-llm"],
    },
    {
        "code": "causal", "label": "因果推断", "executable": False,
        "tasks": [], "sols": [], "packages": ["medcausal"],
        "courses": ["01-clinical-statistics", "02-machine-learning"],
    },
]

TYPE_META: dict[str, dict[str, Any]] = {t["code"]: t for t in RESEARCH_TYPES}
# 可执行类型（参与主推荐排序）
EXECUTABLE_CODES: list[str] = ["descriptive", "clinical-modeling", "survival", "ml-tabular"]
# 参考类型（扩展路线，恒展示 + 缺口）
REFERENCE_CODES: list[str] = [
    "radiomics", "deep-learning", "pathology", "segmentation", "text-nlp", "multimodal",
]

# ---------------------------------------------------------------------------
# §4.7 sol 归类：默认映射（type → sol 编号，逐字落地）+ 有序关键词规则
# ---------------------------------------------------------------------------
SOL_DEFAULT_MAP: dict[str, list[int]] = {
    "radiomics": [1, 2, 3, 4, 7, 9, 10, 13, 14, 17, 18, 20, 21, 26, 27, 39],
    "deep-learning": [5, 8, 11, 12, 15, 25, 28, 29, 34, 35, 37, 38],
    "pathology": [6, 16, 19, 23, 30, 31],
    "segmentation": [22, 36],
    "text-nlp": [33],
    "multimodal": [4, 7, 10, 11, 12, 15, 16, 19, 25, 28, 31, 32, 36, 37, 38],
    "survival": [14, 26, 27, 39],
}

# (type, 关键词[]) 有序：slug/README 标题归类，命中即加标签（多标签叠加）
SOL_RULES: list[tuple[str, list[str]]] = [
    ("pathology", ["pathology", "病理", "he", "wsi", "weakly_supervised"]),
    ("segmentation", ["auto_segmentation", "segmentation", "分割", "mask"]),
    ("text-nlp", ["text", "报告", "nlp"]),
    ("radiomics", ["radiomics", "habitat", "组学", "影像组学", "生境"]),
    ("deep-learning", [
        "deep_transfer_learning", "deep_learning", "zkeynet",
        "2d", "2.5d", "3d", "深度学习",
    ]),
    ("multimodal", [
        "multiomics", "multimodal", "fusion", "structured_data",
        "transformer", "多模态", "融合",
    ]),
    ("survival", ["survival", "生存", "预后", "cox"]),
]


def _build_reverse_sol_map() -> dict[int, list[str]]:
    """由 SOL_DEFAULT_MAP 反向构造 sol 编号 → 类型列表（保序）。"""
    rv: dict[int, list[str]] = {}
    for code, ids in SOL_DEFAULT_MAP.items():
        for sid in ids:
            rv.setdefault(sid, []).append(code)
    return rv


REVERSE_SOL_MAP: dict[int, list[str]] = _build_reverse_sol_map()

# ---------------------------------------------------------------------------
# §4.4 步骤链模板（参考类型的代表性 sol 路线，来自 PRD §4.4 / radiomics.ROUTES）
# ---------------------------------------------------------------------------
SOL_STEPS: dict[str, list[int]] = {
    "radiomics": [1, 2, 3],        # SURV-RAD：单中心 → 多中心 → 瘤内瘤周
    "deep-learning": [5, 11, 12],  # SURV-FUSION：迁移 → 组学+DL 融合 → 3D 融合
    "pathology": [16, 19, 30, 31],  # SURV-HE
    "segmentation": [22, 36],
    "text-nlp": [33],              # SURV-RPT
    "multimodal": [4, 7, 32],
}

# 任务展示名（与 analysis_registry 的 task_id 一一对应，避免 import 注册表）
TASK_LABELS: dict[str, str] = {
    "descriptive": "描述统计",
    "table1": "三线表 Table1",
    "hypothesis": "假设检验",
    "logistic": "逻辑回归 OR",
    "km": "KM 生存曲线",
    "cox": "Cox 回归 + 列线图",
    "subgroup": "亚组森林图",
    "psm": "PSM 倾向匹配",
    "ml_feature_select": "特征筛选",
    "ml_model": "结构化建模",
    "ml_evaluate": "模型评估",
    "ml_interpretability": "模型可解释性",
}

# ---------------------------------------------------------------------------
# §4.5 缺口规则（GAP_RULES: dict[str, dict]）
# when_not: 这些画像键全为 False 时纳入缺口；when_lt: (键, 阈值) 小于阈值时纳入
# ---------------------------------------------------------------------------
GAP_RULES: dict[str, dict[str, Any]] = {
    "survival": {"gaps": [
        {"type": "missing_duration", "severity": "blocker",
         "message": "缺生存时间列，请补充 duration/time 列", "when_not": ["has_duration"]},
        {"type": "missing_event", "severity": "blocker",
         "message": "缺事件指示列（0/1），请补充 event/status 列", "when_not": ["has_event"]},
    ]},
    "clinical-modeling": {"gaps": [
        {"type": "missing_outcome", "severity": "blocker",
         "message": "缺二分类结局列，请补充 0/1 结局标签",
         "when_not": ["has_binary_label", "has_numeric_outcome"]},
    ]},
    "ml-tabular": {"gaps": [
        {"type": "missing_label", "severity": "blocker",
         "message": "缺数值标签列", "when_not": ["has_binary_label", "has_multiclass_label"]},
        {"type": "insufficient_features", "severity": "blocker",
         "message": "数值特征列不足 2 个", "when_lt": ("n_numeric", 2)},
    ]},
    "radiomics": {"gaps": [
        {"type": "missing_imaging", "severity": "blocker",
         "message": "你仅上传了表格，还需上传 DICOM/nii 影像 + 肿瘤 mask"},
    ]},
    "deep-learning": {"gaps": [
        {"type": "missing_imaging", "severity": "blocker",
         "message": "还需影像+mask；且需走 2 号机 GPU（RTX 4090）"},
    ]},
    "pathology": {"gaps": [
        {"type": "missing_wsi", "severity": "blocker",
         "message": "还需上传 HE 全切片（WSI）"},
    ]},
    "segmentation": {"gaps": [
        {"type": "missing_mask", "severity": "blocker",
         "message": "还需影像 + 标注 mask"},
    ]},
    "text-nlp": {"gaps": [
        {"type": "missing_report", "severity": "blocker",
         "message": "还需上传影像报告 / 病历文本"},
    ]},
    "multimodal": {"gaps": [
        {"type": "missing_modality", "severity": "blocker",
         "message": "还需补充第二/第三模态数据（影像/病理/基因/文本）"},
    ]},
}


# ===========================================================================
# 纯函数
# ===========================================================================
def _norm(name: str) -> str:
    """列名归一化：lower + 去空白/下划线/连字符/点。"""
    return re.sub(r"[\s_.\-]+", "", str(name).strip().lower())


def _match(name: str, keywords: list[str]) -> bool:
    """子串命中（大小写不敏感、中英混排）。关键词需预先归一化。"""
    n = _norm(name)
    return any(k in n for k in keywords)


def _column_map(columns: list[dict]) -> dict[str, dict]:
    return {str(c["name"]): c for c in columns}


def _first(columns: list[dict], pred) -> Optional[str]:
    for c in columns:
        if pred(c):
            return str(c["name"])
    return None


def _is_low_card(c: dict) -> bool:
    return 2 <= int(c.get("n_unique", 0)) <= 10


def _is_binary(c: dict) -> bool:
    return int(c.get("n_unique", 0)) == 2


def _is_numeric_col(c: dict) -> bool:
    return c.get("dtype") == "numeric" and int(c.get("n_unique", 0)) > 10


def _is_categorical_col(c: dict) -> bool:
    return c.get("dtype") == "categorical" or (
        c.get("dtype") == "numeric" and 2 <= int(c.get("n_unique", 0)) <= 10
    )


def detect_columns(columns: list[dict], rows: int) -> dict[str, Any]:
    """识别关键列（§3.1 IdentifiedColumns）。纯函数，可单测。

    说明（与 ARCH §3.1 一致）：
    - ``group_col`` 取「分组」关键词列（group/分组），``exposure_col`` 取「处理」关键词列
      （treatment/暴露/干预）；二者分离，避免 demo_clinical 的 ``group``(Treatment/Control)
      既当分组又当处理，导致临床预测建模被 +0.3 曝光加成而高于生存分析（见 PRD §4.3/§7）。
    """
    numeric_cols = [str(c["name"]) for c in columns if _is_numeric_col(c)]
    categorical_cols = [str(c["name"]) for c in columns if _is_categorical_col(c)]

    id_col = _first(columns, lambda c: _match(c["name"], LEXICON["id"]))
    duration_col = _first(
        columns,
        lambda c: c.get("dtype") == "numeric"
        and _match(c["name"], LEXICON["time"])
        and str(c["name"]) != id_col,
    )
    event_col = _first(
        columns,
        lambda c: _is_binary(c)
        and _match(c["name"], LEXICON["event"])
        and str(c["name"]) not in (duration_col, id_col),
    )
    group_col = _first(
        columns,
        lambda c: _is_low_card(c)
        and _match(c["name"], GROUP_KEYWORDS)
        and str(c["name"]) not in (event_col, id_col, duration_col),
    )
    exposure_col = _first(
        columns,
        lambda c: _is_low_card(c)
        and _match(c["name"], TREATMENT_KEYWORDS)
        and str(c["name"]) not in (group_col, event_col, id_col, duration_col),
    )

    exclude_outcome = {id_col, group_col, event_col, duration_col}
    outcome_col = _detect_outcome(columns, exclude_outcome)

    # label_col：优先二分类结局列，否则最后一个连续数值列（拍板决策 #2）
    label_col = outcome_col
    if label_col is None and numeric_cols:
        label_col = numeric_cols[-1]

    feature_cols = [
        n for n in numeric_cols if n not in (id_col, duration_col, event_col, label_col)
    ]

    return {
        "duration_col": duration_col,
        "event_col": event_col,
        "outcome_col": outcome_col,
        "label_col": label_col,
        "group_col": group_col,
        "exposure_col": exposure_col,
        "id_col": id_col,
        "numeric_cols": numeric_cols,
        "categorical_cols": categorical_cols,
        "feature_cols": feature_cols,
    }


def _detect_outcome(columns: list[dict], exclude: set) -> Optional[str]:
    """识别结局列：优先二分类（n_unique==2），再退化多分类（3<=nu<=15）。"""
    binary_cands = [
        c for c in columns
        if _is_binary(c)
        and str(c["name"]) not in exclude
        and not _match(c["name"], NON_OUTCOME_KEYWORDS)
    ]
    # 优先显式结局/标签关键词
    for c in binary_cands:
        if _match(c["name"], OUTCOME_KEYWORDS):
            return str(c["name"])
    # 否则取首个二分类候选
    if binary_cands:
        return str(binary_cands[0]["name"])
    # 多分类结局
    for c in columns:
        if 3 <= int(c.get("n_unique", 0)) <= 15 and str(c["name"]) not in exclude:
            if not _match(c["name"], LEXICON["id"]) and c.get("dtype") != "numeric":
                return str(c["name"])
    return None


_OVERRIDE_LABELS = {
    "outcome": "结局列", "duration": "生存时间列", "event": "事件列", "group": "分组列",
}


def _validate_overrides(columns: list[dict], overrides: dict) -> None:
    """校验 overrides 四键：列必须存在且 dtype 匹配，非法抛 HTTPException(422)。

    - duration/event/outcome：需数值或二分类（n_unique==2）。
    - group：需分类变量或低基数数值列（2~10 类）。
    """
    if not overrides:
        return
    col_map = _column_map(columns)
    for key, label in _OVERRIDE_LABELS.items():
        val = overrides.get(key)
        if val in (None, "", [], {}):
            continue
        info = col_map.get(str(val))
        if info is None:
            raise HTTPException(status_code=422, detail=f"画像校正列「{val}」不存在，请选择上传数据中的列")
        dtype = info.get("dtype")
        n_unique = int(info.get("n_unique", 0))
        if key == "group":
            ok = dtype == "categorical" or (dtype == "numeric" and 2 <= n_unique <= 10)
            if not ok:
                raise HTTPException(status_code=422,
                                    detail=f"分组列「{val}」需为分类/低基数变量（2~10 类）")
        else:
            ok = dtype == "numeric" or n_unique == 2
            if not ok:
                raise HTTPException(status_code=422,
                                    detail=f"{label}「{val}」需为数值或二分类变量")


def build_profile(columns: list[dict], rows: int,
                  overrides: Optional[dict] = None) -> dict[str, Any]:
    """派生数据画像（§4.1 特征键 + identified），支持 overrides 覆盖自动识别。"""
    overrides = dict(overrides or {})
    _validate_overrides(columns, overrides)
    col_map = _column_map(columns)
    ident = detect_columns(columns, rows)

    # overrides 四键语义（拍板决策 #3）：覆盖对应列并联动修正布尔特征
    for key, ident_key in (
        ("outcome", "outcome_col"), ("duration", "duration_col"),
        ("event", "event_col"), ("group", "group_col"),
    ):
        val = overrides.get(key)
        if val:
            ident[ident_key] = val
    if overrides.get("outcome"):
        ident["label_col"] = overrides["outcome"]

    def _nu(name: Optional[str]) -> Optional[int]:
        if name is None:
            return None
        c = col_map.get(str(name))
        return int(c["n_unique"]) if c else None

    numeric_cols = ident["numeric_cols"]
    categorical_cols = ident["categorical_cols"]

    has_group = len(categorical_cols) > 0 or ident["group_col"] is not None
    has_duration = ident["duration_col"] is not None
    has_event = ident["event_col"] is not None
    has_id = ident["id_col"] is not None

    # 二分类结局：n_unique==2，排除 id/group/event/人口学列
    has_binary_label = any(
        _is_binary(c)
        and str(c["name"]) not in (ident["id_col"], ident["group_col"], ident["event_col"])
        and not _match(c["name"], NON_OUTCOME_KEYWORDS)
        for c in columns
    )
    if ident["outcome_col"] and _nu(ident["outcome_col"]) == 2:
        has_binary_label = True

    # 多分类结局：3<=n_unique<=15 且非 ID/连续
    has_multiclass_label = any(
        3 <= int(c.get("n_unique", 0)) <= 15
        and not _match(c["name"], LEXICON["id"])
        and c.get("dtype") != "numeric"
        for c in columns
    )

    # 数值结局（Issue#3 拍板口径）：命中结局/标签词表「且 numeric」的列，或 overrides.outcome
    # 显式指定的数值列。不再用「任意数值列」判定，避免 group+age+bmi 产生幻影 clinical-modeling。
    _numeric_outcome_col = any(
        c.get("dtype") == "numeric" and _match(c["name"], NUMERIC_OUTCOME_KEYWORDS)
        for c in columns
    )
    _override_outcome_is_numeric = bool(
        overrides.get("outcome")
        and col_map.get(str(overrides["outcome"]), {}).get("dtype") == "numeric"
    )
    has_numeric_outcome = (
        (not has_binary_label) and (not has_multiclass_label)
        and (_numeric_outcome_col or _override_outcome_is_numeric)
    )
    has_exposure = ident["exposure_col"] is not None

    has_date = any(c.get("dtype") == "date" for c in columns)
    has_image_ref = any(_match(c["name"], LEXICON["image"]) for c in columns)
    has_report_ref = any(_match(c["name"], LEXICON["report"]) for c in columns)
    has_genomic_ref = any(_match(c["name"], LEXICON["genomic"]) for c in columns)

    # 文本列：高基数分类列（排除 ID）或 sample 含长文本
    def _sample_long(c: dict) -> bool:
        return len(str(c.get("sample", ""))) > 150

    has_text_col = any(
        (c.get("dtype") == "categorical"
         and int(c.get("n_unique", 0)) > rows * 0.5
         and not _match(c["name"], LEXICON["id"]))
        or _sample_long(c)
        for c in columns
    )

    missing_pcts = [float(c.get("missing_pct", 0.0)) for c in columns]
    missing_ratio = (sum(missing_pcts) / len(missing_pcts) / 100.0) if missing_pcts else 0.0
    n_missing_cols = sum(1 for c in columns if int(c.get("missing", 0)) > 0)

    return {
        "rows": int(rows),
        "n_cols": len(columns),
        "n_numeric": len(numeric_cols),
        "n_categorical": len(categorical_cols),
        "has_group": bool(has_group),
        "has_binary_label": bool(has_binary_label),
        "has_multiclass_label": bool(has_multiclass_label),
        "has_numeric_outcome": bool(has_numeric_outcome),
        "has_duration": bool(has_duration),
        "has_event": bool(has_event),
        "has_exposure": bool(has_exposure),
        "has_id": bool(has_id),
        "has_date": bool(has_date),
        "has_text_col": bool(has_text_col),
        "has_image_ref": bool(has_image_ref),
        "has_report_ref": bool(has_report_ref),
        "has_genomic_ref": bool(has_genomic_ref),
        "missing_ratio": round(missing_ratio, 4),
        "n_missing_cols": int(n_missing_cols),
        "small_sample": int(rows) < 100,
        "tiny_sample": int(rows) < 30,
        "modality": "tabular",
        "identified": ident,
    }


def score_types(profile: dict) -> tuple[dict[str, float], dict[str, list[str]]]:
    """研究类型评分（§4.3 逐字落地）。返回 (scores, reasons)。"""
    scores: dict[str, float] = {}
    reasons: dict[str, list[str]] = {}

    def add(code: str, weight: float, reason: str) -> None:
        scores[code] = scores.get(code, 0.0) + weight
        reasons.setdefault(code, []).append(reason)

    # baseline（恒可用）
    add("descriptive", 0.5, "基础描述统计（恒可用）")

    # 生存分析（最高优先级信号）
    if profile.get("has_duration") and profile.get("has_event"):
        add("survival", 0.9, "检测到生存时间列 + 事件列")
    elif profile.get("has_duration"):
        add("survival", 0.4, "仅检测到生存时间列，缺事件指示列")

    # 临床预测建模
    if profile.get("has_binary_label"):
        add("clinical-modeling", 0.8, "检测到二分类结局列")
    if profile.get("has_numeric_outcome"):
        add("clinical-modeling", 0.3, "检测到数值结局列")
    if profile.get("has_exposure"):
        add("clinical-modeling", 0.3, "检测到暴露/处理列（触发亚组/PSM）")

    # 机器学习建模（表格）
    if profile.get("has_binary_label") and profile.get("n_numeric", 0) >= 2:
        add("ml-tabular", 0.6, "二分类标签 + ≥2 数值特征")
    if profile.get("has_multiclass_label"):
        add("ml-tabular", 0.7, "多分类标签")

    # 只有分组、无结局 → 强化描述统计主线。
    # 事件列（event / status）本身就是结局，别把它当成「无明确结局」：
    # 漏掉 has_event 时，有随访+结局的数据会被描述统计加成 1.0 顶到 survival 前面。
    if profile.get("has_group") and not (
        profile.get("has_binary_label")
        or profile.get("has_multiclass_label")
        or profile.get("has_numeric_outcome")
        or profile.get("has_event")
    ):
        add("descriptive", 0.5, "仅检测到分组变量、无明确结局，建议先做描述统计")

    # 影像/病理/文本/多模态（参考 + 缺口，不进入可执行排序）
    if profile.get("has_image_ref"):
        add("radiomics", 0.6, "检测到影像引用列")
        add("deep-learning", 0.4, "检测到影像引用列（深度学习）")
        add("segmentation", 0.4, "检测到影像/mask 引用列")
    if profile.get("has_report_ref") or profile.get("has_text_col"):
        add("text-nlp", 0.6, "检测到报告/文本列")
    if profile.get("has_image_ref") and (
        profile.get("has_report_ref") or profile.get("has_genomic_ref")
    ):
        add("multimodal", 0.5, "同时命中影像 + 报告/组学引用列")

    return scores, reasons


# ---------------------------------------------------------------------------
# 步骤编排（§4.4 + §4.6 参数预填）
# ---------------------------------------------------------------------------
def _task_step(task_id: str, label: str, param_hint: dict) -> dict:
    return {
        "order": 0,
        "kind": "task",
        "id": task_id,
        "label": label,
        "action": "run",
        "param_hint": param_hint,
    }


def _sol_step(sid: int, title: str) -> dict:
    return {
        "order": 0,
        "kind": "sol",
        "id": sid,
        "label": title,
        "action": "view",
        "param_hint": {},
    }


def _course_step(code: str) -> dict:
    title = COURSE_META.get(code, (code,))[0]
    return {"order": 0, "kind": "course", "id": code, "label": title,
            "action": "view", "param_hint": {}}


def _package_step(name: str) -> dict:
    return {"order": 0, "kind": "package", "id": name, "label": name,
            "action": "view", "param_hint": {}}


def _renumber(steps: list[dict]) -> list[dict]:
    for i, s in enumerate(steps):
        s["order"] = i + 1
    return steps


def _clean(v: Optional[str]) -> Optional[str]:
    return v or None


def _descriptive_hint(ident: dict) -> dict:
    return {
        "continuous_cols": list(ident["numeric_cols"]),
        "categorical_cols": list(ident["categorical_cols"]),
    }


def _table1_hint(ident: dict) -> dict:
    return {
        "group_col": _clean(ident["group_col"] or ident["exposure_col"]),
        "continuous_cols": list(ident["numeric_cols"]),
        "categorical_cols": list(ident["categorical_cols"]),
    }


def _logistic_hint(ident: dict) -> dict:
    return {"outcome": _clean(ident["outcome_col"]), "features": list(ident["feature_cols"])}


def _km_hint(ident: dict) -> dict:
    hint = {"duration": _clean(ident["duration_col"]), "event": _clean(ident["event_col"])}
    if ident["group_col"]:
        hint["group"] = ident["group_col"]
    return hint


def _cox_hint(ident: dict) -> dict:
    hint = {"duration": _clean(ident["duration_col"]), "event": _clean(ident["event_col"])}
    if ident["exposure_col"]:
        hint["exposure"] = ident["exposure_col"]
    hint["covariates"] = list(ident["feature_cols"])
    return hint


def _subgroup_hint(ident: dict) -> dict:
    return {
        "outcome": _clean(ident["outcome_col"]),
        "treatment": _clean(ident["exposure_col"]),
        "subgroup_var": _clean(ident["group_col"]),
    }


def _psm_hint(ident: dict) -> dict:
    return {"treatment": _clean(ident["exposure_col"]), "covariates": list(ident["feature_cols"])}


def _ml_hint(ident: dict) -> dict:
    return {"label": _clean(ident["label_col"]), "features": list(ident["feature_cols"])}


def build_steps(code: str, profile: dict) -> list[dict]:
    """按研究类型输出有序步骤链（§4.4）。"""
    ident = profile.get("identified", {})
    has_group = bool(profile.get("has_group"))
    has_exposure = bool(profile.get("has_exposure"))

    if code == "descriptive":
        steps = [_task_step("descriptive", TASK_LABELS["descriptive"], _descriptive_hint(ident))]
        if has_group:
            steps.append(_task_step("table1", TASK_LABELS["table1"], _table1_hint(ident)))
            steps.append(_task_step("hypothesis", TASK_LABELS["hypothesis"], _table1_hint(ident)))
        return _renumber(steps)

    if code == "clinical-modeling":
        steps = [_task_step("descriptive", TASK_LABELS["descriptive"], _descriptive_hint(ident))]
        if has_group:
            steps.append(_task_step("table1", TASK_LABELS["table1"], _table1_hint(ident)))
            steps.append(_task_step("hypothesis", TASK_LABELS["hypothesis"], _table1_hint(ident)))
        steps.append(_task_step("logistic", TASK_LABELS["logistic"], _logistic_hint(ident)))
        if has_exposure:
            steps.append(_task_step("subgroup", TASK_LABELS["subgroup"], _subgroup_hint(ident)))
            steps.append(_task_step("psm", TASK_LABELS["psm"], _psm_hint(ident)))
        return _renumber(steps)

    if code == "survival":
        steps = [_task_step("descriptive", TASK_LABELS["descriptive"], _descriptive_hint(ident))]
        if has_group:
            steps.append(_task_step("table1", TASK_LABELS["table1"], _table1_hint(ident)))
        steps.append(_task_step("km", TASK_LABELS["km"], _km_hint(ident)))
        steps.append(_task_step("cox", TASK_LABELS["cox"], _cox_hint(ident)))
        return _renumber(steps)

    if code == "ml-tabular":
        steps = [
            _task_step("ml_feature_select", TASK_LABELS["ml_feature_select"], _ml_hint(ident)),
            _task_step("ml_model", TASK_LABELS["ml_model"], _ml_hint(ident)),
            _task_step("ml_evaluate", TASK_LABELS["ml_evaluate"], _ml_hint(ident)),
            _task_step("ml_interpretability", TASK_LABELS["ml_interpretability"], _ml_hint(ident)),
        ]
        return _renumber(steps)

    # 参考类型：sol 路线 + 课程 + 核心库（view 链接）
    meta = TYPE_META.get(code, {})
    steps = []
    for sid in SOL_STEPS.get(code, []):
        steps.append(_sol_step(sid, _sol_title(sid)))
    for ccode in meta.get("courses", []):
        steps.append(_course_step(ccode))
    for pname in meta.get("packages", []):
        steps.append(_package_step(pname))
    return _renumber(steps)


def build_gaps(code: str, profile: dict) -> list[dict]:
    """按研究类型输出缺口清单（§4.5）。"""
    rule = GAP_RULES.get(code)
    if not rule:
        return []
    gaps: list[dict] = []
    for g in rule.get("gaps", []):
        include = True
        when_not = g.get("when_not")
        if when_not:
            include = all(not profile.get(k, False) for k in when_not)
        when_lt = g.get("when_lt")
        if include and when_lt:
            key, threshold = when_lt
            include = profile.get(key, 0) < threshold
        if include:
            gaps.append({"type": g["type"], "severity": g["severity"], "message": g["message"]})
    return gaps


def global_gaps(profile: dict) -> list[dict]:
    """全局缺口：样本量 / 缺失率（§4.5）。"""
    gaps: list[dict] = []
    if profile.get("tiny_sample"):
        gaps.append({"type": "sample_size", "severity": "warning",
                     "message": "样本量极小，仅建议描述统计"})
    elif profile.get("small_sample"):
        gaps.append({"type": "sample_size", "severity": "warning",
                     "message": "样本量偏小，多因素/Cox 需谨慎"})
    if profile.get("missing_ratio", 0.0) > 0.3:
        gaps.append({"type": "missing_ratio", "severity": "warning",
                     "message": "缺失率偏高，建议先做缺失处理/插补"})
    return gaps


# ---------------------------------------------------------------------------
# §4.7 sol 归类器 + 目录懒加载
# ---------------------------------------------------------------------------
def classify_sol(slug: str, readme_title: str = "") -> list[str]:
    """确定性 sol 归类：slug 关键词 → README 标题关键词 → 默认映射 → multimodal 兜底。"""
    text = (slug or "").lower()
    tags: list[str] = []

    def _hit(source: str) -> None:
        s = (source or "").lower()
        for code, keywords in SOL_RULES:
            for kw in keywords:
                if kw.lower() in s:
                    tags.append(code)
                    break

    _hit(text)
    if not tags and readme_title:
        _hit(readme_title)
    if not tags:
        m = re.match(r"sol(\d+)", text)
        if m:
            tags.extend(REVERSE_SOL_MAP.get(int(m.group(1)), []))
    if not tags:
        tags = ["multimodal"]

    seen: list[str] = []
    for t in tags:
        if t not in seen:
            seen.append(t)
    return seen


_SOL_CATALOG: Optional[dict[int, dict]] = None


def load_sol_catalog() -> dict[int, dict]:
    """懒加载 sol 目录（进程内缓存，不失效）：{id: {slug, title, types}}。"""
    global _SOL_CATALOG
    if _SOL_CATALOG is not None:
        return _SOL_CATALOG
    catalog: dict[int, dict] = {}
    try:
        if SOLUTIONS_DIR.exists():
            for d in sorted(SOLUTIONS_DIR.iterdir()):
                if not d.is_dir():
                    continue
                m = re.match(r"sol(\d+)\.", d.name)
                if not m:
                    continue
                sid = int(m.group(1))
                readme = _read_text(d / "README.md")
                title = _solution_title(readme, d.name)
                catalog[sid] = {
                    "slug": d.name,
                    "title": title,
                    "types": classify_sol(d.name, title),
                }
    except Exception:
        catalog = {}
    _SOL_CATALOG = catalog
    return catalog


def _sol_title(sid: int) -> str:
    entry = load_sol_catalog().get(sid)
    return entry["title"] if entry else f"sol{sid}"


def sols_for_type(code: str) -> list[dict]:
    """返回研究类型对应的 sol 列表：[{"id", "title"}]。"""
    ids = TYPE_META.get(code, {}).get("sols", [])
    catalog = load_sol_catalog()
    out: list[dict] = []
    for sid in ids:
        entry = catalog.get(sid)
        out.append({"id": sid, "title": entry["title"] if entry else f"sol{sid}"})
    return out


# ---------------------------------------------------------------------------
# 编排
# ---------------------------------------------------------------------------
def _build_recommendation(code: str, profile: dict, confidence: float,
                          reasons: list[str], executable: bool) -> dict:
    meta = TYPE_META[code]
    return {
        "type": code,
        "label": meta["label"],
        "confidence": round(confidence, 2),
        "executable": executable,
        "reasons": list(reasons),
        "steps": build_steps(code, profile),
        "solutions": sols_for_type(code),
        "packages": list(meta.get("packages", [])),
        "courses": list(meta.get("courses", [])),
        "gaps": build_gaps(code, profile),
    }


def recommend(columns: list[dict], rows: int,
              overrides: Optional[dict] = None) -> dict[str, Any]:
    """编排入口：画像 → 评分 → 主推荐（可执行，≤3）+ 参考（折叠）+ 全局缺口。"""
    profile = build_profile(columns, rows, overrides)
    scores, reasons = score_types(profile)

    # 主推荐：score >= 0.5 的可执行类型，降序，≤3 条
    executable = [c for c in EXECUTABLE_CODES if scores.get(c, 0.0) >= 0.5]
    executable.sort(key=lambda c: (-scores.get(c, 0.0), EXECUTABLE_CODES.index(c)))
    recommendations = [
        _build_recommendation(c, profile, scores.get(c, 0.0), reasons.get(c, []), True)
        for c in executable[:3]
    ]

    # 参考/扩展：6 个参考类型恒展示（置信度可 0）+ 低分可执行类型（0 < score < 0.5，
    # 如 survival 缺 event=0.4、clinical-modeling 仅数值结局=0.3），二者都默认折叠。
    # 低分可执行类型不得被静默丢弃：以 executable:false 展示并附 build_gaps 的 blocker 缺口。
    low_score_executable = [
        c for c in EXECUTABLE_CODES if 0 < scores.get(c, 0.0) < 0.5
    ]
    reference_codes = list(REFERENCE_CODES) + low_score_executable
    _order = REFERENCE_CODES + EXECUTABLE_CODES
    reference_codes.sort(key=lambda c: (-scores.get(c, 0.0), _order.index(c)))
    references = [
        _build_recommendation(c, profile, scores.get(c, 0.0), reasons.get(c, []), False)
        for c in reference_codes
    ]

    return {
        "profile": profile,
        "recommendations": recommendations,
        "references": references,
        "gaps": global_gaps(profile),
    }
