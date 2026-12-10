import pytest

from inputs.redaction import redact


def test_empty_input():
    result = redact("")
    assert result.redacted_text == ""
    assert result.replacements == []


def test_detects_all_identifier_categories():
    text = (
        "Phone: +91 98765 43210, Email: rahul.sharma@gmail.com, "
        "UPI: rahul@okaxis, PAN: ABCDE1234F, Aadhaar: 2345 6789 0123."
    )
    result = redact(text)

    assert result.redacted_text == (
        "Phone: [PHONE_1], Email: [EMAIL_1], "
        "UPI: [UPI_1], PAN: [PAN_1], Aadhaar: [AADHAAR_1]."
    )
    assert [(r.token, r.type) for r in result.replacements] == [
        ("[PHONE_1]", "phone"),
        ("[EMAIL_1]", "email"),
        ("[UPI_1]", "upi"),
        ("[PAN_1]", "pan"),
        ("[AADHAAR_1]", "aadhaar"),
    ]


def test_repeated_values_reuse_same_token():
    text = (
        "Call 9876543210 or +91-9876543210. "
        "Email Rahul@Example.com or rahul@example.com. "
        "Pay to shop@ybl or shop@ybl."
    )
    result = redact(text)

    assert result.redacted_text == (
        "Call [PHONE_1] or [PHONE_1]. "
        "Email [EMAIL_1] or [EMAIL_1]. "
        "Pay to [UPI_1] or [UPI_1]."
    )
    assert len(result.replacements) == 3


def test_mixed_case_values_and_punctuation():
    text = (
        "(Riya.Kapoor@Company.CO.IN), UPI=riya@OkHdfcBank; "
        "PAN: abcdE1234f! Phone: 09123456789?"
    )
    result = redact(text)

    assert result.redacted_text == (
        "([EMAIL_1]), UPI=[UPI_1]; "
        "PAN: [PAN_1]! Phone: [PHONE_1]?"
    )


def test_false_positive_controls_dates_amounts_and_project_ids():
    text = (
        "Deadline: 12/05/2026 or 2026-05-12. Budget: Rs 50,000 or INR 125000. "
        "Project ID: PRJ-2026-01, REF12345, Order 1002003004. "
        "Need 5 pages and 2 revisions."
    )
    result = redact(text)

    assert result.redacted_text == text
    assert result.replacements == []


def test_aadhaar_variants_and_no_phone_collision():
    text = "A1: 234567890123 and A2: 3456-7890-1234 and Phone: 9876543210"
    result = redact(text)

    assert result.redacted_text == (
        "A1: [AADHAAR_1] and A2: [AADHAAR_2] and Phone: [PHONE_1]"
    )
    assert [r.type for r in result.replacements] == [
        "aadhaar",
        "aadhaar",
        "phone",
    ]


def test_extra_hide_literal_case_insensitive_and_longest_first():
    text = "Meet Priya Nair and priya at Acme (India) Pvt. Ltd. or acme."
    result = redact(
        text,
        extra_hide=["priya", "Priya Nair", "acme", "Acme (India) Pvt. Ltd."],
    )

    assert result.redacted_text == (
        "Meet [CUSTOM_1] and [CUSTOM_2] at [CUSTOM_3] or [CUSTOM_4]."
    )
    assert [r.type for r in result.replacements] == [
        "custom",
        "custom",
        "custom",
        "custom",
    ]


def test_extra_hide_does_not_treat_input_as_regex():
    text = "Keep a.*b literal, do not match axyzb."
    result = redact(text, extra_hide=["a.*b"])

    assert result.redacted_text == "Keep [CUSTOM_1] literal, do not match axyzb."
    assert len(result.replacements) == 1
    assert result.replacements[0].original == "a.*b"


def test_extra_hide_does_not_corrupt_earlier_tokens_or_emails():
    text = "Contact EMAIL@acme.com and mention EMAIL later."
    result = redact(text, extra_hide=["EMAIL", "acme"])

    assert result.redacted_text == "Contact [EMAIL_1] and mention [CUSTOM_1] later."


def test_invalid_input_does_not_leak_original_in_exception():
    secret = "secret-9876543210"
    with pytest.raises(ValueError) as exc_info:
        redact(12345)  # type: ignore[arg-type]
    assert secret not in str(exc_info.value)

    with pytest.raises(ValueError):
        redact(secret, extra_hide="not-a-list")  # type: ignore[arg-type]
