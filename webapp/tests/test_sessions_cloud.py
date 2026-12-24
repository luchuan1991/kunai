"""登录设备上限（每账号 3 台）、设备列表（IP/设备）与科研工作台云端同步（问答 + 任务对话流）。"""
import time

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import accounts, security, studio_cloud
from app.api.account import router as account_router
from app.api.studio_cloud import router as cloud_router


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(accounts, "ACCOUNTS_DIR", tmp_path)
    monkeypatch.setattr(accounts, "DB_PATH", tmp_path / "account.db")
    monkeypatch.setattr(accounts, "_PHONE_SALT", None)
    monkeypatch.setenv("KUNAI_SECURITY", "strict")
    monkeypatch.setenv("KUNAI_REQUIRE_LOGIN", "1")
    monkeypatch.delenv("KUNAI_ADMIN_USERS", raising=False)
    accounts.init_db()
    studio_cloud.init_db()
    app = FastAPI()
    app.middleware("http")(security.guard)
    app.include_router(account_router)
    app.include_router(cloud_router)
    with TestClient(app, client=("127.0.0.1", 12345)) as browser:
        yield browser


def _user(phone="13800002000", password="fixture-password"):
    user = accounts.create_user(phone, "tester", password)
    return user, {"Authorization": "Bearer " + accounts.issue_session(user["id"], "test")}


def test_session_limit_three_devices_kicks_oldest(client):
    user = accounts.create_user("13800002100", "tester", "fixture-password")
    tokens = []
    for i in range(4):
        tokens.append(accounts.issue_session(user["id"], "web", f"10.0.0.{i}", "Mozilla/5.0 (Windows NT 10.0) Chrome/120"))
        time.sleep(0.01)
    # 只保留最新 3 台：最早的那台被强制退出
    assert accounts.resolve_session(tokens[0]) is None
    assert all(accounts.resolve_session(t) is not None for t in tokens[1:])
    rows = accounts.list_sessions(user["id"])
    assert len(rows) == accounts.MAX_SESSIONS == 3
    assert [r["ip"] for r in rows] == ["10.0.0.3", "10.0.0.2", "10.0.0.1"]
    assert all(r["label"] == "Windows · Chrome" for r in rows)
    assert all(len(r["id"]) == 16 for r in rows)


def test_device_label_parses_common_agents():
    assert accounts.device_label("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0) MicroMessenger/8.0") == "iPhone · 微信"
    assert accounts.device_label("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) Version/17.0 Safari/605.1.15") == "macOS · Safari"
    assert accounts.device_label("Mozilla/5.0 (Windows NT 10.0; Win64; x64) Edg/120.0") == "Windows · Edge"
    assert accounts.device_label("Mozilla/5.0 (Linux; Android 14) Chrome/120.0 Mobile") == "Android · Chrome"
    assert accounts.device_label("") == "未知设备"


def test_sessions_api_lists_ip_device_and_revokes(client):
    user, headers = _user("13800002200")
    # 登录接口会记录 IP 与 User-Agent（同一账号再登录两台设备）
    for ua in ("Mozilla/5.0 (Windows NT 10.0) Chrome/120", "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) Safari/605.1"):
        r = client.post("/api/account/login", json={"phone": "13800002200", "password": "fixture-password"},
                        headers={"User-Agent": ua})
        assert r.status_code == 200, r.text
    # 第 4 台设备（最初的 headers 会话 + 两次登录 = 3；再登录一次挤掉最早的）
    r = client.post("/api/account/login", json={"phone": "13800002200", "password": "fixture-password"},
                    headers={"User-Agent": "Mozilla/5.0 (iPhone) MicroMessenger/8.0"})
    assert r.status_code == 200
    token = r.json()["token"]
    h = {"Authorization": "Bearer " + token}
    assert client.get("/api/account/sessions", headers=headers).status_code == 401  # 最早的已被挤下线
    data = client.get("/api/account/sessions", headers=h).json()
    assert data["max"] == 3 and len(data["sessions"]) == 3
    current = [s for s in data["sessions"] if s["current"]]
    assert len(current) == 1 and current[0]["label"] == "iPhone · 微信"
    assert all(s["ip"] == "127.0.0.1" for s in data["sessions"])

    # 让另一台设备下线
    other = next(s for s in data["sessions"] if not s["current"])
    assert client.post(f"/api/account/sessions/{other['id']}/revoke", headers=h).json()["ok"] is True
    left = client.get("/api/account/sessions", headers=h).json()["sessions"]
    assert len(left) == 2 and all(s["id"] != other["id"] for s in left)
    # 不存在的设备 / 非法 id
    assert client.post("/api/account/sessions/" + "0" * 16 + "/revoke", headers=h).status_code == 404
    assert client.post("/api/account/sessions/not-a-hash/revoke", headers=h).status_code == 404
    # 别的账号不能吊销我的设备
    _, other_headers = _user("13800002201")
    mine = next(s for s in left if not s["current"])
    assert client.post(f"/api/account/sessions/{mine['id']}/revoke", headers=other_headers).status_code == 404


def test_qa_history_syncs_to_server_per_user(client):
    user, headers = _user("13800002300")
    conv = {"title": "LASSO 怎么选", "ts": 1700000000, "rows": [
        {"q": "who are you?", "a": "我是助手", "files": ["data.csv"], "ts": 1700000001}]}
    assert client.put("/api/studio/cloud/qa/c1", json=conv, headers=headers).json()["ok"] is True
    assert client.put("/api/studio/cloud/qa-cur", json={"cur": "c1"}, headers=headers).json()["ok"] is True
    got = client.get("/api/studio/cloud/qa", headers=headers).json()
    assert got["cur"] == "c1" and len(got["convs"]) == 1
    assert got["convs"][0]["id"] == "c1" and got["convs"][0]["rows"][0]["a"] == "我是助手"
    assert got["convs"][0]["rows"][0]["files"] == ["data.csv"]

    # 另一台设备（新会话 token）登录同一账号，也能读到同一份历史
    h2 = {"Authorization": "Bearer " + accounts.issue_session(user["id"], "web")}
    assert client.get("/api/studio/cloud/qa", headers=h2).json()["convs"][0]["title"] == "LASSO 怎么选"

    # 别的用户看不到、也删不掉
    _, other = _user("13800002301")
    assert client.get("/api/studio/cloud/qa", headers=other).json()["convs"] == []
    assert client.delete("/api/studio/cloud/qa/c1", headers=other).status_code == 200
    assert len(client.get("/api/studio/cloud/qa", headers=headers).json()["convs"]) == 1

    # 本机历史补传：只补服务器没有的 id
    imported = client.post("/api/studio/cloud/qa/import", headers=headers, json={
        "cur": "c2", "convs": [{"id": "c1", "title": "x", "ts": 1, "rows": [{"q": "a", "a": "b"}]},
                               {"id": "c2", "title": "补传", "ts": 1700000100, "rows": [{"q": "q2", "a": "a2"}]}]}).json()
    assert imported["imported"] == 1
    got = client.get("/api/studio/cloud/qa", headers=headers).json()
    assert got["cur"] == "c2" and {c["id"] for c in got["convs"]} == {"c1", "c2"}

    # 删除当前对话：云端也删，并把 cur 清掉
    client.delete("/api/studio/cloud/qa/c2", headers=headers)
    got = client.get("/api/studio/cloud/qa", headers=headers).json()
    assert [c["id"] for c in got["convs"]] == ["c1"] and got["cur"] == ""

    # 未登录不可读写
    assert client.get("/api/studio/cloud/qa").status_code == 401
    assert client.put("/api/studio/cloud/flows", json={"cur": "", "flows": []}).status_code == 401


def test_task_flows_sync_to_server_per_user(client):
    _, headers = _user("13800002400")
    flows = {"cur": "f1", "flows": [
        {"id": "f1", "title": "生存分析", "ts": 1700000200, "taskIds": ["t1", "t2", "t2"]},
        {"id": "f2", "title": "空对话", "ts": 1700000100, "taskIds": []},
    ]}
    r = client.put("/api/studio/cloud/flows", json=flows, headers=headers).json()
    assert r["ok"] and r["count"] == 1
    got = client.get("/api/studio/cloud/flows", headers=headers).json()
    assert got["cur"] == "f1" and got["flows"] == [
        {"id": "f1", "title": "生存分析", "ts": 1700000200, "taskIds": ["t1", "t2"]}]
    # 别的用户看不到
    _, other = _user("13800002401")
    assert client.get("/api/studio/cloud/flows", headers=other).json()["flows"] == []
