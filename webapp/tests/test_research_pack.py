"""研究方案包（research_pack）的契约测试。

方案包是**交付物**——用户会把它发给导师、附在标书后面、存档。所以它的要求比界面更严：

1. **结构必须完整**：摘要、画像、处理记录、路线、缺口、骨架、溯源、使用说明，缺一节就等于半成品
2. **不得编造**：包里全是占位符，不能出现真实数字或引用（与 manuscript 同一套底线）
3. **层级不能打架**：骨架嵌进方案包后，标题层级必须清楚，不能出现两套「一、二、三」
4. **可核验**：思维链路每条都要带 source
5. **数据不足时明确拒绝**，不返回一份空壳文档
6. **处理记录只照流水写**：没记录的动作不能出现在包里，否则等于替作者编造 Methods
"""
from __future__ import annotations

import re

import pytest
from app import audit_log, manuscript, research_pack
from app.main import app
from fastapi.testclient import TestClient

# 业务逻辑测试，用匿名请求；鉴权中间件由 test_security.py 覆盖（见 conftest._security_mode）
KUNAI_TEST_SECURITY = "off"

client = TestClient(app)


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    """审计是全局副作用：不隔离就会读到仓库里的真实流水，测试结果随开发记录漂移。"""
    monkeypatch.setenv("KUNAI_AUDIT_DIR", str(tmp_path))
    yield tmp_path



def _prof(**kw):
    base = {"rows": 420, "n_cols": 14, "n_numeric": 9, "n_categorical": 4,
            "has_duration": True, "has_event": True}
    base.update(kw)
    return base


# ---------------------------------------------------------------------------
# 一、结构完整性
# ---------------------------------------------------------------------------
def test_pack_has_all_sections() -> None:
    md = research_pack.build(_prof(), data_name="cohort.csv", file_id="abc")["markdown"]
    for h in ("## 〇、一页纸摘要", "## 一、数据画像", "## 二、数据处理记录",
              "## 三、路线候选", "## 四、缺口与补齐路径", "## 五、稿件骨架",
              "## 六、思维链路", "## 七、使用说明"):
        assert h in md, f"缺章节：{h}"


def test_pack_starts_with_h1_title() -> None:
    md = research_pack.build(_prof(), data_name="x.csv")["markdown"]
    assert md.startswith("# 研究方案包 · ")


def test_one_page_summary_has_key_facts() -> None:
    """一页纸摘要必须能独立看懂：数据能做什么、推荐哪条、缺几条。"""
    md = research_pack.build(_prof(), data_name="x.csv")["markdown"]
    seg = md.split("## 一、数据画像")[0]
    assert "推荐路线" in seg
    assert "报告规范" in seg
    assert "主要缺口" in seg
    assert "预计产出" in seg
    assert "数据处理记录" in seg


def test_profile_section_lists_detected_structure() -> None:
    md = research_pack.build(_prof(), data_name="x.csv")["markdown"]
    seg = md.split("## 三、路线候选")[0]
    assert "随访时间列" in seg and "结局事件列" in seg
    assert "420" in seg          # 行数


def test_all_candidate_plans_listed() -> None:
    """每条候选路线都要在文档里出现——只给一条会让用户以为别无选择。"""
    from app import paper_plan

    prof = _prof()
    r = research_pack.build(prof)
    md = r["markdown"]
    expect = paper_plan.plans(prof)
    assert r["stats"]["plans"] == len(expect)
    for p in expect:
        assert p["label"] in md, f"文档里没有这条候选：{p['label']}"
    assert "匹配 " in md


def test_gap_section_has_routes_table() -> None:
    """缺口一节必须给路径表，而不只是结论。"""
    md = research_pack.build(_prof())["markdown"]
    seg = md.split("## 五、稿件骨架")[0]
    assert "判定门槛" in seg
    assert "| 路径 | 做法 | 工作量 | 周期 | 可行性 |" in seg
    assert "改设计" in seg or "多中心协作" in seg


def test_trace_section_has_sources() -> None:
    md = research_pack.build(_prof())["markdown"]
    seg = md.split("## 六、思维链路")[1].split("## 七、使用说明")[0]
    assert "来源：" in seg
    # 至少出现几类真实来源
    assert "app/" in seg or "skills/" in seg


# ---------------------------------------------------------------------------
# 二、不得编造
# ---------------------------------------------------------------------------
def test_pack_has_no_real_numbers() -> None:
    """与 manuscript 同一套底线：除结构编号外不得出现具体研究数值。"""
    suspicious = re.compile(
        r"(?<![\w.])(\d{2,})\s*例|P\s*[=＝]\s*0?\.\d+|AUC\s*(?:为|[:：])?\s*0?\.\d+|\d+\.\d+\s*%"
    )
    md = research_pack.build(_prof(), data_name="x.csv")["markdown"]
    hits = [m.group(0) for m in suspicious.finditer(md)]
    assert hits == [], f"方案包出现疑似真实数字：{hits[:5]}"


def test_pack_has_no_citations() -> None:
    cite = re.compile(r"\([A-Z][A-Za-z]+\s+et\s+al\.?,?\s*\d{4}\)|\[\d{1,3}\]")
    md = research_pack.build(_prof(), data_name="x.csv")["markdown"]
    assert not cite.search(md)


def test_pack_declares_placeholders() -> None:
    r = research_pack.build(_prof())
    assert r["stats"]["placeholders"] >= 40
    assert manuscript.PH in r["markdown"]


def test_pack_disclaimer_present() -> None:
    md = research_pack.build(_prof())["markdown"]
    assert "不含任何数据、结论或参考文献" in md
    assert "学术不端" in md


# ---------------------------------------------------------------------------
# 三、层级不打架
# ---------------------------------------------------------------------------
def test_no_duplicate_h2_numbering() -> None:
    """骨架嵌进方案包后不能出现两套「一、二、三」的二级标题。"""
    md = research_pack.build(_prof())["markdown"]
    h2 = [ln for ln in md.splitlines()
          if ln.startswith("## ") and not ln.startswith("### ")]
    assert len(h2) == 8, f"应恰有 8 个二级标题，实际 {len(h2)}：{h2}"
    assert len(set(h2)) == len(h2), "二级标题有重复"


def test_scaffold_demoted() -> None:
    """骨架的章节必须降级到 #### 层，否则与外层冲突。"""
    md = research_pack.build(_prof())["markdown"]
    assert "#### 一、摘要（四段式）" in md or "#### 二、方法" in md


def test_demote_helper() -> None:
    assert research_pack._demote("## a\n### b\n正文", 2) == "#### a\n##### b\n正文"


# ---------------------------------------------------------------------------
# 六、数据处理记录：只照流水写，不替作者下结论
# ---------------------------------------------------------------------------
def test_audit_section_without_file_id_says_unlinked() -> None:
    """没有 file_id 时不能猜是哪份数据，更不能列出全库事件。"""
    md = research_pack.build(_prof(), data_name="x.csv")["markdown"]
    seg = md.split("## 二、数据处理记录")[1].split("## 三、路线候选")[0]
    assert "没有传入 `file_id`" in seg
    assert "不要凭印象写" in seg
    assert "| 时间 | 事件 | 说明 |" not in seg


def test_audit_section_does_not_leak_other_files() -> None:
    """A 文件的处理记录不能出现在 B 文件的方案包里——那是最严重的一类串档。"""
    audit_log.record("upload", "other-file", "别的数据上传了 900 行",
                     detail={"rows": 900, "cols": 7})
    md = research_pack.build(_prof(), file_id="mine")["markdown"]
    assert "别的数据上传了 900 行" not in md
    assert "900" not in md


def test_audit_section_warns_when_no_deidentify() -> None:
    """有上传、没去标识化时必须给警示，不能默认渲染一段「已脱敏」的模板。"""
    audit_log.record("upload", "clean", "上传 clean.csv", detail={"rows": 120, "cols": 6})
    r = research_pack.build(_prof(), file_id="clean")
    md = r["markdown"]
    assert "没有去标识化动作" in md
    assert "不要写「已去标识化」" in md
    # 反向断言：不能出现只该在真做过脱敏时才有的表述
    assert "处理后的数据不再包含直接标识" not in md
    assert r["stats"]["deidentified"] == 0
    assert r["stats"]["audit_events"] == 1


def test_audit_section_carries_table_and_statement() -> None:
    """真做过脱敏时，表格与可改写进 Methods 的说明都要在包里。"""
    audit_log.record("upload", "phi", "上传 phi.csv", detail={"rows": 240, "cols": 9})
    audit_log.record("deidentify", "phi", "自动脱敏：姓名 整列移除",
                     detail={"applied": [{"column": "姓名", "action": "drop",
                                          "what": "整列移除"}],
                             "level": "block", "level_after": "info"})
    r = research_pack.build(_prof(), file_id="phi")
    md = r["markdown"]
    seg = md.split("## 二、数据处理记录")[1].split("## 三、路线候选")[0]
    assert "| 时间 | 事件 | 说明 |" in seg
    assert "240 行" in seg and "整列移除" in seg
    assert "数据处理说明" in seg
    assert "不能替代伦理批件与知情同意材料" in seg
    assert r["stats"]["deidentified"] == 1
    assert r["stats"]["audit_events"] == 2


def test_audit_block_does_not_create_h2() -> None:
    """记录内部的小标题必须降级，否则方案包多出一个与本节并列的二级标题。"""
    audit_log.record("deidentify", "phi2", "自动脱敏",
                     detail={"applied": [{"column": "住院号", "action": "hash",
                                          "what": "加盐 SHA-256"}], "level": "block"})
    md = research_pack.build(_prof(), file_id="phi2")["markdown"]
    h2 = [ln for ln in md.splitlines() if ln.startswith("## ")]
    assert len(h2) == 8
    assert "#### 数据处理说明（可改写进 Methods）" in md


def test_audit_summary_line_states_zero_deidentify() -> None:
    """摘要行必须把「0 次」写出来，不能让"没记录"读成"已处理"。"""
    audit_log.record("upload", "u1", "上传", detail={"rows": 30})
    md = research_pack.build(_prof(), file_id="u1")["markdown"]
    head = md.split("## 一、数据画像")[0]
    assert "0 次去标识化" in head
    assert "不能声称已做" in head


# ---------------------------------------------------------------------------
# 四、数据不足时的行为
# ---------------------------------------------------------------------------
def test_insufficient_data_rejected() -> None:
    """数据不足以定路线时必须明确拒绝，不能返回空壳文档。"""
    r = research_pack.build({"rows": 10, "n_cols": 2, "n_numeric": 1, "n_categorical": 1})
    assert r["ok"] is False
    assert r["reason"] == "no_plan"
    assert "结局" in r["message"] or "分组" in r["message"]
    assert "markdown" not in r


def test_plan_id_override() -> None:
    """指定 plan_id 时方案包必须以该路线为主，而不是匹配度最高的那条。"""
    r = research_pack.build(_prof(), plan_id="association")
    assert r["plan"]["id"] == "association"
    assert "横断面关联论文" in r["markdown"]


def test_unknown_plan_falls_back_to_top() -> None:
    """未知 plan_id 不应报错崩掉——回退到最高匹配并在文档里体现。"""
    r = research_pack.build(_prof(), plan_id="not-a-plan")
    assert r["ok"] is True
    assert r["plan"]["id"] == research_pack.paper_plan.plans(_prof())[0]["id"]


# ---------------------------------------------------------------------------
# 五、文件名与 API
# ---------------------------------------------------------------------------
def test_filename_contains_label_and_date() -> None:
    r = research_pack.build(_prof())
    fn = r["filename"]
    assert fn.startswith("研究方案包_") and fn.endswith(".md")
    assert re.search(r"_\d{8}\.md$", fn)


def test_filename_strips_slashes() -> None:
    """标签里若有斜杠会破坏下载路径，必须替换。"""
    assert "/" not in research_pack._filename("a/b\\c")


def _upload() -> str:
    import csv
    import io
    import random

    random.seed(13)
    rows = [["age", "sex", "egfr", "alb", "crp", "bmi", "dm", "time", "event"]]
    for _ in range(260):
        rows.append([random.randint(30, 85), random.choice([0, 1]),
                     round(random.uniform(8, 120), 1), round(random.uniform(28, 48), 1),
                     round(random.uniform(0.5, 40), 1), round(random.uniform(17, 32), 1),
                     random.choice([0, 1]), random.randint(1, 60),
                     random.choice([0, 0, 0, 1])])
    buf = io.StringIO()
    csv.writer(buf).writerows(rows)
    r = client.post("/api/workbench/upload",
                    files={"file": ("pack.csv", buf.getvalue().encode(), "text/csv")})
    return r.json()["file_id"]


def test_research_pack_endpoint() -> None:
    fid = _upload()
    r = client.post("/api/workbench/research-pack",
                    json={"file_id": fid, "data_name": "队列随访.csv"})
    assert r.status_code == 200
    d = r.json()
    assert d["ok"] is True
    assert d["filename"].startswith("研究方案包_")
    assert "队列随访.csv" in d["markdown"]
    assert d["stats"]["chars"] > 3000


def test_research_pack_with_plan_id() -> None:
    fid = _upload()
    r = client.post("/api/workbench/research-pack",
                    json={"file_id": fid, "plan_id": "prognosis"})
    assert r.status_code == 200
    assert r.json()["plan"]["id"] == "prognosis"


def test_research_pack_bad_file_404() -> None:
    r = client.post("/api/workbench/research-pack", json={"file_id": "nope"})
    assert r.status_code == 404
