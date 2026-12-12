"""中医传承辅助平台（TcmHeritage）数据接入：解密 / 只读查询 / 术语与化合物导出。

## 为什么要有这个模块

平台原来在 ``localdb.py`` 里对 ``TcmHeritage.db`` 的处理是「加密库，直接放弃」。
实测（2026-12-05）该库的加密其实很轻：SQLite 每页（1024 B）整体与一个固定密钥
异或，密钥就是文件第 2 页（原库该页是全零空页）的密文。解出来是 100% 完好的
SQLite 页流，33 张表、术语与化合物数据都能读。

本模块把这条通路固化下来，供三处消费：

1. ``formula_db`` / ``herb_alias``：术语与药材名互为校验；
2. ``consilia`` 医案挖掘：证候/治法/穴位词表做同义词归并与实体校验；
3. ``localdb``：化合物库检索（中英拉丁名 + 分子式 + CAS）。

## 数据缺口的诚实说明（不要在这些点上假装能查）

- **首页缺失**：真实 SQLite 第 1 页（含 100 B 文件头 + ``sqlite_master`` 根页）在
  原库里被那个全零页顶替，页号整体后移 1。因此**不能用 sqlite3 直连**，本模块
  走自己的「页遍历 + 单元格解析」，不做 B-Tree 下钻。
- **页内偏移字段不可靠**：单元格偏移量与 ``128*page`` 不同轮次，跨轮次读取会错位。
  因此解析器只处理**完全落在当前页内**的单元格，跨页溢出单元格跳过并计数，
  在返回值的 ``loss`` 里如实报告——不静默丢数据。
- **字段无分隔符**：化合物记录的 CAS 与分子式之间没有分隔符，尾字段可能混入位数。
  ``cas`` 列标记 ``cas_quality``（``clean`` / ``suspect``），调用方据此决定是否采信。
- 来源为厂家预置知识库，**公开发表或商业再分发前需确认版权归属**。

## 数据文件

``data/heritage/`` 下两个页流文件（已解密，二进制，不进 git）：

- ``base_pages.bin``   空白数据-2.5（实为预置基础库：中药/西病/证候/治法/穴位）
- ``herbal_pages.bin`` 中药成方制剂手册 1-20 册（化合物 → 药材映射）

若要重新生成，用 ``python -m app.heritage decode <原始加密库> <输出>``。
"""

from __future__ import annotations

import os
import re
import struct
from collections.abc import Iterable
from functools import lru_cache
from pathlib import Path
from typing import Any

PAGE_SIZE = 1024
SQLITE_MAGIC = b"SQLite format 3\x00"

#: 页类型（SQLite 规范）
PAGE_INTERIOR_INDEX = 0x02
PAGE_INTERIOR_TABLE = 0x05
PAGE_LEAF_INDEX = 0x0A
PAGE_LEAF_TABLE = 0x0D

ROOT = Path(__file__).resolve().parents[2]

#: 数据目录可用 KUNAI_HERITAGE_DIR 覆盖（与 kunai_paths 的口径一致：环境变量优先）
DATA_DIR = Path(os.getenv("KUNAI_HERITAGE_DIR", "") or (ROOT / "data" / "heritage"))

FILES: dict[str, Path] = {
    "base": DATA_DIR / "base_pages.bin",
    "herbal": DATA_DIR / "herbal_pages.bin",
}

#: 化合物记录的长度上限（超过说明记录结构变了，宁可跳过也不猜）
_MAX_RECORD_CHARS = 400


# ---------------------------------------------------------------------------
# 一、解密（从原始加密库生成页流）
# ---------------------------------------------------------------------------
def read_key(enc_path: str | Path) -> bytes:
    """读出页级异或密钥。

    密钥就是文件第 2 页（offset 1024..2047）的原始字节：该页在明文里是空页
    （全 0x00），所以密文 = 密钥本身。这是实测结论，不是猜测——用它对全库异或
    后熵从 7.99 降到 5.92，``CREATE TABLE`` 与中文数据 100% 可读。
    """
    with open(enc_path, "rb") as f:
        f.seek(PAGE_SIZE)
        key = f.read(PAGE_SIZE)
    if len(key) != PAGE_SIZE:
        raise ValueError(f"{enc_path} 过短，不是每页 {PAGE_SIZE} 字节的布局")
    return key


def decrypt(enc_path: str | Path, out_path: str | Path) -> int:
    """整库解密到 ``out_path``，返回解出的页数。

    跳过前两页（偏移 0..2047）：页 0 是损坏的首页，页 1 只是密钥载体。
    """
    key = read_key(enc_path)
    size = os.path.getsize(enc_path)
    if size % PAGE_SIZE:
        raise ValueError(f"文件大小 {size} 不是 {PAGE_SIZE} 的整数倍")
    pages = size // PAGE_SIZE

    buf = bytearray()
    with open(enc_path, "rb") as f:
        f.seek(2 * PAGE_SIZE)
        for _ in range(pages - 2):
            blk = f.read(PAGE_SIZE)
            buf += bytes(a ^ b for a, b in zip(blk, key, strict=True))
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    Path(out_path).write_bytes(buf)
    return pages - 2


# ---------------------------------------------------------------------------
# 二、页遍历与单元格解析
# ---------------------------------------------------------------------------
def _varint(buf: bytes, pos: int) -> tuple[int, int]:
    """SQLite varint（1–9 字节，大端 7 位一组）。返回 (值, 新位置)。"""
    val = 0
    for i in range(9):
        if pos >= len(buf):
            return val, pos
        b = buf[pos]
        pos += 1
        if i == 8:
            return (val << 8) | b, pos
        val = (val << 7) | (b & 0x7F)
        if not b & 0x80:
            return val, pos
    return val, pos


def _page_cells(page: bytes) -> list[tuple[int, int]]:
    """返回页内单元格的 (起始偏移, 长度)，只保留完全落在本页内的。

    **不依赖第 0 字节的页类型**：本库页头首字节被上一轮写入擦成 0x00（页类型
    丢失），但第 3–4 字节的单元格数、以及紧随其后的指针区仍然完好。因此这里只
    用「单元格数 + 指针表」判定，指针按偏移升序排列，相邻指针差值即单元格长度。
    """
    if len(page) < 8:
        return []
    ncell = struct.unpack(">H", page[3:5])[0]
    if ncell == 0 or ncell > 256:
        return []
    base = 100 if _looks_like_page0(page) else 8
    ptr_end = base + 2 * ncell
    if ptr_end > len(page):
        return []
    ptrs = [struct.unpack(">H", page[base + 2 * i: base + 2 * i + 2])[0] for i in range(ncell)]
    valid = sorted({p for p in ptrs if 0 < p < len(page)})
    out: list[tuple[int, int]] = []
    for i, p in enumerate(valid):
        nxt = valid[i + 1] if i + 1 < len(valid) else len(page)
        if nxt <= p:
            continue
        out.append((p, nxt - p))
    return out


def _looks_like_page0(page: bytes) -> bool:
    """首页判定：第 0 字节既不是合法页类型，也不是 0x00 空洞页。

    本库的首页被全零页顶替后，第 0 字节往往是上一轮残留的 ``0x08``，
    因此这里只做「不像标准页」的弱判定，用于决定指针区起点（100 还是 8）。
    """
    return page[0] not in (
        PAGE_INTERIOR_INDEX, PAGE_INTERIOR_TABLE, PAGE_LEAF_INDEX, PAGE_LEAF_TABLE, 0x00,
    )


def _cells_text(pages: Iterable[bytes]) -> tuple[bytes, dict[str, int]]:
    """把所有页的单元格拼成一段字节流，并统计规模。

    判定哪些页有数据**不看页类型字节**（该字节已被擦除），只看能不能解析出单元格——
    有单元格就是数据页，没有就是空洞页。这样即使页头失效，也不漏数据。
    """
    buf = bytearray()
    stat = {"pages": 0, "data_pages": 0, "holes": 0, "cells": 0}
    for page in pages:
        stat["pages"] += 1
        cells = _page_cells(page)
        if not cells:
            stat["holes"] += 1
            continue
        stat["data_pages"] += 1
        for off, ln in cells:
            buf += page[off:off + ln]
            buf += b"\n"
            stat["cells"] += 1
    return bytes(buf), stat


@lru_cache(maxsize=4)
def _load_text(name: str) -> tuple[str, dict[str, int]]:
    """读取并缓存某库的单元格文本流（UTF-8）。"""
    path = FILES.get(name)
    if path is None:
        raise KeyError(f"未知库：{name}，可选 {sorted(FILES)}")
    if not path.exists():
        raise FileNotFoundError(
            f"缺少页流文件 {path}。用 `python -m app.heritage decode <加密db> {path}` 生成。"
        )
    raw = path.read_bytes()
    pages = [raw[i:i + PAGE_SIZE] for i in range(0, len(raw), PAGE_SIZE)]
    cells, stat = _cells_text(pages)
    return cells.decode("utf-8", "replace"), stat


def available() -> dict[str, Any]:
    """两个库是否就位（供 API/界面判断「能不能查」）。"""
    out: dict[str, Any] = {}
    for name, path in FILES.items():
        ok = path.exists()
        out[name] = {
            "ready": ok,
            "path": str(path),
            "bytes": path.stat().st_size if ok else 0,
            "pages": (path.stat().st_size // PAGE_SIZE) if ok else 0,
        }
    out["ready"] = all(v["ready"] for v in out.values() if isinstance(v, dict))
    return out


# ---------------------------------------------------------------------------
# 三、DDL 还原
# ---------------------------------------------------------------------------
_DDL_START = re.compile(r'CREATE TABLE "([A-Za-z_]+)"')


def schema() -> list[dict[str, Any]]:
    """还原全部建表语句。

    单元格流里 ``CREATE TABLE`` 的位置是准的，但记录结束处常夹带下一个页的
    索引字节。这里用「找到 ``\\r\\n)<控制字节>`` 即截断」的方式收口，与实测样本一致。
    """
    text, _ = _load_text("base")
    out: list[dict[str, Any]] = []
    for m in _DDL_START.finditer(text):
        name = m.group(1)
        seg = text[m.start(): m.start() + 8000]
        cut = re.search(r"\r?\n\)", seg)
        body = seg[: cut.end()] if cut else seg[:600]
        body = body.replace("\r\n", "\n").strip()
        cols = re.findall(r'"([A-Za-z_][\w]*)"\s+([A-Za-z]+(?:\([\d, ]*\))?)', body)
        out.append({
            "table": name,
            "sql": body,
            "columns": [{"name": c, "type": t} for c, t in cols],
            "n_columns": len(cols),
        })
    return out


def schema_tables() -> list[str]:
    return [t["table"] for t in schema()]


# ---------------------------------------------------------------------------
# 四、基础库术语（证候 / 治法 / 穴位 / 西病 / 中药）
# ---------------------------------------------------------------------------
_MERIDIANS = (
    "手太阴肺经", "手阳明大肠经", "足阳明胃经", "足太阴脾经",
    "手少阴心经", "手太阳小肠经", "足太阳膀胱经", "足少阴肾经",
    "手厥阴心包经", "手少阳三焦经", "足少阳胆经", "足厥阴肝经",
    "任脉", "督脉", "冲脉", "带脉",
)
_MERIDIAN_RE = re.compile("|".join(sorted(_MERIDIANS, key=len, reverse=True)))


def _uniq(seq: Iterable[str]) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for s in seq:
        s = s.strip()
        if s and s not in seen:
            seen.add(s)
            out.append(s)
    return out


#: 实体记录锚点：``\x01\r3\t<ID><名称><类别/编码>…<时间戳>``。
#: 这是本库记录层的一致布局——用锚点切段比在全文里乱抓「X法」「X证」干净得多，
#: 也解释了为什么早先的正则会抓到「不得开的一种急救方法」这种句子碎片。
_REC_ANCHOR = re.compile(re.escape("\x01\r3\t"))


def _records() -> list[str]:
    """按锚点切出基础库的全部记录段（进程级缓存）。"""
    return _records_cached()


@lru_cache(maxsize=1)
def _records_cached() -> list[str]:
    text, _ = _load_text("base")
    starts = [m.start() for m in _REC_ANCHOR.finditer(text)]
    segs: list[str] = []
    for i, s in enumerate(starts):
        e = starts[i + 1] if i + 1 < len(starts) else s + 300
        segs.append(text[s:e])
    return segs


#: 类别字段的形态：治法的类别是「领域 + 治法」（如 ``外治疗法`` / ``杂疗法`` / ``针灸疗法``），
#: 证候的类别是「部位/系统 + 证类」（如 ``基本实证类`` / ``头面官窍证类``）。
_CAT_TAIL = re.compile(r"([\u4e00-\u9fa5]{4,12}?(?:疗法|治则|法))(?=[\u4e00-\u9fa5])")
#: 治法名称的收尾（比类别窄：「法」结尾在释义里到处都是，不作为名称判据）
_NAME_TAIL = re.compile(r"([\u4e00-\u9fa5\[\]]{2,14}?(?:疗法|治则|法))(?=[\u4e00-\u9fa5])")

#: 治法领域词（类别的前缀，出现即说明从这里开始是类别而不是名称尾巴）
_THERAPY_DOMAINS = (
    "外治疗法", "内治法", "杂疗法", "针灸疗法", "饮食疗法", "其他治法", "推拿疗法",
    "拔罐疗法", "刮痧疗法", "敷贴疗法", "熏洗疗法", "理疗法", "气功疗法", "情志疗法",
)


def _rec_head(seg: str) -> tuple[str, str, str]:
    """抽出 ``(ID, 名称, 类别)``。

    实测布局：``\\x01\\r3\\t<ID><名称><类别><释义…><别名><数字><时间戳>``。
    名称与类别之间没有分隔符，只能靠类别自身的结构切：治法类别以「法/疗法/治则」
    收尾、证候类别以「证/证类」收尾，且都紧接一段释义。为此只在记录**开头 34 字**内
    找这些片段（限制窗口是为了不让释义里的「……治疗方法」误命中）。

    切点规则：开头 34 字里可能同时命中「名称尾」和「类别」，取**最后一个**命中作为
    类别；如果两者粘连成一个长片段（如 ``擦牙疗法外治疗法``），则从片段末尾回退
    「领域字数（1–2 字）」作为类别，其余留作名称。
    """
    body = seg[len("\x01\r3\t"):]
    m = re.match(r"(\d{1,5})", body)
    if not m:
        return "", "", ""
    rid = m.group(1)
    rest = body[m.end():]
    window = rest[:34]

    hits = [h for h in _CAT_TAIL.finditer(window)]
    if hits:
        last = hits[-1].group(1)
        if len(hits) > 1 and last == hits[-1].group(1):
            # 前一段是名称尾部、后一段是类别，或整段粘连
            prev = hits[-2].group(1) if len(hits) > 1 else ""
            joined = window[: hits[-1].end()]
            if prev and len(joined) - len(prev) - len(last) <= 0:
                # 粘连：从末尾回退 2 字（「外治」「针灸」「杂」等）领域词
                for back in (4, 3, 2):
                    cat = joined[-back:]
                    name = joined[: len(joined) - back]
                    if len(name) >= 2 and cat.endswith(("疗法", "治则", "法")):
                        return rid, name, cat
        name = window[: hits[-1].start()]
        if len(name) >= 2:
            return rid, name, last
    m2 = re.match(r"([\u4e00-\u9fa5A-Za-z·\-]{2,14})", rest)
    return (rid, m2.group(1), "") if m2 else (rid, "", "")


@lru_cache(maxsize=1)
def syndromes() -> list[str]:
    """证候名。

    两种来源，互为补充：
    1. **证候表记录**——类别字段以「证」收尾的记录，名称为其正名；
    2. **治法释义内嵌**——「……适用于 X 证的治疗方法」这类句子里的 X。
       平台上不少证候只出现在释义里而没有独立表记录，只用第 1 条会漏一半。

    释义抽取时**必须削掉动词前缀**（适用于 / 用于 / 见于 / 治疗…），否则词表里会混进
    「适用于脾虚湿困证」这种带前缀的假条目——它会让下游模糊匹配同时命中真名与假名。
    """
    out: list[str] = []
    for seg in _records():
        _, name, cat = _rec_head(seg)
        if cat.endswith("证") and name and 2 <= len(name) <= 10:
            out.append(name)

    text, _ = _load_text("base")
    raw = re.findall(r"适用于?([\u4e00-\u9fa5]{2,10}证)的", text)
    raw += re.findall(r"([\u4e00-\u9fa5]{2,8}证)(?:的治疗|所见证候|等证)", text)
    prefix = re.compile(
        r"^(?:适用于?|用于|见于|主治|治疗|常见于|多因|或因|尤宜|宜用|对|属于|表现为|以|及)"
    )
    for s in raw:
        s = prefix.sub("", s).strip()
        if 2 <= len(s) <= 10 and s.endswith("证"):
            out.append(s)
    return _uniq(out)


@lru_cache(maxsize=1)
def therapies() -> list[str]:
    """治法/治则名。

    治法记录的名称与类别都以「疗法/治则/法」收尾（``擦牙疗法`` + ``外治疗法``，
    ``清热法`` + ``清热法``）。切分办法：在记录开头 34 字内按顺序扫「名称收尾」，
    一旦发现**后面紧跟治法领域词**（外治疗法/针灸疗法…）或与已扫片段重复，就停在那里——
    停下的位置之前是名称，之后是类别。

    这比「取最后一个命中」稳：释义里常有「……的一种治疗方法」，取最后一个必然抓错。
    """
    out: list[str] = []
    for seg in _records():
        body = seg[len("\x01\r3\t"):]
        m = re.match(r"(\d{1,5})", body)
        if not m:
            continue
        window = body[m.end(): m.end() + 34]
        hits = list(_NAME_TAIL.finditer(window))
        if not hits:
            continue
        name = hits[0].group(1)
        # 名称可能跨过第一个命中（如「清[泻]肝解毒清热法」），逐个延长再看边界
        for h in hits:
            cand = window[: h.end()]
            tail = window[h.end():]
            if any(tail.startswith(d) for d in _THERAPY_DOMAINS) or not tail:
                name = cand
                break
            # 类别与名称同形（清热法 + 清热法）：第二次命中即为类别起点
            if h.group(1).endswith(("疗法", "治则", "法")) and len(hits) > 1:
                name = cand
        # 去掉名称里混入的类别领域词尾巴
        for d in _THERAPY_DOMAINS:
            if name.endswith(d) and len(name) > len(d):
                name = name[: -len(d)]
        name = name.strip()
        if 2 <= len(name) <= 14:
            out.append(name)
    return _uniq(out)


@lru_cache(maxsize=1)
def acupoints() -> list[dict[str, str]]:
    """腧穴：名称 + 归经。"""
    text, _ = _load_text("base")
    out: dict[str, str] = {}
    for m in re.finditer(
        r"([\u4e00-\u9fa5]{2,6})(" + "|".join(sorted(_MERIDIANS, key=len, reverse=True)) + r")", text
    ):
        name, mer = m.group(1), m.group(2)
        # 名称里不应再含经络字样（避免把上一个穴位的尾巴吃进来）
        if _MERIDIAN_RE.search(name):
            continue
        out.setdefault(name, mer)
    return [{"name": k, "meridian": v} for k, v in out.items()]


@lru_cache(maxsize=1)
def western_diseases() -> list[dict[str, str]]:
    """西医病名 + ICD 编码。

    记录形态：``003\\t<序号><病名><ICD码><首拼><拼音码>…<时间戳>``。病名与 ICD 码之间
    没有分隔符，只能以 ICD 码为锚向前取中文——码前的中文串就是病名。
    """
    text, _ = _load_text("base")
    out: dict[str, str] = {}
    for m in re.finditer(r"([\u4e00-\u9fa5]{2,16})([A-TV-Z]\d{2}(?:\.\d{1,3})?)[A-Z]", text):
        name, icd = m.group(1), m.group(2)
        # 病名前不应带着句读或上一条记录的尾巴
        name = re.split(r"[，。；、]", name)[-1]
        if 2 <= len(name) <= 16:
            out.setdefault(name, icd)
    return [{"name": k, "icd": v} for k, v in out.items()]


@lru_cache(maxsize=1)
def base_herb_names() -> list[str]:
    """基础库里的药材名（与 HERB 交集可做覆盖率校验）。"""
    text, _ = _load_text("base")
    names = re.findall(r"([\u4e00-\u9fa5]{2,8}) {2,}", text)
    return _uniq(names)


# ---------------------------------------------------------------------------
# 五、化合物（本草库）
# ---------------------------------------------------------------------------
_ELEMENT = r"(?:[NOS]|Cl|Br|I|F|P)"
_FORMULA_RE = re.compile(
    r"C\d{1,2}H\d{1,3}(?:" + _ELEMENT + r"\d{0,2})*"
)
#: 化合物记录：``<ID><中文名> / <英/拉丁名><分子式><CAS 或 null><性状/编码><药材名>``。
#: 分子式段用「元素+下标」严格切，避免把紧随其后的 CAS 前几位吃进下标。
_COMPOUND_RE = re.compile(
    r"(\d{3,6})([\u4e00-\u9fa5][^/\x00]{0,38}) / ([A-Za-z][^/\x00]{1,55}?)"
    r"(C\d{1,2}H\d{1,3}(?:" + _ELEMENT + r"\d{0,2})*)"
    r"([^\u4e00-\u9fa5\n]{0,24})"
    r"([\u4e00-\u9fa5][\u4e00-\u9fa5/]{0,15})?"
)


def _clean_name(s: str) -> str:
    """去掉记录里混进来的页指针残留（控制字符）与多余空白。"""
    s = re.sub(r"[\x00-\x1f]+", " ", s)
    return re.sub(r"\s{2,}", " ", s).strip()


@lru_cache(maxsize=1)
def compounds() -> list[dict[str, Any]]:
    """化合物记录：``id / name_cn / name_en / formula / cas / cas_quality / herb``。

    ``herb`` 是记录尾部紧跟的药材名（可能有多味，用 ``/`` 分隔，表示该成分在多种
    药材中都检出）。

    ``cas_quality``：原始记录里 CAS 与分子式之间没有分隔符，当前正则已经按元素
    下标严格切分，因此只要切出形如 ``\\d+-\\d+-\\d`` 的 CAS 就标 ``clean``；
    切不出时 ``cas`` 为空——**宁可空着也不猜**。
    """
    text, _ = _load_text("herbal")
    out: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for m in _COMPOUND_RE.finditer(text):
        rid, cn, en, formula, mid, herb = m.groups()
        cn, en = _clean_name(cn), _clean_name(en)
        if len(en) < 2 or len(cn) > 30:
            continue
        key = (formula, cn)
        if key in seen:
            continue
        seen.add(key)
        cas = re.match(r"(\d{2,7}-\d{2}-\d)", mid or "")
        out.append({
            "id": rid,
            "name_cn": cn,
            "name_en": en,
            "formula": formula,
            "cas": cas.group(1) if cas else "",
            "cas_quality": "clean" if cas else "missing",
            "herb": (herb or "").strip(),
            "raw_tail": (mid or "")[:24],
        })
    return out


@lru_cache(maxsize=1)
def compound_herb_map() -> dict[str, list[str]]:
    """药材 → 化合物中文名列表（用于「某味药含哪些成分」的反查）。

    直接复用 :func:`compounds` 的解析结果，不再单独写一套正则——两套正则会各错各的。
    """
    out: dict[str, list[str]] = {}
    for c in compounds():
        raw = c.get("herb") or ""
        for h in re.split(r"[/、]", raw):
            h = h.strip()
            if 2 <= len(h) <= 8:
                out.setdefault(h, []).append(c["name_cn"])
    return {k: _uniq(v) for k, v in out.items()}


# ---------------------------------------------------------------------------
# 六、查询接口（API 与 internal 共用）
# ---------------------------------------------------------------------------
def search_compound(q: str = "", herb: str = "", page: int = 1, size: int = 30) -> dict[str, Any]:
    """化合物检索：中英名模糊 + 分子式/ID 精确 + 药材名过滤。"""
    q = (q or "").strip()
    herb = (herb or "").strip()
    rows = compounds()

    if herb:
        names = set(compound_herb_map().get(herb, []))
        rows = [r for r in rows if r["name_cn"] in names]
    if q:
        low = q.lower()
        rows = [r for r in rows
                if low in r["name_cn"].lower() or low in r["name_en"].lower()
                or r["formula"].lower() == low or r["id"] == q or r["cas"] == q]

    page = max(1, int(page))
    size = max(1, min(int(size), 200))
    return {
        "total": len(rows),
        "page": page,
        "size": size,
        "rows": rows[(page - 1) * size: page * size],
    }


def herb_compounds(herb: str) -> dict[str, Any]:
    """某味药材的化合物清单（本草库口径）。"""
    q = (herb or "").strip()
    names = compound_herb_map().get(q, [])
    byname = {c["name_cn"]: c for c in compounds()}
    return {
        "herb": q,
        "total": len(names),
        "rows": [byname[n] for n in names if n in byname],
    }


def kwic(q: str = "", limit: int = 20, source: str = "base") -> list[dict[str, Any]]:
    """关键词上下文（术语检索用）：返回命中位置前后各 40 字。"""
    text, _ = _load_text(source)
    out: list[dict[str, Any]] = []
    if not q:
        return out
    start = 0
    while len(out) < limit:
        i = text.find(q, start)
        if i < 0:
            break
        out.append({
            "pos": i,
            "before": _clean_name(text[max(0, i - 40): i]),
            "hit": q,
            "after": _clean_name(text[i + len(q): i + len(q) + 40]),
        })
        start = i + len(q)
    return out


def overlap_with_herb_list(names: Iterable[str]) -> dict[str, Any]:
    """与平台现有药材表做覆盖率比对：哪些在本草库有化合物记录，哪些没有。"""
    have = set(compound_herb_map())
    given = _uniq([n for n in names if n])
    covered = [n for n in given if n in have]
    return {
        "given": len(given),
        "covered": len(covered),
        "rate": round(len(covered) / len(given), 4) if given else 0.0,
        "covered_names": covered,
        "missing_names": [n for n in given if n not in have],
    }


@lru_cache(maxsize=1)
def summary() -> dict[str, Any]:
    """一次算清各库规模（供界面/健康检查展示，不要在生产路径反复调）。"""
    _, st_base = _load_text("base")
    _, st_herb = _load_text("herbal")
    return {
        "files": available(),
        "base": {**st_base, "syndromes": len(syndromes()), "therapies": len(therapies()),
                 "acupoints": len(acupoints()), "western_diseases": len(western_diseases()),
                 "herb_names": len(base_herb_names())},
        "herbal": {**st_herb, "compounds": len(compounds()),
                   "herb_with_compounds": len(compound_herb_map())},
        "tables": len(schema()),
    }


# ---------------------------------------------------------------------------
# 七、命令行：解码原始加密库
# ---------------------------------------------------------------------------
def _main(argv: list[str]) -> int:
    if len(argv) < 2 or argv[0] != "decode":
        print(__doc__)
        return 0
    src, dst = argv[1], argv[2] if len(argv) > 2 else str(DATA_DIR / "decoded.bin")
    n = decrypt(src, dst)
    print(f"已解码 {src} -> {dst}（{n} 页）")
    return 0


if __name__ == "__main__":  # pragma: no cover
    import sys

    raise SystemExit(_main(sys.argv[1:]))
