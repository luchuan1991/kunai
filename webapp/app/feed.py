"""研究画像、关键词、论文库、推送与复现任务的落盘层。

四条数据纪律
------------
1. **关键词恰好 5 个**，且**去重后**恰好 5 个。用户写"影像组学、radiomics"
   算两个还是算一个？算法上判为"语义相近"，但**不能悄悄替他删**——
   前端提示"这两个看起来是同一件事，建议只留一个"，由用户决定。
   后端只做字面去重（大小写、空格、全半角），语义合并交给人。
2. **论文按 DOI/PMID 去重**，没有 DOI 时用"规范化标题 + 年份"做后备键。
   同一篇论文被推两次是最容易被投诉的体验问题。
3. **推送记录（push_items）与论文（papers）分离**：一篇论文可以推给很多人，
   同一个用户也可以多次看到它（不同来源），但同一用户同一天不重复推。
4. **复现任务必须有失败反馈**：`repro_jobs.err_code` 是枚举，前端据此显示
   "可以重试"还是"需要换链接"，而不是一句"失败"。
"""

from __future__ import annotations

import hashlib
import json
import re
import time
from typing import Any

from . import accounts

#: 关键词数量：产品硬要求恰好 5 个
KEYWORD_COUNT = 5
#: 单个关键词长度上限（防止有人塞一整段话当关键词）
KEYWORD_MAX_LEN = 24


SCHEMA = """
-- 研究画像（与 users 一对一）
CREATE TABLE IF NOT EXISTS profiles (
    user_id       INTEGER PRIMARY KEY,
    keywords      TEXT NOT NULL DEFAULT '[]',   -- JSON 数组，恰好 5 个
    keywords_norm TEXT NOT NULL DEFAULT '[]',   -- 规范化后的数组，用于去重与匹配
    goals         TEXT NOT NULL DEFAULT '',     -- 一句话研究目标（可选）
    updated_at    REAL NOT NULL
);
-- 推送开关（与 users 一对一）
CREATE TABLE IF NOT EXISTS push_settings (
    user_id     INTEGER PRIMARY KEY,
    enabled     INTEGER NOT NULL DEFAULT 1,     -- 总开关
    channels    TEXT NOT NULL DEFAULT '["inbox"]',  -- inbox | wechat | email
    quiet_from  INTEGER NOT NULL DEFAULT 22,    -- 免打扰起（0-23，本地时）
    quiet_to    INTEGER NOT NULL DEFAULT 8,
    daily_cap   INTEGER NOT NULL DEFAULT 5,
    updated_at  REAL NOT NULL
);
-- 论文库（全局，按 doi/pmid/标题+年 去重）
CREATE TABLE IF NOT EXISTS papers (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    dedupe_key  TEXT NOT NULL UNIQUE,            -- doi:xxx / pmid:xxx / t:hash
    doi         TEXT NOT NULL DEFAULT '',
    pmid        TEXT NOT NULL DEFAULT '',
    title       TEXT NOT NULL,
    title_norm  TEXT NOT NULL DEFAULT '',
    authors     TEXT NOT NULL DEFAULT '',
    journal     TEXT NOT NULL DEFAULT '',
    year        TEXT NOT NULL DEFAULT '',
    abstract    TEXT NOT NULL DEFAULT '',
    url         TEXT NOT NULL DEFAULT '',
    source      TEXT NOT NULL DEFAULT '',        -- pubmed | arxiv | crossref
    tags        TEXT NOT NULL DEFAULT '[]',      -- 归一化标签
    fetched_at  REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_papers_year ON papers(year);
-- 推送记录：谁在什么时候因为哪个关键词收到了哪篇
CREATE TABLE IF NOT EXISTS push_items (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL,
    paper_id    INTEGER NOT NULL,
    reason_tag  TEXT NOT NULL DEFAULT '',        -- 命中的关键词/标签
    channel     TEXT NOT NULL DEFAULT 'inbox',
    day         TEXT NOT NULL,                   -- YYYY-MM-DD（北京时间）
    status      TEXT NOT NULL DEFAULT 'unread',  -- unread | read | clicked | dismissed
    created_at  REAL NOT NULL,
    UNIQUE (user_id, paper_id, day)              -- 同一用户同一天同一篇只推一次
);
CREATE INDEX IF NOT EXISTS idx_push_user ON push_items(user_id, day);
-- 复现任务（对 papers 的一键复现）
CREATE TABLE IF NOT EXISTS repro_jobs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL,
    paper_id    INTEGER NOT NULL DEFAULT 0,
    url         TEXT NOT NULL,
    task_id     TEXT NOT NULL DEFAULT '',        -- 关联 agent 任务
    status      TEXT NOT NULL DEFAULT 'queued',  -- queued|running|done|failed
    conclusion  TEXT NOT NULL DEFAULT '',        -- reproduced|rebuilt|blocked
    err_code    TEXT NOT NULL DEFAULT '',        -- 见 ERROR_CODES
    err_msg     TEXT NOT NULL DEFAULT '',
    retryable   INTEGER NOT NULL DEFAULT 0,
    created_at  REAL NOT NULL,
    updated_at  REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_repro_user ON repro_jobs(user_id, created_at DESC);
"""

#: 复现失败的分类。前端据此决定"重试"还是"换个链接"，
#: 这比一句"失败"有用得多——用户最想知道的是"我该怎么办"。
ERROR_CODES = {
    "link_unreachable": ("链接无法访问", False, "请检查链接或改用 PDF 上传"),
    "paywall": ("需要登录或付费", False, "请上传论文 PDF"),
    "not_paper": ("不是论文内容", False, "请提供论文链接或 PDF"),
    "no_text_layer": ("PDF 无文字层（扫描件）", False, "请先 OCR 后再上传"),
    "parse_failed": ("解析失败", True, "可重试；若持续失败请改传 PDF"),
    "insufficient_info": ("信息不足，无法复现", False, "请补充全文 PDF"),
    "abstract_only": ("仅获取到摘要（无免费全文）", False,
                      "已按摘要给出方法学要点与可执行清单；上传论文 PDF 或提供 PMC 免费全文链接可做全文级复现"),
    "sandbox_error": ("执行环境异常", True, "可重试"),
    "quota_exceeded": ("算力不足", True, "签到或订阅后重试"),
    "internal": ("内部错误", True, "可重试，若持续失败请联系管理员"),
}


def init_db() -> None:
    accounts.init_db()
    with accounts._conn() as conn:  # noqa: SLF001
        conn.executescript(SCHEMA)
        conn.commit()


# ---------------------------------------------------------------------------
# 关键词：去重与校验
# ---------------------------------------------------------------------------
_PUNCT = re.compile(r"[，,、;；/|]+")


def normalize_kw(kw: str) -> str:
    """规范化：全半角、空白、大小写。

    只做字面层。**不做同义词合并**（radiomics / 影像组学）——那需要词典，
    而错合并比不合并更糟：用户会发现自己填的词"不见了"。
    """
    s = (kw or "").strip().lower()
    s = s.replace("　", " ")
    s = re.sub(r"\s+", " ", s)
    s = s.replace("，", ",").replace("；", ";")
    return s.strip(" ,;、")


def split_keywords(raw: Any) -> list[str]:
    """支持"一个字符串里用逗号分隔"或"已经是数组"两种输入。"""
    if isinstance(raw, str):
        parts = [p for p in _PUNCT.split(raw) if p.strip()]
    elif isinstance(raw, (list, tuple)):
        parts = [str(p) for p in raw]
    else:
        parts = []
    return [p.strip() for p in parts if p.strip()]


def validate_keywords(raw: Any) -> tuple[list[str], list[str]]:
    """返回 (清洗后的关键词, 提示信息)。**去重但不静默丢弃**。

    - 去掉纯空白、超长截断；
    - 字面重复（规范化后相同）合并，并给出提示；
    - 去重后必须恰好 5 个，否则抛错。
    """
    items = split_keywords(raw)
    notes: list[str] = []
    seen: dict[str, str] = {}
    out: list[str] = []
    for it in items:
        if len(it) > KEYWORD_MAX_LEN:
            notes.append(f"「{it[:10]}…」过长已截断")
            it = it[:KEYWORD_MAX_LEN]
        key = normalize_kw(it)
        if not key:
            continue
        if key in seen:
            notes.append(f"「{it}」与「{seen[key]}」重复，已合并")
            continue
        seen[key] = it
        out.append(it)
    if len(out) != KEYWORD_COUNT:
        # 报错必须说清"少了/多了几个、为什么"，否则用户只会重复提交同一个列表
        detail = ""
        if notes:
            detail = "；" + "；".join(notes)
        if len(out) < KEYWORD_COUNT:
            need = KEYWORD_COUNT - len(out)
            raise ValueError(
                f"研究领域关键词必须恰好 {KEYWORD_COUNT} 个：去重后只有 {len(out)} 个，"
                f"还差 {need} 个{detail}")
        raise ValueError(
            f"研究领域关键词必须恰好 {KEYWORD_COUNT} 个：去重后有 {len(out)} 个，"
            f"多了 {len(out) - KEYWORD_COUNT} 个，请删减{detail}")
    return out, notes


def save_profile(user_id: int, raw_keywords: Any, goals: str = "") -> dict:
    kws, notes = validate_keywords(raw_keywords)
    now = time.time()
    norm = [normalize_kw(k) for k in kws]
    with accounts._conn() as conn:  # noqa: SLF001
        conn.execute(
            "INSERT INTO profiles(user_id,keywords,keywords_norm,goals,updated_at)"
            " VALUES(?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET"
            " keywords=excluded.keywords, keywords_norm=excluded.keywords_norm,"
            " goals=excluded.goals, updated_at=excluded.updated_at",
            (user_id, json.dumps(kws, ensure_ascii=False),
             json.dumps(norm, ensure_ascii=False), goals or "", now))
        conn.commit()
    return {"keywords": kws, "notes": notes, "goals": goals,
            "updated_at": now}


def get_profile(user_id: int) -> dict | None:
    with accounts._conn() as conn:  # noqa: SLF001
        row = conn.execute("SELECT * FROM profiles WHERE user_id=?", (user_id,)).fetchone()
    if not row:
        return None
    return {"user_id": user_id,
            "keywords": json.loads(row["keywords"] or "[]"),
            "keywords_norm": json.loads(row["keywords_norm"] or "[]"),
            "goals": row["goals"], "updated_at": row["updated_at"]}


# ---------------------------------------------------------------------------
# 推送设置
# ---------------------------------------------------------------------------
def get_settings(user_id: int) -> dict:
    with accounts._conn() as conn:  # noqa: SLF001
        row = conn.execute("SELECT * FROM push_settings WHERE user_id=?",
                           (user_id,)).fetchone()
    if not row:
        return {"user_id": user_id, "enabled": True, "channels": ["inbox"],
                "quiet_from": 22, "quiet_to": 8, "daily_cap": 5}
    d = dict(row)
    d["channels"] = json.loads(d["channels"] or '["inbox"]')
    return d


def save_settings(user_id: int, **kw) -> dict:
    cur = get_settings(user_id)
    enabled = int(bool(kw.get("enabled", cur["enabled"])))
    channels = kw.get("channels", cur["channels"])
    if isinstance(channels, str):
        channels = [c for c in _PUNCT.split(channels) if c.strip()]
    allowed = {"inbox", "wechat", "email"}
    channels = [c for c in (channels or []) if c in allowed]
    if not channels:
        channels = ["inbox"]      # 全关等于收不到，退化为站内
    quiet_from = int(kw.get("quiet_from", cur["quiet_from"])) % 24
    quiet_to = int(kw.get("quiet_to", cur["quiet_to"])) % 24
    cap = max(0, min(int(kw.get("daily_cap", cur["daily_cap"])), 20))
    with accounts._conn() as conn:  # noqa: SLF001
        conn.execute(
            "INSERT INTO push_settings(user_id,enabled,channels,quiet_from,quiet_to,"
            "daily_cap,updated_at) VALUES(?,?,?,?,?,?,?)"
            " ON CONFLICT(user_id) DO UPDATE SET enabled=excluded.enabled,"
            " channels=excluded.channels, quiet_from=excluded.quiet_from,"
            " quiet_to=excluded.quiet_to, daily_cap=excluded.daily_cap,"
            " updated_at=excluded.updated_at",
            (user_id, enabled, json.dumps(channels), quiet_from, quiet_to, cap,
             time.time()))
        conn.commit()
    return get_settings(user_id)


def in_quiet_hours(user_id: int, hour: int | None = None) -> bool:
    s = get_settings(user_id)
    if hour is None:
        from .rewards import today_cn  # 复用北京时间
        import datetime as _dt

        hour = _dt.datetime.fromtimestamp(time.time(),
                                          _dt.timezone(_dt.timedelta(hours=8))).hour
    a, b = s["quiet_from"], s["quiet_to"]
    return (a <= hour or hour < b) if a > b else (a <= hour < b)


# ---------------------------------------------------------------------------
# 论文：去重入库
# ---------------------------------------------------------------------------
def _title_norm(title: str) -> str:
    return re.sub(r"[^0-9a-z\u4e00-\u9fa5]+", "", (title or "").lower())


def dedupe_key(p: dict) -> str:
    """DOI → PMID → 标题哈希 三级回退。

    只比标题不够：同标题的预印本与正式版会被当成一篇（其实这也是我们想要的）；
    但标题一样、年份差 5 年就不该合并，所以标题键带上年份。
    """
    doi = (p.get("doi") or "").strip().lower()
    if doi:
        return "doi:" + doi.lstrip("https://doi.org/").strip()
    pmid = str(p.get("pmid") or "").strip()
    if pmid:
        return "pmid:" + pmid
    t = _title_norm(p.get("title") or "")
    return "t:" + hashlib.sha256((t + "|" + str(p.get("year") or "")).encode()).hexdigest()[:24]


def upsert_paper(p: dict) -> tuple[int, bool]:
    """入库。返回 (paper_id, 是否新建)。"""
    key = dedupe_key(p)
    now = time.time()
    with accounts._conn() as conn:  # noqa: SLF001
        row = conn.execute("SELECT id FROM papers WHERE dedupe_key=?", (key,)).fetchone()
        if row:
            return int(row["id"]), False
        cur = conn.execute(
            "INSERT INTO papers(dedupe_key,doi,pmid,title,title_norm,authors,journal,"
            "year,abstract,url,source,tags,fetched_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (key, (p.get("doi") or ""), str(p.get("pmid") or ""),
             (p.get("title") or "").strip(), _title_norm(p.get("title") or ""),
             (p.get("authors") or ""), (p.get("journal") or ""), str(p.get("year") or ""),
             (p.get("abstract") or ""), (p.get("url") or ""), (p.get("source") or ""),
             json.dumps(p.get("tags") or [], ensure_ascii=False), now))
        conn.commit()
        return int(cur.lastrowid), True


def get_paper(paper_id: int) -> dict | None:
    with accounts._conn() as conn:  # noqa: SLF001
        row = conn.execute("SELECT * FROM papers WHERE id=?", (paper_id,)).fetchone()
    if not row:
        return None
    d = dict(row)
    d["tags"] = json.loads(d.get("tags") or "[]")
    return d


def search_papers(tags: list[str], limit: int = 20, exclude: list[int] | None = None) -> list[dict]:
    """按标签检索本地论文库。标签匹配用"包含"而不是全等：
    关键词是"糖尿病肾病"，论文标签是"糖尿病肾病/肾脏"，包含关系才算命中。
    """
    if not tags:
        return []
    exclude = exclude or []
    norm = [normalize_kw(t) for t in tags if t]
    with accounts._conn() as conn:  # noqa: SLF001
        rows = conn.execute("SELECT * FROM papers ORDER BY fetched_at DESC LIMIT 500").fetchall()
    out = []
    for r in rows:
        if r["id"] in exclude:
            continue
        d = dict(r)
        d["tags"] = json.loads(d.get("tags") or "[]")
        hay = (d["title"] + " " + d["abstract"] + " " + ",".join(d["tags"])).lower()
        hit = [t for t in norm if t and t in hay]
        if hit:
            d["_hit"] = hit
            out.append(d)
        if len(out) >= limit:
            break
    return out


# ---------------------------------------------------------------------------
# 推送记录
# ---------------------------------------------------------------------------
def push(user_id: int, paper_id: int, reason_tag: str, channel: str = "inbox",
         day: str | None = None, force: bool = False) -> tuple[bool, str]:
    """记一条推送。返回 (是否写入, 原因)。

    三条拦截：开关关闭、免打扰、超出每日上限、当天已推过同一篇。
    这些必须在写入前判——写进去再"隐藏"会出现"明明说过不要推还推了"。

    ``force`` 必须**穿透到底**：只在入口判一次、内部仍拦截，会出现
    "我明明 force 了却一条没推"（实际踩到：免打扰把人挡在外面，返回 pushed=0
    却不给原因）。所以 force 一路传到这里，只放过开关与时段，仍保留去重。
    """
    from .rewards import today_cn

    s = get_settings(user_id)
    if not s["enabled"] and not force:
        return False, "推送已关闭"
    if channel not in s["channels"] and not force:
        return False, f"未开启 {channel} 渠道"
    if in_quiet_hours(user_id) and not force:
        return False, "处于免打扰时段"
    day = day or today_cn()
    with accounts._conn() as conn:  # noqa: SLF001
        n = conn.execute("SELECT COUNT(*) c FROM push_items WHERE user_id=? AND day=?",
                         (user_id, day)).fetchone()["c"]
        # 上限**不因 force 放开**：force 的语义是"忽略免打扰语与开关，现在就看"，
        # 不是"可以无限推"。否则一次手动刷新就把用户淹没（实测推了 16 条）。
        if n >= s["daily_cap"]:
            return False, f"今日推送已达上限 {s['daily_cap']} 条"
        try:
            conn.execute("INSERT INTO push_items(user_id,paper_id,reason_tag,channel,day,"
                         "status,created_at) VALUES(?,?,?,?,?,'unread',?)",
                         (user_id, paper_id, reason_tag, channel, day, time.time()))
            conn.commit()
            return True, ""
        except Exception:  # noqa: BLE001 —— UNIQUE 冲突 = 当天已推过
            return False, "今日已推送过该论文"


def list_pushes(user_id: int, limit: int = 30, only_unread: bool = False) -> list[dict]:
    sql = ("SELECT p.*, pa.title, pa.journal, pa.year, pa.doi, pa.pmid, pa.url,"
           " pa.abstract, pa.tags FROM push_items p JOIN papers pa ON pa.id=p.paper_id"
           " WHERE p.user_id=?" + (" AND p.status='unread'" if only_unread else "")
           + " ORDER BY p.created_at DESC LIMIT ?")
    with accounts._conn() as conn:  # noqa: SLF001
        rows = conn.execute(sql, (user_id, limit)).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["tags"] = json.loads(d.get("tags") or "[]")
        out.append(d)
    return out


def mark_push(push_id: int, user_id: int, status: str) -> dict:
    if status not in ("read", "clicked", "dismissed"):
        raise ValueError("status 只能是 read / clicked / dismissed")
    with accounts._conn() as conn:  # noqa: SLF001
        cur = conn.execute("UPDATE push_items SET status=? WHERE id=? AND user_id=?",
                           (status, push_id, user_id))
        conn.commit()
        if cur.rowcount == 0:
            raise ValueError("推送记录不存在")
    return {"ok": True, "id": push_id, "status": status}


# ---------------------------------------------------------------------------
# 复现任务
# ---------------------------------------------------------------------------
def new_repro_job(user_id: int, url: str, paper_id: int = 0) -> dict:
    now = time.time()
    with accounts._conn() as conn:  # noqa: SLF001
        cur = conn.execute(
            "INSERT INTO repro_jobs(user_id,paper_id,url,created_at,updated_at)"
            " VALUES(?,?,?,?,?)", (user_id, paper_id, url, now, now))
        conn.commit()
        return {"id": int(cur.lastrowid), "status": "queued", "url": url}


def update_repro_job(job_id: int, **kw) -> dict:
    sets, vals = [], []
    for k in ("task_id", "status", "conclusion", "err_code", "err_msg", "retryable"):
        if k in kw:
            sets.append(f"{k}=?")
            vals.append(kw[k])
    if not sets:
        return {}
    sets.append("updated_at=?")
    vals += [time.time(), job_id]
    with accounts._conn() as conn:  # noqa: SLF001
        conn.execute(f"UPDATE repro_jobs SET {', '.join(sets)} WHERE id=?", tuple(vals))
        conn.commit()
    return get_repro_job(job_id)  # type: ignore[return-value]


def get_repro_job(job_id: int) -> dict | None:
    with accounts._conn() as conn:  # noqa: SLF001
        row = conn.execute("SELECT * FROM repro_jobs WHERE id=?", (job_id,)).fetchone()
    if not row:
        return None
    d = dict(row)
    code = d.get("err_code")
    if code in ERROR_CODES:
        cn, retry, advice = ERROR_CODES[code]
        d["err_cn"], d["err_advice"] = cn, advice
        d["retryable"] = int(bool(d["retryable"] or retry))
    return d


def list_repro_jobs(user_id: int, limit: int = 20) -> list[dict]:
    with accounts._conn() as conn:  # noqa: SLF001
        rows = conn.execute("SELECT id FROM repro_jobs WHERE user_id=?"
                            " ORDER BY id DESC LIMIT ?", (user_id, limit)).fetchall()
    return [get_repro_job(r["id"]) for r in rows]  # type: ignore[misc]


def fail_job(job_id: int, code: str, msg: str = "") -> dict:
    cn, retry, _ = ERROR_CODES.get(code, ERROR_CODES["internal"])
    return update_repro_job(job_id, status="failed", err_code=code,
                            err_msg=msg or cn, retryable=int(retry))


def stats() -> dict[str, Any]:
    with accounts._conn() as conn:  # noqa: SLF001
        papers = conn.execute("SELECT COUNT(*) c FROM papers").fetchone()["c"]
        pushes = conn.execute("SELECT COUNT(*) c FROM push_items").fetchone()["c"]
        jobs = conn.execute("SELECT COUNT(*) c FROM repro_jobs").fetchone()["c"]
        profs = conn.execute("SELECT COUNT(*) c FROM profiles").fetchone()["c"]
    return {"papers": int(papers), "pushes": int(pushes),
            "repro_jobs": int(jobs), "profiles": int(profs)}
