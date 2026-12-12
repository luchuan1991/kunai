"""原「缺口复现」13 条并入领域后，必须真的出现在该领域的工作流页里。

为什么需要这一条：能力目录里改了 line，只意味着计数变了；
用户是从「线路页 → 工作流」读的，附录里的命令名一旦写错（比如全角括号），
cmdRow() 会静默跳过，页面看起来「正常」，其实那条实验根本点不到。
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import cap_catalog  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PAGES = (ROOT / "static" / "assets" / "pages.js").read_text(encoding="utf-8")


def _gap_caps():
    cat = cap_catalog.catalog()
    return [c for c in cat["caps"] if c["entry"].startswith(cap_catalog.GAP_ENTRY_PREFIX)]


def _appendix_map() -> dict[str, list[str]]:
    block = re.search(r"const GAP_APPENDIX = \{(.*?)\n\};", PAGES, re.S)
    assert block, "pages.js 里找不到 GAP_APPENDIX"
    out = {}
    for m in re.finditer(r"(\w+): \[(.*?)\]", block.group(1), re.S):
        out[m.group(1)] = re.findall(r"'([^']+)'", m.group(2))
    return out


def test_no_standalone_gap_line():
    cat = cap_catalog.catalog()
    assert "gap" not in {l["key"] for l in cat["lines"]}


def test_gap_caps_are_unique_and_homed():
    caps = _gap_caps()
    assert len(caps) == 13
    assert len({c["entry"] for c in caps}) == 13
    assert all(c["line"] != cap_catalog.GAP_LINE for c in caps)
    # 至少分布到 6 个不同领域，而不是全塞进一条线
    assert len({c["line"] for c in caps}) >= 6


def test_appendix_names_match_real_caps():
    names = {c["name"] for c in _gap_caps()}
    listed = [n for v in _appendix_map().values() for n in v]
    assert listed, "附录是空的"
    missing = [n for n in listed if n not in names]
    assert not missing, f"附录里这些名字对不上能力目录：{missing}"


def test_every_homable_gap_is_in_its_line_appendix():
    """除了「临床统计」线没有工作流页（g13 挂在 #/gap/g13 与方案模板里），其余都要挂上。"""
    by_line: dict[str, list[str]] = {}
    for c in _gap_caps():
        by_line.setdefault(c["line"], []).append(c["name"])
    app = _appendix_map()
    for line, names in by_line.items():
        if line == "stats":
            continue
        assert line in app, f"线路 {line} 有实验但没写附录"
        for n in names:
            assert n in app[line], f"{line} 的附录缺「{n}」"
