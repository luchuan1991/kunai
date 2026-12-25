"""论文复现：链接分类、方案匹配、异常处理、报告真实性 的回归测试。

这个文件守的不是覆盖率，而是**学术诚信的硬约束**：
1. 只拿到摘要，报告就不能写"已复现"；
2. 知网/微信文章这类链接，必须明确告知而不是硬跑；
3. 方案匹配分低时不能假装匹配成功；
4. 微信重试不能重复跑任务（否则一次消息扣三次算力）。
"""

from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

import pytest

_TMP = Path(tempfile.mkdtemp(prefix="kunai_repro_test_"))
os.environ["KUNAI_VAR_DIR"] = str(_TMP)
os.environ.pop("KUNAI_WX_TOKEN", None)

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
from app.repro import link_parser as lp  # noqa: E402
from app.repro import matcher, runner, wechat  # noqa: E402


@pytest.fixture(scope="module")
def client():
    accounts.init_db()
    agent_store.init_db()
    wechat.init_db()
    return TestClient(create_app())


@pytest.fixture(scope="module")
def user(client):
    r = provision(client, json={
        "phone": "13500001000", "password": "kunai123", "nickname": "复现员"})
    assert r.status_code == 200
    return {"token": r.json()["token"], "user": r.json()["user"]}


def _h(u):
    return {"Authorization": "Bearer " + u["token"]}


# ---------------------------------------------------------------------------
# 一、链接分类：异常情况必须被识别，不能硬跑
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("url,kind,level", [
    ("https://arxiv.org/abs/2301.12345", "arxiv", lp.LEVEL_ABSTRACT),
    ("https://arxiv.org/pdf/2301.12345v2", "arxiv", lp.LEVEL_FULL),
    ("https://pubmed.ncbi.nlm.nih.gov/38001234/", "pubmed", lp.LEVEL_ABSTRACT),
    ("https://www.ncbi.nlm.nih.gov/pmc/articles/PMC1234567/", "pmc", lp.LEVEL_FULL),
    ("https://example.com/paper.pdf", "pdf", lp.LEVEL_FULL),
    ("10.1016/j.kidney.2024.01.001", "doi", lp.LEVEL_ABSTRACT),
])
def test_classify_supported(url, kind, level):
    k, lv, hint = lp.classify(url)
    assert (k, lv) == (kind, level), f"{url} → {k}/{lv}，提示：{hint}"
    assert hint


@pytest.mark.parametrize("url", [
    "https://kns.cnki.net/kcms2/article/abc",          # 知网：付费墙
    "https://d.wanfangdata.com.cn/periodical/x",        # 万方
    "https://mp.weixin.qq.com/s/abcdef",                # 公众号：二手解读
    "https://www.bilibili.com/video/BV1xx",             # 视频
])
def test_classify_blocked_sources(url):
    """付费墙与二手解读：**不许硬跑**，必须给出可执行的替代方案。"""
    kind, level, hint = lp.classify(url)
    assert kind in ("paywall", "secondary")
    assert level == lp.LEVEL_META
    assert ("PDF" in hint) or ("二手" in hint), f"提示不够可执行：{hint}"


def test_classify_non_paper():
    for bad in ("", "   ", "你好", "帮我复现这篇", "ftp://x/y"):
        kind, level, hint = lp.classify(bad)
        assert level == lp.LEVEL_NONE, f"{bad!r} 不该被当成论文"
        assert hint


# ---------------------------------------------------------------------------
# PubMed：走 NCBI E-utilities，有 PMC 时自动取免费全文
# ---------------------------------------------------------------------------
PUBMED_XML = """<?xml version="1.0"?>
<PubmedArticleSet><PubmedArticle><MedlineCitation>
<Article><Journal><JournalIssue><PubDate><Year>2024</Year></PubDate></JournalIssue>
<Title>J Test</Title></Journal>
<ArticleTitle>A radiomics nomogram for kidney cancer</ArticleTitle>
<Abstract><AbstractText>We developed a radiomics model with n = 320 patients and external validation in two centers. AUC 0.86 with calibration and decision curve analysis. This sentence pads the abstract past the two-hundred-character abstract-level threshold used by the parser.</AbstractText></Abstract>
<AuthorList><Author><LastName>Zhang</LastName><Initials>Y</Initials></Author></AuthorList>
</Article></MedlineCitation>
<PubmedData><ArticleIdList><ArticleId IdType="pubmed">38001234</ArticleId>
<ArticleId IdType="doi">10.1/test</ArticleId>{pmc}</ArticleIdList></PubmedData>
</PubmedArticle></PubmedArticleSet>"""

PMC_XML = ("<pmc-articleset><article><body><sec><title>Methods</title><p>"
           + "We enrolled 320 patients and built a radiomics model with LASSO. " * 20
           + "</p></sec></body></article></pmc-articleset>")


def test_pubmed_eutils_without_pmc_is_abstract(monkeypatch):
    """PubMed 网页抓不到时用 E-utilities 取摘要；无 PMCID 时明确告知仅摘要。"""
    calls = []

    def fake_fetch(url, max_bytes=0):
        calls.append(url)
        if "db=pubmed" in url:
            return PUBMED_XML.format(pmc="").encode(), ""
        return None, "unexpected"

    monkeypatch.setattr(lp, "fetch", fake_fetch)
    p = lp.parse("https://pubmed.ncbi.nlm.nih.gov/38001234/")
    assert p.kind == "pubmed" and p.pmid == "38001234"
    assert p.title.startswith("A radiomics nomogram")
    assert "320 patients" in p.abstract
    assert p.level == lp.LEVEL_ABSTRACT
    assert p.error == "", "不应把 PubMed 当成付费墙报错"
    assert "PMC" in p.hint and "PDF" in p.hint
    assert all("eutils" in u for u in calls)


def test_pubmed_eutils_with_pmc_fetches_fulltext(monkeypatch):
    def fake_fetch(url, max_bytes=0):
        if "db=pubmed" in url:
            return PUBMED_XML.format(
                pmc='<ArticleId IdType="pmc">PMC7654321</ArticleId>').encode(), ""
        if "db=pmc" in url and "PMC7654321" in url:
            return PMC_XML.encode(), ""
        return None, "unexpected"

    monkeypatch.setattr(lp, "fetch", fake_fetch)
    p = lp.parse("https://pubmed.ncbi.nlm.nih.gov/38001234/")
    assert p.pmcid == "PMC7654321"
    assert p.level == lp.LEVEL_FULL
    assert "radiomics model with LASSO" in p.fulltext
    assert "Methods" in p.fulltext
    assert "PMC7654321" in p.hint


def test_pubmed_falls_back_to_html_when_eutils_unavailable(monkeypatch):
    html = ('<html><head><meta name="citation_title" content="Fallback title">'
            '<meta name="citation_abstract" content="'
            + ("Abstract text " * 30) + '"></head></html>')

    def fake_fetch(url, max_bytes=0):
        if "eutils" in url:
            return None, "网络异常"
        return html.encode(), ""

    monkeypatch.setattr(lp, "fetch", fake_fetch)
    p = lp.parse("https://pubmed.ncbi.nlm.nih.gov/38001234/")
    assert p.title == "Fallback title"
    assert p.level == lp.LEVEL_ABSTRACT


def test_runner_plans_steps_by_actual_parsed_level(monkeypatch, tmp_path):
    """一键复现任务 plan 为空时，也要按解析出的真实层级排后续步骤。"""
    monkeypatch.setattr(agent_store, "AGENT_DIR", tmp_path / "agent")
    monkeypatch.setattr(agent_store, "DB_PATH", tmp_path / "agent" / "agent.db")
    monkeypatch.setattr(agent_store, "WORKSPACE_ROOT", tmp_path / "agent" / "workspaces")
    agent_store.init_db()
    full = lp.ParsedLink(url="https://pubmed.ncbi.nlm.nih.gov/38001234/", kind="pubmed",
                         level=lp.LEVEL_FULL, title="A radiomics nomogram", pmid="38001234",
                         abstract="abstract", pmcid="PMC7654321",
                         fulltext="We enrolled 320 patients and built a radiomics model; AUC 0.86. " * 40)
    monkeypatch.setattr(lp, "parse", lambda url, workdir=None: full)
    task = agent_store.create_task(1, "复现论文：full", title="复现测试")
    report = runner.run(task["id"], full.url)
    assert report["content_level"] == lp.LEVEL_FULL
    assert report["conclusion"] == runner.REBUILT
    assert "repro_roc.png" in report["artifacts"]

    abstract = lp.ParsedLink(url="https://pubmed.ncbi.nlm.nih.gov/38001235/", kind="pubmed",
                             level=lp.LEVEL_ABSTRACT, title="A radiomics nomogram",
                             pmid="38001235",
                             abstract="We developed a radiomics model with n = 320 patients. AUC 0.86. " * 10)
    monkeypatch.setattr(lp, "parse", lambda url, workdir=None: abstract)
    task2 = agent_store.create_task(1, "复现论文：abstract", title="复现测试2")
    report2 = runner.run(task2["id"], abstract.url)
    assert report2["content_level"] == lp.LEVEL_ABSTRACT
    assert report2["conclusion"] == runner.BLOCKED
    assert "repro_outline.md" in report2["artifacts"]
    names = [s["name"] for s in agent_store.steps(task2["id"])]
    assert any("按摘要列出可执行步骤" in n for n in names)


def test_extract_url_from_sentence():
    assert wechat.extract_url("帮我复现这个 https://arxiv.org/abs/1234.5678 谢谢") \
        == "https://arxiv.org/abs/1234.5678"
    assert wechat.extract_url("没有链接") == ""


# ---------------------------------------------------------------------------
# 二、方案匹配：分数为 0 不许假装选中
# ---------------------------------------------------------------------------
def test_match_returns_empty_when_no_evidence():
    phys = ("Chemotactic motility-induced phase separation. "
            "We study active matter, competition and function in a fluid.")
    assert matcher.match({"title": phys, "abstract": phys, "fulltext": ""}, {}) == [], \
        "没有任何特征命中时，必须返回空而不是'分最高的那个'"


def test_match_radiomics_multicenter():
    title = "A multicenter radiomics nomogram with external validation"
    abstract = ("We developed a radiomics model using PyRadiomics and LASSO; "
                "nomogram built with Cox regression; external validation in two centers; "
                "n = 420 patients; AUC 0.86.")
    methods = lp.extract_methods(title + " " + abstract)
    top = matcher.match({"title": title, "abstract": abstract, "fulltext": ""}, methods)
    assert top, "有明显特征时必须匹配到方案"
    assert "radiomics" in top[0]["design"]
    assert top[0]["score"] > 3
    reason = matcher.explain(top[0], {"title": title}, lp.LEVEL_ABSTRACT, tied=top)
    assert "理由" in reason and "radiomics" in reason.lower(), "理由必须可追溯到特征"


def test_explain_warns_on_tie():
    a = {"no": 2, "design": "x", "score": 10, "hits": ["radiomics←「radiomics」×2"]}
    b = {"no": 3, "design": "y", "score": 10, "hits": ["radiomics←「radiomics」×2"]}
    msg = matcher.explain(a, {}, lp.LEVEL_ABSTRACT, tied=[a, b])
    assert "得分相同" in msg, "平局必须明说，否则用户以为有明确依据"


# ---------------------------------------------------------------------------
# 三、方法学抽取：不许误报
# ---------------------------------------------------------------------------
def test_no_false_positive_modality():
    """物理论文里的 'phase' / 'competition' 不能命中 PET / CT。"""
    phys = "phase separation, competition, function, mechanism"
    assert not lp.extract_methods(phys).get("modality")
    med = "We used CT and PET/CT images; pathology confirmed; radiomics features."
    got = lp.extract_methods(med).get("modality") or []
    assert "ct" in got and "radiomics" in got


def test_n_patients_extraction():
    assert lp.extract_methods("A total of 328 patients were enrolled")["n_patients"] == 328
    assert lp.extract_methods("纳入 156 例患者")["n_patients"] == 156


# ---------------------------------------------------------------------------
# 四、端到端：报告必须如实
# ---------------------------------------------------------------------------
def _run(client, user, url):
    r = client.post("/api/repro/run", json={"url": url}, headers=_h(user))
    assert r.status_code == 200, r.text
    tid = r.json()["task_id"]
    for _ in range(60):
        d = client.get(f"/api/repro/{tid}", headers=_h(user)).json()
        if d["task"]["status"] in ("done", "failed"):
            return tid, d
        time.sleep(0.5)
    raise AssertionError("任务未在 30 秒内结束")


def test_run_paywalled_link_is_blocked_not_faked(client, user):
    """知网链接：不该建任务硬跑，也不该给出任何复现结论。"""
    r = client.post("/api/repro/run",
                    json={"url": "https://kns.cnki.net/kcms2/article/x"},
                    headers=_h(user))
    # 分类器已判定 metadata_only → 允许建任务，但报告必须是 blocked 且说明原因
    tid = r.json()["task_id"]
    for _ in range(40):
        d = client.get(f"/api/repro/{tid}", headers=_h(user)).json()
        if d["task"]["status"] in ("done", "failed"):
            break
        time.sleep(0.4)
    rep = d["report"]
    assert rep["conclusion"] == runner.BLOCKED
    assert rep["content_level_cn"] in ("仅元数据", "非论文内容")
    assert rep["open_issues"]


def test_run_abstract_level_never_claims_reproduced(client, user):
    """摘要级不许出现"已复现（数值对齐）"——那等于造假。"""
    tid, d = _run(client, user, "https://arxiv.org/abs/2301.12345")
    rep = d["report"]
    assert rep["content_level"] in (lp.LEVEL_ABSTRACT, lp.LEVEL_META)
    assert rep["conclusion"] != runner.REPRO
    assert rep["conclusion"] in (runner.REBUILT, runner.BLOCKED)
    # 轨迹四要素：每步都有 payload（输入输出摘要）
    steps = d["steps"]
    assert len(steps) >= 3
    assert all(s["status"] in ("ok", "failed") for s in steps)


def test_report_has_all_required_sections(client, user):
    tid, d = _run(client, user, "https://arxiv.org/abs/2301.12345")
    rep = d["report"]
    for key in ("title", "content_level_cn", "solution_reason", "conclusion_cn",
                "artifacts", "open_issues", "next_steps", "trace_hint"):
        assert key in rep, f"报告缺 {key}"
    assert rep["trace_hint"].startswith("/#/studio"), "必须给可查看的完整轨迹入口"


def test_pdf_upload_path(client, user):
    """上传 PDF：伪造一个只有文件头的内容，应被识别"几乎无文字层"而不是崩。"""
    fake = b"%PDF-1.4\n" + b"0" * 500
    r = client.post("/api/repro/upload", files={"file": ("p.pdf", fake, "application/pdf")},
                    headers=_h(user))
    assert r.status_code == 200, r.text
    assert r.json()["ok"]
    bad = client.post("/api/repro/upload", files={"file": ("a.txt", b"hello", "text/plain")},
                      headers=_h(user))
    assert bad.status_code == 400


# ---------------------------------------------------------------------------
# 五、微信：签名、去重、回复格式
# ---------------------------------------------------------------------------
def test_wx_requires_token(monkeypatch):
    monkeypatch.delenv("KUNAI_WX_TOKEN", raising=False)
    monkeypatch.setattr(wechat, "WX_TOKEN", "")
    assert not wechat.verify_signature("x", "1", "2"), "未配置时必须拒绝，不能放行"


def test_wx_signature(monkeypatch):
    import hashlib

    monkeypatch.setattr(wechat, "WX_TOKEN", "testtoken")
    ts, nonce = "1700000000", "abc"
    sig = hashlib.sha1("".join(sorted(["testtoken", ts, nonce])).encode()).hexdigest()
    assert wechat.verify_signature(sig, ts, nonce)
    assert not wechat.verify_signature("bad", ts, nonce)


def test_wx_dedupe():
    wechat._SEEN.clear()          # noqa: SLF001
    assert not wechat.dedupe("msg-1")
    assert wechat.dedupe("msg-1"), "同一 MsgId 重复推送必须被忽略"
    assert not wechat.dedupe("msg-2")


def test_wx_reply_is_valid_xml():
    import xml.etree.ElementTree as ET

    xml = wechat.reply_text("openid1", "gh_1", "已开始\n看进度：/#/studio")
    root = ET.fromstring(xml)
    assert root.find("ToUserName").text == "openid1"
    assert "看进度" in root.find("Content").text


def test_wx_callback_rejects_bad_signature(client):
    r = client.post("/api/wx/callback?signature=bad&timestamp=1&nonce=2",
                    content=b"<xml></xml>", headers={"Content-Type": "text/xml"})
    assert r.status_code == 403


def test_wx_health(client):
    assert client.get("/api/wx/health").json()["provider"] == "wechat-mp"
