"""Persist MedDeID detections for one source revision and verify them on reuse."""

import json
import re
from math import isfinite

from .artifacts import OFFSET_UNIT, canonical_json_bytes, sha256_bytes
from .rendering.spans import validate_spans

SCHEMA_VERSION = "meddeid.annotations.v1"


def _json_value(value):
    if isinstance(value, dict):
        return all(
            isinstance(key, str) and _json_value(item) for key, item in value.items()
        )
    if isinstance(value, list):
        return all(_json_value(item) for item in value)
    return (
        value is None
        or type(value) in (str, bool, int)
        or (type(value) is float and isfinite(value))
    )


def _source_bytes(source):
    if not isinstance(source, dict) or not source or not _json_value(source):
        raise ValueError("source must be a nonempty JSON object")
    return canonical_json_bytes(source)


def _text_hash(text):
    if not isinstance(text, str):
        raise ValueError("text must be a Unicode string")
    return sha256_bytes(text.encode("utf-8"))


def _model_identity(model):
    if (
        not isinstance(model, dict)
        or not isinstance(model.get("name"), str)
        or not model["name"].strip()
    ):
        raise ValueError("model name is required")
    digest = model.get("bundle_sha256")
    if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError("model bundle_sha256 must be a SHA-256 digest")
    return model["name"], digest


def _check_provenance(reported, expected_model=None):
    if (
        not isinstance(reported, dict)
        or reported.get("contract_version") != "meddeid.inference-provenance.v1"
    ):
        raise ValueError("missing MedDeID inference provenance")
    actual = _model_identity(reported.get("model"))
    if expected_model is not None and actual != _model_identity(expected_model):
        raise ValueError("response model differs from the expected model and bundle")
    profile = reported.get("language_profile")
    language = profile.get("profile_id") if isinstance(profile, dict) else None
    if not isinstance(language, str) or not language.strip():
        raise ValueError("missing response language profile")


def create_annotation_record(
    text: str,
    response: dict,
    *,
    source: dict,
    document_id: str | None = None,
    expected_model: dict | None = None,
) -> dict:
    """Bind a single or batch result to its source. Pass the submitted ID for a batch item."""
    if not isinstance(response, dict) or response.get("error") is not None:
        raise ValueError("expected a successful inference response")
    if "document_id" in response or document_id is not None:
        if (
            not isinstance(document_id, str)
            or not document_id.strip()
            or response.get("document_id") != document_id
        ):
            raise ValueError("response document_id does not match this request")
    if "text" in response and response["text"] != text:
        raise ValueError("response text differs from the original request")
    reported = response.get("provenance")
    _check_provenance(reported, expected_model)
    return {
        "schema_version": SCHEMA_VERSION,
        "offset_unit": OFFSET_UNIT,
        "source": json.loads(_source_bytes(source)),
        "text_sha256": _text_hash(text),
        "text_length": len(text),
        "provenance": json.loads(canonical_json_bytes(reported)),
        "spans": validate_spans(text, response.get("spans"), require_surface=True),
    }


def read_spans(text: str, record: dict, *, expected_source: dict) -> list[dict]:
    """Return verified spans for the exact text and independently selected source revision."""
    if not isinstance(record, dict) or record.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("unsupported annotation schema")
    if record.get("offset_unit") != OFFSET_UNIT:
        raise ValueError("unsupported offset unit")
    if record.get("text_sha256") != _text_hash(text):
        raise ValueError("text SHA-256 differs from the annotated text")
    length = record.get("text_length")
    if type(length) is not int or length != len(text):
        raise ValueError("text length differs from the annotated text")
    if _source_bytes(record.get("source")) != _source_bytes(expected_source):
        raise ValueError("source differs from the annotated revision")
    _check_provenance(record.get("provenance"))
    return validate_spans(text, record.get("spans"))
