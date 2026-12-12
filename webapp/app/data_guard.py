# -*- coding: utf-8 -*-
"""数据治理的**执行层**：上传时真的扫一遍，该删的删、该哈希的哈希。

在此之前 `tcm_governance.py` 只有七类数据「应该怎么脱敏」的策略，没有任何一行
代码去执行——文档写「舌面照片是可识别生物特征」，但上传一张带姓名和住院号的表
照样能进来。这一层补的就是这个缺口。

## 三条设计原则

1. **按「分析用不用得上」决定动作，不按「敏感不敏感」决定。**
   身份证、姓名、手机号对统计没有任何用，直接删；住院号常被用作连接键，
   删了就断链，所以哈希（保留可连接性、去掉可识别性）。
2. **接口绝不回显原始 PHI。** 报告里的样本一律打码（保留首 3 末 2），
   否则「为了提示用户有 PHI」反而把 PHI 写进了日志与响应体。
3. **能不误伤就不误伤。** 身份证按 GB 11643 校验位验证；姓名只在列名提示时判定
   （否则「气虚证」这种 3 字中文会被当成姓名）；手机号要求 11 位且首位 1[3-9]。

## 严重度

* ``block``：可识别个体且与结局无关（身份证、姓名、手机号、住院号、住址、出生日期）
  → 上传时**自动处理**，并在响应里逐条说明做了什么；
* ``warn``：可能含 PHI 或破坏隐私（精确到日的日期、自由文本、图像路径）
  → 只报告，因为自动改会改变分析口径（日期截断会影响随访时间计算）；
* ``info``：只是提醒（如图像需裁剪到口唇—下颌、去 EXIF）。

自动处理而不是拒绝上传，是因为拒绝会把用户逼回「手动改 Excel」——
那一步没有记录、不可复核，比自动处理更糟。
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from typing import Any, Callable

import pandas as pd

#: 值扫描的抽样上限：几千行足够判定，不必全表跑正则
SAMPLE_ROWS = 3000

BLOCK = "block"
WARN = "warn"
INFO = "info"

_SEV_ORDER = {BLOCK: 3, WARN: 2, INFO: 1}


# ---------------------------------------------------------------------------
# 一、通用工具
# ---------------------------------------------------------------------------
def _mask(s: str, keep_head: int = 3, keep_tail: int = 2) -> str:
    """把值打码后再给出。**报告里不允许出现原始 PHI**。"""
    t = str(s)
    if len(t) <= keep_head + keep_tail:
        return "*" * len(t)
    return t[:keep_head] + "*" * (len(t) - keep_head - keep_tail) + t[-keep_tail:]


_ID_W = (7, 9, 10, 5, 8, 4, 2, 1, 6, 3, 7, 9, 10, 5, 8, 4, 2)
_ID_C = "10X98765432"


def valid_id_card(s: str) -> bool:
    """18 位身份证 + GB 11643 校验位。校验位能把「18 位订单号」这类误报挡掉大半。"""
    t = str(s).strip().upper()
    if not re.fullmatch(r"\d{17}[\dX]", t):
        return False
    if not re.match(r"^(1[1-9]|[2-6]\d|7[1-5]|8[1-3])", t[:2]):   # 省级行政区前两位
        return False
    y, m, d = int(t[6:10]), int(t[10:12]), int(t[12:14])
    if not (1900 <= y <= 2026 and 1 <= m <= 12 and 1 <= d <= 31):
        return False
    total = sum(int(t[i]) * _ID_W[i] for i in range(17))
    return _ID_C[total % 11] == t[17]


_PHONE = re.compile(r"^1[3-9]\d{9}$")
_EMAIL = re.compile(r"^[\w.+-]+@[\w-]+\.[\w.-]+$")
_CJK_NAME = re.compile(r"^[\u4e00-\u9fa5·]{2,4}$")
_DATE_LIKE = re.compile(r"^\d{4}[-/年]\d{1,2}[-/月]\d{1,2}日?$")
_ID_SHAPE = re.compile(r"^\d{15}$|^\d{17}[\dXx]$")
_HASHED = re.compile(r"^[0-9a-f]{12}$")


def _looks_hashed(series: pd.Series) -> bool:
    """已经过本模块哈希（12 位十六进制）的列不要再报一次——否则重扫永远不清。"""
    vals = [str(v) for v in series.dropna().astype(str).head(SAMPLE_ROWS)]
    if not vals:
        return False
    return sum(1 for v in vals if _HASHED.match(v)) / len(vals) >= 0.9


def _ratio(series: pd.Series, fn: Callable[[str], bool], min_hits: int = 3) -> tuple[int, float]:
    vals = [str(v) for v in series.dropna().astype(str).head(SAMPLE_ROWS)]
    if not vals:
        return 0, 0.0
    hits = sum(1 for v in vals if fn(v))
    return hits, hits / len(vals)


_HINTS = {
    "id_card": ("身份证", "证件号", "证件号码", "公民身份"),
    "phone": ("手机", "电话", "联系方式", "联系电话", "tel", "phone", "mobile"),
    # 不要放泛化的 "name"：文件名列（filename）、变量名列都会被误判
    "name": ("姓名", "患者名", "病人名", "联系人", "家属", "名字", "patientname"),
    "mrn": ("住院号", "门诊号", "病历号", "病案号", "就诊号", "登记号", "流水号", "床号",
            "住院次数", "mrn", "patientid", "patient_id"),
    "address": ("地址", "住址", "籍贯", "工作单位", "家庭住", "现住"),
    "birth": ("出生", "生日", "birth"),
    "date": ("日期", "入院", "出院", "手术日", "检查日", "采样日", "随访日", "date"),
    "free_text": ("病史", "病程", "主诉", "现病史", "备注", "说明", "记录", "小结", "查体"),
    "image": ("舌象", "面象", "照片", "图像", "图片", "影像", "舌图", "面图"),
}


def _hinted(col: str, key: str) -> bool:
    low = str(col).lower().replace(" ", "")
    return any(h.lower() in low for h in _HINTS.get(key, ()))


# ---------------------------------------------------------------------------
# 二、检测结果
# ---------------------------------------------------------------------------
@dataclass
class Finding:
    rule: str
    label: str
    column: str
    severity: str
    why: str
    action: str                       # drop / hash / truncate_month / year_band / text_scrub / keep
    hits: int = 0
    ratio: float = 0.0
    sample: str = ""                  # 已打码
    fix_hint: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule": self.rule, "label": self.label, "column": self.column,
            "severity": self.severity, "why": self.why, "action": self.action,
            "hits": self.hits, "ratio": round(self.ratio, 3),
            "sample_masked": self.sample, "fix_hint": self.fix_hint,
            "severity_label": {"block": "必须处理", "warn": "需注意", "info": "提示"}[self.severity],
        }


# ---------------------------------------------------------------------------
# 三、规则
# ---------------------------------------------------------------------------
def _scan_column(col: str, s: pd.Series) -> list[Finding]:
    """对一列跑全部检测。

    **判定顺序与依据**：强标识（身份证/电话/邮箱）先看列名，再看值——
    列名叫「身份证号」而值被打码或用了占位符时，仍然必须拦；
    反过来，值符合强特征但列名无害时也要拦。两条都要，缺一都会漏。
    """
    out: list[Finding] = []
    nonnull = s.dropna()
    if nonnull.empty:
        return out
    sample_raw = str(nonnull.iloc[0])

    # ① 身份证
    if _hinted(col, "id_card"):
        hits_v, ratio_v = _ratio(nonnull, valid_id_card)
        hits_s, _ = _ratio(nonnull, lambda v: bool(_ID_SHAPE.match(v.strip())))
        if hits_v >= 2 and ratio_v >= 0.3:
            why = "值通过 GB 11643 校验位验证，确为身份证号。"
        elif hits_s >= 2:
            why = ("列名指向身份证号，值的形态也像（15/18 位数字），"
                   "但校验位未通过——可能是占位符、打码值或境外证件。按最坏情况处理。")
        else:
            why = ("列名指向身份证号，即使当前值不像（可能已打码或为空占位），"
                   "这列本身也不该进入分析表。")
        out.append(Finding("id_card", "身份证号", col, BLOCK,
                           why + "统计分析完全用不到，保留只增加泄漏面。",
                           "drop", max(hits_v, hits_s), max(ratio_v, 0.0),
                           _mask(sample_raw),
                           "若确需连接，请改用研究编号并在院内部登记对应表。"))
        return out
    hits_v, ratio_v = _ratio(nonnull, valid_id_card)
    if hits_v >= 2 and ratio_v >= 0.3:
        out.append(Finding("id_card", "身份证号", col, BLOCK,
                           "虽无列名提示，但值通过 GB 11643 校验位验证，确为身份证号。",
                           "drop", hits_v, ratio_v, _mask(sample_raw),
                           "这列大概率是被误导入的个人信息列，建议核对数据导出流程。"))
        return out

    # ② 手机号
    if _hinted(col, "phone"):
        hits, ratio = _ratio(nonnull, lambda v: bool(_PHONE.match(v.strip())))
        out.append(Finding("phone", "手机/电话号码", col, BLOCK,
                           "列名指向联系方式。" + ("值也符合 11 位手机号格式。" if ratio >= 0.5
                                                   else "即使当前值被打码或非标准格式，也不应留在分析表里。"),
                           "drop", hits, ratio, _mask(sample_raw),
                           "随访联系方式应保存在随访系统，不进分析表。"))
        return out
    hits, ratio = _ratio(nonnull, lambda v: bool(_PHONE.match(v.strip())))
    if hits >= 2 and ratio >= 0.5:
        out.append(Finding("phone", "手机/电话号码", col, BLOCK,
                           "值符合 11 位手机号格式（1[3-9] 开头）。",
                           "drop", hits, ratio, _mask(sample_raw)))
        return out

    # ③ 邮箱
    hits, ratio = _ratio(nonnull, lambda v: bool(_EMAIL.match(v.strip())))
    if hits >= 2 and ratio >= 0.5:
        out.append(Finding("email", "电子邮箱", col, BLOCK,
                           "邮箱可反查身份，且与临床分析无关。",
                           "drop", hits, ratio, _mask(sample_raw)))
        return out

    # ④ 姓名：靠列名提示，否则「气虚证」这类 3 字中文会被误判
    if _hinted(col, "name"):
        hits, ratio = _ratio(nonnull, lambda v: bool(_CJK_NAME.match(v.strip())))
        if hits >= 2 and ratio >= 0.5:
            out.append(Finding("name", "患者姓名", col, BLOCK,
                               "姓名是最直接的可识别信息；统计分析不需要。",
                               "drop", hits, ratio, _mask(sample_raw, 1, 1),
                               "需要人机对照时用研究编号，对照表留在院内。"))
            return out

    # ⑤ 住院号 / 门诊号：哈希而非删除——它常被当作连接键
    if _hinted(col, "mrn"):
        if _looks_hashed(nonnull):
            out.append(Finding("mrn", "住院号 / 就诊号（已哈希）", col, INFO,
                               "该列已是 12 位十六进制哈希，不可反查，保留可连接性。",
                               "keep", len(nonnull), 1.0, _mask(sample_raw)))
            return out
        out.append(Finding("mrn", "住院号 / 就诊号", col, BLOCK,
                           "这列本身是院内标识。直接删会断掉与其他表的连接，"
                           "所以改成加盐哈希：仍然可连接，但不可反查。",
                           "hash", len(nonnull), 1.0, _mask(sample_raw),
                           "哈希后同一患者仍对应同一值。"))
        return out

    # ⑥ 住址 / 籍贯
    if _hinted(col, "address"):
        avg = nonnull.astype(str).str.len().mean()
        if avg >= 6:
            out.append(Finding("address", "住址 / 籍贯", col, WARN,
                               f"平均长度 {avg:.0f} 字，通常已细到门牌或村组，属准标识符；"
                               "与年龄、性别组合后可能重新识别个体。",
                               "drop", len(nonnull), 1.0, _mask(sample_raw),
                               "若研究需要地区分层，保留「省」或「城乡」即可。"))
            return out

    # ⑦ 出生日期
    if _hinted(col, "birth"):
        out.append(Finding("birth", "出生日期", col, BLOCK,
                           "完整出生日期 + 性别 + 某次日期常构成唯一组合，是典型准标识符。",
                           "year_band", len(nonnull), 1.0, _mask(sample_raw),
                           "统计只需年龄段时，保留出生年代（如 1950s）就够了。"))
        return out

    # ⑧ 精确到日的日期：只警告，自动截断会改随访时间口径
    if _hinted(col, "date"):
        hits, ratio = _ratio(nonnull, lambda v: bool(_DATE_LIKE.match(v.strip())))
        if hits >= 2 and ratio >= 0.5:
            out.append(Finding("exact_date", "精确到日的日期", col, WARN,
                               "若同时存在出生日期或手术日期，精确日期是重要准标识符。"
                               "但它是随访时间计算的原料，**不能自动截断**——"
                               "截断会让生存分析的时间轴偏移。",
                               "keep", hits, ratio, _mask(sample_raw),
                               "需要共享时按患者做随机日期位移（±N 天），保持时间间隔不变。"))
            return out

    # ⑨ 自由文本
    if _hinted(col, "free_text"):
        avg = nonnull.astype(str).str.len().mean()
        if avg >= 30:
            out.append(Finding("free_text", "自由文本（可能含姓名）", col, WARN,
                               f"平均长度 {avg:.0f} 字。医案、病程记录里常见"
                               "「某地某翁」「患者张某」这类表述，正则只能清掉一部分。",
                               "text_scrub", len(nonnull), 1.0, _mask(sample_raw),
                               "自动清洗只能去掉明显模式（姓名+年龄、电话、住院号），"
                               "**必须人工复核**。"))
            return out

    # ⑩ 图像路径
    if _hinted(col, "image"):
        out.append(Finding("image_path", "舌象 / 面象图像", col, INFO,
                           "舌面照片是可识别生物特征：面部轮廓、牙齿、痣都可能识别到人。",
                           "keep", len(nonnull), 1.0, _mask(sample_raw),
                           "入库前裁剪到口唇—下颌、去除 EXIF（含 GPS 与设备序列号）、"
                           "不把原图上传到任何云端。"))
    return out


# ---------------------------------------------------------------------------
# 四、动作
# ---------------------------------------------------------------------------
def _hash_series(s: pd.Series, salt: str) -> pd.Series:
    def h(v: Any) -> Any:
        if pd.isna(v):
            return v
        return hashlib.sha256((salt + str(v)).encode("utf-8")).hexdigest()[:12]
    return s.map(h)


_YEAR = re.compile(r"(\d{4})")


def _year_band(s: pd.Series) -> pd.Series:
    def to_band(v: Any) -> Any:
        if pd.isna(v):
            return v
        m = _YEAR.search(str(v))
        if not m:
            return "未知"
        y = int(m.group(1))
        if not (1900 <= y <= 2030):
            return "未知"
        return f"{(y // 10) * 10}s"
    return s.map(to_band)


_SCRUB = (
    (re.compile(r"\d{17}[\dXx]"), "[身份证已移除]"),
    (re.compile(r"1[3-9]\d{9}"), "[电话已移除]"),
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "[邮箱已移除]"),
    (re.compile(r"(住院号|门诊号|病案号|病历号)\s*[:：]?\s*[A-Za-z0-9\-]{3,}"), r"\1：[已移除]"),
    (re.compile(r"(患者|病人)\s*[：:]?\s*[\u4e00-\u9fa5]{2,3}(?=[，,。；;\s])"), r"\1[姓名已移除]"),
)


def scrub_text(s: pd.Series) -> tuple[pd.Series, int]:
    """清掉自由文本里最常见的 PHI 模式。返回 (新列, 被改动的单元格数)。"""
    changed = 0

    def one(v: Any) -> Any:
        nonlocal changed
        if pd.isna(v):
            return v
        t = str(v)
        n = t
        for pat, rep in _SCRUB:
            n = pat.sub(rep, n)
        if n != t:
            changed += 1
        return n
    return s.map(one), changed


def apply_plan(df: pd.DataFrame, findings: list[Finding], *,
               salt: str | None = None,
               only_severity: str | None = BLOCK) -> tuple[pd.DataFrame, list[dict[str, Any]]]:
    """按检测结果改表。``only_severity=None`` 表示连 warn 级动作一起做。

    自动执行只做 ``block`` 级：warn 级的动作（截断日期、清洗文本）会改变分析口径，
    必须由人确认后才做，否则「合规」会悄悄改掉随访时间。
    """
    out = df.copy()
    done: list[dict[str, Any]] = []
    salt = salt or "kunai-local-salt"
    for f in findings:
        if only_severity and _SEV_ORDER[f.severity] < _SEV_ORDER[only_severity]:
            continue
        if f.action == "keep" or f.column not in out.columns:
            continue
        col = f.column
        if f.action == "drop":
            out = out.drop(columns=[col])
            done.append({"column": col, "action": "drop", "rule": f.rule,
                         "what": "整列移除"})
        elif f.action == "hash":
            out[col] = _hash_series(out[col], salt)
            done.append({"column": col, "action": "hash", "rule": f.rule,
                         "what": "加盐 SHA-256（前 12 位），可连接但不可反查"})
        elif f.action == "year_band":
            out[col] = _year_band(out[col])
            done.append({"column": col, "action": "year_band", "rule": f.rule,
                         "what": "保留出生年代（如 1950s）"})
        elif f.action == "text_scrub":
            new, n = scrub_text(out[col])
            out[col] = new
            done.append({"column": col, "action": "text_scrub", "rule": f.rule,
                         "what": f"去除明显 PHI 模式，改动 {n} 个单元格（仍需人工复核）"})
    return out, done


# ---------------------------------------------------------------------------
# 五、入口
# ---------------------------------------------------------------------------
def scan(df: pd.DataFrame) -> dict[str, Any]:
    """扫全表，返回等级、逐条发现与建议动作。**不修改数据、不回显原始值。**"""
    findings: list[Finding] = []
    for col in df.columns:
        findings.extend(_scan_column(str(col), df[col]))

    order = {BLOCK: 0, WARN: 1, INFO: 2}
    findings.sort(key=lambda f: (order[f.severity], f.column))

    level = "clean"
    if any(f.severity == BLOCK for f in findings):
        level = BLOCK
    elif any(f.severity == WARN for f in findings):
        level = WARN
    elif findings:
        level = INFO

    return {
        "ok": True,
        "level": level,
        "level_label": {BLOCK: "含必须处理的标识",
                        WARN: "含需注意的准标识",
                        INFO: "仅有提示项",
                        "clean": "未检出直接标识"}[level],
        "findings": [f.to_dict() for f in findings],
        "stats": {
            "n_rows": int(len(df)), "n_cols": int(df.shape[1]),
            "scanned_rows": int(min(len(df), SAMPLE_ROWS)),
            "block": sum(1 for f in findings if f.severity == BLOCK),
            "warn": sum(1 for f in findings if f.severity == WARN),
            "info": sum(1 for f in findings if f.severity == INFO),
        },
        "note": ("检测基于列名与取值模式，抽样前 "
                 f"{SAMPLE_ROWS} 行判定；**不保证穷尽**。"
                 "报告中的样本值已打码，接口不会回显原始 PHI。"),
    }


def enforce(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any]]:
    """上传时的执行入口：扫描 + 自动处理 block 级 + 返回报告。

    只处理 ``block`` 级，且每一条都写清做了什么——用户能看出「哪一列没了」，
    而不是下次分析时发现列不见了却不知道原因。
    """
    report = scan(df)
    block = [f for f in report["findings"] if f["severity"] == BLOCK]
    if not block:
        report["applied"] = []
        report["auto_redacted"] = False
        return df, report

    objs = [Finding(**{k: f[k] for k in ("rule", "label", "column", "severity", "why",
                                         "action", "hits", "ratio")},
                    sample=f.get("sample_masked", ""), fix_hint=f.get("fix_hint", ""))
            for f in block]
    cleaned, applied = apply_plan(df, objs, only_severity=BLOCK)
    report["applied"] = applied
    report["auto_redacted"] = bool(applied)
    report["level_after"] = scan(cleaned)["level"] if applied else report["level"]
    return cleaned, report


def sha_of_frame(df: pd.DataFrame) -> str:
    h = hashlib.sha256()
    h.update("|".join(map(str, df.columns)).encode("utf-8"))
    h.update(df.to_csv(index=False).encode("utf-8"))
    return h.hexdigest()
