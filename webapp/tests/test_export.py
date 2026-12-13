"""受控导出测试：权限边界、导出范围、字段映射、空值、多表组织。

这些用例的共同原则：**用真实数据跑**。导出功能的 bug 几乎都出在
"真实数据的形态和设想不一样"这一处——靶点字段名猜错、医案 86% 证候为空、
药物列混进"水煎服"。用 mock 数据测出来全绿，上线照样错。
"""

from __future__ import annotations

import csv
import io
import os
import sys
import tempfile
from pathlib import Path

WEBAPP = Path(__file__).resolve().parent.parent
REPO = WEBAPP.parent
for p in (str(WEBAPP), str(REPO)):
    if p not in sys.path:
        sys.path.insert(0, p)

try:
    import kunai_runtime  # noqa: F401
except Exception:  # noqa: BLE001
    pass

import pytest  # noqa: E402
from _isolation import provision
from fastapi.testclient import TestClient  # noqa: E402

from app import accounts  # noqa: E402
from app import export_gateway as gw  # noqa: E402
from app.main import create_app  # noqa: E402

_TMP = Path(tempfile.mkdtemp(prefix="kunai_export_test_"))
accounts.ACCOUNTS_DIR = _TMP / "accounts"
accounts.DB_PATH = _TMP / "accounts" / "account.db"
accounts._PHONE_SALT = None


@pytest.fixture(scope="module")
def client():
    """独立账号库：本模块要断言"未登录被拒"，共用库会被别的模块的 cookie 污染。"""
    accounts._PHONE_SALT = None
    accounts.init_db()
    gw.init_db()
    return TestClient(create_app())


def _reg(client, ident: str, nick: str) -> dict:
    r = provision(client, json={
        "email": ident, "password": "kunai123", "nickname": nick})
    assert r.status_code == 200, r.text
    return {"token": r.json()["token"], "user": r.json()["user"]}


def _h(u: dict) -> dict:
    return {"Authorization": "Bearer " + u["token"]}


def _csv_rows(resp) -> list[list[str]]:
    assert resp.status_code == 200, resp.text
    text = resp.content.decode("utf-8-sig")
    return list(csv.reader(io.StringIO(text)))


# ---------------------------------------------------------------------------
# 权限边界
# ---------------------------------------------------------------------------
def test_anonymous_cannot_export():
    """未登录不得导出。浏览可以匿名，下载数据不行。"""
    bare = TestClient(create_app())
    r = bare.post("/api/export", json={"resources": ["case"], "format": "csv"})
    assert r.status_code == 401, r.status_code


def test_anonymous_can_list_resources():
    """资源清单是公开的（前端要据此显示导出按钮），但清单里不含数据。"""
    bare = TestClient(create_app())
    r = bare.get("/api/export/resources")
    assert r.status_code == 200
    body = r.json()
    assert {x["resource"] for x in body["resources"]} == {"formula", "case", "target"}
    assert all("sample" not in x for x in body["resources"])


def test_unknown_resource_rejected(client):
    u = _reg(client, "r1@x.cn", "R1")
    r = client.post("/api/export", json={"resources": ["users"], "format": "csv"},
                    headers=_h(u))
    assert r.status_code == 400
    assert r.json()["detail"]["code"] == "unknown_resource"


def test_sensitive_fields_never_exported(client):
    """任何资源、任何参数下，敏感字段都不能出现在表头里。"""
    u = _reg(client, "r2@x.cn", "R2")
    for res in ("formula", "case"):
        rows = _csv_rows(client.post(
            "/api/export", json={"resources": [res], "format": "csv",
                                 "query": {"fields": ["password_hash", "salt", "user_id"]}},
            headers=_h(u)))
        head = "".join(rows[0])
        for bad in ("password", "salt", "user_id", "phone", "openid", "token"):
            assert bad not in head, f"{res} 表头泄漏了 {bad}：{rows[0]}"


# ---------------------------------------------------------------------------
# 导出范围：禁止整库
# ---------------------------------------------------------------------------
def test_scope_all_rejected(client):
    """scope=all 必须明确拒绝，不能静默按 filtered 处理。"""
    u = _reg(client, "r3@x.cn", "R3")
    r = client.post("/api/export",
                    json={"resources": ["case"], "format": "csv", "query": {"scope": "all"}},
                    headers=_h(u))
    assert r.status_code == 400
    assert r.json()["detail"]["code"] == "scope_not_supported"


def test_no_filter_still_capped(client):
    """无筛选时导出到上限即停，不是整库 50978 行。"""
    u = _reg(client, "r4@x.cn", "R4")
    r = client.post("/api/export", json={"resources": ["case"], "format": "csv"},
                    headers=_h(u))
    rows = _csv_rows(r)
    cap = gw.RESOURCES["case"]["max_rows"]
    assert len(rows) - 1 == cap, f"无筛选应导出 {cap} 行上限，实际 {len(rows) - 1}"
    assert int(r.headers["X-Kunai-Export-Rows"]) == cap


def test_filter_narrows_result(client):
    """筛选真的生效：眩晕的医案数应显著少于上限。"""
    u = _reg(client, "r5@x.cn", "R5")
    r = client.post("/api/export", json={
        "resources": ["case"], "format": "csv", "query": {"disease": "眩晕"}},
        headers=_h(u))
    rows = _csv_rows(r)
    n = len(rows) - 1
    assert 0 < n < gw.RESOURCES["case"]["max_rows"], f"筛选未生效，导出 {n} 行"
    assert all("眩晕" in row[2] for row in rows[1:]), "筛选结果里混入了非眩晕记录"


def test_selected_ids_only(client):
    """按 ID 导出只出这几条，不多不少。"""
    u = _reg(client, "r6@x.cn", "R6")
    r = client.post("/api/export", json={
        "resources": ["case"], "format": "csv", "ids": ["1", "2", "3"]},
        headers=_h(u))
    rows = _csv_rows(r)
    assert len(rows) - 1 == 3
    assert [row[0] for row in rows[1:]] == ["1", "2", "3"]


def test_multi_resource_csv_rejected(client):
    """CSV 装不下一张以上的表，必须明确拒绝而不是只导第一张。"""
    u = _reg(client, "r7@x.cn", "R7")
    r = client.post("/api/export",
                    json={"resources": ["formula", "case"], "format": "csv"},
                    headers=_h(u))
    assert r.status_code == 400
    assert r.json()["detail"]["code"] == "multi_requires_xlsx"


# ---------------------------------------------------------------------------
# 字段映射与数据质量
# ---------------------------------------------------------------------------
def test_formula_headers_and_mapping(client):
    u = _reg(client, "r8@x.cn", "R8")
    rows = _csv_rows(client.post("/api/export", json={
        "resources": ["formula"], "format": "csv", "query": {"q": "逍遥"}},
        headers=_h(u)))
    assert rows[0] == ["方名", "组成药物", "证候", "主治/功效", "出处", "类别", "剂型", "库别"]
    # 组成药物用统一分隔符「；」，且不含空项
    for row in rows[1:]:
        herbs = row[1]
        assert "；；" not in herbs, f"分隔符出现空项：{herbs}"
        assert "; " not in herbs, f"混入了半角分隔符：{herbs}"


def test_case_herbs_noise_removed(client):
    """药物列不得混入"水煎服/日一剂"这类医嘱文本。

    实测医案原文里这类词会被自动切分成"药"，不清理会让配伍统计全错。
    """
    u = _reg(client, "r9@x.cn", "R9")
    rows = _csv_rows(client.post("/api/export", json={
        "resources": ["case"], "format": "csv"}, headers=_h(u)))
    idx = rows[0].index("药物")
    noise = ("水煎服", "日一剂", "分服", "调情志", "宜忌")
    for row in rows[1:]:
        cell = row[idx]
        for bad in noise:
            assert bad not in cell, f"药物列混入医嘱文本「{bad}」：{cell[:80]}"


def test_null_cells_are_empty_not_nan(client):
    """空值必须是空字符串，不能出现 NaN / None / null 字面量。

    这三种字面量进了 CSV，pandas 读出来会把整列变成 object，
    之后做统计时"空"会被当成真实取值。
    """
    u = _reg(client, "r10@x.cn", "R10")
    rows = _csv_rows(client.post("/api/export", json={
        "resources": ["case"], "format": "csv"}, headers=_h(u)))
    for row in rows[1:]:
        for cell in row:
            assert cell.lower() not in ("nan", "none", "null", "nat"), \
                f"空值被写成了字面量：{row}"


def test_target_fields_match_real_output(client):
    """靶点表的字段必须来自真实查询结果，不能有整列为空的假列。

    这条是为一个具体 bug 写的：一开始按 symbol/name 猜字段名，
    导出后七列全空，看起来像"没数据"，实际是字段名不对。
    """
    u = _reg(client, "r11@x.cn", "R11")
    r = client.post("/api/export/preview", json={
        "resources": ["target"], "query": {"disease": "糖尿病肾病"}}, headers=_h(u))
    if r.status_code != 200:
        pytest.skip("靶点需要联网查 Open Targets，当前不可用")
    it = r.json()["resources"][0]
    if it["count"] == 0:
        pytest.skip("Open Targets 未返回结果（可能离线）")
    fill = it["fill"]
    for col in ("基因符号", "Ensembl ID", "关联评分"):
        assert fill.get(col, 0) > 90, f"{col} 非空率只有 {fill.get(col)}%，字段映射可能错了"
    assert it["sample"][0]["基因符号"], "基因符号不应为空"


def test_target_requires_disease(client):
    """靶点是查询结果，不指定疾病就没有导出范围——必须拒绝而不是给空表。"""
    u = _reg(client, "r12@x.cn", "R12")
    r = client.post("/api/export", json={"resources": ["target"], "format": "csv"},
                    headers=_h(u))
    assert r.status_code == 400
    assert r.json()["detail"]["code"] == "need_scope"


# ---------------------------------------------------------------------------
# 多表组织（XLSX）
# ---------------------------------------------------------------------------
def test_xlsx_multi_sheet_with_meta(client):
    """多资源导出 → 每资源一张表 + 一张说明页。"""
    u = _reg(client, "r13@x.cn", "R13")
    r = client.post("/api/export", json={
        "resources": ["formula", "case"], "format": "xlsx",
        "query": {"q": "逍遥"}}, headers=_h(u))
    assert r.status_code == 200
    assert "spreadsheetml" in r.headers["content-type"]
    try:
        from openpyxl import load_workbook
    except ImportError:  # pragma: no cover
        pytest.skip("未安装 openpyxl")
    wb = load_workbook(io.BytesIO(r.content))
    assert wb.sheetnames[0] == "说明", "说明页应排在最前"
    assert "方剂" in wb.sheetnames and "医案" in wb.sheetnames
    meta = [str(c) for row in wb["说明"].iter_rows(values_only=True) for c in row if c]
    joined = " ".join(meta)
    assert "字段口径" in joined
    assert "空值" in joined and "多值字段" in joined
    # 说明页不得把整行数据误写进去（曾经的 bug：把 rows 列表当行数拼进说明）
    assert "[{" not in joined, "说明页混入了原始数据"


def test_xlsx_fill_rate_warns_on_sparse_columns(client):
    """源数据空的列必须在说明页给出非空率与提示。

    医案库 50978 条里证候只有 14% 有值。不写清楚，用户会以为导出坏了。
    """
    u = _reg(client, "r14@x.cn", "R14")
    r = client.post("/api/export", json={
        "resources": ["case"], "format": "xlsx", "query": {"q": "医案"}},
        headers=_h(u))
    assert r.status_code == 200
    try:
        from openpyxl import load_workbook
    except ImportError:  # pragma: no cover
        pytest.skip("未安装 openpyxl")
    wb = load_workbook(io.BytesIO(r.content))
    text = " ".join(str(c) for row in wb["说明"].iter_rows(values_only=True)
                    for c in row if c)
    assert "非空率" in text
    assert "源数据本身有空缺" in text, "稀疏列缺少明确提示"


def test_csv_has_bom_and_rfc5987_filename(client):
    """CSV 带 BOM（Excel 不乱码），中文文件名按 RFC 5987 编码。"""
    u = _reg(client, "r15@x.cn", "R15")
    r = client.post("/api/export", json={"resources": ["case"], "format": "csv",
                                         "ids": ["1"]}, headers=_h(u))
    assert r.content[:3] == b"\xef\xbb\xbf", "缺 UTF-8 BOM，Excel 打开会乱码"
    disp = r.headers["content-disposition"]
    assert "filename*=UTF-8''" in disp, "中文文件名未按 RFC 5987 编码"
    assert 'filename="kunai_export.csv"' in disp, "缺少 ASCII 回退名"


def test_export_is_not_cached(client):
    """导出内容不得进缓存（含隐私数据，缓存到代理上等于泄漏）。"""
    u = _reg(client, "r16@x.cn", "R16")
    r = client.post("/api/export", json={"resources": ["case"], "format": "csv",
                                         "ids": ["1"]}, headers=_h(u))
    assert r.headers.get("cache-control") == "no-store"


# ---------------------------------------------------------------------------
# 审计
# ---------------------------------------------------------------------------
def test_export_is_audited(client):
    u = _reg(client, "r17@x.cn", "R17")
    before = len(client.get("/api/export/logs", headers=_h(u)).json()["logs"])
    client.post("/api/export", json={"resources": ["case"], "format": "csv",
                                     "ids": ["1"]}, headers=_h(u))
    logs = client.get("/api/export/logs", headers=_h(u)).json()["logs"]
    assert len(logs) > before
    assert logs[0]["action"] == "export"
    assert logs[0]["resources"] == "case"
    assert logs[0]["rows"] == 1


def test_denied_export_is_audited(client):
    """被拒的导出也要留痕——否则有人反复试探整库下载时查不到。"""
    u = _reg(client, "r18@x.cn", "R18")
    client.post("/api/export", json={"resources": ["case"], "format": "csv",
                                     "query": {"scope": "all"}}, headers=_h(u))
    logs = client.get("/api/export/logs", headers=_h(u)).json()["logs"]
    assert any(x["action"] == "denied" and x["code"] == "scope_not_supported"
               for x in logs), logs[:3]


def test_user_sees_only_own_logs(client):
    a = _reg(client, "r19@x.cn", "A19")
    b = _reg(client, "r20@x.cn", "B20")
    client.post("/api/export", json={"resources": ["case"], "format": "csv",
                                     "ids": ["1"]}, headers=_h(a))
    logs_b = client.get("/api/export/logs", headers=_h(b)).json()["logs"]
    assert all(x["nickname"] != "A19" for x in logs_b), "普通用户看到了别人的导出记录"


# ---------------------------------------------------------------------------
# 预览
# ---------------------------------------------------------------------------
def test_preview_reports_count_and_headers(client):
    """预览必须能回答"导多少行、叫什么表头"，否则用户只能先导再看。"""
    u = _reg(client, "r21@x.cn", "R21")
    r = client.post("/api/export/preview", json={
        "resources": ["case"], "query": {"disease": "眩晕"}, "ids": []}, headers=_h(u))
    assert r.status_code == 200
    it = r.json()["resources"][0]
    assert it["count"] > 0
    assert it["headers"][:3] == ["医案编号", "标题", "疾病"]
    assert len(it["sample"]) <= 5
    assert set(it["fill"]).issubset(set(it["headers"]))


def test_preview_does_not_write_audit(client):
    """预览不产生文件、不记审计——它会被前端频繁调用，记审计会淹没真实记录。"""
    u = _reg(client, "r22@x.cn", "R22")
    before = len(client.get("/api/export/logs", headers=_h(u)).json()["logs"])
    client.post("/api/export/preview", json={"resources": ["case"], "ids": ["1"]},
                headers=_h(u))
    after = len(client.get("/api/export/logs", headers=_h(u)).json()["logs"])
    assert after == before
