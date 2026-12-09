from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from db import get_db
from errors import DomainError
from models import ClientLink, ConfirmationRow as Confirmation, Project, Version
from schemas import ConfirmCreate, ConfirmationView, ConfirmOut, Snapshot
from services.brief import DISCLAIMER
from services.links import client_link_guard
from services.versions import get_latest_version

router = APIRouter()


def load_confirm_version(db: Session, link: ClientLink) -> Version:
    """Check the link (rule R7) and return the version it belongs to.

    The link must be of kind 'confirm', and its version must be the latest one.
    """
    if link.kind != "confirm" or link.version_id is None:
        raise DomainError(400, "bad_request", "This link cannot be used for confirmation.")
    version = db.get(Version, link.version_id)
    if version is None:
        raise DomainError(404, "not_found", "This link was not found.")
    latest = get_latest_version(db, link.project_id)
    if latest is None or latest.id != version.id:
        raise DomainError(
            409,
            "version_superseded",
            "The brief was changed after this link was sent. Please ask for the new link.",
        )
    return version


def version_status(db: Session, version: Version) -> str:
    """pending, confirmed (an approver confirmed), or confirmed_by_someone_else_awaiting_approver."""
    confirmations = list(db.scalars(select(Confirmation).where(Confirmation.version_id == version.id)))
    if any(item.is_approver for item in confirmations):
        return "confirmed"
    if confirmations:
        return "confirmed_by_someone_else_awaiting_approver"
    return "pending"


@router.get("/c/{token}/confirmation", response_model=ConfirmationView)
def get_confirmation(
    link: ClientLink = Depends(client_link_guard),
    db: Session = Depends(get_db),
) -> ConfirmationView:
    """What the client sees before confirming: the frozen brief and the current status."""
    version = load_confirm_version(db, link)
    snapshot = version.snapshot
    return ConfirmationView(
        version_number=version.number,
        sha256=version.sha256,
        approver_name=snapshot["project"]["approver_name"],
        snapshot=Snapshot.model_validate(snapshot),
        status=version_status(db, version),
        disclaimer=DISCLAIMER,
    )


@router.post("/c/{token}/confirm", response_model=ConfirmOut)
def confirm_version(
    body: ConfirmCreate,
    request: Request,
    link: ClientLink = Depends(client_link_guard),
    db: Session = Depends(get_db),
) -> ConfirmOut:
    """Record the client's dated confirmation of the frozen version (rule R7)."""
    version = load_confirm_version(db, link)
    name = body.name.strip()
    if not 1 <= len(name) <= 100:
        raise DomainError(422, "bad_request", "Please write your name (1 to 100 characters).")

    confirmed_at = datetime.now(timezone.utc)
    confirmation = Confirmation(
        version_id=version.id,
        link_id=link.id,
        confirmed_by_name=name,
        is_approver=body.is_approver,
        confirmed_at=confirmed_at,
        user_agent=request.headers.get("user-agent"),
    )

    try:
        db.add(confirmation)
        if body.is_approver:
            project = db.get(Project, version.project_id)
            included_ids = {item["requirement_id"] for item in version.snapshot["included"]}
            for requirement in project.requirements:
                if requirement.id in included_ids:
                    requirement.confirmation = "confirmed"
                    requirement.confirmation_note = "Confirmed by client in version " + str(version.number)
        db.commit()
    except Exception:
        db.rollback()
        raise

    return ConfirmOut(
        status="confirmed" if body.is_approver else "confirmed_by_someone_else_awaiting_approver",
        version_number=version.number,
        sha256=version.sha256,
        confirmed_at=confirmed_at,
    )