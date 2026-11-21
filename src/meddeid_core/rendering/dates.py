from datetime import date

from .names import profile_module


def document_date(value):
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("document_creation_date must be YYYY-MM-DD")
    try:
        parsed = date.fromisoformat(value)
        if parsed.isoformat() != value:
            raise ValueError()
        return parsed
    except ValueError:
        raise ValueError("document_creation_date must be YYYY-MM-DD") from None


def date_body(text, *, offset, reference, profile_id, before="", after=""):
    return profile_module(profile_id, "span_dates").date_body(
        text, offset=offset, reference=reference, profile_id=profile_id, before=before, after=after
    )


def age_body(text, *, offset, reference, profile_id, before="", after=""):
    return profile_module(profile_id, "span_dates").age_body(
        text, offset=offset, reference=reference, profile_id=profile_id, before=before, after=after
    )
