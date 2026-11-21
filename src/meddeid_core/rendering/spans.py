"""Validate character offsets against the original Unicode text."""

from math import isfinite

from meddeid_core.taxonomy import is_valid_label, split_label


def validate_spans(text: str, spans: list, *, require_surface: bool = False) -> list[dict]:
    if not isinstance(text, str):
        raise ValueError("text must be an exact Unicode string")
    if not isinstance(spans, list):
        raise ValueError("spans must be a JSON array")
    result = []
    for span in spans:
        if not isinstance(span, dict):
            raise ValueError("each span must be an object")
        begin, end, label = (span.get(k) for k in ("begin", "end", "label"))
        if type(begin) is not int or type(end) is not int or not 0 <= begin < end <= len(text):
            raise ValueError("invalid half-open code-point offsets")
        if not isinstance(label, str) or not is_valid_label(label):
            raise ValueError("unknown MedDeID span label")
        category, subtype = split_label(label)
        if span.get("category", category) != category or span.get("subtype", subtype) != subtype:
            raise ValueError("span category or subtype disagrees with label")
        if (require_surface or "text" in span) and span.get("text") != text[begin:end]:
            raise ValueError("span surface does not match the exact source slice")
        item = {"begin": begin, "end": end, "label": label}
        if span.get("score") is not None:
            score = span["score"]
            if type(score) not in (float, int) or not 0 <= score <= 1 or not isfinite(score):
                raise ValueError("invalid span score")
            item["score"] = score
        if span.get("origin") is not None:
            if not isinstance(span["origin"], str) or not span["origin"].strip():
                raise ValueError("invalid span origin")
            item["origin"] = span["origin"]
        result.append(item)

    result.sort(key=lambda span: (span["begin"], span["end"]))
    if any(left["end"] > right["begin"] for left, right in zip(result, result[1:])):
        raise ValueError("overlapping or duplicate spans")
    return result
