"""
Tests for utility functions in literature_mining.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

import pytest
from utils import build_knowledge_graph

# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture
def simple_triples():
    return [
        {"subject": "Aspirin", "predicate": "treats", "object": "Headache",
         "subject_type": "Chemical", "object_type": "Disease"},
        {"subject": "Aspirin", "predicate": "causes", "object": "GI Bleeding",
         "subject_type": "Chemical", "object_type": "Disease"},
        {"subject": "Ibuprofen", "predicate": "treats", "object": "Headache",
         "subject_type": "Chemical", "object_type": "Disease"},
    ]


@pytest.fixture
def empty_triples():
    return []


@pytest.fixture
def malformed_triples():
    return [
        {"subject": "", "predicate": "treats", "object": "Headache"},
        {"predicate": "causes", "object": "Pain"},  # missing subject
        {"subject": "Drug", "predicate": "inhibits", "object": ""},  # empty object
    ]


# ── Tests ─────────────────────────────────────────────────────────────────────

class TestBuildKnowledgeGraph:
    def test_basic_structure(self, simple_triples):
        graph = build_knowledge_graph(simple_triples)
        assert "nodes" in graph
        assert "edges" in graph
        assert "adjacency" in graph
        assert "num_nodes" in graph
        assert "num_edges" in graph

    def test_node_count(self, simple_triples):
        graph = build_knowledge_graph(simple_triples)
        # Unique entities: Aspirin, Headache, GI Bleeding, Ibuprofen
        assert graph["num_nodes"] == 4

    def test_edge_count(self, simple_triples):
        graph = build_knowledge_graph(simple_triples)
        assert graph["num_edges"] == 3

    def test_nodes_have_labels(self, simple_triples):
        graph = build_knowledge_graph(simple_triples)
        for name, attrs in graph["nodes"].items():
            assert "label" in attrs
            assert "type" in attrs
            assert attrs["label"] == name

    def test_node_types_preserved(self, simple_triples):
        graph = build_knowledge_graph(simple_triples)
        assert graph["nodes"]["Aspirin"]["type"] == "Chemical"
        assert graph["nodes"]["Headache"]["type"] == "Disease"

    def test_adjacency_keys(self, simple_triples):
        graph = build_knowledge_graph(simple_triples)
        adj = graph["adjacency"]
        assert "Aspirin" in adj
        assert "Headache" in adj["Aspirin"]
        assert "GI Bleeding" in adj["Aspirin"]
        assert "treats" in adj["Aspirin"]["Headache"]

    def test_multiple_predicates_same_pair(self):
        triples = [
            {"subject": "A", "predicate": "treats", "object": "B"},
            {"subject": "A", "predicate": "causes", "object": "B"},
        ]
        graph = build_knowledge_graph(triples)
        predicates = graph["adjacency"]["A"]["B"]
        assert "treats" in predicates
        assert "causes" in predicates
        assert len(predicates) == 2

    def test_empty_triples(self, empty_triples):
        graph = build_knowledge_graph(empty_triples)
        assert graph["num_nodes"] == 0
        assert graph["num_edges"] == 0
        assert graph["nodes"] == {}
        assert graph["edges"] == []

    def test_malformed_triples_skipped(self, malformed_triples):
        graph = build_knowledge_graph(malformed_triples)
        # All triples have empty subject or empty object — should be skipped
        assert graph["num_edges"] == 0

    def test_edges_are_tuples(self, simple_triples):
        graph = build_knowledge_graph(simple_triples)
        for edge in graph["edges"]:
            assert isinstance(edge, tuple)
            assert len(edge) == 3
            subj, pred, obj = edge
            assert isinstance(subj, str)
            assert isinstance(pred, str)
            assert isinstance(obj, str)

    def test_single_triple(self):
        triples = [{"subject": "Drug", "predicate": "treats", "object": "Disease"}]
        graph = build_knowledge_graph(triples)
        assert graph["num_nodes"] == 2
        assert graph["num_edges"] == 1
        assert graph["edges"][0] == ("Drug", "treats", "Disease")
