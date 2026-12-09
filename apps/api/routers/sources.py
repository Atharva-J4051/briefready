import json

from fastapi import APIRouter, Depends, File, Form, UploadFile
from sqlalchemy.orm import Session

from auth import get_current_user
from db import get_db
from deps import get_owned_project
from errors import DomainError
from inputs.redaction import redact
from inputs.whatsapp_parser import build_chat_text, parse_export
from models import Source, User
from schemas import Replacement, SourceOut, TextSourceCreate, WhatsAppPreviewOut
from services.sources import create_text_source, create_whatsapp_source

router = APIRouter()

# Limits from rule R12
MAX_TEXT_CHARS = 50_000
MAX_FILE_BYTES = 2 * 1024 * 1024


def parse_extra_hide(value: str | None) -> list[str] | None:
    """The form field holds a JSON array of strings, for example ["Acme Ltd", "Rohan"]."""
    if value is None or value.strip() == "":
        return None
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        raise DomainError(400, "bad_request", "extra_hide must be a JSON array of strings.")
    if not isinstance(parsed, list) or not all(isinstance(item, str) for item in parsed):
        raise DomainError(400, "bad_request", "extra_hide must be a JSON array of strings.")
    return parsed


def read_upload(file: UploadFile) -> bytes:
    """Read an uploaded .txt file, refusing other types and files over 2 MB."""
    name = file.filename or ""
    if not name.lower().endswith(".txt"):
        raise DomainError(400, "bad_request", "Please upload the WhatsApp export as a .txt file.")
    # Read one byte more than the limit, so we can tell if the file is too big
    data = file.file.read(MAX_FILE_BYTES + 1)
    if len(data) > MAX_FILE_BYTES:
        raise DomainError(413, "too_large", "The file is larger than 2 MB.")
    return data


@router.post("/inputs/whatsapp/preview", response_model=WhatsAppPreviewOut)
def preview_whatsapp(
    file: UploadFile = File(...),
    client_sender: str | None = Form(default=None),
    extra_hide: str | None = Form(default=None),
    user: User = Depends(get_current_user),
) -> WhatsAppPreviewOut:
    """Show what an import would look like. Nothing is stored."""
    hide_list = parse_extra_hide(extra_hide)
    data = read_upload(file)
    parsed = parse_export(data, file.filename or "chat.txt")

    if client_sender:
        if client_sender not in parsed.participants:
            raise DomainError(400, "bad_request", "client_sender is not one of the chat participants.")
        chat_text = build_chat_text(parsed, client_sender)  # Client: / Freelancer: prefixes
    else:
        chat_text = "\n".join(message.sender + ": " + message.text for message in parsed.messages)

    result = redact(chat_text, hide_list)
    return WhatsAppPreviewOut(
        participants=parsed.participants,
        message_count=len(parsed.messages),
        skipped_count=parsed.skipped_count,
        preview_text=result.redacted_text,
        replacements=[Replacement.model_validate(item) for item in result.replacements],
    )


@router.post("/projects/{project_id}/sources/whatsapp", response_model=SourceOut, status_code=201)
def add_whatsapp_source(
    project_id: int,
    file: UploadFile = File(...),
    client_sender: str = Form(...),
    extra_hide: str | None = Form(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Source:
    """Import a WhatsApp export as a source of the project."""
    project = get_owned_project(db, user, project_id)
    hide_list = parse_extra_hide(extra_hide)
    data = read_upload(file)
    return create_whatsapp_source(db, project, data, file.filename or "chat.txt", client_sender, hide_list)


@router.post("/projects/{project_id}/sources/text", response_model=SourceOut, status_code=201)
def add_text_source(
    project_id: int,
    body: TextSourceCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Source:
    """Save pasted text as a source of the project."""
    project = get_owned_project(db, user, project_id)
    if len(body.raw_text) > MAX_TEXT_CHARS:
        raise DomainError(413, "too_large", "The text is longer than 50,000 characters.")
    if not body.raw_text.strip():
        raise DomainError(400, "bad_request", "The text is empty.")
    return create_text_source(db, project, body.raw_text, body.extra_hide)