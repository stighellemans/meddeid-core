"""Store batch detections with their exact input text fingerprint and source revision."""

import json

from .artifacts import OFFSET_UNIT, canonical_json_bytes, sha256_bytes
from .rendering.spans import validate_spans

SCHEMA_VERSION = "meddeid.annotations.v1"


def _text_hash(text: str) -> str:
    if not isinstance(text, str):
        raise ValueError("text must be a Unicode string")
    return sha256_bytes(text.encode("utf-8"))


def _check_provenance(provenance: dict) -> None:
    if (
        not isinstance(provenance, dict)
        or not {"model_id", "model_revision"} <= provenance.keys()
    ):
        raise ValueError("expected model_id and model_revision")
    if not all(
        isinstance(value, str) and value.strip() for value in provenance.values()
    ):
        raise ValueError("provenance fields must be nonempty strings")


def create_annotation_record(
    text: str, response: dict, *, document_id: str, source: dict, provenance: dict
) -> dict:
    """Verify a batch response. The caller supplies a JSON source reference and expected model identity."""
    if not isinstance(response, dict) or response.get("error") is not None:
        raise ValueError("expected a successful batch response")
    if (
        not isinstance(document_id, str)
        or not document_id.strip()
        or response.get("document_id") != document_id
    ):
        raise ValueError("response document_id does not match this request")
    if "text" in response and response["text"] != text:
        raise ValueError("response text differs from the original request")
    if not isinstance(source, dict) or not source:
        raise ValueError("expected a source revision")
    _check_provenance(provenance)
    reported = response.get("provenance")
    if (
        not isinstance(reported, dict)
        or reported.get("contract_version") != "meddeid.inference-provenance.v1"
    ):
        raise ValueError("missing MedDeID inference provenance")
    model = reported.get("model")
    if not isinstance(model, dict) or (
        model.get("name"),
        model.get("bundle_sha256"),
    ) != (provenance["model_id"], provenance["model_revision"]):
        raise ValueError("response model differs from the expected model and bundle")
    profile = reported.get("language_profile")
    language = profile.get("profile_id") if isinstance(profile, dict) else None
    if (
        not isinstance(language, str)
        or not language.strip()
        or provenance.get("language_profile", language) != language
    ):
        raise ValueError("missing or unexpected response language profile")
    return {
        "schema_version": SCHEMA_VERSION,
        "offset_unit": OFFSET_UNIT,
        "source": json.loads(canonical_json_bytes(source)),
        "text_sha256": _text_hash(text),
        "text_length": len(text),
        "provenance": {**provenance, "language_profile": language},
        "spans": validate_spans(text, response.get("spans"), require_surface=True),
    }


def read_spans(text: str, annotations: dict, *, expected_source: dict) -> list[dict]:
    """Verify a stored record against the caller's source reference and text."""
    if (
        not isinstance(annotations, dict)
        or annotations.get("schema_version") != SCHEMA_VERSION
    ):
        raise ValueError("unsupported annotation schema")
    if annotations.get("offset_unit") != OFFSET_UNIT:
        raise ValueError("unsupported offset unit")
    if annotations.get("text_sha256") != _text_hash(text):
        raise ValueError("text SHA-256 differs from the annotated text")
    length = annotations.get("text_length")
    if type(length) is not int or length != len(text):
        raise ValueError("text length differs from the annotated text")
    if (
        not isinstance(expected_source, dict)
        or not expected_source
        or (
            canonical_json_bytes(annotations.get("source"))
            != canonical_json_bytes(expected_source)
        )
    ):
        raise ValueError("source differs from the annotated revision")
    _check_provenance(annotations.get("provenance"))
    return validate_spans(text, annotations.get("spans"))
