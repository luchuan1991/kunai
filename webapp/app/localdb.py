"""本地数据库与资料档案：把「能入库的」真正入库，「不能读的」说清楚。

四个来源，四种处理方式：
1. chinesemed.xlsx（275 味中药的属性表）→ 建 SQLite（var/db/zhongyao.db），可搜索、可筛选、可导出；
2. TCMSP中药网络药理学资料/（203 个文件：脚本、示例数据、KEGG 通路图、教程 PDF）→ 建文件索引，
   平台上可浏览、预览文本、下载原件。它们是教程素材，不是关系型数据，硬塞进表反而没法用；
3. 双样本安装包.zip（7 个 R 包源码）→ 只登记清单与用途，不自动安装（装不装、装哪儿由使用者决定）；
4. TcmHeritage.db：**曾判定为加密库放弃，2026-12-05 已破译并接入**，见 ``app.heritage``。
   该库用的是 SQLite 页级整页异或（key = 第 2 空页密文），不是 SQLCipher；解出后 33 张表、
   656 条证候、848 条治法、8,523 条化合物全部可读。因此这里不再返回「无法读取」，
   而是把规模报给前端，具体查询走 ``/api/heritage/*``。

为什么中药表用 SQLite 而不是直接读 Excel：
- 每次查询都解析 xlsx（275 行 × 14 列）没必要，而且筛选要按归经拆分；
- 搜索要跨 药名 / 别名 / 拼音 / 功能 / 归经 五列，SQL 的 LIKE 比 Python 循环干净。
"""

from __future__ import annotations

import csv
import io
import json
import re
import sqlite3
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]          # D:/kunai
DATA = ROOT / "data"
DB_DIR = Path(__file__).resolve().parents[1] / "var" / "db"
DB_PATH = DB_DIR / "zhongyao.db"
HERB_XLSX = DATA / "tcm" / "chinesemed.xlsx"
HERB_TSV = DATA / "herb" / "HERB_herb_info_v2.txt"
MATERIALS = DATA / "TCMSP中药网络药理学资料"
RZIP = DATA / "misc" / "双样本安装包.zip"

TEXT_EXT = {".txt", ".pl", ".r", ".tsv", ".csv", ".xls", ".log", ".xml", ".md"}
PREVIEW_LIMIT = 60_000          # 预览最多读 60 KB，uniprot.tsv 有 20 MB，不能整个吞进来

RP_USE = {
    "TwoSampleMR": "两样本孟德尔随机化主包：IVW、MR-Egger、加权中位数、留一法",
    "MRInstruments": "工具变量库：eQTL / pQTL 等公开 GWAS 汇总数据的 SNP 清单",
    "MR-PRESSO": "多效性检测与离群值校正（MR-PRESSO global / outlier test）",
    "MRMix": "MR-Mix 混合模型，适用于暴露-结局多效性情形",
    "RadialMR": "径向 MR：离群 SNP 的可视化与剔除",
    "ieugwasr": "IEU OpenGWAS 接口：在线取 GWAS 汇总统计、clump 工具变量",
    "plyr": "数据拆分-合并工具（老包，TwoSampleMR 的依赖）",
}


class LocalDBFailed(RuntimeError):
    pass


# ------------------------------------------------------------------ 中药属性库

def _connect() -> sqlite3.Connection:
    DB_DIR.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con


def ensure_herbs() -> dict:
    """建立/刷新中药库。源表没变就不重建。"""
    if not HERB_XLSX.exists():
        raise LocalDBFailed(f"源表不存在：{HERB_XLSX}")
    stamp = max(HERB_XLSX.stat().st_mtime, HERB_TSV.stat().st_mtime if HERB_TSV.exists() else 0)
    DB_DIR.mkdir(parents=True, exist_ok=True)
    if DB_PATH.exists():
        try:
            con = _connect()
            row = con.execute("select value from meta where key='source_mtime'").fetchone()
            version = con.execute("select value from meta where key='schema_version'").fetchone()
            con.close()
            if row and version and version["value"] == "2" and abs(float(row["value"]) - stamp) < 1:
                return stats()
        except sqlite3.Error:
            pass  # 表结构不认识，直接重建

    import pandas as pd
    df = pd.read_excel(HERB_XLSX)
    cols = {str(c).strip(): c for c in df.columns}

    def pick(*names):
        for n in names:
            if n in cols:
                return cols[n]
        return None

    c_id = pick("中药ID", "ID", "id")
    c_name = pick("药名", "中药名", "name")
    if c_name is None:
        raise LocalDBFailed("表里找不到「药名」列")

    con = _connect()
    con.executescript("""
        drop table if exists herbs;
        drop table if exists meta;
        create table herbs(
            id integer primary key,
            name text, pinyin text, abbr text, alias text,
            origin text, part text, flavor text, nature text,
            meridian text, category text, function text,
            indication text, toxicity text, source_id text
        );
        create table meta(key text primary key, value text);
    """)
    rows = []
    names = set()
    for _, r in df.iterrows():
        def g(col):
            if col is None:
                return ""
            v = r[col]
            if v is None or (isinstance(v, float) and v != v):
                return ""
            return str(v).strip()

        hid = g(c_id)
        name = g(c_name)
        if not name or name in names:
            continue
        names.add(name)
        rows.append((
            int(float(hid)) if hid.replace(".", "").isdigit() else len(rows) + 1,
            name, g(pick("全拼")), g(pick("拼音缩写")), g(pick("别名")),
            g(pick("来源种类", "来源")), g(pick("药用部位")), g(pick("药味")),
            g(pick("药性")), g(pick("归经")), g(pick("功能类别")), g(pick("功能")),
            g(pick("主治")), g(pick("毒性")), "chinesemed",
        ))
    # HERB v2 supplies a much wider searchable catalog. Its English descriptors are
    # kept as source values when the curated Chinese table has no matching herb.
    if HERB_TSV.exists():
        import csv
        taste = {"sweet": "甘", "bitter": "苦", "acrid": "辛", "pungent": "辛",
                 "sour": "酸", "salty": "咸", "astringent": "涩", "bland": "淡"}
        nature = {"cold": "寒", "cool": "凉", "warm": "温", "hot": "热", "neutral": "平"}
        meridian = {"liver": "肝", "lung": "肺", "spleen": "脾", "stomach": "胃",
                    "kidney": "肾", "heart": "心", "bladder": "膀胱", "large intestine": "大肠",
                    "small intestine": "小肠", "gallbladder": "胆", "pericardium": "心包"}
        with HERB_TSV.open(encoding="utf-8", errors="ignore", newline="") as fh:
            for item in csv.DictReader(fh, delimiter="\t"):
                name = (item.get("Herb_cn_name") or "").strip()
                if not name or name == "NA" or name in names:
                    continue
                props = [x.strip() for x in (item.get("Properties") or "").split(";") if x.strip() and x.strip() != "NA"]
                flavors = [taste[x.lower()] for x in props if x.lower() in taste]
                natures = [nature[x.lower().replace("slightly ", "")] for x in props if x.lower().replace("slightly ", "") in nature]
                mer = [meridian[x.strip().lower()] for x in (item.get("Meridians") or "").split(";") if x.strip().lower() in meridian]
                alias = (item.get("Herb_alias_name") or "").replace(";", "、")
                rows.append((
                    100000 + len(rows), name, (item.get("Herb_pinyin_name") or "").strip(), "",
                    alias if alias != "NA" else "", "HERB v2", (item.get("UsePart") or "").replace("NA", ""),
                    "、".join(dict.fromkeys(flavors)), "、".join(dict.fromkeys(natures)),
                    "归" + "、".join(dict.fromkeys(mer)) + "经" if mer else "",
                    (item.get("Therapeutic_cn_class") or "").replace("NA", ""),
                    (item.get("Function") or "").replace("NA", ""),
                    (item.get("Indication") or "").replace("NA", ""),
                    (item.get("Toxicity") or "").replace("NA", ""), item.get("Herb_id") or "",
                ))
                names.add(name)
    con.executemany("insert or replace into herbs values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    con.execute("insert or replace into meta values ('source_mtime', ?)", (str(stamp),))
    con.execute("insert or replace into meta values ('schema_version', '2')")
    con.execute("insert or replace into meta values ('built_at', ?)", (str(int(time.time())),))
    con.execute("create index if not exists idx_herb_name on herbs(name)")
    con.commit()
    con.close()
    return stats()


def stats() -> dict:
    if not DB_PATH.exists():
        return {"ready": False, "herbs": 0}
    con = _connect()
    try:
        n = con.execute("select count(*) from herbs").fetchone()[0]
        built = con.execute("select value from meta where key='built_at'").fetchone()
    finally:
        con.close()
    return {"ready": n > 0, "herbs": n,
            "built_at": time.strftime("%Y-%m-%d %H:%M", time.localtime(int(built[0])))
            if built else ""}


def facets() -> dict:
    ensure_herbs()
    con = _connect()
    try:
        cats = [{"v": r[0], "n": r[1]} for r in con.execute(
            "select category, count(*) c from herbs where category<>'' "
            "group by category order by c desc")]
        nat = [{"v": r[0], "n": r[1]} for r in con.execute(
            "select nature, count(*) c from herbs where nature<>'' "
            "group by nature order by c desc")]
        rows = con.execute("select meridian from herbs where meridian<>''").fetchall()
    finally:
        con.close()
    cnt: dict[str, int] = {}
    for r in rows:
        for m in re.split(r"[、,，;；\s]+", r[0]):
            m = m.strip()
            m = re.sub(r"^归", "", m)
            m = re.sub(r"经$", "", m)
            if m:
                cnt[m] = cnt.get(m, 0) + 1
    mer = [{"v": k, "n": v} for k, v in sorted(cnt.items(), key=lambda x: -x[1])]
    return {"category": cats, "nature": nat, "meridian": mer}


def search(q: str = "", category: str = "", nature: str = "",
           meridian: str = "", page: int = 1, size: int = 30) -> dict:
    ensure_herbs()
    where, args = [], []
    q = (q or "").strip()
    if q:
        like = f"%{q}%"
        where.append("(name like ? or alias like ? or pinyin like ? or abbr like ?"
                     " or function like ? or indication like ? or meridian like ? or category like ?"
                     " or source_id like ? or origin like ?)")
        args += [like] * 10
    if category:
        where.append("category = ?")
        args.append(category)
    if nature:
        where.append("nature = ?")
        args.append(nature)
    if meridian:
        where.append("meridian like ?")
        args.append(f"%{meridian}%")
    sql_where = (" where " + " and ".join(where)) if where else ""

    page = max(1, int(page))
    size = max(1, min(int(size), 200))
    con = _connect()
    try:
        total = con.execute("select count(*) from herbs" + sql_where, args).fetchone()[0]
        rows = con.execute(
            "select * from herbs" + sql_where + " order by id limit ? offset ?",
            args + [size, (page - 1) * size]).fetchall()
    finally:
        con.close()
    return {"total": total, "page": page, "size": size,
            "rows": [dict(r) for r in rows]}


def detail(hid: int) -> dict:
    ensure_herbs()
    con = _connect()
    try:
        r = con.execute("select * from herbs where id=?", (int(hid),)).fetchone()
    finally:
        con.close()
    if not r:
        raise KeyError(f"没有中药 ID {hid}")
    return dict(r)


def export_csv() -> str:
    ensure_herbs()
    con = _connect()
    try:
        rows = con.execute("select * from herbs order by id").fetchall()
    finally:
        con.close()
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["ID", "药名", "拼音", "拼音缩写", "别名", "来源", "药用部位",
                "药味", "药性", "归经", "功能类别", "功能", "主治", "毒性", "来源ID"])
    for r in rows:
        w.writerow([r[k] for k in ("id", "name", "pinyin", "abbr", "alias", "origin", "part",
                                   "flavor", "nature", "meridian", "category", "function",
                                   "indication", "toxicity", "source_id")])
    return buf.getvalue()


# ------------------------------------------------------------------ 资料档案

def materials() -> dict:
    if not MATERIALS.exists():
        return {"exists": False, "groups": [], "files": 0, "bytes": 0}
    groups: dict[str, list] = {}
    total = 0
    size = 0
    for p in sorted(MATERIALS.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(MATERIALS).as_posix()
        top = rel.split("/")[0] if "/" in rel else ""
        key = top or "根目录"
        st = p.stat()
        total += 1
        size += st.st_size
        groups.setdefault(key, []).append({
            "name": p.name, "rel": rel, "size": st.st_size,
            "ext": p.suffix.lower(),
            "preview": p.suffix.lower() in TEXT_EXT,
        })
    order = sorted(groups, key=lambda k: (k == "根目录", k))
    return {"exists": True, "root": str(MATERIALS), "files": total, "bytes": size,
            "groups": [{"key": k, "files": sorted(groups[k], key=lambda x: x["name"]),
                        "count": len(groups[k])} for k in order]}


def material_path(rel: str) -> Path:
    """把相对路径锁在资料目录内，防路径穿越。"""
    if not MATERIALS.exists():
        raise FileNotFoundError("资料目录不存在")
    fp = (MATERIALS / rel).resolve()
    if not str(fp).startswith(str(MATERIALS.resolve())):
        raise ValueError("路径越界")
    if not fp.exists() or not fp.is_file():
        raise FileNotFoundError(rel)
    return fp


def material_text(rel: str) -> dict:
    fp = material_path(rel)
    raw = fp.read_bytes()[:PREVIEW_LIMIT]
    for enc in ("utf-8", "gbk", "latin-1"):
        try:
            return {"rel": rel, "text": raw.decode(enc), "truncated": fp.stat().st_size > PREVIEW_LIMIT}
        except UnicodeDecodeError:
            continue
    return {"rel": rel, "text": raw.decode("utf-8", "replace"), "truncated": True}


# ------------------------------------------------------------------ R 包与加密库

def rpackages() -> dict:
    if not RZIP.exists():
        return {"exists": False, "packages": []}
    out = []
    with zipfile.ZipFile(RZIP) as z:
        for n in z.namelist():
            if not n.lower().endswith(".zip"):
                continue
            try:
                name = n.encode("cp437").decode("gbk")
            except (UnicodeDecodeError, UnicodeEncodeError):
                name = n
            base = Path(name).name.replace("-master", "").replace(".zip", "")
            key = re.sub(r"\s*\(\d+\)$", "", base)
            out.append({"file": Path(name).name, "size": z.getinfo(n).file_size,
                        "pkg": key, "use": RP_USE.get(key, ""),
                        "inside": n})
    return {"exists": True, "packages": sorted(out, key=lambda x: -x["size"]),
            "zip": str(RZIP), "bytes": RZIP.stat().st_size}


def catalog() -> dict:
    st = stats() if DB_PATH.exists() else {"ready": False, "herbs": 0}
    mat = materials()
    rp = rpackages()
    return {
        "herbs": st,
        "materials": {"exists": mat.get("exists"), "files": mat.get("files", 0),
                      "bytes": mat.get("bytes", 0)},
        "rpackages": {"exists": rp.get("exists"), "count": len(rp.get("packages", []))},
        # TcmHeritage 解密库：只报规模，不在这里查（查询走 /api/heritage/*）
        "heritage": _heritage_stat(),
    }


def _heritage_stat() -> dict:
    """中医传承辅助平台库的规模摘要；模块缺失或数据未就位时如实返回 False。"""
    try:
        from . import heritage

        if not heritage.available().get("ready"):
            return {"ready": False, "note": "页流未生成，见 app.heritage 的 CLI 说明"}
        s = heritage.summary()
        return {
            "ready": True,
            "tables": s["tables"],
            "syndromes": s["base"]["syndromes"],
            "therapies": s["base"]["therapies"],
            "acupoints": s["base"]["acupoints"],
            "western_diseases": s["base"]["western_diseases"],
            "compounds": s["herbal"]["compounds"],
            "herb_with_compounds": s["herbal"]["herb_with_compounds"],
            "entry": "/api/heritage/summary",
        }
    except Exception as exc:  # noqa: BLE001 - 目录读不到不该拖垮整个 catalog
        return {"ready": False, "note": f"无法加载：{exc}"}


def build_all() -> dict:
    """一次把中药库建好（资料与 R 包是文件索引，不需要预处理）。"""
    ensure_herbs()
    return catalog()
