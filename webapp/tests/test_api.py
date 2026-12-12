"""后端 API 冒烟测试。

运行：cd webapp && python -m pytest tests/ -q
（webapp 为独立项目，依赖在 pyproject.toml 中声明；测试经 [tool.pytest.ini_options] pythonpath 定位 app 包）
"""
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health():
    resp = client.get("/api/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert "scripts_dir" in data
    assert "packages_dir" in data


def test_list_scripts():
    resp = client.get("/api/scripts")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] >= 30
    modules = [m["path"] for m in data["modules"]]
    assert "1_clinical_statistics" in modules
    assert "3_deep_learning" in modules


def test_read_script():
    resp = client.get("/api/scripts/1_clinical_statistics/02_hypothesis_test")
    assert resp.status_code == 200
    assert "source" in resp.json()


def test_path_traversal_blocked():
    resp = client.get("/api/scripts/../../README.md")
    assert resp.status_code in (400, 404)


def test_knowledge_outline():
    resp = client.get("/api/knowledge/outline")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 102
    assert len(data["categories"]) == 18
    assert len(data["chapters"]) == 102
    # 每章必须有标题
    assert all(ch["title"] for ch in data["chapters"])


def test_knowledge_chapter():
    resp = client.get("/api/knowledge/chapter/84")
    assert resp.status_code == 200
    data = resp.json()
    assert data["num"] == 84
    assert "三模态" in data["title"]
    assert data["item_count"] >= 5


def test_knowledge_chapter_404():
    resp = client.get("/api/knowledge/chapter/999")
    assert resp.status_code == 404


def test_knowledge_search():
    resp = client.get("/api/knowledge/search", params={"q": "因果"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] >= 5
    assert data["results"][0]["score"] >= data["results"][-1]["score"]


def test_knowledge_graph():
    resp = client.get("/api/knowledge/graph")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["nodes"]) >= 30
    assert len(data["links"]) >= 50
    # 边引用的节点必须存在
    node_ids = {n["id"] for n in data["nodes"]}
    for link in data["links"]:
        assert link["source"] in node_ids
        assert link["target"] in node_ids


def test_knowledge_solution_mapping():
    """``solutions/`` 下每个 ``solN.`` 目录都必须落到某个方法论分类，不能落进「其他」。

    数量**刻意不写死**。历史上这里断言 ``total == 18``，后果有两层：
    1. 目录一变测试就红，但红的原因（编号重排）与真正的缺陷无关，噪声掩盖了信号；
    2. 更糟的是它让人以为"只有 18 条方案"，而 19–40 当时全部落到「其他」桶后
       **在知识图谱里静默消失**（42 个方案只显示 20 个）。

    现在改为**从磁盘推导期望**：磁盘上有几个 solN 目录，图谱里就该有几条。
    谁新加方案却没更新 ``SOLUTION_MAP``，这里会立刻红，而且错误信息直指原因。
    """
    import re
    from pathlib import Path

    sol_root = Path(__file__).resolve().parents[2] / "solutions"
    on_disk = sorted(
        d.name for d in sol_root.iterdir()
        if d.is_dir() and re.match(r"sol\d+\.", d.name)
    )
    assert on_disk, "solutions/ 下没有任何 solN 目录，路径可能不对"

    resp = client.get("/api/knowledge/outline")
    data = resp.json()
    cats = data["categories"]

    # 1) 不允许「其他」兜底——那等于方案被丢弃
    assert not any(c["name"] == "其他" for c in cats), \
        "有方案没归类：请把它们补进 knowledge.SOLUTION_MAP"

    sols = [s for c in cats for s in c.get("solutions", [])]
    total = sum(c.get("solution_count", 0) for c in cats)
    assert total == len(sols), "solution_count 与条目数不一致（统计口径有 bug）"

    # 2) 数量必须与磁盘一致：不漏也不重
    assert total == len(on_disk), \
        f"图谱 {total} 条 vs 磁盘 {len(on_disk)} 个目录；差集通常意味着 SOLUTION_MAP 未覆盖新编号"

    # 3) 每条 dir 真实存在且互不重复
    dirs = [s["dir"] for s in sols]
    assert len(dirs) == len(set(dirs)), "同一目录被重复收录"
    for d in dirs:
        assert (sol_root / d).is_dir(), f"图谱引用了不存在的目录：{d}"

    # 4) 字段完整
    for s in sols:
        assert s["id"] > 0
        assert s.get("title")
        assert s.get("dir")

    # 5) 抽查语义映射：这两个编号曾因映射表未更新而整条失踪
    env = next(c for c in cats if c["name"].startswith("环境健康"))
    assert 24 in [s["id"] for s in env["solutions"]], "sol24（环境暴露轨迹）应归环境健康类"
    llm = next(c for c in cats if c["name"].startswith("LLM"))
    assert 33 in [s["id"] for s in llm["solutions"]], "sol33（临床文本）应归 LLM 类"
