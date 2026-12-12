"""
Tests for bio_to_entities utility function in src/utils.py.
"""
from __future__ import annotations

import os
import sys

import pytest

# Make src/ importable when running with pytest from any directory
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.utils import bio_to_entities


class TestBioToEntities:
    """Unit tests for bio_to_entities."""

    def test_single_token_entity(self):
        tokens = ["Aspirin"]
        labels = ["B-Drug"]
        result = bio_to_entities(tokens, labels)
        assert len(result) == 1
        assert result[0]["entity"] == "Aspirin"
        assert result[0]["label"] == "Drug"
        assert result[0]["start"] == 0
        assert result[0]["end"] == 0

    def test_multi_token_entity(self):
        tokens = ["myocardial", "infarction"]
        labels = ["B-Disease", "I-Disease"]
        result = bio_to_entities(tokens, labels)
        assert len(result) == 1
        assert result[0]["entity"] == "myocardial infarction"
        assert result[0]["label"] == "Disease"
        assert result[0]["start"] == 0
        assert result[0]["end"] == 1

    def test_four_token_entity_span(self):
        tokens = ["type", "2", "diabetes", "mellitus"]
        labels = ["B-Disease", "I-Disease", "I-Disease", "I-Disease"]
        result = bio_to_entities(tokens, labels)
        assert len(result) == 1
        assert result[0]["entity"] == "type 2 diabetes mellitus"
        assert result[0]["start"] == 0
        assert result[0]["end"] == 3

    def test_multiple_entities(self):
        tokens = ["Patient", "has", "fever", "and", "takes", "Ibuprofen"]
        labels = ["O", "O", "B-Symptom", "O", "O", "B-Drug"]
        result = bio_to_entities(tokens, labels)
        assert len(result) == 2
        found_labels = {e["label"] for e in result}
        assert "Symptom" in found_labels
        assert "Drug" in found_labels

    def test_adjacent_different_entities(self):
        tokens = ["Aspirin", "headache"]
        labels = ["B-Drug", "B-Symptom"]
        result = bio_to_entities(tokens, labels)
        assert len(result) == 2
        assert result[0]["label"] == "Drug"
        assert result[1]["label"] == "Symptom"

    def test_entity_at_end_of_sequence(self):
        tokens = ["He", "was", "diagnosed", "with", "diabetes"]
        labels = ["O", "O", "O", "O", "B-Disease"]
        result = bio_to_entities(tokens, labels)
        assert len(result) == 1
        assert result[0]["entity"] == "diabetes"
        assert result[0]["label"] == "Disease"
        assert result[0]["start"] == 4
        assert result[0]["end"] == 4

    def test_no_entities(self):
        tokens = ["The", "patient", "feels", "well"]
        labels = ["O", "O", "O", "O"]
        result = bio_to_entities(tokens, labels)
        assert result == []

    def test_empty_sequence(self):
        result = bio_to_entities([], [])
        assert result == []

    def test_length_mismatch_raises(self):
        with pytest.raises(ValueError):
            bio_to_entities(["token1"], ["B-Drug", "O"])

    def test_bare_i_without_b_ignored(self):
        """A lone I- tag at sequence start (no preceding B-) should not yield an entity."""
        tokens = ["mellitus", "fever"]
        labels = ["I-Disease", "O"]
        result = bio_to_entities(tokens, labels)
        assert result == []

    def test_gene_and_disease_sequence(self):
        tokens = ["BRCA1", "mutation", "causes", "breast", "cancer"]
        labels = ["B-Gene", "O", "O", "B-Disease", "I-Disease"]
        result = bio_to_entities(tokens, labels)
        assert len(result) == 2
        gene_ents = [e for e in result if e["label"] == "Gene"]
        disease_ents = [e for e in result if e["label"] == "Disease"]
        assert len(gene_ents) == 1
        assert gene_ents[0]["entity"] == "BRCA1"
        assert len(disease_ents) == 1
        assert disease_ents[0]["entity"] == "breast cancer"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
