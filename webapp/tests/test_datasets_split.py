"""数据集页的「内置库」拆分：外部公开库归公开数据集，本机资产归本地数据库。

拆分规则：agent_catalog.DATABASES 是内置库的唯一清单。数据集页把它拆成两处——
外部公开库进公开数据集分区（kind=preset），PubMed 缓存 / 仓库 data/ / 本地导入的
TCMSP 进本地数据库分区（catalog["local"]）。DATABASES 本身不改，智能体 @ 调用不受影响。
"""
from __future__ import annotations

from app import agent_catalog, datasets_catalog

LOCAL_SLUGS = {"pmid-cache", "kunai-external", "tcmsp"}


def test_every_builtin_db_lands_exactly_once():
    """24 条内置库一条不丢、一条不重：要么在公开分区的 preset 组，要么在 local 列表。"""
    cat = datasets_catalog.catalog()
    preset = [it for it in cat["items"] if it["kind"] == "preset"]
    local = cat["local"]
    ids = [it["id"] for it in preset] + [it["id"] for it in local]

    assert len(ids) == len(set(ids)), "同一条内置库出现了两次"
    assert set(ids) == {d["slug"] for d in agent_catalog.DATABASES}


def test_local_assets_go_to_local_section_only():
    """本机资产只出现在本地数据库分区，不进公开数据集的卡片列表。"""
    cat = datasets_catalog.catalog()
    local_ids = {it["id"] for it in cat["local"]}
    preset_ids = {it["id"] for it in cat["items"] if it["kind"] == "preset"}

    assert local_ids == LOCAL_SLUGS
    assert not (local_ids & preset_ids)
    assert all(it["kind"] == "local" for it in cat["local"])


def test_public_preset_count_matches_kind_count():
    """kinds 里的 preset 计数要等于实际条目数，左侧筛选才不会有空组。"""
    cat = datasets_catalog.catalog()
    kinds = {k["id"]: k for k in cat["kinds"]}
    preset = [it for it in cat["items"] if it["kind"] == "preset"]

    assert "preset" in kinds
    assert kinds["preset"]["count"] == len(preset) > 0
    assert cat["n_total"] == len(cat["items"])
    assert sum(k["count"] for k in cat["kinds"]) == cat["n_total"]


def test_preset_items_are_read_only_and_described():
    """内置库不往 _data/datasets 落位：要标 preset、带位置与获取方式，状态不外乎两种。"""
    cat = datasets_catalog.catalog()
    for it in cat["items"] + cat["local"]:
        if it["kind"] not in ("preset", "local"):
            continue
        assert it["preset"] is True
        assert it["desc"], f"{it['id']} 缺说明"
        assert it["access"], f"{it['id']} 缺获取方式"
        assert it["status"] in ("ready", "pending")
        # 内置库状态来自探测，不是磁盘落位；data 恒为 None
        assert it["data"] is None


def test_local_entries_carry_honest_access_path():
    """本机资产要写清它在哪：缓存目录 / 仓库 data/ / 本地导入，不能含糊成「随平台预装」。"""
    local = {it["id"]: it for it in datasets_catalog.catalog()["local"]}
    assert "var/agent/workspaces" in local["pmid-cache"]["access"]
    assert "data/" in local["kunai-external"]["access"]
    assert "tcmsp_import" in local["tcmsp"]["access"]
