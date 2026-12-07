
from inputs.types import RedactionResult


def redact(text: str, extra_hide: list[str] | None = None) -> RedactionResult:
    """STUB (Akshara replaces): returns the text unchanged."""
    return RedactionResult(redacted_text=text, replacements=[])
