from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from auth import get_current_user
from db import get_db
from deps import get_owned_project
from errors import DomainError
from models import User, Version
from schemas import FinaliseResult, Snapshot, VersionDetail, VersionSummary
from services.brief import build_markdown
from services.versions import finalise

router = APIRouter()


@router.post("/projects/{project_id}/finalise", response_model=FinaliseResult, status_code=201)
def finalise_project(
    project_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> FinaliseResult:
    """Run the gate (rule R5). If it passes, freeze a new version and make a confirm link."""
    project = get_owned_project(db, user, project_id)
    return finalise(db, project)


@router.get("/projects/{project_id}/versions", response_model=list[VersionSummary])
def list_versions(
    project_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[VersionSummary]:
    """All frozen versions of the project, newest first."""
    project = get_owned_project(db, user, project_id)
    versions = db.scalars(
        select(Version).where(Version.project_id == project.id).order_by(Version.number.desc())
    )
    return [VersionSummary.model_validate(version) for version in versions]


@router.get("/projects/{project_id}/versions/{number}", response_model=VersionDetail)
def get_version(
    project_id: int,
    number: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> VersionDetail:
    """One frozen version with its snapshot and the written brief."""
    project = get_owned_project(db, user, project_id)
    version = db.scalar(
        select(Version).where(Version.project_id == project.id, Version.number == number)
    )
    if version is None:
        raise DomainError(404, "not_found", "Version not found.")
    return VersionDetail(
        version=VersionSummary.model_validate(version),
        snapshot=Snapshot.model_validate(version.snapshot),
        brief_markdown=build_markdown(version.snapshot, version.number, version.sha256),
    )