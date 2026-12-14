"""分析工具示例与实际运算的回归检查。"""
import pytest
from scipy.stats import false_discovery_control, hypergeom

from app import blood_entry, consilia, disease_target, dt_mode, enrich, ppi, target_calc
from app.analysis_examples import example


def test_bh_includes_terms_hidden_by_overlap_filter():
    genes = {"a", "b", "c"}
    universe = set("abcdefghijklmnop")
    sets = {"shown": genes, "one": set("ade"), "zero": set("fgh")}
    rows = enrich._enrich(genes, sets, {}, universe)
    expected = false_discovery_control(hypergeom.sf([2, 0, -1], 16, 3, 3))
    assert len(rows) == 1
    assert rows[0]["n_tested"] == 3
    assert rows[0]["fdr"] == pytest.approx(expected[0])


def test_snapshots_use_real_aggregation_and_never_query_remote(monkeypatch, tmp_path):
    def offline(*args, **kwargs):
        pytest.fail("本地示例不应发出在线查询")

    monkeypatch.setattr(disease_target, "_post", offline)
    monkeypatch.setattr(target_calc, "_get", offline)
    monkeypatch.setattr(target_calc, "known_drug_targets", offline)
    monkeypatch.setattr(ppi, "fetch_network", offline)
    monkeypatch.setattr(ppi, "FIGDIR", tmp_path)
    disease = example("disease-target")
    hits = disease_target.disease_targets([disease["name"]], local_example=True)
    assert hits["n_rows"] == len({r["gene"] for r in hits["rows"]}) == 1000
    result = target_calc.run(example("target-calc")["smiles"], local_example=True)
    rows = result["results"][0]["rows"]
    assert result["high"] == sum(r["grade"] == "高优先" for r in rows) > 0
    assert all(r["protein"] != "NON-PROTEIN TARGET" for r in rows)
    genes = example("ppi")["genes"]
    text = "gene,log2FoldChange,change\n" + "\n".join(f"{gene},-1.5,down" for gene in genes)
    graph = ppi.run(text, local_example=True)
    assert sum(r["degree"] for r in graph["rows"]) == 2 * graph["n_edges"] > 0
    assert all(r["log2fc"] == -1.5 and r["change"] == "down" for r in graph["rows"])
    with pytest.raises(ValueError):
        ppi.run("gene\nA\nB", local_example=True)
    with pytest.raises(ValueError):
        target_calc.run("CCO", local_example=True)
    with pytest.raises(ValueError):
        disease_target.disease_targets(["其他"], local_example=True)


def test_database_evidence_requires_matching_pair(monkeypatch):
    monkeypatch.setattr(dt_mode, "_trained", lambda: {})
    pair = example("drug-target")
    result = dt_mode.predict([pair, dict(pair, smiles="CCO"), dict(pair, sequence=pair["sequence"] + "A")])
    first, other, altered = result["rows"]
    assert first["known_action"] == "INHIBITOR"
    assert not other.get("known_action") and not altered.get("known_action")
    assert all(row["label"] is None for row in result["rows"])


def test_missing_rule_does_not_pass_screen(monkeypatch, tmp_path):
    monkeypatch.setattr(blood_entry, "OUT", tmp_path)
    monkeypatch.setattr(blood_entry, "_ob_dl",
                        lambda *args: {"ob": 50, "dl": 0.5, "src": "test", "herb": ""})
    monkeypatch.setattr(blood_entry, "_caco2", lambda mol: ("高", "test"))
    smiles = example("target-calc")["smiles"]
    result = blood_entry.screen(smiles, False, "off")
    assert result["n_pending"] == 1 and result["n_pass"] == result["n_fail"] == 0
    assert result["rows"][0]["blood_entry"] is None
    assert blood_entry.screen(smiles, False, "herb")["n_pass"] == 1
    monkeypatch.setattr(blood_entry, "_caco2", lambda mol: ("低", "test"))
    assert blood_entry.screen(smiles, False, "off")["n_fail"] == 1
    monkeypatch.setattr(blood_entry, "_caco2", lambda mol: ("未知", "test"))
    assert blood_entry.screen(smiles, False, "herb")["n_pending"] == 1



def test_consilia_probabilities_and_binary_class_directions():
    cases = consilia.parse_cases(example("consilia")["csv"])
    result = consilia.bayes(cases)
    for group in result["rows"]:
        for item in group["items"]:
            assert item["p"] == round(100 * (item["n"] + 1) / (group["n"] + 2), 2)
    model = consilia.svm(cases)
    assert model["n_train"] + model["n_test"] == 48
    first, second = model["weights"]
    positive = first["positive"][0]
    opposite = {item["gene"]: item["w"] for item in second["negative"]}
    assert opposite[positive["gene"]] == -positive["w"] < 0


def test_disease_snapshot_reverse_evidence_and_limits(monkeypatch):
    def offline(*args, **kwargs):
        pytest.fail("本地查询访问了在线接口")

    monkeypatch.setattr(disease_target, "_post", offline)
    demo = example("disease-target")
    reverse = disease_target.target_diseases(demo["symbols"], 0, local_example=True)
    assert reverse["n_rows"] == len({r["disease_id"] for r in reverse["rows"]}) == 1881
    assert all(p["count"] == p["kept"] for p in reverse["per_target"])
    ranked = disease_target.evidence(demo["name"], top=5, local_example=True)
    assert len(ranked["targets"]) == 5
    pairs = disease_target.evidence(demo["name"], demo["symbols"], local_example=True)
    assert pairs["targets"] == ranked["targets"][:2]
    assert all(t["datasources"] for t in pairs["targets"])
    with pytest.raises(ValueError, match="未收录"):
        disease_target.evidence(demo["name"], ["UNKNOWN"], local_example=True)
    with pytest.raises(ValueError, match="8 个"):
        disease_target.evidence(demo["name"], demo["genes"], local_example=True)
    with pytest.raises(ValueError, match="本地快照"):
        disease_target.target_diseases(["UNKNOWN"], local_example=True)


def test_overlap_intersects_both_sets_with_background():
    from scipy.stats import fisher_exact

    name = example("disease-target")["name"]
    bg = "LDLR,PCSK9,APOE,A,B"
    result = disease_target.overlap(name, "gene\nLDLR，ldlr,A,X", 1000, background=bg, local_example=True)
    assert result["excluded_input"] == ["X"]
    assert (result["universe"], result["n_input"], result["n_disease"], result["n_shared"]) == (5, 2, 3, 1)
    assert result["p_value"] == pytest.approx(fisher_exact([[1, 1], [2, 1]], alternative="greater").pvalue)
    assert result["expected"] == pytest.approx(1.2)
    assert result["fold"] == pytest.approx(1 / 1.2)
    empty = disease_target.overlap(name, "A", 0, background=bg, local_example=True)
    assert empty["n_shared"] == empty["fold"] == 0 and empty["p_value"] == 1
    with pytest.raises(ValueError, match="没有交集"):
        disease_target.overlap(name, "Z", 1000, background=bg, local_example=True)


def test_association_paging_deduplicates_ids_and_rechecks_counts(monkeypatch):
    def pages(query, variables):
        size, i = variables["n"], variables["i"]
        start = size * i
        ids = list(range(start, min(start + size, 2600)))
        if size == 2500 and i == 1:
            ids[0] = 2499
        rows = [{"target": {"id": str(j)}, "score": 1 / (1 + j)} for j in ids]
        return {"data": {"disease": {"associatedTargets": {"rows": rows, "count": 2600}}}}

    monkeypatch.setattr(disease_target, "_post", pages)
    rows, count = disease_target._associations("disease", "sample", 0, None)
    assert len(rows) == count == 2600
    assert [r["target"]["id"] for r in rows] == [str(j) for j in range(count)]


def test_drug_target_keeps_batch_positions_and_rejects_multiple_records(monkeypatch):
    monkeypatch.setattr(dt_mode, "_trained", lambda: {})
    pair = example("drug-target")
    mixed = dict(pair, sequence=pair["sequence"] + "\n" + pair["sequence"])
    result = dt_mode.predict([dict(pair, smiles=""), mixed, pair])
    assert result["n_total"] == 3 and result["n_ok"] == 1
    blank, multi, valid = result["rows"]
    assert blank["errors"] and "FASTA" in multi["errors"]
    assert "seq_length" not in multi and not multi.get("known_action")
    assert valid["pair"] == "pair_3" and valid["known_action"] == "INHIBITOR"
