"""CPU-only rendering of detected spans and structured values."""

from .names import pseudonymize_name
from .render import apply_spans
from .scope import PseudonymizationScope, derive_date_offset

__all__ = ["PseudonymizationScope", "apply_spans", "derive_date_offset", "pseudonymize_name"]
