
import pytest

from pipeline.evidence import locate_quote


@pytest.mark.parametrize(
    "text, quote, expected_slice, expected_type",
    [
        ("The client needs FIVE  pages", "five pages", "FIVE  pages", "approximate"),
        ("The client wants “a modern website”", '"a modern website"', "“a modern website”", "approximate"),
        ("The delivery is next–day", "next-day", "next–day", "approximate"),
        ("We need two   pages", "two pages", "two   pages", "approximate"),
        ("We need two\npages", "two pages", "two\npages", "approximate"),
        ("CLIENT NEEDS A WEBSITE", "client needs a website", "CLIENT NEEDS A WEBSITE", "approximate"),
        ("Mujhe WEBSITE chahiye", "mujhe website chahiye", "Mujhe WEBSITE chahiye", "approximate"),
        ("Client: मुझे वेबसाइट चाहिए", "मुझे वेबसाइट चाहिए", "मुझे वेबसाइट चाहिए", "exact"),
        ("😀🎉 The client needs five pages", "The client needs five pages", "The client needs five pages", "exact"),
        ("The client needs Ｐａｇｅ design", "Page design", "Ｐａｇｅ design", "approximate"),
        ("We need a website\tfor business", "a website for business", "a website\tfor business", "approximate"),
        ("Client: Please make it responsive", "Please make it responsive", "Please make it responsive", "exact"),
    ],
)
def test_matching_and_original_offsets(text, quote, expected_slice, expected_type):
    result = locate_quote(text, quote)

    assert result.match_type == expected_type
    assert text[result.start_offset:result.end_offset] == expected_slice


def test_exact_match():
    text = "The client needs five pages"
    result = locate_quote(text, "five pages")
    assert result.match_type == "exact"


def test_first_occurrence_is_returned():
    text = "five pages, then five pages"
    result = locate_quote(text, "five pages")
    assert result.start_offset == 0


def test_freelancer_quote_is_not_verified():
    text = "Freelancer: I will make five pages"
    result = locate_quote(text, "five pages")
    assert result.match_type == "unverified"


def test_client_quote_is_verified():
    text = "Client: I need five pages"
    result = locate_quote(text, "five pages")
    assert result.match_type == "exact"


def test_empty_quote_is_unverified():
    assert locate_quote("Some text", "").match_type == "unverified"


def test_whitespace_quote_is_unverified():
    assert locate_quote("Some text", "   ").match_type == "unverified"


def test_paraphrase_is_not_verified():
    result = locate_quote(
        "The client wants a website",
        "The client requires an online platform"
    )
    assert result.match_type == "unverified"


def test_one_typo_can_match_approximately():
    text = "The client needs five pages for the website"
    result = locate_quote(text, "The client needs fvie pages for the website")
    assert result.match_type == "approximate"


def test_short_unmatched_quote_is_unverified():
    assert locate_quote("The website is ready", "xyz").match_type == "unverified"


def test_very_long_text():
    text = ("The client needs five pages. " * 1000)
    result = locate_quote(text, "five pages")
    assert result.match_type == "exact"
    assert text[result.start_offset:result.end_offset] == "five pages"


def test_invalid_input_does_not_crash():
    assert locate_quote(None, "hello").match_type == "unverified"
    assert locate_quote("hello", None).match_type == "unverified"
