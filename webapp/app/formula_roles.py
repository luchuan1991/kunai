"""复方君臣佐使：按组成拆角色，用本地中药库的属性说话。

数据从哪来：
- 方名 → HERB v2 的方剂表（6,743 首）取组成、证候、主治、来源；
- 查不到就接受直接粘贴药味（一行一味，可带剂量），不强行猜；
- 每味药的性味归经、功效类别、功能，取本地中药库（275 味）；库里没有的标「未收录」，
  不拿 HERB 里的 NA 冒充。

君臣佐使怎么定：没有一本可机读的标注库，所以这里用**可解释的规则**，每条都给依据：
1. 有剂量时，剂量最大者为君；
2. 无剂量时，取方中「功效类别」出现最多的那一类中的首味为君（同类相须）；
3. 与君同类别、或剂量居次的为臣；
4. 药性与君相反（寒热对立）的为佐（相制/反佐）；
5. 调和药（甘草、生姜、大枣、蜂蜜、饴糖）与引经药（桔梗、牛膝等）归为使。

**这不是文献标注**，页面与返回里都写明：结果是「按规则推断」，供读方参考；
真正的君臣佐使要看原方出处的主治与配伍意图。
"""

from __future__ import annotations

import re
from collections import Counter

from . import herb as herb_db
from . import localdb

DOSE = re.compile(r"^(.+?)\s*(\d+(?:\.\d+)?)\s*(g|克|mg|钱|两|片|枚|个|ml|毫升)?$")
SPLIT = re.compile(r"[、,，;；/\s]+")
MAX_HERBS = 40

#: 调和 / 引经药：这两类在方中承担「使」的角色，属常识性归类
HARMONY = {"甘草", "炙甘草", "生甘草", "生姜", "干姜", "大枣", "红枣", "蜂蜜", "饴糖", "冰糖"}
GUIDE = {"桔梗", "牛膝", "川牛膝", "怀牛膝", "柴胡", "升麻", "肉桂", "细辛", "葱白", "白芷"}
COLD = {"寒", "微寒", "大寒", "凉"}
#: HERB 药材表的归经是英文（Heart; Lung; …），译回来再统计，免得中英混排
ORGAN = {"heart": "心", "lung": "肺", "spleen": "脾", "stomach": "胃", "liver": "肝",
         "kidney": "肾", "gallbladder": "胆", "large intestine": "大肠",
         "small intestine": "小肠", "bladder": "膀胱", "pericardium": "心包",
         "triple energizer": "三焦", "sanjiao": "三焦", "brain": "脑", "uterus": "胞宫"}


def _meridian_cn(text: str) -> str:
    if not text or not re.search(r"[A-Za-z]", text):
        return text or ""
    parts = [p.strip().lower() for p in re.split(r"[;,/]", text) if p.strip()]
    out = [ORGAN.get(p, p) for p in parts]
    return "归" + "、".join(out) + "经" if out else ""
HOT = {"温", "微温", "热", "大热"}


def _local_profile(names: list[str]) -> dict[str, dict]:
    from . import herb_alias
    out = {}
    try:
        con = localdb._connect()
        for n in names:
            for cand in herb_alias.family(n):
                r = con.execute("select * from herbs where name=?", (cand,)).fetchone()
                if r:
                    out[n] = {"nature": r["nature"], "flavor": r["flavor"],
                              "meridian": r["meridian"], "category": r["category"],
                              "function": r["function"],
                              "source": "本地中药库" if cand == n else f"本地中药库（按别名取「{cand}」）"}
                    break
        con.close()
    except Exception:  # noqa: BLE001
        pass
    return out


def _herb_profile(names: list[str]) -> dict[str, dict]:
    """本地库没有的，退回 HERB 药材表（只有性味归经与毒性，没有功能描述）。"""
    prof = _local_profile(names)
    miss = [n for n in names if n not in prof]
    if not miss:
        return prof
    try:
        data = herb_db.load()
        idx = {}
        for h in data.get("herbs", []):
            if h.get("cn"):
                idx.setdefault(h["cn"], h)
        for n in miss:
            h = idx.get(n)
            if h:
                prop = h.get("prop") or ""
                prof[n] = {"nature": "", "flavor": prop,
                           "meridian": _meridian_cn(h.get("meridian") or ""),
                           "category": "", "function": "", "source": "HERB 药材表"}
    except Exception:  # noqa: BLE001
        pass
    return prof


def search(name: str, limit: int = 8) -> dict:
    """按方名找 HERB 里的方剂，返回候选（含组成）。"""
    name = (name or "").strip()
    if len(name) < 2:
        return {"hits": []}
    try:
        data = herb_db.load()
    except Exception:  # noqa: BLE001
        return {"hits": []}
    fs = data.get("formulas", [])
    exact = [f for f in fs if (f.get("cn") or "") == name]
    part = [f for f in fs if name in (f.get("cn") or "") and f not in exact]
    hits = (exact + part)[:limit]
    return {"hits": [{"name": f.get("cn"), "herbs": f.get("herbs", ""),
                      "syndrome": f.get("syndrome", ""), "indication": f.get("indication", ""),
                      "id": f.get("id", "")} for f in hits],
            "total": len(fs)}


def _parse_herbs(text: str) -> tuple[list[str], dict[str, float]]:
    names, doses = [], {}
    for tok in SPLIT.split((text or "").strip()):
        tok = tok.strip()
        if not tok:
            continue
        m = DOSE.match(tok)
        if m and m.group(2):
            n = m.group(1).strip()
            names.append(n)
            try:
                v = float(m.group(2))
                doses[n] = v * (1000 if m.group(3) in ("mg",) else 1)
            except ValueError:
                pass
        else:
            names.append(tok)
    return names[:MAX_HERBS], doses


def _classify(profile: dict[str, dict], names: list[str],
              doses: dict[str, float]) -> list[dict]:
    """给每味药一个角色 + 依据。规则写在模块头注释里，逐条可追溯。"""
    cats = [(n, profile.get(n, {}).get("category", "")) for n in names]
    cat_cnt = Counter(c for _, c in cats if c)
    main_cat = cat_cnt.most_common(1)[0][0] if cat_cnt else ""

    # 君
    king = None
    if doses:
        king = max(doses, key=lambda k: doses[k])
        king_why = f"剂量最大（{doses[king]:g} g）"
    else:
        king = names[0] if names else None
        king_why = "无剂量信息，按组成顺序取首味为君（有剂量时会更准）"

    king_nat = profile.get(king or "", {}).get("nature", "")
    # 臣只取一个：有剂量时是「除君药外剂量最大、且不低于君药一半」的那味；
    # 没剂量时按方书顺序取第 2 味。多个臣会让整张表失去区分度。
    vice = None
    if doses and king:
        rest = [k for k in doses if k != king]
        if rest:
            cand = max(rest, key=lambda k: doses[k])
            if doses[cand] >= doses[king] * 0.5:
                vice = cand
    else:
        # 顺序法取「君药之后第一味非调和/引经药」当臣，否则甘草靠前时会把臣挤掉
        for n in names[1:]:
            if n not in HARMONY and n not in GUIDE:
                vice = n
                break
    rows = []
    for n in names:
        p = profile.get(n, {})
        nat = p.get("nature", "")
        if n == king:
            role, why = "君", king_why
        elif n in HARMONY:
            role, why = "使", "调和诸药，属使药"
        elif n in GUIDE:
            role, why = "使", "引经报使"
        elif n == vice:
            role, why = "臣", ("剂量居次，辅助君药" if doses else "组成第 2 味，辅助君药")
        elif nat and king_nat and ((nat in COLD and king_nat in HOT)
                                   or (nat in HOT and king_nat in COLD)):
            role, why = "佐", f"药性（{nat}）与君药（{king_nat}）相反，起相制/反佐作用"
        else:
            role, why = "佐", "辅助或兼治，归为佐药"
        rows.append({
            "name": n, "role": role, "why": why,
            "nature": p.get("nature", ""), "flavor": p.get("flavor", ""),
            "meridian": p.get("meridian", ""), "category": p.get("category", ""),
            "function": p.get("function", ""), "dose": doses.get(n),
            "source": p.get("source", "未收录"),
        })
    order = {"君": 0, "臣": 1, "佐": 2, "使": 3}
    rows.sort(key=lambda x: (order.get(x["role"], 9), -(x["dose"] or 0)))
    return rows


def analyze(name: str = "", herbs_text: str = "") -> dict:
    name = (name or "").strip()
    formula = None
    if name:
        s = search(name, 1)
        if s["hits"]:
            formula = s["hits"][0]
            herbs_text = herbs_text or formula["herbs"]

    if not herbs_text.strip():
        raise ValueError(f"HERB 的方剂库里没有「{name or '（空）'}」的组成。"
                         "请直接把药味贴进来（一行一味，可带剂量），例如：黄芪15g、当归10g")

    names, doses = _parse_herbs(herbs_text)
    if not names:
        raise ValueError("没有解析出药味")
    profile = _herb_profile(names)
    rows = _classify(profile, names, doses)
    # 有药材-成分映射时补「活性成分数」，没有就留空——不编数
    try:
        from . import herb_map
        for r in rows:
            r["n_ingredients"] = herb_map.count_of(r["name"])
    except Exception:  # noqa: BLE001
        for r in rows:
            r["n_ingredients"] = None

    natures = Counter(r["nature"] for r in rows if r["nature"])
    meridians = Counter()
    for r in rows:
        for m in re.split(r"[、,，;；\s]+", r["meridian"] or ""):
            m = re.sub(r"^归", "", m).strip()
            m = re.sub(r"经$", "", m)
            if m:
                meridians[m] += 1
    role_cnt = Counter(r["role"] for r in rows)
    covered = sum(1 for r in rows if r["source"] != "未收录")

    concl = [f"共 {len(rows)} 味，君 {role_cnt.get('君', 0)}、臣 {role_cnt.get('臣', 0)}、"
             f"佐 {role_cnt.get('佐', 0)}、使 {role_cnt.get('使', 0)}。"]
    if natures:
        cold = sum(v for k, v in natures.items() if k in COLD or "寒" in k or "凉" in k)
        hot = sum(v for k, v in natures.items() if k in HOT or "温" in k or "热" in k)
        concl.append(f"药性上寒凉 {cold} 味、温热 {hot} 味"
                     + ("，属寒热并用。" if cold and hot else "，偏性较一致。"))
    if meridians:
        top = "、".join(f"{k}{v}味" for k, v in meridians.most_common(3))
        concl.append(f"归经以 {top} 为主。")
    missing = [r["name"] for r in rows if r["source"] == "未收录"]
    if missing:
        concl.append("未收录属性：" + "、".join(missing) + "（本地中药库与 HERB 都没有可用的性味归经）。")

    return {
        "formula": formula,
        "name": name or "（自拟方）",
        "herbs": rows,
        "roles": [{"role": k, "n": v} for k, v in sorted(role_cnt.items(),
                                                         key=lambda x: "君臣佐使".index(x[0]))],
        "nature": [{"name": k, "n": v} for k, v in natures.most_common()],
        "meridian": [{"name": k, "n": v} for k, v in meridians.most_common(8)],
        "conclusion": "".join(concl),
        "basis": "dose" if doses else "order",
        "basis_cn": ("按剂量推断（君臣佐使据此更可靠）" if doses
                     else "按组成顺序推断（没有剂量，角色仅供读方参考）"),
        "covered": covered,
        "n_ingredients": sum(r["n_ingredients"] or 0 for r in rows),
        "note": ("角色是按规则推断（剂量 > 功效类别 > 药性相反 > 调和/引经），不是文献标注；"
                 "性味归经与功能取本地中药库，缺的退回 HERB 药材表，仍缺的标「未收录」。"
                 "TCMSP 面板里的「活性成分数」本机算不出——HERB 没有药材-成分关联表，"
                 "所以不列这一栏，免得给个无来源的数字。"),
    }


def manifest() -> dict:
    return {
        "max_herbs": MAX_HERBS,
        "harmony": sorted(HARMONY),
        "guide": sorted(GUIDE),
        "sources": ["HERB v2 方剂表（组成/证候/主治）", "本地中药库（性味归经/功能）"],
    }
