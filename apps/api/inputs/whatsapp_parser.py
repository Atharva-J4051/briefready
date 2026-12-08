
import os
import re
from datetime import datetime

from inputs.types import ChatMessage, ParsedChat


# Common WhatsApp Android (hyphenated) and iPhone (bracketed) export prefixes.
# Supports optional leading Unicode directionality marks (\u200e / \u200f) and
# optional narrow no-break spaces (\u202f) before AM/PM used by modern exports.
_IPHONE_PATTERN = re.compile(
    r"^[\u200e\u200f]*\[(\d{1,4}[./-]\d{1,2}[./-]\d{2,4})(?:,\s*|\s+)"
    r"(\d{1,2}:\d{2}(?::\d{2})?(?:[\s\u202f\u00a0]*(?:AM|PM|am|pm))?)\]\s*(.*)$"
)
_ANDROID_PATTERN = re.compile(
    r"^[\u200e\u200f]*(\d{1,4}[./-]\d{1,2}[./-]\d{2,4}),\s*"
    r"(\d{1,2}:\d{2}(?::\d{2})?(?:[\s\u202f\u00a0]*(?:AM|PM|am|pm))?)\s+[-–]\s+(.*)$"
)
_DATE_PARTS_PATTERN = re.compile(r"^(\d{1,4})([./-])(\d{1,2})\2(\d{2,4})$")

_PRE_SPLIT_SYSTEM_PHRASES = (
    "messages and calls are end-to-end encrypted",
    "changed the subject",
    "changed this group's icon",
    "changed the group description",
    "created group",
    "joined using this group's invite link",
    "your security code with",
    "security code changed",
)

_EXACT_SYSTEM_MESSAGES = {
    "this message was deleted",
    "you deleted this message",
    "this message is unavailable",
    "waiting for this message",
    "waiting for this message. this may take a while.",
    "missed voice call",
    "missed video call",
    "missed group voice call",
    "missed group video call",
}

_MEDIA_PLACEHOLDERS = {
    "<media omitted>",
    "image omitted",
    "video omitted",
    "audio omitted",
    "gif omitted",
    "sticker omitted",
    "document omitted",
    "contact card omitted",
    "location omitted",
}


def _match_timestamp_line(line: str) -> tuple[str, str, str] | None:
    """Return (date_part, time_part, content) if line starts with a WhatsApp timestamp."""
    match = _IPHONE_PATTERN.match(line) or _ANDROID_PATTERN.match(line)
    if not match:
        return None
    return match.group(1), match.group(2), match.group(3)


def _detect_prefer_mdy(lines: list[str]) -> bool:
    """Detect whether numeric dates in this export unambiguously use MM/DD order.

    Indian WhatsApp exports default to DD/MM/YY or DD/MM/YYYY. To avoid silently
    misinterpreting Indian dates like 12/05/2026 as Dec 5, we default to DMY
    unless the export contains a date with second_component > 12 (proving MDY)
    and no date with first_component > 12.

    Limitation: an export whose dates all have both day <= 12 and month <= 12
    cannot be disambiguated from text alone and is parsed consistently as DMY.
    """
    has_first_gt_12 = False
    has_second_gt_12 = False

    for line in lines:
        matched = _match_timestamp_line(line)
        if not matched:
            continue
        date_part = matched[0]
        parts = _DATE_PARTS_PATTERN.match(date_part)
        if not parts:
            continue
        first, _, second, third = parts.groups()
        if len(first) == 4:
            continue  # YYYY-MM-DD is unambiguous.
        first_num = int(first)
        second_num = int(second)
        if first_num > 12:
            has_first_gt_12 = True
        if second_num > 12:
            has_second_gt_12 = True

    return has_second_gt_12 and not has_first_gt_12


def _normalize_time_part(time_part: str) -> str:
    """Normalize whitespace and AM/PM casing in a timestamp's time component."""
    cleaned = time_part.replace("\u202f", " ").replace("\u00a0", " ").strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    cleaned = re.sub(
        r"(\d)\s*(am|pm)$",
        lambda m: f"{m.group(1)} {m.group(2).upper()}",
        cleaned,
        flags=re.IGNORECASE,
    )
    return cleaned


def _candidate_formats(sep: str, has_4_digit_year: bool, is_ymd: bool, prefer_mdy: bool) -> list[str]:
    """Build ordered strptime format candidates for a parsed date separator."""
    time_formats = ["%I:%M %p", "%I:%M:%S %p", "%H:%M", "%H:%M:%S"]
    if is_ymd:
        date_formats = [f"%Y{sep}%m{sep}%d"]
    else:
        year_token = "%Y" if has_4_digit_year else "%y"
        dmy = f"%d{sep}%m{sep}{year_token}"
        mdy = f"%m{sep}%d{sep}{year_token}"
        date_formats = [mdy, dmy] if prefer_mdy else [dmy, mdy]

    return [f"{df}, {tf}" for df in date_formats for tf in time_formats]


def _parse_timestamp(date_part: str, time_part: str, prefer_mdy: bool) -> str | None:
    """Convert a supported timestamp into ISO-8601 format using consistent date order."""
    parts = _DATE_PARTS_PATTERN.match(date_part)
    if not parts:
        return None

    first, sep, _, third = parts.groups()
    is_ymd = len(first) == 4
    has_4_digit_year = len(third) == 4
    value = f"{date_part}, {_normalize_time_part(time_part)}"

    for date_format in _candidate_formats(sep, has_4_digit_year, is_ymd, prefer_mdy):
        try:
            return datetime.strptime(value, date_format).isoformat()
        except ValueError:
            continue

    return None


def _strip_bidi_marks(text: str) -> str:
    return text.lstrip("\u200e\u200f").rstrip("\u200e\u200f")


def _is_pre_split_system_notice(content: str) -> bool:
    """Detect system notices even if the notice text contains ': '."""
    value = _strip_bidi_marks(content).casefold().strip()
    return any(phrase in value for phrase in _PRE_SPLIT_SYSTEM_PHRASES)


def _is_system_or_media_notice(message_text: str) -> bool:
    """Identify WhatsApp system notices and unsupported media placeholders."""
    value = _strip_bidi_marks(message_text).casefold().strip()
    if not value:
        return False

    if any(phrase in value for phrase in _PRE_SPLIT_SYSTEM_PHRASES):
        return True

    if value in _EXACT_SYSTEM_MESSAGES:
        return True

    if value in _MEDIA_PLACEHOLDERS:
        return True

    if value.startswith("<") and ("omitted" in value or "attached" in value):
        return True

    if value.startswith("waiting for this message"):
        return True

    return False


def parse_export(data: bytes, filename: str) -> ParsedChat:
    """Parse a plain-text WhatsApp chat export."""
    if not isinstance(filename, str) or not filename.strip() or os.path.splitext(filename.strip())[1].lower() != ".txt":
        raise ValueError("Only WhatsApp .txt exports are supported.")

    if not isinstance(data, bytes):
        raise ValueError("Chat export must be provided as bytes.")

    # utf-8-sig safely removes a UTF-8 BOM if present.
    raw_text = data.decode("utf-8-sig", errors="replace")
    raw_text = raw_text.replace("\r\n", "\n").replace("\r", "\n")

    lines = raw_text.split("\n")
    prefer_mdy = _detect_prefer_mdy(lines)

    messages: list[ChatMessage] = []
    participants: list[str] = []
    skipped_count = 0
    current_message: ChatMessage | None = None
    pending_blank_lines = 0

    def _finalize_current() -> None:
        nonlocal current_message, skipped_count, pending_blank_lines
        if current_message is not None and not current_message.text.strip():
            messages.pop()
            skipped_count += 1
        current_message = None
        pending_blank_lines = 0

    for line in lines:
        if not line.strip():
            if current_message is not None:
                pending_blank_lines += 1
            continue

        matched = _match_timestamp_line(line)

        if matched:
            _finalize_current()
            date_part, time_part, content = matched

            if _is_pre_split_system_notice(content) or ": " not in content:
                skipped_count += 1
                continue

            sender, separator, message_text = content.partition(": ")
            sender = _strip_bidi_marks(sender).strip()

            if not sender or not separator:
                skipped_count += 1
                continue

            if _is_system_or_media_notice(message_text):
                skipped_count += 1
                continue

            timestamp_iso = _parse_timestamp(date_part, time_part, prefer_mdy)

            current_message = ChatMessage(
                timestamp_iso=timestamp_iso,
                sender=sender,
                text=message_text,
            )
            messages.append(current_message)

            if sender not in participants:
                participants.append(sender)

        else:
            # A non-timestamped line may be a continuation of
            # the previous message. Never assign it to a new speaker.
            if current_message is not None:
                if pending_blank_lines > 0 and current_message.text:
                    current_message.text += "\n" * pending_blank_lines
                pending_blank_lines = 0
                if current_message.text:
                    current_message.text += "\n" + line
                else:
                    current_message.text = line
            else:
                skipped_count += 1

    _finalize_current()

    # Rebuild participants in order from surviving messages in case an empty message was popped.
    participants = []
    for msg in messages:
        if msg.sender not in participants:
            participants.append(msg.sender)

    return ParsedChat(
        participants=participants,
        messages=messages,
        skipped_count=skipped_count,
        raw_text=raw_text,
    )


def build_chat_text(parsed: ParsedChat, client_sender: str) -> str:
    """Label the selected participant as Client and all others as Freelancer."""
    if not client_sender or client_sender not in parsed.participants:
        raise ValueError(
            f"Selected client sender '{client_sender}' was not found in the chat."
        )

    lines = []

    for message in parsed.messages:
        role = "Client" if message.sender == client_sender else "Freelancer"
        lines.append(f"{role}: {message.text}")

    return "\n".join(lines)
