"""技能简介：从 SKILL.md 抽取、空值回填、列表与详情兜底。

为什么单独测：市场里 384 个技能的简介来源五花八门——frontmatter 单行、
块标量、正文第一段；抽错一次就是卡片上显示 ">-" 或一大段安装说明。
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="kunai_summary_test_"))
os.environ["KUNAI_VAR_DIR"] = str(_TMP)
os.environ.setdefault("KUNAI_SANDBOX", "local")

WEBAPP = Path(__file__).resolve().parent.parent
if str(WEBAPP) not in sys.path:
    sys.path.insert(0, str(WEBAPP))

from app import accounts  # noqa: E402
from app import skill_market as mk  # noqa: E402

MD = """---
name: demo-skill
description: 一句话说清这个技能做什么。
---

# Demo

正文。
"""

MD_BLOCK = """---
name: demo-block
description: >-
  块标量写的简介，
  会被合并成一行。
---
"""

MD_BODY = """---
name: demo-body
---

# 标题

把报告逐段改写，锁住数值与引用，**每段减字不超过 3%**。

## 安装

pip install x
"""


def setup_module():
    from _isolation import isolate

    isolate(_TMP)
    accounts.init_db()
    mk.init_db()


def test_frontmatter_description():
    assert mk.summary_from_text(MD) == "一句话说清这个技能做什么。"


def test_block_scalar_is_joined():
    got = mk.summary_from_text(MD_BLOCK)
    assert got == "块标量写的简介， 会被合并成一行。" or got == "块标量写的简介，会被合并成一行。"


def test_body_fallback_strips_markdown():
    got = mk.summary_from_text(MD_BODY)
    assert got.startswith("把报告逐段改写")
    assert "**" not in got and "3%" in got
    assert "pip install" not in got, "正文第一段就够，不要退到安装说明"


def test_empty_when_nothing_readable():
    assert mk.summary_from_text("") == ""
    assert mk.summary_from_text("---\nname: x\n---\n") == ""


def test_summary_for_reads_disk(tmp_path, monkeypatch):
    p = tmp_path / "SKILL.md"
    p.write_text(MD, encoding="utf-8")
    monkeypatch.setattr(mk, "md_path", lambda name: p)
    mk._SUMMARY_CACHE.clear()
    assert mk.summary_for("whatever") == "一句话说清这个技能做什么。"


def test_backfill_fills_empty_and_keeps_existing(tmp_path, monkeypatch):
    p = tmp_path / "SKILL.md"
    p.write_text(MD_BODY, encoding="utf-8")
    monkeypatch.setattr(mk, "md_path", lambda name: p)
    mk._SUMMARY_CACHE.clear()

    mk.register("s-empty", "空简介", "", status="approved")
    mk.register("s-keep", "已有简介", "作者写的简介，不要覆盖", status="approved")

    r = mk.backfill_summaries()
    assert r["filled"] >= 1
    assert mk.get("s-empty")["description"].startswith("把报告逐段改写")
    assert mk.get("s-keep")["description"] == "作者写的简介，不要覆盖"

    rows = {x["name"]: x for x in mk.list_skills(status="all")["rows"]}
    assert rows["s-empty"]["description"]
