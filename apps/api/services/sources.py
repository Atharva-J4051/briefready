from sqlalchemy.orm import Session

from errors import DomainError
from inputs.redaction import redact
from inputs.types import RedactionResult
from inputs.whatsapp_parser import build_chat_text, parse_export
from models import Project, Source
from pipeline.evidence import canonicalise


def save_source(db: Session, project: Project, kind: str, raw_text: str, result: RedactionResult) -> Source:
    """Store one source: the raw text, the redacted text and the canonical text."""
    source = Source(
        project_id=project.id,
        kind=kind,
        raw_text=raw_text,
        redacted_text=result.redacted_text,
        # Canonical text is always built from the REDACTED text, never from the raw text
        canonical_text=canonicalise(result.redacted_text),
        # What was hidden, as plain JSON: [{token, type, original}]
        redaction_map=[replacement.model_dump() for replacement in result.replacements],
    )
    db.add(source)
    db.commit()
    db.refresh(source)
    return source


def create_text_source(db: Session, project: Project, raw_text: str, extra_hide: list[str] | None) -> Source:
    """Pasted text: hide private details first, then make the canonical copy."""
    result = redact(raw_text, extra_hide)
    return save_source(db, project, "text", raw_text, result)


def create_whatsapp_source(
    db: Session,
    project: Project,
    file_bytes: bytes,
    filename: str,
    client_sender: str,
    extra_hide: list[str] | None,
) -> Source:
    """A WhatsApp export: parse it, label Client/Freelancer lines, hide private details."""
    parsed = parse_export(file_bytes, filename)
    if client_sender not in parsed.participants:
        raise DomainError(400, "bad_request", "client_sender is not one of the chat participants.")
    chat_text = build_chat_text(parsed, client_sender)
    result = redact(chat_text, extra_hide)
    return save_source(db, project, "whatsapp", parsed.raw_text, result)