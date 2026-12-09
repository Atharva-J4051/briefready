from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from auth import get_current_user
from config import settings
from db import get_db
from deps import get_owned_project
from errors import DomainError
from inputs.redaction import redact
from models import ChangeRequest, ConfirmationRow, Evidence, Project, Requirement, Revision, Source, User, Version
from pipeline.change import check_change
from pipeline.evidence import canonicalise, locate_quote
from pipeline.types import ApprovedItem
from schemas import (
    ChangeAcceptOut,
    ChangeCheckOut,
    ChangeCheckRequest,
    ChangeRequestOut,
    RequirementOut,
    RevisionCreate,
    RevisionCreated,
    RevisionRound,
    RevisionsOut,
)
from services.llm_log import count_llm_calls

router = APIRouter()

MAX_MESSAGE_CHARS = 5000  # rule R12
ACCEPTABLE_LABELS = ("new", "contradicts", "needs_review")  # rule R9


def get_approved_version(db: Session, project_id: int) -> Version | None:
    """Rule R8: the latest version that at least one approver confirmed."""
    return db.scalar(
        select(Version)
        .join(ConfirmationRow, ConfirmationRow.version_id == Version.id)
        .where(Version.project_id == project_id, ConfirmationRow.is_approver.is_(True))
        .order_by(Version.number.desc())
        .limit(1)
    )


def get_project_change(db: Session, project: Project, change_id: int) -> ChangeRequest:
    change = db.scalar(
        select(ChangeRequest).where(ChangeRequest.id == change_id, ChangeRequest.project_id == project.id)
    )
    if change is None:
        raise DomainError(404, "not_found", "Change request not found.")
    return change


# ---------- Change alert (rules R8, R9, R12, R13) ----------
@router.post("/projects/{project_id}/changes/check", response_model=ChangeCheckOut)
def check_changes(
    project_id: int,
    body: ChangeCheckRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ChangeCheckOut:
    """Compare a new client message with the approved version and save each ask."""
    project = get_owned_project(db, user, project_id)

    # Rule R12: size limits
    if len(body.message_text) > MAX_MESSAGE_CHARS or len(body.recent_context or "") > MAX_MESSAGE_CHARS:
        raise DomainError(413, "too_large", "The text is too long. The limit is 5,000 characters.")
    if not body.message_text.strip():
        raise DomainError(400, "bad_request", "Please paste the client's message.")

    # Rule R8: there must be a version that the approver confirmed
    version = get_approved_version(db, project.id)
    if version is None:
        raise DomainError(
            409,
            "no_confirmed_version",
            "No version has been confirmed by the approver yet, so there is nothing to compare with.",
        )

    # Rule R13: stop when the project used up its AI calls
    if count_llm_calls(project.id) >= settings.MAX_LLM_CALLS_PER_PROJECT:
        raise DomainError(429, "llm_cap_reached", "This project reached its limit of AI calls.")

    # Hide private details first, then make the canonical copy (same order as every other source)
    result = redact(body.message_text, None)
    canonical_text = canonicalise(result.redacted_text)

    approved_items = [
        ApprovedItem(
            id=item["requirement_id"],
            text=item["text"],
            dod=[check["criterion"] for check in item["dod"]],
        )
        for item in version.snapshot["included"]
    ]
    approved_ids = {item.id for item in approved_items}

    # Call the AI step first. Nothing is saved yet, so a failure leaves no partial rows.
    try:
        asks = check_change(canonical_text, approved_items, body.recent_context or "", project.language, project.id)
    except Exception:
        raise DomainError(502, "llm_failed", "The AI step failed. Please try again.")

    # Save the source and every ask in ONE transaction
    try:
        source = Source(
            project_id=project.id,
            kind="change_message",
            raw_text=body.message_text,
            redacted_text=result.redacted_text,
            canonical_text=canonical_text,
            redaction_map=[replacement.model_dump() for replacement in result.replacements],
        )
        db.add(source)
        db.flush()

        saved: list[ChangeRequest] = []
        for ask in asks:
            matched = ask.matched_requirement_id if ask.matched_requirement_id in approved_ids else None
            change = ChangeRequest(
                project_id=project.id,
                source_id=source.id,
                ask_text=ask.ask_text,
                label=ask.label,
                matched_requirement_id=matched,
                reason=ask.reason,
                quote=ask.quote,
                reply_draft=ask.reply_draft,
                status="open",
            )
            db.add(change)
            saved.append(change)
        db.commit()
    except Exception:
        db.rollback()
        raise
    for change in saved:
        db.refresh(change)

    return ChangeCheckOut(
        source_id=source.id,
        version_number=version.number,
        asks=[ChangeRequestOut.model_validate(change) for change in saved],
    )


@router.get("/projects/{project_id}/changes", response_model=list[ChangeRequestOut])
def list_changes(
    project_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[ChangeRequestOut]:
    """All change requests of the project, newest first."""
    project = get_owned_project(db, user, project_id)
    changes = db.scalars(
        select(ChangeRequest)
        .where(ChangeRequest.project_id == project.id)
        .order_by(ChangeRequest.created_at.desc(), ChangeRequest.id.desc())
    )
    return [ChangeRequestOut.model_validate(change) for change in changes]


@router.post("/projects/{project_id}/changes/{change_id}/accept", response_model=ChangeAcceptOut)
def accept_change(
    project_id: int,
    change_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ChangeAcceptOut:
    """Turn an open change request into a new undecided requirement (rule R9)."""
    project = get_owned_project(db, user, project_id)
    change = get_project_change(db, project, change_id)
    if change.status != "open":
        raise DomainError(400, "bad_request", "This change request was already handled.")
    if change.label not in ACCEPTABLE_LABELS:
        raise DomainError(
            400, "bad_request", "Only new, conflicting or unclear requests can be added as requirements."
        )

    source = db.get(Source, change.source_id)
    match = None
    if change.quote and change.quote.strip() and source is not None:
        match = locate_quote(source.canonical_text, change.quote)
    found = match is not None and match.match_type in ("exact", "approximate")

    try:
        requirement = Requirement(
            project_id=project.id,
            text=change.ask_text,
            origin="client_said" if found else "user_added",
            scope="undecided",
            confirmation="not_confirmed",
            human_approved=False,
        )
        db.add(requirement)
        db.flush()
        if match is not None:
            db.add(
                Evidence(
                    requirement_id=requirement.id,
                    source_id=source.id,
                    start_offset=match.start_offset if found else None,
                    end_offset=match.end_offset if found else None,
                    quote=change.quote,
                    match_type=match.match_type,
                )
            )
        change.status = "accepted"
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(requirement)
    db.refresh(change)
    return ChangeAcceptOut(
        change=ChangeRequestOut.model_validate(change),
        requirement=RequirementOut.model_validate(requirement),
    )


@router.post("/projects/{project_id}/changes/{change_id}/dismiss", response_model=ChangeRequestOut)
def dismiss_change(
    project_id: int,
    change_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ChangeRequestOut:
    project = get_owned_project(db, user, project_id)
    change = get_project_change(db, project, change_id)
    if change.status != "open":
        raise DomainError(400, "bad_request", "This change request was already handled.")
    try:
        change.status = "dismissed"
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(change)
    return ChangeRequestOut.model_validate(change)


# ---------- Revision counter (rule R10) ----------
def count_revisions(db: Session, project_id: int) -> int:
    return db.scalar(select(func.count()).select_from(Revision).where(Revision.project_id == project_id)) or 0


@router.post("/projects/{project_id}/revisions", response_model=RevisionCreated, status_code=201)
def add_revision(
    project_id: int,
    body: RevisionCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> RevisionCreated:
    """Log one round of revisions. When the included rounds are used up, ask for a change request instead."""
    project = get_owned_project(db, user, project_id)
    used = count_revisions(db, project.id)
    if used >= project.revisions_included:
        raise DomainError(
            409,
            "revision_limit_reached",
            "All included revision rounds are used. Create a change request for any more changes.",
        )
    try:
        db.add(Revision(project_id=project.id, round_number=used + 1, note=body.note.strip()))
        db.commit()
    except Exception:
        db.rollback()
        raise
    return RevisionCreated(
        round_number=used + 1,
        used=used + 1,
        included=project.revisions_included,
        remaining=project.revisions_included - (used + 1),
    )


@router.get("/projects/{project_id}/revisions", response_model=RevisionsOut)
def list_revisions(
    project_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> RevisionsOut:
    project = get_owned_project(db, user, project_id)
    rounds = list(
        db.scalars(select(Revision).where(Revision.project_id == project.id).order_by(Revision.round_number))
    )
    return RevisionsOut(
        included=project.revisions_included,
        used=len(rounds),
        rounds=[
            RevisionRound(round_number=item.round_number, note=item.note or "", logged_at=item.logged_at)
            for item in rounds
        ],
    )