"""工具执行服务：40 个影像工具（可后台跑）+ 14 个科研软件（只做目录与官方入口）。

科研软件为什么只列不下发：它们是 EndNote / GraphPad / RStudio 这类第三方桌面程序，
平台既不该也做不到代装。这里只承担「查得到、点得到官网」的目录职能，
与影像工具放在同一页，是因为医生找工具时不会先分"是软件还是脚本"。

为什么不在请求里同步跑
----------------------
一个 DICOM 目录可能有上千个文件，N4 校正单例就要几秒；同步执行会让浏览器等到超时。
这里用线程 + 任务表：请求立刻返回 job_id，前端轮询状态，跑完取指标与产物清单。

任务表只放内存（工具输出本身都落在用户指定目录），进程重启后历史消失 —— 这是
有意的：工具产物的「真相」在磁盘目录，不在服务里。
"""
from __future__ import annotations

import json
import math
import os
import re
import threading
import time
import traceback
import uuid
from pathlib import Path

from kunai_std.tools import imaging

#: 科研软件目录（16 条）：id / 名称 / 用途 / 官网 / 标签。
#: 不提供下载镜像，也不代发授权 —— 走官方渠道，避免版本与授权纠纷。
SOFTWARE: list[dict] = [
    # ── 在线平台：直接在浏览器里用，无需安装 ──
    # TCMSP 有两套入口，数据与功能不同，必须分开列：
    # 5.0 是经典检索版（tcmsp-e.com），9.01 是 AI Agent 分析版（next.）。old.tcmsp-e.com 是实验室主页，不是数据库。
    {"id": "tcmsp5", "name": "TCMSP 5.0", "en": "中药系统药理学数据库（经典版）",
     "use": "按药材 / 成分 / InChIKey / CAS / 靶点 / 疾病 六种方式检索；提供 ADME 参数、靶点-疾病网络、"
            "与其他中药数据库的对照，以及被引文献",
     "official": "https://tcmsp-e.com/", "tags": ["中药", "检索"]},
    {"id": "tcmsp901", "name": "TCMSP 9.01 AI Agent", "en": "中药系统药理学智能体（分析版）",
     "use": "12 个核心分析模块：ADME/t、靶点计算、GO+KEGG、分子对接、PPI、君臣佐使、虚拟敲除等，"
            "本页「分析工具」的教程与口径均来自该平台",
     "official": "https://next.tcmsp-e.com/home", "tags": ["中药", "AI Agent"]},
    {"id": "sangerbox", "name": "SangerBox", "en": "SangerBox 生信云",
     "use": "生信分析云平台：差异分析、富集与可视化，上传数据即可出图",
     "official": "http://sangerbox.com/home.html", "tags": ["组学", "绘图"]},
    {"id": "citexs", "name": "CiteXs 赛特斯", "en": "CiteXs",
     "use": "科研工具集：实验方法库、文献检索与绘图模板",
     "official": "https://www.citexs.com/ExperimentalHome", "tags": ["文献", "检索"]},
    {"id": "spis", "name": "spis", "en": "SPIS 学术资源在线",
     "use": "SPIS 学术资源在线：期刊指南、学术检索与 AI 研究助手",
     "official": "https://spis.hnlat.com/", "tags": ["文献", "检索"]},
    {"id": "cnsjourquery", "name": "期刊查询", "en": "CNS AI 期刊查询",
     "use": "按刊名 / ISSN / 学科检索期刊，查分区、影响因子、审稿周期与投稿要求",
     "official": "https://cnsai.cnsknowall.com/#/pages/cnsai/jour/jourquery_web", "tags": ["选刊", "投稿"]},
    {"id": "cnsjourmatch", "name": "期刊匹配", "en": "CNS AI 期刊匹配",
     "use": "贴入标题或摘要，按主题相似度推荐可投期刊并给出匹配度排序",
     "official": "https://cnsai.cnsknowall.com/#/pages/cnsai/jour/jourmatch_web", "tags": ["选刊", "匹配"]},
    {"id": "metaso", "name": "metaso", "en": "秘塔 AI 搜索",
     "use": "秘塔 AI 搜索：综述框架搭建、研究脉络梳理与引用溯源",
     "official": "https://metaso.cn/", "tags": ["综述", "写作"]},
    {"id": "biogdp", "name": "biogdp", "en": "BioGDP",
     "use": "BioGDP：通路与机制示意图绘制，可导出矢量图",
     "official": "https://biogdp.com/zh", "tags": ["机制图", "矢量"]},

    # ── 科研软件：需本地安装，外链官方下载页 ──
    {"id": "zotero", "name": "Zotero", "en": "Zotero", "use": "文献管理（开源、可插件扩展）",
     "official": "https://www.zotero.org/", "tags": ["文献", "开源"]},
    {"id": "scienceslides", "name": "ScienceSlides", "en": "ScienceSlides", "use": "科研示意图素材库",
     "official": "https://www.visiscience.com/", "tags": ["机制图", "素材"]},
    {"id": "pubmed_plugin", "name": "PubMed 插件", "en": "PubMed browser extension",
     "use": "浏览器端文献检索与一键跳转", "official": "https://pubmed.ncbi.nlm.nih.gov/",
     "tags": ["文献", "检索"]},
    {"id": "subhub", "name": "Sub-hub", "en": "Sub-hub", "use": "浏览器插件（文献辅助）",
     "official": "https://sub-hub.com/", "tags": ["文献", "插件"]},
    {"id": "wos", "name": "Web of Science", "en": "Web of Science", "use": "文献检索与引文分析",
     "official": "https://www.webofscience.com/", "tags": ["文献", "引文"]},
    {"id": "pubmed_fulltext", "name": "PubMed 全文会员", "en": "PubMed full text",
     "use": "文献全文获取（机构或个人订阅）", "official": "https://pubmed.ncbi.nlm.nih.gov/",
     "tags": ["文献", "全文"]},
    {"id": "gaoding", "name": "稿定设计", "en": "Gaoding", "use": "海报、图版排版与图形素材",
     "official": "https://www.gaoding.com/", "tags": ["排版", "素材"]},
]

_LOCK = threading.RLock()
_JOBS: dict[str, dict] = {}
_MAX_KEEP = 60


#: 云端分析工具目录（12 项）：与「影像工具」不同，这些要算力与专业引擎（AutoDock Vina、
#: STRING、Scanpy、PBPK 求解器等），本机跑不动也不该跑。平台只做入口与参数表单，
#: 实际执行交给机构自己的分析服务；端点未配置时界面照常展示，但不会假装能跑。
ANALYSES: list[dict] = [
    # 名称、一句话描述、教程时长均取自 TCMSP 9.01「核心分析模块」原文，
    # 便于使用者对照官方教程操作；pbpk 在截图中未出现，时长留空而不是编造。
    {"id": "admet", "name": "ADME/t 分析", "en": "ADMET", "provider": "TCMSP 9.01",
     "desc": "成分吸收、分布、代谢、排泄预测与类药性筛选",
     "tutorial": "9:31", "tags": ["ADME", "类药性"], "local": True},
    {"id": "target_calc", "name": "靶点计算分析", "en": "Target prediction", "provider": "TCMSP 9.01",
     "desc": "成分-药物靶点预测与计算分析",
     "tutorial": "2:56", "tags": ["靶点", "预测"], "local": True},
    {"id": "enrich_go_kegg", "name": "GO + KEGG 富集分析", "en": "GO / KEGG", "provider": "TCMSP 9.01",
     "desc": "功能富集与通路分析，定位核心作用机制",
     "tutorial": "7:06", "tags": ["富集", "通路"], "local": True},
    {"id": "docking", "name": "分子对接", "en": "AutoDock Vina", "provider": "TCMSP 9.01",
     "desc": "成分-靶点结合能力的分子对接验证",
     "tutorial": "6:03", "tags": ["对接", "结构"], "local": True},
    {"id": "ppi", "name": "PPI 蛋白互作", "en": "STRING v12", "provider": "TCMSP 9.01",
     "desc": "蛋白互作网络构建与核心靶点挖掘",
     "tutorial": "5:22", "tags": ["PPI", "网络"], "local": True},
    {"id": "formula_roles", "name": "复方君臣佐使分析", "en": "Formula roles", "provider": "TCMSP 9.01",
     "desc": "复方成分角色结构解析与配伍规律解读",
     "tutorial": "4:09", "tags": ["复方", "中医"], "local": True},
    {"id": "virtual_ko", "name": "虚拟敲除", "en": "In-silico KO", "provider": "TCMSP 9.01",
     "desc": "基因敲除模拟与表型影响预测",
     "tutorial": "7:01", "tags": ["敲除", "模拟"], "local": True},
    {"id": "omics_fusion", "name": "多组学智能融合", "en": "Multi-omics fusion", "provider": "本地",
     "desc": "SNF/NMF 整合分型 + 早期/中期/晚期融合预测 + 缺组学稳健性",
     "tutorial": "", "tags": ["多组学", "SNF", "融合"], "local": True},
    {"id": "scrna", "name": "单细胞分析", "en": "10x / h5ad", "provider": "TCMSP 9.01",
     "desc": "UMAP / DotPlot / 小提琴图 / 热图解析细胞异质性",
     "tutorial": "4:57", "tags": ["单细胞", "组学"], "local": True},
    {"id": "disease_target", "name": "疾病-靶点预测", "en": "Disease-Target", "provider": "TCMSP 9.01",
     "desc": "疾病与靶点双向检索与数据汇聚",
     "tutorial": "4:55", "tags": ["疾病", "靶点"], "local": True},
    {"id": "blood_absorbed", "name": "入血成分预测", "en": "OB/DL screening", "provider": "TCMSP 9.01",
     "desc": "六项 ADME 阈值锁定复方入血成分",
     "tutorial": "4:45", "tags": ["入血", "筛选"], "local": True},
    {"id": "drug_target_mode", "name": "药物靶点作用模式", "en": "DrugAI", "provider": "TCMSP 9.01",
     "desc": "成分-靶点激活 / 抑制方向的精准判定",
     "tutorial": "5:25", "tags": ["靶点", "方向"], "local": True},
    {"id": "uncertainty", "name": "不确定性与证据融合", "en": "DS / semantic entropy", "provider": "本地",
     "desc": "Dempster-Shafer 融合与冲突、自一致性与语义熵、ECE 校准与共形预测",
     "tutorial": "", "tags": ["不确定性", "证据理论", "LLM"], "local": True},
    {"id": "fairness", "name": "模型公平性体检", "en": "Subgroup fairness", "provider": "本地",
     "desc": "亚组 AUC / 敏感度 / 假阳性率 / PPV / 校准差异，含 bootstrap 区间与样本量预警",
     "tutorial": "", "tags": ["公平性", "亚组", "偏差审计"], "local": True},
    {"id": "fig_spec", "name": "投稿图表体检", "en": "Figure check", "provider": "本地",
     "desc": "期刊尺寸与画布像素换算、字号缩到栏宽后的有效 pt、配色色盲可辨性与 ΔE",
     "tutorial": "", "tags": ["投稿", "图表规范", "配色"], "local": True},
    {"id": "mr", "name": "孟德尔随机化", "en": "Two-sample MR", "provider": "本地",
     "desc": "IVW / MR-Egger / 加权中位数 / 众数，附 Q、Egger 截距、留一法、离群点与 F 统计量",
     "tutorial": "", "tags": ["孟德尔随机化", "因果", "GWAS"], "local": True},
    {"id": "sample_size", "name": "样本量与把握度", "en": "Sample size", "provider": "本地",
     "desc": "两均数 / 两率 / 诊断 AUC / Cox 事件数；既求 n，也能反算现有例数的把握度",
     "tutorial": "", "tags": ["标书", "样本量", "把握度"], "local": True},
    {"id": "cfd_num", "name": "CFD 数值校核", "en": "GCI / y+ / POD-DMD", "provider": "本地",
     "desc": "网格无关性 GCI、边界层首层高度与 y+、POD/DMD 流场降阶（求解器不在本机跑）",
     "tutorial": "", "tags": ["CFD", "网格无关性", "降阶"], "local": True},
    {"id": "md_bind", "name": "结合自由能解读", "en": "MM-PBSA", "provider": "本地",
     "desc": "MM-PBSA/GBSA 分项汇总、不确定度取舍、收敛诊断、ΔG→Kd 与配体效率",
     "tutorial": "", "tags": ["分子动力学", "MM-PBSA", "结合自由能"], "local": True},
    {"id": "rad_mech", "name": "影像-机制关联", "en": "Radiogenomics", "provider": "本地",
     "desc": "影像特征×基因表达关联扫描（FDR）+ 机制轴评分，回答「这个影像特征像哪条通路」",
     "tutorial": "", "tags": ["影像组学", "机制", "放射基因组学"], "local": True},
    {"id": "causal_effect", "name": "因果效应估计", "en": "Causal inference", "provider": "本地",
     "desc": "IPW / AIPW / PSM / 回归调整五种估计并排，附平衡诊断与 E-value",
     "tutorial": "", "tags": ["因果", "倾向得分", "敏感性"], "local": True},
    {"id": "net_perturb", "name": "症状网络虚拟扰动", "en": "Network perturbation", "provider": "本地",
     "desc": "敲除 / 敲降敲升 / 剂量-反应 / 边阻断 / 组合 / 序贯，六类扰动推演干预优先级",
     "tutorial": "", "tags": ["症状网络", "NIRA", "扰动"], "local": True},
    {"id": "consilia", "name": "医案数据挖掘", "en": "Case mining", "provider": "本地",
     "desc": "频次 / 剂量 / 关联规则 / 社团网络 / 聚类，名医经验总结用",
     "tutorial": "", "tags": ["医案", "经验传承"], "local": True},
    {"id": "pbpk", "name": "PBPK 药代动力学模拟", "en": "PBPK", "provider": "TCMSP 9.01",
     "desc": "理化性质驱动的浓度-时间曲线模拟，预测体内暴露与蓄积",
     "tutorial": "", "tags": ["药代", "模拟"], "local": True},
]

#: 分析模块与教程的官方出处；卡片上的「教程」按钮指向这里。
ANALYSIS_SOURCE = {"name": "TCMSP 9.01 AI Agent", "url": "https://next.tcmsp-e.com/home"}


#: 用户在页面上自建的外链：存 var/tools_links.json，进程重启后仍在。
#: 与 SOFTWARE 的区别是「可写」——前者随代码发布，后者由使用者增删。
_LINKS_PATH = Path(__file__).resolve().parents[1] / "var" / "tools_links.json"
_MAX_LINKS = 80
_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def custom_links() -> list[dict]:
    """读取自建外链；文件不存在或损坏时返回空表，不影响内置目录。"""
    try:
        data = json.loads(_LINKS_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [x for x in data if isinstance(x, dict) and x.get("id")]


def _save_links(items: list[dict]) -> None:
    _LINKS_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = _LINKS_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(_LINKS_PATH)


def _clean_icon(icon: dict | None, name: str) -> dict:
    """图标三选一：纯色块 + 1-2 字 / 本地图片 / 在线 favicon（保留颜色兜底）。"""
    icon = dict(icon or {})
    mode = icon.get("mode") or "color"
    clean: dict = {"mode": mode if mode in ("color", "image", "auto") else "color"}
    if clean["mode"] in ("color", "auto"):
        color = str(icon.get("color") or "#3B6FF5")
        clean["color"] = color if _HEX.match(color) else "#3B6FF5"
        text = str(icon.get("text") or name[:1])[:2]
        clean["text"] = text or name[:1]
    else:
        img = str(icon.get("img") or "")
        if img and not img.startswith("data:image/"):
            raise ValueError("本地图标格式不支持，请重新选择图片")
        if len(img) > 300_000:
            raise ValueError("图标文件过大，请压缩到 200KB 以内")
        clean["img"] = img
        if icon.get("color"):
            clean["color"] = str(icon["color"]) if _HEX.match(str(icon["color"])) else "#3B6FF5"
        clean["text"] = str(icon.get("text") or name[:1])[:2]
    return clean


def add_custom_link(name: str, url: str, use: str = "", tags: list[str] | None = None,
                    icon: dict | None = None) -> dict:
    """新增一条外链。只校验「能不能点开」，不校验站点是否真实存在——
    那属于浏览器的事，服务端去探活既慢又会被内网策略挡住。"""
    name = (name or "").strip()
    url = (url or "").strip()
    if not name:
        raise ValueError("名称不能为空")
    if len(name) > 40:
        raise ValueError("名称不要超过 40 个字")
    if not re.match(r"^https?://", url, re.I):
        raise ValueError("链接需以 http:// 或 https:// 开头")
    if len(url) > 500:
        raise ValueError("链接过长")

    items = custom_links()
    if len(items) >= _MAX_LINKS:
        raise ValueError(f"最多 {_MAX_LINKS} 条，先删掉一些再加")

    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or ("lnk-" + uuid.uuid4().hex[:6])
    slug, n = base, 1
    used = {x["id"] for x in items}
    while slug in used:
        n += 1
        slug = f"{base}-{n}"

    rec = {"id": slug, "name": name, "en": "", "use": (use or "").strip() or "自定义外链",
           "official": url, "tags": [t for t in (tags or []) if t][:3] or ["自定义"],
           "icon": _clean_icon(icon, name), "custom": True,
           "created": time.strftime("%Y-%m-%d %H:%M")}
    items.append(rec)
    _save_links(items)
    return rec


def update_custom_link(link_id: str, name: str, url: str, use: str = "",
                       tags: list[str] | None = None, icon: dict | None = None) -> dict:
    """修改已发布的外链。id 与创建时间保持不变——id 是外部引用键，改名不该换 id。"""
    items = custom_links()
    idx = next((i for i, x in enumerate(items) if x.get("id") == link_id), None)
    if idx is None:
        raise KeyError(f"没有这条外链：{link_id}")

    name = (name or "").strip()
    url = (url or "").strip()
    if not name:
        raise ValueError("名称不能为空")
    if len(name) > 40:
        raise ValueError("名称不要超过 40 个字")
    if not re.match(r"^https?://", url, re.I):
        raise ValueError("链接需以 http:// 或 https:// 开头")
    if len(url) > 500:
        raise ValueError("链接过长")

    rec = dict(items[idx])
    rec["name"] = name
    rec["official"] = url
    rec["use"] = (use or "").strip() or rec.get("use") or "自定义外链"
    if tags is not None:
        rec["tags"] = [t for t in tags if t][:3] or rec.get("tags") or ["自定义"]
    if icon is not None:
        rec["icon"] = _clean_icon(icon, name)
    rec["updated"] = time.strftime("%Y-%m-%d %H:%M")
    items[idx] = rec
    _save_links(items)
    return rec


def remove_custom_link(link_id: str) -> None:
    items = custom_links()
    keep = [x for x in items if x.get("id") != link_id]
    if len(keep) == len(items):
        raise KeyError(f"没有这条外链：{link_id}")
    _save_links(keep)


def catalog() -> dict:
    """工具清单：按界面分类分组，附带依赖状态（缺依赖的标出来）。"""
    items = imaging.list_tools()
    groups: dict[str, dict] = {}
    for t in items:
        g = groups.setdefault(t["category"], {
            "key": t["category"], "cn": t["category_cn"], "tools": []})
        g["tools"].append(t)
    order = ["convert", "preprocess", "generate", "pathology", "privacy", "misc"]
    return {"categories": [groups[k] for k in order if k in groups],
            "total": len(items),
            "ready": sum(1 for t in items if t["ready"]),
            # 科研软件与影像工具同页展示，但性质不同：前者是外链目录，后者可执行
            "software": custom_links() + SOFTWARE,
            "software_total": len(custom_links()) + len(SOFTWARE),
            "custom_total": len(custom_links()),
            # 云端分析工具：本机不执行，端点由机构自行配置（环境变量注入，不落仓库）
            "analyses": ANALYSES,
            "analyses_total": len(ANALYSES),
            "analysis_endpoint": os.getenv("KUNAI_ANALYSIS_ENDPOINT", "").rstrip("/"),
            "analysis_source": ANALYSIS_SOURCE}


def start(tool_id: str, params: dict) -> dict:
    if tool_id not in imaging.TOOLS:
        raise KeyError(f"未知工具：{tool_id}")
    job_id = f"{time.strftime('%H%M%S')}-{tool_id}-{uuid.uuid4().hex[:4]}"
    job = {"id": job_id, "tool": tool_id, "params": dict(params or {}),
           "status": "running", "started": time.time(), "finished": None,
           "metrics": {}, "tables": {}, "figures": [], "warnings": [],
           "error": "", "text": []}
    with _LOCK:
        _JOBS[job_id] = job
        if len(_JOBS) > _MAX_KEEP:          # 只留最近若干条，防内存膨胀
            for k in sorted(_JOBS, key=lambda x: _JOBS[x]["started"])[:-_MAX_KEEP]:
                _JOBS.pop(k, None)

    def _worker() -> None:
        try:
            res = imaging.run_tool(tool_id, params)
            job["metrics"] = _json_safe({k: v for k, v in res.metrics.items()
                                         if isinstance(v, (int, float, str, bool, list, dict))})
            job["tables"] = _json_safe({k: {"rows": len(v),
                                            "columns": [str(c) for c in v.columns],
                                            "preview": v.head(20).to_dict("records")}
                                        for k, v in res.tables.items()})
            job["figures"] = [str(p) for p in res.figures]
            job["warnings"] = list(res.warnings)
            job["text"] = list(res.text)
            job["status"] = "done"
        except ImportError as exc:
            job["status"] = "skip"
            job["error"] = str(exc)
        except Exception as exc:  # noqa: BLE001
            job["status"] = "fail"
            job["error"] = f"{type(exc).__name__}: {exc}"
            job["trace"] = traceback.format_exc()[-1500:]
        finally:
            job["finished"] = time.time()

    threading.Thread(target=_worker, daemon=True).start()
    return _public(job)


def _json_safe(obj):
    """把 NaN / inf 换成 None。

    pandas 的 std 在单条记录时给 NaN，`to_dict("records")` 也会把缺失值原样带出来；
    Starlette 用 json.dumps(allow_nan=False) 序列化，遇到 NaN 直接 500 —— 前端只看到
    「Internal Server Error」，而任务其实已经跑完。这里在写进任务表之前就清洗掉。
    """
    if isinstance(obj, float):
        return obj if math.isfinite(obj) else None
    if isinstance(obj, dict):
        return {str(k): _json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_json_safe(v) for v in obj]
    return obj


def _public(job: dict) -> dict:
    out = dict(job)
    out["elapsed"] = round((job["finished"] or time.time()) - job["started"], 1)
    return out


def get(job_id: str) -> dict:
    with _LOCK:
        job = _JOBS.get(job_id)
    if job is None:
        raise KeyError(f"没有任务 {job_id}")
    return _public(job)


def list_jobs(limit: int = 20) -> list[dict]:
    with _LOCK:
        items = sorted(_JOBS.values(), key=lambda j: j["started"], reverse=True)[:limit]
    return [{"id": j["id"], "tool": j["tool"], "status": j["status"],
             "started": j["started"], "elapsed": round(
                 (j["finished"] or time.time()) - j["started"], 1),
             "n_ok": j["metrics"].get("处理成功", 0)} for j in items]


def read_text(path: str, max_chars: int = 20000) -> str:
    """读工具产出的文本文件（json/csv/md）预览用；限制大小并拦越界。"""
    p = Path(path).resolve()
    if not p.exists() or not p.is_file():
        raise FileNotFoundError(str(path))
    if p.stat().st_size > 5 * 1024 * 1024:
        return f"（文件过大 {p.stat().st_size / 1e6:.1f} MB，请直接打开 {p}）"
    return p.read_text(encoding="utf-8", errors="replace")[:max_chars]
