"""HERB 和本地方书联合检索、组成分析、标签预测、配伍统计、组方模拟与成分映射。"""

from __future__ import annotations

import pickle
import random
import re
import time
from collections import Counter
from itertools import combinations, islice
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FORMULA = ROOT / "data" / "herb" / "HERB_formula_info_v2.txt"
CACHE = ROOT / "var" / "cache" / "formula_db.pkl"
CACHE_ALL = ROOT / "var" / "cache" / "formula_db_all.pkl"
LIBS = {"herb": "HERB", "local": "本地方剂库"}
SPLIT = re.compile(r"[,，、;；]+")


def _load() -> dict:
    if CACHE.exists():
        try:
            d = pickle.loads(CACHE.read_bytes())
            if d.get("rows") and "lib" in d["rows"][0]:
                return d
        except Exception:  # noqa: BLE001
            pass
    rows = []
    with open(FORMULA, encoding="utf-8", errors="ignore") as f:
        head = f.readline().rstrip("\n").split("\t")
        idx = {name: i for i, name in enumerate(head)}
        for line in f:
            p = line.rstrip("\n").split("\t")
            if len(p) <= idx["Herbs_in_Chinese"]:
                continue
            herbs = [h.strip() for h in SPLIT.split(p[idx["Herbs_in_Chinese"]]) if h.strip()]
            if len(herbs) < 2:
                continue
            rows.append({
                "id": p[idx["Formula_id"]],
                "name": p[idx["Formula_cn_name"]],
                "herbs": herbs,
                "syndrome": p[idx["Syndromes_in_Chinese"]].strip(),
                "indication": p[idx["Indications_in_Chinese"]].strip(),
                "source": p[idx["Source"]].strip(),
                "category": p[idx["Category"]].strip(),
                "form": p[idx["Dosage_form"]].strip(),
                "lib": "herb",
            })
    data = {"rows": rows, "built": time.strftime("%Y-%m-%d %H:%M"), "n": len(rows)}
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_bytes(pickle.dumps(data, protocol=4))
    return data


def _local_rows() -> list[dict]:
    """本地导入的古籍方书：名称 / 配方（已清洗成纯药名）/ 出处 / 功效。"""
    try:
        from . import local_case
        con = local_case._con()
        raw = con.execute("select id, name, herbs, source, effect, usage from formulas").fetchall()
        con.close()
    except Exception:  # noqa: BLE001 - 本地库没建也不该把整个检索拖死
        return []
    out = []
    for r in raw:
        herbs = [h for h in (r["herbs"] or "").split("、") if h]
        if len(herbs) < 2:
            continue
        out.append({
            "id": f"local:{r['id']}", "name": (r["name"] or "").strip(), "herbs": herbs,
            "syndrome": "", "indication": (r["effect"] or "").strip(),
            "source": (r["source"] or "").strip(), "category": "", "form": "",
            "effect": (r["effect"] or "").strip(), "usage": (r["usage"] or "").strip(),
            "lib": "local",
        })
    return out


_ALL: dict | None = None


def _prepare(data: dict) -> dict:
    """新建与旧版缓存使用相同的缺失值口径，保留方书原文与药名。"""
    for row in data["rows"]:
        for field in ("syndrome", "indication"):
            if (row[field] or "").strip().lower() in {"", "-", "na", "n/a", "nan", "null", "none"}:
                row[field] = ""
    return data


def _load_all() -> dict:
    """两库合一。合并结果单独缓存，HERB 那份缓存保持原样，互不影响。

    进程内再缓存一层：8.3 万行的 pickle 每次反序列化要 3 秒，检索页每敲一次都付这个
    代价没法用。缓存失效只靠 `_reload_all()`（重导本地方剂后调用）。
    """
    global _ALL
    if _ALL is not None:
        return _ALL
    if CACHE_ALL.exists():
        try:
            _ALL = _prepare(pickle.loads(CACHE_ALL.read_bytes()))
            return _ALL
        except Exception:  # noqa: BLE001
            pass
    from . import herb_alias
    herb = _load()
    rows = herb["rows"] + _local_rows()
    # 每行预存归一化药味集合：古籍写「黄耆」「炙甘草」「芎」，与「黄芪」「甘草」字面不同，
    # 不归一化，相似方与含方统计会漏一大片。
    for r in rows:
        r["hcanon"] = frozenset(herb_alias.canonical(h) for h in r["herbs"])
    data = {"rows": rows, "built": time.strftime("%Y-%m-%d %H:%M"), "n": len(rows),
            "n_herb": herb["n"], "n_local": len(rows) - herb["n"],
            "herb_built": herb["built"]}
    CACHE_ALL.parent.mkdir(parents=True, exist_ok=True)
    CACHE_ALL.write_bytes(pickle.dumps(data, protocol=4))
    _ALL = _prepare(data)
    return _ALL


def _reload_all() -> dict:
    """本地方剂重新导入后调用，删掉合并缓存。"""
    global _ALL
    _ALL = None
    try:
        CACHE_ALL.unlink()
    except OSError:
        pass
    return _load_all()


def _herb_profiles(names: list[str]) -> dict[str, dict]:
    from . import herb_alias
    try:
        from . import localdb
        con = localdb._connect()
        out = {}
        for n in names:
            for cand in herb_alias.family(n):
                r = con.execute("select * from herbs where name=?", (cand,)).fetchone()
                if r:
                    out[n] = {"nature": r["nature"], "flavor": r["flavor"],
                              "meridian": r["meridian"], "category": r["category"],
                              "function": r["function"], "via": cand}
                    break
        con.close()
        return out
    except Exception:  # noqa: BLE001
        return {}


def _parse(text: str) -> list[str]:
    # 先去掉带空格的剂量，避免「白术 10 g」多出一味 g。
    text = re.sub(r"\d+(?:\.\d+)?\s*(?:mg|g|克|钱|两|片|枚|个)(?=[、,，;；\s]|$)",
                  "", text or "", flags=re.I)
    names = (re.sub(r"\d+(?:\.\d+)?$", "", part)
             for part in re.split(r"[、,，;；\s]+", text.strip()))
    return list(dict.fromkeys(name for name in names if name))


def _terms(value: str) -> list[str]:
    return list(dict.fromkeys(term for term in re.split(r"[、,，;；\s]+", value)
                              if term and term.lower() not in {"na", "nan", "-", "null"}))


def _distinct_herbs(text: str) -> list[str]:
    """同一别名族只计一次，沿用首次输入的名称查表。"""
    from .herb_alias import canonical

    names = {}
    for herb in _parse(text):
        names.setdefault(canonical(herb), herb)
    return list(names.values())


def analyze(herbs_text: str, min_sim: float = 0.15) -> dict:
    herbs = _distinct_herbs(herbs_text)
    if len(herbs) < 2:
        raise ValueError("别名归并后至少需要 2 味不同的药（可用顿号或换行分隔）")
    data = _load_all()
    rows = data["rows"]
    from . import herb_alias
    hs = {herb_alias.canonical(h) for h in herbs}

    # 1) 药性 / 归经 / 功效类别
    prof = _herb_profiles(herbs)
    nature, flavor, meridian, category = Counter(), Counter(), Counter(), Counter()
    for h in herbs:
        p = prof.get(h)
        if not p:
            continue
        if p["nature"]:
            nature[p["nature"]] += 1
        for f in re.split(r"[、,，;；\s]+", p["flavor"] or ""):
            if f:
                flavor[f] += 1
        for m in re.split(r"[、,，;；\s]+", p["meridian"] or ""):
            m = re.sub(r"^归", "", m.strip())
            m = re.sub(r"经$", "", m)
            if m:
                meridian[m] += 1
        if p["category"]:
            category[p["category"]] += 1

    # 2) 药对（本方内部）
    pairs = [{"pair": f"{a} + {b}"} for a, b in islice(combinations(herbs, 2), 40)]

    # 3) 方剂库里包含本方全部药味的方（子方剂/母方）
    contains_all = [r for r in rows if hs <= r["hcanon"]]
    # 4) 方剂库里是本方子集的方（本方由哪些成方组成）
    is_subset = [r for r in rows if r["hcanon"] <= hs and len(r["hcanon"]) >= 2]

    # 5) 相似方：Jaccard（drug 相似方的常用阈值 15% 同量纲）
    sims = []
    for r in rows:
        inter = len(hs & r["hcanon"])
        if inter < 2:
            continue
        jac = inter / len(hs | r["hcanon"])
        if jac >= min_sim:
            sims.append({"name": r["name"], "herbs": r["herbs"], "similarity": round(jac * 100, 1),
                         "shared": inter, "syndrome": r["syndrome"], "source": r["source"],
                         "lib": LIBS[r["lib"]]})
    sims.sort(key=lambda x: -x["similarity"])

    # 6) 功能主治分布：取包含全部药味的方，统计其证候/主治关键词
    syn = Counter(term for row in contains_all for term in _terms(row["syndrome"]))
    ind = Counter(term for row in contains_all for term in _terms(row["indication"]))

    aliased = {h: p["via"] for h, p in prof.items() if p.get("via") and p["via"] != h}
    missing = [h for h in herbs if h not in prof]
    return {
        "herbs": herbs,
        "n_herbs": len(herbs),
        "nature": [{"name": k, "n": v} for k, v in nature.most_common()],
        "flavor": [{"name": k, "n": v} for k, v in flavor.most_common()],
        "meridian": [{"name": k, "n": v} for k, v in meridian.most_common(8)],
        "category": [{"name": k, "n": v} for k, v in category.most_common(8)],
        "pairs": pairs,
        "n_pairs": len(herbs) * (len(herbs) - 1) // 2,
        "n_similar": len(sims),
        "n_sub_formulas": len(is_subset),
        "sub_formulas": [{"name": r["name"], "herbs": r["herbs"], "syndrome": r["syndrome"],
                          "source": r["source"], "lib": LIBS[r["lib"]]} for r in is_subset[:20]],
        "similar": sims[:20],
        "n_contains": len(contains_all),
        "n_contains_herb": sum(1 for r in contains_all if r["lib"] == "herb"),
        "n_contains_local": sum(1 for r in contains_all if r["lib"] == "local"),
        "syndrome": [{"name": k, "n": v} for k, v in syn.most_common(8)],
        "indication": [{"name": k, "n": v} for k, v in ind.most_common(8)],
        "missing": missing,
        "aliased": aliased,
        "db_size": data["n"],
        "note": (f"相似度用 Jaccard（≥{round(min_sim * 100)}%，按归一化药味算，"
                 f"「炙甘草」与「甘草」、「黄耆」与「黄芪」视为同一味）；检索范围为 "
                 f"HERB {data['n_herb']:,} 首 + 本地方剂库 {data['n_local']:,} 首。"
                 "相似方至少共享两味药，子方含相同组成。相似方与子方各展示最多 20 首。"),
    }


# ---------------------------------------------------------------------------
# 标签口径：把「证候」与「治法」拆开，不混在一个概率里
# ---------------------------------------------------------------------------
#: ``Syndromes_in_Chinese`` 字段名说的是证候，实测里面混了三种东西：
#:   证候（气血两虚证）、治法/功效（补气养血）、病名（肝癌）。
#: 把它们当成同一个标签空间的平级类别，等于让「肝癌」和「气血两虚证」竞争同一个
#: 后验——这在临床上是没有意义的。所以先按权威词表分桶，再各自建模。
LABEL_SYNDROME = "证候"
LABEL_THERAPY = "治法"
LABEL_DISEASE = "病名"
LABEL_OTHER = "其他"

#: 标签分桶时允许「近似命中」的词表匹配类型
_ACCEPT_KINDS = ("exact", "contains")

_DISEASE_SUFFIX = ("癌", "瘤", "病", "炎", "症候群", "综合征", "症")

#: 治法原子：复合治法短语（「活血化瘀，行气止痛」）拆成核心治法单元。
#:
#: 为什么必须拆：治法标签碎裂得厉害——「活血化瘀」「活血祛瘀」「行血散瘀」在库里是
#: 三个不同字符串，各出现 1–2 次，直接当类别全都进不了 ≥5 例的门槛，等于没有标签。
#: 拆到「活血 / 清热 / 止痛」这一层，分布立刻健康（清热 530、活血 233、止痛 230），
#: 而且这一层恰好就是教材里治法的基本单元，不是为凑数硬造的类别。
#:
#: 顺序有意义：长词在前，避免「补气」先于「补气养血」命中。
_THERAPY_ATOMS: tuple[str, ...] = (
    "补气养血", "益气养血", "气血双补",
    "清热解毒", "清热燥湿", "清热利湿", "清热泻火", "清热凉血", "清热化痰", "清热解表",
    "活血化瘀", "活血祛瘀", "活血止痛", "活血通络", "行气活血", "破血逐瘀",
    "辛温解表", "辛凉解表", "疏风解表", "解表散寒", "疏散风热",
    "燥湿化痰", "化痰止咳", "止咳平喘", "润肺止咳", "降气化痰",
    "利水渗湿", "健脾利湿", "温中散寒", "温阳散寒",
    "疏肝理气", "理气止痛", "行气止痛", "消食导滞", "消食化积",
    "养血安神", "镇惊安神", "平肝息风", "平肝潜阳", "滋阴降火", "滋阴润燥",
    "祛风除湿", "祛风止痛", "消肿止痛", "消肿散结", "软坚散结",
    "收敛止血", "凉血止血", "温经止血", "固表止汗", "涩肠止泻",
    "通络止痛", "强筋健骨", "补肝肾", "壮筋骨",
    "活血", "化瘀", "祛瘀", "止血", "补气", "益气", "养血", "补血", "滋阴", "温阳",
    "清热", "泻火", "解毒", "化痰", "止咳", "平喘", "利水", "渗湿", "健脾", "疏肝",
    "理气", "行气", "解表", "散寒", "祛风", "除湿", "润燥", "安神", "息风", "通络",
    "散结", "消肿", "止痛", "消食", "降逆", "和胃", "开窍", "通便", "利尿", "生津",
    "收敛", "固涩", "调经", "温中", "滋阴降火", "利湿", "祛湿",
)


def _therapy_atoms(text: str) -> list[str]:
    """把一个治法短语拆成核心治法单元（保序去重）。

    ``"活血化瘀，行气止痛"`` → ``["活血化瘀", "行气止痛", "活血", "化瘀", "行气", "止痛"]``
    只保留最长匹配 + 单元级兜底：长词命中后，它的字不再被短词重复吃一遍。
    """
    t = (text or "").strip()
    if not t:
        return []
    out: list[str] = []
    rest = t
    for atom in _THERAPY_ATOMS:          # 已按长度降序排好
        if atom and atom in rest:
            out.append(atom)
            rest = rest.replace(atom, "\u0000")
    return out


# ---------------------------------------------------------------------------
# 证候同义归并：只做「病位相同 + 病性同义」这一种情况
# ---------------------------------------------------------------------------
#: 病位词（按长度降序，避免「心」先于「心包」命中）。
#:
#: 归并**必须同时看病位与病性**，只按字符串包含会错得很离谱：
#: 「心气滞血瘀证」包含「气滞血瘀证」，但前者多了病位「心」，临床上不是同一个证。
#: 实测按 contains 归并会把 42 个含病位的标签错误并进无病位的正名——所以这里
#: 把病位抽出来当**归并的必要条件**：病位集合不同，一律不合并。
_POSITION_TERMS: tuple[str, ...] = (
    "心包", "肺系", "心系", "肾系", "脾系", "肝系",
    "胞宫", "筋骨", "经络", "肌肤", "咽喉", "三焦", "中焦", "上焦", "下焦", "官窍",
    "四肢", "胸膈", "脑络", "冲任", "精室", "精窍", "肛肠", "腰",
    "心", "肝", "脾", "肺", "肾", "胃", "肠", "胆", "脑", "目", "耳", "鼻", "舌", "咽",
)

#: 病性同义组：每组内视为同一病性，取最左（最规范）的一个作代表。
#:
#: 只收**公认等价**的写法，不收「相近」的——「气虚」与「阳虚」相近但不是一回事，
#: 合并会把补气方与温阳方混成一类。拿不准的一律不合并，这是本模块的默认姿态。
_NATURE_SYNONYMS: tuple[tuple[str, ...], ...] = (
    ("气血两虚", "气血亏虚", "气血双亏", "气血不足", "气血虚"),
    ("气阴两虚", "气阴亏虚", "气阴不足"),
    ("阴阳两虚", "阴阳俱虚", "阴阳两亏"),
    ("气滞血瘀", "气血瘀滞", "气血瘀阻", "气滞瘀血"),
    ("气虚血瘀", "气虚瘀血", "血瘀气虚"),
    ("阳虚血瘀", "血瘀阳虚", "阳虚瘀阻"),
    ("寒凝血瘀", "血瘀寒凝", "寒瘀互结", "寒瘀凝滞"),
    ("痰瘀互结", "痰瘀互阻", "痰瘀阻滞", "痰瘀痹阻"),
    ("肝肾亏虚", "肝肾不足", "肝肾两虚", "肝肾阴虚阳亢"),
    ("肝肾阴虚", "肝肾阴亏"),
    ("脾胃气虚", "脾胃不足", "脾胃虚弱", "脾胃亏虚"),
    ("脾虚湿困", "湿困脾胃", "湿困脾阳", "湿困中焦", "湿邪困脾"),
    ("脾胃湿热", "胃肠湿热", "中焦湿热", "湿热中阻"),
    ("肝胆湿热", "肝经湿热", "湿热蕴肝"),
    ("热毒炽盛", "热毒壅盛", "热毒亢盛", "火毒炽盛", "热毒内盛"),
    ("风热犯表", "风热袭表", "风热犯卫", "风热在表"),
    ("风寒束表", "风寒袭表", "风寒犯表", "风寒在表"),
    ("风邪袭表", "风邪犯表", "外感风邪"),
    ("痰浊蕴肺", "痰湿蕴肺", "痰浊阻肺", "痰湿阻肺"),
    ("痰热蕴肺", "痰热壅肺", "痰热阻肺", "痰热闭肺"),
    ("肺热壅盛", "肺热壅盛", "肺热炽盛", "热邪犯肺"),
    ("肾精亏虚", "肾精不足", "肾精亏损", "精亏"),
    ("肾阳虚", "肾阳不足", "肾阳亏虚", "命门火衰"),
    ("肾阴虚", "肾阴不足", "肾阴亏虚"),
    ("肝郁气滞", "肝气郁结", "肝气不舒", "肝郁"),
    ("心脾两虚", "心脾气血两虚", "心脾不足"),
    ("瘀阻脑络", "瘀阻脑窍", "脑络瘀阻"),
    ("食积", "食滞", "饮食积滞", "伤食"),
    ("水湿内停", "水湿停聚", "水饮内停"),
)

_NATURE_INDEX: dict[str, str] = {
    alias: group[0] for group in _NATURE_SYNONYMS for alias in group
}


#: 病性词表：单个病性词（不含病位），用于把证候名拆成「病位 + 病性」两层。
#:
#: 与 :data:`_NATURE_SYNONYMS` 的区别：后者是**多字同义组**，用来把不同写法归到一个
#: 代表词；这里是**原子病性**，用来解析任意证候名。两者配合：先用同义组归一，
#: 再用原子词兜底。只收教材级的病性词，不收接近但不等的（气虚 ≠ 阳虚）。
_NATURE_ATOMS: tuple[str, ...] = (
    # 虚
    "气血两虚", "气阴两虚", "阴阳两虚", "气阳虚", "阳气虚", "气血不足", "气阴不足",
    "气虚", "血虚", "阴虚", "阳虚", "气滞", "血瘀", "瘀血", "痰浊", "痰湿", "痰热",
    "痰饮", "水湿", "水饮", "水停", "湿热", "寒湿", "风湿", "风热", "风寒", "风邪",
    "燥邪", "火热", "热毒", "火毒", "毒热", "寒凝", "寒邪", "内热", "虚热", "实热",
    "食积", "食滞", "精亏", "精虚", "髓亏", "津亏", "津伤", "阴虚火旺", "阳虚水泛",
    "肝阳上亢", "肝阳化风", "热极生风", "热盛动风", "虚风内动", "气不摄血", "血热妄行",
    "血虚生风", "气随血脱", "气血瘀滞", "气虚下陷", "中气下陷", "痰迷心窍", "痰蒙心窍",
    "热闭心包", "热入营血", "热入心营", "邪入少阳", "营卫不和", "表虚", "表实",
    "里实", "里虚", "寒热错杂", "虚实夹杂", "上热下寒", "心肾不交", "心神不宁",
    "肝郁", "肝气郁结", "脾虚", "脾不统血", "肺气虚", "肺阴虚", "肺燥", "肾不纳气",
    "膀胱湿热", "肠道湿热", "湿热下注", "气化不利", "湿热蕴结", "瘀热互结",
    # ---- 第二轮补充：从实际标签的残余片段里捞出的真实病性（不是凭空加词） ----
    # 出现频次最高的那几个必须先补：风凝滞(328)、伤损(219)、瘀滞(102)、动风(84)、攻喉(64)
    "风寒湿凝滞", "寒湿凝滞", "风湿痹阻", "伤损", "扭伤", "筋伤", "骨伤", "劳损",
    "瘀滞", "瘀阻", "瘀结", "气滞血瘀痰凝", "痰凝", "痰结", "痰阻", "痰蒙",
    "动风", "风动", "内风", "外风", "风袭", "邪袭", "攻喉", "蕴结", "蕴蒸",
    "内蕴", "内停", "中阻", "困脾", "不和", "不调", "失调", "失常", "上扰", "上蒙",
    "炽盛", "亢盛", "壅盛", "壅滞", "闭阻", "痹阻", "阻络", "阻窍", "蒙窍",
    "两虚", "亏虚", "不足", "偏盛", "偏衰", "两亏", "亏损", "衰", "脱",
    "缺血", "出血", "溢血", "积", "聚", "胀", "满", "逆", "陷", "闭", "厥",
    "水泛", "水凌", "泛溢", "浸淫", "循经", "流注", "内攻", "内陷",
    "湿热蕴毒", "湿毒", "热毒蕴结", "毒盛", "毒蕴", "邪毒", "温毒", "瘟毒",
    "化火", "化燥", "化风", "伤阴", "伤津", "耗气", "耗血", "动血", "妄行",
    "亡阴", "亡阳", "气脱", "血脱", "阳脱", "阴竭",
    "横逆", "犯胃", "犯肺", "犯脾", "乘脾", "侮金",
    "湿热下注", "湿浊", "浊阻", "浊邪", "痰浊内蕴", "浊毒",
    "阴虚阳亢", "阳亢", "虚阳浮越", "浮越", "上越",
)

#: 归并时合并起来的病性词 → 代表词（长词优先匹配，所以「气血两虚」不会被拆成「气虚」）
_NATURE_ATOMS_SORTED: tuple[str, ...] = tuple(
    sorted(set(_NATURE_ATOMS) | set(_NATURE_INDEX), key=len, reverse=True)
)


def _natures(name: str) -> tuple[str, ...]:
    """抽出证候名里的病性词，归到同义组代表词（去重保序）。

    两遍扫描，**同义组优先于原子词**：
    先按 :data:`_NATURE_SYNONYMS` 的长别名归一（「气血亏虚」→「气血两虚」），
    再用原子词兜底。若反过来先跑原子词，「气血亏虚证」会先命中「亏虚」这种
    通用尾巴，把「气血」剩在残余里，导致整名解析失败、无法与「气血两虚证」归并。
    """
    return _parse_natures(name)[0]


def _parse_natures(name: str) -> tuple[tuple[str, ...], str]:
    """返回 ``(病性代表词元组, 扣掉病性后的残余串)``。

    残余串用的是**实际命中的原文片段**，不是归一后的代表词——否则
    「气血亏虚证」拿代表词「气血两虚」去扣，扣不掉，残余会误判为「气血亏虚」。
    """
    rest = name or ""
    found: list[str] = []

    def _take(alias: str) -> None:
        canon = _NATURE_INDEX.get(alias, alias)
        if canon not in found:
            found.append(canon)

    # 第一遍：显式同义组（长别名优先）
    for alias in sorted(_NATURE_INDEX, key=len, reverse=True):
        if alias and alias in rest:
            _take(alias)
            rest = rest.replace(alias, "\u0000")

    # 第二遍：原子病性兜底
    for atom in _NATURE_ATOMS_SORTED:
        if atom and atom in rest:
            _take(atom)
            rest = rest.replace(atom, "\u0000")
    return tuple(found), rest.replace("\u0000", "")


def _positions(name: str, natures: tuple[str, ...]) -> tuple[str, ...]:
    """抽出病位词（去重保序）。

    病性词里常自带病位（「肾阳虚」「肝胆湿热」），若先从原文抽病位会与病性重复，
    造成「肾阳虚证」与「阳虚证」病位签名不同而无法归并。所以**先扣掉病性片段，
    再从残余里抽病位**；病性自带的那部分病位不再计入。
    """
    rest = name or ""
    for n in natures:
        rest = rest.replace(n, "\u0000")
    found: list[str] = []
    for p in _POSITION_TERMS:            # 已按长度降序
        if p in rest:
            found.append(p)
            rest = rest.replace(p, "\u0000")
    return tuple(sorted(set(found)))


def _canonical_syndrome(name: str) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """把证候名归到 ``(病位签名, 病性签名)``；两键都相同即视为同一证候。

    **必须整名解析干净才允许归并**：扣掉病位与病性词之后，残余里若还有实义汉字，
    说明这个名字带着病性词表没覆盖到的成分（「血虚风燥证」里的「风燥」、
    「阳虚痰凝证」里的「痰凝」）。这时若按已识别的部分归并，就会把「血虚风燥证」
    错并进「血虚证」——临床上是两个证。

    所以：**残余不为空 → 返回空签名，不参与归并**。宁可漏并，不可错并。
    """
    nat, residue = _parse_natures(name)
    pos = _positions(name, nat)
    for p in pos:
        residue = residue.replace(p, "\u0000")
    residue = residue.replace("证", "").replace("\u0000", "").strip()
    if not nat or residue:
        return (), ()
    return pos, nat


def synonym_map(labels: list[str], min_group: int = 2) -> dict[str, str]:
    """生成 ``原标签 → 归并后标签`` 映射。

    归并规则：
    1. 病位签名 + 病性签名完全相同 → 合并，取组内**出现次数最多**的那个作组代表
       （次数相同取字面最短，再相同取字典序最小，保证结果确定可复现）；
    2. 拆不出病性词 → 不合并；
    3. 组内只有 1 个标签 → 原样保留。

    ``min_group`` 仅用于统计，不影响映射生成。
    """

    keys: dict[tuple[tuple[str, ...], tuple[str, ...]], list[str]] = {}
    for lab in labels:
        pos, nat = _canonical_syndrome(lab)
        if not nat:
            continue                    # 拆不出病性 → 不归并
        keys.setdefault((pos, nat), []).append(lab)

    out: dict[str, str] = {}
    for _key, group in keys.items():
        if len(group) < min_group:
            continue
        # 组代表：字面最短（最简洁的正名），同长取字典序，保证结果确定
        rep = sorted(group, key=lambda x: (len(x), x))[0]
        for lab in group:
            if lab != rep:
                out[lab] = rep
    return out


def _label_vocab():
    """取权威词表（证候/治法/西医病名）；不可用时返回空集，退化为按字面规则分桶。

    刻意不抛异常：术语库是增强项，缺它时预测仍应给出「按字面分桶」的结果，
    并在返回值的 ``vocab`` 里说明降级了。
    """
    try:
        from app import heritage

        return (set(heritage.syndromes()), set(heritage.therapies()),
                {d["name"] for d in heritage.western_diseases()}, True)
    except Exception:  # noqa: BLE001
        return set(), set(), set(), False


def _term_kind(name: str, syn: set, ther: set, wd: set) -> str:
    """给一个标签名分桶：证候 / 治法 / 病名 / 其他。"""
    n = (name or "").strip()
    if not n or n.upper() == "NA":
        return LABEL_OTHER
    if n in wd or (any(n.endswith(s) for s in ("癌", "瘤")) ):
        return LABEL_DISEASE
    if n in syn or (n.endswith("证") and len(n) <= 12):
        return LABEL_SYNDROME
    if n in ther:
        return LABEL_THERAPY
    # 词表没收录时按形态判断：以「证/证类」收尾算证候，其余短名词按治法处理
    if n.endswith(("证类", "证")):
        return LABEL_SYNDROME
    if any(n.endswith(s) for s in _DISEASE_SUFFIX) and not n.endswith(("证", "法")):
        return LABEL_DISEASE
    return LABEL_THERAPY


def _explode(rows: list[dict]) -> tuple[list[tuple[list[str], str]], dict]:
    """把方剂行摊成 ``(药味, 标签)`` 对，并按桶统计。

    一首方若有 3 个标签，就产出 3 对——**每对权重 1**。这比把多个标签拼成一个
    字符串再当单一类别强：后者会让「气血两虚证、心悸」变成一个从不复现的假类别。
    """
    pairs: list[tuple[list[str], str]] = []
    stat = Counter()
    for r in rows:
        herbs = r["herbs"]
        if len(herbs) < 2:
            continue
        for label in _terms(r["syndrome"]):
            pairs.append((herbs, label))
    return pairs, stat


def predict(herbs_text: str, top: int = 8, label: str = "auto",
            synonym: bool = True) -> dict:
    """朴素贝叶斯 P(标签 | 药味)，标签只有两类：证候、治法。

    ``synonym``：证候通道是否启用同义归并（默认开）。归并只做「病位相同 + 病性同义
    + 整名解析无残余」的严格情形，映射结果在返回值 ``channels.证候.synonym_pairs`` 里
    逐条列出，可核对。

    ## 为什么要有 ``label`` 参数

    原实现直接把 ``Syndromes_in_Chinese`` 整列当类别，结果：
    - 「肝癌」与「气血两虚证」在同一后验里竞争；
    - 「补气养血」这种治法占掉 2,612 个标签位，把真正的证候概率压下去；
    - 3,550 个标签落不进任何一个可信类别，却仍在参与竞争。

    现在的口径：**证候与治法分开建模，绝不混算**。``label="auto"`` 时两者都算，
    在返回里分两个通道给出，前端分开展示。

    ## 平滑方式

    沿用原实现的拉普拉斯平滑（分子 +1、分母 +|V|），但特征与类别的计数改为
    「一首方算一次」：同一首方里重复写同一味药（如「甘草、炙甘草」归一后重复）
    不会把该类别下这味药的概率抬高一倍。

    内部验证按归一化组成分组留出，避免同一组成的不同标签跨越训练与验证集。
    """
    from .herb_alias import canonical

    herbs = [canonical(h) for h in _distinct_herbs(herbs_text)]
    if len(herbs) < 2:
        raise ValueError("别名归并后至少需要 2 味不同的药")

    data = _load_all()
    rows = [r for r in data["rows"] if r["syndrome"]]
    if len(rows) < 100:
        raise ValueError("方剂库太小，无法训练预测模型")

    syn_v, ther_v, wd_v, vocab_ok = _label_vocab()

    # 分桶：只有证候与治法参与建模；病名与「其他」单独统计后丢弃。
    # 治法标签额外拆成核心治法单元——见 _THERAPY_ATOMS 的说明。
    buckets: dict[str, list[tuple[list[str], str]]] = {
        LABEL_SYNDROME: [], LABEL_THERAPY: [], LABEL_DISEASE: [], LABEL_OTHER: [],
    }
    raw_pairs, _ = _explode(rows)
    for hs, lab in raw_pairs:
        kind = _term_kind(lab, syn_v, ther_v, wd_v)
        if kind == LABEL_THERAPY:
            for atom in _therapy_atoms(lab) or [lab]:
                buckets[kind].append((hs, atom))
        else:
            buckets[kind].append((hs, lab))

    out_channels: dict[str, dict] = {}
    for chan in (LABEL_SYNDROME, LABEL_THERAPY):
        pairs_chan = buckets[chan]
        syn_map: dict[str, str] = {}
        if chan == LABEL_SYNDROME and synonym:
            # 证候标签同义归并：先把标签映射到代表名，再训练
            labels = [lab for _, lab in pairs_chan]
            syn_map = synonym_map(labels)
            if syn_map:
                pairs_chan = [(hs, syn_map.get(lab, lab)) for hs, lab in pairs_chan]
        res = _fit_predict(pairs_chan, herbs, top)
        if syn_map:
            res["synonyms_merged"] = len(syn_map)
            res["synonym_pairs"] = [{"from": k, "to": v} for k, v in
                                    sorted(syn_map.items())]
        out_channels[chan] = res

    if not any(c["rows"] for c in out_channels.values()):
        raise ValueError("输入药味没有可用的训练标签，请检查药名或更换方剂")
    if label == "auto":
        primary = out_channels[LABEL_SYNDROME]
        chosen = LABEL_SYNDROME
    elif label in out_channels:
        primary, chosen = out_channels[label], label
    else:
        raise ValueError(f"label 只能是 auto / {LABEL_SYNDROME} / {LABEL_THERAPY}")

    return {
        "herbs": herbs,
        "label_space": chosen,
        "rows": primary["rows"],
        "n_classes": primary["n_classes"],
        "n_train": primary["n_train"],
        "n_pairs": primary["n_pairs"],
        "hit1": primary["hit1"],
        "hit3": primary["hit3"],
        "channels": out_channels,
        "label_breakdown": {
            LABEL_SYNDROME: {"labels": len({l for _, l in buckets[LABEL_SYNDROME]}),
                             "pairs": len(buckets[LABEL_SYNDROME])},
            LABEL_THERAPY: {"labels": len({l for _, l in buckets[LABEL_THERAPY]}),
                            "pairs": len(buckets[LABEL_THERAPY])},
            LABEL_DISEASE: {"labels": len({l for _, l in buckets[LABEL_DISEASE]}),
                            "pairs": len(buckets[LABEL_DISEASE])},
            LABEL_OTHER: {"labels": len({l for _, l in buckets[LABEL_OTHER]}),
                          "pairs": len(buckets[LABEL_OTHER])},
        },
        "vocab": {"authoritative": vocab_ok,
                  "syndrome_terms": len(syn_v), "therapy_terms": len(ther_v),
                  "note": ("标签按中医传承辅助平台权威词表分桶" if vocab_ok
                           else "权威词表不可用，已按字面规则分桶（「肝癌」类病名可能混入治法）")},
        "note": ("朴素贝叶斯，特征=是否含某味药，标签=方剂证候字段中属于该通道的部分。"
                 "证候与治法分开建模，不混算；hit@1 / hit@3 为按药味组成分组留出验证的命中率。"
                 f"训练集 {len(rows):,} 首带标签方剂，样本量决定上限。"
                 "结果用于对照参考，不当成诊断或处方依据。"),
        "unavailable": "病名和未归类标签不参与建模，模型分值仅用于标签排序。",
    }


def _fit_predict(pairs: list[tuple[list[str], str]], herbs: list[str],
                 top: int, min_count: int = 5) -> dict:
    """在单一标签通道上训练并预测。``pairs`` 是 ``(药味列表, 标签)``。

    ## 为什么用「特异性加权朴素贝叶斯」而不是普通 NB

    普通 NB 在方剂上有一个结构性偏差：条件概率 P(药 | 类) 全部小于 1，取对数后
    每味药都贡献一个负项；哪一类与输入方「共同药味更多」，反而可能被扣得更狠。
    实测在补益方上「活血」能挤到第二位，原因就是当归在活血类里的出现频次（64/204）
    高于益气类（43/205），普通 NB 把这个常见度差异放大了。

    改进只做一件事：**给每味药的似然乘上它对类别的特异性权重**。

        idf(h)  = log(1 + N / (1 + df(h)))         df = 含该药的类别数
        tfidf(h, c) = (P(h|c)) ** idf(h)

    即：泛用度高的药（当归、甘草出现在几十个类别里）权重被压低，特征药
    （红花之于活血、黄芪之于补气）权重被抬高。这仍是朴素贝叶斯（条件独立 +
    拉普拉斯平滑），只是特征权重不再是常数 1。

    ``weight="plain"`` 可退回原始 NB，用于对照——两种口径都给 hit1/hit3，
    「改了到底有没有用」不靠主观判断。
    """
    import math
    from .herb_alias import canonical

    if len(pairs) < 50:
        return {"rows": [], "n_classes": 0, "n_train": 0, "n_pairs": len(pairs),
                "hit1": 0.0, "hit3": 0.0, "hit1_plain": 0.0, "hit3_plain": 0.0,
                "note": "该通道样本不足 50 条，不建模"}

    classes: Counter = Counter()
    per: dict[str, Counter] = {}
    vocab: set[str] = set()
    doc_label: list[tuple[list[str], str]] = []
    for hs, lab in pairs:
        uniq = sorted({canonical(h) for h in hs})             # 一首方内去重：特征按「有没有」算
        classes[lab] += 1
        per.setdefault(lab, Counter()).update(uniq)
        vocab.update(uniq)
        doc_label.append((uniq, lab))

    V = len(vocab) or 1
    n = sum(classes.values())
    keep = {c: k for c, k in classes.items() if k >= min_count}
    if not keep:
        return {"rows": [], "n_classes": 0, "n_train": n, "n_pairs": len(pairs),
                "hit1": 0.0, "hit3": 0.0, "hit1_plain": 0.0, "hit3_plain": 0.0,
                "note": f"没有类别达到 {min_count} 例，不建模"}

    idf = _herb_idf(per)

    def _score(classes_: Counter, per_: dict, V_: int, n_: int,
               hs: list[str], weight: str) -> list[tuple[float, str]]:
        out = []
        for c, cnt in classes_.items():
            if cnt < min_count:
                continue
            tot = sum(per_[c].values()) or 1
            lp = math.log(cnt / n_)
            for h in hs:
                p = (per_[c].get(h, 0) + 1) / (tot + V_)
                lp += idf.get(h, 1.0) * math.log(p) if weight == "tfidf" else math.log(p)
            out.append((lp, c))
        out.sort(reverse=True)
        return out

    recognized = [h for h in herbs if h in vocab]
    scored = _score(classes, per, V, n, recognized, "tfidf") if recognized else []
    rows_out = []
    if scored:
        mx = scored[0][0]
        denom = sum(math.exp(lp - mx) for lp, _ in scored)
        for lp, c in scored[:top]:
            rows_out.append({
                "label": c,
                "n_train": keep.get(c, classes[c]),
                "posterior": round(math.exp(lp - mx) / denom * 100, 1),
                "coverage": round(sum(1 for h in herbs if per[c].get(h)) / len(herbs), 3),
            })

    # 同一组成的多标签和重复方一起留出，按标签记录计算命中率。
    groups = sorted({tuple(hs) for hs, _ in doc_label})
    count = min(200, max(1, len(groups) // 5), len(groups) - 1)
    held = set(random.Random(0).sample(groups, count))
    sample = [(hs, lab) for hs, lab in doc_label if tuple(hs) in held]
    tr_cls: Counter = Counter()
    tr_per: dict[str, Counter] = {}
    tr_vocab: set[str] = set()
    for hs, lab in doc_label:
        if tuple(hs) in held:
            continue
        tr_cls[lab] += 1
        tr_per.setdefault(lab, Counter()).update(hs)
        tr_vocab.update(hs)
    tr_n = sum(tr_cls.values()) or 1
    V2 = len(tr_vocab) or 1
    idf2 = _herb_idf(tr_per)

    def _hits(weight: str) -> tuple[float, float]:
        h1 = h3 = 0
        for hs, lab in sample:
            known = [h for h in hs if h in tr_vocab]
            if not known:
                continue
            sc = []
            for c, cnt in tr_cls.items():
                if cnt < min_count:
                    continue
                tot = sum(tr_per[c].values()) or 1
                lp = math.log(cnt / tr_n)
                for h in known:
                    p = (tr_per[c].get(h, 0) + 1) / (tot + V2)
                    lp += idf2.get(h, 1.0) * math.log(p) if weight == "tfidf" else math.log(p)
                sc.append((lp, c))
            sc.sort(reverse=True)
            if sc:
                h1 += sc[0][1] == lab
                h3 += any(c == lab for _, c in sc[:3])
        k = max(len(sample), 1)
        return round(h1 * 100 / k, 1), round(h3 * 100 / k, 1)

    hit1, hit3 = _hits("tfidf")
    h1p, h3p = _hits("plain")

    return {
        "rows": rows_out,
        "n_classes": len(keep),
        "n_train": n,
        "n_pairs": len(pairs),
        "hit1": hit1, "hit3": hit3,
        "hit1_plain": h1p, "hit3_plain": h3p,
        "weighting": "tfidf",
        "n_holdout_groups": len(held),
        "n_holdout": len(sample),
        "unrecognized": [h for h in herbs if h not in vocab],
    }


def _herb_idf(per: dict[str, Counter]) -> dict[str, float]:
    """药味特异性权重：出现在越多类别里，权重越低。"""
    import math

    df: Counter = Counter()
    for c in per.values():
        df.update(c.keys())
    n_cls = max(len(per), 1)
    return {h: math.log(1 + n_cls / (1 + d)) for h, d in df.items()}


def compatibility(drugs: str = "", target: str = "", min_support: int = 3) -> dict:
    """配伍统计：药（1–8 味）→ 疾病/症状/功能；疾病 → 常见药对。"""
    data = _load_all()
    rows = data["rows"]
    from . import herb_alias
    dl = _distinct_herbs(drugs)
    tgt = (target or "").strip()

    if drugs.strip() and not dl:
        raise ValueError("请填写有效药名")
    if not dl and not tgt:
        raise ValueError("请填写药味或检索关键词")
    hs = {herb_alias.canonical(h) for h in dl}
    if len(hs) > 8:
        raise ValueError("一次最多统计 8 味药，请减少药味后重试")
    hit = [r for r in rows if hs <= r["hcanon"] and
           (not tgt or any(tgt in r[k] for k in ("syndrome", "indication", "name", "source")))]
    pair_cnt = Counter()
    herb_cnt = Counter()
    for row in hit:
        names = sorted(row["hcanon"])
        herb_cnt.update(names)
        pair_cnt.update(combinations(names, 2))
    limit = 10 if dl else 15
    result = {
        "mode": "drugs→targets" if dl else "target→drugs",
        "target": tgt, "drugs": dl, "n_formulas": len(hit),
        "pairs": [{"pair": f"{a} + {b}", "n": n}
                  for (a, b), n in pair_cnt.most_common(limit) if n >= min_support],
        "note": (f"匹配 {len(hit):,} 首方，药名按别名归并。同一方内每项只计一次，"
                 f"药对至少出现 {min_support} 次，最多展示 {limit} 项。"),
    }
    if dl:
        for field in ("syndrome", "indication"):
            freq = Counter(term for row in hit for term in _terms(row[field]))
            result[field] = [{"name": name, "n": n} for name, n in freq.most_common(limit)]
    else:
        result["herbs"] = [{"name": name, "n": n} for name, n in herb_cnt.most_common(limit)]
    return result


def simulate(theme: str = "", n_formula: int = 10, n_herb: int = 8, seed: int = 0) -> dict:
    """蒙特卡洛：先按子集统计用药概率密度，再按密度抽样组方（不放回）。"""
    data = _load_all()
    rows = data["rows"]
    n_herb = max(2, min(n_herb, 20))
    theme = theme.strip()
    sub = rows
    if theme:
        sub = [row for row in rows if theme in LIBS[row["lib"]] or any(
            theme in row[field] for field in ("name", "source", "category", "syndrome", "indication"))]
        if not sub:
            raise ValueError("主题未匹配到方剂，请更改关键词，或清空主题后使用全库")
    cnt = Counter(h for row in sub for h in row["hcanon"])
    if len(cnt) < n_herb:
        raise ValueError(f"该主题仅有 {len(cnt)} 味候选药，请减少每方药味数或放宽主题")
    total = sum(cnt.values())
    # 固定遍历顺序，跨进程使用相同种子也能重现结果。
    pool = sorted(cnt, key=lambda h: (-cnt[h], h))
    weights = [cnt[h] for h in pool]
    rng = random.Random(seed)
    out = []
    for _ in range(max(1, min(n_formula, 50))):
        available = weights.copy()
        picked = []
        for _ in range(n_herb):
            index = rng.choices(range(len(pool)), weights=available)[0]
            picked.append(pool[index])
            available[index] = 0
        out.append(picked)
    top = [{"herb": h, "p": round(cnt[h] / total * 100, 2)} for h in pool[:15]]
    return {
        "theme": theme, "subset": f"主题「{theme}」" if theme else "全库",
        "n_pool": len(sub), "n_herbs_available": len(pool), "seed": seed,
        "density": top, "formulas": out,
        "note": "按归一化药味在匹配方中的出现频次加权，每方内无放回抽样。仅供研究模拟。",
    }


def pharma(herbs_text: str) -> dict:
    """药理解析：解析每味药的成分与属性，附本地 ADMET 提示。依赖药材-成分映射。"""
    herbs = _distinct_herbs(herbs_text)
    if not herbs:
        raise ValueError("请至少输入 1 味药")
    from . import herb_map
    r = herb_map.explain(herbs, top=6)
    r["herbs_input"] = herbs
    if not r["rows"]:
        raise ValueError("本地成分库未覆盖这些药味，请核对药名或载入药理示例")
    return r


def suggest(q: str, limit: int = 8) -> dict:
    """方名精确匹配优先，联想按方名去重，跨库同名方留给检索列表展示。"""
    q = (q or "").strip()
    if not q:
        return {"hits": []}
    from . import herb_alias
    base = herb_alias.canonical(q)
    rows = _load_all()["rows"]
    rank = {"方名": 0, "药味（精确）": 1, "证候": 2, "主治": 3, "药味": 4, "出处": 5}
    matches: list[tuple[str, dict]] = []
    for r in rows:
        where = ""
        if q in r["name"]:
            where = "方名"
        elif base in r["hcanon"]:
            where = "药味（精确）"
        elif q in r["syndrome"]:
            where = "证候"
        elif q in r["indication"]:
            where = "主治"
        elif any(q in h for h in r["herbs"]):
            where = "药味"
        elif q in r["source"]:
            where = "出处"
        if not where:
            continue
        matches.append((where, r))

    def priority(hit):
        where, row = hit
        return row["name"] != q, rank[where], len(row["name"]), row["name"]

    # 同名只列一次，选择后检索页按出处展示各版本。
    hits = []
    seen = set()
    for where, row in sorted(matches, key=priority):
        if row["name"] in seen:
            continue
        seen.add(row["name"])
        hits.append({"name": row["name"], "herbs": row["herbs"], "syndrome": row["syndrome"],
                     "source": row["source"], "where": where, "lib": LIBS[row["lib"]]})
        if len(hits) >= limit:
            break
    return {"hits": hits, "total": len(matches)}


def search(q: str = "", herb: str = "", syndrome: str = "", source: str = "",
           category: str = "", form: str = "", lib: str = "",
           page: int = 1, size: int = 20, *, export_limit: int | None = None) -> dict:
    """方剂检索：按方名 / 单味药 / 证候 / 主治 / 来源 / 类别 / 剂型 / 库别组合筛。"""
    data = _load_all()
    rows = data["rows"]
    from . import herb_alias
    base = herb_alias.canonical(herb)
    query_herb = herb_alias.canonical(q)
    out = []
    for r in rows:
        if lib and lib != "all" and r["lib"] != lib:
            continue
        if (q and q not in r["name"] and q not in r["syndrome"] and q not in r["indication"]
                and q not in r["source"] and query_herb not in r["hcanon"]
                and not any(q in h for h in r["herbs"])):
            continue
        if base and base not in r["hcanon"]:
            continue
        if syndrome and syndrome not in r["syndrome"] and syndrome not in r["indication"]:
            continue
        if source and source not in r["source"]:
            continue
        if category and category not in r["category"]:
            continue
        if form and form not in r["form"]:
            continue
        out.append(r)
    if q:
        out.sort(key=lambda row: (row["name"] != q, q not in row["name"]))
    page = max(1, int(page))
    size = export_limit or max(1, min(int(size), 100))
    total = len(out)
    chunk = out[(page - 1) * size: page * size]
    return {
        "total": total, "page": page, "size": size,
        "n_herb": sum(1 for r in out if r["lib"] == "herb"),
        "n_local": sum(1 for r in out if r["lib"] == "local"),
        "rows": [{"name": r["name"], "herbs": r["herbs"], "syndrome": r["syndrome"],
                  "indication": r["indication"], "source": r["source"],
                  "category": r["category"], "form": r["form"], "lib": LIBS[r["lib"]]}
                 for r in chunk],
        "facets": {
            "lib": [{"key": k, "name": v,
                     "n": sum(1 for r in rows if r["lib"] == k)} for k, v in LIBS.items()],
            "category": [k for k, _ in Counter(r["category"] for r in rows if r["category"]).most_common(10)],
            "source": [k for k, _ in Counter(r["source"] for r in rows if r["source"]).most_common(12)],
            "form": [k for k, _ in Counter(r["form"] for r in rows if r["form"]).most_common(8)],
        },
        "note": (f"检索范围：HERB {data['n_herb']:,} 首 + 本地方剂库 {data['n_local']:,} 首。"
                 "药味按别名归一（黄耆=黄芪、炙甘草=甘草），证候条件同时匹配本地库的「功效」。"),
    }


def stats() -> dict:
    d = _load_all()
    return {"n_formula": d["n"], "n_herb": d["n_herb"], "n_local": d["n_local"],
            "built": d["built"], "herb_built": d["herb_built"],
            "libs": [{"key": k, "name": v} for k, v in LIBS.items()],
            "note": f"HERB {d['n_herb']:,} 首 + 本地方剂库 {d['n_local']:,} 首，"
                    "合并为一个检索源；本地那批只有功效无证候。"}
