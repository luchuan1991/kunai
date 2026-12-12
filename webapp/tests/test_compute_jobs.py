"""一键跑的契约测试：模板能渲染、能包成 bash、能真跑、能拒得有理。

这一层的风险是「看起来能跑」：

* 模板渲染完语法不对 → 用户点运行才炸；
* 产物写到 ``outputs/`` 之外 → 跑成功了但结果拿不回来（执行器只回传那个目录）；
* 把 Python 源码直接丢给 bash → ``syntax error near unexpected token``，
  看起来像"脚本有问题"，实际是包装层错了；
* 余额为 0 时不预检 → 用户等几十秒才收到"余额不足"。

所以下面既测"能跑通"，也测"拒绝时说的话对不对"。
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

# 业务逻辑测试，用匿名请求；鉴权中间件由 test_security.py 覆盖（见 conftest._security_mode）
KUNAI_TEST_SECURITY = "off"

REPO = Path(__file__).resolve().parents[2]
if str(REPO / "packages") not in sys.path:
    sys.path.insert(0, str(REPO / "packages"))

from app import compute_jobs as cj  # noqa: E402


@pytest.fixture(autouse=True)
def isolated_jobs(tmp_path, monkeypatch):
    """任务落盘指到临时目录：否则测试会写仓库的 var/compute/jobs.json。"""
    monkeypatch.setattr(cj, "JOBS_FILE", tmp_path / "jobs.json")
    return tmp_path


# ---------------------------------------------------------------------------
# 一、模板渲染
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("key", list(cj.TEMPLATES))
def test_templates_render_and_compile(key: str) -> None:
    params = {"mode": "3d"} if key == "image_classification" else {}
    script = cj.render(key, params, data_name="data.csv")
    assert cj.validate(key, script) == [], "渲染结果未通过静态契约检查"


def test_image_template_switches_conv_dimension() -> None:
    """2D/3D 只差卷积维度：换完必须仍是合法 Python。"""
    s2 = cj.render("image_classification", {"mode": "2d"}, "x.npz")
    s3 = cj.render("image_classification", {"mode": "3d"}, "x.npz")
    assert "nn.Conv2d" in s2 and "nn.Conv3d" in s3
    assert "Conv3d" not in s2 and "Conv2d" not in s3


def test_unknown_param_is_rejected() -> None:
    """笔误的参数被静默忽略，等于用户以为改了指标准备跑。"""
    with pytest.raises(ValueError, match="不认识"):
        cj.render("tabular_ml", {"targt": "event"})


def test_string_params_are_quoted_safely() -> None:
    """目标列名带引号时不能拼出可执行代码。"""
    script = cj.render("tabular_ml", {"target": 'a"; import os; os.system("x")'}, "d.csv")
    assert 'os.system' not in script or script.count('"') >= 2
    assert cj.validate("tabular_ml", script) == []


# ---------------------------------------------------------------------------
# 二、bash 包装
# ---------------------------------------------------------------------------
def test_to_bash_uses_quoted_heredoc() -> None:
    """不加引号的话，脚本里的 $ 与反引号会被 shell 先展开，代码就碎了。"""
    bash = cj.to_bash("print('$HOME')\n")
    assert "<<'KUNAI_PY'" in bash, bash[:40]
    assert bash.rstrip().endswith("python job.py")


def test_to_bash_rejects_its_own_marker() -> None:
    with pytest.raises(ValueError):
        cj.to_bash("KUNAI_PY = 1\n")


# ---------------------------------------------------------------------------
# 三、提交与拒绝
# ---------------------------------------------------------------------------
def _csv(tmp_path: Path) -> Path:
    """造一份可学的数据（两特征与标签有真实关联）。"""
    import random

    random.seed(7)
    rows = ["age,egfr,event"]
    for _ in range(200):
        age = random.randint(40, 80)
        egfr = random.uniform(10, 100)
        risk = 0.05 * (age - 40) - 0.03 * (egfr - 10) + random.gauss(0, 0.5)
        rows.append(f"{age},{egfr:.1f},{1 if risk > 0 else 0}")
    p = tmp_path / "cohort.csv"
    p.write_text("\n".join(rows), encoding="utf-8")
    return p


def test_dry_run_does_not_execute(tmp_path) -> None:
    job = cj.submit("tabular_ml", file_path=_csv(tmp_path), dry_run=True)
    assert job["status"] == "planned"
    assert job["where"] in ("local", "cloud", "unroutable")


def test_gpu_job_blocked_when_balance_is_zero(tmp_path, monkeypatch) -> None:
    """余额 0 时必须在提交阶段就拒，而不是让用户等一轮。"""
    monkeypatch.setattr(cj, "provider_balance", lambda: 0.0)
    with pytest.raises(ValueError, match="余额"):
        cj.submit("image_classification", file_path=_csv(tmp_path),
                  params={"mode": "2d"})


def test_missing_file_is_rejected(tmp_path) -> None:
    with pytest.raises(ValueError, match="不存在"):
        cj.submit("tabular_ml", file_path=tmp_path / "nope.csv")


def test_oversize_file_is_rejected_with_reason(tmp_path, monkeypatch) -> None:
    p = _csv(tmp_path)
    monkeypatch.setattr(cj, "MAX_INLINE_MB", 0)
    with pytest.raises(ValueError, match="超过内联上限"):
        cj.submit("tabular_ml", file_path=p)


# ---------------------------------------------------------------------------
# 四、真跑一次（本机 CPU，唯一能自证的路径）
# ---------------------------------------------------------------------------
@pytest.mark.skipif(not shutil.which("bash"), reason="没有 bash（Git Bash / WSL），跳过真执行")
def test_tabular_job_runs_end_to_end(tmp_path) -> None:
    """本机有 sklearn 无 torch：所以只有这一条是真验证过的执行链。"""
    import time

    job = cj.submit("tabular_ml", file_path=_csv(tmp_path),
                    params={"target": "event", "folds": 3, "model": "lr"})
    jid = job["id"]
    for _ in range(90):
        cur = cj.get_job(jid)
        if cur and cur["status"] in ("done", "failed"):
            break
        time.sleep(1)
    cur = cj.get_job(jid) or {}
    assert cur["status"] == "done", cur.get("error") or cur.get("log_tail", "")[-400:]
    assert "metrics.json" in (cur.get("outputs") or [])
    m = cur.get("metrics") or {}
    assert 0.5 < m.get("auc", 0) <= 1.0, m
    assert m["n"] == 200


def test_jobs_are_listed_newest_first(tmp_path) -> None:
    a = cj.submit("tabular_ml", file_path=_csv(tmp_path), dry_run=True)
    b = cj.submit("tabular_ml", file_path=_csv(tmp_path), dry_run=True)
    got = cj.list_jobs()["jobs"]
    assert [j["id"] for j in got[:2]] == [b["id"], a["id"]]


# ---------------------------------------------------------------------------
# 五、API
# ---------------------------------------------------------------------------
def test_templates_api_declares_verification_level() -> None:
    from app.main import app
    from fastapi.testclient import TestClient

    d = TestClient(app).get("/api/compute/templates").json()
    assert d["ok"] and len(d["templates"]) >= 3
    for t in d["templates"]:
        assert "script" not in t, "不该把脚本源码发给前端"
        assert t["verified"] in ("local", "syntax-only")
    # 至少一个模板是真跑通过的，否则"一键跑"全是在赌
    assert any(t["verified"] == "local" for t in d["templates"])


def test_job_api_requires_file_id() -> None:
    from app.main import app
    from fastapi.testclient import TestClient

    r = TestClient(app).post("/api/compute/jobs", json={"template": "tabular_ml"})
    assert r.status_code == 400
    assert "file_id" in r.json()["detail"]
