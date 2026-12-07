
from pydantic import BaseModel


class ChatMessage(BaseModel):
    timestamp_iso: str | None = None
    sender: str
    text: str


class ParsedChat(BaseModel):
    participants: list[str]
    messages: list[ChatMessage]
    skipped_count: int = 0
    raw_text: str = ''


class Replacement(BaseModel):
    token: str      # for example [PHONE_1]
    type: str       # phone | email | upi | pan | aadhaar | custom
    original: str


class RedactionResult(BaseModel):
    redacted_text: str
    replacements: list[Replacement]
