"""Versioned deterministic derivation. No environment fallbacks or person cache."""

import hashlib
import hmac
import re
from numbers import Integral

import rfc8785

ALGORITHM = "meddeid.scope.review-v1"
DEFAULT_DATE_RANGE = (366, 3650)
_MISSING = object()


def PseudonymizationScope(
    *, patient_id=_MISSING, study_id=_MISSING, secret=_MISSING, **extra
):
    """Optional constructor returning an ordinary dictionary; explicit None stays."""
    scope = dict(extra)
    for key, value in (
        ("patient_id", patient_id),
        ("study_id", study_id),
        ("secret", secret),
    ):
        if value is not _MISSING:
            scope[key] = value
    validate_scope(scope)
    return scope


def _canonical_context(scope):
    if not isinstance(scope, dict) or not scope:
        raise ValueError("scope must be a nonempty dictionary")
    if any(not isinstance(key, str) for key in scope):
        raise ValueError("scope keys must be strings")
    values = {}
    try:
        for key, value in scope.items():
            if key == "secret":
                continue
            if isinstance(value, str):
                normalized = value
            elif isinstance(value, Integral) and not isinstance(value, bool):
                normalized = str(int(value))
            elif value is None or type(value) in (bool, float, list, dict):
                normalized = rfc8785.dumps(value).decode("utf-8")
            else:
                raise ValueError("unsupported scope value")
            values[key] = normalized
        return rfc8785.dumps(values)
    except (ValueError, TypeError, OverflowError, RecursionError, UnicodeError):
        raise ValueError(
            "scope values must have a portable canonical representation"
        ) from None


def _secret(scope):
    value = scope.get("secret")
    if isinstance(value, str) and re.fullmatch(r"(?:[0-9a-fA-F]{2}){32,}", value):
        value = bytes.fromhex(value)
    if not isinstance(value, bytes) or len(value) < 32:
        raise ValueError(
            "scope secret must be at least 32 bytes or its hexadecimal encoding"
        )
    return value


def validate_scope(scope, *, required=False):
    if scope is None:
        if required:
            raise ValueError("this operation requires a scope")
        return None
    canonical = _canonical_context(scope)
    if required or "secret" in scope:
        _secret(scope)
    return canonical


def scope_digest(scope, purpose):
    canonical = validate_scope(scope, required=True)
    message = rfc8785.dumps([ALGORITHM, purpose, canonical.decode("utf-8")])
    return hmac.digest(_secret(scope), message, "sha256")


def date_range(value=None):
    value = DEFAULT_DATE_RANGE if value is None else value
    if (
        not isinstance(value, (tuple, list))
        or len(value) != 2
        or any(type(v) is not int for v in value)
        or not 1 <= value[0] <= value[1] <= 36500
    ):
        raise ValueError("date_shift_range must satisfy 1 <= min <= max <= 36500 days")
    return tuple(value)


def derive_date_offset(pseudonymization_scope, *, date_shift_range=None):
    """Return sensitive signed days. Must stay within the trusted IT boundary."""
    low, high = date_range(date_shift_range)
    digest = scope_digest(pseudonymization_scope, "date-offset")
    magnitude = low + int.from_bytes(digest[1:], "big") % (high - low + 1)
    return magnitude if digest[0] & 1 else -magnitude


def configuration_fingerprint(config):
    """Nonsecret configuration identity, not an authentication mechanism."""
    return hashlib.sha256(rfc8785.dumps(config)).hexdigest()
