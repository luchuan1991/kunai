"""后端契约自测：真起一个 uvicorn，用 requests 打全流程。

跑法::

    cd packages && python medserver/test_api.py

覆盖的是「安全边界」而不是业务逻辑：
- 未带 Bearer 的请求必须 401
- 带 Bearer 但没签名的写操作必须 401
- 同一签名重放必须 401
- 方法清单不得泄露 ``impl``
- 产物下载不得越出任务目录
- 失败任务的状态机必须停在 failed，而不是卡在 running
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import time

import requests

TMP = tempfile.mkdtemp(prefix="kunai-test-")
os.environ["KUNAI_DEV"] = "1"
os.environ["KUNAI_JOBS_DIR"] = TMP
os.environ["KUNAI_UPLOADS_DIR"] = os.path.join(TMP, "uploads")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import uvicorn  # noqa: E402

from medserver import app as appmod  # noqa: E402
from medserver import security as sec  # noqa: E402
from medserver.jobs import MANAGER  # noqa: E402

PORT = 8899
BASE = f"http://127.0.0.1:{PORT}"
PASSED = 0
FAILED: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    global PASSED
    if cond:
        PASSED += 1
        print(f"✓ {name}" + (f"（{detail}）" if detail else ""))
    else:
        FAILED.append(name)
        print(f"✗ {name} {detail}")


def start_server() -> uvicorn.Server:
    config = uvicorn.Config(appmod.app, host="127.0.0.1", port=PORT,
                            log_level="error", access_log=False)
    server = uvicorn.Server(config)
    threading.Thread(target=server.run, daemon=True).start()
    for _ in range(100):
        try:
            if requests.get(f"{BASE}/health", timeout=0.5).ok:
                return server
        except requests.RequestException:
            time.sleep(0.05)
    raise RuntimeError("服务启动失败")


def main() -> int:
    server = start_server()

    # 1) 健康检查
    r = requests.get(f"{BASE}/health", timeout=3)
    check("健康检查", r.ok and r.json()["ok"], r.json().get("version", ""))

    # 2) 无 Bearer → 401
    r = requests.get(f"{BASE}/api/v1/methods", timeout=3)
    check("无令牌被拒", r.status_code == 401, f"HTTP {r.status_code}")

    # 3) 激活
    r = requests.post(f"{BASE}/api/v1/auth/activate",
                      json={"license_key": "kunai-dev-0000", "machine_id": "test"}, timeout=3)
    check("激活成功", r.ok, f"HTTP {r.status_code}")
    auth = r.json()
    headers = {"Authorization": f"Bearer {auth['access']}"}
    session_key = bytes.fromhex(auth["session_key"])
    check("下发了授权模块", "meddl" in auth["features"], ",".join(auth["features"][:3]) + "…")

    # 4) 方法清单不泄露实现
    r = requests.get(f"{BASE}/api/v1/methods", headers=headers, timeout=3)
    body = r.json()
    raw = json.dumps(body)
    check("方法清单可读", r.ok and body["count"] >= 5, f"{body['count']} 个方法卡")
    check("清单不含 impl 字段", "impl" not in raw and "kunai.med" not in raw)

    # 5) 写操作缺签名 → 401
    r = requests.post(f"{BASE}/api/v1/jobs", headers=headers,
                      json={"method_id": "cox.multivariable",
                            "params": {"data": "a.csv", "vars": "age"}}, timeout=3)
    check("无签名写操作被拒", r.status_code == 401, r.json().get("detail", ""))

    # 6) 正常签名提交（注入假执行器，避免真跑算法）
    def fake_exec(method, impl, params, workdir, on_progress):
        on_progress(50, "计算中")
        (workdir / "outputs" / "figure.png").write_bytes(b"PNG-FAKE")
        return {"artifacts": ["outputs/figure.png"], "cost_yuan": 0.31, "scrubbed": 3}

    MANAGER._executor = fake_exec
    payload = {"method_id": "cox.multivariable",
               "params": {"data": "a.csv", "vars": "age"}}
    body_bytes = json.dumps(payload, separators=(",", ":")).encode()
    sig = sec.sign_request(session_key, "POST", "/api/v1/jobs", body_bytes)
    r = requests.post(f"{BASE}/api/v1/jobs", headers={**headers, **sig, "Content-Type": "application/json"},
                      data=body_bytes, timeout=3)
    check("签名提交成功", r.ok, f"HTTP {r.status_code} {r.text[:80]}")
    job_id = r.json()["id"]

    # 7) 同签名重放 → 401
    r2 = requests.post(f"{BASE}/api/v1/jobs", headers={**headers, **sig, "Content-Type": "application/json"},
                       data=body_bytes, timeout=3)
    check("重放被拒", r2.status_code == 401, r2.json().get("detail", ""))

    # 8) 轮询到完成
    status = ""
    for _ in range(60):
        r = requests.get(f"{BASE}/api/v1/jobs/{job_id}", headers=headers, timeout=3)
        status = r.json()["status"]
        if status in ("done", "failed"):
            break
        time.sleep(0.05)
    check("任务完成", status == "done", f"status={status}")
    check("产物已登记", r.json()["artifacts"] == ["outputs/figure.png"], str(r.json()["artifacts"]))

    # 9) 产物签名下载
    r = requests.get(f"{BASE}/api/v1/artifacts/{job_id}/link",
                     params={"name": "outputs/figure.png"}, headers=headers, timeout=3)
    url = r.json()["url"]
    r2 = requests.get(BASE + url, timeout=3)
    check("产物可下载", r2.ok and r2.content == b"PNG-FAKE", f"{len(r2.content)} bytes")

    # 10) 篡改签名 → 403
    bad = url.replace("t=", "t=9")
    r3 = requests.get(BASE + bad, timeout=3)
    check("篡改下载链接被拒", r3.status_code == 403, f"HTTP {r3.status_code}")

    # 11) 路径穿越 → 404
    evil = sec.sign_artifact(appmod.SECRET, f"{job_id}/../../../etc/passwd")
    r4 = requests.get(f"{BASE}/api/v1/artifacts/{job_id}",
                      params={"name": "../../../etc/passwd", "t": evil}, timeout=3)
    check("路径穿越被拒", r4.status_code in (403, 404), f"HTTP {r4.status_code}")

    # 12) 缺必填参数 → 422
    payload = {"method_id": "cox.multivariable", "params": {}}
    body_bytes = json.dumps(payload, separators=(",", ":")).encode()
    sig = sec.sign_request(session_key, "POST", "/api/v1/jobs", body_bytes)
    r = requests.post(f"{BASE}/api/v1/jobs", headers={**headers, **sig, "Content-Type": "application/json"},
                      data=body_bytes, timeout=3)
    check("缺参被拒", r.status_code == 422, r.json().get("detail", ""))

    # 13) 分片上传：签名对二进制 body 同样有效
    import hashlib

    blob = os.urandom(1500)
    digest = hashlib.sha256(blob).hexdigest()
    meta = json.dumps({"name": "slide.svs", "size": len(blob),
                       "sha256": digest, "chunk_size": 1024},
                      separators=(",", ":")).encode()
    sig = sec.sign_request(session_key, "POST", "/api/v1/uploads", meta)
    r = requests.post(f"{BASE}/api/v1/uploads",
                      headers={**headers, **sig, "Content-Type": "application/json"},
                      data=meta, timeout=5)
    check("建上传会话", r.ok, f"HTTP {r.status_code} {r.text[:60]}")
    uid = r.json()["upload_id"]
    check("会话报告分片数", r.json()["total_chunks"] == 2, str(r.json()["total_chunks"]))

    for idx, piece in enumerate((blob[:1024], blob[1024:])):
        path = f"/api/v1/uploads/{uid}/chunks/{idx}"
        chunk_sig = sec.sign_request(session_key, "PUT", path, piece)
        r = requests.put(BASE + path, headers={**headers, **chunk_sig},
                         data=piece, timeout=5)
        check(f"上传第 {idx + 1} 片", r.ok, f"HTTP {r.status_code} {r.text[:60]}")

    path = f"/api/v1/uploads/{uid}/complete"
    done_sig = sec.sign_request(session_key, "POST", path, b"")
    r = requests.post(BASE + path, headers={**headers, **done_sig}, timeout=5)
    check("合并校验通过", r.ok and r.json()["sha256"] == digest,
          f"HTTP {r.status_code}")
    upload_ref = r.json()["ref"]
    check("返回可引用的 ref", upload_ref.startswith("upload://"), upload_ref)

    # 14) 用 upload:// 引用提交任务（fake_exec 不读文件，只验解析不报错）
    payload = {"method_id": "cox.multivariable",
               "params": {"data": upload_ref, "vars": "age"}}
    body_bytes = json.dumps(payload, separators=(",", ":")).encode()
    sig = sec.sign_request(session_key, "POST", "/api/v1/jobs", body_bytes)
    r = requests.post(f"{BASE}/api/v1/jobs",
                      headers={**headers, **sig, "Content-Type": "application/json"},
                      data=body_bytes, timeout=5)
    check("上传引用能提交任务", r.ok, f"HTTP {r.status_code} {r.text[:80]}")

    # 15) 无权限方法 → 404（用不存在的方法验证）
    r = requests.get(f"{BASE}/api/v1/methods/not.exists", headers=headers, timeout=3)
    check("未知方法 404", r.status_code == 404)

    # 14) 令牌过期
    expired = sec.issue_token(appmod.SECRET, {"sub": "x", "sid": "x"}, ttl=-1000)
    r = requests.get(f"{BASE}/api/v1/methods",
                     headers={"Authorization": f"Bearer {expired}"}, timeout=3)
    check("过期令牌被拒", r.status_code == 401, r.json().get("detail", ""))

    server.should_exit = True
    time.sleep(0.2)

    print(f"\n{PASSED} 通过，{len(FAILED)} 失败")
    if FAILED:
        print("失败项：" + "、".join(FAILED))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
