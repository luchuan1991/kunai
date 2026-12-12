"""缺口控制台的回归测试：只测「不训练也要对」的部分。

跑法（在 webapp 目录）::

    pytest tests/test_gap_console.py -q

训练链路本身由 ``kunai-std gap verify`` 负责，这里不重复（一次 20 秒，不适合单测）。
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

WEBAPP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WEBAPP))

from app import gap_catalog, gap_service  # noqa: E402


def test_catalog_covers_all_gaps():
    gaps = gap_catalog.get_catalog()
    assert len(gaps) == 13
    ids = [g["id"] for g in gaps]
    assert ids == [f"g{i}" for i in range(1, 14)]
    for g in gaps:
        keys = {p["key"] for p in g["params"]}
        # device / seed 每条线都有（表单统一）；amp 只给真正用 bf16 的四条线
        assert "device" in keys, g["id"]
        if g["id"] != "g13":      # 纯确定性计算，不给种子
            assert "seed" in keys, g["id"]
        if g["id"] in ("g1", "g3", "g10", "g11"):
            assert "amp" in keys, g["id"]
        else:
            assert "amp" not in keys, g["id"]
        assert g["module"].startswith("kunai_std/")


def test_coerce_clamps_and_casts():
    p = gap_catalog.coerce_params("g10", {"epochs": "99999", "device": "npu:0",
                                          "amp": "true", "n_subject": "abc",
                                          "unknown": 1})
    assert p["epochs"] == 500            # 夹到目录上限
    assert p["device"] == "npu:0"
    assert p["amp"] is True
    assert p["n_subject"] == 150         # 非法输入回退默认值
    assert "unknown" not in p            # 目录外的键直接丢弃


def test_unknown_gap_raises():
    with pytest.raises(KeyError):
        gap_catalog.coerce_params("g99", {})
    with pytest.raises(KeyError):
        gap_service.start_job("g99", {})


def test_resolve_file_blocks_traversal(tmp_path, monkeypatch):
    run = tmp_path / "run"
    (run / "figures").mkdir(parents=True)
    (run / "figures" / "a.png").write_bytes(b"x")
    (tmp_path / "secret.txt").write_text("nope", encoding="utf-8")

    monkeypatch.setattr(gap_service, "get_job",
                        lambda jid: {"run_dir": str(run), "result": None})

    ok = gap_service.resolve_file("j", "figures/a.png")
    assert ok.exists()

    for bad in ("../secret.txt", "figures/../../secret.txt", str(tmp_path / "secret.txt")):
        with pytest.raises(PermissionError):
            gap_service.resolve_file("j", bad)

    with pytest.raises(PermissionError):
        gap_service.resolve_file("j", "../secret.txt")
    with pytest.raises(FileNotFoundError):
        gap_service.resolve_file("j", "figures/missing.png")


def test_snapshot_shape():
    job = {"id": "x", "gap": "g1", "status": "running", "created": 0, "started": 0,
           "lines": [{"t": "00:00:00", "kind": "log", "text": "a"}]}
    snap = gap_service._snapshot(job)
    assert snap["line_offset"] == 0 and snap["n_lines"] == 1
    assert snap["lines"][0]["text"] == "a"
    assert snap["elapsed"] >= 0


# ---------------------------------------------------------------------------
# 参数贯通：目录里的字段必须真能进到各 Config，且不能与包装函数的默认值打架
# ---------------------------------------------------------------------------
REPO = WEBAPP.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from kunai_std.gaps import _build, GAPS  # noqa: E402

CONFIG_OF = {
    "g1": ("kunai_std.dl.pretrain", "SSLConfig"),
    "g2": ("kunai_std.vl.finetune", "VLConfig"),
    "g3": ("kunai_std.gen.train", "GenConfig"),
    "g4": ("kunai_std.gnn.train", "GNNConfig"),
    "g5": ("kunai_std.fed.run", "FedConfig"),
    "g6": ("kunai_std.omics.deconv", "DeconvConfig"),
    "g7": ("kunai_std.drug.graph", "DrugConfig"),
    "g8": ("kunai_std.agent.train", "AgentTrainConfig"),
    "g9": ("kunai_std.tcm.syndrome_bench", "SyndromeConfig"),
    "g10": ("kunai_std.tcm.tongue_fusion", "TongueConfig"),
    "g11": ("kunai_std.dl.seg_nnunet", "SegConfig"),
    "g12": ("kunai_std.dl.distributed", "DDPConfig"),
    "g13": ("kunai_std.stats.rct_plan", "RCTConfig"),
}


def test_catalog_keys_exist_in_config():
    """目录里写错的字段名会被 _mk 静默丢掉，前端就「设了没生效」——这里逐条卡住。"""
    import dataclasses
    import importlib

    for gap_id, (mod, cls_name) in CONFIG_OF.items():
        cls = getattr(importlib.import_module(mod), cls_name)
        fields = {f.name for f in dataclasses.fields(cls)}
        spec = gap_catalog.find(gap_id)
        for p in spec["params"]:
            assert p["key"] in fields, f"{gap_id}: {p['key']} 不在 {cls_name} 的字段里"


def test_build_overrides_wrapper_defaults():
    """包装函数写死 rounds=6 时，表单传 rounds=2 不能报「multiple values」。"""
    from kunai_std.fed.run import FedConfig

    cfg = _build(FedConfig, None, False, {"rounds": 6, "seed": 42}, {"rounds": 2})
    assert cfg.rounds == 2
    assert cfg.seed == 42


def test_wrappers_do_not_forward_kw_into_mk():
    """源码级防回归：包装函数里不能再出现 ``_mk(..., **kw)`` 这种写法。"""
    import inspect

    from kunai_std import gaps as gaps_mod

    src = inspect.getsource(gaps_mod)
    # 跳过 _mk 自身的定义行；只抓包装函数里的错误用法
    offenders = [ln.strip() for ln in src.splitlines()
                 if "_mk(" in ln and "**kw" in ln and not ln.strip().startswith("def ")]
    assert not offenders, offenders
    assert all(gid in GAPS for gid in CONFIG_OF)
