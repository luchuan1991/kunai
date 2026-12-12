"""医学 AI 技术资产库解析器。

把 ``docs/医学AI通用技术资产库.md``（102 章可复用科研方法论）解析为结构化数据，
供前端「技术资产库」文档库与「知识图谱」关联页消费。

解析目标：
- 章节：编号(1-102) / 中文标题 / 来源 / 条目列表 / 正文
- 主题索引：文档开头人工整理好的「分类 → 章节」映射（作为权威分类）
- 分类 → 资源关联：把每个分类映射到平台的核心库 / 脚本主线 / 方案类别，
  建立「方法论 ↔ 核心库 ↔ 脚本 ↔ 方案」四层交叉引用。
"""
from __future__ import annotations

import re
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BASE_DIR.parent
ASSET_DOC = REPO_ROOT / "docs" / "methods" / "医学AI通用技术资产库.md"

# ---------------------------------------------------------------------------
# 中文数字 → int（支持「一」到「一百零二」）
# ---------------------------------------------------------------------------
_CN_DIGITS = {"零": 0, "一": 1, "二": 2, "三": 3, "四": 4,
              "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
_CN_UNITS = {"十": 10, "百": 100}


def cn_num_to_int(s: str) -> int:
    """把中文数字转阿拉伯数字，例如 一百零二 → 102。"""
    s = s.strip().replace("两", "二")
    total, section = 0, 0
    for ch in s:
        if ch in _CN_DIGITS:
            section = _CN_DIGITS[ch]
        elif ch == "十":
            total += (section or 1) * 10
            section = 0
        elif ch == "百":
            total += section * 100
            section = 0
    return total + section


# ---------------------------------------------------------------------------
# 章节标题正则：## 一、xxx  /  ## 一百零二、xxx
# ---------------------------------------------------------------------------
_CN_NUM = "零一二三四五六七八九十百两"
_HEADING_RE = re.compile(rf"^##\s+([{_CN_NUM}]+)\s*、\s*(.+?)\s*$")


def _parse_outline(text: str) -> tuple[dict[int, str], list[str]]:
    """解析文档开头的「主题索引」，返回 (章节号→分类名, 分类顺序)。

    主题索引格式：:
        ### 科研选题与申报
        - **选题**：一（创新点提炼）、十八（行业分析框架）
    """
    mapping: dict[int, str] = {}
    order: list[str] = []
    cur_cat = ""
    for line in text.splitlines():
        ls = line.strip()
        if ls.startswith("### ⚠️"):
            cur_cat = ""  # 跳过「交叉重叠提示」部分，避免误映射
            continue
        m = re.match(r"^###\s+(.+)$", ls)
        if m:
            cur_cat = m.group(1).strip()
            if cur_cat not in order:
                order.append(cur_cat)
            continue
        if cur_cat and ls.startswith("- "):
            # 匹配形如「一（…）、十八（…）」的章节引用
            for num in re.findall(rf"([{_CN_NUM}]+)（", ls):
                try:
                    mapping[cn_num_to_int(num)] = cur_cat
                except Exception:
                    pass
    return mapping, order


# 主题索引未覆盖的 16 章基础章节 → 兜底分类（人工对齐）
_FALLBACK_CATEGORY: dict[int, str] = {
    4: "Agent 与智能体",
    5: "医疗设备研发与注册",
    8: "医疗设备研发与注册",
    10: "工程化与部署",
    12: "工程化与部署",
    15: "科研选题与申报",
    17: "科研选题与申报",
    22: "LLM 与大模型",
    27: "工程化与部署",
    33: "Agent 与智能体",
    34: "统计与临床预测模型",
    37: "中医药 AI（辨证量化 · 网络药理 · 炮制 · 理论）",
    44: "统计与临床预测模型",
    58: "工程化与部署",
    69: "仿真 · 三维建模 · 具身智能（弱相关补充）",
    73: "仿真 · 三维建模 · 具身智能（弱相关补充）",
}

# ---------------------------------------------------------------------------
# 方案（solutions/ 下 sol1–sol42）→ 方法论分类映射（人工语义对齐）
#
# 每行的注释就是**目录名**（sol<no>.<slug>），不是描述——描述会随人改而漂，
# 目录名不会。tests/test_solution_numbering.py 逐行比对，改目录忘了改这里就红。
#
# 这张表被两轮重编弄脏过一次：注释与分类描述的是另一套编号（把 sol3 写成「多模态融合」
# 而磁盘上是瘤内/瘤周对比），一眼看去却像齐了。教训是**注释必须可被机器核对**。
# ---------------------------------------------------------------------------
_RAD = "影像组学 · 病理 · 计算病理"
_MM = "多模态融合与多组学"
_ENV = "环境健康与时空暴露"
_STAT = "统计与临床预测模型"
_LLM = "LLM 与大模型"

SOLUTION_MAP: dict[int, str] = {
    1: _RAD,      # radiomics-single_center-clinical
    2: _RAD,      # radiomics-multi_center-clinical-with_tuning
    3: _RAD,      # radiomics-multi_center-intratumor_peritumor-clinical
    4: _MM,       # radiomics-single_center-multimodal-clinical
    5: _RAD,      # deep_transfer_learning-single_multi_center
    6: _MM,       # deep-radiomics-fusion
    7: _MM,       # radiomics-multi_center-multimodal-modality_comparison-clinical
    8: _MM,       # deep_transfer_learning-single_multi_center-multichannel-universal_image_fusion-clinical
    9: _RAD,      # habitat_analysis-multi_single_center-clinical
    10: _MM,      # radiomics-single_multi_center-multimodal-registration-modality_comparison-clinical
    11: _MM,      # deep_transfer_learning-single_multi_center-radiomic_features-fusion-clinical
    12: _MM,      # 3D_deep_transfer_learning-single_multi_center-radiomic_features-fusion-clinical
    13: _RAD,     # radiomics-single_multi_center-delta-pre_post_comparison-clinical
    14: _RAD,     # radiomics-single_multi_center-survival_analysis-clinical
    15: _MM,      # deep_transfer_learning-single_multi_center-radiomic_features-fusion-clinical-tree_model_interpretability
    16: _MM,      # multiomics-deep_transfer_learning-single_multi_center-pathology_weakly_supervised-intratumor_peritumor
    17: _RAD,     # large_habitat-habitat_peritumor-multi_single_center-clinical
    18: _RAD,     # radiomics-single_multi_center-intratumor_peritumor-clinical-arbitrary_comparison
    19: _MM,      # multiomics-deep_transfer_learning-single_multi_center-pathology_supervised_multiclass-multi_sequence_fusion
    20: _RAD,     # radiomics-single_multi_center-multiclass-clinical-split_binary_comparison-multimodal_compatible
    21: _RAD,     # habitat_analysis-multi_single_center-region_comparison-clinical
    22: _RAD,     # auto_segmentation_plus
    23: _RAD,     # unsupervised_clustering-weakly_supervised_pathology
    24: _ENV,     # environmental_exposure-trajectory-spatiotemporal-association
    25: _MM,      # deep_transfer_learning-single_multi_center-multichannel-universal_fusion_vs_2D-clinical
    26: _MM,      # radiomics-2D_deep_learning-single_multi_center-survival_analysis-clinical
    27: _MM,      # radiomics-2.5D_vs_2D_deep_learning-single_multi_center-survival_analysis-clinical
    28: _MM,      # deep_transfer_learning-single_multi_center-radiomic_features-ZkeyNet_fusion-clinical
    29: _RAD,     # 2D_deep_transfer_learning-binary_classification-volume_over_innovation
    30: _RAD,     # pathology-weakly_vs_fully_supervised-deep_learning-transfer_learning-single_multi_center
    31: _RAD,     # pathology-weakly_supervised-deep_learning-Transformer_fusion-single_multi_center
    32: _STAT,    # structured_data-Transformer-temporal-single_multi_center
    33: _LLM,     # text-clinical-single_multi_center
    34: _RAD,     # ZkeyNet_plus
    35: _MM,      # 2D_deep_transfer_learning-radiomics-single_multi_center-multiclass-clinical-split_binary_comparison
    36: _MM,      # auto_segmentation-3D_deep_transfer_learning-single_multi_center-radiomic_features-fusion-clinical
    37: _MM,      # 2.5D_multichannel_deep_transfer_learning-single_multi_center-radiomic_features-fusion-clinical
    38: _MM,      # 3D_deep_transfer_learning-single_multi_center-radiomic_features-fusion-clinical-ZkeyWeb
    39: _MM,      # radiomics-3D_deep_learning-single_multi_center-survival_analysis-clinical
    40: _STAT,    # structured_data-survival_analysis-binary_classification
    41: _RAD,     # pathology-weakly_supervised_deep_learning-transfer_learning-single_multi_center
    42: _MM,      # deep-radiomics-survival
}


def solution_aliases() -> dict[str, str]:
    """旧方案目录名 → 新目录名。

    2026-11-29 把两个与主编号冲突的扩展设计迁到 41/42（内容不同、原先共用 sol6/sol14）。
    收藏的链接与论文里的引用编号因此会变；此表用于重定向，避免旧链接 404。
    文件不存在时返回空字典——别名是锦上添花，缺了不能让整个知识页挂掉。
    """
    import json

    path = Path(__file__).resolve().parents[1] / "content" / "solutions_alias.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {a["from"]: a["to"] for a in data.get("aliases", []) if a.get("from") and a.get("to")}


def _split_chapters(text: str) -> list[dict]:
    """按 `## N、标题` 切分 102 章正文。"""
    # 定位所有章节标题行
    headings: list[tuple[int, int, str, str]] = []  # (start, end, num, title)
    lines = text.splitlines()
    for i, line in enumerate(lines):
        m = _HEADING_RE.match(line.strip())
        if m:
            headings.append((i, m.group(1), m.group(2).strip()))

    chapters = []
    for idx, (start, num_str, title) in enumerate(headings):
        end = headings[idx + 1][0] if idx + 1 < len(headings) else len(lines)
        body = "\n".join(lines[start + 1: end])
        chapters.append({
            "num": cn_num_to_int(num_str),
            "num_str": num_str,
            "title": title,
            "body": body,
        })
    return chapters


def _parse_chapter(ch: dict) -> dict:
    """解析单章：提取来源（> 来源：…）与条目（1. **名**：…）。"""
    body = ch["body"]
    source = ""
    items: list[dict] = []
    content: list[str] = []

    # 条目：1. **名称**：描述
    item_re = re.compile(r"^\s*(\d+)[.、]\s*\**(.+?)\**\s*[:：]\s*(.*)$")

    for line in body.splitlines():
        ls = line.strip()
        if not ls:
            continue
        if ls.startswith(">") and "来源" in ls:
            m = re.search(r"来源[:：]\s*(.+)$", ls)
            if m:
                source = m.group(1).strip()
            continue
        m = item_re.match(ls)
        if m and ls[0].isdigit():
            name = m.group(2).strip()
            desc = m.group(3).strip()
            # 去掉条目名里残留的 ** 包裹
            name = name.strip("*")
            items.append({"name": name, "desc": desc})
            continue
        content.append(ls)

    return {
        "num": ch["num"],
        "title": ch["title"],
        "source": source,
        "items": items,
        "item_count": len(items),
        "content": "\n".join(content).strip(),
    }


# ---------------------------------------------------------------------------
# 分类 → 资源关联映射（方法论 ↔ 核心库 ↔ 脚本主线 ↔ 方案类别）
# ---------------------------------------------------------------------------
# track key 与 runner.MODULE_DISPLAY / 前端 SUBMODULES 一致
CATEGORY_RESOURCE_MAP: dict[str, dict] = {
    "科研选题与申报": {"packages": [], "tracks": [], "solution_cats": ["paper"],
                       "blurb": "创新点提炼、基金标书、行业分析、选题优先级量化"},
    "统计与临床预测模型": {"packages": ["medstat"], "tracks": ["statistics"], "solution_cats": ["paper"],
                       "blurb": "预测模型方法论、TRIPOD 自检、样本量、量表信效度"},
    "因果推断与孟德尔随机化": {"packages": ["medcausal"], "tracks": [], "solution_cats": ["paper"],
                       "blurb": "RCM/SCM、PSM/IPTW/DML、MR 八步、交错 DiD"},
    "环境健康与时空暴露": {"packages": ["medcausal", "medstat"], "tracks": [], "solution_cats": ["special"],
                       "blurb": "轨迹大数据、动态暴露、E-value/IPTW/G-method"},
    "多模态融合与多组学": {"packages": ["meddl", "medbio"], "tracks": ["dl"], "solution_cats": ["paper", "frontier"],
                       "blurb": "早中晚期融合、跨模态对齐、多组学表示学习"},
    "影像组学 · 病理 · 计算病理": {"packages": ["medml", "meddl", "medbio"], "tracks": ["ml", "dl"], "solution_cats": ["paper", "toolkit"],
                       "blurb": "影像组学四范式、病理基础模型、MIL、生境影像组学"},
    "虚拟细胞与单细胞": {"packages": ["medbio", "meddl"], "tracks": [], "solution_cats": ["frontier"],
                       "blurb": "单细胞基础模型、扰动预测、虚拟细胞世界模型"},
    "中医药 AI（辨证量化 · 网络药理 · 炮制 · 理论）": {"packages": ["medkg", "medllm", "meddrug", "medtools", "medspectra"], "tracks": ["kg", "llm"], "solution_cats": ["special"],
                       "blurb": "辨证 CoT、证候量化、SymMap/HERB、炮制智能化、AITCM"},
    "药物 AI 与分子设计": {"packages": ["meddrug", "medbio"], "tracks": [], "solution_cats": ["method"],
                       "blurb": "生成式分子、扰动组学重定位、分子信息学虚拟筛选"},
    "LLM 与大模型": {"packages": ["medllm"], "tracks": ["llm"], "solution_cats": ["frontier"],
                       "blurb": "医疗大模型、RAG、LoRA 微调、提示工程、MoE"},
    "Agent 与智能体": {"packages": ["medllm", "medkg"], "tracks": [], "solution_cats": ["frontier", "special"],
                       "blurb": "Agent 工作流、MCP/A2A、多智能体会诊、技能工程"},
    "工程化与部署": {"packages": [], "tracks": [], "solution_cats": ["toolkit"],
                       "blurb": "代码库工程、部署分布式、智算平台、产品化变现"},
    "医疗设备研发与注册": {"packages": ["medtools", "medspectra"], "tracks": [], "solution_cats": ["special"],
                       "blurb": "设备 SDK、数据本地化、SaMD 注册、四诊装备指标"},
    "血透 / 肾病专项（感知→预测→决策完整链）": {"packages": ["medspectra", "meddl", "medllm", "medcausal", "medbio"], "tracks": ["dl", "llm"], "solution_cats": ["special", "frontier"],
                       "blurb": "双光谱舌象干体重、因果 KG、自主决策智能体"},
    "医工合作与协议": {"packages": [], "tracks": [], "solution_cats": ["paper"],
                       "blurb": "合作标书、多中心合约、医工协议八要素"},
    "论文写作 · 发表 · 报告规范": {"packages": [], "tracks": [], "solution_cats": ["paper"],
                       "blurb": "论文写作、审稿回复、学术出版、报告规范"},
    "不确定性量化": {"packages": ["meduncertainty", "medllm"], "tracks": ["llm"], "solution_cats": ["frontier"],
                       "blurb": "偶然/认知不确定性、EDL、语义熵、保形预测"},
    "仿真 · 三维建模 · 具身智能（弱相关补充）": {"packages": ["meddl"], "tracks": [], "solution_cats": ["method"],
                       "blurb": "PINN、CFD-DL、三维重建、血流动力学、VLA"},
}


def _load_doc() -> str:
    if not ASSET_DOC.exists():
        return ""
    return ASSET_DOC.read_text(encoding="utf-8", errors="ignore")


SOLUTIONS_DIR = REPO_ROOT / "solutions"


def _solution_title(readme: str, fallback: str) -> str:
    """从方案 README 首行提取标题（兼容 ``# sol1. 中文名`` / ``# Sol10: English``）。"""
    for line in readme.splitlines():
        line = line.strip()
        if line.startswith("#"):
            line = re.sub(r"^#+\s*", "", line)
            line = re.sub(r"^sol\s*\d+\s*[\s.·\-—:：]+\s*", "", line, flags=re.IGNORECASE).strip()
            if line:
                return line[:80]
        if line and not line.startswith((">", "!", "[", "|", "-")):
            break
    return fallback[:80]


def scan_solutions() -> list[dict]:
    """扫描 solutions/ 目录，返回 [{id, dir, title, category}]，按方案编号升序。"""
    out: list[dict] = []
    if not SOLUTIONS_DIR.exists():
        return out
    for d in SOLUTIONS_DIR.iterdir():
        if not d.is_dir():
            continue
        m = re.match(r"sol(\d+)\.", d.name)
        if not m:
            continue
        sol_id = int(m.group(1))
        readme = d / "README.md"
        txt = ""
        if readme.exists():
            try:
                txt = readme.read_text(encoding="utf-8", errors="ignore")[:2000]
            except Exception:
                txt = ""
        title = _solution_title(txt, d.name)
        out.append({
            "id": sol_id,
            "dir": d.name,
            "title": title,
            "category": SOLUTION_MAP.get(sol_id, "其他"),
        })
    out.sort(key=lambda x: x["id"])
    return out


def parse_all() -> dict:
    """解析完整资产库，返回结构化数据（带缓存）。"""
    global _CACHE
    if _CACHE is not None:
        return _CACHE
    text = _load_doc()
    if not text:
        _CACHE = {"categories": [], "chapters": [], "graph": {"nodes": [], "links": []}}
        return _CACHE

    cat_map, cat_order = _parse_outline(text)
    for num, cat in _FALLBACK_CATEGORY.items():
        cat_map.setdefault(num, cat)
    chapters = [_parse_chapter(c) for c in _split_chapters(text)]

    # 组装分类列表（按主题索引原始顺序）
    categories: list[dict] = []
    cat_chapters: dict[str, list] = {}
    for ch in chapters:
        cat = cat_map.get(ch["num"], "其他")
        cat_chapters.setdefault(cat, []).append(ch["num"])
    for cat_name in cat_order:
        meta = CATEGORY_RESOURCE_MAP.get(cat_name, {})
        categories.append({
            "name": cat_name,
            "blurb": meta.get("blurb", ""),
            "packages": meta.get("packages", []),
            "tracks": meta.get("tracks", []),
            "solution_cats": meta.get("solution_cats", []),
            "chapter_nums": cat_chapters.get(cat_name, []),
            "chapter_count": len(cat_chapters.get(cat_name, [])),
        })

    # 关联具体方案（solutions/ 下 sol1–sol39）
    sol_by_cat: dict[str, list] = {}
    for s in scan_solutions():
        sol_by_cat.setdefault(s["category"], []).append(
            {"id": s["id"], "title": s["title"], "dir": s["dir"]})
    for cat in categories:
        cat["solutions"] = sol_by_cat.get(cat["name"], [])
        cat["solution_count"] = len(cat["solutions"])

    _CACHE = {
        "categories": categories,
        "chapters": chapters,
        "total": len(chapters),
        "graph": _build_graph(categories),
    }
    return _CACHE


_CACHE: dict | None = None


def _build_graph(categories: list[dict]) -> dict:
    """构建关联图谱：分类 Hub 节点 + 资源节点（库/脚本主线/方案类别）。"""
    nodes: list[dict] = []
    links: list[dict] = []
    node_ids: set[str] = set()

    def add_node(nid, name, kind, extra=None):
        if nid in node_ids:
            return
        node_ids.add(nid)
        n = {"id": nid, "name": name, "category": kind}
        if extra:
            n.update(extra)
        nodes.append(n)

    TRACK_LABEL = {"statistics": "临床统计", "ml": "机器学习", "dl": "深度学习",
                   "llm": "大语言模型", "kg": "知识图谱"}
    SOL_LABEL = {"paper": "论文方案", "toolkit": "工具包方案", "frontier": "新方向方案",
                 "method": "方法方案", "special": "专项方案", "extended": "扩展方案"}

    for cat in categories:
        cid = f"cat:{cat['name']}"
        add_node(cid, cat["name"], "category",
                 {"count": cat["chapter_count"], "blurb": cat.get("blurb", "")})
        for pkg in cat.get("packages", []):
            add_node(f"pkg:{pkg}", pkg, "package")
            links.append({"source": cid, "target": f"pkg:{pkg}"})
        for track in cat.get("tracks", []):
            add_node(f"track:{track}", TRACK_LABEL.get(track, track), "track")
            links.append({"source": cid, "target": f"track:{track}"})
        for sc in cat.get("solution_cats", []):
            add_node(f"sol:{sc}", SOL_LABEL.get(sc, sc), "solution")
            links.append({"source": cid, "target": f"sol:{sc}"})

    return {"nodes": nodes, "links": links}


def get_chapter(num: int) -> dict | None:
    data = parse_all()
    for ch in data["chapters"]:
        if ch["num"] == num:
            return ch
    return None


def search(query: str) -> list[dict]:
    """按关键词搜索章节（标题/来源/条目名/正文，命中即返回）。"""
    data = parse_all()
    q = query.strip().lower()
    if not q:
        return []
    results = []
    for ch in data["chapters"]:
        score = 0
        if q in ch["title"].lower():
            score += 5
        if q in ch.get("source", "").lower():
            score += 3
        hit_items = [it for it in ch.get("items", [])
                     if q in it["name"].lower() or q in it["desc"].lower()]
        if hit_items:
            score += 2
        if q in ch.get("content", "").lower():
            score += 1
        if score > 0:
            results.append({
                "num": ch["num"],
                "title": ch["title"],
                "source": ch["source"],
                "item_count": ch["item_count"],
                "score": score,
                "matched_items": [it["name"] for it in hit_items][:5],
            })
    results.sort(key=lambda x: (-x["score"], x["num"]))
    return results
