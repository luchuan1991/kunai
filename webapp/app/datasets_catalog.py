"""公开数据集目录：条目骨架 + 数据落位检测。

为什么要单独一份目录，而不是散在前端
----------------------------------
1. 条目会持续增加（用户后续提供更多数据），前端不该每加一条就改一次 JS；
2. 每条要标「已接入 / 待补充」，判断依据是**磁盘上有没有文件**，这只有后端知道；
3. 数据集元信息（来源、访问方式、许可）是研究资产，应该只有一份，网页/命令行/
   以后的论文 Methods 都从这里取。

条目来源
--------
初始骨架取自 med.newboat.top（诺维医研资料库）的公开条目：4 个公开数据库的原版
与清洗版、以及基于它们做的衍生变量（NHANES/CHARLS 数据提取）。

边界：科研软件（EndNote/GraphPad/RStudio 等 14 项）不在这里 —— 它们是工具不是数据，
已归到「科研工具」页（见 ``tool_service.SOFTWARE``）。账号代充类条目一律不纳入。

「规模」「许可」这类会变、又容易记错的字段，只写能确认的部分，其余标「以官网为准」。
宁可少写，不可写错：医生会拿这些去写 Methods。
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from .config import VAR_DIR  # noqa: F401  （保证 config 先加载，REPO 路径可用）
from . import gap_service

REPO = Path(gap_service.REPO_ROOT)

#: 数据落位处：放 <id>.csv 或 <id>/ 目录即视为「已接入」
DATA_DIRS = [REPO / "_data" / "datasets", REPO / "_data" / "external"]

KINDS = [
    {"id": "database", "cn": "公开数据库", "desc": "原始队列/调查数据，需按各自规则申请或下载"},
    {"id": "derived", "cn": "衍生变量", "desc": "在公开数据库上算好的指标，可直接建模"},
    {"id": "preset", "cn": "平台预装库", "desc": "随平台预装的外部公开库与参考库，装好即可调用"},
]


def _db(cid: str, name: str, en: str, source: str, access: str, period: str,
        scale: str, tags: list[str], desc: str, official: str,
        note: str = "") -> dict:
    return {
        "id": cid, "kind": "database", "name": name, "en": en, "cn": name,
        "source": source, "access": access, "period": period, "scale": scale,
        "tags": tags, "desc": desc, "official": official, "parent": "",
        "note": note, "status": "pending",
    }


def _derived(cid: str, cn: str, en: str, parent: str, desc: str) -> dict:
    return {
        "id": cid, "kind": "derived", "name": cn, "en": en, "cn": cn,
        "source": "NHANES" if parent == "nhanes" else "CHARLS",
        "access": "随母库授权", "period": "与母库一致", "scale": "与母库一致",
        "tags": [], "desc": desc, "official": "", "parent": parent,
        "note": "衍生变量口径以原文献为准；接入后应附计算脚本。",
        "status": "pending",
    }


DATASETS: list[dict] = [
    # ---------------- 公开数据库 ----------------
    _db("nhanes", "NHANES", "National Health and Nutrition Examination Survey",
        "美国 CDC / NCHS", "公开下载（无需申请）",
        "1999–2000 起每 2 年一周期；另有 1971–1994 的 NHANES I–III",
        "每周期约 5,000 人（以官网为准）",
        ["横断面", "营养", "流行病学", "美国人群"],
        "美国国家健康与营养调查：问卷 + 体格检查 + 实验室检测，是营养流行病学最常用的公开数据源。"
        "按周期分文件下载，需自行合并人口学、饮食、实验室等模块。",
        "https://www.cdc.gov/nchs/nhanes/",
        "组合分析需注意 2 年权重与多周期权重的正确用法。"),
    _db("charls", "CHARLS", "China Health and Retirement Longitudinal Study",
        "北京大学国家发展研究院", "注册申请（需说明研究用途）",
        "2011 年基线，2013/2015/2018/2020 随访", "基线约 1.7 万人，45 岁及以上",
        ["纵向队列", "中老年", "中国人群", "健康老龄化"],
        "中国健康与养老追踪调查：家庭与个人层面的健康、经济、社会支持信息，"
        "适合做中老年慢性病、功能衰退与照护研究。",
        "https://charls.pku.edu.cn/",
        "跨波次合并需按 ID 与波次对齐，失访需做敏感性分析。"),
    _db("chns", "CHNS", "China Health and Nutrition Survey",
        "中国疾控中心营养与健康所 / 北卡罗来纳大学", "申请获取（需说明用途）",
        "1989 年起多次追踪", "覆盖多省市家庭与个体（以官网为准）",
        ["纵向队列", "营养", "中国人群"],
        "中国健康与营养调查：膳食摄入、体格测量与慢性病指标的长期追踪，"
        "适合营养变迁与慢病风险研究。",
        "https://www.cpc.unc.edu/projects/china",
        "不同年份覆盖省份有调整，跨年比较前先核对抽样框。"),
    _db("mimic4", "MIMIC-IV", "Medical Information Mart for Intensive Care IV",
        "MIT-LCP / Beth Israel Deaconess Medical Center", "认证申请（PhysioNet + CITI 培训）",
        "2008–2019 年住院；后续版本有更新", "数十万次住院记录（以官网为准）",
        ["ICU", "电子病历", "真实世界", "需伦理培训"],
        "重症监护真实世界数据库：生命体征、检验、用药、影像报告与结局，"
        "是脓毒症、AKI、机械通气等方向的主流数据源。",
        "https://physionet.org/content/mimiciv/",
        "必须完成 CITI 培训并签署数据使用协议；禁止二次分发原始数据。"),
    _db("nhanes_clean", "NHANES 清洗版", "NHANES cleaned",
        "第三方整理", "离线镜像（站内提供）",
        "与 NHANES 一致", "与母库一致",
        ["已清洗", "合并模块", "开箱可用"],
        "把 NHANES 各周期的人口学、饮食、实验室模块按研究习惯预先合并好的版本，"
        "省掉模块拼接与变量重编码。口径需与原库核对。",
        "https://www.cdc.gov/nchs/nhanes/",
        "清洗规则必须随数据一起提供，否则结果无法复现。"),
    _db("charls_clean", "CHARLS 清洗版", "CHARLS cleaned",
        "第三方整理", "离线镜像（站内提供）",
        "与 CHARLS 一致", "与基线一致",
        ["已清洗", "纵向合并", "开箱可用"],
        "按 ID 与波次合并好的 CHARLS 面板数据，含常用慢病与功能指标。"
        "使用前需核对其变量编码与原始码本的对应关系。",
        "https://charls.pku.edu.cn/",
        "清洗版不可替代码本；投稿时方法学要写清清洗规则。"),
]

# ---------------- 衍生变量（数据提取） ----------------
# (id, 中文, 英文/缩写, 母库, 一句话口径)
_DERIVED = [
    ("le8", "LE8 生命 8 要素", "Life's Essential 8", "nhanes",
     "AHA 心血管健康评分，由饮食、体力活动、吸烟、睡眠、BMI、血脂、血糖、血压 8 项合成，0–100 分。"),
    ("dii", "DII 饮食炎症指数", "Dietary Inflammatory Index", "nhanes",
     "基于膳食成分的炎症潜力评分，正值偏促炎、负值偏抗炎。"),
    ("pa", "PA 各类体力活动", "Physical Activity", "nhanes",
     "按工作、交通、休闲等维度拆分的体力活动量与达标情况。"),
    ("nafld", "NAFLD + ALT 非酒精性脂肪肝", "NAFLD / ALT", "nhanes",
     "以 ALT 与代谢指标组合判定的脂肪肝风险指标。"),
    ("egfr", "eGFR 肾小球滤过率", "eGFR", "nhanes",
     "按 CKD-EPI 等公式由肌酐（必要时加胱抑素 C）估算的肾功能。"),
    ("hei", "HEI 健康饮食指数", "Healthy Eating Index", "nhanes",
     "对照美国膳食指南的饮食质量评分，常用 HEI-2015。"),
    ("amed", "aMED 替代地中海饮食评分", "alternative Mediterranean Diet", "nhanes",
     "地中海饮食依从性评分（0–9），越高越接近地中海模式。"),
    ("dash", "DASH 控制高血压饮食指数", "DASH score", "nhanes",
     "DASH 饮食依从性评分，用于高血压与心血管风险研究。"),
    ("medi", "MEDI 分量指数", "Mediterranean Diet Index", "nhanes",
     "地中海饮食指数的分量构成，可拆到食物组层面。"),
    ("cvd", "CVD 心血管疾病", "Cardiovascular Disease", "nhanes",
     "自报与问卷判定复合的心血管疾病史（心梗、卒中、心衰、冠心病）。"),
    ("all_cause", "全因死亡率", "all-cause mortality", "nhanes",
     "通过 NDI 链接的死亡随访数据，需配合随访年数计算生存时间。"),
    ("cognitive", "认知障碍", "cognitive disorder", "nhanes",
     "基于 CERAD、动物流畅性等认知测试组合判定的认知功能受损。"),
    ("sarcopenia", "肌少症", "sarcopenia", "nhanes",
     "按 AWGS 或 EWGSOP 标准，用握力、肌肉量与步速组合判定。"),
    ("prostate", "前列腺癌", "prostate cancer", "nhanes",
     "自报前列腺癌病史，常用于男性肿瘤风险因素分析。"),
    ("coffee", "咖啡消费", "coffee consumption", "nhanes",
     "24 小时膳食回顾中的咖啡摄入量与饮用模式。"),
    ("htg", "HTG 高甘油三酯血症", "hypertriglyceridemia", "nhanes",
     "按甘油三酯阈值（如 ≥150 mg/dL 或 ≥5.6 mmol/L）分层。"),
    ("hrv", "心率变异性", "heart rate variability", "nhanes",
     "由心电记录导出的时域/频域指标，反映自主神经功能。"),
    ("aldehydes", "血清醛", "aldehydes", "nhanes",
     "血清醛类化合物暴露水平，属环境暴露标志物。"),
    ("liver", "肝酶", "liver enzymes", "nhanes",
     "ALT、AST、GGT、ALP 等肝功能指标及其异常分层。"),
    ("cdai", "综合膳食抗氧化指数", "CDAI", "nhanes",
     "膳食抗氧化营养素综合评分，值越高抗氧化摄入越充足。"),
    ("phenoage", "PhenoAge 表型年龄", "PhenoAge", "nhanes",
     "由多项临床生物标志物推算的表型年龄，与生物学衰老相关。"),
    ("hypertension", "高血压", "hypertension", "nhanes",
     "按血压测量值与自报服药史判定的高血压。"),
    ("depression", "抑郁症", "depression (PHQ-9)", "nhanes",
     "PHQ-9 量表评分及阈值分层的抑郁状态。"),
    ("bowel", "便秘与腹泻", "diarrhea and constipation", "nhanes",
     "基于排便频率问卷判定的肠道症状。"),
    ("probiotic", "益生菌益生元", "probiotic / prebiotic", "nhanes",
     "膳食补充剂中的益生菌与益生元使用情况。"),
    ("yogurt", "酸奶消费", "yogurt consumption", "nhanes",
     "膳食回顾中的酸奶摄入量与频率。"),
    ("ckd", "慢性肾脏病", "CKD", "nhanes",
     "按 eGFR 与白蛋白尿分期的 CKD 判定（KDIGO）。"),
    ("acr", "白蛋白肌酐比值", "ACR", "nhanes",
     "尿白蛋白与尿肌酐比值，是糖尿病肾病与内皮损伤的常用标志。"),
    ("sdi", "可持续饮食指数", "SDI-US", "nhanes",
     "兼顾健康与环境影响的饮食可持续性评分。"),
    ("voc", "挥发性有机化合物", "VOC", "nhanes",
     "血/尿中挥发性有机物代谢物，属环境暴露指标。"),
    ("kidney_stone", "肾结石", "kidney stones", "nhanes",
     "自报肾结石病史，常用于代谢与饮食因素研究。"),
    ("bmd", "骨质疏松症", "BMD / osteoporosis", "nhanes",
     "骨密度测量值与 T 值分层的骨质疏松判定。"),
    ("egg", "全蛋消费", "egg consumption", "nhanes",
     "膳食回顾中的鸡蛋摄入量，常与血脂、心血管结局关联分析。"),
    ("alp", "血清碱性磷酸酶", "ALP", "nhanes",
     "碱性磷酸酶水平，涉及肝胆与骨代谢。"),
    ("wwi", "体重调整腰围指数", "WWI", "nhanes",
     "腰围除以体重平方根，是中心性肥胖的新指标。"),
    ("pahs", "多环芳烃", "PAHs", "nhanes",
     "尿中多环芳烃代谢物，反映燃烧与饮食来源暴露。"),
    ("sleep", "睡眠障碍", "sleep disorder", "nhanes",
     "睡眠时长与睡眠问题问卷（SLQ）判定。"),
    ("cvf", "心血管适应性", "cardiovascular fitness", "nhanes",
     "次极量运动试验推算的心肺适能指标。"),
    ("fev1", "肺功能", "FEV1", "nhanes",
     "第一秒用力呼气容积及 FEV1/FVC 比值，用于气流受限判定。"),
    ("hbv", "乙型肝炎病毒", "HBV", "nhanes",
     "乙肝表面抗原、核心抗体等血清学标志。"),
    ("activity_pattern", "24 小时活动表型", "24h activity pattern", "nhanes",
     "由加速度计数据归纳的日活动模式（久坐/轻度/中高强度分布）。"),
    ("cadmium", "血镉", "blood cadmium", "nhanes",
     "血镉浓度，重金属暴露与肾损伤研究的常用指标。"),
    ("nlr", "中性粒细胞淋巴细胞比率", "NLR", "nhanes",
     "血常规来源的炎症指标，NLR 升高提示系统性炎症。"),
    ("charls_cognitive", "认知障碍（CHARLS）", "cognitive disorder", "charls",
     "基于 CHARLS 认知模块（定向、记忆、计算）判定的认知受损。"),
    ("charls_sarcopenia", "肌肉减少症（CHARLS）", "sarcopenia", "charls",
     "按 CHARLS 握力与人体测量数据判定的肌少症。"),
]

for _id, _cn, _en, _parent, _desc in _DERIVED:
    DATASETS.append(_derived(_id, _cn, _en, _parent, _desc))


# ---------------- 内置库的拆法 ----------------
# agent_catalog.DATABASES 是「内置库」的唯一清单，智能体任务靠它 @ 调用。
# 数据集页把这份清单拆成两处显示：
#   - 外部公开库 → 公开数据集分区的「平台预装库」组（随库预装、只读、可直接调用）
#   - 本机自有资产（缓存、仓库 data/、本地导入的中药库）→ 本地数据库分区
# 两处都只做展示，不改 DATABASES 本身，智能体那边的 @ 调用不受影响。
LOCAL_DB_SLUGS = frozenset({"pmid-cache", "kunai-external", "tcmsp"})

#: 本地资产各自的获取方式与一句话说明（说明取自 DATABASES 的 summary）。
_LOCAL_DB_ACCESS = {
    "pmid-cache": "本机缓存（var/agent/workspaces）",
    "kunai-external": "本机目录（仓库根 data/，存在才启用）",
    "tcmsp": "本地导入（app.tcmsp_import）",
}


def _preset_access(manifest: dict) -> str:
    """内置库的获取方式：按 manifest 里凭哪种方式探测来判断。"""
    if manifest.get("refdata"):
        return "随平台预装（云主机参考库）"
    if manifest.get("loader"):
        return "随平台预装（库内离线加载）"
    if manifest.get("dir"):
        return "本机目录（存在才启用）"
    if manifest.get("hosts"):
        return "在线（需出网授权）"
    return "随平台预装"


def _preset_items() -> tuple[list[dict], list[dict]]:
    """把内置库拆成（公开数据集条目, 本地数据库条目）。

    状态沿用 agent_catalog 的探测口径（refdata 目录在不在、loader 能否导入），
    这样数据集页与技能市场的状态不会各说各话。
    """
    from . import agent_catalog

    public: list[dict] = []
    local: list[dict] = []
    for d in agent_catalog.DATABASES:
        slug = d["slug"]
        manifest = agent_catalog._probe_manifest(d.get("manifest") or {}, {})
        is_local = slug in LOCAL_DB_SLUGS
        item = {
            "id": slug, "name": d["name"], "en": d.get("version") or "",
            "cn": d["name"], "source": "本机资产" if is_local else "随平台预装",
            "access": (_LOCAL_DB_ACCESS.get(slug) if is_local
                       else _preset_access(manifest)),
            "period": "", "scale": "", "tags": [d.get("discipline") or "通用"],
            "desc": d.get("summary") or "", "official": "", "parent": "",
            "note": "", "status": "ready" if manifest.get("available") else "pending",
            # preset 条目不落在 _data/datasets 下，抽屉里不显示落位路径/形状，
            # 改显示实际位置（refdata 路径或 loader 名）。
            "preset": True, "loc": str(manifest.get("detail") or ""),
        }
        if is_local:
            local.append({**item, "kind": "local"})
        else:
            public.append({**item, "kind": "preset"})
    return public, local


PRESET_PUBLIC, PRESET_LOCAL = _preset_items()




#: 外部导航：不是本站托管的数据，也不计入条目数。只放"去哪里找"的入口，
#: 每条必须写清它到底是什么 —— 把资讯站说成"数据集库"会让人白跑一趟。
PORTALS: list[dict] = [
    {
        "id": "selectdataset",
        "name": "五号数据雷达",
        "en": "SelectDataset",
        "url": "https://www.selectdataset.com/",
        "icon": "misc",
        "desc": "数据要素行业资讯站：公共数据资源登记动态、数据产品上新与数据交易信息。",
        "note": "偏向数据要素产业资讯，不是医学队列数据库。收录的是登记/上架信息，"
                "数据可用性、授权范围与更新频率都要回到原始登记方核对。",
        "tags": ["外部目录", "数据产品"],
    },
    {
        "id": "uci",
        "name": "UCI 机器学习库",
        "en": "UCI Machine Learning Repository",
        "url": "https://archive.ics.uci.edu/",
        "icon": "data",
        "desc": "加州大学欧文分校维护的机器学习数据集仓库，官网自述收录 690 个数据集，"
                "Iris、Adult、Heart Disease 等经典数据都出自这里。",
        "note": "许可与字段说明逐数据集不同，下载前看该数据集页的引用要求；"
                "不少是教学用小样本，规模与临床适用性要自行评估。教学/方法验证可以，"
                "直接当临床证据不够。",
        "tags": ["外部目录", "机器学习", "经典数据集"],
    },
]


def _index_data_dirs() -> list[tuple[Path, dict[str, Path], dict[str, Path]]]:
    """一次枚举每个数据目录，避免每个条目重复 stat 数百个候选路径。"""
    indexes = []
    for directory in DATA_DIRS:
        files: dict[str, Path] = {}
        folders: dict[str, Path] = {}
        try:
            with os.scandir(directory) as entries:
                for entry in entries:
                    if entry.is_file():
                        files[entry.name] = directory / entry.name
                    elif entry.is_dir():
                        folders[entry.name] = directory / entry.name
        except OSError:
            pass
        indexes.append((directory, files, folders))
    return indexes


def _detect(ds_id: str, *, indexes=None) -> dict | None:
    """看磁盘上有没有这份数据：``<id>.csv`` 或 ``<id>/`` 目录。

    有文件才算「已接入」。小 CSV 顺手计数；大表只读表头，避免打开目录时
    为了显示状态而完整扫描几 GB 的文件。
    """
    for d, files, folders in (indexes or _index_data_dirs()):
        for ext in (".csv", ".xlsx", ".dta", ".sav", ".parquet"):
            f = files.get(f"{ds_id}{ext}")
            if f is not None:
                info = {"path": str(f.relative_to(REPO)).replace("\\", "/"),
                        "format": ext.lstrip("."), "rows": None, "cols": None}
                if ext == ".csv":
                    try:
                        import csv

                        size = f.stat().st_size
                        with f.open(encoding="utf-8", errors="ignore", newline="") as fh:
                            info["cols"] = len(next(csv.reader(fh), []))
                            # 大表只在首屏读取表头；逐行计数会让每次打开都读完整个文件。
                            if size <= 16 * 1024 * 1024:
                                info["rows"] = max(0, sum(1 for _ in fh))
                    except Exception:  # noqa: BLE001  读不了也不该让目录挂掉
                        pass
                return info
        folder = folders.get(ds_id)
        if folder is not None:
            files = sorted(p.name for p in folder.glob("*") if p.is_file())
            if files:
                return {"path": str(folder.relative_to(REPO)).replace("\\", "/"),
                        "format": "folder", "rows": None, "cols": None,
                        "files": files[:20], "n_files": len(files)}
    return None


def catalog() -> dict:
    items = []
    manifest = DATA_DIRS[0] / "kunai-cohort" / "kunai-manifest.json"
    if manifest.is_file():
        meta = json.loads(manifest.read_text(encoding="utf-8"))
        cohort = _db("kunai-cohort", "Kunai 医工研究示例库", "Kunai Research Cohort",
                     "本机导入", "研究示例", "见配套清单", f"{meta['count']:,} 份文件",
                     ["CT", "MRI", "病理", "超声", "皮肤影像", "临床", "生存分析"],
                     "含影像、掩膜、临床变量和结局表。按原始相对路径与 SHA-256 校验，可在研究方案中复算。", "")
        cohort.update(status="ready", data={"format": "folder", "path": "_data/datasets/kunai-cohort",
                                            "n_files": meta["count"], "files": ["kunai-manifest.json"],
                                            "rows": None, "cols": None})
        items.append(cohort)
    data_indexes = _index_data_dirs()
    for ds in DATASETS:
        hit = _detect(ds["id"], indexes=data_indexes)
        item = dict(ds)
        item["status"] = "ready" if hit else "pending"
        item["data"] = hit
        items.append(item)
    # 内置库里的外部公开库并进公开数据集；本机资产另行给出，供「本地数据库」分区显示。
    for it in PRESET_PUBLIC:
        items.append({**it, "data": None})
    counts = {k["id"]: 0 for k in KINDS}
    ready = 0
    for it in items:
        counts[it["kind"]] = counts.get(it["kind"], 0) + 1
        if it["status"] == "ready":
            ready += 1
    return {
        "kinds": [{**k, "count": counts.get(k["id"], 0)} for k in KINDS],
        "items": items,
        "n_total": len(items),
        "n_ready": ready,
        # local 条目与 preset 条目同形：都带 data=None，前端两种卡片读同一套字段。
        "local": [{**it, "data": None} for it in PRESET_LOCAL],
        "portals": PORTALS,
        "data_dirs": [str(d.relative_to(REPO)).replace("\\", "/") for d in DATA_DIRS],
    }


def find(ds_id: str) -> dict | None:
    for it in catalog()["items"]:
        if it["id"] == ds_id:
            return it
    return None
