import json

import pytest

from meddeid_core.pipeline import (
    SCHEMA_VERSION,
    create_annotation_record,
    read_spans,
)


def test_annotation_round_trip_is_bound_to_the_source_text_and_model():
    text = "🙂 Ada"
    source = {"document_id": "note-5", "revision": "2026.7"}
    expected = {"name": "clinical", "bundle_sha256": "a" * 64}
    span = {"begin": 2, "end": 5, "label": "Name:Other"}
    response = {
        "document_id": "note-5",
        "spans": [{**span, "text": "Ada"}],
        "provenance": {
            "contract_version": "meddeid.inference-provenance.v1",
            "model": {"name": "clinical", "bundle_sha256": "a" * 64},
            "language_profile": {"profile_id": "en-GB"},
        },
    }
    record = create_annotation_record(
        text, response, document_id="note-5", source=source, expected_model=expected
    )
    stored = json.loads(json.dumps(record))
    assert stored["schema_version"] == SCHEMA_VERSION == "meddeid.annotations.v1"
    assert stored["provenance"]["language_profile"] == {"profile_id": "en-GB"}
    assert stored["spans"] == [span]
    assert read_spans(text, stored, expected_source=source) == [span]

    with pytest.raises(ValueError, match="schema"):
        read_spans(text, {**stored, "schema_version": "other"}, expected_source=source)
    with pytest.raises(ValueError, match="SHA-256"):
        read_spans("a Ada", stored, expected_source=source)
    with pytest.raises(ValueError, match="source"):
        read_spans(text, stored, expected_source={**source, "revision": "2026.8"})
    with pytest.raises(ValueError, match="document_id"):
        create_annotation_record(
            text, response, document_id="other", source=source, expected_model=expected
        )
    with pytest.raises(ValueError, match="model and bundle"):
        create_annotation_record(
            text,
            response,
            document_id="note-5",
            source=source,
            expected_model={**expected, "bundle_sha256": "b" * 64},
        )
    with pytest.raises(ValueError, match="document_id"):
        create_annotation_record(text, response, source=source)
    single = {key: value for key, value in response.items() if key != "document_id"}
    saved = create_annotation_record(text, single, source=source)
    assert saved["provenance"] == response["provenance"]
    assert read_spans(
        text, saved, expected_source=dict(reversed(list(source.items())))
    ) == [span]
    for invalid_source in (
        {},
        {1: "x"},
        {"nested": [float("nan")]},
        {"revision": (3,)},
    ):
        with pytest.raises(ValueError, match="JSON object"):
            create_annotation_record(text, single, source=invalid_source)
