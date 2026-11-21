from collections.abc import Iterable
from meddeid_core.taxonomy import CATEGORIES, ENTITY_LABELS, split_label

_ALL_LABELS = frozenset(ENTITY_LABELS)


def _labels_to_replace(
    categories: Iterable[str] | str | None,
    keep_original: Iterable[str] | str | None,
) -> frozenset[str]:
    if categories is not None and keep_original is not None:
        raise ValueError("Specify either categories or keep_original")
    selector = categories if keep_original is None else keep_original
    if selector is None:
        return _ALL_LABELS
    try:
        names = {selector} if isinstance(selector, str) else set(selector)
    except TypeError as exc:
        raise ValueError("Expected MedDeID categories or labels") from exc
    if names.difference(CATEGORIES, _ALL_LABELS):
        raise ValueError("unknown MedDeID category or label")
    matches = frozenset(
        label
        for label in _ALL_LABELS
        if label in names or split_label(label)[0] in names
    )
    return matches if keep_original is None else _ALL_LABELS - matches
