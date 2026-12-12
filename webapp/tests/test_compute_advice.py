"""算力选型与凭证配置的契约测试。

这一层的风险不是"算不准"，而是**算出一个看起来精确、实际偏一个数量级的数**，
然后用户照它买了一台机器。所以下面锁的是性质，不是具体数值：

* 纯 CPU 任务不许推荐显卡（曾经给表格任务推了 4080S，理由栏还写着"瓶颈在 CPU"）；
* 显存随分辨率立方/平方缩放，不能是常数；
* 每个结论都要带 ``assumptions``——没有假设的估算等于猜测；
* 凭证写入只接受白名单字段，不能把任意键写进用户的配置文件。

数值本身用区间断言（例如 3D 128³/batch2 落在 6–16 GB），因为它本来就是经验值。
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# 业务逻辑测试，用匿名请求；鉴权中间件由 test_security.py 覆盖（见 conftest._security_mode）
KUNAI_TEST_SECURITY = "off"

REPO = Path(__file__).resolve().parents[2]
if str(REPO / "packages") not in sys.path:
    sys.path.insert(0, str(REPO / "packages"))

from app import compute_service  # noqa: E402
from app.main import app  # noqa: E402

client = TestClient(app)


# ---------------------------------------------------------------------------
# 一、结论结构：用户要的是四段判断，不是一堆字段
# ---------------------------------------------------------------------------
def test_sections_are_the_four_requested() -> None:
    d = compute_service.advice({"task": "image_3d", "n_cases": 220})
    titles = [s["title"] for s in d["sections"]]
    assert titles == ["推荐项", "选择理由", "适用场景", "成本与性能权衡"]
    for s in d["sections"]:
        assert len(s["body"]) > 20, "每段都要有实质内容"


def test_every_advice_carries_assumptions_and_disclaimer() -> None:
    """没有假设的估算就是猜测；没有 disclaimer 的估算会被当实测。"""
    for task in ("tabular", "radiomics", "image_2d", "image_3d", "llm_lora"):
        d = compute_service.advice({"task": task, "n_cases": 300})
        assert d["assumptions"], task
        assert "估算" in d["disclaimer"], task
        # 显存为 0 的三类也要说明"为什么不需要显卡"，而不是留空
        assert d["demand"]["vram_basis"], task


# ---------------------------------------------------------------------------
# 二、选卡：不该开卡的任务不能推显卡
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("task", ["tabular", "radiomics"])
def test_cpu_tasks_do_not_recommend_a_gpu(task: str) -> None:
    """曾经的 bug：表格任务估出 0 显存，却因为 vram_buy 兜底 +1 而推荐了显卡。"""
    d = compute_service.advice({"task": task, "n_cases": 500, "n_features": 60})
    assert d["demand"]["vram_gb"] == 0.0
    assert d["recommendation"] is None, d["recommendation"]
    assert d["demand"]["est_cost_yuan"] == 0.0
    assert any("CPU" in a["verdict"] or "不开卡" in a["name"] for a in d["alternatives"])


def test_gpu_task_recommendation_fits_the_estimate() -> None:
    d = compute_service.advice({"task": "image_3d", "n_cases": 300})
    rec = d["recommendation"]
    assert rec is not None
    assert rec["vram"] >= d["demand"]["vram_with_headroom_gb"]


# ---------------------------------------------------------------------------
# 三、缩放关系：换分辨率/换样本量，结论要跟着动，而且方向对
# ---------------------------------------------------------------------------
def test_vram_scales_with_resolution_cubed_for_3d() -> None:
    a = compute_service.advice({"task": "image_3d", "image_size": 128, "batch": 2})
    b = compute_service.advice({"task": "image_3d", "image_size": 256, "batch": 2})
    ratio = b["demand"]["vram_gb"] / a["demand"]["vram_gb"]
    assert 7.0 < ratio < 9.0, f"128³→256³ 应约 8 倍，实际 {ratio:.1f}"


def test_vram_scales_with_batch_linearly() -> None:
    a = compute_service.advice({"task": "image_2d", "batch": 8})
    b = compute_service.advice({"task": "image_2d", "batch": 32})
    assert 3.5 < b["demand"]["vram_gb"] / a["demand"]["vram_gb"] < 4.5


def test_3d_default_lands_in_a_sane_range() -> None:
    """128³ / batch 2 是常见配置：落到 6–16 GB 才算估得可信。"""
    d = compute_service.advice({"task": "image_3d"})
    assert 6.0 <= d["demand"]["vram_gb"] <= 16.0, d["demand"]["vram_gb"]


def test_storage_grows_with_cases() -> None:
    a = compute_service.advice({"task": "image_3d", "n_cases": 100})
    b = compute_service.advice({"task": "image_3d", "n_cases": 400})
    assert b["demand"]["storage_gb"] > a["demand"]["storage_gb"] * 2


def test_tabular_storage_is_not_image_sized() -> None:
    """表格 1800 例不该算成 240 GB —— 那是把影像的存储公式套到了表格上。"""
    d = compute_service.advice({"task": "tabular", "n_cases": 1800, "n_features": 86})
    assert d["demand"]["storage_gb"] <= 20, d["demand"]["storage_gb"]


# ---------------------------------------------------------------------------
# 四、环境：给的是可照抄的组合，不是一句"装好依赖"
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("task", ["tabular", "radiomics", "image_2d", "image_3d", "llm_lora"])
def test_environment_is_pinned(task: str) -> None:
    env = compute_service.advice({"task": task})["environment"]
    assert env["image"] and env["python"]
    assert env["deps"], "依赖清单不能为空"
    assert any("==" in d for d in env["deps"]), "依赖要锁版本，否则环境会漂"
    assert env["why"], "要说清为什么是这个镜像"


# ---------------------------------------------------------------------------
# 五、接口契约
# ---------------------------------------------------------------------------
def test_advice_endpoint_shape() -> None:
    r = client.post("/api/compute/advice", json={"task": "llm_lora", "params_b": 7,
                                                 "tokens": 1_000_000, "epochs": 2})
    assert r.status_code == 200
    d = r.json()
    assert d["ok"] is True
    assert {"demand", "recommendation", "alternatives", "environment",
            "sections", "assumptions"} <= set(d)


def test_advice_rejects_unknown_task() -> None:
    r = client.post("/api/compute/advice", json={"task": "nope"})
    assert r.status_code == 400
    assert "不支持" in r.json()["detail"]


def test_cards_endpoint_matches_catalog() -> None:
    d = client.get("/api/compute/cards").json()
    assert len(d["cards"]) == len(compute_service._CARDS)
    assert all(c["vram"] > 0 and c["price"] > 0 for c in d["cards"])
    assert d["note"], "价格要说明是目录价，不是结算价"


def test_status_says_what_to_do_next() -> None:
    d = client.get("/api/compute/status").json()
    assert d["next"], "没配凭证时也要给下一步，不能空着"
    assert "providers" in d and isinstance(d["providers"], list)
    assert d["route_preview"], "路由预演不能为空，否则用户不知道现在哪些能跑"


# ---------------------------------------------------------------------------
# 六、凭证：白名单 + 立刻回连
# ---------------------------------------------------------------------------
def test_setup_writes_only_whitelisted_fields(tmp_path, monkeypatch) -> None:
    cfg = tmp_path / "compute.json"
    monkeypatch.setenv("KUNAI_COMPUTE_CONFIG", str(cfg))
    d = compute_service.setup("autodl", {
        "token": "tok_123456789", "image": "torch2.0-cu118",
        "public_key": "不该被写进去", "evil": "x",
    })
    assert d["ok"] is True
    saved = cfg.read_text(encoding="utf-8")
    assert "tok_123456789" in saved
    assert "不该被写进去" not in saved, "白名单失效：任意字段被写进配置"
    assert "evil" not in saved
    assert d["masked"]["token"].endswith("89"), "回显要打码，但不能打成全星号"


def test_setup_requires_at_least_one_field(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("KUNAI_COMPUTE_CONFIG", str(tmp_path / "c.json"))
    with pytest.raises(ValueError):
        compute_service.setup("autodl", {})


def test_setup_rejects_unknown_provider() -> None:
    with pytest.raises(ValueError):
        compute_service.setup("aws", {"token": "x"})


def test_setup_reports_health_even_when_it_fails(tmp_path, monkeypatch) -> None:
    """保存成功但校验失败必须分开讲：否则用户会以为已经配好了。"""
    monkeypatch.setenv("KUNAI_COMPUTE_CONFIG", str(tmp_path / "c.json"))

    from medcompute.provider import REGISTRY

    class Bad:
        name = "autodl"
        label = "AutoDL"

        def healthcheck(self):
            return False, "[AuthorizeFailed] 登录超时"

    monkeypatch.setattr(REGISTRY, "build", lambda *a, **k: [Bad()])
    d = compute_service.setup("autodl", {"token": "tok_abcdefgh"})
    assert d["health"]["healthy"] is False
    assert "已保存" in d["note"], d["note"]
    assert "未通过" in d["note"]
