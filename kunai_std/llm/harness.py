"""研究助手（harness）：从「数据类型 + 数据画像 + 问题」推到「可执行的命令 + 参数草稿」。

这是 DeepSeek harness 那类「规划 → 调工具 → 观察 → 回答」在本平台的最小实现：
规划用**可解释规则**，工具就是 registry 里的能力，观察就是它们的 Result。
LLM 只在可选位置出现（润色理由 / 处理规则覆盖不到的表述），**不作为唯一决策者**，
这样离线环境、没有大模型的医院机器也能给出同样的候选清单。

为什么先问「数据类型」再谈方法
------------------------------
手上是 800 行的临床表、300 例 CT 加勾画、还是一批病历文本，对应的是三条完全不同
的流水线：表格走统计与表格机器学习，影像走分割 → 组学 → 建模，文本走抽取 → 结构化
→ 再回到表格。早期版本按问题里的关键词（提到「影像」就推组学）判断，结果手上只有
CSV 的人也会收到「影像组学全流程」，点进去没有图像目录可填。所以现在以
``kind`` 作为主开关，关键词只在同类内部影响排序。

为什么规则优先
--------------
医学统计的方法选择有明确前提（终点类型、样本量、中心数、随访结构）。让 LLM 直接
「推荐方法」在演示里好看，但一旦说错（如给竞争风险数据套 KM）就是方法学事故。
规则表可审计、可写进方法学段；LLM 只做语言层加工。

输出（JSON 友好）::

    {"question": ..., "kind": "imaging", "profile": {...},
     "candidates": [{"entry": "kunai_std.adapters:radiomics_run",
                     "title": "影像组学全流程", "reason": "...",
                     "params": {...}, "est_seconds": 60, "caveats": [...]}],
     "notes": [...]}
"""
from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

#: 三类数据，对应三条流水线；页面上的「数据类型」就是它
KINDS = ("table", "imaging", "text")


@dataclass
class Profile:
    n: int = 0
    columns: dict = field(default_factory=dict)   # 列名 → dtype 字符串
    outcome: str | None = None
    time: str | None = None
    event: str | None = None
    group: str | None = None
    n_groups: int = 0
    n_centers: int = 0
    has_visit: bool = False
    has_image_dir: bool = False
    has_text: bool = False
    # ---- 数据类型与对应入口 ----
    kind: str = "table"            # table / imaging / text
    image_dir: str | None = None   # 影像根目录（images/ + masks/ 或分类目录）
    text_dir: str | None = None    # 文本目录或单个文件
    clinical: str | None = None    # 与影像配对的临床/标签表
    has_mask: bool = False         # 影像是否已有配对的勾画
    n_images: int = 0

    @classmethod
    def from_frame(cls, df: pd.DataFrame, outcome: str | None = None) -> Profile:
        cols = {str(c): str(t) for c, t in df.dtypes.items()}
        lower = {c.lower(): c for c in cols}

        def pick(*names):
            for n in names:
                if n in lower:
                    return lower[n]
            return None

        out = outcome or pick("outcome", "label", "y", "status", "endpoint", "target")
        time = pick("time", "followup", "follow_up", "os_time", "survival_time", "months")
        event = pick("event", "status", "died", "death", "censor", "event_observed")
        group = pick("group", "arm", "treat", "treatment", "exposure")
        centers = pick("center", "centre", "site", "hospital")
        visit = pick("visit", "timepoint", "wave", "followup_no")
        text_cols = [c for c, t in cols.items() if t == "object" and df[c].astype(str).str.len().mean() > 20]
        return cls(
            n=int(len(df)), columns=cols, outcome=out, time=time, event=event, group=group,
            n_groups=int(df[group].nunique()) if group else 0,
            n_centers=int(df[centers].nunique()) if centers else 0,
            has_visit=bool(visit), has_text=bool(text_cols),
        )


def _cand(entry, title, reason, params=None, est=3, caveats=None) -> dict:
    return {"entry": entry, "title": title, "reason": reason, "params": params or {},
            "est_seconds": est, "caveats": caveats or []}


def plan(question: str, profile: Profile | dict | None = None,
         features: list[str] | None = None, top_k: int = 5,
         kind: str | None = None) -> dict:
    """规则推荐：返回候选命令（按可信度排序），每条都带「为什么」与「注意」。

    ``kind`` 决定走哪条流水线（table / imaging / text），优先于 profile 里的 kind。
    """
    if isinstance(profile, pd.DataFrame):
        profile = Profile.from_frame(profile)
    if isinstance(profile, dict) and not isinstance(profile, Profile):
        profile = Profile(**{k: v for k, v in profile.items() if k in Profile.__dataclass_fields__})
    p = profile or Profile()
    q = (question or "").lower()
    k = str(kind or p.kind or "table").lower()
    if k not in KINDS:
        k = "table"
    p.kind = k

    if k == "imaging":
        cands, notes = _plan_imaging(q, p)
    elif k == "text":
        cands, notes = _plan_text(q, p)
    else:
        cands, notes = _plan_table(q, p, features)

    if not cands:
        cands = [_cand(
            "kunai_std.stats.describe:describe_data", "先做数据描述",
            "还没识别出明确终点，先看分布与缺失，再定方法", {}, est=2)]
        notes.append("未识别到结局/时间/分组列：可在表单里显式指定后重新推荐。")

    cands = cands[:top_k]
    notes.append("候选由规则表生成（可审计）；LLM 只用于措辞，不参与方法决策。")
    return {"question": question, "kind": k, "profile": p.__dict__,
            "candidates": cands, "notes": notes}


# ---------------------------------------------------------------------------
# 表格：统计与表格机器学习
# ---------------------------------------------------------------------------
def _plan_table(q: str, p: Profile, features: list[str] | None) -> tuple[list, list]:
    cands: list[dict] = []
    notes: list[str] = []

    # ---- 1. 生存 / 时间相关 ----
    if p.time and p.event:
        cands.append(_cand(
            "kunai_std.stats.survival:survival_analysis", "生存分析（KM + Log-rank + Cox）",
            f"数据里有随访时间（{p.time}）与事件（{p.event}），属时间-事件结局",
            {"time": p.time, "event": p.event, **({"group": p.group} if p.group else {})},
            est=4, caveats=["先看 PH 假设（stats zph），不满足要改时依系数 Cox"]))
        cands.append(_cand(
            "kunai_std.stats.survival:cox_regression", "多因素 Cox 回归",
            "需要在生存分析基础上校正混杂", {"time": p.time, "event": p.event},
            est=5, caveats=["每变量至少 10 个事件（EPV）"]))
        cands.append(_cand(
            "kunai_std.stats.ph:cox_zph", "比例风险假设检验",
            "Cox 的前提是 HR 随时间恒定，不检验就报 HR 是常见的方法学漏洞",
            {"time": p.time, "event": p.event}, est=3,
            caveats=["P<0.05 说明时依效应，改用时依系数 Cox 或分层 Cox"]))
    # ---- 1b. 明确问「预测/模型」时，即使有时间-事件也要给预测建模分支 ----
    wants_model = any(k in q for k in ("预测", "模型", "机器学习", "上线", "model", "ml"))
    if wants_model and p.outcome:
        cands.append(_cand(
            "kunai_std.ml.train:train_classifier", "机器学习二分类建模",
            "问题里明确提到预测/模型，按二分类结局先跑基线",
            {"outcome": p.outcome, **({"features": features} if features else {}),
             "model": "logistic"},
            est=8, caveats=["有时间-事件结局时，二分类模型只能作为辅助，主分析仍用生存模型"]))

    # ---- 2. 二分类结局 ----
    elif p.outcome and p.columns.get(p.outcome, "").startswith(("int", "float", "bool")):
        base = {"outcome": p.outcome, **({"features": features} if features else {})}
        if p.n >= 200:
            cands.append(_cand(
                "kunai_std.ml.train:train_classifier", "机器学习二分类建模",
                f"结局是二分类且样本量 {p.n} 足够训练", {**base, "model": "logistic"},
                est=8, caveats=["按 TRIPOD 报告校准与 DCA，不只报 AUC"]))
            cands.append(_cand(
                "kunai_std.ml.grid:grid_search", "网格搜索选型",
                "想比较多个模型/超参时用它，避免单模型拍脑袋",
                {**base, "param_grid": {"model": ["logit_np", "logistic", "random_forest"],
                                        "C": [0.1, 1.0], "n_estimators": [200]}},
                est=25, caveats=["CV 只用于挑组合，最终以留出集为准"]))
        else:
            cands.append(_cand(
                "kunai_std.stats.logistic:logit", "Logistic 回归",
                f"样本量 {p.n} 偏小，先做可解释的回归而不是黑箱",
                {"y": p.outcome, "xs": features or []},
                est=3, caveats=["EPV<10 时只放关键协变量"]))
        cands.append(_cand(
            "kunai_std.stats.prediction:prediction_model", "预测模型评价（ROC/校准/DCA）",
            "任何二分类模型都要过这三件套", {"outcome": p.outcome},
            est=4, caveats=["校准曲线比 AUC 更能暴露过拟合"]))
    # ---- 3. 分组比较 ----
    if p.group and p.n_groups == 2:
        cands.append(_cand(
            "kunai_std.stats.table1:table1", "基线表（三线表）",
            f"有分组变量（{p.group}），投稿第一张表", {"by": p.group},
            est=2, caveats=["连续变量按正态性选 t / 秩和，别一律写 P"]))
        cands.append(_cand(
            "kunai_std.stats.hypothesis:hypothesis_test", "组间差异检验",
            "两组比较的通用入口（t/秩和/卡方/Fisher 自动选）",
            {"group": p.group}, est=2))
        if p.n_centers >= 2:
            cands.append(_cand(
                "kunai_std.stats.psm:psm", "倾向性评分匹配",
                f"有 {p.n_centers} 个中心/多个混杂，需控制选择偏倚",
                {"treat": p.group}, est=6, caveats=["匹配后要报 SMD，不是 P"]))
    # ---- 4. 多中心 ----
    if p.n_centers >= 2 and p.outcome:
        cands.append(_cand(
            "kunai_std.stats.mixed:mixed_model", "混合效应模型（中心作随机效应）",
            f"数据跨 {p.n_centers} 个中心，中心内相关不能忽略", {}, est=6))
    # ---- 5. 纵向 ----
    if p.has_visit:
        cands.append(_cand(
            "kunai_std.longitudinal:lmm", "线性混合模型（随机截距/斜率）",
            "有重复测量（visit），不能当独立样本，个体要作随机效应", {}, est=6,
            caveats=["报告 ICC 与随机斜率是否必要"]))
        cands.append(_cand(
            "kunai_std.longitudinal:gee_robust", "GEE（总体平均效应 + 稳健 SE）",
            "关心群体平均效应而非个体轨迹时用 GEE，对工作相关结构不敏感",
            {}, est=6, caveats=["GEE 与混合模型的系数含义不同，别混着解释"]))
    # ---- 6. 表里的长文本列（证候/主诉） ----
    if p.has_text:
        cands.append(_cand(
            "kunai_std.tcm:syndrome_score", "证候量化打分",
            "表里有长文本列（症状/舌脉描述），先量化成评分再进模型", {}, est=3,
            caveats=["证候条目映射需中医师确认，规则不能代替辨证"]))
        notes.append("文本列只做量化：要把自由文本抽成结构化字段，请切到「数据类型：文本」。")
    return cands, notes


# ---------------------------------------------------------------------------
# 影像：分割 → 组学 / 深度学习 → 建模
# ---------------------------------------------------------------------------
def _plan_imaging(q: str, p: Profile) -> tuple[list, list]:
    cands: list[dict] = []
    notes: list[str] = []
    root = p.image_dir or ""
    clinical = {"clinical": p.clinical} if p.clinical else {}
    outcome = {"outcome": p.outcome} if p.outcome else {}

    if not root:
        notes.append("还没填影像目录：多数影像方法需要 images/ 与（可选）masks/ 两个子目录。")

    if p.has_mask:
        # 有勾画：先提特征，再建模，这是最稳的一条
        cands.append(_cand(
            "kunai_std.adapters:radiomics_run", "影像组学全流程（特征 → 筛选 → 建模 → 报告）",
            "影像与勾画已配对，可以直接走完整条链",
            {"root": root, **clinical, **outcome, "task": "classification"},
            est=60, caveats=["先抽 3 例看 Dice 与勾画范围；分割错了后面全是噪声"]))
        cands.append(_cand(
            "kunai_std.adapters:radiomics_extract", "单例特征提取（先验证流程）",
            "跑全量之前先确认一例的特征表合理", {"classes": "firstorder,shape,glcm"},
            est=10, caveats=["换 bin_width 会让纹理特征整体漂移，跨批次必须固定"]))
    else:
        # 没有勾画：先把数据整理好、训一个分割器，再回到组学
        cands.append(_cand(
            "kunai_std.dl.segmentation:prepare_cases", "分割数据准备（影像/掩膜配对与切片筛选）",
            "没有现成勾画时，先整理成可训练的 images/ + masks/ 结构",
            {"root": root}, est=15,
            caveats=["min_fg_pixels 太小会把空切片混进训练集"]))
        cands.append(_cand(
            "kunai_std.adapters:dl_seg_train", "U-Net 分割训练",
            "有少量标注后先训一个基线分割器，再交给组学",
            {"root": root, "epochs": 40}, est=600,
            caveats=["2D 切片级训练；层厚大的序列要先重采样到各向同性"]))

    # 分类任务：目录即数据集（classA/、classB/）
    cands.append(_cand(
        "kunai_std.adapters:dl_train", "图像分类训练（目录即数据集）",
        "已按类别分好目录时，直接训 CNN 基线",
        {"data_dir": root, "epochs": 10, "backbone": "resnet18", "size": 224}, est=300,
        caveats=["目录需按 classA/、classB/ 命名；小样本先用 pretrained，别从零训"]))
    if p.has_mask:
        cands.append(_cand(
            "kunai_std.adapters:dl_gradcam", "Grad-CAM 可解释性",
            "分类模型要给医生看「看的是不是病灶」", {}, est=20,
            caveats=["热图落在体外说明模型学的是伪影或标记"]))

    if p.outcome:
        cands.append(_cand(
            "kunai_std.ml.train:train_classifier", "组学特征 + 临床变量联合建模",
            "影像特征提出来以后，和临床表合并再建模，通常比单模态好",
            {"outcome": p.outcome, "model": "logistic"}, est=10,
            caveats=["特征数远大于样本时先做筛选，否则 AUC 虚高"]))
    if p.n_centers >= 2:
        cands.append(_cand(
            "kunai_std.stats.mixed:mixed_model", "混合效应模型（中心作随机效应）",
            f"影像来自 {p.n_centers} 个中心，设备与协议差异会进特征", {}, est=6))

    notes.append("多序列/多模态（CT+MRI、平扫+增强）先在「影像工具 → 多模态配准」对齐，"
                 "再提特征；直接混着提会把两种灰度的统计量当同一变量。")
    notes.append("勾画质量决定上限：建议先随机抽 10% 病例，由第二位医师复勾算 Dice。")
    return cands, notes


# ---------------------------------------------------------------------------
# 文本：抽取 → 结构化 → 再回到表格
# ---------------------------------------------------------------------------
def _plan_text(q: str, p: Profile) -> tuple[list, list]:
    cands: list[dict] = []
    notes: list[str] = []
    folder = p.text_dir or ""

    if not folder:
        notes.append("还没填文本目录：跑之前请把病历/报告导出为 txt 或 csv 放在同一目录。")

    cands.append(_cand(
        "kunai_std.agent.loop:run_agent", "智能体抽取（自由文本 → 结构化字段）",
        "文本要先变成表，后面才谈得上统计与建模",
        {"question": q or "从病历文本中抽取结构化字段（主诉、诊断、检验、用药）"}, est=30,
        caveats=["抽取结果必须人工核对：大模型会补出原文没有的数值"]))
    cands.append(_cand(
        "kunai_std.llm.guard:check_outbound", "外发前敏感信息检查",
        "文本要送外部服务前先扫一遍姓名/住院号/电话", {}, est=1,
        caveats=["这是正则+词表的兜底，不能替代人工终审"]))
    if any(k in q for k in ("证候", "舌", "脉", "中医", "辨证")):
        cands.append(_cand(
            "kunai_std.tcm:syndrome_score", "证候量化打分",
            "中医文本里症状/舌脉描述可先按条目量化，再做统计", {}, est=3,
            caveats=["条目与权重需中医师确认，规则不能代替辨证"]))
    cands.append(_cand(
        "kunai_std.stats.describe:describe_data", "抽取成表后的数据描述",
        "抽出来的表先看分布与缺失，再决定用哪种统计", {}, est=2,
        caveats=["注意缺失是否与病情轻重相关（非随机缺失）"]))
    notes.append("抽取 → 表格 → 统计是串行流程；不要跳过人工核对直接拿抽取结果建模。")
    return cands, notes


def narrate(result: dict, use_llm: bool = False) -> str:
    """把候选清单写成一段中文建议（可选走本地 LLM，失败则用模板）。"""
    lines = [f"针对「{result.get('question', '')}」，建议按下列顺序推进："]
    for i, c in enumerate(result.get("candidates", []), 1):
        lines.append(f"{i}. **{c['title']}** —— {c['reason']}（约 {c['est_seconds']} 秒）")
        for cv in c.get("caveats", []):
            lines.append(f"   - 注意：{cv}")
    if use_llm:
        try:
            from .client import ask

            prompt = ("把下面的分析计划改写成 3 句话的中文建议，保留方法名，不要新增方法：\n"
                      + "\n".join(lines))
            return ask(prompt, system="你是临床研究方法学顾问，只做语言润色，不改变方法选择。")
        except Exception:
            pass
    return "\n".join(lines)
