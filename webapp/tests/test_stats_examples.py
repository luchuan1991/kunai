"""临床统计示例数据的契约测试（前后端一致的第一道闸）。

守的是三件事：
1. 每个 ``line == "stats"`` 的入口都登记了示例 —— 新增方法后若忘了配示例，
   页面会退回一排空白下拉，用户以为"这功能坏了"；
2. 示例里的参数名必须真实存在于该入口的 schema —— 拼错一个键，前端会静默忽略；
3. 示例里的列名必须真实存在于所指向的 CSV —— 列名漂移会让"点开即跑"变成 KeyError。

只读文件，不起服务、不跑分析，秒级完成，适合放在 CI。
"""

from __future__ import annotations

import sys

import pandas as pd
import pytest

from app import cap_catalog
from app.config import package_paths
from app.stats_examples import STATS_EXAMPLES

for _p in package_paths():
    if _p not in sys.path:
        sys.path.insert(0, _p)

REPO = cap_catalog.REPO_ROOT


@pytest.fixture(scope="module")
def stats_caps():
    return [c for c in cap_catalog.catalog()["caps"] if c.get("line") == "stats"]


def test_every_stats_cap_has_example(stats_caps):
    missing = [c["entry"] for c in stats_caps if not c.get("example")]
    assert not missing, f"这些入口没有示例数据/参数：{missing}"


def test_example_keys_registered(stats_caps):
    known = {c["entry"] for c in stats_caps}
    extra = sorted(set(STATS_EXAMPLES) - known)
    assert not extra, f"登记了能力目录里不存在的入口：{extra}"


def test_example_params_match_schema(stats_caps):
    bad = []
    for c in stats_caps:
        names = {p["name"] for p in c["params"]}
        for key in (c.get("example") or {}).get("params", {}):
            if key not in names:
                bad.append(f"{c['entry']}: 未知参数 {key}")
    assert not bad, "；".join(bad)


def test_stats_choices_accept_defaults_and_examples(stats_caps):
    for cap in stats_caps:
        params = cap["example"]["params"]
        for field in cap["params"]:
            if field.get("type") != "select":
                continue
            for value in (field.get("default"), params.get(field["name"])):
                if value is not None:
                    assert value in field["choices"], (cap["entry"], field["name"], value)

    batch = next(c for c in stats_caps if c["name"] == "batch")
    missing = next(p for p in batch["params"] if p["name"] == "missing")
    assert set(missing["choices"]) == {"report", "exclude", "as_level"}


def test_example_columns_exist(stats_caps):
    cache: dict[str, set[str]] = {}
    bad = []
    for c in stats_caps:
        ex = c.get("example") or {}
        data = ex.get("data")
        if not data:
            continue
        path = REPO / data
        if not path.exists():
            bad.append(f"{c['entry']}: 数据文件缺失 {data}")
            continue
        if data not in cache:
            cache[data] = set(map(str, pd.read_csv(path, nrows=0, encoding="utf-8-sig").columns))
        cols = cache[data]
        types = {p["name"]: p["type"] for p in c["params"]}
        for key, val in ex["params"].items():
            if types.get(key) == "column" and isinstance(val, str) and val not in cols:
                bad.append(f"{c['entry']}: {key}={val} 不在 {data}")
            elif types.get(key) == "columns" and isinstance(val, list):
                miss = [x for x in val if x not in cols]
                if miss:
                    bad.append(f"{c['entry']}: {key} 缺列 {miss}（{data}）")
    assert not bad, "；".join(bad[:20])


def test_example_data_files_present(stats_caps):
    paths = {(c.get("example") or {}).get("data") for c in stats_caps}
    paths |= {(c.get("example") or {}).get("data2") for c in stats_caps}
    # 参数里直接给的表（三线表 / 森林图 / GBD / 训练-验证）
    for c in stats_caps:
        for key in ("data", "path", "rows", "train", "valid", "matched"):
            v = (c.get("example") or {}).get("params", {}).get(key)
            if isinstance(v, str) and v.startswith("data/"):
                paths.add(v)
    missing = sorted(p for p in paths if p and not (REPO / p).exists())
    assert not missing, f"示例引用的文件不存在：{missing}"


def test_workflow_stages_cover_every_stats_cap(stats_caps):
    """工作流须完整、互斥，不能依赖页面的兜底分组。"""
    import re

    js = (REPO / "webapp" / "static" / "assets" / "pages.js").read_text(encoding="utf-8")
    body = re.search(r"const STATS_STAGES = \[(.*?)\n\];", js, re.S).group(1)
    groups = re.findall(r"names:\s*\[([^\]]+)\]", body)
    assert groups, "没解析到 STATS_STAGES"

    listed: list[str] = []
    for arr in groups:
        listed += [x.strip().strip("'\"") for x in arr.split(",") if x.strip()]
    names = {c["name"] for c in stats_caps}

    dead = sorted(set(listed) - names)
    missing = sorted(names - set(listed))
    dup = sorted({x for x in listed if listed.count(x) > 1})
    assert not dead, f"分组表里有目录里不存在的入口（死键）：{dead}"
    assert not missing, f"这些入口没进左树分组（会掉进额外分组）：{missing}"
    assert not dup, f"同一个入口被分到多个组：{dup}"

