"""PHI 脱敏网关 —— 数据上传云端前的最后一道闸。

「全部走云端」的最大风险不在算力，在于**病历原文被传到租来的机器上**。
这个模块负责在上传前把直接标识符洗掉，且保留分析所需的相对时序。

原则
----
1. **只做减法，不做推测**：能确定的标识符一律替换成占位符；
2. **日期偏移而非删除**：同一患者所有日期加同一个随机偏移天数，随访间隔、
   生存分析的时间差全部保住；
3. **映射表只留本地**：``Desensitizer.mapping`` 绝不进 ``runner`` 的上传清单；
4. **高风险未处理即拒绝**：``scan()`` 命中身份证/手机号/住院号且未 scrub 时，
   调用方应直接终止上传。

已知局限（务必配合人工复核）
--------------------------
- 中文姓名识别仅覆盖「姓名：张三」这类带标签的写法，自由文本里的人名**识别不了**，
  生产环境需接 NER（如 UIE / 医疗 BERT）补位；
- 地址只替换到「省市区」层级，门牌号等需另行处理；
- 本模块不处理影像 DICOM 头，请用 ``medtools.dicom2nii`` 的 anonymize 流程。
"""

from __future__ import annotations

import re
from pathlib import Path
from dataclasses import dataclass, field
from datetime import datetime, timedelta

#: 直接标识符规则。顺序有讲究：身份证要在手机号之前，避免 18 位被吃成手机号。
PATTERNS: dict[str, re.Pattern] = {
    "ID": re.compile(r"\b[1-9]\d{5}(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{3}[\dXx]\b"),
    "PHONE": re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)"),
    "EMAIL": re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"),
    "MRN": re.compile(r"(?:住院号|门诊号|病历号|就诊号|登记号)\s*[:：]?\s*([A-Za-z]?\d{4,})"),
    "NAME": re.compile(r"(?:姓名|患者|病人)\s*[:：]?\s*([\u4e00-\u9fa5]{2,4})"),
    # 16-17 位或 19 位，避开 18 位身份证，防止同一串被 ID 和卡号重复计数
    "BANKCARD": re.compile(r"(?<!\d)(?:\d{16,17}|\d{19})(?!\d)"),
}

#: 日期三种常见写法。末尾不允许吞掉后续空格，否则「2023-01-15 入院」会粘成「…08入院」
DATE_RE = re.compile(
    r"(\d{4})\s*[-/年]\s*(\d{1,2})\s*[-/月]\s*(\d{1,2})(?:\s*日)?"
)

PLACEHOLDER = {
    "ID": "[身份证]",
    "PHONE": "[手机号]",
    "EMAIL": "[邮箱]",
    "MRN": "[病历号]",
    "NAME": "[姓名]",
    "BANKCARD": "[卡号]",
}


@dataclass
class ScanReport:
    """脱敏前的风险体检。"""

    hits: dict[str, int] = field(default_factory=dict)

    @property
    def total(self) -> int:
        return sum(self.hits.values())

    @property
    def high_risk(self) -> bool:
        """身份证 / 手机号 / 病历号任一命中即视为高风险。"""
        return any(self.hits.get(k, 0) > 0 for k in ("ID", "PHONE", "MRN"))

    def __str__(self) -> str:
        if not self.hits:
            return "未发现直接标识符"
        detail = "，".join(f"{k}×{v}" for k, v in self.hits.items() if v)
        return f"发现 {self.total} 处：{detail}"


class Desensitizer:
    """文本脱敏器。同一实例内日期偏移量固定，保证相对时序一致。

    Example
    -------
    >>> d = Desensitizer(seed=42)
    >>> clean = d.scrub("姓名：张三，住院号：2023001234，2023-01-15 入院")
    >>> print(clean)
    姓名：[姓名]，住院号：[病历号]，2022-11-08 入院
    >>> d.mapping["offset_days"]      # 偏移量，可还原
    -68
    """

    def __init__(self, seed: int | None = None, shift_days: int | None = None):
        if shift_days is not None:
            self.offset_days = shift_days
        else:
            import random

            rng = random.Random(seed)
            self.offset_days = rng.randint(-365, -30)
        self.mapping: dict = {"offset_days": self.offset_days, "items": {}}

    # ---------------------------------------------------------------- 体检

    def scan(self, text: str) -> ScanReport:
        """只检测、不改写，用于上传前拦截。"""
        hits = {}
        for key, pat in PATTERNS.items():
            n = len(pat.findall(text))
            if n:
                hits[key] = n
        return ScanReport(hits=hits)

    # ---------------------------------------------------------------- 脱敏

    def scrub(self, text: str) -> str:
        """替换直接标识符 + 偏移日期。带字段名的（如「姓名：张三」）只替换值，保留字段结构。"""
        out = text
        for key, pat in PATTERNS.items():

            def _repl(m: re.Match, _k=key) -> str:
                if m.groups():  # 有捕获组：只替换值，保留「住院号：」这类前缀
                    val = m.group(1)
                    self.mapping["items"].setdefault(_k, []).append(val)
                    return m.group(0).replace(val, PLACEHOLDER[_k])
                self.mapping["items"].setdefault(_k, []).append(m.group(0))
                return PLACEHOLDER[_k]

            out = pat.sub(_repl, out)
        out = DATE_RE.sub(self._shift_date, out)
        return out

    def _shift_date(self, m: re.Match) -> str:
        try:
            dt = datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return m.group(0)
        shifted = dt + timedelta(days=self.offset_days)
        return shifted.strftime("%Y-%m-%d")

    # ---------------------------------------------------------------- 守卫

    def guard(self, text: str, *, allow_high_risk: bool = False) -> str:
        """体检 + 脱敏一步到位；高风险未脱敏则抛异常。"""
        report = self.scan(text)
        if report.high_risk and not allow_high_risk:
            raise PermissionError(
                f"检测到高风险标识符（{report}），已阻止上传。"
                "先调用 scrub() 或显式 allow_high_risk=True。"
            )
        return self.scrub(text)


def scrub_file(src, dst, desensitizer: "Desensitizer | None" = None,
               encoding: str = "utf-8") -> int:
    """流式脱敏一个大文件，返回替换命中数。

    GB 级病历表不可能整个读进内存再 regex，所以按行处理。日期偏移与占位符在
    :class:`Desensitizer` 实例上是固定的，逐行处理不会破坏跨行一致性——
    同一天在不同行里会偏移到同一天。

    二进制文件（切片、影像）不要走这里，直接传，它们本身不含可识别文本。
    """
    d = desensitizer or Desensitizer()
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    hits = 0
    with open(src, encoding=encoding, errors="replace", newline="") as fin, \
            open(dst, "w", encoding=encoding, newline="") as fout:
        for line in fin:
            hits += d.scan(line).total
            fout.write(d.scrub(line))
    return hits


def scrub_records(rows: list[dict], text_fields: list[str], seed: int | None = None):
    """批量脱敏一组病历记录，返回 (干净记录, 映射表)。

    >>> rows = [{"note": "患者 13800138000，2023-03-01 复诊"}]
    >>> clean, mp = scrub_records(rows, ["note"])
    """
    d = Desensitizer(seed=seed)
    out = []
    for row in rows:
        new = dict(row)
        for f in text_fields:
            if isinstance(new.get(f), str):
                new[f] = d.scrub(new[f])
        out.append(new)
    return out, d.mapping
