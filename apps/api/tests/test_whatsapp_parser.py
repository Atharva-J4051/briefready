
import pytest

from inputs.whatsapp_parser import parse_export, build_chat_text


def test_android_export():
    data = (
        b"12/05/26, 10:30 AM - Rahul: Hello\n"
        b"12/05/26, 10:31 AM - Akshara: Hi"
    )

    parsed = parse_export(data, "chat.txt")

    assert parsed.participants == ["Rahul", "Akshara"]
    assert len(parsed.messages) == 2
    assert parsed.messages[0].sender == "Rahul"
    assert parsed.messages[0].text == "Hello"
    assert parsed.messages[0].timestamp_iso is not None


def test_iphone_bracket_format():
    data = (
        b"[05/12/2026, 10:30:00] Rahul: Hello\n"
        b"[05/12/2026, 10:31:00] Akshara: Hi"
    )

    parsed = parse_export(data, "chat.txt")

    assert len(parsed.messages) == 2
    assert parsed.messages[0].sender == "Rahul"
    assert parsed.messages[0].timestamp_iso is not None


def test_wrapped_message_lines():
    data = (
        b"12/05/26, 10:30 AM - Rahul: First line\n"
        b"Second line\n"
        b"Third line"
    )

    parsed = parse_export(data, "chat.txt")

    assert len(parsed.messages) == 1
    assert parsed.messages[0].text == "First line\nSecond line\nThird line"


def test_emoji_and_punctuation_preserved():
    data = "12/05/26, 10:30 AM - Rahul: Hello! 😊 How are you?".encode("utf-8")

    parsed = parse_export(data, "chat.txt")

    assert parsed.messages[0].text == "Hello! 😊 How are you?"


def test_system_notice_is_skipped():
    data = (
        b"12/05/26, 10:30 AM - Rahul: Hello\n"
        b"12/05/26, 10:31 AM - System: Messages and calls are end-to-end encrypted"
    )

    parsed = parse_export(data, "chat.txt")

    assert len(parsed.messages) == 1
    assert parsed.skipped_count == 1


def test_malformed_line_is_skipped():
    data = (
        b"This line has no timestamp or sender\n"
        b"12/05/26, 10:30 AM - Rahul: Hello"
    )

    parsed = parse_export(data, "chat.txt")

    assert len(parsed.messages) == 1
    assert parsed.skipped_count == 1


def test_utf8_bom_and_windows_line_endings():
    data = (
        "\ufeff12/05/26, 10:30 AM - Rahul: Hello\r\n"
        "12/05/26, 10:31 AM - Akshara: Hi"
    ).encode("utf-8")

    parsed = parse_export(data, "chat.txt")

    assert len(parsed.messages) == 2
    assert parsed.messages[0].sender == "Rahul"


def test_unsupported_file_format():
    with pytest.raises(ValueError, match="Only WhatsApp .txt"):
        parse_export(b"some data", "chat.zip")


def test_non_bytes_input():
    with pytest.raises(ValueError, match="must be provided as bytes"):
        parse_export("some data", "chat.txt")


def test_missing_client_sender():
    data = b"12/05/26, 10:30 AM - Rahul: Hello"
    parsed = parse_export(data, "chat.txt")

    with pytest.raises(ValueError, match="was not found"):
        build_chat_text(parsed, "Unknown")


def test_client_and_freelancer_labels():
    data = (
        b"12/05/26, 10:30 AM - Rahul: Please make a website\n"
        b"12/05/26, 10:31 AM - Akshara: Sure"
    )

    parsed = parse_export(data, "chat.txt")
    result = build_chat_text(parsed, "Akshara")

    assert result == (
        "Freelancer: Please make a website\n"
        "Client: Sure"
    )


def test_indian_ddmmyyyy_and_ddmmyy_not_misread_as_mdy():
    data = (
        b"12/05/2026, 10:30 AM - Rahul: Please build a landing page\n"
        b"25/05/2026, 2:15 pm - Akshara: Sure, noted."
    )

    parsed = parse_export(data, "chat.txt")

    assert len(parsed.messages) == 2
    assert parsed.messages[0].timestamp_iso == "2026-05-12T10:30:00"
    assert parsed.messages[1].timestamp_iso == "2026-05-25T14:15:00"


def test_ambiguous_dates_default_consistently_to_indian_dmy():
    data = (
        b"04/07/26, 09:00 AM - Rahul: First message\n"
        b"05/07/26, 21:45 - Akshara: Second message"
    )

    parsed = parse_export(data, "chat.txt")

    assert parsed.messages[0].timestamp_iso == "2026-07-04T09:00:00"
    assert parsed.messages[1].timestamp_iso == "2026-07-05T21:45:00"


def test_unambiguous_mdy_export_applies_consistently_across_file():
    data = (
        b"05/12/2026, 10:30 AM - Rahul: First message\n"
        b"05/25/2026, 11:00 AM - Akshara: Second message"
    )

    parsed = parse_export(data, "chat.txt")

    assert parsed.messages[0].timestamp_iso == "2026-05-12T10:30:00"
    assert parsed.messages[1].timestamp_iso == "2026-05-25T11:00:00"


def test_iphone_12h_with_unicode_markers_and_narrow_space():
    data = (
        "\u200e[18/05/26, 9:05:12\u202fam] Rahul: Need logo design\n"
        "\u200e[18/05/26, 9:06:00\u202fPM] Akshara: Got it\n"
        "\u200e[18/05/26, 9:07:00\u202fPM] Rahul: \u200eimage omitted"
    ).encode("utf-8")

    parsed = parse_export(data, "ios_chat.txt")

    assert len(parsed.messages) == 2
    assert parsed.skipped_count == 1
    assert parsed.messages[0].timestamp_iso == "2026-05-18T09:05:12"
    assert parsed.messages[1].timestamp_iso == "2026-05-18T21:06:00"


def test_words_left_added_removed_in_real_messages_not_skipped():
    data = (
        b"12/05/26, 10:30 AM - Rahul: Align the logo to the left please\n"
        b"12/05/26, 10:31 AM - Rahul: I added 2 pages and removed the old slider"
    )

    parsed = parse_export(data, "chat.txt")

    assert len(parsed.messages) == 2
    assert parsed.skipped_count == 0


def test_system_notices_without_colon_and_media_omitted_skipped():
    data = (
        b"12/05/26, 10:30 am - Messages and calls are end-to-end encrypted.\n"
        b"12/05/26, 10:31 am - Rahul created group \"Website: Phase 1\"\n"
        b"12/05/26, 10:32 am - Rahul: <Media omitted>\n"
        b"12/05/26, 10:33 am - Rahul: Build 5 pages"
    )

    parsed = parse_export(data, "chat.txt")

    assert len(parsed.messages) == 1
    assert parsed.skipped_count == 3
    assert parsed.participants == ["Rahul"]
    assert parsed.messages[0].text == "Build 5 pages"


def test_malformed_lines_between_or_before_speakers_not_assigned_to_client():
    data = (
        b"Orphan line at top\n"
        b"12/05/26, 10:30 AM - System notice without colon\n"
        b"Line right after skipped system notice\n"
        b"12/05/26, 10:31 AM - Akshara: Hello"
    )

    parsed = parse_export(data, "chat.txt")

    assert len(parsed.messages) == 1
    assert parsed.skipped_count == 3
    assert parsed.messages[0].sender == "Akshara"
    assert parsed.messages[0].text == "Hello"


def test_multi_participant_chat_labels_all_non_client_as_freelancer():
    data = (
        b"12/05/26, 10:30 AM - ClientA: Need a website\n"
        b"12/05/26, 10:31 AM - Dev1: I can handle backend\n"
        b"12/05/26, 10:32 AM - Designer2: I can do UI"
    )

    parsed = parse_export(data, "group.txt")
    chat_text = build_chat_text(parsed, "ClientA")

    assert chat_text == (
        "Client: Need a website\n"
        "Freelancer: I can handle backend\n"
        "Freelancer: I can do UI"
    )
