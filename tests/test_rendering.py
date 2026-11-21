"""Regression vectors shared by standalone and hospital integrations."""
import pytest

from meddeid_core.rendering import PseudonymizationScope, apply_spans, derive_date_offset


def test_existing_offset_vector_and_id_spelling():
    key = bytes(range(32))
    assert derive_date_offset(PseudonymizationScope(patient_id="P-0007", secret=key)) == -1368
    assert derive_date_offset(PseudonymizationScope(patient_id="P-0007", secret=key.hex())) == -1368


def test_offsets_use_original_unicode_text():
    span = {"begin": 2, "end": 6, "text": "Alex", "label": "Name:Patient"}
    assert apply_spans("🩺 Alex", [span]) == "🩺 [Name:Patient]"
    with pytest.raises(ValueError, match="surface"):
        apply_spans("🩺 Alec", [span])
    with pytest.raises(ValueError, match="overlapping"):
        apply_spans("🩺 Alex", [span, span])
