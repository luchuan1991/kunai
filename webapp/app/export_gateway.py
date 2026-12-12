"""受控导出：把方剂 / 靶点 / 病例的**查询结果或选中记录**转成 CSV / XLSX。

## 为什么要有这一层，而不是在每个接口上加 `?format=xlsx`

三个理由，都会在真实使用里咬人：

1. **权限口径会散**。现在 `/api/tools/*` 一个鉴权都没有（`grep Depends` 为 0），
   如果每个接口自己实现导出，就等于每个接口自己判断一次"这个人能不能导这些行"，
   迟早有一个忘写。网关只在一处判，且判的是"资源 + 字段"，与调用哪个查询接口无关。

2. **整库下载必须被结构性挡住**。网关的入参只有三种：
   ``ids``（选中记录的 ID）、``query``（与列表页同一套筛选条件）、``scope=filtered``；
   **没有 "export all" 这个选项**。想导全库只能把筛选条件留空——那仍然走
   ``MAX_ROWS`` 硬顶，且会被记进审计。这不是"提示用户不要导全库"，是请求形态上做不到。

3. **字段映射要一处定义**。方剂有 8 个字段、病例 9 个、靶点 7 个，各自的表头中文名、
   空值占位、多值分隔符都得统一，否则用户拿到的两张表在 Excel 里没法拼。

## 几个刻意的决定

- **服务端重新取数，不用前端回传的行**。前端回传的 JSON 可以被改成任意内容，
  那等于绕开一切权限。这里只接受 ID 或筛选条件。
- **禁用的字段直接不出现在响应里**，而不是导出成空列。空列会让用户以为"这个字段没数据"，
  而实际上是"你没权限看"——两者后果完全不同（前者误导分析，后者只是遗憾）。
- **空值统一为空字符串**，不写 ``NaN`` / ``None`` / ``null``。CSV 里 ``NaN`` 会被 pandas
  读成浮点 NaN，把整列变成 object；XLSX 里写字符串 ``"None"`` 更糟，会被当成真实取值统计。
- **XLSX 用 openpyxl 而不是 xlsxwriter**：项目环境里已有 openpyxl（pandas 依赖），
  多引一个包不值得。而且 openpyxl 对"写入后再读"更宽容，便于测试校验。

## 多表数据的组织

- 单资源导出 → **一个 sheet**（CSV 就是一张表）；
- 多资源一起导（``resources=["formula","case"]``）→ XLSX 每资源一个 sheet，
  外加一个 ``说明`` sheet 写清导出时间、筛选条件、字段口径、行数。
  CSV 不支持多表，此时**拒绝并说明**，不静默只导第一张——那会让用户以为都导了。
"""

from __future__ import annotations

import csv
import io
import json
import re
import time
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import quote

from . import accounts

# ---------------------------------------------------------------------------
# 资源与字段定义（唯一事实源）
# ---------------------------------------------------------------------------
#: 每个资源声明：取数函数、字段映射、可见性、行数上限。
#: ``fields`` 里 (key, 中文表头, 类型)；类型只影响 XLSX 的单元格类型与数字格式。
#: ``requires`` 声明该资源需要的权限等级：public / login / admin。
RESOURCES: dict[str, dict] = {
    "formula": {
        "label": "方剂",
        "requires": "login",
        "max_rows": 5000,
        "fields": [
            ("name", "方名", "text"),
            ("herbs", "组成药物", "multi"),
            ("syndrome", "证候", "multi"),
            ("indication", "主治/功效", "multi"),
            ("source", "出处", "text"),
            ("category", "类别", "text"),
            ("form", "剂型", "text"),
            ("lib", "库别", "text"),
        ],
    },
    "case": {
        "label": "医案",
        "requires": "login",
        "max_rows": 5000,
        "fields": [
            ("id", "医案编号", "int"),
            ("title", "标题", "text"),
            ("disease", "疾病", "text"),
            ("syndrome", "证候", "multi"),
            ("therapy", "治法", "text"),
            ("formula", "方剂", "text"),
            ("herbs", "药物", "multi"),
            ("n_herbs", "药味数", "int"),
            ("text", "原文", "text"),
        ],
    },
    "target": {
        "label": "靶点",
        "requires": "login",
        "max_rows": 3000,
        # 字段名对齐 disease_target.disease_targets() 的真实输出：
        # gene / target_name / target_id / score / hits（命中疾病）。
        # 一开始按 symbol/name/evidence 猜，实测全是空列——猜字段名在导出功能里是致命的。
        "fields": [
            ("gene", "基因符号", "text"),
            ("target_name", "靶点全名", "text"),
            ("target_id", "Ensembl ID", "text"),
            ("disease", "查询疾病", "text"),
            ("score", "关联评分", "float"),
            ("hits", "命中疾病", "multi"),
            ("datasource", "数据源", "text"),
        ],
    },
}

#: 绝对不允许出现在任何导出里的字段（哪怕调用方显式要）。
#: 这些是"结构性泄密"字段：一旦导出，等于把内部实现或他人隐私交出去。
NEVER_EXPORT = {
    "text_hash", "user_id", "phone", "phone_hash", "email", "openid",
    "password_hash", "salt", "token", "api_key", "secret", "internal_path",
}

MAX_TOTAL_ROWS = 20000          # 单次导出全部资源合计上限
MAX_CELL_CHARS = 32000          # 单元格长度上限（Excel 上限 32767，留余量）
MULTI_SEP = "；"                 # 多值字段分隔符：中文分号，Excel 里不会自动拆列


#: 导出审计表。建在**账号库**（要 join users 显示"谁导的"），
#: 不是 agent 库。SQLite 不能跨库 join，建错位置查询期就炸（订单表踩过一次）。
SCHEMA = """
CREATE TABLE IF NOT EXISTS export_log (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL DEFAULT 0,
    action     TEXT NOT NULL,              -- export | denied
    code       TEXT NOT NULL DEFAULT '',   -- 被拒时的原因码
    resources  TEXT NOT NULL DEFAULT '',   -- 逗号分隔
    fmt        TEXT NOT NULL DEFAULT '',
    rows       INTEGER NOT NULL DEFAULT 0,
    ids        INTEGER NOT NULL DEFAULT 0, -- 选中条数
    query      TEXT NOT NULL DEFAULT '{}',
    created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_export_user ON export_log(user_id, created_at);
"""


def init_db() -> None:
    accounts.init_db()
    with accounts._conn() as conn:  # noqa: SLF001
        conn.executescript(SCHEMA)
        conn.commit()


def log_export(user: dict | None, action: str, *, code: str = "",
               resources: list[str] | None = None, fmt: str = "", rows: int = 0,
               ids: int = 0, query: dict | None = None) -> None:
    """写一条导出审计。**失败绝不影响导出本身**——审计是旁路，不是业务。"""
    try:
        with accounts._conn() as conn:  # noqa: SLF001
            conn.execute(
                "INSERT INTO export_log(user_id,action,code,resources,fmt,rows,ids,"
                "query,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
                (int((user or {}).get("id") or 0), action, code,
                 ",".join(resources or []), fmt, int(rows), int(ids),
                 json.dumps({k: v for k, v in (query or {}).items() if v},
                            ensure_ascii=False)[:2000], time.time()))
            conn.commit()
    except Exception:  # noqa: BLE001 —— 审计写不进去也不能让用户拿不到文件
        pass


def recent_logs(user: dict | None, limit: int = 20) -> list[dict]:
    """管理员看最近导出记录；普通用户只看自己的。"""
    admin = (user or {}).get("role") == "admin"
    with accounts._conn() as conn:  # noqa: SLF001
        if admin:
            rows = conn.execute(
                "SELECT e.*, u.nickname FROM export_log e LEFT JOIN users u"
                " ON u.id=e.user_id ORDER BY e.created_at DESC LIMIT ?",
                (max(1, min(int(limit), 200)),)).fetchall()
        else:
            rows = conn.execute(
                "SELECT e.*, u.nickname FROM export_log e LEFT JOIN users u"
                " ON u.id=e.user_id WHERE e.user_id=? ORDER BY e.created_at DESC LIMIT ?",
                (int((user or {}).get("id") or 0), max(1, min(int(limit), 200)))).fetchall()
    return [dict(r) for r in rows]


class ExportError(ValueError):
    """导出被拒。``code`` 给前端区分处理，``advice`` 给人话建议。"""

    def __init__(self, message: str, code: str = "bad_request", advice: str = ""):
        super().__init__(message)
        self.code = code
        self.advice = advice


#: 中医数据里的非药名噪声。脉案文本被自动切分时，这些词会被当成"药"。
#: 实测一条医案的药物列里出现「付水煎服」「日一剂」「早晚分服」，
#: 药味数被算成 62 —— 导出的表如果带着这些，用户用它做配伍统计会全错。
HERB_NOISE = re.compile(
    r"(水煎服|付水煎服|水冲服|日一剂|日一付|每日一剂|早晚分服|分服|温服|调服|"
    r"冲服|研末|另煎|先煎|后下|包煎|嘱|忌|辛辣|油腻|生冷|调情志|避风寒|"
    r"^(一|二|三|四|五|六|七|八|九|十)诊$|^处方$|^加减$|^按$)")

#: 分隔符归一化：源数据里 `;`、`,`、`、`、`；` 混用，导出必须统一，
#: 否则用户在 Excel 里做"拆分成列"时要么拆不开要么把药名拆断。
_SEP_RE = re.compile(r"\s*[;；,，、]\s*")


def split_multi(value: Any) -> list[str]:
    """把多值字段拆成干净的列表（去空、去噪声、去重但保序）。"""
    if value is None:
        return []
    if isinstance(value, (list, tuple, set)):
        raw = [str(x) for x in value]
    else:
        raw = _SEP_RE.split(str(value))
    out, seen = [], set()
    for x in raw:
        t = x.strip().strip("。.，,；;")
        if not t or len(t) > 24:
            continue
        if HERB_NOISE.search(t):
            continue
        if t in seen:
            continue
        seen.add(t)
        out.append(t)
    return out


def clean_herbs(value: Any) -> str:
    """药物列：拆分 → 去噪声 → 用统一分隔符拼回。"""
    return MULTI_SEP.join(split_multi(value))


def _clean_cell(value: Any, kind: str) -> Any:
    """统一空值与类型。返回适合写入 CSV/XLSX 的标量。

    空值处理是这里最容易出错的点：``None``、``""``、``"nan"``、``NaN`` 在
    CSV → pandas 的往返里行为各不相同，所以**统一收敛成空字符串**，由下游
    ``pd.read_csv(na_values=[""])`` 自行决定怎么处理。
    """
    if value is None:
        return ""
    if isinstance(value, float) and value != value:      # NaN
        return "" if kind != "float" else ""
    if kind == "multi":
        return MULTI_SEP.join(split_multi(value))[:MAX_CELL_CHARS]
    if isinstance(value, (list, tuple, set)):
        return MULTI_SEP.join(split_multi(value))[:MAX_CELL_CHARS]
    if kind == "int":
        try:
            return int(value)
        except (TypeError, ValueError):
            return ""
    if kind == "float":
        try:
            f = float(value)
        except (TypeError, ValueError):
            return ""
        # 评分保留 4 位：Open Targets 的 score 量级在 1e-3 ~ 1，给多了没意义
        return round(f, 4)
    text = str(value).strip()
    if text.lower() in ("none", "null", "nan", "nat"):
        return ""
    return text[:MAX_CELL_CHARS]


def fill_report(rows: list[dict], fields: list[tuple[str, str, str]]) -> dict[str, float]:
    """每列的非空率。用来在说明页写清"这一列本来就有多少空"。

    为什么必须有：医案库 50,978 条里证候只有 14% 有值、方剂 0.4%。
    用户导出 5000 行看到大片空白，第一反应是"导出坏了"。
    把非空率写在说明页，"这一列源数据本来就只填了 14%" 就一目了然，
    否则会变成一次无谓的报障。
    """
    if not rows:
        return {}
    out = {}
    for key, label, kind in fields:
        n = sum(1 for r in rows if _clean_cell(r.get(key), kind) != "")
        out[label] = round(n * 100.0 / len(rows), 1)
    return out


def _pick(row: dict, fields: list[tuple[str, str, str]]) -> list[Any]:
    return [_clean_cell(row.get(k), kind) for k, _label, kind in fields]


# ---------------------------------------------------------------------------
# 取数：每个资源自己实现，网关只调它
# ---------------------------------------------------------------------------
def _fetch_formula(ids: list[str], query: dict) -> tuple[list[dict], str]:
    """方剂取数。``ids`` 优先（选中导出）；否则按 ``query`` 复算列表页的筛选。"""
    from . import formula_db

    want = formula_db.MAX_ROWS if hasattr(formula_db, "MAX_ROWS") else None  # noqa: F841
    q = str(query.get("q") or "")
    herb = str(query.get("herb") or "")
    syndrome = str(query.get("syndrome") or "")
    source = str(query.get("source") or "")
    category = str(query.get("category") or "")
    form = str(query.get("form") or "")
    lib = str(query.get("lib") or "")

    if ids:
        # 选中导出：逐个按方名精确取。方剂没有稳定数字主键（HERB 名与本地 id 混编），
        # 所以用 name 作为对外 ID；重名由调用方在列表里就已区分（同名不同出处）。
        rows: list[dict] = []
        for name in ids:
            res = formula_db.search(q=name, size=100)
            for r in res.get("rows", []):
                if r.get("name") == name:
                    rows.append(r)
                    break
        return rows, f"选中 {len(ids)} 首方剂", len(rows)

    res = formula_db.search(q, herb, syndrome, source, category, form, lib,
                            page=1, size=100)
    total = int(res.get("total") or 0)
    need = min(total, RESOURCES["formula"]["max_rows"])
    rows = list(res.get("rows") or [])
    # 单页上限 100，需要翻页把筛选结果取全（仍受 max_rows 约束）
    page = 2
    while len(rows) < need:
        chunk = formula_db.search(q, herb, syndrome, source, category, form, lib,
                                  page=page, size=100).get("rows") or []
        if not chunk:
            break
        rows.extend(chunk)
        page += 1
    desc = "筛选：" + "，".join(
        f"{k}={v}" for k, v in query.items() if v) if any(query.values()) else "无筛选（受上限约束）"
    return rows[:need], desc, total


def _fetch_case(ids: list[str], query: dict) -> tuple[list[dict], str]:
    """医案取数。``ids`` 是数据库主键，天然可靠。"""
    from . import local_case

    if ids:
        rows = []
        for raw in ids:
            try:
                cid = int(str(raw).strip())
            except ValueError:
                continue
            try:
                rows.append(local_case.case_detail(cid))
            except ValueError:
                continue        # 单条不存在就跳过，不让整批失败
        return rows, f"选中 {len(rows)} 条医案", len(rows)

    # search_cases 把 size 硬夹在 100（列表页够用，导出不够）。
    # 无筛选时 5 万条医案只导 100 行，用户会以为"导完了"——这是实测踩到的，
    # 所以这里自己翻页取全，直到凑满 max_rows 或没有更多。
    cap = RESOURCES["case"]["max_rows"]
    kw = dict(q=str(query.get("q") or ""), syndrome=str(query.get("syndrome") or ""),
              disease=str(query.get("disease") or ""), herb=str(query.get("herb") or ""),
              min_herbs=int(query.get("min_herbs") or 0))
    rows: list[dict] = []
    page = 1
    while len(rows) < cap:
        res = local_case.search_cases(page=page, size=100, **kw)
        chunk = list(res.get("rows") or [])
        if not chunk:
            break
        rows.extend(chunk)
        if page * 100 >= int(res.get("total") or 0):
            break
        page += 1
    hit_total = int(res.get("total") or len(rows)) if rows else 0
    rows = rows[:cap]
    # 列表接口给的是截断文本（260 字），导出拿全文才有分析价值
    full = []
    for r in rows:
        try:
            full.append(local_case.case_detail(int(r["id"])))
        except (ValueError, KeyError):
            full.append(r)
    desc = "筛选：" + "，".join(
        f"{k}={v}" for k, v in query.items() if v) if any(query.values()) else "无筛选（受上限约束）"
    # 返回真实命中数：截断必须让用户知道命中了多少，否则 5000 行看着像"全部"。
    return full[:cap], desc, hit_total


def _fetch_target(ids: list[str], query: dict) -> tuple[list[dict], str]:
    """靶点取数。靶点是**网络查询结果**，不是本地库——只能导已经查到的。

    这条限制必须在说明页写出来：用户点"导出全部靶点"在语义上就不成立，
    因为靶点集合取决于查了哪些疾病。这里明确拒绝，不返回空表糊弄。
    """
    from . import disease_target

    disease = str(query.get("disease") or "").strip()
    symbols = {str(x).strip().upper() for x in (ids or []) if str(x).strip()}
    if not symbols:
        symbols = {x.strip().upper() for x in
                   str(query.get("symbols") or "").split(",") if x.strip()}

    if not disease:
        raise ExportError(
            "靶点是疾病查询的结果，必须指定 disease（或先选中具体靶点）",
            code="need_scope",
            advice="在「疾病-靶点」面板先查一个疾病再导出；不支持「导出全部靶点」。")

    res = disease_target.disease_targets([disease], limit=RESOURCES["target"]["max_rows"])
    rows = list(res.get("rows") or [])
    if symbols:
        rows = [r for r in rows if str(r.get("gene") or "").upper() in symbols]

    # 补两个不在原始行里的字段：查询疾病与数据源。
    # 导出表要能独立说明"这是查哪个病得到的"，否则几个月后没人知道来源。
    resolved = res.get("resolved") or []
    cn_disease = (resolved[0] if resolved else {}).get("input") or disease
    en_disease = (resolved[0] if resolved else {}).get("name") or ""
    for r in rows:
        r["disease"] = f"{cn_disease}（{en_disease}）" if en_disease else cn_disease
        r["datasource"] = "Open Targets"
    scope = f"疾病={cn_disease}，命中 {len(rows)} 个靶点"
    if res.get("n_tables"):
        scope += f"（该疾病共 {res['n_tables']} 条关联记录）"
    return rows, scope, len(rows)


FETCHERS = {"formula": _fetch_formula, "case": _fetch_case, "target": _fetch_target}


# ---------------------------------------------------------------------------
# 字段可见性：谁能看哪些列
# ---------------------------------------------------------------------------
def allowed_fields(resource: str, user: dict | None) -> list[tuple[str, str, str]]:
    """该用户可见的字段。管理员与普通用户目前一致，但接口留着。

    刻意让这个函数存在而不是直接返回全部：将来若"某字段仅团队版可见"
    （比如方剂的内部编号、医案的原始出处），只改这里，导出侧不用动。
    """
    spec = RESOURCES.get(resource)
    if not spec:
        raise ExportError(f"未知资源 {resource}", code="unknown_resource")
    role = (user or {}).get("role") or "user"
    out = []
    for key, label, kind in spec["fields"]:
        if key in NEVER_EXPORT:
            continue
        if role != "admin" and key in spec.get("admin_only", set()):
            continue
        out.append((key, label, kind))
    if not out:
        raise ExportError(
            f"你没有导出「{spec['label']}」任何字段的权限",
            code="forbidden_fields", advice="请联系管理员开通对应权限。")
    return out


def check_access(resource: str, user: dict | None) -> None:
    spec = RESOURCES.get(resource)
    if not spec:
        raise ExportError(f"未知资源 {resource}", code="unknown_resource")
    need = spec["requires"]
    if need == "login" and not (user or {}).get("id"):
        raise ExportError("导出需要登录", code="login_required",
                          advice="登录后再导出；未登录状态下只支持浏览。")
    if need == "admin" and (user or {}).get("role") != "admin":
        raise ExportError("该资源仅管理员可导出", code="forbidden")


# ---------------------------------------------------------------------------
# 序列化
# ---------------------------------------------------------------------------
def to_csv(rows: list[dict], fields: list[tuple[str, str, str]]) -> bytes:
    """CSV（UTF-8 BOM）。Excel 双击直接打开不乱码。

    用 ``csv.writer`` 而不是手拼字符串：手拼在遇到引号、换行、逗号时必炸，
    而医案的原文里这三种都有。
    """
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow([label for _k, label, _t in fields])
    for r in rows:
        w.writerow(_pick(r, fields))
    return ("\ufeff" + buf.getvalue()).encode("utf-8")


def to_xlsx(sheets: list[dict], meta: dict) -> bytes:
    """XLSX（多 sheet）。``sheets`` 每项 {name, rows, fields}。"""
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font, PatternFill
    except ImportError as exc:                      # pragma: no cover
        raise ExportError(
            "导出 XLSX 需要 openpyxl，当前环境未安装",
            code="missing_dep",
            advice="pip install openpyxl；或改用 CSV 格式导出。") from exc

    wb = Workbook()
    wb.remove(wb.active)
    head_font = Font(bold=True, color="FFFFFF")
    head_fill = PatternFill("solid", fgColor="2F5597")
    for sh in sheets:
        ws = wb.create_sheet(sh["name"][:31])       # Excel sheet 名上限 31 字
        fields = sh["fields"]
        ws.append([label for _k, label, _t in fields])
        for c in ws[1]:
            c.font = head_font
            c.fill = head_fill
            c.alignment = Alignment(vertical="center")
        for r in sh["rows"]:
            ws.append(_pick(r, fields))
        # 列宽：按中文表头与内容前 200 行估，避免全是 ###
        for i, (_k, label, _t) in enumerate(fields, start=1):
            width = max(8, min(46, len(label) * 2 + 4))
            for r in sh["rows"][:200]:
                v = _pick(r, [(_k, label, _t)])[0]
                if isinstance(v, str):
                    width = max(width, min(46, len(v) * 1.5 + 2))
            ws.column_dimensions[ws.cell(row=1, column=i).column_letter].width = width
        ws.freeze_panes = "A2"

    # 说明页放最前：用户打开文件第一眼就该知道这是哪次查询的结果
    ws = wb.create_sheet("说明", 0)
    for line in _meta_lines(meta):
        ws.append(line)
    ws.column_dimensions["A"].width = 16
    ws.column_dimensions["B"].width = 90
    for row in ws.iter_rows(min_row=1, max_col=2):
        if row[0].value in ("字段口径", "导出说明"):
            row[0].font = Font(bold=True)

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def _meta_lines(meta: dict) -> list[list[str]]:
    lines: list[list[str]] = []
    lines.append(["导出说明", ""])
    lines.append(["生成时间", meta.get("created_at", "")])
    lines.append(["导出人", meta.get("who", "")])
    for sh in meta.get("sheets", []):
        n_rows = len(sh["rows"]) if isinstance(sh["rows"], list) else sh["rows"]
        lines.append([f"表：{sh['label']}", f"{n_rows} 行 · {sh['desc']}"])
        fill = sh.get("fill") or {}
        if fill:
            low = {k: v for k, v in fill.items() if v < 60}
            lines.append(["列非空率", "；".join(f"{k} {v}%" for k, v in fill.items())])
            if low:
                lines.append(["注意",
                              "以下列源数据本身有空缺（不是导出丢失）："
                              + "；".join(f"{k} 仅 {v}% 有值" for k, v in low.items())])
    lines.append(["", ""])
    lines.append(["字段口径", ""])
    lines.append(["空值", "统一为空单元格（不写 NaN / None），避免统计时被当成真实取值"])
    lines.append(["多值字段", f"用「{MULTI_SEP}」分隔（组成药物、证据来源）"])
    lines.append(["行数上限", f"单资源 ≤ {', '.join(str(v['max_rows']) for v in RESOURCES.values())}，"
                            f"合计 ≤ {MAX_TOTAL_ROWS}"])
    if meta.get("notes"):
        lines.append(["", ""])
        lines.append(["注意事项", ""])
        for n in meta["notes"]:
            lines.append(["", n])
    return lines


def content_disposition(filename_cn: str) -> str:
    """中文文件名按 RFC 5987 编码；同时给 ASCII 回退，老客户端不至于存成乱码。

    直接用中文写 filename 会让 HTTP 头编成 latin-1 时报 UnicodeEncodeError，
    这是导出功能上线后最先炸的地方。
    """
    stem = re.sub(r'[\\/:*?"<>|\r\n]+', "_", filename_cn).strip() or "export"
    ext = Path(stem).suffix
    ascii_name = "kunai_export" + ext
    return (f'attachment; filename="{ascii_name}"; '
            f"filename*=UTF-8''{quote(stem)}")


# ---------------------------------------------------------------------------
# 统一入口
# ---------------------------------------------------------------------------
def build(resources: Iterable[str], fmt: str, ids: list[str] | None,
          query: dict | None, user: dict | None) -> tuple[bytes, str, dict]:
    """取数 → 裁剪 → 序列化。返回 (bytes, content_type, 摘要)。"""
    fmt = (fmt or "csv").lower()
    if fmt not in ("csv", "xlsx"):
        raise ExportError(f"不支持的格式 {fmt}（只支持 csv / xlsx）", code="bad_format")

    names = [r for r in dict.fromkeys(resources or []) if r]
    if not names:
        raise ExportError("未指定要导出的资源", code="no_resource")
    for n in names:
        check_access(n, user)
    if fmt == "csv" and len(names) > 1:
        raise ExportError(
            "CSV 只能装一张表，多资源导出请用 XLSX",
            code="multi_requires_xlsx",
            advice=f"把格式换成 xlsx，会得到 {len(names)} 张表 + 一张说明页。")

    # scope 只允许 filtered（默认）：导出范围永远是"当前筛选结果"。
    # 传 all/empty 之类必须明确拒绝，而不是静默按 filtered 处理——
    # 静默忽略会让用户拿着 100 行以为导了全库（实测发生过）。
    scope = str((query or {}).get("scope") or "filtered").strip()
    if scope not in ("filtered", ""):
        raise ExportError(
            f"不支持的导出范围 scope={scope}：只支持「当前筛选结果」",
            code="scope_not_supported",
            advice="去掉筛选条件就是该资源的上限行数（不是整库）；"
                   "kunai 不提供整库下载。")

    ids = [str(i).strip() for i in (ids or []) if str(i).strip()]
    query = dict(query or {})
    # 去掉 query 里的控制参数，避免"选中导出"被 query 覆盖
    for k in ("format", "ids", "resources", "scope"):
        query.pop(k, None)

    sheets, notes, total = [], [], 0
    for n in names:
        spec = RESOURCES[n]
        rows, desc, hit = FETCHERS[n](ids, query)
        fields = allowed_fields(n, user)
        if not rows:
            notes.append(f"「{spec['label']}」没有匹配记录，已生成只有表头的表。")
        # 截断提示必须用**真实命中数**判断：取数函数已经按上限截过，
        # 拿 len(rows) 去比 max_rows 永远不成立（实测 9348 命中的导出成 5000 却无提示）。
        if hit > len(rows) or hit > spec["max_rows"]:
            notes.append(f"「{spec['label']}」实际命中 {hit} 行，超出单资源上限 "
                         f"{spec['max_rows']}，**已截断为 {len(rows)} 行**。"
                         f"要导全请缩小筛选范围后分段导出。")
        rows = rows[:spec["max_rows"]]
        total += len(rows)
        if total > MAX_TOTAL_ROWS:
            raise ExportError(
                f"本次导出合计超过 {MAX_TOTAL_ROWS} 行",
                code="too_many_rows",
                advice="缩小筛选条件，或分资源、分批次导出。")
        if not spec.get("_quiet_desc"):
            notes.append(f"「{spec['label']}」{desc} · {len(rows)} 行")
        sheets.append({"name": spec["label"], "label": spec["label"],
                       "rows": rows, "fields": fields, "desc": desc,
                       "fill": fill_report(rows, fields)})

    stamp = time.strftime("%Y%m%d_%H%M%S")
    meta = {"created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "who": (user or {}).get("nickname") or (user or {}).get("phone_tail") or "未登录",
            "sheets": sheets, "notes": notes}
    summary = {"rows": {s["label"]: len(s["rows"]) for s in sheets},
               "total": total, "fields": {s["label"]: [f[1] for f in s["fields"]] for s in sheets},
               "fill": {s["label"]: s.get("fill") or {} for s in sheets},
               "notes": notes}

    if fmt == "csv":
        sheet = sheets[0]
        return to_csv(sheet["rows"], sheet["fields"]), "text/csv; charset=utf-8", summary

    title = "+".join(s["label"] for s in sheets) + "_" + stamp + ".xlsx"
    return to_xlsx(sheets, meta), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", {
        **summary, "filename": title}


def preview(resources: Iterable[str], ids: list[str] | None, query: dict | None,
            user: dict | None, limit: int = 5) -> dict:
    """导出前的预览：给用户看"将要导出多少行、哪些列、什么表头"。

    这个接口不是锦上添花——没有它，用户只能点导出再打开文件确认对不对，
    而他真正想知道的是"会不会导出一万行"和"药味那列到底叫什么"。
    """
    names = [r for r in dict.fromkeys(resources or []) if r]
    out = []
    ids = [str(i).strip() for i in (ids or []) if str(i).strip()]
    for n in names:
        check_access(n, user)
        spec = RESOURCES[n]
        rows, desc, hit = FETCHERS[n](ids, dict(query or {}))
        fields = allowed_fields(n, user)
        out.append({
            "resource": n, "label": spec["label"], "desc": desc,
            "count": len(rows),
            "hit_total": hit,
            "truncated": hit > len(rows),
            "count_after_cap": min(len(rows), spec["max_rows"]),
            "max_rows": spec["max_rows"],
            "headers": [label for _k, label, _t in fields],
            "fill": fill_report(rows, fields),
            "sample": [dict(zip([label for _k, label, _t in fields], _pick(r, fields)))
                       for r in rows[:max(1, min(limit, 20))]],
        })
    return {"ok": True, "resources": out,
            "limits": {"max_total": MAX_TOTAL_ROWS,
                       "per_resource": {k: v["max_rows"] for k, v in RESOURCES.items()}},
            "null_rule": "空值统一为空单元格",
            "multi_sep": MULTI_SEP}
