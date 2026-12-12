"""方案编号的三处一致性：目录名、``solutions/_mapping.json``、``knowledge.SOLUTION_MAP``。

为什么值得单开一份测试：这套标号被重编过两次，每次都留下「文件说一套、磁盘是另一套」
的痕迹——最典型的是 ``sol3`` 的注释写着「影像多模态融合」，而磁盘上是瘤内/瘤周对比；
以及 ``sol41``/``sol42`` 目录已经改名，README 标题还写着 ``sol6``/``sol14``。
两者都不会报错，只会在用户点进教程时给出错的方案。

锁六件事：

1. 编号 1–42 连续、唯一（无缺号、无重号）
2. **README 首行的编号 == 目录号**（抓「目录改了、文档没改」）
3. ``SOLUTION_MAP`` 的键集合 == 磁盘编号集合
4. ``SOLUTION_MAP`` 每行注释里的目录名 == 磁盘目录名（注释可被机器核对，才不会漂）
5. ``_mapping.json`` 的条目与磁盘一致，且 ``renamed_from`` 指向真实存在的新目录
6. 别名表的 ``from`` 已不存在、``to`` 存在（重定向不能指向空气）
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SOLUTIONS = ROOT / "solutions"
MAPPING = SOLUTIONS / "_mapping.json"
KNOWLEDGE = ROOT / "webapp" / "app" / "knowledge.py"
ALIAS = ROOT / "webapp" / "content" / "solutions_alias.json"

sys.path.insert(0, str(ROOT / "webapp"))


def _disk() -> dict[int, str]:
    """{编号: 目录名}，目录名含 sol<no>. 前缀。"""
    out: dict[int, str] = {}
    for p in SOLUTIONS.iterdir():
        m = re.match(r"sol(\d+)\.", p.name)
        if p.is_dir() and m:
            out[int(m.group(1))] = p.name
    return out


def _map_from_source() -> dict[int, tuple[str, str]]:
    """从 knowledge.py 源码解析 {编号: (分类变量, 注释里的目录 slug)}。

    解析源码而不是 import：注释里的目录名正是要被核对的东西，import 后注释就丢了。
    """
    text = KNOWLEDGE.read_text(encoding="utf-8")
    start = text.index("SOLUTION_MAP: dict[int, str] = {")
    end = text.index("\n}\n", start)
    out: dict[int, tuple[str, str]] = {}
    for n, cat, slug in re.findall(r"^    (\d+): (_[A-Z]+),\s*# (.+)$",
                                   text[start:end], re.MULTILINE):
        out[int(n)] = (cat, slug.strip())
    return out


# ---------------------------------------------------------------------------
# 一、编号本身
# ---------------------------------------------------------------------------
def test_numbers_are_continuous_and_unique() -> None:
    disk = _disk()
    nums = sorted(disk)
    assert nums == list(range(1, len(nums) + 1)), (
        f"编号不连续或有重号：{nums}")
    assert len(nums) >= 40, f"方案目录太少（{len(nums)}），是不是被误删了"


def test_every_solution_has_readme_with_matching_number() -> None:
    """README 首行写成 `# sol<N>. …`，N 必须与目录号一致。

    sol41/sol42 当年就是这里没跟着改：目录叫 41，README 标题还是「sol6」。
    """
    bad = []
    for no, name in _disk().items():
        readme = SOLUTIONS / name / "README.md"
        if not readme.is_file():
            bad.append(f"{name}: 缺 README.md")
            continue
        first = readme.read_text(encoding="utf-8").splitlines()[0].strip()
        m = re.match(r"^#\s*sol(\d+)\b", first)
        if not m:
            bad.append(f"{name}: 首行不是「# sol<N>. …」（实际：{first[:30]}）")
        elif int(m.group(1)) != no:
            bad.append(f"{name}: README 写的是 sol{m.group(1)}，目录是 sol{no}")
    assert not bad, "；".join(bad)


# ---------------------------------------------------------------------------
# 二、代码里的分类表
# ---------------------------------------------------------------------------
def test_solution_map_covers_disk() -> None:
    src = _map_from_source()
    assert set(src) == set(_disk()), (
        f"SOLUTION_MAP 与磁盘不一致："
        f"多出 {sorted(set(src) - set(_disk()))}，缺 {sorted(set(_disk()) - set(src))}")


def test_solution_map_comments_point_at_real_dirs() -> None:
    """注释里的 slug 必须是磁盘上真实存在的目录名——描述会漂，目录名不会。"""
    disk = {re.sub(r"^sol\d+\.", "", name): no for no, name in _disk().items()}
    bad = []
    for no, (_cat, slug) in _map_from_source().items():
        if disk.get(slug) != no:
            bad.append(f"sol{no}: 注释写 {slug}，磁盘上是 {disk.get(slug) or '（无此 slug）'}")
    assert not bad, "；".join(bad)


def test_solution_map_values_are_known_categories() -> None:
    import app.knowledge as kb   # noqa: F401  (确保可导入)

    allowed = {"_RAD", "_MM", "_ENV", "_STAT", "_LLM"}
    bad = [f"sol{n}: {cat}" for n, (cat, _s) in _map_from_source().items()
           if cat not in allowed]
    assert not bad, f"出现了未定义的分类：{bad}"


# ---------------------------------------------------------------------------
# 三、映射文件
# ---------------------------------------------------------------------------
def test_mapping_file_matches_disk() -> None:
    data = json.loads(MAPPING.read_text(encoding="utf-8"))
    items = {it["no"]: it["dir"] for it in data["items"]}
    assert items == _disk(), "solutions/_mapping.json 与磁盘不一致（重编后忘了更新？）"


def test_mapping_renames_point_at_live_dirs() -> None:
    """41/42 的 renamed_from 必须指向**现已不存在**的旧编号，且新目录在盘上。"""
    data = json.loads(MAPPING.read_text(encoding="utf-8"))
    disk = _disk()
    renames = [it for it in data["items"] if it.get("renamed_from")]
    assert renames, "41/42 的编号变更记录不该消失"
    for it in renames:
        if it["no"] not in disk:
            pytest.fail(f"改名记录里的新编号 {it['no']} 在磁盘上不存在")
        old_no = it["renamed_from"]["from_no"]
        assert old_no != it["no"]
        assert old_no in disk, f"旧编号 {old_no} 应已由别的方案占用（小号留给经典款）"


def test_history_is_marked_not_usable() -> None:
    """旧方案留在 _history 里，但必须写明「别再照着找目录」。"""
    data = json.loads(MAPPING.read_text(encoding="utf-8"))
    hist = data.get("_history") or {}
    assert hist.get("items"), "历史方案不该被直接删掉"
    assert "不要" in (data["_meta"].get("history_note") or ""), "历史段要显式标注不可用"


# ---------------------------------------------------------------------------
# 四、别名重定向
# ---------------------------------------------------------------------------
def test_alias_targets_exist_and_sources_do_not() -> None:
    if not ALIAS.is_file():
        pytest.fail("缺 solutions_alias.json：旧链接会 404")
    data = json.loads(ALIAS.read_text(encoding="utf-8"))
    disk = set(_disk().values())
    for a in data.get("aliases") or []:
        assert a["to"] in disk, f"别名指向不存在的目录：{a['to']}"
        assert a["from"] not in disk, f"别名来源仍存在，说明没真改名：{a['from']}"
        assert a["old_no"] != a["new_no"]


def test_alias_covers_every_rename() -> None:
    """mapping 里记了几个改名，别名表就得有同样多条——两张表不能各说各话。"""
    data = json.loads(MAPPING.read_text(encoding="utf-8"))
    renamed = {it["no"] for it in data["items"] if it.get("renamed_from")}
    aliases = json.loads(ALIAS.read_text(encoding="utf-8")).get("aliases") or []
    assert {a["new_no"] for a in aliases} == renamed
