"""研究画像 / 论文推送 / 一键复现 的回归测试。

守的四条硬约束（每条都对应一次真实踩坑）：
1. 关键词**恰好 5 个**，去重但**不静默丢弃**（要说清哪个和哪个重复了）；
2. 论文按 DOI→PMID→标题+年 去重，同一篇不会推两次；
3. 推送开关与每日上限**必须真的拦住**（`force` 也不该突破上限）；
4. 复现失败要有**分类错误码 + 可执行建议**，不是一句"失败"。
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import pytest

_TMP = Path(tempfile.mkdtemp(prefix="kunai_feed_test_"))
os.environ["KUNAI_VAR_DIR"] = str(_TMP)
os.environ.pop("KUNAI_REQUIRE_LOGIN", None)

WEBAPP = Path(__file__).resolve().parent.parent
REPO = WEBAPP.parent
for p in (str(WEBAPP), str(REPO)):
    if p not in sys.path:
        sys.path.insert(0, p)
try:
    import kunai_runtime  # noqa: F401
except Exception:  # noqa: BLE001
    pass

from _isolation import provision
from fastapi.testclient import TestClient  # noqa: E402

from app import config as _cfg  # noqa: E402

_cfg.VAR_DIR = _TMP
_cfg.UPLOADS_DIR = _TMP / "uploads"
_cfg.ANALYSIS_DIR = _TMP / "analysis"
_cfg.PROJECTS_DIR = _TMP / "projects"

from app import accounts, agent_store  # noqa: E402

accounts.ACCOUNTS_DIR = _TMP / "accounts"
accounts.DB_PATH = _TMP / "accounts" / "account.db"
accounts._PHONE_SALT = None
agent_store.AGENT_DIR = _TMP / "agent"
agent_store.DB_PATH = _TMP / "agent" / "agent.db"
agent_store.WORKSPACE_ROOT = _TMP / "agent" / "workspaces"

from app.main import create_app  # noqa: E402
from app import feed, feed_service as fs  # noqa: E402


@pytest.fixture(scope="module")
def client():
    accounts.init_db()
    agent_store.init_db()
    feed.init_db()
    return TestClient(create_app())


def _reg(client, **kw):
    body = {"password": "kunai123", "nickname": "T"}
    body.update(kw)
    r = provision(client, json=body)
    assert r.status_code == 200, r.text
    return {"token": r.json()["token"], "user": r.json()["user"]}


def _h(u):
    return {"Authorization": "Bearer " + u["token"]}


# ---------------------------------------------------------------------------
# 一、注册：手机号与邮箱两种方式
# ---------------------------------------------------------------------------
def test_register_by_email(client):
    u = _reg(client, email="doc1@hospital.cn")
    assert u["user"]["email"].startswith("d***@"), "邮箱要脱敏展示"
    assert u["user"]["phone_tail"] == ""
    # 邮箱能登录
    r = client.post("/api/account/login",
                    json={"phone": "doc1@hospital.cn", "password": "kunai123"})
    assert r.status_code == 200


def test_register_by_phone(client):
    u = _reg(client, phone="13500009001")
    assert u["user"]["phone_tail"] == "9001"
    r = client.post("/api/account/login",
                    json={"phone": "13500009001", "password": "kunai123"})
    assert r.status_code == 200


def test_register_duplicate_email_rejected(client):
    _reg(client, email="dup@x.cn")
    r = provision(client, json={
        "email": "DUP@x.cn", "password": "kunai123"})     # 大小写不同也算同一邮箱
    assert r.status_code == 400
    assert "已注册" in r.json()["detail"]


def test_register_second_identity_on_same_account(client):
    """同一账号可同时绑手机号与邮箱，两个都能登录。"""
    u = _reg(client, phone="13500009002", email="both@x.cn")
    for ident in ("13500009002", "both@x.cn"):
        r = client.post("/api/account/login",
                        json={"phone": ident, "password": "kunai123"})
        assert r.status_code == 200, f"{ident} 登录失败"


# ---------------------------------------------------------------------------
# 二、关键词：恰好 5 个 + 去重不静默
# ---------------------------------------------------------------------------
def test_keywords_exactly_five(client):
    u = _reg(client, email="kw1@x.cn")
    ok = client.put("/api/profile", json={"keywords": ["影像组学", "透析", "多模态",
                                                       "生存分析", "深度学习"]},
                    headers=_h(u))
    assert ok.status_code == 200
    assert len(ok.json()["keywords"]) == 5
    for bad in (["a", "b", "c", "d"], ["a", "b", "c", "d", "e", "f"]):
        r = client.put("/api/profile", json={"keywords": bad}, headers=_h(u))
        assert r.status_code == 400, f"{len(bad)} 个应被拒"
        assert "5" in r.json()["detail"]


def test_keywords_dedupe_with_note(client):
    """去重要给提示，不能悄悄少一个让用户以为成功了。"""
    u = _reg(client, email="kw2@x.cn")
    # 6 个输入里 3 个是同一个词 → 去重后只剩 4 个，**应当被拒**
    r = client.put("/api/profile", json={
        "keywords": ["Radiomics", " radiomics ", "radiomics", "透析", "生存分析", "多模态"]},
        headers=_h(u))
    assert r.status_code == 400, "去重后不足 5 个必须拒绝"
    assert "重复" in r.json()["detail"], f"错误信息要说明重复原因：{r.json()['detail']}"

    # 给足 5 个不重复的词，同时带一个重复项 → 通过且给出提示
    r2 = client.put("/api/profile", json={
        "keywords": ["Radiomics", "radiomics", "透析", "生存分析", "多模态", "深度学习"]},
        headers=_h(u))
    assert r2.status_code == 200, r2.text
    d = r2.json()
    assert len(d["keywords"]) == 5
    assert any("重复" in n for n in d["notes"]), f"应提示重复：{d['notes']}"


def test_keywords_from_comma_string(client):
    u = _reg(client, email="kw3@x.cn")
    r = client.put("/api/profile", json={"keywords": "影像组学，透析、多模态;生存分析/深度学习"},
                   headers=_h(u))
    assert r.status_code == 200
    assert len(r.json()["keywords"]) == 5


def test_profile_requires_login(client):
    bare = TestClient(create_app())
    assert bare.get("/api/profile").status_code == 401


# ---------------------------------------------------------------------------
# 三、论文去重
# ---------------------------------------------------------------------------
def test_paper_dedupe_by_doi():
    pid1, new1 = feed.upsert_paper({"title": "A study", "doi": "10.1000/xyz", "year": "2026"})
    pid2, new2 = feed.upsert_paper({"title": "A study (different title)", "doi": "10.1000/XYZ",
                                    "year": "2026"})
    assert new1 and not new2
    assert pid1 == pid2, "DOI 相同（大小写不同）必须判为同一篇"


def test_paper_dedupe_by_pmid_and_title():
    p1, _ = feed.upsert_paper({"title": "X1", "pmid": "39000001", "year": "2026"})
    p2, new2 = feed.upsert_paper({"title": "X1 retitled", "pmid": "39000001", "year": "2026"})
    assert p1 == p2 and not new2
    # 无 DOI/PMID 时用标题+年份
    p3, _ = feed.upsert_paper({"title": "Title Only Paper!", "year": "2025"})
    p4, new4 = feed.upsert_paper({"title": "title only paper", "year": "2025"})
    assert p3 == p4 and not new4, "标题规范化后相同（忽略标点大小写）应判重复"
    p5, new5 = feed.upsert_paper({"title": "Title Only Paper!", "year": "2019"})
    assert p5 != p3 and new5, "同标题但年份差很多应是不同论文"


# ---------------------------------------------------------------------------
# 四、推送开关与上限
# ---------------------------------------------------------------------------
def test_push_disabled_blocks(client):
    u = _reg(client, email="push1@x.cn")
    client.put("/api/profile", json={"keywords": ["radiomics", "kidney", "dialysis",
                                                  "survival", "deep learning"]},
               headers=_h(u))
    client.put("/api/profile/push", json={"enabled": False}, headers=_h(u))
    ok, why = feed.push(u["user"]["id"], 1, "radiomics", force=False)
    assert not ok and "关闭" in why


def test_push_daily_cap_not_bypassed_by_force(client):
    """force 只绕过免打扰与开关，**不能绕过每日上限**——
    否则一次手动刷新就把用户淹没（实测推过 16 条）。"""
    u = _reg(client, email="push2@x.cn")
    uid = u["user"]["id"]
    feed.save_settings(uid, daily_cap=2)
    feed.save_profile(uid, ["a1", "a2", "a3", "a4", "a5"])
    for i in range(2):
        pid, _ = feed.upsert_paper({"title": f"cap paper {uid} {i}", "doi": f"10.9/{uid}/{i}"})
        ok, _ = feed.push(uid, pid, "a1", force=True)
        assert ok
    pid3, _ = feed.upsert_paper({"title": f"cap paper {uid} 3", "doi": f"10.9/{uid}/3"})
    ok, why = feed.push(uid, pid3, "a1", force=True)
    assert not ok and "上限" in why


def test_push_same_day_dedupe(client):
    u = _reg(client, email="push3@x.cn")
    uid = u["user"]["id"]
    pid, _ = feed.upsert_paper({"title": f"same day {uid}", "doi": f"10.8/{uid}"})
    ok1, _ = feed.push(uid, pid, "x", force=True)
    ok2, why2 = feed.push(uid, pid, "x", force=True)
    assert ok1 and not ok2
    assert "已推送过" in why2


def test_inbox_and_mark(client):
    u = _reg(client, email="push4@x.cn")
    uid = u["user"]["id"]
    pid, _ = feed.upsert_paper({"title": f"inbox {uid}", "doi": f"10.7/{uid}"})
    feed.push(uid, pid, "t", force=True)
    items = client.get("/api/feed/inbox", headers=_h(u)).json()["items"]
    assert items
    pid_push = items[0]["id"]
    r = client.post(f"/api/feed/{pid_push}/mark", json={"status": "dismissed"},
                    headers=_h(u))
    assert r.status_code == 200
    bad = client.post(f"/api/feed/{pid_push}/mark", json={"status": "hacked"},
                      headers=_h(u))
    assert bad.status_code == 400


# ---------------------------------------------------------------------------
# 五、标签识别
# ---------------------------------------------------------------------------
def test_detect_prefers_profile_keywords():
    """用户自己填的词出现在对话里，就是最强信号——不该让模型再猜。"""
    d = fs.detect_tags("我在做影像组学预测透析通路失功", ["影像组学", "透析", "多模态"])
    assert d["source"] == "profile"
    assert "影像组学" in d["tags"]
    assert d["confidence"] == "high"


def test_detect_lexicon_fallback():
    d = fs.detect_tags("deep learning in lung cancer imaging", [])
    assert d["source"] == "lexicon" and d["tags"]


def test_detect_no_tags_for_irrelevant_chat():
    d = fs.detect_tags("今天天气不错，适合出去走走", [], use_llm=False)
    assert d["tags"] == [] and d["source"] == "none", "无关内容不许硬套标签"


# ---------------------------------------------------------------------------
# 六、一键复现的失败反馈
# ---------------------------------------------------------------------------
def test_oneclick_paywall_gives_actionable_error(client):
    u = _reg(client, email="oc1@x.cn")
    pid, _ = feed.upsert_paper({"title": f"paywalled {u['user']['id']}",
                                "doi": f"10.6/{u['user']['id']}",
                                "url": "https://kns.cnki.net/kcms2/article/x"})
    d = client.post("/api/repro1click/run", json={"paper_id": pid}, headers=_h(u)).json()
    job = d["job"]
    assert job["status"] == "failed"
    assert job["err_code"] == "paywall"
    assert job["err_cn"] and job["err_advice"], "必须同时给中文说明与建议"
    assert not job["retryable"], "付费墙重试没有意义，不该显示重试按钮"


def test_oneclick_not_paper_error(client):
    u = _reg(client, email="oc2@x.cn")
    pid, _ = feed.upsert_paper({"title": f"nopaper {u['user']['id']}",
                                "doi": f"10.5/{u['user']['id']}", "url": "这不是链接"})
    d = client.post("/api/repro1click/run", json={"paper_id": pid}, headers=_h(u)).json()
    assert d["job"]["err_code"] == "not_paper"
    assert d["job"]["err_cn"]


def test_oneclick_requires_login_and_ownership(client):
    bare = TestClient(create_app())
    r = bare.post("/api/repro1click/run", json={"paper_id": 1})
    assert r.status_code == 401
    u = _reg(client, email="oc3@x.cn")
    assert client.get("/api/repro1click/999999", headers=_h(u)).status_code == 404


def test_oneclick_abstract_only_has_dedicated_code(client, monkeypatch):
    """仅有摘要、无免费全文：不显示成笼统的'信息不足'，而是明确状态与补全文建议。"""
    import time

    from app.repro import runner

    u = _reg(client, email="oc5@x.cn")
    pid, _ = feed.upsert_paper({"title": f"abstract only {u['user']['id']}",
                                "doi": f"10.3/{u['user']['id']}",
                                "url": "https://pubmed.ncbi.nlm.nih.gov/38111223/"})
    monkeypatch.setattr(runner, "run", lambda tid, url: {
        "conclusion": runner.BLOCKED, "content_level": "abstract",
        "open_issues": ["只拿到摘要：方法细节、超参数、数据划分均不可见，无法复现具体数值"],
        "blocking_reason": ""})
    job = client.post("/api/repro1click/run", json={"paper_id": pid},
                      headers=_h(u)).json()["job"]
    d = job
    for _ in range(50):
        d = client.get(f"/api/repro1click/{job['id']}", headers=_h(u)).json()["job"]
        if d["status"] in ("done", "failed"):
            break
        time.sleep(0.1)
    assert d["status"] == "failed"
    assert d["err_code"] == "abstract_only"
    assert "摘要" in d["err_cn"]
    assert "PDF" in d["err_advice"]


def test_error_catalog_complete():
    """失败分类必须覆盖常见路径，且每项都有中文与建议。"""
    for code, (cn, retry, advice) in feed.ERROR_CODES.items():
        assert cn and advice, f"{code} 缺中文或建议"
        assert isinstance(retry, bool)


def test_job_and_paper_detail(client):
    u = _reg(client, email="oc4@x.cn")
    pid, _ = feed.upsert_paper({"title": f"detail {u['user']['id']}",
                                "doi": f"10.4/{u['user']['id']}",
                                "url": "https://pubmed.ncbi.nlm.nih.gov/38111222/"})
    job = client.post("/api/repro1click/run", json={"paper_id": pid},
                      headers=_h(u)).json()["job"]
    d = client.get(f"/api/repro1click/{job['id']}", headers=_h(u)).json()
    assert d["ok"] and "error_catalog" in d
    pd = client.get(f"/api/feed/paper/{pid}", headers=_h(u)).json()
    assert pd["paper"]["title"] and pd["can_reproduce"] is True
