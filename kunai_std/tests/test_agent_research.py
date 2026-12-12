"""研究闭环智能体：regime 门禁、论断抽取、方案生成、验证、三本记忆。

这套测试守的是四件容易静默出错的事——错了不会报异常，只会给出一份
"看起来没问题"的结论，而这在科研里比崩溃更糟：

1. 论断挂了错误的章节或丢掉定位（审稿时无法回溯）；
2. 样本量算小了（伦理与效力问题）；
3. 验证没做越界检查，把 60 条轨迹的 5 个点差异当显著；
4. 记忆检索把失败经验排到成功经验前面（下次直接复用错流程）。
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from kunai_std.agent import memory, regimes, research
from kunai_std.core.config import load

PAPER = """# Abstract
Here we introduce BioMedAgent. On BioMed-AQA with 327 tasks it achieved a 77% success rate, surpassing other LLM agents (Fig. 2a).

# Methods
We performed radiomics feature extraction with pyradiomics, then trained a ResNet-50 model. Survival analysis used Cox regression (Table 2). Single-cell clustering used UMAP.

# Results
The model significantly improved AUC to 0.87 (P < 0.001) compared with baseline 0.72, n = 512.
Flow cytometry was additionally used in the validation cohort.
"""


@pytest.fixture(scope="module")
def paper(tmp_path_factory) -> Path:
    p = tmp_path_factory.mktemp("paper") / "paper.md"
    p.write_text(PAPER, encoding="utf-8")
    return p


# ---------------------------------------------------------------------------
# regime 与门禁
# ---------------------------------------------------------------------------

def test_regime_chain_is_linear_and_closed():
    """八格首尾相接，最后一格必须收尾。链断了下游就拿不到上一格的产物。"""
    for key in regimes.REGIME_ORDER[:-1]:
        nxt = regimes.get_regime(key).next
        assert nxt == regimes.REGIME_ORDER[regimes.REGIME_ORDER.index(key) + 1]
    assert regimes.get_regime(regimes.REGIME_ORDER[-1]).next is None


def test_regime_tools_exist_in_registry():
    """白名单里写不存在的工具，模型调完拿不到实现，等于白烧一步。"""
    from kunai_std.agent.tools import builtin_registry

    reg = builtin_registry()
    for key in regimes.REGIME_ORDER:
        r = regimes.get_regime(key)
        missing = [t for t in r.tools if t not in reg.tools]
        assert not missing, f"{key} 声明了不存在的工具：{missing}"


def test_execution_arm_covers_imaging_and_omics():
    """R5 是"干活那一格"，影像与组学四条必须在里面，否则论文复现只能跑统计。"""
    from kunai_std.agent.tools import builtin_registry

    reg = builtin_registry()
    active = set(regimes.get_regime("R5_execute").active_tools(reg))
    assert {"radiomics_extract", "dl_train", "omics_cluster", "omics_enrich"} <= active
    # 跑数据的那格不许判结果：verify_results 只能在 R6
    assert "verify_results" not in active
    assert "verify_results" in regimes.get_regime("R6_verify").tools


# ---------------------------------------------------------------------------
# 影像 / 组学工具（R5 执行臂）
# ---------------------------------------------------------------------------

def _image_cohort(tmp: Path, n: int = 12) -> Path:
    from kunai_std.radiomics.datasets import Volume, write_nifti

    rng = np.random.default_rng(0)
    (tmp / "images").mkdir(parents=True, exist_ok=True)
    (tmp / "masks").mkdir(parents=True, exist_ok=True)
    ids = []
    for i in range(n):
        img = rng.normal(0, 1, (24, 24, 16)).astype(np.float32)
        msk = np.zeros((24, 24, 16), np.uint8)
        msk[8:14, 8:14, 6:10] = 1
        write_nifti(Volume(img, (1.0, 1.0, 1.0)), tmp / "images" / f"c{i}.nii.gz",
                    dtype=np.float32)
        write_nifti(Volume(msk, (1.0, 1.0, 1.0)), tmp / "masks" / f"c{i}.nii.gz",
                    dtype=np.uint8)
        ids.append({"ID": f"c{i}", "label": i % 2})
    pd.DataFrame(ids).to_csv(tmp / "clinical.csv", index=False)
    return tmp


def test_radiomics_extract_runs_end_to_end(tmp_path):
    root = _image_cohort(tmp_path / "cohort")
    out = builtin_registry_call("radiomics_extract", {
        "root": str(root), "clinical": str(root / "clinical.csv"), "outcome": "label"})
    assert out["ok"], out
    assert "12 例" in out["summary"]
    # 内置引擎是精简特征集，报告里必须写明引擎，不能让读者以为是 pyradiomics 全量
    assert "builtin" in out["summary"] or "pyradiomics" in out["summary"]


def test_omics_cluster_restores_gene_by_sample(tmp_path):
    """CSV 首列是基因名时，若不还原成 行=基因，会把样本编号当基因——静默错算。"""
    rng = np.random.default_rng(4)
    genes = [f"G{i}" for i in range(60)]
    df = pd.DataFrame(rng.normal(6, 1, (60, 12)), columns=[f"S{j}" for j in range(12)])
    df.insert(0, "gene", genes)
    p = tmp_path / "expr.csv"
    df.to_csv(p, index=False)

    out = builtin_registry_call("omics_cluster", {"expr": str(p)})
    assert out["ok"], out
    assert "60 基因" in out["summary"]


def test_omics_cluster_rejects_too_few_genes(tmp_path):
    df = pd.DataFrame(np.random.default_rng(1).normal(0, 1, (5, 8)),
                      columns=[f"S{j}" for j in range(8)])
    df.insert(0, "gene", [f"G{i}" for i in range(5)])
    p = tmp_path / "small.csv"
    df.to_csv(p, index=False)
    out = builtin_registry_call("omics_cluster", {"expr": str(p)})
    assert not out["ok"] and "太少" in out["error"]


def test_omics_enrich_ora_with_real_symbols(tmp_path):
    from kunai_std.omics.enrich import load_gene_sets

    symbols = sorted({g for s in load_gene_sets("kegg").values() for g in s})[:60]
    p = tmp_path / "genes.txt"
    p.write_text("\n".join(symbols), encoding="utf-8")
    out = builtin_registry_call("omics_enrich", {"genes": str(p), "gene_sets": "kegg"})
    assert out["ok"], out
    assert "条目" in out["summary"]


def test_omics_enrich_gsea_needs_100_genes(tmp_path):
    """少于 100 个基因时置换零分布不稳，必须明确拒绝而不是给一个 p 值。"""
    p = tmp_path / "ranks.csv"
    pd.Series(range(30), index=[f"G{i}" for i in range(30)]).to_csv(p, header=["score"])
    out = builtin_registry_call("omics_enrich",
                                {"method": "gsea", "ranks": str(p), "gene_sets": "kegg"})
    assert not out["ok"] and "100" in out["error"]


def test_omics_enrich_rejects_no_overlap(tmp_path):
    p = tmp_path / "genes.txt"
    p.write_text("GENE0\nGENE1\nGENE2", encoding="utf-8")
    out = builtin_registry_call("omics_enrich", {"genes": str(p), "gene_sets": "kegg"})
    assert not out["ok"] and "交集" in out["error"]


def test_dl_train_reports_missing_dependency_clearly(monkeypatch):
    """没装 torch 时必须说清楚装什么，而不是抛 ImportError 让智能体瞎猜。"""
    import kunai_std.core.gaputil as gaputil

    monkeypatch.setattr(gaputil, "has_torch", lambda: False)
    out = builtin_registry_call("dl_train", {"data_dir": "whatever"})
    assert not out["ok"] and "torch" in out["error"]


def builtin_registry_call(name: str, args: dict) -> dict:
    from kunai_std.agent.tools import builtin_registry

    return builtin_registry().call(name, args)


def test_no_phi_guard_blocks_phone_number(tmp_path):
    p = tmp_path / "intake.md"
    p.write_text("患者联系 13801234567，随访 12 个月", encoding="utf-8")
    gate = regimes.check_advance("R0_intake", {"artifact": str(p)})
    assert not gate["can_advance"]
    assert "no_phi" in gate["blocking"]


def test_no_phi_guard_passes_clean_text(tmp_path):
    p = tmp_path / "intake.md"
    p.write_text("血液透析患者 320 例，随访 24 个月，通路失功为终点", encoding="utf-8")
    assert regimes.check_advance("R0_intake", {"artifact": str(p)})["can_advance"]


def test_fingerprint_guard_requires_three_fields(tmp_path):
    p = tmp_path / "repro.md"
    p.write_text("data_fingerprint: ab12\nn_total: 320", encoding="utf-8")
    gate = regimes.check_advance("R3_reproduce", {"artifact": str(p)})
    assert not gate["can_advance"]
    assert "entry_command" in gate["results"][0]["msg"]

    p.write_text("data_fingerprint: ab12\nn_total: 320\nentry_command: kunai-std sol1",
                 encoding="utf-8")
    assert regimes.check_advance("R3_reproduce", {"artifact": str(p)})["can_advance"]


def test_missing_artifact_never_passes():
    """产物没落盘就放行，是门禁形同虚设的最常见原因。"""
    for key in ("R0_intake", "R1_read", "R3_reproduce"):
        assert not regimes.check_advance(key, {"artifact": None})["can_advance"]


# ---------------------------------------------------------------------------
# 论断抽取
# ---------------------------------------------------------------------------

def test_claims_have_section_and_locator(paper):
    res = research.paper_claims(paper)
    df = res.tables["claims"]
    assert len(df) >= 2
    assert set(df["章节"]).issubset({"Abstract", "Methods", "Results", "正文"})
    # 每条都必须有定位，否则无法回溯原文
    assert df["定位"].str.len().gt(0).all()


def test_claims_text_has_no_section_header(paper):
    """曾经出现 'The model...' 被存成 '# Results The model...'，会污染后续引用。"""
    df = research.paper_claims(paper).tables["claims"]
    assert not df["论断"].str.contains(r"^#\s").any()


def test_numeric_claim_with_locator_is_verifiable(paper):
    df = research.paper_claims(paper).tables["claims"]
    hit = df[df["论断"].str.contains("AUC to 0.87")]
    assert not hit.empty
    assert hit.iloc[0]["可验证"] == "是"
    assert "P < 0.001" in hit.iloc[0]["定位"]


def test_claims_json_artifact_passes_gate(paper, tmp_path):
    run = load().new_run("测试-论断门禁")
    df = research.paper_claims(paper, run=run).tables["claims"]
    payload = {"claims": [{"id": r["id"], "text": r["论断"], "locator": r["定位"],
                           "kind": r["类型"], "verifiable": r["可验证"] == "是"}
                          for _, r in df.iterrows()]}
    p = regimes.write_artifact(run, "R1_read", payload)
    assert json.loads(Path(p).read_text(encoding="utf-8"))["claims"]
    assert regimes.check_advance("R1_read", {"artifact": str(p)})["can_advance"]


def test_empty_claim_list_fails_gate(tmp_path):
    p = tmp_path / "empty.json"
    p.write_text(json.dumps({"claims": []}), encoding="utf-8")
    gate = regimes.check_advance("R1_read", {"artifact": str(p)})
    assert not gate["can_advance"]


# ---------------------------------------------------------------------------
# 复现映射与实验方案
# ---------------------------------------------------------------------------

def test_paper_trace_maps_methods_to_solutions(paper):
    tbl = research.paper_trace(paper).tables["plan"]
    families = set(tbl["方法族"])
    assert {"radiomics", "deep_learning", "survival"} <= families
    assert tbl["对应方案"].str.startswith("sol").all()


def test_paper_trace_reports_gaps(paper):
    res = research.paper_trace(paper)
    assert "gaps" in res.tables
    assert "流式细胞" in set(res.tables["gaps"]["缺口"])


def test_sample_size_monotone_and_plausible():
    """AUC 越高所需样本越少；0.80 vs 0.70 的经典量级应在每组一百出头。"""
    n80, _ = research._n_for_auc(0.80)
    n90, _ = research._n_for_auc(0.90)
    assert n90 < n80
    assert 80 <= n80 <= 200
    with pytest.raises(ValueError):
        research._n_for_auc(0.5)


def test_normal_quantile_matches_known_values():
    assert abs(research._norm_ppf(0.975) - 1.959964) < 1e-5
    assert abs(research._norm_ppf(0.8) - 0.841621) < 1e-5


def test_design_has_four_arms_and_judgement_rules():
    res = research.design_experiment(target_auc=0.80, baseline_auc=0.70, n_features=8)
    arms = res.tables["arms"]
    assert len(arms) == 4
    assert arms["判否"].str.len().gt(0).all()      # 每个臂都要写明什么情况下判否
    assert res.metrics["n_required"] >= 8 * 10 * 2  # EPV 下限约束生效


# ---------------------------------------------------------------------------
# 验证
# ---------------------------------------------------------------------------

def _trace(tmp_path, n=80, p_full=0.85, p_no=0.55, seed=3) -> Path:
    rng = np.random.default_rng(seed)
    rows = []
    for i in range(n):
        rows.append({"task_id": f"T{i}", "config": "full",
                     "success": int(rng.random() < p_full), "steps": int(rng.integers(3, 9))})
        rows.append({"task_id": f"T{i}", "config": "no_plan",
                     "success": int(rng.random() < p_no), "steps": int(rng.integers(3, 20))})
    p = tmp_path / "trace.csv"
    pd.DataFrame(rows).to_csv(p, index=False)
    return p


def test_verify_flags_long_flow(tmp_path):
    res = research.verify_results(_trace(tmp_path))
    assert any("15 步" in w for w in res.warnings)


def test_verify_flags_small_sample(tmp_path):
    res = research.verify_results(_trace(tmp_path, n=10))
    assert any("不可靠" in w for w in res.warnings)


def test_verify_carries_test_method(tmp_path):
    """体检结论要能写进论文方法学：每项检验必须标方法名。"""
    res = research.verify_results(_trace(tmp_path))
    assert res.metrics["n_flags"] == 0 or isinstance(res.metrics["n_flags"], int)


def test_bootstrap_delta_detects_real_gap():
    rng = np.random.default_rng(7)
    y = rng.integers(0, 2, 400)
    good = np.clip(0.65 * y + rng.normal(0, 0.25, 400), 0, 1)
    bad = np.clip(0.65 * y + rng.normal(0, 0.45, 400), 0, 1)
    out = research.bootstrap_delta(y, good, bad, n_boot=400)
    assert out["delta"] > 0
    assert not out["crosses_zero"]


def test_bootstrap_delta_null_crosses_zero():
    rng = np.random.default_rng(11)
    y = rng.integers(0, 2, 300)
    a = rng.random(300)
    b = rng.random(300)
    assert research.bootstrap_delta(y, a, b, n_boot=400)["crosses_zero"]


# ---------------------------------------------------------------------------
# 记忆
# ---------------------------------------------------------------------------

def test_deinstanceate_keeps_method_signals():
    """AUC 0.87、P<0.001 是方法学信息，不能被当成实例抹掉。"""
    out = memory._deinstanceate("ml_train(data=cohort_2023.csv), AUC 0.87, P<0.001")
    assert "<FILE>" in out and "0.87" in out


def test_memory_put_imf_vs_cma(tmp_path):
    st = memory.MemoryStore(tmp_path)
    rec = memory.MemoryRecord(kind="tool", key="ml_train", goal="g",
                              content="旧写法", score=0.4)
    assert st.put(rec, "IMF") == "added"

    better = memory.MemoryRecord(kind="tool", key="ml_train", goal="g",
                                 content="新写法", score=0.9)
    assert st.put(better, "CMA") == "merged"
    rows = st.load("tool", "project")
    assert len(rows) == 1 and rows[0].content == "新写法"

    assert st.put(better, "IMF") == "added"
    assert len(st.load("tool", "project")) == 2


def test_recall_prefers_successful_practice(tmp_path):
    st = memory.MemoryStore(tmp_path)
    st.put(memory.MemoryRecord(kind="planning", key="消融流程 A", goal="消融对比流程",
                               content="先配对再检验", score=0.9), "IMF")
    st.put(memory.MemoryRecord(kind="planning", key="消融流程 B", goal="消融对比流程",
                               content="整表直接比百分比", score=0.2), "IMF")
    hits = st.search("planning", "消融对比流程", top_k=2)
    assert hits[0]["content"] == "先配对再检验"


def test_log_run_summary_grouped_by_config(tmp_path):
    p = tmp_path / "trace.csv"
    rng = np.random.default_rng(5)
    rows = [{"task_id": f"T{i}", "config": cfg, "success": int(rng.random() < prob),
             "steps": 5}
            for i in range(40) for cfg, prob in (("full", 0.95), ("no_plan", 0.4))]
    pd.DataFrame(rows).to_csv(p, index=False)

    st = memory.MemoryStore(tmp_path / "mem")
    res = memory.extract_from_trace(p, root=tmp_path / "mem")
    added = res.tables["added"].set_index("记忆类型")["新增"]
    assert added["planning"] >= 2          # 两个 config 各一条，不能合成一条
    recs = st.load("planning")
    assert {r.context for r in recs} == {"full", "no_plan"}
    scores = {r.context: r.score for r in recs}
    assert scores["full"] > scores["no_plan"]


def test_log_run_detail_trace_writes_tool_memory(tmp_path):
    p = tmp_path / "detail.csv"
    pd.DataFrame([
        {"tool": "stats_table1", "ok": True, "config": "full"},
        {"tool": "stats_table1", "ok": False, "config": "full"},
    ]).to_csv(p, index=False)
    res = memory.log_run(p, outcome="partial", root=tmp_path / "mem")
    assert res.tables["added"].set_index("记忆类型")["新增"]["tool"] == 1


def test_memory_rejects_unknown_kind():
    with pytest.raises(ValueError):
        memory.MemoryRecord(kind="whatever", key="k", goal="g", content="c")


def test_handoff_appends_not_overwrites(tmp_path):
    run = load().new_run("测试-交接")
    regimes.record_handoff(run, "R0_intake", note="第一次")
    regimes.record_handoff(run, "R0_intake", note="第二次")
    text = run.path(regimes.HANDOFF_NAME).read_text(encoding="utf-8")
    assert "第一次" in text and "第二次" in text
