from importlib import import_module

from .scope import ALGORITHM, scope_digest

PROFILES = ("nl-BE", "nl-NL", "en-GB", "en-US")
NAME_LABELS = ("Name:Patient", "Name:Caregiver", "Name:Other")


def profile_module(profile_id, component):
    if profile_id not in PROFILES:
        raise ValueError("unsupported profile_id")
    try:
        return import_module(f"meddeid_language_{profile_id[:2]}.{component}")
    except ModuleNotFoundError as exc:
        if exc.name == f"meddeid_language_{profile_id[:2]}":
            raise ValueError(
                f"Install the meddeid-language-{profile_id[:2]} package for {profile_id} rendering"
            ) from exc
        raise


def name_settings(scope, profile_id):
    if profile_id not in PROFILES:
        raise ValueError("unsupported profile_id")
    provider = profile_module(profile_id, "name_pseudonyms")
    return provider, scope_digest(scope, "name-key")


def _name(value, settings, label, profile_id):
    # Missing cells remain missing; unsupported or empty text gets a label.
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("name must be a string or None")
    provider, key = settings
    try:
        body = provider.name_replacement(
            value, key=key, scope=ALGORITHM, profile_id=profile_id
        )
    except (UnicodeError, RecursionError):
        body = None
    return f"[{body}]" if body is not None else f"[{label}]"


def pseudonymize_name(
    value, *, pseudonymization_scope, profile_id="nl-BE", label="Name:Other"
):
    """Single table cell; all aliases bracketed, null preserved, no DataFrame API."""
    if label not in NAME_LABELS:
        raise ValueError("label must be a Name subtype")
    return _name(
        value, name_settings(pseudonymization_scope, profile_id), label, profile_id
    )
