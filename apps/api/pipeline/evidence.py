import unicodedata

from pipeline.types import QuoteMatch


def canonicalise(text: str) -> str:
    """FINAL. One canonical copy of a source: LF line breaks, NFC, trimmed."""
    # Turn Windows (CRLF) and old Mac (CR) line breaks into plain LF
    text = text.replace(chr(13) + chr(10), chr(10)).replace(chr(13), chr(10))
    # Make accented/Hindi characters use one standard form, then trim the ends
    return unicodedata.normalize('NFC', text).strip()


def locate_quote(canonical_text: str, quote: str) -> QuoteMatch:
    """STUB (Atharva replaces): exact match only."""
    quote = quote.strip()
    # Look for the quote word for word inside the text
    index = canonical_text.find(quote) if quote else -1
    if index < 0:
        # Not found, so we cannot prove the client said it
        return QuoteMatch(start_offset=None, end_offset=None, match_type='unverified')
    return QuoteMatch(start_offset=index, end_offset=index + len(quote), match_type='exact')