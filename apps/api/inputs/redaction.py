import re

from inputs.types import RedactionResult, Replacement


_TOKEN_PREFIX = {
    "phone": "PHONE",
    "email": "EMAIL",
    "upi": "UPI",
    "pan": "PAN",
    "aadhaar": "AADHAAR",
    "custom": "CUSTOM",
}

# Conservative identifier patterns. Order determines priority if spans overlap.
_EMAIL_PATTERN = re.compile(
    r"(?<![A-Za-z0-9._%+-])"
    r"[A-Za-z0-9](?:[A-Za-z0-9._%+-]*[A-Za-z0-9])?"
    r"@"
    r"(?:[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?\.)+"
    r"[A-Za-z]{2,}"
    r"(?![A-Za-z0-9_%+-]|\.[A-Za-z0-9])"
)

_UPI_HANDLES = (
    r"ok(?:icici|hdfcbank|axis|sbi|bizaxis|[a-z]{2,15})"
    r"|[a-z]{2,15}bank"
    r"|wa(?:icici|hdfcbank|sbi|axis|[a-z]{2,15})"
    r"|pt(?:axis|hdfc|yes|sbi|[a-z]{2,10})"
    r"|ybl|ibl|axl|paytm|upi|apl|rapl|sbi|icici|hdfc|axis|kotak|fbl|indus"
    r"|airtel|jio|freecharge|barodampay|postbank|pingpay|cred|gpay|bhim"
    r"|fam|slice|niyo|jupiter|idfc|rbl|hsbc|citi|dbs|pnb|boi|canara|sib"
    r"|cub|dcb|kvb|kbl|tmb|csb|scb"
)

_UPI_PATTERN = re.compile(
    rf"(?<![A-Za-z0-9._-])"
    rf"[A-Za-z0-9][A-Za-z0-9._-]{{1,63}}@(?:{_UPI_HANDLES})"
    rf"(?![A-Za-z0-9_-]|\.[A-Za-z0-9])",
    re.IGNORECASE,
)

_AADHAAR_PATTERN = re.compile(
    r"(?<![A-Za-z0-9+])(?:\d{12}|\d{4}([\s-])\d{4}\1\d{4})(?![A-Za-z0-9])"
)

_PAN_PATTERN = re.compile(
    r"(?<![A-Za-z0-9])[A-Za-z]{5}\d{4}[A-Za-z](?![A-Za-z0-9])"
)

_PHONE_PATTERN = re.compile(
    r"(?<![A-Za-z0-9])(?:\+?91[\s-]?|0)?[6-9]\d{4}[\s-]?\d{5}(?![A-Za-z0-9])"
)

_BUILTIN_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("email", _EMAIL_PATTERN),
    ("upi", _UPI_PATTERN),
    ("aadhaar", _AADHAAR_PATTERN),
    ("pan", _PAN_PATTERN),
    ("phone", _PHONE_PATTERN),
)


def _overlaps(start: int, end: int, spans: list[tuple[int, int, str]]) -> bool:
    for s, e, _ in spans:
        if start < e and end > s:
            return True
    return False


def _canonical_key(kind: str, value: str) -> tuple[str, str]:
    if kind in ("email", "upi", "pan", "custom"):
        return (kind, value.casefold())
    if kind == "phone":
        digits = re.sub(r"\D", "", value)
        if len(digits) > 10:
            digits = digits[-10:]
        return (kind, digits)
    if kind == "aadhaar":
        return (kind, re.sub(r"\D", "", value))
    return (kind, value)


def redact(text: str, extra_hide: list[str] | None = None) -> RedactionResult:
    """Redact common personal identifiers and literal extra_hide terms from text.

    Patterns are intentionally conservative to avoid replacing dates, rupee
    amounts, or project IDs. Always present the redacted preview for human
    review; this does not guarantee perfect detection.
    """
    if not isinstance(text, str):
        raise ValueError("Input text must be a string.")

    if not text:
        return RedactionResult(redacted_text="", replacements=[])

    if extra_hide is not None and not isinstance(extra_hide, list):
        raise ValueError("extra_hide must be a list of strings or None.")

    # 1. Collect built-in identifier spans in priority order without overlap.
    builtin_spans: list[tuple[int, int, str]] = []
    for kind, pattern in _BUILTIN_PATTERNS:
        for match in pattern.finditer(text):
            start, end = match.span()
            if not _overlaps(start, end, builtin_spans):
                builtin_spans.append((start, end, kind))

    # 2. Collect literal case-insensitive extra_hide spans, longest first.
    custom_spans: list[tuple[int, int, str]] = []
    if extra_hide:
        cleaned_terms = [
            term for term in extra_hide if isinstance(term, str) and term.strip()
        ]
        cleaned_terms.sort(key=len, reverse=True)
        for term in cleaned_terms:
            pattern = re.compile(re.escape(term), re.IGNORECASE)
            for match in pattern.finditer(text):
                start, end = match.span()
                if not _overlaps(start, end, custom_spans):
                    custom_spans.append((start, end, "custom"))

    # 3. Merge built-in and custom spans.
    # If a custom term overlaps a built-in span, keep the custom term only when
    # it strictly covers a wider or equal span; otherwise keep the full built-in
    # identifier (e.g. avoid turning 'me@acme.com' into 'me@[CUSTOM_1].com').
    selected_spans: list[tuple[int, int, str]] = list(builtin_spans)
    for c_start, c_end, c_kind in custom_spans:
        overlapping = [
            b for b in selected_spans if c_start < b[1] and c_end > b[0]
        ]
        if not overlapping:
            selected_spans.append((c_start, c_end, c_kind))
        elif all((c_end - c_start) >= (b[1] - b[0]) for b in overlapping):
            selected_spans = [b for b in selected_spans if b not in overlapping]
            selected_spans.append((c_start, c_end, c_kind))

    selected_spans.sort(key=lambda item: item[0])

    # 4. Assign stable numbered tokens in order of first appearance.
    counters: dict[str, int] = {kind: 0 for kind in _TOKEN_PREFIX}
    seen_tokens: dict[tuple[str, str], str] = {}
    replacements: list[Replacement] = []
    parts: list[str] = []
    cursor = 0

    for start, end, kind in selected_spans:
        original = text[start:end]
        key = _canonical_key(kind, original)
        token = seen_tokens.get(key)
        if token is None:
            counters[kind] += 1
            token = f"[{_TOKEN_PREFIX[kind]}_{counters[kind]}]"
            seen_tokens[key] = token
            replacements.append(
                Replacement(token=token, type=kind, original=original)
            )

        parts.append(text[cursor:start])
        parts.append(token)
        cursor = end

    parts.append(text[cursor:])

    return RedactionResult(
        redacted_text="".join(parts),
        replacements=replacements,
    )
