
from inputs.types import ChatMessage, ParsedChat


def parse_export(data: bytes, filename: str) -> ParsedChat:
    """STUB (Akshara replaces): every non-empty line becomes a message from Client."""
    text = data.decode('utf-8', errors='replace')
    messages = [
        ChatMessage(sender='Client', text=line)
        for line in text.splitlines()
        if line.strip()
    ]
    return ParsedChat(
        participants=['Client'],
        messages=messages,
        skipped_count=0,
        raw_text=text
    )


def build_chat_text(parsed: ParsedChat, client_sender: str) -> str:
    lines = []
    for message in parsed.messages:
        role = 'Client' if message.sender == client_sender else 'Freelancer'
        lines.append(role + ': ' + message.text)
    return chr(10).join(lines)
