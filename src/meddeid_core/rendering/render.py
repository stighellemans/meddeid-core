"""Render a validated annotation record against its exact source text on CPU."""

from .spans import validate_spans
from .selection import _labels_to_replace

from .dates import age_body, date_body, document_date
from .names import PROFILES, _name, name_settings
from .scope import date_range, derive_date_offset, validate_scope


def apply_spans(
    text,
    spans,
    *,
    pseudonymization_scope=None,
    name_replacement=False,
    date_replacement=False,
    age_replacement=False,
    document_creation_date=None,
    categories=None,
    keep_original=None,
    profile_id="nl-BE",
    date_shift_range=None,
    date_offset_override=None,
):
    """Render detections on their original text without loading a model."""
    spans = validate_spans(text, spans)
    if profile_id not in PROFILES:
        raise ValueError("unsupported profile_id")
    for value in (name_replacement, date_replacement, age_replacement):
        if type(value) is not bool:
            raise ValueError("replacement switches must be booleans")
    validate_scope(pseudonymization_scope)
    reference = document_date(document_creation_date)
    labels = _labels_to_replace(categories, keep_original)
    if date_offset_override is not None:
        if type(date_offset_override) is not int:
            raise ValueError("date_offset_override must be an integer")
        if not date_replacement:
            raise ValueError("date_offset_override requires date_replacement")
        if abs(date_offset_override) > 36500:
            raise ValueError("date_offset_override exceeds the 36500-day bound")
    elif date_shift_range is not None:
        # Range is an input to automatic derivation only. An explicit override,
        # including zero, bypasses both range validation and range mapping.
        date_range(date_shift_range)
        if not date_replacement:
            raise ValueError("date_shift_range requires date_replacement")

    # Validate configured operations independently of detections in this row.
    settings = (
        name_settings(pseudonymization_scope, profile_id) if name_replacement else None
    )
    offset = None
    if date_replacement:
        offset = (
            derive_date_offset(
                pseudonymization_scope, date_shift_range=date_shift_range
            )
            if date_offset_override is None
            else date_offset_override
        )
    # Actual effective Date policy controls DOB fallback, including no Date spans.
    effective_offset = offset if "Date" in labels else None
    if settings is not None:
        spans = settings[0].protect_boundaries(
            text, spans, profile_id=profile_id, selected_labels=labels
        )
    chunks, cursor = [], 0
    for span in spans:
        begin, end, label = span["begin"], span["end"], span["label"]
        if label not in labels:
            continue
        value = text[begin:end]
        replacement = f"[{label}]"
        before, after = text[max(0, begin - 64) : begin], text[end : end + 64]
        try:
            if label.startswith("Name:") and settings is not None:
                replacement = _name(value, settings, label, profile_id)
            elif label == "Date" and date_replacement and effective_offset:
                body = date_body(
                    value,
                    offset=effective_offset,
                    reference=reference,
                    profile_id=profile_id,
                    before=before,
                    after=after,
                )
                if body is not None:
                    replacement = f"[{body}]"
            elif label == "Age_Birthdate" and age_replacement:
                body = age_body(
                    value,
                    offset=effective_offset,
                    reference=reference,
                    profile_id=profile_id,
                    before=before,
                    after=after,
                )
                if body is not None:
                    replacement = f"[{body}]"
        except OverflowError:
            raise ValueError("date operation exceeds the supported calendar") from None
        chunks.extend((text[cursor:begin], replacement))
        cursor = end
    chunks.append(text[cursor:])
    return "".join(chunks)
