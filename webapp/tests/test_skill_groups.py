"""技能合并：A 档自动、人工合并、列表折叠、拆分恢复。

合并只写映射不删技能，所以测试里要连"拆开以后能不能恢复"一起断——
只测合并的话，回滚路径坏了也发现不了。
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="kunai_groups_test_"))
os.environ["KUNAI_VAR_DIR"] = str(_TMP)
os.environ.setdefault("KUNAI_SANDBOX", "local")

WEBAPP = Path(__file__).resolve().parent.parent
if str(WEBAPP) not in sys.path:
    sys.path.insert(0, str(WEBAPP))

from app import accounts  # noqa: E402
from app import skill_market as mk  # noqa: E402

DESC = "把同一份检测报告按段改写，锁住数值、术语与引用，每段减字不超过 3%。"


def setup_module():
    from _isolation import isolate

    isolate(_TMP)
    accounts.init_db()
    mk.init_db()
    mk._SUMMARY_CACHE.clear()


def _names():
    return {r["name"] for r in mk.list_skills(status="all")["rows"]}


def test_manual_merge_collapses_list():
    mk.register("group-a", "分组 A", "做甲事。", status="approved")
    mk.register("group-b", "分组 B", "做甲事的另一个实现。", status="approved")
    mk.merge_group("group-a", ["group-b"], tier="manual")

    rows = {r["name"]: r for r in mk.list_skills(status="all")["rows"]}
    assert "group-b" not in rows, "成员应被折叠"
    assert rows["group-a"]["variants"][0]["name"] == "group-b"
    assert mk.group_map()["group-b"] == "group-a"


def test_stage_and_installed_skills_remain_accessible():
    names = ["clinical-research-workbench", "clinical-research-stats-workbench", "alternate-skill"]
    for name in names:
        mk.register(name, name, name, status="approved")
    mk.merge_group(names[0], names[1:])
    assert names[1] in _names()
    assert names[2] not in _names()
    mk.mark_installed(24, names[2])
    mine = mk.list_skills(user_id=24)["rows"]
    assert set(names) <= {r["name"] for r in mine}
    assert names[2] not in _names()
    mk.unmerge(names[0])


def test_unmerge_restores_members():
    out = mk.unmerge("group-a")
    assert out["removed"] >= 1
    names = _names()
    assert "group-a" in names and "group-b" in names


def test_auto_merge_only_identical_descriptions():
    mk.register("auto-x", "自动 X", DESC, status="approved")
    mk.register("auto-x-kdense", "自动 X 打包", DESC, status="approved")
    mk.register("auto-y", "自动 Y", "完全不同的另一件事：画柱状图。", status="approved")

    r = mk.auto_merge_duplicates()
    assert r["groups"] >= 1
    gmap = mk.group_map()
    assert gmap.get("auto-x") == "auto-x-kdense" or gmap.get("auto-x-kdense") == "auto-x"
    assert "auto-y" not in gmap, "简介不同不该被自动合并"

    rows = {x["name"]: x for x in mk.list_skills(status="all")["rows"]}
    canon = gmap.get("auto-x") or gmap.get("auto-x-kdense")
    assert len(rows[canon].get("variants", [])) >= 1


def test_merge_requires_existing_skills():
    try:
        mk.merge_group("no-such-one", ["also-missing"])
    except ValueError as exc:
        assert "不存在" in str(exc)
    else:
        raise AssertionError("不存在的技能应该报错")
