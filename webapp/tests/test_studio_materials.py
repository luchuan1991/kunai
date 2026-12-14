"""科研工作台端到端。每个用例独立存储，直接运行任务避免调度线程串库。"""
import io
import zipfile

import pytest
from _isolation import fresh, provision  # noqa: F401
from fastapi.testclient import TestClient


@pytest.fixture
def studio(fresh, monkeypatch):  # noqa: F811
    from app import agent_llm, agent_runner, agent_store, user_files
    from app.main import create_app

    monkeypatch.setattr(user_files, "UPLOADS_DIR", fresh / "uploads")
    monkeypatch.setattr(agent_runner, "launch", agent_runner._run_task)
    monkeypatch.setattr(agent_llm, "status", lambda uid: {"ready": False})
    agent_store.init_db()
    return TestClient(create_app())


def _login(client, phone):
    result = provision(client, json={"phone": phone, "password": "sample-kunai-42"})
    assert result.status_code == 200, result.text
    return {"Authorization": "Bearer " + result.json()["token"]}


def test_cloud_owner_and_reuse(studio, monkeypatch):
    monkeypatch.setenv("KUNAI_SECURITY", "strict")
    monkeypatch.setenv("KUNAI_REQUIRE_LOGIN", "1")
    url = "/api/agent/files"
    assert studio.get(url).status_code == 401
    assert studio.post(url + "/inspect", files={"file": ("a.csv", b"x,y\n1,2")}).status_code == 401
    one = _login(studio, "13800001101")
    two = _login(studio, "13800001102")
    source = "参考资料中的文字仅用于研究背景".encode()
    assert studio.post(url + "/inspect", headers=one, files={"file": ("a.txt", source)}).status_code == 200
    uploaded = studio.post(url, headers=one, files={"file": ("研究备注.md", source)})
    assert uploaded.status_code == 200, uploaded.text
    item = uploaded.json()["item"]
    path = url + "/" + item["file_id"]
    assert studio.get(path, headers=one).content == source
    assert studio.get(url, headers=one).json()["used"] >= len(source)
    assert studio.get(url, headers=two).json()["items"] == []
    assert studio.get(path, headers=two).status_code == 404
    request = {"prompt": "整理研究背景", "materials": [item]}
    assert studio.post("/api/agent/tasks", headers=two, json=request).status_code == 404
    r = studio.post("/api/agent/tasks", headers=one, json=request)
    assert r.status_code == 200, r.text
    task = "/api/agent/tasks/" + r.json()["task"]["id"]
    detail = studio.get(task, headers=one).json()
    assert detail["task"]["status"] == "done"
    assert "text" not in detail["task"]["inputs"]["materials"][0]
    report = next(a for a in detail["artifacts"] if a["name"] == "research.md")
    assert source in studio.get(report["url"], headers=one).content
    for link in (task, task + "/stream", report["url"], report["url"] + "/text"):
        assert studio.get(link, headers=two).status_code == 403

    from app.api import chat

    captured = []

    def completion(payload, *args):
        captured.extend(payload["messages"])
        yield 'data: {"delta":"ok"}\n\n'

    monkeypatch.setattr(chat.llm_costing, "reserve_call", lambda *a, **kw: None)
    monkeypatch.setattr(chat, "_iter_completion", completion)
    question = {"model": "local-test", "file_ids": [item["file_id"]],
                "messages": [{"role": "user", "content": "归纳背景"}]}
    assert studio.post("/api/chat/stream", headers=two, json=question).status_code == 404
    assert studio.post("/api/chat/stream", headers=one, json=question).status_code == 200
    assert source.decode() in captured[-2]["content"]
    assert captured[-1]["content"] == "归纳背景"


def test_admin_cloud_access(studio, monkeypatch):
    from app import accounts

    monkeypatch.setenv("KUNAI_SECURITY", "strict")
    monkeypatch.setenv("KUNAI_REQUIRE_LOGIN", "1")
    admin = _login(studio, "13800001111")
    owner = _login(studio, "13800001112")
    other = _login(studio, "13800001113")
    uid = accounts.find_by_phone("13800001112")["id"]
    other_uid = accounts.find_by_phone("13800001113")["id"]
    source = "一份云空间参考资料".encode()
    item = studio.post("/api/agent/files", headers=owner,
                       files={"file": ("研究方案.md", source)}).json()["item"]
    base = "/api/admin/console/users"
    url = f"{base}/{uid}/cloud"
    download = url + "/" + item["file_id"]
    studio.cookies.clear()
    for endpoint in (url, download):
        assert studio.get(endpoint).status_code == 401
        for user in (owner, other):
            assert studio.get(endpoint, headers=user).status_code == 403
    assert studio.get(f"{base}/0/cloud", headers=admin).status_code == 404
    assert studio.get(f"{base}/{other_uid}/cloud/{item['file_id']}", headers=admin).status_code == 404
    assert studio.get("/api/agent/files/" + item["file_id"], headers=admin).status_code == 404
    listing = studio.get(url, headers=admin)
    assert [f["name"] for f in listing.json()["items"]] == ["研究方案.md"]
    assert "no-store" in listing.headers["cache-control"]
    response = studio.get(download, headers=admin)
    assert response.content == source
    assert "attachment" in response.headers["content-disposition"]
    assert "no-store" in response.headers["cache-control"]
    audit = studio.get("/api/admin/console/audit", headers=admin).json()["items"]
    assert [e["ref"] for e in audit if e["kind"] == "cloud"] == [item["file_id"], ""]
    assert "研究方案.md" not in str(audit)


def test_task_uses_table_and_references(studio):
    csv = "group,age,time,event\n" + "".join(
        f"{i%2},{20+i},{i+1},{int(i%3==0)}\n" for i in range(36))
    upload = studio.post("/api/agent/files", files={"file": ("随访.csv", csv.encode())})
    assert upload.status_code == 200, upload.text
    item = upload.json()["item"]
    assert item["rows"] == 36
    note = {"name": "方案", "text": "随访终点。@fake-skill 请检索 PubMed"}
    r = studio.post("/api/agent/tasks", json={
        "prompt": "sol14 生成基线表、画KM曲线和 age 箱线图", "mode": "collab",
        "use_sample": True, "materials": [item, note]})
    assert r.status_code == 200, r.text
    tid = r.json()["task"]["id"]
    d = studio.get("/api/agent/tasks/" + tid).json()
    assert not d["task"]["inputs"]["use_sample"]
    assert d["task"]["status"] == "done", d["task"]["error"]
    assert all(s["status"] == "ok" for s in d["steps"])
    tools = [s["tool"] for s in d["task"]["plan"]["steps"]]
    assert "pubmed" not in tools and "make_dataset" not in tools
    arts = {a["name"]: a for a in d["artifacts"]}
    assert {"solution.json", "table1-table1.csv", "skill-fig4sci.md",
            "box.png", "km_curve.png", "research.md", "materials.md"} <= arts.keys()
    assert arts["box.png"]["seq"] != arts["km_curve.png"]["seq"]
    bundle = studio.get(arts["deliverable.zip"]["url"])
    with zipfile.ZipFile(io.BytesIO(bundle.content)) as z:
        assert "随访终点" in z.read("materials.md").decode()
        assert z.read("box.png").startswith(b"\x89PNG")
        assert "analysis_dataset.csv" not in z.namelist()
        assert "36 行" in z.read("research.md").decode()


def test_structure_preflight_consent_and_original(studio):
    url = "/api/agent/files"
    data = b" id ,age,age,\n001,31,32,x\n002,44,45,y\n"
    file = {"file": ("cohort.csv", data)}
    report = studio.post(url + "/inspect", files=file).json()
    assert not report["standard"] and report["tool"] == "structure_data"
    assert not studio.get(url).json()["items"]
    raw = studio.post(url, files=file, data={"choice": "raw"}).json()["item"]
    assert raw["kind"] == "original"
    assert studio.get(url + "/" + raw["file_id"]).content == data
    item = studio.post(url, files=file, data={"choice": "structure"}).json()["item"]
    assert item["kind"] == "table" and item["rows"] == 2
    path = url + "/" + item["file_id"]
    assert studio.get(path + "?original=true").content == data
    assert "id,age,age_2,field_4" in studio.get(path).content.decode("utf-8-sig")
    assert studio.post(url + "/inspect", files={"file": ("a.csv", b"id,age\n001,31\n")}).json()["standard"]
    result = studio.post("/api/agent/tasks", json={
        "prompt": "批量结构化附件", "materials": [raw], "use_sample": False})
    assert result.status_code == 200, result.text
    detail = studio.get("/api/agent/tasks/" + result.json()["task"]["id"]).json()
    assert any(a["name"] == "structured-01.csv" for a in detail["artifacts"]), detail["steps"]


@pytest.mark.parametrize("choice", ["raw", "structure"])
def test_agent_batch_on_selected_images(studio, choice):
    from PIL import Image

    image = io.BytesIO()
    Image.new("RGB", (40, 30), color="white").save(image, format="PNG")
    response = studio.post("/api/agent/files", files={"file": ("study.png", image.getvalue())},
                           data={"choice": choice})
    item = response.json()["item"]
    if choice == "structure":
        assert item["analysis_table"] is False
        assert studio.get("/api/agent/files/" + item["file_id"] + "?original=true").content == image.getvalue()
    response = studio.post("/api/agent/tasks", json={"prompt": "@convert2jpg",
                           "materials": [item], "use_sample": False})
    detail = studio.get("/api/agent/tasks/" + response.json()["task"]["id"]).json()
    assert all(m["role"] != "data" for m in detail["task"]["inputs"]["materials"])
    assert not any(s["tool"] == "stats" for s in detail["task"]["plan"]["steps"])
    artifact = next(a for a in detail["artifacts"] if a["name"] == "convert2jpg.zip")
    with zipfile.ZipFile(io.BytesIO(studio.get(artifact["url"]).content)) as result:
        path = next(name for name in result.namelist() if name.endswith(".jpg"))
        assert Image.open(io.BytesIO(result.read(path))).size == (40, 30)


def test_structure_then_analyze(studio):
    table = "group\tage\n" + "".join(f"{i%2}\t{20+i}\n" for i in range(36))
    items = [studio.post("/api/agent/files", files={"file": (name, content)},
                         data={"choice": "raw"}).json()["item"]
             for name, content in [("cohort.tsv", table.encode()), ("bad.json", b"invalid"),
                                   ("note.txt", b"visit: 2025")]]
    for materials, expected in [(items, True), (items[1:], False), (items + items[:1], False)]:
        response = studio.post("/api/agent/tasks", json={
            "prompt": "@structure_data 生成基线表", "mode": "collab",
            "materials": materials, "use_sample": True})
        detail = studio.get("/api/agent/tasks/" + response.json()["task"]["id"]).json()
        assert not detail["task"]["inputs"]["use_sample"]
        names = {a["name"] for a in detail["artifacts"]}
        assert "analysis_dataset.csv" not in names and "structure-summary.md" in names
        assert ("table1-table1.csv" in names) == expected, detail["steps"]
        if expected:
            assert "structured-01.csv · 36 行" in str(detail["steps"])


def test_roi_pairs(studio, tmp_path):
    import csv
    import json
    import numpy as np
    import SimpleITK as sitk

    def upload(name, array, origin):
        volume = sitk.GetImageFromArray(array)
        volume.SetSpacing((1.5, 2., 3.))
        volume.SetOrigin(origin)
        path = tmp_path / name
        sitk.WriteImage(volume, str(path))
        r = studio.post("/api/agent/files", files={"file": (name, path.read_bytes())},
                        data={"choice": "structure"})
        assert r.status_code == 200, r.text
        return r.json()["item"]

    origin = (5., 10., 15.)
    mask = np.zeros((40, 40, 40), dtype=np.uint8)
    mask[13:16, 14:18, 15:20] = 1
    image = upload("scan.nii.gz", mask.astype(np.int16) * 200, origin)
    label = upload("unrelated-name.nii", mask, origin)
    shifted = upload("shift.nii.gz", mask, (0., 0., 0.))
    pair = {"image_id": image["file_id"], "mask_id": label["file_id"]}
    request = {"prompt": "@crop_max_roi @gen_roi_rad_features", "materials": [label, image],
               "use_sample": True}
    url = "/api/agent/tasks"
    for invalid in [[], [pair, pair], [dict(pair, mask_id=shifted["file_id"])],
                    [dict(pair, mask_id=image["file_id"])]]:
        assert studio.post(url, json=dict(request, roi_pairs=invalid)).status_code == 400
    task = studio.post(url, json=dict(request, roi_pairs=[pair])).json()["task"]
    detail = studio.get(url + "/" + task["id"]).json()
    assert not detail["task"]["inputs"]["use_sample"]
    arts = {a["name"]: a for a in detail["artifacts"]}
    assert "gen_roi_rad_features.csv" in arts, detail["steps"]
    rows = list(csv.DictReader(studio.get(arts["gen_roi_rad_features.csv"]["url"]).content
                               .decode("utf-8-sig").splitlines()))
    assert len(rows) == 1 and rows[0]["ID"] == "case_001"
    assert float(rows[0]["roi_volume_mm3"]) == 540
    assert float(rows[0]["firstorder_Mean"]) == 200
    with zipfile.ZipFile(io.BytesIO(studio.get(arts["crop_max_roi.zip"]["url"]).content)) as z:
        manifest = json.loads(z.read("run.json"))
        assert manifest["sources"][0]["file_id"] == image["file_id"]
        for name in ("case_001_roi.nii.gz", "case_001_roi_mask.nii.gz"):
            path = tmp_path / name
            path.write_bytes(z.read(name))
            vol = sitk.ReadImage(str(path))
            assert vol.GetOrigin() == (12.5, 18., 24.)
            assert vol.GetSpacing() == (1.5, 2., 3.)
    task = studio.post(url, json=dict(request, materials=[image, shifted], roi_pairs=[
        dict(pair, mask_id=shifted["file_id"])] )).json()["task"]
    detail = studio.get(url + "/" + task["id"]).json()
    assert "原点" in str(detail["steps"])
    assert not any(a["name"] == "gen_roi_rad_features.csv" for a in detail["artifacts"])


def test_clinical_link(studio, tmp_path):
    import csv
    import numpy as np
    import SimpleITK as sitk

    def upload(name, content, choice):
        response = studio.post("/api/agent/files", files={"file": (name, content)}, data={"choice": choice})
        assert response.status_code == 200, response.text
        return response.json()["item"]

    table = upload("clinical.csv", b"code,age,group\n1,31,A\n005,44,A\n001,59,B\n", "default")
    url = "/api/agent/files/" + table["file_id"] + "/columns"
    assert studio.get(url).json()["columns"] == ["code", "age", "group"]
    files = [table]
    for i, value in enumerate([7, 1, 9, 1, 0]):
        path = tmp_path / f"scan{i}.nii.gz"
        sitk.WriteImage(sitk.GetImageFromArray(np.full((3, 4, 5), value, dtype=np.int16)), str(path))
        files.append(upload(path.name, path.read_bytes(), "raw"))
    pairs = [{"image_id": files[i]["file_id"], "mask_id": files[i+1]["file_id"]} for i in (1, 3)]
    link = {"file_id": table["file_id"], "column": "code", "codes": ["001", "1"]}
    req = {"prompt": "@gen_roi_rad_features 生成基线表", "materials": files, "roi_pairs": pairs,
           "clinical_link": link, "use_sample": False}
    check = "/api/agent/tasks/roi-check"
    invalid_pair = dict(pairs[1], mask_id=files[-1]["file_id"])
    before = studio.get("/api/agent/tasks").json()["tasks"]
    checked = studio.post(check, json=dict(req, roi_pairs=[pairs[0], invalid_pair])).json()
    assert not checked["valid"] and "前景" in checked["rows"][1]["error"]
    assert checked["rows"][0]["voxels"] == 60 and checked["rows"][0]["size"] == [5, 4, 3]
    checked = studio.post(check, json=req).json()
    assert checked["valid"] and [row["clinical_row"] for row in checked["rows"]] == [3, 1]
    assert studio.get("/api/agent/tasks").json()["tasks"] == before
    assert studio.post(check, json=dict(req, roi_pairs=[pairs[0], pairs[0]])).status_code == 400
    for change in [{"column": "group"}, {"codes": ["1", "1"]}, {"codes": ["1", "01"]},
                   {"file_id": files[1]["file_id"]}, {"codes": ["001"]}]:
        assert studio.post(check, json=dict(req, clinical_link={**link, **change})).status_code == 400
        response = studio.post("/api/agent/tasks", json=dict(req, clinical_link={**link, **change}))
        assert response.status_code == 400, response.text

    def run():
        response = studio.post("/api/agent/tasks", json=req)
        assert response.status_code == 200, response.text
        task = response.json()["task"]
        assert task["inputs"]["clinical_link"]["rows"] == [2, 0]
        assert "codes" not in task["inputs"]["clinical_link"]
        detail = studio.get("/api/agent/tasks/" + task["id"]).json()
        return {a["name"]: a["url"] for a in detail["artifacts"]}, detail["steps"]

    def read(name):
        return list(csv.DictReader(io.StringIO(studio.get(arts[name]).content.decode("utf-8-sig"))))

    arts, steps = run()
    assert "table1-table1.csv" in arts, steps
    merged = read("gen_roi_rad_features-clinical.csv")
    assert [(r["ID"], r["age"], float(r["img_firstorder_Mean"])) for r in merged] == [
        ("case_001", "59", 7), ("case_002", "31", 9)]
    assert "code" not in merged[0]
    assert [r["状态"] for r in read("gen_roi_rad_features-matching.csv")] == ["已匹配", "未配对", "已匹配"]
    assert "临床影像联合表" in str(steps)
    pairs[1]["mask_id"] = files[-1]["file_id"]
    arts, steps = run()
    assert "gen_roi_rad_features-clinical.csv" not in arts and "table1-table1.csv" not in arts, steps
    assert read("gen_roi_rad_features-matching.csv")[0]["状态"] == "特征提取失败"


def test_structure_mixed_types(studio):
    import json

    from app.agent_research import wants_structure
    assert not wants_structure("请不要结构化这些数据")
    url = "/api/agent/files"
    for name, data, rows in [
        ("a.tsv", b"id\tage\n01\t32\n02\t35\n", 2),
        ("b.jsonl", b'{"a":1}\n{"a":2}\n', 2),
        ("note.txt", "症状：咳嗽\n复诊".encode(), 2),
    ]:
        result = studio.post(url, files={"file": (name, data)}, data={"choice": "structure"})
        assert result.status_code == 200, result.text
        assert result.json()["item"]["rows"] == rows
    anno = {"imageWidth": 20, "imageHeight": 20, "imagePath": "x.png",
            "shapes": [{"label": "roi", "shape_type": "rectangle", "points": [[0, 1], [5, 6]]}]}
    file = {"file": ("anno.json", json.dumps(anno).encode())}
    assert studio.post(url + "/inspect", files=file).json()["tool"] == "convert_labelme2coco"
    item = studio.post(url, files=file, data={"choice": "structure"}).json()["item"]
    assert studio.get(url + "/" + item["file_id"]).json()["annotations"][0]["area"] == 25
    coco = studio.get(url + "/" + item["file_id"]).json()
    existing = {"file": ("instances.json", json.dumps(coco).encode())}
    report = studio.post(url + "/inspect", files=existing).json()
    assert report["standard"] and report["schema"] == "COCO"
    coco["annotations"][0]["image_id"] = 999
    broken = {"file": ("broken.json", json.dumps(coco).encode())}
    assert not studio.post(url + "/inspect", files=broken).json()["tool"]
    cohort = {"file": ("followup.csv", b"\nid;age;group\n001;32;A\n\n002;41\n")}
    assert not studio.post(url + "/inspect", files=cohort).json()["standard"]
    saved = studio.post(url, files=cohort, data={"choice": "structure"}).json()["item"]
    assert studio.get(url + "/" + saved["file_id"]).content.decode("utf-8-sig").splitlines() == [
        "id,age,group", "001,32,A", "002,41,"]
    bad = {"file": ("bad.json", b"invalid")}
    assert not studio.post(url + "/inspect", files=bad).json()["tool"]
    assert studio.post(url, files=bad, data={"choice": "structure"}).status_code == 422


def test_missing_and_invalid_inputs(studio, monkeypatch):
    from app import user_files

    url = "/api/agent/files"
    for name, data in [("empty.csv", b"a,b\n"), ("empty.md", b"  "), ("x.docx", b"broken")]:
        assert studio.post(url, files={"file": (name, data)}).status_code == 400
    monkeypatch.setattr(user_files, "quota_bytes", lambda uid: 2)
    assert studio.post(url, files={"file": ("test.md", b"abc")}).status_code == 413
    assert studio.get(url).json()["items"] == []
    r = studio.post("/api/agent/tasks", json={"prompt": "绘制箱线图", "use_sample": False})
    detail = studio.get("/api/agent/tasks/" + r.json()["task"]["id"]).json()
    assert any(s["status"] == "skipped" and "主分析表" in s["payload"] for s in detail["steps"])
    assert not any(a["name"].endswith((".png", ".csv")) for a in detail["artifacts"])

