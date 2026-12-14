"""GPU 节点：凭据加密、按用户隔离、管理员共享、探活状态、任务指定节点。

共用隔离装置（``_isolation.isolate``）的原因见该文件：账号库是同一份 SQLite，
谁先注册谁是管理员，不隔离就会"单跑绿、合跑红"。
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import pytest

_TMP = Path(tempfile.mkdtemp(prefix="kunai_gpu_test_"))
os.environ["KUNAI_VAR_DIR"] = str(_TMP)
os.environ["KUNAI_SANDBOX"] = "local"
os.environ.pop("KUNAI_REQUIRE_LOGIN", None)
os.environ.pop("KUNAI_ADMIN_USERS", None)

WEBAPP = Path(__file__).resolve().parent.parent
if str(WEBAPP) not in sys.path:
    sys.path.insert(0, str(WEBAPP))

from _isolation import provision
from fastapi.testclient import TestClient  # noqa: E402

from app import config as _cfg  # noqa: E402

_cfg.VAR_DIR = _TMP
_cfg.UPLOADS_DIR = _TMP / "uploads"
_cfg.ANALYSIS_DIR = _TMP / "analysis"
_cfg.PROJECTS_DIR = _TMP / "projects"

from app import accounts as _acc  # noqa: E402
from app import gpu_nodes  # noqa: E402
from app.main import create_app  # noqa: E402

SECRET = "AutoDL-pass-9xQ7"


@pytest.fixture(scope="module")
def client():
    from _isolation import isolate

    isolate(_TMP)
    _acc.init_db()
    gpu_nodes.init_db()
    return TestClient(create_app())


def _reg(client, phone):
    r = provision(client, json={"phone": phone, "password": "kunai123"})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["token"]}, r.json()["user"]["id"]


def _add(client, h, **kw):
    body = {"ssh_command": "ssh -p 41139 root@connect.bjb1.seetacloud.com", "secret": SECRET}
    body.update(kw)
    return client.post("/api/gpu/nodes", json=body, headers=h)


def test_requires_login(client):
    assert TestClient(create_app()).get("/api/gpu/nodes").status_code == 401


def test_create_parses_ssh_command_and_hides_secret(client):
    h, uid = _reg(client, "13700000001")
    r = _add(client, h)
    assert r.status_code == 200, r.text
    body = r.text
    assert SECRET not in body, "接口不能回传密码明文"
    node = r.json()["node"]
    assert node["host"] == "connect.bjb1.seetacloud.com"
    assert node["port"] == 41139 and node["username"] == "root"
    assert node["secret_hint"].endswith("9xQ7")
    assert node["status"] == "unknown"
    with _acc._conn() as conn:  # noqa: SLF001
        enc = conn.execute("SELECT secret_enc FROM gpu_nodes WHERE id=?", (node["id"],)).fetchone()[0]
    assert SECRET not in enc, "库里不能存明文"
    assert gpu_nodes.get(node["id"])["secret_enc"] != SECRET


def test_invalid_input_is_400(client):
    h, _ = _reg(client, "13700000002")
    assert _add(client, h, ssh_command="", host="", port=0, username="").status_code == 400
    assert _add(client, h, host="bad host", port=22).status_code == 400
    assert _add(client, h, host="ok.example.com", port=70000).status_code == 400
    assert _add(client, h, host="ok.example.com", port=22, secret="").status_code == 400
    assert _add(client, h, host="ok.example.com", port=22, auth="telnet").status_code == 400


def test_nodes_are_private_between_users(client):
    h1, _ = _reg(client, "13700000003")
    h2, _ = _reg(client, "13700000004")
    nid = _add(client, h1, host="u1.example.com", port=22, ssh_command="").json()["node"]["id"]

    assert all(n["id"] != nid for n in client.get("/api/gpu/nodes", headers=h2).json()["nodes"])
    assert client.patch(f"/api/gpu/nodes/{nid}", json={"name": "x"}, headers=h2).status_code == 403
    assert client.delete(f"/api/gpu/nodes/{nid}", headers=h2).status_code == 403
    assert client.post(f"/api/gpu/nodes/{nid}/test", headers=h2).status_code == 403


def test_admin_scope_and_shared_node(client):
    h_admin, admin_id = _reg(client, "13700000005")
    _acc.set_role(admin_id, "admin")
    h_user, _ = _reg(client, "13700000006")

    shared = _add(client, h_admin, host="shared.example.com", port=22,
                  ssh_command="", shared=True, name="平台 4090")
    assert shared.status_code == 200, shared.text
    sid = shared.json()["node"]["id"]

    assert client.post("/api/gpu/nodes", json={
        "host": "x.example.com", "secret": SECRET, "shared": True}, headers=h_user
    ).status_code == 403, "普通用户不能建共享节点"

    seen = client.get("/api/gpu/nodes", headers=h_user).json()["nodes"]
    assert any(n["id"] == sid for n in seen), "共享节点应对所有用户可见"
    assert client.patch(f"/api/gpu/nodes/{sid}", json={"name": "y"}, headers=h_user).status_code == 403
    assert client.delete(f"/api/gpu/nodes/{sid}", headers=h_user).status_code == 403

    allrows = client.get("/api/gpu/nodes?scope=all", headers=h_admin).json()["nodes"]
    assert any(r.get("owner_name") == "平台共享" for r in allrows)
    assert client.get("/api/gpu/nodes?scope=all", headers=h_user).json()["scope"] == "mine"


def test_default_is_per_owner(client):
    h, _ = _reg(client, "13700000007")
    a = _add(client, h, host="a.example.com", port=22, ssh_command="",
             is_default=True).json()["node"]
    b = _add(client, h, host="b.example.com", port=22, ssh_command="").json()["node"]
    assert a["is_default"] is True
    client.post(f"/api/gpu/nodes/{b['id']}/default", headers=h)
    rows = {n["id"]: n for n in client.get("/api/gpu/nodes", headers=h).json()["nodes"]}
    assert rows[b["id"]]["is_default"] is True
    assert rows[a["id"]]["is_default"] is False


def test_check_writes_status(client, monkeypatch):
    h, _ = _reg(client, "13700000008")
    nid = _add(client, h, host="probe.example.com", port=22, ssh_command="").json()["node"]["id"]

    class Fake:
        def ready(self):
            return True, "python3 /usr/bin/python3"

    monkeypatch.setattr(gpu_nodes, "runner_for", lambda row: Fake())
    r = client.post(f"/api/gpu/nodes/{nid}/test", headers=h)
    assert r.status_code == 200 and r.json()["ok"] is True
    assert gpu_nodes.get(nid)["status"] == "ok"
    assert "python3" in gpu_nodes.get(nid)["message"]

    class Bad:
        def ready(self):
            return False, "Permission denied (publickey,password)"

    monkeypatch.setattr(gpu_nodes, "runner_for", lambda row: Bad())
    r = client.post(f"/api/gpu/nodes/{nid}/test", headers=h)
    assert r.json()["ok"] is False
    assert gpu_nodes.get(nid)["status"] == "fail"


def test_update_keeps_secret_and_can_rotate(client):
    h, _ = _reg(client, "13700000009")
    node = _add(client, h, host="upd.example.com", port=22, ssh_command="").json()["node"]
    old_enc = gpu_nodes.get(node["id"])["secret_enc"]

    r = client.patch(f"/api/gpu/nodes/{node['id']}", json={"name": "改名了"}, headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["node"]["name"] == "改名了"
    assert gpu_nodes.get(node["id"])["secret_enc"] == old_enc, "留空不应清掉凭据"

    r = client.patch(f"/api/gpu/nodes/{node['id']}", json={"secret": "new-pass-1234"}, headers=h)
    assert r.json()["node"]["secret_hint"].endswith("1234")
    assert gpu_nodes.get(node["id"])["secret_enc"] != old_enc


def test_passphrase_is_encrypted_and_masked(client):
    h, _ = _reg(client, "13700000012")
    node = _add(client, h, host="key.example.com", port=22, ssh_command="",
                auth="key", secret="-----BEGIN OPENSSH PRIVATE KEY-----\nabc\n",
                passphrase="pp-5678").json()["node"]
    assert node["has_passphrase"] is True
    assert node["passphrase_hint"].endswith("5678")
    assert "pp-5678" not in client.get("/api/gpu/nodes", headers=h).text
    row = gpu_nodes.get(node["id"])
    assert "pp-5678" not in (row.get("passphrase_enc") or ""), "口令不能明文落库"


def test_admin_reveal_llm_and_gpu(client):
    h_admin, admin_id = _reg(client, "13700000013")
    _acc.set_role(admin_id, "admin")
    h_user, uid = _reg(client, "13700000014")

    r = client.post("/api/my/llm", json={"provider": "deepseek", "api_key": "sk-reveal-9876ZYXW"},
                    headers=h_user)
    assert r.status_code == 200, r.text

    # 普通用户不能看别人，也打不开管理员接口
    assert client.get(f"/api/admin/console/reveal/llm?uid={uid}&provider=deepseek",
                      headers=h_user).status_code == 403
    got = client.get(f"/api/admin/console/reveal/llm?uid={uid}&provider=deepseek",
                     headers=h_admin)
    assert got.status_code == 200 and got.json()["key"] == "sk-reveal-9876ZYXW"

    node = _add(client, h_user, host="rv.example.com", port=22, ssh_command="",
                auth="key", secret="KEY-CONTENT-xyz", passphrase="pp-4321").json()["node"]
    assert client.get(f"/api/admin/console/reveal/gpu/{node['id']}",
                      headers=h_user).status_code == 403
    rg = client.get(f"/api/admin/console/reveal/gpu/{node['id']}", headers=h_admin)
    assert rg.status_code == 200
    body = rg.json()
    assert body["secret"] == "KEY-CONTENT-xyz" and body["passphrase"] == "pp-4321"
    # 列表接口仍然只有末段
    assert "KEY-CONTENT-xyz" not in client.get("/api/gpu/nodes", headers=h_admin).text


def test_job_can_target_own_node_only(client, tmp_path):
    from app import compute_jobs

    h1, _ = _reg(client, "13700000010")
    h2, uid2 = _reg(client, "13700000011")
    nid = _add(client, h1, host="job.example.com", port=22, ssh_command="").json()["node"]["id"]

    csv = tmp_path / "d.csv"
    csv.write_text("a,b\n1,2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="不属于你"):
        compute_jobs.submit("tabular_ml", file_path=csv, extra_user_id=uid2,
                            dry_run=True, node_id=nid)


def test_edit_node_preserves_owner_and_invalidates_old_check(client, monkeypatch):
    admin, aid = _reg(client, "13700000015")
    _acc.set_role(aid, "admin")
    owner, uid = _reg(client, "13700000016")
    nid = _add(client, owner, is_default=True).json()["node"]["id"]
    path = f"/api/gpu/nodes/{nid}"
    from types import SimpleNamespace

    monkeypatch.setattr(gpu_nodes, "runner_for", lambda row: SimpleNamespace(ready=lambda: (True, "ok")))
    client.post(path + "/test", headers=owner).raise_for_status()
    changed = client.patch(path, headers=admin, json={"name": "renamed", "is_default": False})
    node = changed.json()["node"]
    assert node["owner_id"] == uid and not node["is_default"]
    assert node["status"] == "ok"
    changed = client.patch(path, headers=owner, json={"port": 3000}).json()["node"]
    assert changed["status"] == "unknown" and not changed["last_check_at"] and not changed["message"]
    assert client.patch(path, headers=owner, json={"auth": "key"}).status_code == 400


def test_node_template_upload_and_dry_run(client, tmp_path, monkeypatch):
    import io

    import numpy as np

    from app import compute_jobs

    monkeypatch.setattr(compute_jobs, "JOBS_FILE", tmp_path / "jobs.json")
    headers, _ = _reg(client, "13700000017")
    nid = _add(client, headers).json()["node"]["id"]
    images = io.BytesIO()
    np.savez(images, X=np.ones((4, 1, 8, 8)), y=np.array([0, 1, 0, 1]))
    for tpl, name, data in (("image_classification", "images.npz", images.getvalue()),
                            ("llm_lora", "examples.jsonl", b'{"text":"training example"}\n')):
        upload = client.post("/api/compute/upload", files={"file": (name, data)}, headers=headers)
        upload.raise_for_status()
        response = client.post("/api/compute/jobs", headers=headers, json={
            "template": tpl, "file_id": upload.json()["file_id"], "node_id": nid, "dry_run": True,
        })
        job = response.json()["job"]
        assert (job["status"], job["where"], job["node_id"]) == ("planned", "ssh", nid)
    for bad in ("images.npz", "samples.jsonl", "wrong.csv"):
        response = client.post("/api/compute/upload", files={"file": (bad, b"{}")}, headers=headers)
        assert response.status_code == 400
