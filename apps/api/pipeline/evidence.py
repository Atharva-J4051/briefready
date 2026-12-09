
import unicodedata

from rapidfuzz import fuzz

from pipeline.types import QuoteMatch


def canonicalise(text: str) -> str:
    """FINAL. One canonical copy of a source: LF line breaks, NFC, trimmed."""
    text = text.replace(chr(13) + chr(10), chr(10)).replace(chr(13), chr(10))
    return unicodedata.normalize('NFC', text).strip()



def locate_quote(canonical_text: str, quote: str) -> QuoteMatch:
    """Verify a quote and return offsets into the original text."""

    def unverified():
        return QuoteMatch(
            start_offset=None,
            end_offset=None,
            match_type='unverified'
        )

    def normalise_with_map(source):
        """Normalise text while mapping each character to its source span."""
        chars = []
        spans = []

        quote_map = {
            '‘': "'", '’': "'", '‚': "'", '‛': "'",
            '“': '"', '”': '"', '„': '"', '‟': '"',
            '‐': '-', '‑': '-', '‒': '-', '–': '-',
            '—': '-', '―': '-'
        }

        for index, original_char in enumerate(source):
            transformed = unicodedata.normalize(
                'NFKC', original_char
            ).casefold()

            for char in transformed:
                char = quote_map.get(char, char)

                if char.isspace():
                    if chars and chars[-1] == ' ':
                        spans[-1] = (spans[-1][0], index + 1)
                    else:
                        chars.append(' ')
                        spans.append((index, index + 1))
                else:
                    chars.append(char)
                    spans.append((index, index + 1))

        return ''.join(chars), spans

    def speaker_is_freelancer(start):
        line_start = canonical_text.rfind('\n', 0, start) + 1
        return canonical_text[line_start:].startswith('Freelancer:')

    try:
        if not isinstance(canonical_text, str) or not isinstance(quote, str):
            return unverified()

        stripped_quote = quote.strip()
        if not stripped_quote:
            return unverified()

        # Stage 1: Exact original-text match
        index = canonical_text.find(stripped_quote)

        if index >= 0:
            end = index + len(stripped_quote)

            if speaker_is_freelancer(index):
                return unverified()

            return QuoteMatch(
                start_offset=index,
                end_offset=end,
                match_type='exact'
            )

        # Stage 2: Normalised matching
        normalised_text, spans = normalise_with_map(canonical_text)
        normalised_quote, _ = normalise_with_map(stripped_quote)
        normalised_quote = normalised_quote.strip()

        if not normalised_quote or not normalised_text:
            return unverified()

        index = normalised_text.find(normalised_quote)

        if index >= 0:
            end_index = index + len(normalised_quote)
            original_start = spans[index][0]
            original_end = spans[end_index - 1][1]

            if speaker_is_freelancer(original_start):
                return unverified()

            original_slice = canonical_text[original_start:original_end]

            return QuoteMatch(
                start_offset=original_start,
                end_offset=original_end,
                match_type=(
                    'exact'
                    if original_slice == stripped_quote
                    else 'approximate'
                )
            )

        # Stage 3: Fuzzy matching
        if len(normalised_quote) < 8 or len(normalised_quote) > len(normalised_text):
            return unverified()

        alignment = fuzz.partial_ratio_alignment(
            normalised_quote,
            normalised_text,
            score_cutoff=90
        )

        if alignment is not None:
            start = alignment.dest_start
            end = alignment.dest_end

            original_start = spans[start][0]
            original_end = spans[end - 1][1]

            if speaker_is_freelancer(original_start):
                return unverified()

            return QuoteMatch(
                start_offset=original_start,
                end_offset=original_end,
                match_type='approximate'
            )

        return unverified()

    except Exception:
        return unverified()
