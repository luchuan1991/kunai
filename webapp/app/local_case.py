"""本地病案库与方剂库：把用户自己的两个 Excel 导进 SQLite，供各分析模块直接调用。

数据来源
- `data/tcm/病案2026-2总.xlsx`：Sheet1（ID / Title / Case），50,990 条医案全文，含主诉、辨证、
  治法、主方、药用、按语；
- `data/tcm/fang 的备份.xlk`：Sheet1（ID / 名称 / 配方 / 出处 / 炮制 / 功效 / 使用方法 / 注意）。

解析口径（只做能落地的抽取，不做语义理解）
- 疾病：优先「中医诊断：」，其次「西医诊断：」，再次标题；
- 证候：「辨证：」后面那一句；没有就空着；
- 药物：找「药用：」「处方：」「方药：」之后到句号/分号的一段，按中文逗号顿号切开，
  再剥离剂量（6g / 10 克 / 3 钱）。剥不出来就整段当药名，宁可留着也不丢。

为什么单独建库：50,990 条医案每次现解析要一分多钟，进 SQLite 后按证候/药味检索是毫秒级。
"""

from __future__ import annotations

import re
import sqlite3
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
DB = Path(__file__).resolve().parents[1] / "var" / "db" / "local.db"
CASE_XLSX = DATA / "tcm" / "病案2026-2总.xlsx"
FORMULA_XLK = DATA / "tcm" / "fang 的备份.xlk"

DOSE = re.compile(r"\d+(?:\.\d+)?\s*(?:g|G|克|mg|毫克|钱|两|片|枚|个|ml|毫升)?")
SPLIT = re.compile(r"[，,、;；\s]+")

# 方剂表的「配方」写成「黄芪3钱、当归（酒洗）2钱、甘草（炙）半两」这种，
# 直接当药名会让「含黄芪」检索失败（实际存的是「黄芪3钱」）。
# 下面这套清洗只做四件事：剥括号、剥剂量、剥纯数字、丢掉明显是炮制/煎服说明的长串。
_HB = re.compile(r"[（(][^）)]*[）)]?")
_UNITS = "g|G|克|mg|毫克|钱|两|分|片|枚|个|只|条|支|对|具|寸|尺|升|合|斤|铢|字|握|把|茎|叶|朵|粒|撮|盏|匕"
_NUM = r"[0-9０-９一二三四五六七八九十百半]+"
_HDOSE = re.compile(_NUM + r"\s*(?:" + _UNITS + r")")
_PURENUM = re.compile(r"^(?:" + _NUM + r")+$")   # 只匹配整串都是数字，别把「半夏」「五味子」的「半」「五」剥掉
_VERB = re.compile(r"煮|炒|研|为度|煎|服|去皮|去心|浸|焙|煨|炮|捣|锉|碎|切片|晒|阴干|制|各|同|熬|烧|存性|用")
_TAIL = re.compile(r"(?:各半两|各半|各|半两|半)$")   # 「芫花各半」→「芫花」


def clean_herbs(raw: str) -> list[str]:
    """把「黄芪3钱（蜜炙）」清洗成「黄芪」。

    先在整段上剥括号——若先按分隔符切，「甘草（炙）」里的空格会把括号切成两半，
    留下「锉）」这类碎片（实测 2,200 次）。长度 <2 或 >7 的、含数字的、
    含炮制动词的长串一律丢弃：宁可少一味，也不把「焙干」当药。
    """
    seg = _HB.sub("", str(raw or ""))
    out, seen = [], set()
    for tok in SPLIT.split(seg):
        t = _HDOSE.sub("", tok).strip(" 　·、,，。;；:：）)")
        for _ in range(2):
            t = _TAIL.sub("", t)
        if _PURENUM.match(t):
            continue
        if not (2 <= len(t) <= 7) or re.search(r"\d", t):
            continue
        if len(t) > 4 and _VERB.search(t):
            continue
        if t in seen:
            continue
        seen.add(t)
        out.append(t)
    return out


def _con() -> sqlite3.Connection:
    DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    return con


def _field(text: str, *keys: str) -> str:
    for k in keys:
        m = re.search(k + r"[：:]\s*([^。；;\n]{1,40})", text)
        if m:
            return m.group(1).strip()
    return ""


def _disease(text: str, title: str) -> str:
    """诊断优先；取不到就空着。
    标题多是书名或「某某教授治验」，当病名会把「圆运动古中医临证应用」算成疾病——
    第一版就是这么错的，2879 条「黄芪」里冒出一堆书名。"""
    d = _field(text, "中医诊断", "西医诊断", "诊断")
    if d:
        return d
    # 不再拿标题兜底：这些标题多是书名/医集名，当病名统计会污染分布
    return ""


def _drugs(text: str) -> list[str]:
    m = re.search(r"(?:药用|处方|方药|组成)[：:]\s*([^。]{2,400})", text)
    if not m:
        return []
    seg = m.group(1)
    out = []
    for tok in SPLIT.split(seg):
        tok = DOSE.sub("", tok).strip(" 。，、；")
        if 1 < len(tok) <= 8 and not re.search(r"[0-9A-Za-z]", tok):
            out.append(tok)
    return out


def import_cases(force: bool = False) -> dict:
    if not CASE_XLSX.exists():
        raise FileNotFoundError(f"缺少 {CASE_XLSX}")
    con = _con()
    con.execute("""create table if not exists cases(
        id integer primary key, title text, disease text, syndrome text,
        therapy text, formula text, herbs text, n_herbs integer, text text)""")
    n = con.execute("select count(*) from cases").fetchone()[0]
    if n and not force:
        con.close()
        return {"cases": n, "skipped": True}

    import pandas as pd
    df = pd.read_excel(CASE_XLSX, sheet_name="Sheet1")
    con.execute("delete from cases")
    rows = []
    for _, r in df.iterrows():
        text = str(r.get("Case") or "")
        if len(text) < 20:
            continue
        herbs = _drugs(text)
        rows.append((
            int(r.get("ID")) if str(r.get("ID")).isdigit() else None,
            str(r.get("Title") or "").strip(),
            _disease(text, str(r.get("Title") or "")),
            _field(text, "辨证", "证型"),
            _field(text, "治法", "治则"),
            _field(text, "主方", "方剂"),
            "、".join(herbs),
            len(herbs),
            text[:4000],
        ))
    con.executemany("""insert or replace into cases
        (id,title,disease,syndrome,therapy,formula,herbs,n_herbs,text)
        values (?,?,?,?,?,?,?,?,?)""", rows)
    con.execute("create index if not exists idx_case_syn on cases(syndrome)")
    con.execute("create index if not exists idx_case_dis on cases(disease)")
    con.commit()
    con.close()
    return {"cases": len(rows), "skipped": False}


def import_formulas(force: bool = False) -> dict:
    if not FORMULA_XLK.exists():
        raise FileNotFoundError(f"缺少 {FORMULA_XLK}")
    con = _con()
    con.execute("""create table if not exists formulas(
        id integer primary key, name text, herbs text, source text,
        process text, effect text, usage text, note text, raw text)""")
    # 老表没有 raw 列（存原始配方），补一列；SQLite 的 add column 是常数时间
    cols = {r[1] for r in con.execute("PRAGMA table_info(formulas)")}
    if "raw" not in cols:
        con.execute("alter table formulas add column raw text")
        force = True
    n = con.execute("select count(*) from formulas").fetchone()[0]
    if n and not force:
        con.close()
        return {"formulas": n, "skipped": True}

    import pandas as pd
    df = pd.read_excel(FORMULA_XLK, sheet_name="Sheet1")
    con.execute("delete from formulas")
    rows = []
    for _, r in df.iterrows():
        name = str(r.get("名称") or "").strip()
        if not name:
            continue
        raw = str(r.get("配方") or "").strip()
        herbs = clean_herbs(raw)
        if not herbs:
            continue
        rows.append((
            int(r.get("ID")) if str(r.get("ID")).isdigit() else None,
            name, "、".join(herbs), str(r.get("出处") or "").strip(),
            str(r.get("炮制") or "").strip(), str(r.get("功效") or "").strip(),
            str(r.get("使用方法") or "").strip(), str(r.get("注意") or "").strip(),
            raw,
        ))
    con.executemany("""insert or replace into formulas
        (id,name,herbs,source,process,effect,usage,note,raw) values (?,?,?,?,?,?,?,?,?)""", rows)
    con.commit()
    con.close()
    return {"formulas": len(rows), "skipped": False}


def stats() -> dict:
    con = _con()
    try:
        c = con.execute("select count(*) from cases").fetchone()[0]
        f = con.execute("select count(*) from formulas").fetchone()[0]
        syn = [{"name": r[0], "n": r[1]} for r in con.execute(
            "select syndrome, count(*) c from cases where syndrome<>'' "
            "group by syndrome order by c desc limit 12")]
        dis = [{"name": r[0], "n": r[1]} for r in con.execute(
            "select disease, count(*) c from cases where disease<>'' "
            "group by disease order by c desc limit 12")]
        n_dis = con.execute("select count(distinct disease) from cases where disease<>''").fetchone()[0]
        n_syn = con.execute("select count(distinct syndrome) from cases where syndrome<>''").fetchone()[0]
    except sqlite3.Error:
        c = f = 0
        syn, dis = [], []
        n_dis = n_syn = 0
    con.close()
    return {"cases": c, "formulas": f, "syndrome": syn, "disease": dis,
            "n_disease": n_dis, "n_syndrome": n_syn,
            "built": time.strftime("%Y-%m-%d") if c else ""}


def search_cases(q: str = "", syndrome: str = "", disease: str = "",
                 herb: str = "", min_herbs: int = 0, page: int = 1, size: int = 20) -> dict:
    where, args = [], []
    if q:
        where.append("(text like ? or title like ?)")
        args += [f"%{q}%"] * 2
    if syndrome:
        where.append("syndrome like ?")
        args.append(f"%{syndrome}%")
    if disease:
        where.append("disease like ?")
        args.append(f"%{disease}%")
    if herb:
        # 病案里「黄耆」「炙甘草」与「黄芪」「甘草」是一味药，按别名族展开后再拼 OR
        from . import herb_alias
        fam = herb_alias.family(herb)
        where.append("(" + " or ".join(["herbs like ?"] * len(fam)) + ")")
        args += [f"%{x}%" for x in fam]
    if min_herbs:
        where.append("n_herbs >= ?")
        args.append(int(min_herbs))
    sql = " from cases" + (" where " + " and ".join(where) if where else "")
    con = _con()
    total = con.execute("select count(*)" + sql, args).fetchone()[0]
    size = max(1, min(int(size), 100))
    rows = con.execute("select *" + sql + " order by n_herbs desc limit ? offset ?",
                       args + [size, (max(1, int(page)) - 1) * size]).fetchall()
    con.close()
    return {"total": total, "page": page, "size": size,
            "rows": [{"id": r["id"], "title": r["title"], "disease": r["disease"],
                      "syndrome": r["syndrome"], "formula": r["formula"],
                      "herbs": r["herbs"], "n_herbs": r["n_herbs"],
                      "text": (r["text"] or "")[:260]} for r in rows]}


def case_detail(cid: int) -> dict:
    """单条医案全文。列表里只给 260 字，点开才拉全文。"""
    con = _con()
    r = con.execute("select * from cases where id=?", (int(cid),)).fetchone()
    con.close()
    if not r:
        raise ValueError(f"没有 id={cid} 的医案")
    return {"id": r["id"], "title": r["title"], "disease": r["disease"],
            "syndrome": r["syndrome"], "therapy": r["therapy"],
            "formula": r["formula"], "herbs": r["herbs"],
            "n_herbs": r["n_herbs"], "text": r["text"] or ""}


def export_csv(syndrome: str = "", disease: str = "", herb: str = "",
               min_herbs: int = 0, limit: int = 5000, q: str = "") -> str:
    """导出成「医案表」CSV，直接喂给医案数据挖掘的输入框。"""
    r = search_cases(q, syndrome, disease, herb, min_herbs, 1, max(1, min(limit, 20000)))
    lines = ["疾病,证候,药物"]
    for x in r["rows"]:
        lines.append(",".join(['"' + (x["disease"] or "").replace('"', '""') + '"',
                               '"' + (x["syndrome"] or "").replace('"', '""') + '"',
                               '"' + (x["herbs"] or "").replace('"', '""') + '"']))
    return "\n".join(lines)


def formulas(q: str = "", limit: int = 50) -> list[dict]:
    con = _con()
    if q:
        rows = con.execute("select * from formulas where name like ? or herbs like ? or effect like ? "
                           "limit ?", (f"%{q}%", f"%{q}%", f"%{q}%", limit)).fetchall()
    else:
        rows = con.execute("select * from formulas limit ?", (limit,)).fetchall()
    con.close()
    return [{"id": r["id"], "name": r["name"], "herbs": r["herbs"], "source": r["source"],
             "effect": r["effect"], "usage": r["usage"]} for r in rows]


def build_all(force: bool = False) -> dict:
    c = import_cases(force)
    f = import_formulas(force)
    return {"cases": c["cases"], "formulas": f["formulas"],
            "skipped": c["skipped"] and f["skipped"], **stats()}
