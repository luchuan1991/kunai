"""图库示例数据的契约测试：每张卡都得有一份"选中就能出图"的示例。

背景：示例下拉曾经把 ``_data/demo`` 下 31 张表全列出来，柱状图卡片也能选到
manhattan_demo.csv，点运行必然报「找不到列 group」。修法见 ``chart_catalog.demo_plan``。
这里锁住三条，避免以后新增卡片时又退回老样子：

1. 每张落到工作台的卡片都能解析出一份示例表，且文件真实存在；
2. demo 里的角色名必须都是卡片声明过的字段（否则前端没有输入框可填），
   并且这些列名在示例表里真的存在（否则选中即报错）；
3. 启动自检 ``validate()`` 必须为空。

整卡出图（127 张逐个跑命令）太慢，不进单测；那件事交给
``webapp/scripts/audit_fig_demo.py``。
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from app import chart_catalog

REPO = Path(chart_catalog.__file__).resolve().parents[2]
TRIVIAL_VALUES = {"kegg", "go", "mean", "median", "1", "0"}   # 字面值，不是列名


def workbench_charts() -> list[dict]:
    # 工具页卡片由 Pages.tool_* 接管，不读这个下拉；拼图/导出卡不吃数据表
    return [c for c in chart_catalog.CHARTS
            if c.get("ready") and not c.get("tool") and not c.get("no_data")]


def columns_of(ref: str) -> list[str]:
    p = REPO / ref
    if p.suffix.lower() == ".csv":
        return [str(c) for c in pd.read_csv(p, nrows=0, encoding="utf-8-sig").columns]
    return [str(c) for c in pd.read_excel(p, nrows=0).columns]


def test_validate_is_clean():
    assert chart_catalog.validate() == []


@pytest.mark.parametrize("chart", workbench_charts(), ids=lambda c: c["id"])
def test_chart_has_usable_demo(chart):
    plan = chart_catalog.demo_plan(chart["id"])
    assert plan["ref"], f"{chart['id']} 没有可用的示例数据"
    assert (REPO / plan["ref"]).exists(), f"{chart['id']} 的示例文件不存在：{plan['ref']}"


@pytest.mark.parametrize("chart", workbench_charts(), ids=lambda c: c["id"])
def test_demo_fills_match_declared_columns(chart):
    plan = chart_catalog.demo_plan(chart["id"])
    declared = {f["name"]: f for f in chart["fields"]}
    cols = set(columns_of(plan["ref"]))
    for key, val in plan["fills"].items():
        assert key in declared, f"{chart['id']}：demo 里的 {key} 没在 fields 声明，前端无处可填"
        if not isinstance(val, str) or val.lower().endswith((".csv", ".xlsx", ".xls")):
            continue                      # 文件型字段，值本身就是路径
        if declared[key].get("type") in ("text", "int", "float"):
            continue                      # 自由文本，如 "A,A,A,B,B,B"
        if val in TRIVIAL_VALUES or "," in val:
            continue                      # 枚举/字面值
        assert val in cols, f"{chart['id']}：示例表里没有列 {val}（{plan['ref']}）"


def test_demo_plan_unknown_chart():
    plan = chart_catalog.demo_plan("no_such_chart")
    assert plan["ref"] is None and plan["note"]


def test_distinct_gallery_routes():
    ids = [card["id"] for card in chart_catalog.CHARTS]
    assert len(ids) == len(set(ids))


def test_viz_commands_have_local_inputs():
    from app import cap_catalog

    commands = [c for c in cap_catalog.catalog()["caps"] if c["line"] == "viz"]
    assert commands
    for command in commands:
        demo = command["example"]
        params = cap_catalog.coerce(command, demo["params"])
        if demo["data"]:
            assert (REPO / demo["data"]).is_file()
        else:
            paths = params.get("panels") or params["paths"]
            assert paths
            for path in paths.split(",") if isinstance(paths, str) else paths:
                assert (REPO / path).is_file()
        if command["entry"].endswith(":export_figures"):
            assert params["formats"] == "pdf,png"
